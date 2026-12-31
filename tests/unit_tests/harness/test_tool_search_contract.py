# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Contract tests for stable progressive tool discovery and execution.

The model sees a stable top-level tool surface consisting of direct tools plus
the fixed ``tool_search`` and ``tool_call`` wrappers. Search returns complete
JSON Schemas. In relay mode (the default) result tools are never dynamically
added to that surface. In direct mode a session's found tools join it, in the
order found, and run by their own name after the same checks as ``tool_call``;
``activate_tools`` lets code add tools to one session in any mode.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from openjiuwen.core.common.exception.errors import BaseError
from openjiuwen.core.foundation.llm import ModelClientConfig
from openjiuwen.core.foundation.llm.schema.message import ToolMessage
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.tool import Tool, ToolCard, ToolExposure, ToolInfo, ToolSearchInfo
from openjiuwen.core.session import InteractiveInput
from openjiuwen.core.single_agent.interrupt.exception import ToolInterruptException
from openjiuwen.core.single_agent.interrupt.response import InterruptRequest
from openjiuwen.core.single_agent.interrupt.state import INTERRUPTION_KEY
from openjiuwen.core.single_agent.rail.base import (
    AgentCallbackContext,
    ModelCallInputs,
    ToolCallInputs,
)
from openjiuwen.harness.manifest.harness_elements import _build_progressive_tool_rail
from openjiuwen.harness.prompts.builder import PromptSection, SystemPromptBuilder
from openjiuwen.harness.prompts.sections.progressive_tool_rail import build_progressive_tool_rules_prompt
from openjiuwen.harness.prompts.tools.tool_call import DESCRIPTION as TOOL_CALL_DESCRIPTION
from openjiuwen.harness.prompts.tools.tool_search import tool_search_description
from openjiuwen.harness.rails.progressive_tool_rail import ProgressiveToolRail
from openjiuwen.harness.schema.config import DeepAgentConfig
from openjiuwen.harness.schema.deep_agent_spec import ProgressiveToolSpec
from openjiuwen.harness.tools.base_tool import ToolOutput
from openjiuwen.harness.tools.tool_discovery.tool_call import ToolCallTool
from openjiuwen.harness.tools.tool_discovery.tool_search import ToolSearchTool

FULL_SCHEMA = {
    "type": "object",
    "properties": {
        "when": {
            "type": "string",
            "description": "When the reminder should run",
        },
        "text": {
            "type": "string",
            "description": "Reminder text",
        },
    },
    "required": ["when", "text"],
    "additionalProperties": False,
}


class _FakeSession:
    def __init__(self, state: dict[str, Any] | None = None, session_id: str | None = None):
        self._state = dict(state or {})
        self.session_id = session_id

    def get_state(self, key):
        return self._state.get(key)

    def update_state(self, updates):
        self._state.update(updates)


class _CapturingAbilityManager:
    """Small ability-manager double that records rail registration."""

    def __init__(self):
        self.registered: dict[str, tuple[Any, Any]] = {}
        self.cards: list[Any] = []
        self.registry_revision = 0
        self.executed: list[Any] = []

    def add_ability(self, card, tool):
        self.registered[card.name] = (card, tool)
        self.cards.append(card)
        self.registry_revision += 1
        return SimpleNamespace(added=True)

    def get(self, name):
        item = self.registered.get(name)
        if item:
            return item[0]
        return next((card for card in self.cards if card.name == name), None)

    async def execute(self, ctx, tool_call, session, parallel_tool_calls=False):
        self.executed.append(tool_call)
        return [
            (
                {"jobs": []},
                ToolMessage(
                    content="{\"jobs\": []}",
                    tool_call_id=tool_call.id,
                ),
            )
        ]

    def remove_ability(self, name):
        item = self.registered.pop(name, None)
        if item is not None and item[0] in self.cards:
            self.cards.remove(item[0])

    def list(self):
        return list(self.cards)


class _InterruptingAbilityManager(_CapturingAbilityManager):
    def __init__(self, interrupt: ToolInterruptException):
        super().__init__()
        self.interrupt = interrupt

    async def execute(self, ctx, tool_call, session, parallel_tool_calls=False):
        self.executed.append(tool_call)
        return [(self.interrupt, None)]


class _FailingTargetAbilityManager(_CapturingAbilityManager):
    async def execute(self, ctx, tool_call, session, parallel_tool_calls=False):
        self.executed.append(tool_call)
        return [
            (
                ToolOutput(success=False, data={"stdout": "a.py:1:x"}, error="raw error"),
                ToolMessage(content="rendered error\na.py:1:x", tool_call_id=tool_call.id),
            )
        ]


class _TestableProgressiveToolRail(ProgressiveToolRail):
    def seed_cached_tools(self, *, all_tool_infos):
        self._cached_all_tool_infos = list(all_tool_infos)
        for tool in all_tool_infos:
            self._agent_manager.cards.append(
                ToolCard(
                    id=tool.name,
                    name=tool.name,
                    description=tool.description,
                    input_params=tool.parameters,
                    exposure=ToolExposure.DEFERRED,
                )
            )
        self._agent_manager.registry_revision += len(all_tool_infos)


def _agent(ability_manager):
    return SimpleNamespace(
        card=SimpleNamespace(id="test-agent"),
        ability_manager=ability_manager,
    )


