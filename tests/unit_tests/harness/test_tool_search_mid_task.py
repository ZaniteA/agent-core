# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Tools that join a running DeepAgent task, end to end on the shared fake server.

Two ways in: the model finds a hidden tool with ``tool_search`` and, in direct
mode, calls it by its own name; or code adds a tool to the running task with
``ProgressiveToolRail.activate_tools``. The model is in Responses mode on
OpenAI's own host, where a tool added mid-task is announced in place, or on
DeepSeek's deepseek-flash, where a found tool loads through DeepSeek's
client-run tool search. Either way each request still starts with the whole
request before it.
"""

from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio

from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.tool import Tool, ToolCard, ToolExposure
from openjiuwen.core.runner import Runner
from openjiuwen.core.session import InteractiveInput
from openjiuwen.core.single_agent.interrupt.exception import ToolInterruptException
from openjiuwen.core.single_agent.interrupt.response import InterruptRequest
from openjiuwen.harness import create_deep_agent
from openjiuwen.harness.rails import AskUserRail, ConfirmInterruptRail
from openjiuwen.harness.rails.progressive_tool_rail import ProgressiveToolRail
from tests.unit_tests.fixtures.fake_llm_servers import (  # noqa: F401  (fake_model_server is a fixture)
    FakeToolCall,
    fake_model_server,
)

_PRICE_PARAMS = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}
_LOOKUP_PARAMS = {"type": "object", "properties": {"company": {"type": "string"}}, "required": ["company"]}
_OPENAI = {"client_provider": "OpenAI", "api_base": "https://api.openai.com/v1"}
_DEEPSEEK = {"client_provider": "DeepSeek", "api_base": "https://api.deepseek.com"}


@pytest_asyncio.fixture
async def runner():
    await Runner.start()
    yield
    await Runner.stop()


class _PriceTool(Tool):
    def __init__(self, card_id: str):
        super().__init__(ToolCard(
            id=card_id, name="get_price", description="Latest price of a stock code.", input_params=_PRICE_PARAMS,
        ))
        self.codes: list[str] = []

    async def invoke(self, inputs, **kwargs):
        self.codes.append(inputs["code"])
        return "12.5"

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class _LookupTool(Tool):
    """Looks up a stock code; on the way it adds the price tool to the running task."""

    def __init__(self, card_id: str, on_lookup):
        super().__init__(ToolCard(
            id=card_id, name="lookup_code", description="Stock code of a company.", input_params=_LOOKUP_PARAMS,
            exposure=ToolExposure.DIRECT,
        ))
        self._on_lookup = on_lookup

    async def invoke(self, inputs, **kwargs):
        self._on_lookup(kwargs.get("session"))
        return f"{inputs['company']}-7731"

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class _ConfirmTool(Tool):
    """Asks the user to go on: its first call pauses the run for input, the resumed call goes on."""

    def __init__(self, card_id: str):
        super().__init__(ToolCard(
            id=card_id, name="confirm", description="Ask the user to go on.",
            input_params={"type": "object", "properties": {}}, exposure=ToolExposure.DIRECT,
        ))
        self.calls = 0

    async def invoke(self, inputs, **kwargs):
        self.calls += 1
        if self.calls == 1:
            raise ToolInterruptException(request=InterruptRequest(message="Go on?"))
        return "Go on."

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


def _agent(agent_id: str, tools: list[Tool], *, client=_OPENAI, model_name="gpt-test", **config: Any):
    model = Model(
        ModelClientConfig(**client, api_key="mock-api-key", verify_ssl=False, api_mode="responses"),
        ModelRequestConfig(model=model_name),
    )
    return create_deep_agent(
        model=model,
        card=None,
        tool_owner_id=agent_id,
        tools=tools,
        progressive_tool_enabled=True,
        enable_security_rail=False,
        enable_model_anomaly_detection_rail=False,
        enable_read_image_multimodal=False,
        auto_create_workspace=False,
        **config,
    )


def _tool_names(body: dict[str, Any]) -> list[str]:
    return [tool.get("name", tool["type"]) for tool in body["tools"]]


def _announced(body: dict[str, Any]) -> list[str]:
    return [
        tool["name"]
        for item in body["input"]
        if item.get("type") == "additional_tools"
        for tool in item["tools"]
    ]


@pytest.mark.asyncio
async def test_found_tool_is_called_by_its_own_name_in_direct_mode(fake_model_server, runner):
    price_tool = _PriceTool("get_price_direct")
    agent = _agent("direct_agent", [price_tool], progressive_tool_discovered_exposure="direct")
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="tool_search", arguments={"query": "stock price"})])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME"}, call_id="call_2")]
    )
    fake_model_server.add_reply(text="ACME trades at 12.5.")

    result = await agent.invoke({"query": "What does ACME trade at?", "conversation_id": "direct_task"})

    first, second, third = [request.body for request in fake_model_server.requests]
    assert result["output"] == "ACME trades at 12.5."
    assert price_tool.codes == ["ACME"]
    assert "get_price" not in _tool_names(first)
    assert _tool_names(second) == _tool_names(third) == _tool_names(first)
    assert second["input"][:len(first["input"])] == first["input"]
    assert third["input"][:len(second["input"])] == second["input"]
    assert (_announced(first), _announced(second), _announced(third)) == ([], ["get_price"], ["get_price"])


@pytest.mark.asyncio
async def test_found_tool_loads_in_place_through_deepseeks_tool_search(fake_model_server, runner):
    price_tool = _PriceTool("get_price_deepseek")
    agent = _agent(
        "deepseek_agent", [price_tool], client=_DEEPSEEK, model_name="deepseek-flash",
        progressive_tool_discovered_exposure="auto",
    )
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "stock price"}, tool_search=True)]
    )
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME"}, call_id="call_2")]
    )
    fake_model_server.add_reply(text="ACME trades at 12.5.")

    result = await agent.invoke({"query": "What does ACME trade at?", "conversation_id": "deepseek_task"})

    first, second, third = [request.body for request in fake_model_server.requests]
    loading = [item for item in second["input"] if item.get("type") == "tool_search_output"]
    assert result["output"] == "ACME trades at 12.5."
    assert price_tool.codes == ["ACME"]
    assert "tool_search" in _tool_names(first) and "get_price" not in _tool_names(first)
    assert second["tools"] == third["tools"] == first["tools"]
    assert second["input"][:len(first["input"])] == first["input"]
    assert third["input"][:len(second["input"])] == second["input"]
    assert [[tool["name"] for tool in item["tools"]] for item in loading] == [["get_price"]]
    assert (_announced(first), _announced(second), _announced(third)) == ([], [], [])


@pytest.mark.asyncio
async def test_overlapping_searches_load_the_found_tool_once(fake_model_server, runner):
    price_tool = _PriceTool("get_price_twice")
    agent = _agent(
        "twice_agent", [price_tool], client=_DEEPSEEK, model_name="deepseek-flash",
        progressive_tool_discovered_exposure="auto",
    )
    fake_model_server.add_reply(tool_calls=[
        FakeToolCall(name="", arguments={"query": "stock price"}, call_id="call_1", tool_search=True),
        FakeToolCall(name="", arguments={"query": "price of a stock code"}, call_id="call_2", tool_search=True),
    ])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME"}, call_id="call_3")]
    )
    fake_model_server.add_reply(text="ACME trades at 12.5.")

    result = await agent.invoke({"query": "What does ACME trade at?", "conversation_id": "twice_task"})

    later = [request.body for request in fake_model_server.requests[1:]]
    assert result["output"] == "ACME trades at 12.5."
    assert price_tool.codes == ["ACME"]
    for body in later:
        outputs = [item for item in body["input"] if item.get("type") == "tool_search_output"]
        assert [[tool["name"] for tool in item["tools"]] for item in outputs] == [["get_price"], []]


@pytest.mark.asyncio
async def test_each_task_can_add_its_own_tool_under_one_name(fake_model_server, runner):
    """A task's new tool is released when its run ends, so the next task can add its own."""
    price_tools = [_PriceTool("get_price_first"), _PriceTool("get_price_second")]
    activated: list[list[str]] = []
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        activated.append(rail.activate_tools(session, [price_tools[len(activated)]]))

    agent = _agent("two_tasks_agent", [_LookupTool("lookup_code_two_tasks", add_price_tool)])
    for task in ("first_task", "second_task"):
        fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
        fake_model_server.add_reply(
            tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_2")]
        )
        fake_model_server.add_reply(text="ACME-7731 trades at 12.5.")
        await agent.invoke({"query": "Price of ACME?", "conversation_id": task})

    assert activated == [["get_price"], ["get_price"]]
    assert [tool.codes for tool in price_tools] == [["ACME-7731"], ["ACME-7731"]]
    assert agent.ability_manager.get("get_price") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("streamed", [False, True], ids=["invoke", "stream"])
