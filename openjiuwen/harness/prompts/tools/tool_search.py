# coding: utf-8
"""Bilingual description and input schema for the ``tool_search`` tool."""

from __future__ import annotations

from typing import Any, Dict

from openjiuwen.harness.prompts.tools.base import ToolMetadataProvider


# How a found tool is run: the one sentence of the description that differs by mode.
_RESULT_USE: Dict[str, Dict[str, str]] = {
    "relay": {
        "cn": "下一轮用 tool_call 执行。",
        "en": "Use the returned exact name and full schema with tool_call on the next turn. ",
    },
    "direct": {
        "cn": "下一轮起它们加入工具列表，按准确名称直接调用。",
        "en": "From the next turn they join your tool list: call them directly by the returned exact name. ",
    },
}

_DESCRIPTION_HEAD: Dict[str, str] = {
    "cn": "直接工具无法满足任务或不确定选哪个时，按用户意图和所需能力搜索当前可用的按需工具。返回准确名称与完整 Schema，",
    "en": (
        "When direct tools do not fit or selection is uncertain, BM25-search current deferred "
        "tools by intent and capability. "
    ),
}

_DESCRIPTION_TAIL: Dict[str, str] = {
    "cn": "定义变更后重新查询，目录移除后旧结果和授权失效。",
    "en": "Re-search changed definitions. Removal invalidates old results and grants.",
}


def tool_search_description(language: str = "cn", exposure: str = "relay") -> str:
    """The ``tool_search`` description; ``exposure="direct"`` says found tools join the tool list."""
    lang = language if language in _DESCRIPTION_HEAD else "cn"
    result_use = _RESULT_USE["direct" if exposure == "direct" else "relay"]
    return _DESCRIPTION_HEAD[lang] + result_use[lang] + _DESCRIPTION_TAIL[lang]


DESCRIPTION: Dict[str, str] = {
    "cn": tool_search_description("cn"),
    "en": tool_search_description("en"),
}


TOOL_SEARCH_PARAMS: Dict[str, Dict[str, str]] = {
    "query": {
        "cn": "用用户意图和所需能力描述查询，不要猜测 deferred 工具名称",
        "en": "Describe the user's intent and required capability; do not guess deferred tool names",
    },
    "limit": {
        "cn": "最多返回的工具数量",
        "en": "Maximum number of tools to return",
    },
}


def get_tool_search_input_params(language: str = "cn") -> Dict[str, Any]:
    params = TOOL_SEARCH_PARAMS
    return {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": params["query"].get(language, params["query"]["cn"]),
            },
            "limit": {
                "type": "integer",
                "description": params["limit"].get(language, params["limit"]["cn"]),
                "default": 5,
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    }


class ToolSearchMetadataProvider(ToolMetadataProvider):
    """Metadata provider used to build the model-visible ``tool_search`` card."""

    def get_name(self) -> str:
        return "tool_search"

    def get_description(self, language: str = "cn") -> str:
        return DESCRIPTION.get(language, DESCRIPTION["cn"])

    def get_input_params(self, language: str = "cn") -> Dict[str, Any]:
        return get_tool_search_input_params(language)