def _rail_and_agent(manager=None, exposure="relay"):
    rail = _TestableProgressiveToolRail(
        DeepAgentConfig(
            progressive_tool_enabled=True,
            language="cn",
            progressive_tool_discovered_exposure=exposure,
        )
    )
    manager = manager or _CapturingAbilityManager()
    agent = _agent(manager)
    rail._agent_manager = manager
    rail.init(agent)
    return rail, agent, manager


def test_init_registers_fixed_search_and_call_meta_tools():
    """Both meta tools are registered once and remain model-visible."""

    rail, _agent_instance, manager = _rail_and_agent()

    assert list(manager.registered) == ["tool_search", "tool_call"]
    assert rail._meta_tool_names == {"tool_search", "tool_call"}

    card, _tool = manager.registered["tool_search"]
    assert set(card.input_params["properties"]) == {"query", "limit"}
    assert "query" in card.input_params["required"]
    assert card.input_params["properties"]["limit"]["default"] == 5

    call_card, call_tool = manager.registered["tool_call"]
    assert isinstance(call_tool, ToolCallTool)
    assert set(call_card.input_params["properties"]) == {"name", "args"}
    assert call_card.input_params["required"] == ["name", "args"]
    assert call_card.exposure is ToolExposure.DIRECT


@pytest.mark.asyncio
async def test_tool_search_returns_complete_schema_in_results():
    """A search result contains the exact callable schema, not a summary."""

    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            ),
            ToolInfo(
                name="slack_send_message",
                description="Send a Slack message",
                parameters={"type": "object", "properties": {}},
            ),
        ]
    )

    search_tool = manager.registered["tool_search"][1]
    output = await search_tool.invoke(
        {"query": "calendar", "limit": 5},
        session=_FakeSession(),
    )

    assert output.success is True
    assert output.data == {
        "query": "calendar",
        "results": [
            {
                "name": "cron_create_job",
                "description": "Create a calendar reminder",
                "parameters": FULL_SCHEMA,
            }
        ],
        "count": 1,
    }


@pytest.mark.asyncio
async def test_tool_search_allows_model_limit_and_clamps_it():
    """The model may choose a limit, bounded by the server safety range."""

    received_limits: list[int] = []

    async def search_tools(query, limit, session):
        received_limits.append(limit)
        return [{"name": str(index)} for index in range(30)]

    search_tool = ToolSearchTool(search_tools=search_tools, result_limit=25)
    output = await search_tool.invoke(
        {"query": "calendar", "limit": 1},
        session=_FakeSession(),
    )

    assert output.success is True
    assert received_limits == [1]
    assert output.data["count"] == 1


@pytest.mark.asyncio
async def test_tool_search_uses_configured_default_when_model_omits_limit():
    received_limits: list[int] = []

    async def search_tools(query, limit, session):
        received_limits.append(limit)
        return [{"name": str(index)} for index in range(30)]

    search_tool = ToolSearchTool(search_tools=search_tools, result_limit=25)
    output = await search_tool.invoke(
        {"query": "calendar"},
        session=_FakeSession(),
    )

    assert output.success is True
    assert received_limits == [20]
    assert output.data["count"] == 20


@pytest.mark.asyncio
async def test_before_model_call_keeps_fixed_meta_tools_and_direct_tools_only():
    """Search results do not dynamically expand model-visible tools."""

    rail, _agent_instance, _manager = _rail_and_agent()
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(name="cron_create_job", description="Create a reminder"),
            ToolInfo(name="hidden_tool", description="Not visible yet"),
        ]
    )

    builder = SystemPromptBuilder(language="cn")
    builder.add_section(
        PromptSection(
            name="identity",
            content={"cn": "Base system prompt.", "en": "Base system prompt."},
        )
    )
    ctx = AgentCallbackContext(
        agent=SimpleNamespace(
            system_prompt_builder=builder,
            ability_manager=_manager,
        ),
        inputs=ModelCallInputs(
            tools=[
                ToolInfo(name="tool_search", description="Search the tool registry"),
                ToolInfo(name="tool_call", description="Execute a search result"),
                ToolInfo(name="cron_create_job", description="Create a reminder"),
                ToolInfo(name="hidden_tool", description="Not visible yet"),
            ]
        ),
        session=_FakeSession(),
    )

    await rail.before_model_call(ctx)

    assert [tool.name for tool in ctx.inputs.tools] == ["tool_search", "tool_call"]


@pytest.mark.asyncio
async def test_search_result_requires_tool_call_wrapper_and_unknown_name_is_rejected():
    """A searched result runs through the fixed wrapper, not a direct call."""

    rail, agent, manager = _rail_and_agent()
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            )
        ]
    )
    session = _FakeSession()
    search_tool = manager.registered["tool_search"][1]

    search_output = await search_tool.invoke(
        {"query": "calendar", "limit": 1}, session=session
    )
    assert search_output.success is True

    call_tool = manager.registered["tool_call"][1]
    wrapper_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="wrapper-call"),
            tool_name="tool_call",
            tool_args={
                "name": "cron_create_job",
                "args": {"when": "tomorrow", "text": "call mom"},
            },
        ),
        session=session,
    )
    wrapper_output = await call_tool.invoke(
        wrapper_ctx.inputs.tool_args,
        session=session,
        _tool_callback_context=wrapper_ctx,
    )
    assert wrapper_output.success is True
    assert wrapper_output.data == {
        "name": "cron_create_job",
        "result": {"jobs": []},
    }
    # The model reads the target's rendered message; the structured result
    # streamed to upper layers carries no rendered text.
    assert call_tool.render_for_llm(wrapper_output) == '{"jobs": []}'
    assert "content" not in wrapper_output.model_dump()["data"]
    assert manager.executed[-1].name == "cron_create_job"
    assert manager.executed[-1].arguments == '{"when": "tomorrow", "text": "call mom"}'

    direct_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="direct-call"),
            tool_name="cron_create_job",
            tool_args={"when": "tomorrow", "text": "call mom"},
        ),
        session=session,
    )
    await rail.before_tool_call(direct_ctx)
    assert direct_ctx.extra.get("_skip_tool") is True

    rejected_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="unknown-call"),
            tool_name="unknown_tool",
            tool_args={},
        ),
        session=session,
    )
    await rail.before_tool_call(rejected_ctx)

    assert rejected_ctx.extra.get("_skip_tool") is True
    assert isinstance(rejected_ctx.inputs.tool_msg, ToolMessage)
    assert rejected_ctx.inputs.tool_msg.tool_call_id == "unknown-call"