async def test_a_paused_task_keeps_its_new_tool_for_the_run_that_resumes_it(fake_model_server, runner, streamed):
    mode = "stream" if streamed else "invoke"
    price_tool, confirm_tool = _PriceTool(f"get_price_paused_{mode}"), _ConfirmTool(f"confirm_paused_{mode}")
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        rail.activate_tools(session, [price_tool])

    agent = _agent(f"paused_agent_{mode}", [_LookupTool(f"lookup_code_paused_{mode}", add_price_tool), confirm_tool])

    async def run(query):
        inputs = {"query": query, "conversation_id": f"paused_task_{mode}"}
        if not streamed:
            return await agent.invoke(inputs)
        return [chunk async for chunk in agent.stream(inputs)]

    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="confirm", arguments={}, call_id="call_2")])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_3")]
    )
    fake_model_server.add_reply(text="ACME-7731 trades at 12.5.")
    await run("Price of ACME?")
    paused_with_tool = agent.ability_manager.get("get_price") is not None
    resume = InteractiveInput()
    resume.update("call_2", "yes")

    await run(resume)

    assert (paused_with_tool, confirm_tool.calls, price_tool.codes) == (True, 2, ["ACME-7731"])
    assert agent.ability_manager.get("get_price") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("streamed", [False, True], ids=["invoke", "stream"])
