# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A ReActAgent run in Responses mode passes its session id to the model call.

The provider uses the id to reuse its prompt cache: the ChatGPT login gets cache
hits only with the ``session_id`` header. A real agent and the real model clients
run against the shared fake server. Which hosts the client sends the header to is
checked at client level; here the routes are OpenAI's own API host and the
ChatGPT login, where the header goes out.
"""

from __future__ import annotations

from typing import Callable

import pytest
import pytest_asyncio

from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig
from openjiuwen.core.kv_cache.kv_cache_metadata import team_member_cache_identity
from openjiuwen.core.runner import Runner
from openjiuwen.core.session.agent import Session, create_agent_session
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent, ReActAgentConfig
from openjiuwen.core.single_agent.schema.agent_card import AgentCard
from openjiuwen.extensions.external_provider.openai_auth.openai_account_auth import DEFAULT_OPENAI_ACCOUNT_BASE_URL
from tests.unit_tests.fixtures.fake_llm_servers import fake_model_server  # noqa: F401  (a fixture)

_ANSWER = "Hello there."


class _FakeOpenAIAccountAuthManager:
    """Stands in for the ChatGPT-login token store."""

    def resolve_access_token(self, *, force_refresh: bool = False) -> str:
        return "fake-access-token"


_CLIENT_CONFIGS: dict[str, Callable[[], ModelClientConfig]] = {
    "api_key_responses": lambda: ModelClientConfig(
        client_provider="OpenAI",
        api_key="mock-api-key",
        api_base="https://api.openai.com/v1",
        verify_ssl=False,
        api_mode="responses",
    ),
    "chatgpt_login": lambda: ModelClientConfig(
        client_provider="OpenAIAccount",
        api_key="",
        api_base=DEFAULT_OPENAI_ACCOUNT_BASE_URL,
        verify_ssl=False,
        openai_account_auth_manager=_FakeOpenAIAccountAuthManager(),
    ),
    # A Chat gateway that turns a session id into KV-cache affinity hints.
    "chat_affinity_gateway": lambda: ModelClientConfig(
        client_provider="AscendAffinity",
        api_key="mock-api-key",
        api_base="https://api.example.test/v1",
        verify_ssl=False,
        custom_headers={"X-Gateway-Token": "gateway"},
    ),
}


@pytest_asyncio.fixture
async def runner():
    await Runner.start()
    yield
    await Runner.stop()


def _agent(route: str) -> ReActAgent:
    agent = ReActAgent(card=AgentCard(id=f"session_header_agent_{route}"))
    agent.configure(ReActAgentConfig(model_name="gpt-test", max_iterations=2))
    agent.set_llm(Model(_CLIENT_CONFIGS[route](), ModelRequestConfig(model="gpt-test")))
    return agent


def _team_member_session(agent: ReActAgent) -> Session:
    session = create_agent_session(session_id="run-1", card=agent.card)
    session.set_team_cache_scope(team_id="team-1", agent_id="writer")
    return session


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("route", "make_session", "expected"),
    [
        pytest.param("api_key_responses", lambda agent: "run-1", "run-1", id="openai-host"),
        pytest.param("chatgpt_login", lambda agent: "run-1", "run-1", id="chatgpt-login"),
        # Team members share the runtime session id; each sends its own cache id.
        pytest.param(
            "chatgpt_login", _team_member_session, team_member_cache_identity("run-1", "team-1", "writer"),
            id="team-member",
        ),
    ],
)
async def test_responses_run_sends_its_session_id(fake_model_server, runner, route, make_session, expected):
    fake_model_server.add_reply(text=_ANSWER)

    agent = _agent(route)
    result = await Runner.run_agent(agent, {"query": "Hi"}, session=make_session(agent))

    assert result["output"] == _ANSWER
    headers = fake_model_server.requests[-1].headers
    assert headers.get("session_id") == expected
    assert headers.get("x-client-request-id") == expected


@pytest.mark.asyncio
async def test_session_id_that_is_no_header_value_is_left_out(fake_model_server, runner):
    fake_model_server.add_reply(text=_ANSWER)

    result = await Runner.run_agent(_agent("chatgpt_login"), {"query": "Hi"}, session="会话-1")

    assert result["output"] == _ANSWER
    assert "session_id" not in fake_model_server.requests[-1].headers


@pytest.mark.asyncio
async def test_chat_run_gets_no_session_id(fake_model_server, runner):
    """Guard: Chat requests stay as they were, with no affinity hint and no session header."""
    fake_model_server.add_reply(text=_ANSWER)

    result = await Runner.run_agent(_agent("chat_affinity_gateway"), {"query": "Hi"}, session="run-1")

    assert result["output"] == _ANSWER
    request = fake_model_server.requests[-1]
    assert "agent_hint" not in request.body
    assert "session_id" not in request.headers
