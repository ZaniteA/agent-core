# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Chat Completions settings in a Responses-mode request: translated, tried or never sent.

Responses mode reads the same model config and call keywords as Chat mode, so a request
can carry settings that only Chat Completions knows. Before the body is built:

- the old thinking switches (``reasoning_effort``, ``thinking``, ``enable_thinking`` and
  ``chat_template_kwargs.enable_thinking``) are read as a reasoning setting;
- ``max_completion_tokens`` is read as the output limit;
- ``thinking_budget``, ``thinking_strategy``, ``thinking.budget_tokens`` and ``n`` are
  dropped, since Responses has no such setting;
- KV-cache affinity fields and Chat mode's internal KV-cache keywords are never sent.

The fields in :data:`TRIED_FIELDS` are sent as given. The request fallback drops one for a
model once that model refuses it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from openjiuwen.core.foundation.llm.reasoning import UNSET_REASONING, is_reasoning_config_intent
from openjiuwen.core.foundation.llm.schema.config import ReasoningConfig

# Sent as given, then dropped for a model after it refuses them.
TRIED_FIELDS = (
    "seed",
    "logit_bias",
    "presence_penalty",
    "frequency_penalty",
    "prediction",
    "logprobs",
    "top_logprobs",
    "return_token_ids",
    "chat_template_kwargs",
)
# KV-cache affinity fields: the affinity gateway speaks Chat Completions only.
AFFINITY_FIELDS = ("parent_session_id", "turn_num", "agent_hint", "cache_salt", "cache_sharing")
# Keywords Chat mode reads for its KV-cache hooks and never sends; taken from call keywords only.
_CHAT_KV_KEYWORDS = (
    "kv_action",
    "target",
    "manage_request",
    "msg_start",
    "msg_end",
    "tools_start",
    "tools_end",
    "include_tools",
)
_THINKING_SWITCHES = ("reasoning_effort", "thinking", "enable_thinking")
_TEMPLATE_SWITCH = "chat_template_kwargs.enable_thinking"
# Responses returns one answer per request, so ``n`` has no Responses setting either.
_NO_RESPONSES_SETTING = ("thinking_budget", "thinking_strategy", "n")
_DISABLED_EFFORTS = {"none", "off"}
_TRUE_FLAGS = {"true", "1", "yes"}
_FALSE_FLAGS = {"false", "0", "no"}


@dataclass(frozen=True)
class ChatOnlySettings:
    """The Chat-only settings taken out of one Responses request, and the request without them.

    Attributes:
        call_kwargs: The call's keywords without them.
        call_extra_body: The call's ``extra_body`` without them. A value that is not a mapping
            is left as it is.
        config_extra: The model config's extra fields, its nested ``extra_body`` included,
            without them.
        switches: Thinking-switch values from the model config and the call; the call's win.
        call_switches: The thinking-switch values the call set.
        max_completion_tokens: The ``max_completion_tokens`` value; the call's wins.
        dropped: Settings removed because Responses has no such setting.
        affinity_fields_removed: Whether a KV-cache affinity field was removed.
    """

    call_kwargs: dict[str, Any]
    call_extra_body: Any
    config_extra: dict[str, Any]
    switches: dict[str, Any]
    call_switches: dict[str, Any]
    max_completion_tokens: Any
    dropped: tuple[str, ...]
    affinity_fields_removed: bool