@pytest.mark.asyncio
async def test_tool_call_propagates_deferred_tool_interrupt():
    target_call = ToolCall(
        id="wrapper-call:target",
        type="function",
        name="cron_create_job",
        arguments="{}",
    )
    interrupt = ToolInterruptException(
        request=InterruptRequest(message="Approve creating this job?"),
        tool_call=target_call,
    )
    manager = _InterruptingAbilityManager(interrupt)
    rail, agent, manager = _rail_and_agent(manager)
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            )
        ]
    )
    session = _FakeSession()
    search_tool = manager.registered["tool_search"][1]
    await search_tool.invoke({"query": "calendar", "limit": 1}, session=session)

    call_tool = manager.registered["tool_call"][1]
    wrapper_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="wrapper-call"),
            tool_name="tool_call",
            tool_args={"name": "cron_create_job", "args": {}},
        ),
        session=session,
    )

    with pytest.raises(ToolInterruptException) as exc_info:
        await call_tool.invoke(
            wrapper_ctx.inputs.tool_args,
            session=session,
            _tool_callback_context=wrapper_ctx,
        )

    assert exc_info.value is interrupt


@pytest.mark.asyncio
async def test_tool_call_rejects_a_name_that_was_not_searched():
    rail, agent, manager = _rail_and_agent()
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            )
        ]
    )
    session = _FakeSession()
    call_tool = manager.registered["tool_call"][1]
    wrapper_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="wrapper-call"),
            tool_name="tool_call",
            tool_args={"name": "cron_create_job", "args": {}},
        ),
        session=session,
    )

    output = await call_tool.invoke(
        wrapper_ctx.inputs.tool_args,
        session=session,
        _tool_callback_context=wrapper_ctx,
    )

    assert output.success is False
    assert "must be returned by tool_search" in (output.error or "")
    assert manager.executed == []


@pytest.mark.asyncio
async def test_tool_call_requires_new_search_after_tool_schema_changes():
    rail, agent, manager = _rail_and_agent()
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            )
        ]
    )
    session = _FakeSession()
    search_tool = manager.registered["tool_search"][1]
    await search_tool.invoke({"query": "calendar", "limit": 1}, session=session)

    deferred_card = next(
        card for card in manager.cards if card.name == "cron_create_job"
    )
    deferred_card.input_params["properties"]["text"]["description"] = (
        "Updated reminder text"
    )

    call_tool = manager.registered["tool_call"][1]
    wrapper_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="wrapper-call"),
            tool_name="tool_call",
            tool_args={"name": "cron_create_job", "args": {}},
        ),
        session=session,
    )
    output = await call_tool.invoke(
        wrapper_ctx.inputs.tool_args,
        session=session,
        _tool_callback_context=wrapper_ctx,
    )

    assert output.success is False
    assert "has changed" in (output.error or "")
    assert manager.executed == []
    assert rail._get_discovered_tools(session) == []


@pytest.mark.asyncio
async def test_tool_call_relays_target_rendering_without_touching_structured_result():
    """A failed target shows the model its rendered message; the raw error stays structured."""

    rail, agent, manager = _rail_and_agent(_FailingTargetAbilityManager())
    rail.seed_cached_tools(
        all_tool_infos=[
            ToolInfo(
                name="cron_create_job",
                description="Create a calendar reminder",
                parameters=FULL_SCHEMA,
            )
        ]
    )
    session = _FakeSession()
    await manager.registered["tool_search"][1].invoke({"query": "calendar", "limit": 1}, session=session)

    call_tool = manager.registered["tool_call"][1]
    wrapper_ctx = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id="wrapper-call"),
            tool_name="tool_call",
            tool_args={"name": "cron_create_job", "args": {}},
        ),
        session=session,
    )
    output = await call_tool.invoke(
        wrapper_ctx.inputs.tool_args,
        session=session,
        _tool_callback_context=wrapper_ctx,
    )

    assert output.success is False
    assert output.error == "raw error"
    assert call_tool.render_for_llm(output) == "rendered error\na.py:1:x"
    assert "rendered error" not in str(output)
    assert "rendered error" not in str(output.model_dump())



# --- Direct mode -------------------------------------------------------------

