# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Tool images go inside their call's ``function_call_output`` where the rules row or the option says so."""

from __future__ import annotations

import base64
import io
from typing import Any

import pytest
from PIL import Image

from openjiuwen.core.foundation.llm import AssistantMessage, ModelClientConfig, ToolMessage, UserMessage
from openjiuwen.core.foundation.llm.schema.message import OPENJIUWEN_TOOL_IMAGE_CALL_IDS_METADATA
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.llm.utils.responses_plan import resolve_request_plan
from openjiuwen.core.foundation.llm.utils.responses_utils import build_request_body


def _png() -> str:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 16), (10, 120, 200)).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


_PNG = _png()
_LABEL = "Image loaded from tool: camera.png"
_CALL = ToolCall(id="call_1", type="function", name="take_picture", arguments="{}")
# The picture message as ReActAgent stores it after the tool message.
_PICTURES = UserMessage(
    content=[{"type": "text", "text": _LABEL}, {"type": "image_url", "image_url": {"url": _PNG}}],
    metadata={OPENJIUWEN_TOOL_IMAGE_CALL_IDS_METADATA: {"1": "call_1"}},
)
_INSIDE = [
    {"type": "function_call_output", "call_id": "call_1", "output": [
        {"type": "input_text", "text": "Picture taken."},
        {"type": "input_text", "text": _LABEL},
        {"type": "input_image", "image_url": _PNG},
    ]},
]
_SEPARATE = [
    {"type": "function_call_output", "call_id": "call_1", "output": "Picture taken."},
    {"role": "user", "content": [{"type": "input_text", "text": _LABEL}, {"type": "input_image", "image_url": _PNG}]},
]

_ROWS = {
    "openai": {"client_provider": "OpenAI", "api_base": "https://api.openai.com/v1"},
    "chatgpt": {"client_provider": "OpenAIAccount", "api_base": "https://chatgpt.com/backend-api/codex"},
    "zhipu": {"client_provider": "OpenAI", "endpoint_profile": "zhipu", "api_base": "https://open.bigmodel.cn/api/v4"},
    "default": {"client_provider": "OpenAI", "api_base": "https://api.example.test/v1"},
}


def _input(row: str, messages: list, placement: str = "auto") -> list[dict[str, Any]]:
    config = ModelClientConfig(
        api_key="sk-test",
        api_mode="responses",
        extensions={"responses": {"tool_image_placement": placement}},
        **_ROWS[row],
    )
    body = build_request_body(model="gpt-test", messages=messages, plan=resolve_request_plan(config, model="gpt-test"))
    return [item for item in body["input"] if item.get("type") != "function_call"]


@pytest.mark.parametrize(
    ("row", "placement", "expected"),
    [
        ("openai", "auto", _INSIDE),
        ("chatgpt", "auto", _INSIDE),
        ("zhipu", "auto", _SEPARATE),
        ("default", "auto", _SEPARATE),
        ("zhipu", "inside", _INSIDE),
        ("openai", "separate", _SEPARATE),
    ],
)
def test_tool_images_go_inside_their_call_output_where_the_rules_allow_it(row, placement, expected):
    messages = [
        UserMessage(content="Take a picture."),
        AssistantMessage(content="", tool_calls=[_CALL]),
        ToolMessage(content="Picture taken.", tool_call_id="call_1"),
        _PICTURES,
    ]

    assert _input(row, messages, placement)[1:] == expected


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param([UserMessage(content="Take a picture."), _PICTURES], id="call_trimmed_from_the_window"),
        pytest.param(
            [
                AssistantMessage(content="", tool_calls=[_CALL]),
                ToolMessage(content="Picture taken.", tool_call_id="call_1"),
                UserMessage(content=_PICTURES.content),
            ],
            id="saved_before_the_call_ids",
        ),
    ],
)
def test_an_image_without_its_call_in_the_request_stays_in_a_user_message(messages):
    pictures = {"role": "user", "content": [
        {"type": "input_text", "text": _LABEL}, {"type": "input_image", "image_url": _PNG},
    ]}

    assert _input("openai", messages)[-1] == pictures