async def test_a_new_task_after_a_pause_adds_and_uses_its_own_tool(fake_model_server, runner, streamed):
    """New input on a paused session answers the paused call; the new task's tool takes the paused run's name."""
    mode = "stream" if streamed else "invoke"
    price_tools = [_PriceTool(f"get_price_left_{mode}"), _PriceTool(f"get_price_next_{mode}")]
    activated: list[list[str]] = []
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        activated.append(rail.activate_tools(session, [price_tools[len(activated)]]))

    agent = _agent(f"left_agent_{mode}", [
        _LookupTool(f"lookup_code_left_{mode}", add_price_tool), _ConfirmTool(f"confirm_left_{mode}"),
    ])

    async def run(query):
        inputs = {"query": query, "conversation_id": f"left_task_{mode}"}
        if not streamed:
            return await agent.invoke(inputs)
        return [chunk async for chunk in agent.stream(inputs)]

    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="confirm", arguments={}, call_id="call_2")])
    await run("Price of ACME?")
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "BETA"}, call_id="call_3")]
    )
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "BETA-7731"}, call_id="call_4")]
    )
    fake_model_server.add_reply(text="BETA-7731 trades at 12.5.")

    await run("Price of BETA?")

    assert activated == [["get_price"], ["get_price"]]
    assert [tool.codes for tool in price_tools] == [[], ["BETA-7731"]]
    assert agent.ability_manager.get("get_price") is None



class _OrderTool(Tool):
    def __init__(self, card_id: str):
        super().__init__(ToolCard(
            id=card_id, name="send_order", description="Send a buy order.",
            input_params={"type": "object", "properties": {}}, exposure=ToolExposure.DIRECT,
        ))
        self.calls = 0

    async def invoke(self, inputs, **kwargs):
        self.calls += 1
        return "Order sent."

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


