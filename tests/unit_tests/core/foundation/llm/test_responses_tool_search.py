# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""DeepSeek's client-run tool search: found tools load in place, so each request starts as the one before."""

from __future__ import annotations

import json
from typing import Any

import pytest

from openjiuwen.core.foundation.llm import (
    AssistantMessage,
    Model,
    ModelClientConfig,
    ModelRequestConfig,
    ToolMessage,
    UserMessage,
)
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.llm.utils.responses_plan import request_origin, resolve_request_plan
from openjiuwen.core.foundation.llm.utils.responses_utils import build_request_body, parse_response
from openjiuwen.core.foundation.tool import ToolInfo, ToolSearchInfo
from tests.unit_tests.fixtures.fake_llm_servers import (  # noqa: F401  (fake_model_server is a fixture)
    FakeToolCall,
    fake_model_server,
)

_DEEPSEEK = {"client_provider": "DeepSeek", "api_key": "mock-api-key", "api_base": "https://api.deepseek.com"}
_OPENAI = {"client_provider": "OpenAI", "api_key": "mock-api-key", "api_base": "https://api.openai.com/v1"}
_QUERY = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
_SEARCH = ToolSearchInfo(name="tool_search", description="Find tools by what they do.", parameters=_QUERY)
_RELAY = ToolInfo(name="tool_call", description="Run a found tool.", parameters={"type": "object"})
_PRICE = {"name": "get_price", "description": "Latest price of a stock code.", "parameters": {"type": "object"}}
_NEWS = {"name": "get_news", "description": "Latest news on a stock code.", "parameters": {"type": "object"}}
_NEW_PRICE = {**_PRICE, "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}}}
_NATIVE = {"type": "tool_search", "execution": "client", "description": "Find tools by what they do.",
           "parameters": _QUERY}
_AS_FUNCTION = {"type": "function", "name": "tool_search", "description": "Find tools by what they do.",
                "parameters": _QUERY}
_SEARCH_CALL = ToolCall(id="call_1", type="function", name="tool_search", arguments='{"query": "price"}')


def _config(client: dict[str, Any], **fields: Any) -> ModelClientConfig:
    return ModelClientConfig(**client, api_mode="responses", verify_ssl=False, **fields)


def _body(messages, tools, *, client=_DEEPSEEK, model="deepseek-flash", **fields: Any) -> dict:
    plan = resolve_request_plan(_config(client, **fields), model=model)
    return build_request_body(model=model, messages=messages, tools=tools, plan=plan)


def _searched(*more) -> list:
    """A task whose model searched once and loaded get_price, then ``more``."""
    return [
        UserMessage(content="What does ACME trade at?"),
        AssistantMessage(content="", tool_calls=[_SEARCH_CALL]),
        ToolMessage(content="1 tool matched.", tool_call_id="call_1", metadata={"loaded_tools": [_PRICE]}),
        *more,
    ]


@pytest.mark.parametrize(("client", "model", "fields", "search", "declared"), [
    pytest.param(_DEEPSEEK, "deepseek-flash", {}, _SEARCH, _NATIVE, id="deepseek_flash"),
    pytest.param(_DEEPSEEK, "deepseek-v4-pro", {}, _SEARCH, _AS_FUNCTION, id="other_deepseek_model"),
    pytest.param(_DEEPSEEK, "deepseek-flash", {"extensions": {"responses": {"tool_search": False}}}, _SEARCH,
                 _AS_FUNCTION, id="option_off_from_yaml"),
    pytest.param(_DEEPSEEK, "deepseek-flash", {}, ToolInfo(**_SEARCH.model_dump()), _AS_FUNCTION,
                 id="no_tool_search_marker"),
    pytest.param(_OPENAI, "gpt-5.6-luna", {}, _SEARCH, _AS_FUNCTION, id="openai"),
])
def test_tool_search_is_declared_natively_only_where_the_client_runs_it(client, model, fields, search, declared):
    body = _body("Find a price tool.", [search, _RELAY], client=client, model=model, **fields)

    assert body["tools"][0] == declared


def test_search_call_and_result_go_back_as_deepseek_items():
    price_call = ToolCall(id="call_2", type="function", name="get_price", arguments='{"code": "ACME"}')
    history = _searched(
        AssistantMessage(content="", tool_calls=[price_call]),
        ToolMessage(content="12.5", tool_call_id="call_2"),
    )

    # The rail offers get_price in the tool list too, once found.
    body = _body(history, [_SEARCH, _RELAY, ToolInfo(**_PRICE)])

    assert body["tools"] == [_NATIVE, {"type": "function", "name": "tool_call", "description": "Run a found tool.",
                                       "parameters": {"type": "object"}}]
    assert body["input"][1:] == [
        {"type": "tool_search_call", "call_id": "call_1", "execution": "client", "arguments": {"query": "price"}},
        {"type": "tool_search_output", "call_id": "call_1", "execution": "client",
         "tools": [{"type": "function", **_PRICE}]},
        {"type": "function_call", "call_id": "call_2", "name": "get_price", "arguments": '{"code": "ACME"}'},
        {"type": "function_call_output", "call_id": "call_2", "output": "12.5"},
    ]


def _search(call_id: str, query: str) -> ToolCall:
    return ToolCall(id=call_id, type="function", name="tool_search", arguments=json.dumps({"query": query}))


def _found(call_id: str, *tools: dict) -> ToolMessage:
    return ToolMessage(content=f"{len(tools)} tool(s) matched.", tool_call_id=call_id,
                       metadata={"loaded_tools": list(tools)})


@pytest.mark.parametrize(("history", "loaded"), [
    pytest.param(
        [UserMessage(content="Price and news of ACME?"),
         AssistantMessage(content="", tool_calls=[_search("call_1", "price"), _search("call_2", "stock")]),
         _found("call_1", _PRICE), _found("call_2", _PRICE, _NEWS)],
        [["get_price"], ["get_news"]], id="same_turn",
    ),
    pytest.param(
        [UserMessage(content="Price of ACME?"),
         AssistantMessage(content="", tool_calls=[_search("call_1", "price")]), _found("call_1", _PRICE),
         AssistantMessage(content="", tool_calls=[_search("call_2", "stock price")]), _found("call_2", _PRICE)],
        [["get_price"], []], id="later_turn",
    ),
])
def test_a_tool_loads_once_however_many_searches_find_it(history, loaded):
    """DeepSeek refuses a request that loads one name twice ("Tool names must be unique")."""
    body = _body(history, [_SEARCH])

    outputs = [item for item in body["input"] if item.get("type") == "tool_search_output"]
    assert [[tool["name"] for tool in item["tools"]] for item in outputs] == loaded


@pytest.mark.parametrize(("same_turn", "found_again", "loaded", "price_params"), [
    pytest.param(True, [_NEW_PRICE, _NEWS], [[], ["get_price", "get_news"]], _NEW_PRICE["parameters"],
                 id="changed_same_turn"),
    pytest.param(False, [_NEW_PRICE], [[], ["get_price"]], _NEW_PRICE["parameters"], id="changed_later_turn"),
    pytest.param(False, [_PRICE], [["get_price"], []], _PRICE["parameters"], id="same_definition_guard"),
])
def test_a_tool_found_again_loads_its_latest_definition(same_turn, found_again, loaded, price_params):
    """A changed tool moves to the later output, so the model sees only its new definition."""
    first, second = _search("call_1", "price"), _search("call_2", "stock price")
    if same_turn:
        searches = [AssistantMessage(content="", tool_calls=[first, second]), _found("call_1", _PRICE)]
    else:
        searches = [AssistantMessage(content="", tool_calls=[first]), _found("call_1", _PRICE),
                    AssistantMessage(content="", tool_calls=[second])]
    history = [UserMessage(content="Price and news of ACME?"), *searches, _found("call_2", *found_again)]

    body = _body(history, [_SEARCH])

    outputs = [item for item in body["input"] if item.get("type") == "tool_search_output"]
    assert [[tool["name"] for tool in item["tools"]] for item in outputs] == loaded
    assert [tool["parameters"] for item in outputs for tool in item["tools"] if tool["name"] == "get_price"] == [
        price_params
    ]


@pytest.mark.parametrize(("offered", "loaded", "top_level"), [
    pytest.param(_NEW_PRICE, [], [_NEW_PRICE["parameters"]], id="changed_since_the_search"),
    pytest.param(_PRICE, ["get_price"], [], id="same_definition_guard"),
])
def test_the_tool_lists_definition_beats_an_older_one_a_search_loaded(offered, loaded, top_level):
    """A tool offered with another definition than an earlier search loaded stays listed and leaves that output."""
    body = _body(_searched(), [_SEARCH, _RELAY, ToolInfo(**offered)])

    outputs = [item for item in body["input"] if item.get("type") == "tool_search_output"]
    assert [tool["name"] for item in outputs for tool in item["tools"]] == loaded
    assert [tool["parameters"] for tool in body["tools"] if tool.get("name") == "get_price"] == top_level

def test_a_search_result_goes_only_to_its_own_call():
    """A later call that reuses a search call's id gets its own result back as usual."""
    price_call = ToolCall(id="call_1", type="function", name="get_price", arguments='{"code": "ACME"}')
    history = _searched(
        AssistantMessage(content="", tool_calls=[price_call]),
        ToolMessage(content="12.5", tool_call_id="call_1"),
    )

    body = _body(history, [_SEARCH])

    assert body["input"][-2:] == [
        {"type": "function_call", "call_id": "call_1", "name": "get_price", "arguments": '{"code": "ACME"}'},
        {"type": "function_call_output", "call_id": "call_1", "output": "12.5"},
    ]


def test_reasoning_goes_back_just_before_a_tool_search_call():
    origin = request_origin(_config(_DEEPSEEK), model="deepseek-flash")
    reasoning = {"type": "reasoning", "id": "rs_1", "summary": [],
                 "content": [{"type": "reasoning_text", "text": "I need a price tool."}]}
    search_item = {"type": "tool_search_call", "id": "tsc_1", "call_id": "call_1", "execution": "client",
                   "status": "completed", "arguments": {"query": "price"}}
    saved = {"version": 1, "origin": origin, "reasoning_tokens": 6, "items": [reasoning, search_item]}
    history = _searched()
    history[1] = history[1].model_copy(update={"metadata": {"responses_items": saved}})

    body = _body(history, [_SEARCH])

    assert [item.get("type") for item in body["input"][1:]] == ["reasoning", "tool_search_call", "tool_search_output"]
    assert body["input"][1]["content"] == reasoning["content"]


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["invoke", "stream"])
async def test_reply_tool_search_call_comes_back_as_a_call_of_the_declared_tool(fake_model_server, stream):
    fake_model_server.add_reply(
        tool_calls=[FakeToolCall(name="", arguments={"query": "price"}, call_id="call_7", tool_search=True)]
    )
    model = Model(_config(_DEEPSEEK), ModelRequestConfig(model="deepseek-flash"))

    if stream:
        message = None
        async for chunk in model.stream("What does ACME trade at?", tools=[_SEARCH]):
            message = message + chunk if message else chunk
    else:
        message = await model.invoke("What does ACME trade at?", tools=[_SEARCH])

    assert fake_model_server.requests[0].body["tools"] == [_NATIVE]
    assert [(call.id, call.name, call.arguments) for call in message.tool_calls] == [
        ("call_7", "tool_search", '{"query": "price"}')
    ]
    assert message.finish_reason == "tool_calls"
    # The saved items keep the item as it came.
    assert [item["type"] for item in message.metadata["responses_items"]["items"]] == ["tool_search_call"]


def test_a_whole_reply_reads_a_tool_search_call_too():
    payload = {"id": "resp_1", "status": "completed", "output": [
        {"type": "tool_search_call", "id": "tsc_1", "call_id": "call_7", "execution": "client",
         "status": "completed", "arguments": {"query": "price"}},
    ]}

    message = parse_response(payload, model_name="deepseek-flash", tool_search_name="tool_search")

    assert [(call.id, call.name, call.arguments) for call in message.tool_calls] == [
        ("call_7", "tool_search", '{"query": "price"}')
    ]
    assert message.finish_reason == "tool_calls"