_SLACK_INFO = ToolInfo(
    name="slack_send_message",
    description="Send a Slack message",
    parameters={"type": "object", "properties": {"text": {"type": "string"}}},
)
_CRON_INFO = ToolInfo(name="cron_create_job", description="Create a calendar reminder", parameters=FULL_SCHEMA)
_HIDDEN_INFO = ToolInfo(name="hidden_tool", description="Not found yet")


def _model_call_ctx(agent, session, language="cn"):
    """A model call offering every registered tool, as the ReAct loop lists them."""
    agent.system_prompt_builder = SystemPromptBuilder(language=language)
    return AgentCallbackContext(
        agent=agent,
        inputs=ModelCallInputs(
            tools=[
                ToolInfo(name="tool_search", description="Search the tool registry"),
                ToolInfo(name="tool_call", description="Execute a search result"),
                _CRON_INFO,
                _SLACK_INFO,
                _HIDDEN_INFO,
            ]
        ),
        session=session,
    )


def _direct_call_ctx(agent, session, tool_name):
    return AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(
            tool_call=SimpleNamespace(id=f"{tool_name}-call"),
            tool_name=tool_name,
            tool_args={},
        ),
        session=session,
    )


def _names(ctx):
    return [tool.name for tool in ctx.inputs.tools]


@pytest.mark.asyncio
async def test_direct_mode_offers_found_tools_in_the_order_found():
    """Found tools join the list at the end, first found first; tool_search says so."""

    rail, agent, manager = _rail_and_agent(exposure="direct")
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, _SLACK_INFO, _HIDDEN_INFO])
    session = _FakeSession()
    search_tool = manager.registered["tool_search"][1]
    await search_tool.invoke({"query": "slack", "limit": 1}, session=session)
    await search_tool.invoke({"query": "calendar", "limit": 1}, session=session)
    ctx = _model_call_ctx(agent, session)

    await rail.before_model_call(ctx)

    assert _names(ctx) == ["tool_search", "tool_call", "slack_send_message", "cron_create_job"]
    assert ctx.inputs.tools[0].description == tool_search_description("cn", "direct")
    assert "按返回的准确名称和完整 Schema 直接调用" in agent.system_prompt_builder.build()


@pytest.mark.asyncio
@pytest.mark.parametrize(("exposure", "language", "says"), [
    pytest.param("direct", "cn", "可见工具按名称直接调用", id="direct_cn"),
    pytest.param("direct", "en", "Call visible tools by name", id="direct_en"),
    # Relay keeps the card's own description, so the guard is a phrase of that text.
    pytest.param("relay", "en", "Execute a current tool_search result with exact name", id="relay_guard"),
])
async def test_tool_call_description_follows_the_exposure(exposure, language, says):
    """Direct mode's tool_call says to call found tools by name; relay keeps the card's text (the guard)."""

    rail, agent, _manager = _rail_and_agent(exposure=exposure)
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    ctx = _model_call_ctx(agent, _FakeSession())
    agent.system_prompt_builder = SystemPromptBuilder(language=language)
    card_text = TOOL_CALL_DESCRIPTION[language]
    ctx.inputs.tools[1] = ToolInfo(name="tool_call", description=card_text)

    await rail.before_model_call(ctx)

    (tool_call,) = [tool for tool in ctx.inputs.tools if tool.name == "tool_call"]
    assert says in tool_call.description
    assert (tool_call.description == card_text) is (exposure == "relay")


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["changed", "removed"])
async def test_direct_mode_drops_a_found_tool_that_changed_or_left(change):
    rail, agent, manager = _rail_and_agent(exposure="direct")
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, _SLACK_INFO, _HIDDEN_INFO])
    session = _FakeSession()
    await manager.registered["tool_search"][1].invoke({"query": "calendar", "limit": 1}, session=session)
    before = _model_call_ctx(agent, session)
    await rail.before_model_call(before)
    card = manager.get("cron_create_job")
    if change == "changed":
        card.description = "Create a calendar reminder with a colour"
    else:
        manager.cards.remove(card)
    ctx = _model_call_ctx(agent, session)

    await rail.before_model_call(ctx)

    assert _names(before) == ["tool_search", "tool_call", "cron_create_job"]
    assert _names(ctx) == ["tool_search", "tool_call"]


@pytest.mark.asyncio
async def test_direct_call_by_own_name_runs_after_the_tool_call_checks():
    rail, agent, manager = _rail_and_agent(exposure="direct")
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, _SLACK_INFO])
    session = _FakeSession()
    await manager.registered["tool_search"][1].invoke({"query": "calendar", "limit": 1}, session=session)

    found = _direct_call_ctx(agent, session, "cron_create_job")
    await rail.before_tool_call(found)
    assert found.extra.get("_skip_tool") is None

    not_searched = _direct_call_ctx(agent, session, "slack_send_message")
    await rail.before_tool_call(not_searched)
    assert not_searched.extra.get("_skip_tool") is True
    assert "must be found with tool_search" in not_searched.inputs.tool_msg.content

    manager.get("cron_create_job").description = "Create a calendar reminder with a colour"
    changed = _direct_call_ctx(agent, session, "cron_create_job")
    await rail.before_tool_call(changed)
    assert changed.extra.get("_skip_tool") is True
    assert "has changed" in changed.inputs.tool_msg.content


def _openai(**fields):
    defaults = {
        "client_provider": "OpenAI", "api_key": "mock-api-key", "api_base": "https://api.openai.com/v1",
        "api_mode": "responses",
    }
    return ModelClientConfig(**{**defaults, **fields})


