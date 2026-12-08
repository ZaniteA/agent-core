# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A tool added mid-task is announced where it appeared, so each request starts as the one before."""

from __future__ import annotations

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
from openjiuwen.core.foundation.llm.utils import responses_utils
from openjiuwen.core.foundation.llm.utils.responses_items import saved_reply_items
from openjiuwen.core.foundation.llm.utils.responses_plan import resolve_request_plan
from openjiuwen.core.foundation.llm.utils.responses_tool_layout import tool_layout_note
from openjiuwen.core.foundation.llm.utils.responses_utils import build_request_body
from tests.unit_tests.fixtures.fake_llm_servers import fake_model_server  # noqa: F401  (a fixture)

_MODEL = "gpt-5.6-luna"
_CONFIG = ModelClientConfig(
    client_provider="OpenAI", api_key="mock-api-key", api_base="https://api.openai.com/v1", api_mode="responses"
)
_PLAN = resolve_request_plan(_CONFIG, model=_MODEL)


def _tool(name: str, description: str = "") -> dict:
    return {
        "type": "function",
        "name": name,
        "description": description or f"The {name} tool.",
        "parameters": {"type": "object", "properties": {}},
    }


LOOKUP, PRICE, NEWS, CHART = _tool("lookup_code"), _tool("get_price"), _tool("get_news"), _tool("draw_chart")


class _Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, message: str, *args) -> None:
        self.lines.append(message % args)

    def __getattr__(self, name: str):
        return lambda *args, **kwargs: None


def _task(rounds: list[list[dict]], *, keep_note=lambda round_number, note: note, origin=_PLAN.origin):
    """Run one request per round; each reply calls a tool and saves the note on how its request sent tools."""
    history = [UserMessage(content="Find the stock code of ACME, then its price.")]
    bodies = []
    for number, tools in enumerate(rounds, start=1):
        body = build_request_body(model=_MODEL, messages=history, tools=tools, plan=_PLAN)
        bodies.append(body)
        note = keep_note(number, tool_layout_note(body))
        saved = saved_reply_items([], origin=origin, reasoning_tokens=0, tool_layout=note)
        call = ToolCall(id=f"call_{number}", type="function", name=tools[0]["name"], arguments="{}")
        history.append(AssistantMessage(content="", tool_calls=[call], metadata={"responses_items": saved}))
        history.append(ToolMessage(content=f"Result {number}.", tool_call_id=f"call_{number}"))
    return bodies


def _top(body: dict) -> list[str]:
    return [tool["name"] for tool in body.get("tools", [])]


def _announced(body: dict) -> list[tuple[int, list[str]]]:
    """(position in the input, tool names) for each additional_tools item."""
    return [
        (index, [tool["name"] for tool in item["tools"]])
        for index, item in enumerate(body["input"])
        if item.get("type") == "additional_tools"
    ]


@pytest.mark.parametrize(("rounds", "top", "announced"), [
    pytest.param([[LOOKUP], [LOOKUP]], ["lookup_code"], [], id="unchanged"),
    # Input: the question, then each reply's call and its result.
    pytest.param([[LOOKUP], [LOOKUP, PRICE]], ["lookup_code"], [(3, ["get_price"])], id="one_added"),
    pytest.param(
        [[LOOKUP], [LOOKUP, PRICE], [LOOKUP, PRICE, NEWS]],
        ["lookup_code"],
        [(3, ["get_price"]), (6, ["get_news"])],
        id="added_twice",
    ),
    pytest.param([[LOOKUP, NEWS], [LOOKUP, PRICE, NEWS]], ["lookup_code", "get_news"], [(3, ["get_price"])],
                 id="inserted_mid_list"),
    pytest.param([[LOOKUP, PRICE], [PRICE, LOOKUP]], ["lookup_code", "get_price"], [], id="reordered"),
])
def test_layout_keeps_what_was_sent_and_announces_the_rest(monkeypatch, rounds, top, announced):
    log = _Log()
    monkeypatch.setattr(responses_utils, "logger", log)

    bodies = _task(rounds)

    for before, after in zip(bodies, bodies[1:]):
        assert after["tools"] == before["tools"]
        assert after["instructions"] == before["instructions"]
        assert after["input"][:len(before["input"])] == before["input"]
    assert (_top(bodies[-1]), _announced(bodies[-1])) == (top, announced)
    definitions = {tool["name"]: tool for round_tools in rounds for tool in round_tools}
    for index, names in announced:
        item = {"type": "additional_tools", "role": "developer", "tools": [definitions[name] for name in names]}
        assert bodies[-1]["input"][index] == item
    assert log.lines == [
        f"Responses request announces tools added mid-task: {', '.join(names)}" for _, names in announced
    ]


