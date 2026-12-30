# coding: utf-8
"""Bilingual description and input schema for the ``tool_call`` tool."""

from __future__ import annotations

from typing import Any, Dict

from openjiuwen.harness.prompts.tools.base import ToolMetadataProvider


_RELAY_DESCRIPTION: Dict[str, str] = {
    "cn": (
        "用当前 tool_search 结果的准确名称和符合 Schema 的参数执行工具。定义变更后重新查询，目录已移除的工具不可通过任何路径调用。"
    ),
    "en": (
        "Execute a current tool_search result with exact name/schema-compatible args. Re-search "
        "changed contracts; removed tools cannot run by any route."
    ),
}

_DIRECT_DESCRIPTION: dict[str, str] = {
    "cn": (
        "可见工具按名称直接调用。仅当本会话的 tool_search 结果仍获授权且无法直接调用时才用此工具。"
        "搜索前不得使用，不猜名称。name 须与结果完全一致，args 须符合其 Schema。"
        "定义变更后重新搜索，移除后不得通过任何途径调用。"
    ),
    "en": (
        "Call visible tools by name. Use this fallback only for a still-authorized tool_search result in this "
        "session that you cannot call directly. Never use it before discovery or guess names. "
        "Use the exact result name and schema-compatible args. Search again after changes. "
        "Never call removed tools by any route."
    ),
}


def tool_call_description(language: str = "cn", exposure: str = "relay") -> str:
    """The ``tool_call`` description; ``exposure="direct"`` says to call found tools by their own name."""
    lang = language if language in _RELAY_DESCRIPTION else "cn"
    if exposure != "direct":
        return _RELAY_DESCRIPTION[lang]
    return _DIRECT_DESCRIPTION[lang]


DESCRIPTION: Dict[str, str] = {
    "cn": tool_call_description("cn"),
    "en": tool_call_description("en"),
}


TOOL_CALL_PARAMS: Dict[str, Dict[str, str]] = {
    "name": {
        "cn": "tool_search 返回的准确工具名称",
        "en": "Exact tool name returned by tool_search",
    },
    "args": {
        "cn": "按 tool_search 返回的 Schema 填写参数，无参数时用 {}。",
        "en": "Arguments matching the searched schema; {} for no-argument tools.",
    },
}


def get_tool_call_input_params(language: str = "cn") -> Dict[str, Any]:
    params = TOOL_CALL_PARAMS
    return {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": params["name"].get(language, params["name"]["cn"]),
            },
            "args": {
                "type": "object",
                "description": params["args"].get(language, params["args"]["cn"]),
                "additionalProperties": True,
            },
        },
        "required": ["name", "args"],
        "additionalProperties": False,
    }


class ToolCallMetadataProvider(ToolMetadataProvider):
    """Metadata provider used to build the model-visible ``tool_call`` card."""

    def get_name(self) -> str:
        return "tool_call"

    def get_description(self, language: str = "cn") -> str:
        return DESCRIPTION.get(language, DESCRIPTION["cn"])

    def get_input_params(self, language: str = "cn") -> Dict[str, Any]:
        return get_tool_call_input_params(language)