_DEEPSEEK = {"client_provider": "DeepSeek", "api_base": "https://api.deepseek.com"}


@pytest.mark.parametrize(("config", "model", "exposure"), [
    pytest.param(_openai(), "gpt-5.6-luna", "direct", id="openai"),
    pytest.param(_openai(client_provider="OpenAIAccount", api_base="https://chatgpt.com/backend-api/codex"),
                 "gpt-5.6-luna", "direct", id="chatgpt_login"),
    pytest.param(_openai(extensions={"responses": {"announce_tools": "off"}}), "gpt-5.6-luna", "relay",
                 id="announce_tools_off"),
    pytest.param(_openai(**_DEEPSEEK), "deepseek-flash", "direct", id="deepseek_flash_tool_search"),
    pytest.param(_openai(**_DEEPSEEK), "deepseek-v4-pro", "relay", id="other_deepseek_model"),
    pytest.param(_openai(api_base="https://openrouter.ai/api/v1"), "openai/gpt-5.6-luna", "relay", id="openrouter"),
    pytest.param(_openai(api_mode=None), "gpt-5.6-luna", "relay", id="chat_mode"),
])
def test_auto_mode_is_direct_where_found_tools_go_in_place_and_decided_once(config, model, exposure):
    """Auto follows the model's rules for tools added in place once; the session keeps it when the model changes."""

    rail, _agent_instance, _manager = _rail_and_agent(exposure="auto")
    session = _FakeSession()

    def agent_with(model_config, model_name=model):
        llm = SimpleNamespace(model_client_config=model_config, model_config=SimpleNamespace(model_name=model_name))
        return SimpleNamespace(get_llm=lambda: llm)

    assert rail._discovered_exposure(session, agent_with(config)) == exposure
    switched = _openai(api_mode=None) if exposure == "direct" else _openai()
    assert rail._discovered_exposure(session, agent_with(switched, "gpt-5.6-luna")) == exposure


@pytest.mark.asyncio
@pytest.mark.parametrize(("exposure", "marked", "loads"), [
    pytest.param("direct", True, True, id="direct"),
    pytest.param("relay", False, False, id="relay"),
])
async def test_direct_mode_marks_tool_search_and_lists_the_found_tools_to_load(exposure, marked, loads):
    """A provider with a client-run tool search loads what a direct-mode search found; relay loads nothing."""

    rail, agent, manager = _rail_and_agent(exposure=exposure)
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, _SLACK_INFO])
    session = _FakeSession()
    output = await manager.registered["tool_search"][1].invoke({"query": "calendar", "limit": 1}, session=session)
    tool_msg = ToolMessage(content="1 tool matched.", tool_call_id="call_1")
    searched = AgentCallbackContext(
        agent=agent,
        inputs=ToolCallInputs(tool_name="tool_search", tool_result=output, tool_msg=tool_msg),
        session=session,
    )
    model_call = _model_call_ctx(agent, session)

    await rail.after_tool_call(searched)
    await rail.before_model_call(model_call)

    (found,) = output.data["results"]
    listed = [{"name": "cron_create_job", "description": found["description"], "parameters": found["parameters"]}]
    assert isinstance(model_call.inputs.tools[0], ToolSearchInfo) is marked
    assert tool_msg.metadata.get("loaded_tools") == (listed if loads else None)


# The relay text is a phrase of the rules as they stand; direct mode has rules of its own.
@pytest.mark.parametrize(("language", "direct_text", "relay_text"), [
    ("cn", "按返回的准确名称和完整 Schema 直接调用", "再用 tool_call 执行延迟工具"),
    ("en", "call the result by its exact name using its full schema", "tool_call to execute a deferred tool"),
])
def test_direct_mode_rules_tell_the_model_to_call_found_tools_by_name(language, direct_text, relay_text):
    direct = build_progressive_tool_rules_prompt(language, {"cron_create_job": "Create"}, exposure="direct")
    relay = build_progressive_tool_rules_prompt(language, {"cron_create_job": "Create"})

    assert direct_text in direct
    assert relay_text not in direct
    assert relay_text in relay
    assert direct_text not in relay
    assert direct.endswith("- **cron_create_job**: Create")


@pytest.mark.asyncio
@pytest.mark.parametrize(("exposure", "note"), [
    ("direct", "From your next step these tools are in your tool list: call them by their own name."),
    ("relay", None),
])
async def test_search_result_says_found_tools_join_the_list_in_direct_mode(exposure, note):
    async def search_tools(query, limit, session):
        return [{"name": "cron_create_job", "description": "Create", "parameters": {}}]

    search_tool = ToolSearchTool(search_tools=search_tools, language="en", exposure_for=lambda session: exposure)
    output = await search_tool.invoke({"query": "calendar"}, session=_FakeSession())
    text = search_tool.render_for_llm(output)

    if note is None:
        assert "exposure" not in output.data
        assert text.endswith('Parameters: {}')
    else:
        assert output.data["exposure"] == "direct"
        assert text.endswith(note)