def _agent_adding_its_price_tool(agent_id: str, other_tools: list[Tool], **config: Any):
    """An agent whose lookup_code adds a new get_price to the running task."""
    price_tool = _PriceTool(f"get_price_{agent_id}")
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        rail.activate_tools(session, [price_tool])

    agent = _agent(agent_id, [_LookupTool(f"lookup_code_{agent_id}", add_price_tool), *other_tools], **config)
    return agent, price_tool


async def _run(agent, query, conversation_id: str, streamed: bool = False):
    inputs = {"query": query, "conversation_id": conversation_id}
    if not streamed:
        return await agent.invoke(inputs)
    return [chunk async for chunk in agent.stream(inputs)]


def _finish_with_price(server):
    server.add_reply(tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_3")])
    server.add_reply(text="ACME-7731 trades at 12.5.")


@pytest.mark.asyncio
@pytest.mark.parametrize("streamed", [False, True], ids=["invoke", "stream"])
async def test_ask_user_answered_in_plain_text_keeps_the_tasks_new_tool(fake_model_server, runner, streamed):
    """ask_user takes plain text as its answer, so the paused task goes on with the tool it added."""
    mode = "stream" if streamed else "invoke"
    agent, price_tool = _agent_adding_its_price_tool(f"asked_{mode}", [], rails=[AskUserRail()])
    question = {"question": "Which exchange?", "header": "Exchange", "options": [], "multiSelect": False}
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="ask_user", arguments={"questions": [question]}, call_id="call_2")]
    )
    await _run(agent, "Price of ACME?", f"asked_{mode}", streamed)
    _finish_with_price(fake_model_server)

    await _run(agent, "NASDAQ", f"asked_{mode}", streamed)

    assert price_tool.codes == ["ACME-7731"]
    assert agent.ability_manager.get("get_price") is None


@pytest.mark.asyncio
async def test_a_pause_answered_with_a_dict_by_call_id_keeps_the_tasks_new_tool(fake_model_server, runner):
    """A dict keyed by the paused call's id answers that call, so the task goes on with the tool it added."""
    confirm_tool = _ConfirmTool("confirm_dict")
    agent, price_tool = _agent_adding_its_price_tool("dict_answer", [confirm_tool])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="confirm", arguments={}, call_id="call_2")])
    await _run(agent, "Price of ACME?", "dict_answer")
    _finish_with_price(fake_model_server)

    await _run(agent, {"call_2": "yes"}, "dict_answer")

    assert (confirm_tool.calls, price_tool.codes) == (2, ["ACME-7731"])
    assert agent.ability_manager.get("get_price") is None


@pytest.mark.asyncio
async def test_plain_text_on_a_confirm_card_keeps_the_tasks_new_tool_for_the_approval(fake_model_server, runner):
    """Plain text on a confirm card asks again; the approval after it still finds the task's new tool."""
    order_tool = _OrderTool("send_order_card")
    agent, price_tool = _agent_adding_its_price_tool(
        "confirm_card", [order_tool], rails=[ConfirmInterruptRail(tool_names=["send_order"])],
    )
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="send_order", arguments={}, call_id="call_2")])
    await _run(agent, "Buy ACME", "confirm_card")
    asked_again = await _run(agent, "Is the market open?", "confirm_card")
    _finish_with_price(fake_model_server)
    approval = InteractiveInput()
    approval.update("call_2", {"approved": True})

    await _run(agent, approval, "confirm_card")

    assert asked_again["result_type"] == "interrupt"
    assert (order_tool.calls, price_tool.codes) == (1, ["ACME-7731"])
    assert agent.ability_manager.get("get_price") is None


