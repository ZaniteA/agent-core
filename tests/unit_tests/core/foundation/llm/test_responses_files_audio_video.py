# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""PDFs, audio and video in a Responses request: natively where the rules row takes them, text or a note elsewhere.

Nothing is dropped: a provider that can't take a file gets its text (PDFs) or a note, and one that
can't take audio or video gets a note saying so.
"""

from __future__ import annotations

import base64
import threading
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
from openjiuwen.core.foundation.llm.utils import message_attachments
from openjiuwen.core.foundation.llm.utils.message_attachments import add_tool_attachments
from openjiuwen.core.foundation.llm.utils.responses_plan import resolve_request_plan
from openjiuwen.core.foundation.llm.utils.responses_utils import build_request_body
from openjiuwen.core.foundation.tool import make_tool_attachment, tool_output_with_attachments
from openjiuwen.core.foundation.tool.pdf_text import extract_pdf_text
from tests.unit_tests.fixtures.fake_llm_servers import fake_model_server  # noqa: F401  (a fixture)
from tests.unit_tests.fixtures.tiny_pdf import tiny_pdf

_PDF = tiny_pdf("The code is K7-QX2")
_PDF_URL = "data:application/pdf;base64," + base64.b64encode(_PDF).decode()
_PDF_TEXT = (
    "[File q3.pdf (application/pdf) shown as its text: this model can't take files here.]\n"
    "## Page 1\nThe code is K7-QX2"
)
_WAV = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(20)).decode()
_AUDIO_NOTE = "[Audio read_aloud.wav (audio/wav) not attached: this model can't take audio here.]"
_VIDEO_URL = "data:video/mp4;base64," + base64.b64encode(b"\x00\x00\x00\x18ftypmp42" + bytes(20)).decode()
_CALL = ToolCall(id="call_1", type="function", name="fetch_report", arguments="{}")

_ROWS = {
    "openai": {"client_provider": "OpenAI", "api_base": "https://api.openai.com/v1"},
    "chatgpt": {"client_provider": "OpenAIAccount", "api_base": "https://chatgpt.com/backend-api/codex"},
    "openrouter": {"client_provider": "OpenRouter", "api_base": "https://openrouter.ai/api/v1"},
    "zhipu": {"client_provider": "OpenAI", "endpoint_profile": "zhipu", "api_base": "https://open.bigmodel.cn/api/v1"},
    "dashscope": {"client_provider": "DashScope", "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1"},
    "moonshot": {"client_provider": "Moonshot", "api_base": "https://api.moonshot.ai/v1"},
    "deepseek": {"client_provider": "DeepSeek", "api_base": "https://api.deepseek.com"},
    "default": {"client_provider": "OpenAI", "api_base": "https://api.example.test/v1"},
}


def _input(row: str, messages: list, model: str = "gpt-test") -> list[dict[str, Any]]:
    config = ModelClientConfig(api_key="sk-test", api_mode="responses", **_ROWS[row])
    body = build_request_body(model=model, messages=messages, plan=resolve_request_plan(config, model=model))
    return [item for item in body["input"] if item.get("type") != "function_call"]


def _tool_turn() -> list:
    """A tool that returned a PDF and an audio clip, stored as ReActAgent stores it."""
    report = make_tool_attachment(_PDF, source="reports", source_path="/data/q3.pdf")
    clip = make_tool_attachment(_WAV, source="mcp", source_path="read_aloud", mime_type="audio/wav")
    message = ToolMessage(content="Report fetched.", tool_call_id="call_1")
    add_tool_attachments(message, tool_output_with_attachments("Report fetched.", [report, clip]))
    return [UserMessage(content="Fetch the report."), AssistantMessage(content="", tool_calls=[_CALL]), message]


@pytest.mark.parametrize("row", ["openai", "chatgpt", "openrouter"])
def test_tool_pdfs_go_inside_their_call_output_where_the_rules_allow_it(row):
    output = _input(row, _tool_turn())[-1]["output"]

    assert output == [
        {"type": "input_text", "text": f"Report fetched.\n\n{_AUDIO_NOTE}"},
        {"type": "input_text", "text": "File loaded from reports: /data/q3.pdf"},
        {"type": "input_file", "filename": "q3.pdf", "file_data": _PDF_URL},
    ]


@pytest.mark.parametrize("row", ["zhipu", "dashscope", "moonshot", "deepseek", "default"])
def test_tool_pdfs_go_as_their_text_elsewhere_and_audio_as_a_note(row):
    output = _input(row, _tool_turn())[-1]["output"]

    assert output == f"Report fetched.\n\n{_PDF_TEXT}\n\n{_AUDIO_NOTE}"


@pytest.mark.asyncio
async def test_a_refused_file_layout_is_retried_with_the_pdf_in_a_user_message(fake_model_server):
    """The tool-image layout retry also moves a PDF, with its label, out of the call output."""
    fake_model_server.add_error(400, "Invalid type for 'input[2].output': expected a string, but got an array instead.")
    fake_model_server.add_reply(text="K7-QX2.")
    config = ModelClientConfig(api_key="sk-test", api_mode="responses", verify_ssl=False, **_ROWS["openai"])

    await Model(config, ModelRequestConfig(model="gpt-test")).invoke(_tool_turn())

    retried = fake_model_server.requests[1].body["input"]
    assert retried[-2:] == [
        {"type": "function_call_output", "call_id": "call_1", "output": f"Report fetched.\n\n{_AUDIO_NOTE}"},
        {"role": "user", "content": [
            {"type": "input_text", "text": "File loaded from reports: /data/q3.pdf"},
            {"type": "input_file", "filename": "q3.pdf", "file_data": _PDF_URL},
        ]},
    ]


def test_a_pdf_whose_text_was_changed_since_stays_text():
    messages = _tool_turn()
    messages[-1].content = "Report fetched (shortened by a context processor)."

    assert _input("openai", messages)[-1]["output"] == "Report fetched (shortened by a context processor)."


_USER_FILE = {"type": "file", "file": {"filename": "q3.pdf", "file_data": _PDF_URL}}


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ("openai", {"type": "input_file", "filename": "q3.pdf", "file_data": _PDF_URL}),
        ("openrouter", {"type": "input_file", "filename": "q3.pdf", "file_data": _PDF_URL}),
        ("zhipu", {"type": "input_file", "file_data": base64.b64encode(_PDF).decode()}),
        ("deepseek", {"type": "input_text", "text": _PDF_TEXT}),
        ("default", {"type": "input_text", "text": _PDF_TEXT}),
    ],
)
def test_user_files_go_natively_where_accepted_and_as_text_elsewhere(row, expected):
    content = [{"type": "text", "text": "Summarise this."}, _USER_FILE]

    assert _input(row, [UserMessage(content=content)])[0]["content"] == [
        {"type": "input_text", "text": "Summarise this."},
        expected,
    ]


def test_a_user_pdf_is_read_once_and_only_its_text_is_kept(monkeypatch):
    message_attachments._PDF_TEXTS.clear()
    reads = []
    monkeypatch.setattr(
        message_attachments, "extract_pdf_text", lambda content: reads.append(content) or extract_pdf_text(content)
    )
    # base64 in lines, as base64.encodebytes gives it: the line breaks go, as in make_tool_image.
    in_lines = {"type": "file", "file": {"filename": "q3.pdf", "file_data": _PDF_URL[:40] + "\n" + _PDF_URL[40:]}}

    for _ in range(2):
        content = _input("default", [UserMessage(content=[in_lines])])[0]["content"]
        assert content == [{"type": "input_text", "text": _PDF_TEXT}]
    assert reads == [_PDF], "read once: every request resends the history"
    assert message_attachments._PDF_TEXTS.values() == ["## Page 1\nThe code is K7-QX2"], "no copy of the PDF"


@pytest.mark.asyncio
@pytest.mark.parametrize("call", ["invoke", "stream"])
async def test_a_user_pdf_is_read_off_the_event_loop(fake_model_server, monkeypatch, call):
    message_attachments._PDF_TEXTS.clear()
    threads = []
    monkeypatch.setattr(
        message_attachments,
        "extract_pdf_text",
        lambda content: threads.append(threading.get_ident()) or extract_pdf_text(content),
    )
    fake_model_server.add_reply(text="K7-QX2.")
    config = ModelClientConfig(api_key="sk-test", api_mode="responses", verify_ssl=False, **_ROWS["default"])
    model = Model(config, ModelRequestConfig(model="gpt-test"))
    messages = [UserMessage(content=[{"type": "text", "text": "Read the code."}, _USER_FILE])]

    if call == "invoke":
        await model.invoke(messages)
    else:
        [chunk async for chunk in model.stream(messages)]

    assert threads, "the PDF was read"
    assert threading.get_ident() not in threads, "the PDF was read on the event loop"
    assert fake_model_server.requests[0].body["input"][0]["content"][1] == {"type": "input_text", "text": _PDF_TEXT}


_USER_AUDIO = {"type": "input_audio", "input_audio": {"data": _WAV, "format": "wav"}}
_USER_VIDEO = {"type": "video_url", "video_url": {"url": _VIDEO_URL}}
_AUDIO_TAKEN_NOTE = "[Audio attachment (audio/wav) not attached: this model can't take audio here.]"
_VIDEO_TAKEN_NOTE = "[Video attachment (video/mp4) not attached: this model can't take video here.]"


@pytest.mark.parametrize(
    ("row", "model", "audio", "video"),
    [
        pytest.param(
            "openrouter", "google/gemini-3-flash",
            {"type": "input_audio", "input_audio": {"data": _WAV, "format": "wav"}},
            {"type": "input_video", "video_url": _VIDEO_URL},
            id="openrouter",
        ),
        pytest.param(
            "dashscope", "qwen3.8-omni-flash",
            {"type": "input_audio", "format": "wav", "data": f"data:audio/wav;base64,{_WAV}"},
            {"type": "input_video", "video_url": _VIDEO_URL},
            id="qwen_omni",
        ),
        pytest.param(
            "dashscope", "qwen3.8-flash",
            {"type": "input_text", "text": _AUDIO_TAKEN_NOTE},
            {"type": "input_text", "text": _VIDEO_TAKEN_NOTE},
            id="qwen_without_omni",
        ),
        pytest.param(
            "openai", "gpt-test",
            {"type": "input_text", "text": _AUDIO_TAKEN_NOTE},
            {"type": "input_text", "text": _VIDEO_TAKEN_NOTE},
            id="openai",
        ),
    ],
)
def test_user_audio_and_video_go_natively_where_accepted_and_as_a_note_elsewhere(row, model, audio, video):
    content = [{"type": "text", "text": "What is said and shown?"}, _USER_AUDIO, _USER_VIDEO]

    assert _input(row, [UserMessage(content=content)], model=model)[0]["content"] == [
        {"type": "input_text", "text": "What is said and shown?"},
        audio,
        video,
    ]


def test_image_links_become_a_note_where_only_base64_images_are_taken():
    content = [{"type": "image_url", "image_url": {"url": "https://example.com/cat.png"}}]

    assert _input("moonshot", [UserMessage(content=content)])[0]["content"] == [
        {"type": "input_text", "text": "[Image not attached: this model takes only base64 images, not links.]"},
    ]
    assert _input("openai", [UserMessage(content=content)])[0]["content"] == [
        {"type": "input_image", "image_url": "https://example.com/cat.png"},
    ]