def _drop_note(round_number: int, note: dict):
    return None if round_number == 1 else note


@pytest.mark.parametrize(("rounds", "options", "reason"), [
    pytest.param([[LOOKUP, PRICE], [LOOKUP]], {}, "tools were removed: get_price", id="removed"),
    pytest.param([[LOOKUP], [_tool("lookup_code", "Changed.")]], {}, "a tool's definition changed", id="changed"),
    pytest.param([[LOOKUP], [LOOKUP, PRICE]], {"keep_note": _drop_note},
                 "no earlier reply notes how its tools were sent", id="lost_note"),
    pytest.param([[LOOKUP], [LOOKUP, PRICE]], {"origin": {**_PLAN.origin, "model": "gpt-5.6-mini"}},
                 "the last reply came from another provider, host or model", id="other_origin"),
])
def test_layout_resets_to_the_full_list(monkeypatch, rounds, options, reason):
    log = _Log()
    monkeypatch.setattr(responses_utils, "logger", log)

    bodies = _task(rounds, **options)

    assert _top(bodies[-1]) == [tool["name"] for tool in rounds[-1]]
    assert _announced(bodies[-1]) == []
    assert log.lines == [f"Responses request sends the whole tool list at the top again: {reason}."]


def test_layout_resets_when_a_context_cut_drops_an_announcement(monkeypatch):
    """An earlier reply that an announcement went with is gone, so the history no longer matches the last note.

    A cut of the last reply only is no reset: the tools it announced are announced again at the end.
    """
    log = _Log()
    monkeypatch.setattr(responses_utils, "logger", log)
    history = [UserMessage(content="Go.")]
    for number, tools in enumerate([[LOOKUP], [LOOKUP, PRICE], [LOOKUP, PRICE]], start=1):
        body = build_request_body(model=_MODEL, messages=history, tools=tools, plan=_PLAN)
        saved = saved_reply_items([], origin=_PLAN.origin, reasoning_tokens=0, tool_layout=tool_layout_note(body))
        history.append(AssistantMessage(content=f"Step {number}.", metadata={"responses_items": saved}))
    # A context window replaces reply 2, which the announcement of get_price went with, by a summary.
    history[2] = AssistantMessage(content="Summary.")

    body = build_request_body(model=_MODEL, messages=history, tools=[LOOKUP, PRICE], plan=_PLAN)
    after_last_cut = build_request_body(model=_MODEL, messages=history[:3], tools=[LOOKUP, PRICE], plan=_PLAN)

    assert (_top(body), _announced(body)) == (["lookup_code", "get_price"], [])
    assert log.lines[-2:] == [
        "Responses request sends the whole tool list at the top again: "
        "an earlier announcement is no longer in the history.",
        "Responses request announces tools added mid-task: get_price",
    ]
    assert (_top(after_last_cut), _announced(after_last_cut)) == (["lookup_code"], [(3, ["get_price"])])


@pytest.mark.asyncio
async def test_refused_announcement_is_sent_again_with_the_tools_at_the_top(fake_model_server):
    """A model that refuses the item gets the same tools at the end of the top-level list, then from the start."""
    fake_model_server.add_error(400, "Invalid value: 'additional_tools'. Supported values are: 'message', ...")
    model = Model(_CONFIG.model_copy(update={"verify_ssl": False}), ModelRequestConfig(model=_MODEL))
    first = build_request_body(model=_MODEL, messages="Go.", tools=[LOOKUP], plan=_PLAN)
    saved = saved_reply_items([], origin=_PLAN.origin, reasoning_tokens=0, tool_layout=tool_layout_note(first))
    history = [UserMessage(content="Go."), AssistantMessage(content="Done.", metadata={"responses_items": saved})]

    for _ in range(2):
        await model.invoke(history, tools=[LOOKUP, PRICE])

    sent = [request.body for request in fake_model_server.requests]
    assert [(_top(body), _announced(body)) for body in sent] == [
        (["lookup_code"], [(2, ["get_price"])]),  # refused
        (["lookup_code", "get_price"], []),  # sent again
        (["lookup_code", "get_price"], []),  # this model's next request
    ]
