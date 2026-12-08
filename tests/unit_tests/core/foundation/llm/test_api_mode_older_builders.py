# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Builders that make a model from ``model_info`` put ``api_mode`` in the client config, not the request."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from openjiuwen.core.application.llm_agent.llm_controller import LLMController
from openjiuwen.core.application.workflow_agent.workflow_event_handler import IntentDetector
from openjiuwen.core.common.utils.hash_util import generate_key
from openjiuwen.core.controller.legacy.utils import ReasonerUtils
from openjiuwen.core.foundation.llm import BaseModelInfo, ModelConfig
from openjiuwen.core.foundation.llm.model_clients.openai_model_client import OpenAIModelClient
from openjiuwen.core.foundation.llm.model_clients.responses_model_client import ResponsesModelClient
from openjiuwen.core.foundation.llm.schema.config import LLMApiMode
from openjiuwen.core.foundation.llm.schema.mode_info import split_api_mode
from openjiuwen.core.runner import Runner
from openjiuwen.core.single_agent.legacy.react_agent import LegacyReActAgent


def test_split_api_mode_takes_api_mode_out_of_the_extras() -> None:
    extras = {"api_mode": "responses", "reasoning_effort": "high"}
    assert split_api_mode(extras) == ("responses", {"reasoning_effort": "high"})
    # The caller's dict is left as it was.
    assert extras == {"api_mode": "responses", "reasoning_effort": "high"}
    assert split_api_mode({"reasoning_effort": "high"}) == (None, {"reasoning_effort": "high"})
    assert split_api_mode(None) == (None, {})


async def _controller_model(model_config: ModelConfig):
    return await LLMController._get_model(SimpleNamespace(config=SimpleNamespace(model=model_config)))


async def _legacy_react_model(model_config: ModelConfig):
    return LegacyReActAgent._get_llm(SimpleNamespace(_llm=None, agent_config=SimpleNamespace(model=model_config)))


_BUILDERS = [
    pytest.param(_controller_model, id="llm_controller"),
    pytest.param(IntentDetector.get_model, id="workflow_event_handler"),
    pytest.param(ReasonerUtils.get_model, id="controller_legacy_utils"),
    pytest.param(_legacy_react_model, id="legacy_react_agent"),
]


def _model_config(**extras) -> ModelConfig:
    # A key of its own per test: three of the builders share models through Runner.resource_mgr.
    return ModelConfig(
        model_provider="OpenAI",
        model_info=BaseModelInfo(
            api_key=f"sk-{uuid.uuid4().hex}",
            api_base="https://example.invalid/v1",
            model="test-model",
            **extras,
        ),
    )


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.asyncio
async def test_api_mode_in_model_info_chooses_the_responses_client(build) -> None:
    model_config = _model_config(api_mode="responses", reasoning_effort="high")
    try:
        model = await build(model_config)
    finally:
        Runner.resource_mgr.remove_model(model_id=generate_key(
            model_config.model_info.api_key, model_config.model_info.api_base, model_config.model_provider,
        ))

    assert model.model_client_config.api_mode == LLMApiMode.Responses
    assert isinstance(model._client, ResponsesModelClient)
    request_extras = model.model_config.model_extra or {}
    assert "api_mode" not in request_extras
    assert request_extras.get("reasoning_effort") == "high"


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.asyncio
async def test_model_info_without_api_mode_stays_on_chat(build) -> None:
    model_config = _model_config()
    try:
        model = await build(model_config)
    finally:
        Runner.resource_mgr.remove_model(model_id=generate_key(
            model_config.model_info.api_key, model_config.model_info.api_base, model_config.model_provider,
        ))

    assert model.model_client_config.api_mode is None
    assert type(model._client) is OpenAIModelClient