def take_chat_only_settings(
    call_kwargs: Mapping[str, Any],
    call_extra_body: Any,
    config_extra: Mapping[str, Any],
    *,
    affinity_field: Optional[str] = None,
) -> ChatOnlySettings:
    """Take the Chat-only settings out of copies of the call keywords, call ``extra_body`` and config extras.

    The places count from weakest to strongest: the config's nested ``extra_body``, the
    config's extra fields, the call keywords, the call's ``extra_body``. A key set to None
    counts as not set, but is removed all the same. ``affinity_field`` is the configured
    ``extensions.kv_cache.affinity_field``, removed like the fixed affinity fields.
    """
    kwargs = {key: value for key, value in call_kwargs.items() if key not in _CHAT_KV_KEYWORDS}
    config = dict(config_extra)
    config_body = config.get("extra_body")
    if isinstance(config_body, Mapping):
        config_body = config["extra_body"] = dict(config_body)
    else:
        config_body = None
    call_body = dict(call_extra_body) if isinstance(call_extra_body, Mapping) else None
    affinity_fields = {*AFFINITY_FIELDS, *([affinity_field] if affinity_field else [])}

    switches: dict[str, Any] = {}
    call_switches: dict[str, Any] = {}
    dropped: list[str] = []
    affinity_fields_removed = False
    max_completion_tokens = None
    for place, from_call in ((config_body, False), (config, False), (kwargs, True), (call_body, True)):
        if place is None:
            continue
        found = _take_switches(place)
        switches.update(found)
        if from_call:
            call_switches.update(found)
        thinking = found.get("thinking")
        if isinstance(thinking, Mapping) and thinking.get("budget_tokens") is not None:
            dropped.append("thinking.budget_tokens")
        dropped.extend(key for key in _NO_RESPONSES_SETTING if place.pop(key, None) is not None)
        removed = [key for key in affinity_fields if place.pop(key, None) is not None]
        affinity_fields_removed = affinity_fields_removed or bool(removed)
        limit = place.pop("max_completion_tokens", None)
        if limit is not None:
            max_completion_tokens = limit

    return ChatOnlySettings(
        call_kwargs=kwargs,
        call_extra_body=call_body if call_body is not None else call_extra_body,
        config_extra=config,
        switches=switches,
        call_switches=call_switches,
        max_completion_tokens=max_completion_tokens,
        dropped=tuple(dict.fromkeys(dropped)),
        affinity_fields_removed=affinity_fields_removed,
    )


def choose_reasoning(call_reasoning: Any, config_reasoning: Any, settings: ChatOnlySettings) -> tuple[Any, bool]:
    """Pick the reasoning setting a Responses request plans.

    Strongest first: a raw ``reasoning`` dict, an old thinking switch, a ``ReasoningConfig``.
    The call's ``reasoning`` keyword beats the model config's, so when the call sets one only
    the call's switches count. Returns the setting, and whether a ``ReasoningConfig`` gave way
    to a switch.
    """
    if call_reasoning is not UNSET_REASONING:
        reasoning, switches = call_reasoning, settings.call_switches
    else:
        reasoning, switches = config_reasoning, settings.switches
    if not switches or (isinstance(reasoning, Mapping) and not is_reasoning_config_intent(reasoning)):
        return reasoning, False
    return switch_reasoning(switches), is_reasoning_config_intent(reasoning)


def switch_reasoning(switches: Mapping[str, Any]) -> ReasoningConfig:
    """Read old thinking switches as a ``ReasoningConfig``.

    Any switch that turns thinking off wins. ``reasoning_effort`` gives the effort, so an
    explicit effort beats ``thinking: {type: enabled}``. ``thinking`` enabled or adaptive, or
    ``enable_thinking`` true, alone means the provider's default. A value of another shape
    asks for nothing.
    """
    off = on = False
    thinking = switches.get("thinking")
    if isinstance(thinking, Mapping):
        kind = str(thinking.get("type") or "").strip().lower()
        off = kind == "disabled"
        on = kind in {"enabled", "adaptive"}
    for key in ("enable_thinking", _TEMPLATE_SWITCH):
        flag = _flag(switches.get(key))
        off = off or flag is False
        on = on or flag is True
    effort = switches.get("reasoning_effort")
    effort = effort.strip().lower() if isinstance(effort, str) and effort.strip() else None
    if off or effort in _DISABLED_EFFORTS:
        return ReasoningConfig(mode="disabled")
    return ReasoningConfig(mode="enabled" if on else "auto", effort=effort)


def _take_switches(place: dict[str, Any]) -> dict[str, Any]:
    """Remove the thinking switches from ``place`` and return the ones that are set."""
    found = {key: place.pop(key) for key in _THINKING_SWITCHES if key in place}
    template = place.get("chat_template_kwargs")
    if isinstance(template, Mapping) and "enable_thinking" in template:
        template = dict(template)
        found[_TEMPLATE_SWITCH] = template.pop("enable_thinking")
        # The other template keys stay: they are tried like any other Chat-only field.
        if template:
            place["chat_template_kwargs"] = template
        else:
            del place["chat_template_kwargs"]
    return {key: value for key, value in found.items() if value is not None}


def _flag(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE_FLAGS:
            return True
        if text in _FALSE_FLAGS:
            return False
    return None