def test_discovered_exposure_setting_is_checked_and_passed_through():
    with pytest.raises(ValueError, match="relay, direct or auto"):
        DeepAgentConfig(progressive_tool_discovered_exposure="sometimes")

    context = SimpleNamespace(extras={}, workspace=None, language="en")
    rail = _build_progressive_tool_rail({"discovered_exposure": "direct"}, context)
    assert rail._config.progressive_tool_discovered_exposure == "direct"
    assert _build_progressive_tool_rail({}, context)._config.progressive_tool_discovered_exposure == "relay"
    with pytest.raises(ValueError, match="discovered_exposure"):
        _build_progressive_tool_rail({"discovered_exposure": "sometimes"}, context)

    spec = ProgressiveToolSpec(discovered_exposure="auto")
    assert spec.discovered_exposure == "auto"
    assert ProgressiveToolSpec().discovered_exposure == "relay"


# --- activate_tools ------------------------------------------------------------


class _PriceTool(Tool):
    def __init__(self, description="Latest price of a stock code.", name="get_price"):
        super().__init__(ToolCard(id=name, name=name, description=description, input_params={}))

    async def invoke(self, inputs, **kwargs):
        return "12.5"

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize(("language", "rules", "search", "fallback"), [
    pytest.param(
        "en",
        ("current tool list every turn", "Skip search even if the app just activated it", "in version order"),
        ("by name without searching", "by intent and capability only if none fits"),
        (
            "still-authorized tool_search result in this session",
            "cannot call directly",
            "Never use it before discovery",
        ),
        id="english",
    ),
    pytest.param(
        "cn",
        ("每轮先查看当前工具列表", "应用刚启用或上轮搜索到的工具，也无需再搜索", "按版本顺序"),
        ("按名称直接调用，应用刚启用的工具也无需搜索", "仅在缺少合适工具时按意图和所需能力搜索"),
        ("本会话的 tool_search 结果仍获授权", "无法直接调用", "搜索前不得使用"),
        id="chinese",
    ),
])
async def test_direct_guidance_when_the_app_activates_a_tool_between_turns(language, rules, search, fallback):
    """The next turn offers the tool without a search and reserves the wrapper for authorized results."""
    rail, agent, manager = _rail_and_agent(exposure="direct")
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="current")
    first = _model_call_ctx(agent, session, language)
    await rail.before_model_call(first)
    assert _names(first) == ["tool_search", "tool_call"]

    rail.activate_tools(session, [_PriceTool()])
    current = _model_call_ctx(agent, session, language)
    current.inputs.tools.append(manager.get("get_price").tool_info())
    await rail.before_model_call(current)

    assert _names(current) == ["tool_search", "tool_call", "get_price"]
    prompt = agent.system_prompt_builder.build()
    search_tool, call_tool, _ = current.inputs.tools
    for phrase in rules:
        assert phrase in prompt
    for phrase in search:
        assert phrase in search_tool.description
    for phrase in fallback:
        assert phrase in call_tool.description
    call = _direct_call_ctx(agent, session, "get_price")
    await rail.before_tool_call(call)
    assert call.extra.get("_skip_tool") is None


@pytest.mark.asyncio
async def test_activate_tools_offers_a_hidden_tool_to_one_session_only():
    """In relay mode too, an activated tool is in that session's list and runs by its own name."""

    rail, agent, _manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, _SLACK_INFO])
    session_a, session_b = _FakeSession(session_id="a"), _FakeSession(session_id="b")

    assert rail.activate_tools(session_a, ["cron_create_job"]) == ["cron_create_job"]

    ctx_a, ctx_b = _model_call_ctx(agent, session_a), _model_call_ctx(agent, session_b)
    await rail.before_model_call(ctx_a)
    await rail.before_model_call(ctx_b)
    assert _names(ctx_a) == ["tool_search", "tool_call", "cron_create_job"]
    assert _names(ctx_b) == ["tool_search", "tool_call"]

    call_a = _direct_call_ctx(agent, session_a, "cron_create_job")
    call_b = _direct_call_ctx(agent, session_b, "cron_create_job")
    await rail.before_tool_call(call_a)
    await rail.before_tool_call(call_b)
    assert call_a.extra.get("_skip_tool") is None
    assert call_b.extra.get("_skip_tool") is True


@pytest.mark.asyncio
async def test_activate_tools_registers_a_new_tool_hidden_for_its_session():
    """A brand-new tool is registered hidden; other sessions can't see, find, call or activate it by name."""

    rail, agent, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session_a, session_b = _FakeSession(session_id="a"), _FakeSession(session_id="b")
    price_tool = _PriceTool()

    assert rail.activate_tools(session_a, [price_tool]) == ["get_price"]

    card = manager.registered["get_price"][0]
    assert card.exposure is ToolExposure.DEFERRED
    assert "get_price" not in rail._collect_deferred_tool_descriptions(agent)
    found = await manager.registered["tool_search"][1].invoke({"query": "price"}, session=session_b)
    assert found.data["results"] == []
    call_b = _direct_call_ctx(agent, session_b, "get_price")
    await rail.before_tool_call(call_b)
    assert call_b.inputs.tool_msg.content == "Unknown tool 'get_price'."
    with pytest.raises(BaseError, match="no hidden tool named 'get_price'"):
        rail.activate_tools(session_b, ["get_price"])

    call_a = _direct_call_ctx(agent, session_a, "get_price")
    await rail.before_tool_call(call_a)
    assert call_a.extra.get("_skip_tool") is None

    # The same tool object may join another session too.
    assert rail.activate_tools(session_b, [price_tool]) == ["get_price"]
    assert "get_price" in rail._offered_tool_names(session_b, "relay")

    rail.uninit(agent)
    assert "get_price" not in manager.registered