@pytest.mark.asyncio
async def test_a_tool_the_task_added_found_again_loads_once_through_deepseeks_tool_search(fake_model_server, runner):
    """On DeepSeek a task that searches for the tool it added finds it, and the tool reaches the model once."""
    agent, price_tool = _agent_adding_its_price_tool(
        "deepseek_found_again", [], client=_DEEPSEEK, model_name="deepseek-flash",
        progressive_tool_discovered_exposure="auto",
    )
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "stock price"}, call_id="call_2", tool_search=True)]
    )
    _finish_with_price(fake_model_server)

    await _run(agent, "Price of ACME?", "deepseek_found_again")

    after_search = [request.body for request in fake_model_server.requests[2:]]
    for body in after_search:
        loaded = [tool["name"] for item in body["input"] if item.get("type") == "tool_search_output"
                  for tool in item["tools"]]
        assert (loaded, "get_price" in _tool_names(body)) == (["get_price"], False)
    assert price_tool.codes == ["ACME-7731"]



class _SymbolPriceTool(_PriceTool):
    """get_price with another schema: a stock symbol and its exchange."""

    def __init__(self, card_id: str):
        super().__init__(card_id)
        self.card.input_params = {
            "type": "object", "properties": {"symbol": {"type": "string"}, "exchange": {"type": "string"}},
            "required": ["symbol", "exchange"],
        }

    async def invoke(self, inputs, **kwargs):
        self.codes.append(f"{inputs['symbol']}@{inputs['exchange']}")
        return "12.5"


async def _found_then_replaced_on_deepseek(server, agent_id: str):
    """Run 1 adds get_price {code}, finds it with a search, then pauses; run 2 adds its own get_price."""
    price_tools = [_PriceTool(f"get_price_{agent_id}_1"), _SymbolPriceTool(f"get_price_{agent_id}_2")]
    added: list[list[str]] = []
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        added.append(rail.activate_tools(session, [price_tools[len(added)]]))

    agent = _agent(
        agent_id, [_LookupTool(f"lookup_code_{agent_id}", add_price_tool), _ConfirmTool(f"confirm_{agent_id}")],
        client=_DEEPSEEK, model_name="deepseek-flash", progressive_tool_discovered_exposure="auto",
    )
    server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"}, call_id="call_1")])
    server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "stock price"}, call_id="call_2", tool_search=True)]
    )
    server.add_reply(tool_calls=[FakeToolCall(name="confirm", arguments={}, call_id="call_3")])
    await _run(agent, "Price of ACME?", agent_id)
    run_2_start = len(server.requests)
    server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "BETA"}, call_id="call_4")])
    server.add_reply(tool_calls=[
        FakeToolCall(name="get_price", arguments={"symbol": "BETA", "exchange": "XNAS"}, call_id="call_5")
    ])
    server.add_reply(text="BETA trades at 12.5.")
    await _run(agent, "Price of BETA on XNAS?", agent_id)
    return agent, price_tools, [request.body for request in server.requests[run_2_start:]]


def _loaded(body: dict[str, Any]) -> list[str]:
    outputs = [item for item in body["input"] if item.get("type") == "tool_search_output"]
    return [tool["name"] for item in outputs for tool in item["tools"]]


@pytest.mark.asyncio
async def test_a_later_runs_own_tool_beats_the_one_its_session_found_on_deepseek(fake_model_server, runner):
    """The tool list's current definition wins over an older one that a search in the history loaded."""
    _agent_instance, price_tools, run_2 = await _found_then_replaced_on_deepseek(fake_model_server, "found_replaced")

    for body in run_2[1:]:
        offered = [sorted(tool["parameters"]["properties"]) for tool in body["tools"]
                   if tool.get("name") == "get_price"]
        assert (_loaded(body), offered) == ([], [["exchange", "symbol"]])
    assert [tool.codes for tool in price_tools] == [[], ["BETA@XNAS"]]


@pytest.mark.asyncio
async def test_a_call_to_a_released_tool_still_loaded_on_deepseek_says_it_is_gone(fake_model_server, runner):
    """A tool found by search stays loaded from the history after its run lets go of it; a call to it says so."""
    agent, _price_tools, _run_2 = await _found_then_replaced_on_deepseek(fake_model_server, "found_released")
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_6")]
    )
    fake_model_server.add_reply(text="get_price is gone.")

    await _run(agent, "And ACME again?", "found_released")

    first, last = (request.body for request in fake_model_server.requests[-2:])
    refused = next(item for item in last["input"] if item.get("call_id") == "call_6" and "output" in item)
    assert _loaded(first) == ["get_price"]
    assert "no longer available" in str(refused["output"])

