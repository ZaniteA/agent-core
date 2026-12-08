# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reasoning saved with a Responses reply is sent back, so every token counter counts it."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from openjiuwen.core.context_engine import StringLengthCounter, TiktokenCounter
from openjiuwen.core.context_engine.token.native_tokenizer_counter import NativeTokenizerCounter
from openjiuwen.core.context_engine.token.tiktoken_model_counter import TiktokenModelCounter
from openjiuwen.core.foundation.llm import AssistantMessage


class _HuggingFaceTokenizer:
    """Stands in for a ``tokenizer.json`` artifact: each character is one token."""

    def encode(self, text):
        return SimpleNamespace(ids=list(text))


class _TiktokenEncoding:
    """Stands in for a tiktoken artifact: each character is one token."""

    def encode(self, text, allowed_special=()):
        return list(text)


def _native_counter() -> NativeTokenizerCounter:
    counter = NativeTokenizerCounter.__new__(NativeTokenizerCounter)
    counter._tokenizer = _HuggingFaceTokenizer()
    return counter


def _tiktoken_model_counter() -> TiktokenModelCounter:
    counter = TiktokenModelCounter.__new__(TiktokenModelCounter)
    counter._encoding = _TiktokenEncoding()
    return counter


_COUNTERS = [
    pytest.param(StringLengthCounter, id="string_length"),
    pytest.param(TiktokenCounter, id="tiktoken"),
    pytest.param(_native_counter, id="native_tokenizer"),
    pytest.param(_tiktoken_model_counter, id="tiktoken_model"),
]


def _reply(*reasoning: dict, reasoning_tokens: int = 500) -> AssistantMessage:
    saved = {"version": 1, "origin": {}, "reasoning_tokens": reasoning_tokens, "items": list(reasoning)}
    return AssistantMessage(content="Done.", metadata={"responses_items": saved})


_TEXT = "Check the weather in Paris first. " * 5
_READABLE = {"type": "reasoning", "summary": [{"type": "summary_text", "text": _TEXT}]}
_SEALED_ONLY = {"type": "reasoning", "summary": [], "encrypted_content": "gAAAA-sealed"}


@pytest.mark.parametrize("make_counter", _COUNTERS)
def test_counters_add_the_readable_reasoning_and_the_tokens_of_sealed_only_reasoning(make_counter):
    counter = make_counter()
    plain = counter.count_messages([AssistantMessage(content="Done.")])

    readable = counter.count_messages([_reply(_READABLE)])
    sealed_only = counter.count_messages([_reply(_SEALED_ONLY)])

    assert readable - plain == counter.count(_TEXT)
    assert sealed_only - plain == 500
    # A value of a version agent-core doesn't read adds nothing.
    unknown = AssistantMessage(content="Done.", metadata={"responses_items": {"version": 2, "items": [_READABLE]}})
    assert counter.count_messages([unknown]) == plain