@pytest.mark.parametrize(("entries", "message"), [
    pytest.param(["missing_tool"], "no hidden tool named 'missing_tool'", id="unknown"),
    pytest.param(["lookup_code"], "already visible to every session", id="visible"),
    pytest.param(["tool_search"], "helper", id="helper"),
    pytest.param(["cron_create_job", "missing_tool"], "missing_tool", id="one_bad_entry"),
])
def test_activate_tools_refuses_before_changing_anything(entries, message):
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    manager.cards.append(ToolCard(id="lookup_code", name="lookup_code", exposure=ToolExposure.DIRECT))
    session = _FakeSession(session_id="a")

    with pytest.raises(BaseError, match=message):
        rail.activate_tools(session, entries)

    assert rail._get_discovered_tools(session) == []
    assert rail._get_activated_tools(session) == []


def test_activate_tools_undoes_a_batch_whose_new_tool_fails_to_register():
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    price_tool, news_tool = _PriceTool(), _PriceTool("Latest news on a stock code.", name="get_news")
    card_before = (price_tool.card.exposure, price_tool.card.get_exposure_declared())
    add_ability = manager.add_ability
    manager.add_ability = lambda card, tool: (
        add_ability(card, tool) if card.name == "get_price" else SimpleNamespace(added=False)
    )
    session = _FakeSession(session_id="a")

    with pytest.raises(BaseError, match="could not register"):
        rail.activate_tools(session, [price_tool, news_tool])

    assert "get_price" not in manager.registered
    assert rail._session_tools == {}
    assert (price_tool.card.exposure, price_tool.card.get_exposure_declared()) == card_before
    assert rail._get_activated_tools(session) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("holders", "ended", "paused", "registered", "a_activated"), [
    pytest.param(["a"], ["a"], True, True, ["get_price"], id="paused_run_keeps_it"),
    pytest.param(["a", "b"], ["a"], False, True, [], id="another_session_still_holds_it_guard"),
    pytest.param(["a", "b"], ["a", "b"], False, False, [], id="last_run_holding_it_ended"),
])
async def test_a_new_tool_lives_until_the_last_run_holding_it_ends(holders, ended, paused, registered, a_activated):
    """A paused run is one whose session holds the paused state its resume picks up."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    sessions = {session_id: _FakeSession(session_id=session_id) for session_id in ("a", "b")}
    price_tool = _PriceTool()
    for session_id in holders:
        rail.activate_tools(sessions[session_id], [price_tool])

    for session_id in ended:
        sessions[session_id].update_state({INTERRUPTION_KEY: "paused" if paused else None})
        await rail.after_invoke(SimpleNamespace(session=sessions[session_id]))

    assert ("get_price" in manager.registered) is registered
    assert rail._get_activated_tools(sessions["a"]) == a_activated


def _resume_input(call_id, answer):
    resume = InteractiveInput()
    resume.update(call_id, answer)
    return resume


async def _pause(rail, session):
    """End the session's run paused for input: the session keeps the paused state its next run picks up."""
    session.update_state({INTERRUPTION_KEY: "paused"})
    await rail.after_invoke(SimpleNamespace(session=session))


@pytest.mark.asyncio
@pytest.mark.parametrize("query", [
    pytest.param("NASDAQ", id="plain_text"),
    pytest.param({"call_2": "yes"}, id="dict_keyed_by_call_id"),
    pytest.param(_resume_input("call_2", "yes"), id="interactive_input_guard"),
])
async def test_a_paused_run_keeps_its_new_tool_whatever_input_the_next_run_brings(query):
    """The agent answers the paused call with the next run's input, whatever its shape, so the paused task goes on."""
    rail, agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    rail.activate_tools(session, [_PriceTool()])
    await _pause(rail, session)
    inputs = SimpleNamespace(query=query)

    await rail.before_invoke(SimpleNamespace(agent=agent_instance, session=session, inputs=inputs))

    call = _direct_call_ctx(agent_instance, session, "get_price")
    await rail.before_tool_call(call)
    assert "get_price" in manager.registered
    assert call.extra.get("_skip_tool") is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("paused", "other_holds_it", "replaced"), [
    pytest.param(True, False, True, id="kept_by_the_paused_run"),
    pytest.param(True, True, False, id="another_session_holds_it_guard"),
    pytest.param(False, False, False, id="held_by_a_running_run_guard"),
])
async def test_the_run_after_a_pause_may_add_its_own_tool_under_a_kept_name(paused, other_holds_it, replaced):
    """A new task's tool takes the name of a tool only the session's paused run kept; any other holder keeps it."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session_a, session_b = _FakeSession(session_id="a"), _FakeSession(session_id="b")
    kept, own = _PriceTool(), _PriceTool("Price of a stock code, for the new task.")
    rail.activate_tools(session_a, [kept])
    if other_holds_it:
        rail.activate_tools(session_b, [kept])
    if paused:
        await _pause(rail, session_a)

    if replaced:
        assert rail.activate_tools(session_a, [own]) == ["get_price"]
    else:
        with pytest.raises(BaseError, match="another tool with this name is registered"):
            rail.activate_tools(session_a, [own])

    assert manager.registered["get_price"][0] is (own if replaced else kept).card


@pytest.mark.asyncio
async def test_a_failed_batch_puts_back_the_paused_runs_tool_it_replaced():
    rail, agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    kept, own = _PriceTool(), _PriceTool("Price of a stock code, for the new task.")
    news_tool = _PriceTool("Latest news on a stock code.", name="get_news")
    rail.activate_tools(session, [kept])
    await _pause(rail, session)
    add_ability = manager.add_ability
    manager.add_ability = lambda card, tool: (
        add_ability(card, tool) if card.name == "get_price" else SimpleNamespace(added=False)
    )

    with pytest.raises(BaseError, match="could not register"):
        rail.activate_tools(session, [own, news_tool])

    call = _direct_call_ctx(agent_instance, session, "get_price")
    await rail.before_tool_call(call)
    assert manager.registered["get_price"] == (kept.card, kept)
    assert call.extra.get("_skip_tool") is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("searcher", "found"), [
    pytest.param("a", ["get_price"], id="session_that_holds_it"),
    pytest.param("b", [], id="another_session_guard"),
])
async def test_a_session_finds_the_new_tools_it_holds(searcher, found):
    """A session's searches score the tools activate_tools gave it; other sessions' searches never see them."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    sessions = {session_id: _FakeSession(session_id=session_id) for session_id in ("a", "b")}
    rail.activate_tools(sessions["a"], [_PriceTool()])

    output = await manager.registered["tool_search"][1].invoke({"query": "price"}, session=sessions[searcher])

    assert [result["name"] for result in output.data["results"]] == found


