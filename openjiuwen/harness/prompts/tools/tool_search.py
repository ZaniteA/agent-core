# coding: utf-8
"""Bilingual description and input schema for the ``tool_search`` tool."""

from __future__ import annotations

from typing import Any, Dict

from openjiuwen.harness.prompts.tools.base import ToolMetadataProvider


# Relay mode, the default, keeps this description; direct mode uses the longer one built below.
_RELAY_DESCRIPTION: Dict[str, str] = {
    "cn": (
        "直接工具无法满足任务或不确定选哪个时，按用户意图和所需能力搜索当前可用的按需工具。返回准确名称与完整 Schema，下一轮用 tool_call "
        "执行。定义变更后重新查询，目录移除后旧结果和授权失效。"
    ),
    "en": (
        "When direct tools do not fit or selection is uncertain, BM25-search current deferred "
        "tools by intent and capability. Use the returned exact name and full schema with "
        "tool_call on the next turn. Re-search changed definitions. Removal invalidates old "
        "results and grants."
    ),
}

# Direct mode only: the one sentence saying how a found tool is run.
_RESULT_USE: dict[str, dict[str, str]] = {
    "direct": {
        "cn": "从下一轮起，搜索结果工具会加入你的工具列表；请按返回的准确工具名称直接调用，并传入符合 schema 的参数。",
        "en": (
            "From the next turn, search-result tools are added to your tool list; call a result directly "
            "by its exact returned name with schema-compatible arguments. "
        ),
    },
}

_DESCRIPTION_HEAD: dict[str, str] = {
    "cn": (
        "根据用户意图搜索已注册且可用的 deferred 工具。"
        "当 direct 工具不能明确支持用户所需能力，或者你不确定应该使用哪个工具时，调用本工具。"
        "请使用用户意图和所需能力描述进行搜索，不要猜测工具名称。"
        "搜索使用 BM25 匹配工具名称、描述和参数信息。"
        "返回结果包含匹配工具的名称、描述和完整 parameters schema。"
    ),
    "en": (
        "Search registered and available deferred tools based on the user's intent. "
        "Call this tool when no direct tool clearly supports the required capability "
        "or when you are unsure which tool to use. "
        "Search using the user's intent and required capability; do not guess tool names. "
        "The search uses BM25 to match tool names, descriptions, and parameter information. "
        "The results contain each matched tool's name, description, and complete parameters schema. "
    ),
}

_DESCRIPTION_TAIL: dict[str, str] = {
    "cn": (
        "只返回当前仍注册且可用的 deferred 工具。当前目录和当前注册表是判断当前能力的唯一依据；"
        "历史消息、历史成功结果，或其它工具/子代理描述中的名称不能恢复当前已删除或已修改的工具。"
        "工具未变化时，可以继续复用之前的搜索结果；如果工具描述或 schema 发生变化，应重新搜索；"
        "如果最新工具目录显示某工具已删除，不得使用该工具的旧搜索结果或旧授权，也不得通过 task_tool 或子代理间接调用。"
        "对于同一用户意图，不要重复调用相同或相近的搜索；如果返回结果不适用，不要猜测工具名称。"
    ),
    "en": (
        "Only currently registered and available deferred tools are returned. The current "
        "directory and registry are the only sources of truth; historical messages, "
        "successful results, or names in another tool/subagent description cannot restore "
        "a currently removed or changed tool. "
        "A previous search result may be reused while its tool is unchanged; if its "
        "description or schema changed, search again. If the latest directory says a tool "
        "was removed, do not reuse its old result or authorization, and do not invoke it "
        "through task_tool or a subagent. "
        "Do not repeat the same or a similar search for the same user intent; "
        "if the results are not suitable, do not guess a tool name."
    ),
}


def tool_search_description(language: str = "cn", exposure: str = "relay") -> str:
    """The ``tool_search`` description; ``exposure="direct"`` says found tools join the tool list."""
    lang = language if language in _RELAY_DESCRIPTION else "cn"
    if exposure != "direct":
        return _RELAY_DESCRIPTION[lang]
    return _DESCRIPTION_HEAD[lang] + _RESULT_USE["direct"][lang] + _DESCRIPTION_TAIL[lang]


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
