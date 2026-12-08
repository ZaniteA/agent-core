# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The CLI renderer drops a restarted model answer and shows one line for the restart."""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from openjiuwen.core.session.stream import OutputSchema
from openjiuwen.harness.cli.ui.renderer import render_stream


def _frame(frame_type: str, **payload) -> OutputSchema:
    return OutputSchema(type=frame_type, index=0, payload=payload)


async def _stream(*frames: OutputSchema):
    for frame in frames:
        yield frame


def _restart(reason: str) -> OutputSchema:
    return _frame("llm_stream_restart", reason=reason, retry=1, result_type="answer")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reason", "line"),
    [("connection_lost", "connection lost, retrying"), ("missing_closing_event", "answer interrupted, retrying")],
)
async def test_a_restart_drops_the_partial_answer_and_shows_one_line(reason, line):
    console = Console(file=io.StringIO(), width=120)
    frames = (
        _frame("llm_output", content="Sunny in"),
        _restart(reason),
        _frame("llm_output", content="Sunny in Paris."),
        _frame("answer", output="Sunny in Paris.", result_type="answer"),
    )

    result = await render_stream(_stream(*frames), console)

    assert result.text == "Sunny in Paris."
    assert console.file.getvalue().count(line) == 1


@pytest.mark.asyncio
async def test_a_restart_keeps_the_answers_before_it():
    console = Console(file=io.StringIO(), width=120)
    frames = (
        _frame("llm_output", content="Let me check. "),
        _frame("message", content="checking the weather"),
        _frame("llm_output", content="Sunny"),
        _restart("connection_lost"),
        _frame("llm_output", content="Sunny in Paris."),
    )

    result = await render_stream(_stream(*frames), console)

    assert result.text == "Let me check. Sunny in Paris."