@pytest.mark.asyncio
async def test_a_tool_put_in_a_kept_ones_place_stays_for_the_rest_of_the_run():
    """The run's own tool is no longer the paused run's: another of that name in the same run is refused."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    kept, own = _PriceTool(), _PriceTool("Price of a stock code, for the new task.")
    rail.activate_tools(session, [kept])
    await _pause(rail, session)
    rail.activate_tools(session, [own])

    with pytest.raises(BaseError, match="another tool with this name is registered"):
        rail.activate_tools(session, [_PriceTool("Yet another price tool.")])

    assert manager.registered["get_price"][0] is own.card


@pytest.mark.asyncio
async def test_no_note_of_a_paused_runs_tools_outlives_the_sessions_run():
    """Once the session's run ends unpaused the note goes, so notes don't pile up per session on a long-lived agent."""
    rail, _agent_instance, _manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    rail.activate_tools(session, [_PriceTool()])
    await _pause(rail, session)
    session.update_state({INTERRUPTION_KEY: None})

    await rail.after_invoke(SimpleNamespace(session=session))

    assert rail._paused_run_tools == {}


@pytest.mark.asyncio
async def test_a_held_tool_removed_from_the_agent_is_not_found():
    """A tool the app removed from the agent behind the rail's back can't be called, so the search leaves it out."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    price_tool = _PriceTool()
    rail.activate_tools(session, [price_tool])
    manager.remove_ability("get_price")

    output = await manager.registered["tool_search"][1].invoke({"query": "price"}, session=session)

    assert output.data["results"] == []

@pytest.mark.asyncio
@pytest.mark.parametrize(("caller", "message"), [
    pytest.param("a", "Tool 'get_price' is no longer available. Search again with tool_search for a tool that does "
                 "this.", id="the_session_that_released_it"),
    pytest.param("c", "Unknown tool 'get_price'.", id="a_session_that_never_held_it_guard"),
])
async def test_a_call_to_a_tool_released_here_and_held_by_another_session(caller, message):
    """Session a's run let go of its get_price; session b now holds its own. Only a hears that it's gone."""
    rail, agent, _manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    sessions = {session_id: _FakeSession(session_id=session_id) for session_id in ("a", "b", "c")}
    rail.activate_tools(sessions["a"], [_PriceTool()])
    await rail.after_invoke(SimpleNamespace(session=sessions["a"]))
    rail.activate_tools(sessions["b"], [_PriceTool("Price of a stock code, for task b.")])

    call = _direct_call_ctx(agent, sessions[caller], "get_price")
    await rail.before_tool_call(call)

    assert call.inputs.tool_msg.content == message


@pytest.mark.asyncio
@pytest.mark.parametrize("held_again_by", ["activation", "search"])
async def test_a_released_name_the_session_holds_again_leaves_its_released_list(held_again_by):
    """The list keeps only names the session doesn't hold; another released name stays."""
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[_CRON_INFO])
    session = _FakeSession(session_id="a")
    rail.activate_tools(session, [_PriceTool(), _PriceTool("Latest news on a stock code.", name="get_news")])
    await rail.after_invoke(SimpleNamespace(session=session))
    assert rail._get_released_tools(session) == ["get_news", "get_price"]

    if held_again_by == "activation":
        rail.activate_tools(session, [_PriceTool()])
    else:
        rail.seed_cached_tools(all_tool_infos=[_CRON_INFO, ToolInfo(name="get_price", description="Stock price")])
        found = await manager.registered["tool_search"][1].invoke({"query": "stock price"}, session=session)
        assert [result["name"] for result in found.data["results"]] == ["get_price"]

    assert rail._get_released_tools(session) == ["get_news"]

def test_activate_tools_refuses_a_new_tool_whose_name_is_taken():
    rail, _agent_instance, manager = _rail_and_agent()
    rail.seed_cached_tools(all_tool_infos=[ToolInfo(name="get_price", description="Another price tool")])

    with pytest.raises(BaseError, match="another tool with this name is registered"):
        rail.activate_tools(_FakeSession(session_id="a"), [_PriceTool()])
    assert "get_price" not in manager.registered