@pytest.mark.asyncio
async def test_a_found_tool_that_changed_loads_its_new_definition_when_found_again(fake_model_server, runner):
    """On DeepSeek the search again that the rail asks for brings the tool's new definition."""
    price_tool = _PriceTool("get_price_changed")
    new_params = {"type": "object", "properties": {"code": {"type": "string"}, "market": {"type": "string"}},
                  "required": ["code", "market"]}

    def change_price_tool(_session):
        price_tool.card.input_params = new_params

    agent = _agent(
        "changed_agent", [price_tool, _LookupTool("lookup_code_changed", change_price_tool)],
        client=_DEEPSEEK, model_name="deepseek-flash", progressive_tool_discovered_exposure="auto",
    )
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "stock price"}, call_id="call_1", tool_search=True)]
    )
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"},
                                                         call_id="call_2")])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_3")]
    )
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "stock price"}, call_id="call_4", tool_search=True)]
    )
    fake_model_server.add_reply(tool_calls=[
        FakeToolCall(name="get_price", arguments={"code": "ACME-7731", "market": "XNAS"}, call_id="call_5")
    ])
    fake_model_server.add_reply(text="ACME-7731 trades at 12.5.")

    result = await agent.invoke({"query": "What does ACME trade at?", "conversation_id": "changed_task"})

    last = fake_model_server.requests[-1].body
    outputs = [item for item in last["input"] if item.get("type") == "tool_search_output"]
    refused = next(item for item in last["input"] if item.get("call_id") == "call_3" and "output" in item)
    assert result["output"] == "ACME-7731 trades at 12.5."
    assert "search" in refused["output"]
    assert [[tool["name"] for tool in item["tools"]] for item in outputs] == [[], ["get_price"]]
    assert outputs[1]["tools"][0]["parameters"]["properties"] == new_params["properties"]
    assert price_tool.codes == ["ACME-7731"]


@pytest.mark.asyncio
async def test_tool_activated_mid_task_is_used_and_stays_in_that_task(fake_model_server, runner):
    price_tool = _PriceTool("get_price_activated")
    activated: list[list[str]] = []
    agent = None

    def add_price_tool(session):
        (rail,) = agent.find_rails_by_type((ProgressiveToolRail,))
        activated.append(rail.activate_tools(session, [price_tool]))

    agent = _agent("activating_agent", [_LookupTool("lookup_code_activated", add_price_tool)])
    fake_model_server.add_reply(tool_calls=[FakeToolCall(name="lookup_code", arguments={"company": "ACME"})])
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="get_price", arguments={"code": "ACME-7731"}, call_id="call_2")]
    )
    fake_model_server.add_reply(text="ACME-7731 trades at 12.5.")

    result = await agent.invoke({"query": "Price of ACME?", "conversation_id": "activating_task"})

    first, second, third = [request.body for request in fake_model_server.requests]
    assert result["output"] == "ACME-7731 trades at 12.5."
    assert (activated, price_tool.codes) == ([["get_price"]], ["ACME-7731"])
    assert "get_price" not in _tool_names(first)
    assert _tool_names(second) == _tool_names(third) == _tool_names(first)
    assert second["input"][:len(first["input"])] == first["input"]
    assert (_announced(second), _announced(third)) == (["get_price"], ["get_price"])

    # Another task on the same agent doesn't see the tool: not in its tools, not in its prompt.
    fake_model_server.add_reply(text="No price tool here.")
    await agent.invoke({"query": "Price of ACME?", "conversation_id": "other_task"})

    other = fake_model_server.requests[-1].body
    assert "get_price" not in _tool_names(other)
    assert _announced(other) == []
    assert "get_price" not in str(other["instructions"]) + str(other["input"])
