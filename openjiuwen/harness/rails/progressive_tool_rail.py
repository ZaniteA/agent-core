# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""ProgressiveToolRail for large-scale tool usage with progressive disclosure."""

from __future__ import annotations

import inspect
import json
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel

from openjiuwen.core.common.exception.codes import StatusCode
from openjiuwen.core.common.exception.errors import build_error
from openjiuwen.core.common.logging import logger
from openjiuwen.core.foundation.llm.model_clients import uses_responses_api
from openjiuwen.core.foundation.llm.schema.config import ModelClientConfig
from openjiuwen.core.foundation.llm.schema.message import ToolMessage
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.llm.utils.endpoint_profiles import normalize_model_client_config
from openjiuwen.core.foundation.llm.utils.responses_plan import resolve_request_plan
from openjiuwen.core.foundation.tool import Tool, ToolCard, ToolExposure, ToolInfo, ToolSearchInfo
from openjiuwen.core.foundation.tool.schema import LOADED_TOOLS_KEY
from openjiuwen.core.single_agent.interrupt.exception import ToolInterruptException
from openjiuwen.core.single_agent.interrupt.state import INTERRUPTION_KEY
from openjiuwen.core.single_agent.rail.base import AgentCallbackContext
from openjiuwen.harness.prompts.builder import SystemPromptBuilder
from openjiuwen.harness.prompts.prompt_attachment_manager import (
    PromptAttachmentKind,
    register_prompt_attachment_rebuild_callback,
)
from openjiuwen.harness.prompts.sections.progressive_tool_rail import (
    build_multilingual_progressive_tool_rules_section,
    render_deferred_tool_catalog_delta,
    render_deferred_tool_catalog_snapshot,
)
from openjiuwen.harness.prompts.tools.tool_call import tool_call_description
from openjiuwen.harness.prompts.tools.tool_search import tool_search_description
from openjiuwen.harness.rails.base import DeepAgentRail
from openjiuwen.harness.schema.config import DeepAgentConfig
from openjiuwen.harness.tools.base_tool import ToolOutput
from openjiuwen.harness.tools.tool_discovery.bm25 import BM25ToolIndex
from openjiuwen.harness.tools.tool_discovery.tool_call import RelayedToolOutput, ToolCallTool
from openjiuwen.harness.tools.tool_discovery.tool_search import (
    DEFAULT_TOOL_SEARCH_LIMIT,
    ToolSearchTool,
)

_DISCOVERED_TOOLS_KEY = "__progressive_discovered_tool_names__"
_DISCOVERED_TOOL_FINGERPRINTS_KEY = "__progressive_discovered_tool_fingerprints__"
_DISCOVERY_TRACE_KEY = "__progressive_tool_discovery_trace__"
_DEFERRED_TOOL_ATTACHMENT_SECTION = "progressive_deferred_tools"
_DEFERRED_TOOL_ATTACHMENT_SOURCE = "progressive_tool_rail"
_DEFERRED_TOOL_CATALOG_STATE_KEY = "__progressive_deferred_tool_catalog__"
_DEFERRED_TOOL_CATALOG_METADATA_KEY = "catalog_tools"
_DEFERRED_TOOL_CATALOG_FINGERPRINTS_METADATA_KEY = "catalog_fingerprints"
_DEFERRED_TOOL_CATALOG_INITIAL_FINGERPRINTS_STATE_KEY = "initial_fingerprints"
_DEFERRED_TOOL_CATALOG_FINGERPRINTS_STATE_KEY = "fingerprints"
_DEFERRED_TOOL_REGISTRY_REVISION_METADATA_KEY = "registry_revision"
_DEFERRED_TOOL_FULL_SNAPSHOT_INTERVAL = 10
_NESTED_TOOL_CALL_KEY = "__progressive_nested_tool_call__"
_PROGRESSIVE_DISCOVERY_PROPERTY = "progressive_discovery"
# Tools code added to the session with activate_tools, in order; they are also in
# the discovered list, which holds their fingerprints.
_ACTIVATED_TOOLS_KEY = "__progressive_activated_tool_names__"
# Names of tools new to the agent that the session's ended runs let go of, until it holds
# one again. On DeepSeek one found by search stays loaded from the history, and the model
# may still call it.
_RELEASED_TOOLS_KEY = "__progressive_released_tool_names__"
# "relay" or "direct": the "auto" exposure, decided at the session's first model call.
_DISCOVERED_EXPOSURE_KEY = "__progressive_discovered_exposure__"


def _encode_name_map(value: Dict[str, Any]) -> str:
    """Encode a tool-name-keyed mapping for session state.

    Session state expands dots in dict keys as a nested path, which would
    split a tool name such as ``manage.folder_list``.
    """
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _decode_name_map(value: Any) -> Optional[Dict[str, Any]]:
    """Decode a mapping written by ``_encode_name_map``; plain dicts are legacy."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return None
    return value if isinstance(value, dict) else None


@dataclass(frozen=True)
class _DeferredToolDocument:
    """Raw callable schema plus model-locale discovery metadata."""

    tool_info: ToolInfo
    extra_search_text: str = ""
    display_description: str = ""


def _takes_found_tools_in_place(agent: Any) -> bool:
    """Whether the agent's model takes found tools in place, keeping the cached start of the request.

    That is a Responses-mode model whose rules row announces a tool added mid-task (and the
    ``announce_tools`` option isn't off), or whose provider runs a tool search on the client's
    side that loads the tools it finds in place (DeepSeek's deepseek-flash, unless the
    ``tool_search`` option is off).
    """
    get_llm = getattr(agent, "get_llm", None)
    if not callable(get_llm):
        return False
    try:
        llm = get_llm()
    except Exception:
        return False
    config = getattr(llm, "model_client_config", None)
    if not isinstance(config, ModelClientConfig) or not uses_responses_api(config):
        return False
    model = str(getattr(getattr(llm, "model_config", None), "model_name", "") or "")
    plan = resolve_request_plan(normalize_model_client_config(config), model=model)
    return plan.announces_tools or plan.loads_searched_tools


def _session_id_of(session: Any) -> str | None:
    """The session's id, or None when it has none."""
    get_session_id = getattr(session, "get_session_id", None)
    session_id = get_session_id() if callable(get_session_id) else getattr(session, "session_id", None)
    return str(session_id) if session_id else None


def _is_paused(session: Any) -> bool:
    """Whether the session holds a paused run's state, kept there for the run that resumes it."""
    get_state = getattr(session, "get_state", None)
    return callable(get_state) and get_state(INTERRUPTION_KEY) is not None


def _relayed_result(target_result: Any) -> Dict[str, Any]:
    """The wrapper's ``result`` and, when the target returned images, its ``multimodal``.

    The agent hands a tool's images to the model from the tool's own
    ``data["multimodal"]``, so the images move up out of the nested result
    instead of being carried twice.
    """
    target_data = getattr(target_result, "data", None)
    if not (isinstance(target_result, BaseModel) and isinstance(target_data, dict) and target_data.get("multimodal")):
        return {"result": target_result}
    rest = {key: value for key, value in target_data.items() if key != "multimodal"}
    return {
        "result": target_result.model_copy(update={"data": rest}),
        "multimodal": target_data["multimodal"],
    }


class ProgressiveToolRail(DeepAgentRail):
    """Rail that enables progressive tool discovery and callable-tool filtering."""

    priority = 90

    def __init__(self, config: DeepAgentConfig):
        """Initialize ProgressiveToolRail.

        Args:
            config: DeepAgentConfig containing progressive tool settings.
        """
        super().__init__()
        self._config = config
        self._catalog_in_attachment = False

        self._meta_tool_names: Set[str] = set()
        # Meta tools this rail actually registered, mapped from tool name to the
        # exact card that was stored. The name is the ability-manager key, while
        # the card identity tells uninit whether this rail is still the owner or
        # another rail has since taken the name over.
        self._owned_tool_cards: Dict[str, ToolCard] = {}
        self._cached_all_tool_infos: List[ToolInfo] = []
        self._tool_search_index: Optional[BM25ToolIndex] = None
        self._tool_search_index_revision: Optional[int] = None
        self._tool_search_registry: Any = None
        # Tools activate_tools registered for some sessions only: name -> (the card
        # it registered, the ids of the sessions that activated it, the tool). Other
        # sessions don't see them in their tool list, the directory or search results.
        # A session lets go when its run ends; a tool no session holds is unregistered.
        self._session_tools: dict[str, tuple[ToolCard, set[str], Tool]] = {}
        # Per session id, the names of the tools above it kept when its run paused.
        # Its next run may activate a tool of its own in the place of one of them.
        self._paused_run_tools: dict[str, set[str]] = {}

    def enable_catalog_attachment(self) -> None:
        """Publish the main agent's initial directory as an attachment."""
        self._catalog_in_attachment = True

    def _resolve_catalog_language(self, agent: Any = None) -> str:
        """Resolve the language shared by catalog content and rendering."""
        builder = getattr(agent, "system_prompt_builder", None)
        language = getattr(builder, "language", None) or getattr(
            self._config,
            "language",
            "cn",
        )
        normalized = str(language or "cn").strip().lower()
        return "en" if normalized == "en" else "cn"

    def init(self, agent) -> None:
        """Register progressive meta tools to resource manager and ability manager."""
        language = self._resolve_catalog_language(agent)
        agent_id = getattr(getattr(agent, "card", None), "id", None)

        tools = [
            ToolSearchTool(
                search_tools=self._search_tools,
                language=language,
                agent_id=agent_id,
                result_limit=getattr(
                    self._config,
                    "tool_search_limit",
                    DEFAULT_TOOL_SEARCH_LIMIT,
                ),
                exposure_for=self._discovered_exposure,
            ),
            ToolCallTool(
                call_tool=self._call_discovered_tool,
                language=language,
                agent_id=agent_id,
            ),
        ]

        # Meta tools are always directly callable.  Mark this explicitly on
        # the card so a progressive registration policy cannot accidentally
        # hide the wrapper that is needed to execute search results.
        for tool in tools:
            tool.card.exposure = ToolExposure.DIRECT
            tool.card.set_exposure_declared(True)

        self._meta_tool_names = {tool.card.name for tool in tools}

        if hasattr(agent, "ability_manager"):
            for tool in tools:
                try:
                    result = agent.ability_manager.add_ability(tool.card, tool)
                    if result.added:
                        self._owned_tool_cards[tool.card.name] = tool.card
                except Exception as exc:
                    logger.warning(
                        f"[ProgressiveToolRail] failed to register tool '{tool.card.name}': {exc}"
                    )

        # Keep the registry reference, but defer the initial BM25 build until
        # DeepAgent has initialized every startup-stage rail.  Tool exposure is
        # assigned by AbilityManager at registration time; this rail only
        # consumes that decision for visibility and indexing.
        self._tool_search_registry = getattr(agent, "ability_manager", None)

    def finalize_startup(self, agent: Any) -> None:
        """Build the initial BM25 catalog after startup registrations finish."""
        self._tool_search_registry = getattr(agent, "ability_manager", None)
        self._rebuild_tool_search_index(agent)

    async def finalize_startup_async(self, agent: Any) -> None:
        """Materialize lazy tool schemas, then build the startup catalog.

        MCP-backed cards are materialized by ``AbilityManager.list_tool_info``;
        calling it here ensures those startup tools are included before the
        first BM25 snapshot instead of waiting for the first model request.
        """
        ability_manager = getattr(agent, "ability_manager", None)
        list_tool_info = getattr(ability_manager, "list_tool_info", None)
        if callable(list_tool_info):
            try:
                await list_tool_info()
            except Exception as exc:
                logger.warning(
                    "[ProgressiveToolRail] failed to materialize startup tool schemas: %s",
                    exc,
                )
        self.finalize_startup(agent)

    def uninit(self, agent) -> None:
        """Remove the meta tools this rail still owns."""
        if hasattr(agent, "ability_manager"):
            for tool_name, tool_card in list(self._owned_tool_cards.items()):
                if agent.ability_manager.get(tool_name) is not tool_card:
                    # Another owner re-registered the name after this rail did
                    # and now holds both the card and the live instance; tearing
                    # it down here would unregister that owner's tool.
                    continue
                try:
                    agent.ability_manager.remove_ability(tool_name)
                except Exception as exc:
                    logger.warning(
                        f"[ProgressiveToolRail] failed to remove tool '{tool_name}' "
                        f"from ability_manager: {exc}"
                    )
            for tool_name, (tool_card, _session_ids, _tool) in list(self._session_tools.items()):
                if agent.ability_manager.get(tool_name) is not tool_card:
                    continue
                try:
                    agent.ability_manager.remove_ability(tool_name)
                except Exception as exc:
                    logger.warning(
                        "[ProgressiveToolRail] failed to remove activated tool '%s': %s",
                        tool_name,
                        exc,
                    )

        self._owned_tool_cards.clear()
        self._session_tools.clear()
        self._paused_run_tools.clear()
        self._meta_tool_names.clear()
        self._cached_all_tool_infos = []
        self._tool_search_index = None
        self._tool_search_index_revision = None
        self._tool_search_registry = None
        builder = getattr(agent, "system_prompt_builder", None)
        if builder is not None:
            builder.remove_section("tool_selection_and_discovery")

    async def before_invoke(self, ctx: AgentCallbackContext) -> None:
        """Cache the full registered tool inventory for discovery authorization."""
        self._cached_all_tool_infos = await self._list_tool_infos(ctx.agent)
        self._ensure_initial_deferred_catalog(ctx)

    async def after_invoke(self, ctx: AgentCallbackContext) -> None:
        """Release the tools activate_tools registered for this session, now that its run has ended.

        A run that paused for input keeps them for the session's next run: whatever that run's input,
        the agent answers the paused call with it, so the paused task goes on. They are noted as the
        paused run's, so a tool of the next run may take one's place. The pause is read from the
        session, where the agent keeps it for that resume: a DeepAgent's own context carries no reason
        for it, as its inner round records the pause in its own scope.
        """
        session = getattr(ctx, "session", None)
        if _is_paused(session):
            session_id = _session_id_of(session)
            if session_id is not None:
                self._paused_run_tools[session_id] = {
                    name for name, (_card, owners, _tool) in self._session_tools.items() if session_id in owners
                }
            return
        self._release_session_tools(session)

    async def before_model_call(self, ctx: AgentCallbackContext) -> None:
        """Update builder sections and filter callable tools for the current turn."""
        # --------------------------------------------------
        # DEBUG 1: ctx.agent 到底是谁，builder 挂没挂上
        # --------------------------------------------------
        logger.info(
            "[ProgressiveToolRail][DEBUG] before_model_call | agent_type=%s | has_system_prompt_builder=%s",
            type(getattr(ctx, "agent", None)).__name__,
            hasattr(getattr(ctx, "agent", None), "system_prompt_builder"),
        )

        builder = self._get_prompt_builder(ctx)
        agent = getattr(ctx, "agent", None)
        session = getattr(ctx, "session", None)
        exposure = self._discovered_exposure(session, agent)
        current_deferred_tools = self._collect_deferred_tool_descriptions(agent)
        catalog_in_attachment = (
            self._catalog_in_attachment and ctx.session is not None
            and getattr(agent, "prompt_attachment_manager", None) is not None
        )
        initial_deferred_tools = self._ensure_initial_deferred_catalog(
            ctx, current_tools=current_deferred_tools,
        )
        builder.remove_section("progressive_tool_rules")
        builder.add_section(build_multilingual_progressive_tool_rules_section(
            deferred_tool_descriptions=initial_deferred_tools,
            include_catalog=not catalog_in_attachment,
            exposure=exposure,
        ))
        await self._sync_deferred_tool_attachment(
            ctx, current_tools=current_deferred_tools, catalog_in_attachment=catalog_in_attachment,
        )
        if catalog_in_attachment:
            register_prompt_attachment_rebuild_callback(
                ctx.extra, _DEFERRED_TOOL_ATTACHMENT_SECTION,
                partial(self._sync_deferred_tool_attachment, ctx, catalog_in_attachment=True, force_rebuild=True),
            )

        inputs = getattr(ctx, "inputs", None)
        tools = getattr(inputs, "tools", None)
        if not isinstance(tools, list):
            logger.info(
                "[ProgressiveToolRail][DEBUG] before_model_call | inputs.tools is not a list: %s",
                type(tools).__name__,
            )
            return

        # --------------------------------------------------
        # DEBUG 2: 过滤前工具数量
        # --------------------------------------------------
        original_tool_names = [
            str(getattr(tool, "name", "") or "")
            for tool in tools
            if str(getattr(tool, "name", "") or "")
        ]
        logger.info(
            "[ProgressiveToolRail][DEBUG] before filter | tool_count=%s | first_20=%s",
            len(original_tool_names),
            original_tool_names[:20],
        )

        meta_visible_tools = set(self._meta_tool_names)
        direct_visible_tools = self._get_direct_tool_names(ctx.agent)

        logger.info(
            "[ProgressiveToolRail][DEBUG] visibility | meta=%s | direct=%s",
            sorted(meta_visible_tools),
            sorted(direct_visible_tools),
        )

        filtered_tools: List[ToolInfo] = []

        for tool in tools:
            tool_name = str(getattr(tool, "name", "") or "")
            if not tool_name:
                continue

            if tool_name in meta_visible_tools:
                filtered_tools.append(self._meta_tool_for_exposure(tool, exposure, agent))
                continue

            if tool_name in direct_visible_tools:
                filtered_tools.append(tool)
                continue

        # Found tools (direct mode) and tools activated by code join at the end,
        # in the order found, while they are still registered, hidden and unchanged.
        filtered_tools.extend(self._offered_tools(session, agent, tools, exposure))

        filtered_tool_names = [
            str(getattr(tool, "name", "") or "")
            for tool in filtered_tools
            if str(getattr(tool, "name", "") or "")
        ]

        # --------------------------------------------------
        # DEBUG 3: 过滤后工具数量
        # --------------------------------------------------
        logger.info(
            "[ProgressiveToolRail][DEBUG] after filter | tool_count=%s | tools=%s",
            len(filtered_tool_names),
            filtered_tool_names,
        )

        inputs.tools = filtered_tools

    @staticmethod
    def _get_direct_tool_names(agent: Any) -> Set[str]:
        """Return registered cards whose exposure policy is direct."""
        ability_manager = getattr(agent, "ability_manager", None)
        list_abilities = getattr(ability_manager, "list", None)
        if not callable(list_abilities):
            return set()
        try:
            abilities = list_abilities() or []
        except Exception:
            return set()
        if not isinstance(abilities, (list, tuple)):
            return set()
        direct_names: Set[str] = set()
        for card in abilities:
            if not isinstance(card, ToolCard):
                continue
            name = str(getattr(card, "name", "") or "")
            exposure = getattr(card, "exposure", ToolExposure.DIRECT)
            if name and exposure == ToolExposure.DIRECT:
                direct_names.add(name)
        return direct_names

    async def _list_tool_infos(self, agent) -> List[ToolInfo]:
        """List all tool infos currently registered on the agent."""
        if not hasattr(agent, "ability_manager"):
            return []
        try:
            tool_infos = await agent.ability_manager.list_tool_info()
            return list(tool_infos or [])
        except Exception as exc:
            logger.warning(f"[ProgressiveToolRail] failed to list tool infos: {exc}")
            return []

    async def _list_all_tool_infos(self) -> List[ToolInfo]:
        """Return cached full tool inventory."""
        return list(self._cached_all_tool_infos or [])

    def _list_registered_deferred_tool_documents(
        self,
        agent: Any,
    ) -> List[_DeferredToolDocument]:
        """Build raw deferred schemas with optional discovery-only metadata."""
        ability_manager = getattr(agent, "ability_manager", None) or self._tool_search_registry
        list_abilities = getattr(ability_manager, "list", None)
        if not callable(list_abilities):
            return []

        documents: List[_DeferredToolDocument] = []
        language = self._resolve_catalog_language(agent)
        try:
            abilities = list_abilities() or []
        except Exception as exc:
            logger.warning(
                f"[ProgressiveToolRail] failed to list registered cards for BM25: {exc}"
            )
            return []
        if not isinstance(abilities, (list, tuple)):
            return []

        for card in abilities:
            if not isinstance(card, ToolCard):
                continue
            if str(getattr(card, "name", "") or "") in self._meta_tool_names:
                continue
            if self._is_session_tool_card(card):
                # Registered by activate_tools for some sessions only.
                continue

            exposure = getattr(card, "exposure", ToolExposure.DIRECT)
            if exposure != ToolExposure.DEFERRED:
                continue

            document = self._deferred_tool_document(card, language)
            if document is not None:
                documents.append(document)
        return documents

    def _deferred_tool_document(self, card: ToolCard, language: str) -> _DeferredToolDocument | None:
        """The search document of one deferred card, or None when its schema can't be read."""
        try:
            tool_info = card.tool_info()
            extra_search_text, display_description = (
                self._resolve_progressive_discovery(card, language=language)
            )
            return _DeferredToolDocument(
                tool_info=tool_info,
                extra_search_text=extra_search_text,
                display_description=display_description
                or str(getattr(tool_info, "description", "") or ""),
            )
        except Exception as exc:
            logger.warning(
                "[ProgressiveToolRail] failed to convert deferred card '%s' "
                "to ToolInfo: %s",
                getattr(card, "name", ""),
                exc,
            )
            return None

    def _held_tool_documents(self, session: Any) -> list[_DeferredToolDocument]:
        """Search documents of the tools activate_tools registered that this session holds and are still registered."""
        session_id = _session_id_of(session)
        registry = self._tool_search_registry
        if session_id is None or registry is None:
            return []
        language = self._resolve_catalog_language()
        documents = []
        for name, (card, owners, _tool) in self._session_tools.items():
            if session_id in owners and registry.get(name) is card:
                document = self._deferred_tool_document(card, language)
                if document is not None:
                    documents.append(document)
        return documents

    def _list_registered_deferred_tool_infos(self, agent: Any) -> List[ToolInfo]:
        """Return raw ToolInfos for compatibility with existing rail helpers."""
        return [
            document.tool_info
            for document in self._list_registered_deferred_tool_documents(agent)
        ]

    def _resolve_progressive_discovery(
        self,
        card: ToolCard,
        *,
        language: str | None = None,
    ) -> tuple[str, str]:
        """Resolve optional aliases and localized catalog text from a ToolCard."""
        properties = getattr(card, "properties", None)
        metadata = (
            properties.get(_PROGRESSIVE_DISCOVERY_PROPERTY)
            if isinstance(properties, dict)
            else None
        )
        if not isinstance(metadata, dict):
            return "", ""

        display = metadata.get("display")
        display_values: list[str] = []
        display_description = ""
        if isinstance(display, dict):
            display_values = [
                str(value).strip()
                for value in display.values()
                if isinstance(value, str) and value.strip()
            ]
            language = language or self._resolve_catalog_language()
            normalized_display = {
                str(key).strip().lower(): value.strip()
                for key, value in display.items()
                if isinstance(value, str) and value.strip()
            }
            if language == "cn":
                language_candidates = ("cn", "zh")
            elif language == "zh":
                language_candidates = ("zh", "cn")
            else:
                language_candidates = (language,)
            for candidate in language_candidates:
                localized = normalized_display.get(candidate)
                if localized:
                    display_description = localized
                    break

        aliases = metadata.get("aliases")
        alias_values = (
            [
                str(value).strip()
                for value in aliases
                if isinstance(value, str) and value.strip()
            ]
            if isinstance(aliases, (list, tuple))
            else []
        )
        return " ".join((*display_values, *alias_values)), display_description

    def _rebuild_tool_search_index(
        self,
        agent: Any = None,
        documents: Optional[List[_DeferredToolDocument]] = None,
    ) -> None:
        """Build and store a new immutable BM25 index."""
        if documents is None:
            documents = self._get_current_tool_search_documents(agent)

        self._tool_search_index = BM25ToolIndex.build(
            [document.tool_info for document in documents],
            extra_search_texts=[document.extra_search_text for document in documents],
        )
        ability_manager = getattr(agent, "ability_manager", None) or self._tool_search_registry
        revision = getattr(ability_manager, "registry_revision", None)
        self._tool_search_index_revision = (
            int(revision) if isinstance(revision, int) else None
        )

    def _get_current_tool_search_documents(
        self,
        agent: Any = None,
    ) -> List[_DeferredToolDocument]:
        """Read the current deferred catalog used by BM25 and invalidation."""
        ability_manager = (
            getattr(agent, "ability_manager", None) or self._tool_search_registry
        )
        if callable(getattr(ability_manager, "list", None)):
            return self._list_registered_deferred_tool_documents(agent)

        return [
            _DeferredToolDocument(
                tool_info=tool,
                display_description=str(getattr(tool, "description", "") or ""),
            )
            for tool in self._cached_all_tool_infos
            if str(getattr(tool, "name", "") or "") not in self._meta_tool_names
        ]

    def _ensure_tool_search_index(self, agent: Any = None) -> list[_DeferredToolDocument]:
        """Reuse the index only while its complete deferred catalog is unchanged; return that catalog."""
        ability_manager = (
            getattr(agent, "ability_manager", None) or self._tool_search_registry
        )
        revision = getattr(ability_manager, "registry_revision", None)
        normalized_revision = int(revision) if isinstance(revision, int) else None
        current_documents = self._get_current_tool_search_documents(agent)
        current_fingerprint = BM25ToolIndex.fingerprint(
            [document.tool_info for document in current_documents],
            extra_search_texts=[
                document.extra_search_text for document in current_documents
            ],
        )

        if self._tool_search_index is not None and (
            self._tool_search_index.source_fingerprint == current_fingerprint
            and normalized_revision == self._tool_search_index_revision
        ):
            # The registry revision covers normal registration changes; the
            # metadata fingerprint additionally catches in-place schema edits
            # that do not advance that revision.
            return current_documents

        self._rebuild_tool_search_index(agent, documents=current_documents)
        return current_documents

    async def _get_real_tool_infos(self) -> List[ToolInfo]:
        """Return non-meta tools from the cached inventory."""
        infos = await self._list_all_tool_infos()
        return [
            tool
            for tool in infos
            if getattr(tool, "name", "") not in self._meta_tool_names
        ]

    async def _search_tools(
        self,
        query: str,
        limit: int = 5,
        session: Any = None,
    ) -> List[Dict[str, Any]]:
        """Search BM25 and authorize matching tools for the wrapper call.

        The tools activate_tools gave this session are scored together with the shared catalogue, in this
        session's searches only: they stay out of the shared index, which every session searches.
        """
        query = (query or "").strip().lower()
        if not query:
            return []

        documents = self._ensure_tool_search_index()
        index = self._tool_search_index
        held = self._held_tool_documents(session)
        if held:
            documents = documents + held
            index = BM25ToolIndex.build(
                [document.tool_info for document in documents],
                extra_search_texts=[document.extra_search_text for document in documents],
            )
        matched = index.search(query, limit=max(1, limit)) if index is not None else []

        matched_names = [str(getattr(tool, "name", "") or "") for tool in matched]
        matched_fingerprints = {
            name: BM25ToolIndex.tool_fingerprint(tool)
            for name, tool in zip(matched_names, matched)
            if name
        }
        self._authorize_discovered_tools(
            session,
            matched_names,
            fingerprints=matched_fingerprints,
        )
        self._append_trace(
            session,
            {
                "action": "tool_search",
                "query": query,
                "limit": max(1, limit),
                "matched": matched_names,
            },
        )

        return [self._build_tool_schema(tool) for tool in matched]

    async def _call_discovered_tool(
        self,
        name: str,
        args: Dict[str, Any],
        session: Any,
        callback_context: AgentCallbackContext,
    ) -> ToolOutput:
        """Execute one searched deferred tool through AbilityManager.

        ``tool_call`` is a stable model-visible wrapper.  The target name is
        resolved only after checking the session's search authorization, then
        dispatched through the normal AbilityManager execution path so target
        tool rails, permissions, timeouts, and error handling remain active.
        """
        target_name = str(name or "").strip()
        if not target_name:
            return ToolOutput(success=False, error="tool_call requires a non-empty tool name.")

        ability_manager = getattr(callback_context.agent, "ability_manager", None)
        error = self._discovered_tool_error(target_name, session, ability_manager)
        if error is not None:
            return ToolOutput(success=False, error=error)

        self._append_trace(
            session,
            {
                "action": "tool_call",
                "name": target_name,
            },
        )

        outer_call = getattr(getattr(callback_context, "inputs", None), "tool_call", None)
        outer_call_id = str(getattr(outer_call, "id", "tool_call") or "tool_call")
        target_call = ToolCall(
            id=f"{outer_call_id}:target",
            type="function",
            name=target_name,
            arguments=json.dumps(args or {}, ensure_ascii=False),
        )

        callback_context.extra[_NESTED_TOOL_CALL_KEY] = True
        try:
            results = await ability_manager.execute(
                ctx=callback_context,
                tool_call=target_call,
                session=session,
                parallel_tool_calls=False,
            )
        except ToolInterruptException:
            raise
        except Exception as exc:
            return ToolOutput(success=False, error=str(exc))
        finally:
            callback_context.extra.pop(_NESTED_TOOL_CALL_KEY, None)

        if not results:
            return ToolOutput(
                success=False,
                error=f"Deferred tool '{target_name}' returned no execution result.",
            )

        target_result, target_message = results[0]
        if isinstance(target_result, ToolInterruptException):
            raise target_result

        # The target's message already holds its model-facing rendering (plus
        # any AFTER_TOOL_CALL rewrite). The wrapper relays that text to the
        # model out of band; the structured fields stay exactly what upper
        # layers stream as the tool result.
        target_message_content = str(getattr(target_message, "content", "") or "")
        target_success = getattr(target_result, "success", None)
        if target_success is False:
            return RelayedToolOutput(
                success=False,
                error=str(
                    getattr(target_result, "error", None)
                    or getattr(target_message, "content", None)
                    or target_result
                ),
                rendered_text=target_message_content,
            )

        if target_result is None and target_message_content.startswith(
            ("Ability execution error:", "Tool execution error:", "[Interrupted]")
        ):
            return ToolOutput(success=False, error=target_message_content)

        return RelayedToolOutput(
            success=True,
            data={
                "name": target_name,
                **_relayed_result(target_result),
            },
            rendered_text=target_message_content,
        )

    def _discovered_tool_error(
        self,
        name: str,
        session: Any,
        ability_manager: Any,
    ) -> str | None:
        """Why this session can't run the found tool ``name`` now, or None when it can.

        The tool must have been found (or activated) in this session, and still
        be registered, hidden and unchanged (same fingerprint). Shared by the
        ``tool_call`` relay and direct calls by the tool's own name.
        """
        if name not in self._get_discovered_tools(session):
            return f"Deferred tool '{name}' must be returned by tool_search before it can be called."

        card = ability_manager.get(name) if ability_manager is not None else None
        if card is None:
            return f"Deferred tool '{name}' is no longer registered."

        if isinstance(card, ToolCard) and getattr(card, "exposure", ToolExposure.DIRECT) != ToolExposure.DEFERRED:
            return f"Tool '{name}' is not a deferred search result."

        discovered_fingerprints = self._get_discovered_tool_fingerprints(session)
        if discovered_fingerprints is None:
            return None
        expected_fingerprint = discovered_fingerprints.get(name)
        if not expected_fingerprint:
            return f"Deferred tool '{name}' must be searched again before it can be called."
        try:
            current_fingerprint = BM25ToolIndex.tool_fingerprint(card.tool_info())
        except Exception as exc:
            self._invalidate_discovered_tools(session, {name})
            return f"Deferred tool '{name}' schema is unavailable; search it again before calling it: {exc}"
        if current_fingerprint != expected_fingerprint:
            self._invalidate_discovered_tools(session, {name})
            return f"Deferred tool '{name}' has changed; search it again before calling it."
        return None

    def _discovered_exposure(self, session: Any, agent: Any = None) -> str:
        """How this session's found tools reach the model: ``"relay"`` or ``"direct"``.

        ``"auto"`` is direct where the agent's model takes found tools in place (it
        announces new tools, or loads them through the provider's client-run tool
        search), and relay elsewhere. It is decided at the session's first model call and
        kept in session state, so the system prompt doesn't flip mid-session.
        """
        configured = getattr(self._config, "progressive_tool_discovered_exposure", "relay")
        if configured != "auto":
            return "direct" if configured == "direct" else "relay"
        stored = session.get_state(_DISCOVERED_EXPOSURE_KEY) if session is not None else None
        if stored in ("relay", "direct"):
            return stored
        if agent is None:
            return "relay"
        decided = "direct" if _takes_found_tools_in_place(agent) else "relay"
        if session is not None:
            session.update_state({_DISCOVERED_EXPOSURE_KEY: decided})
        logger.info("[ProgressiveToolRail] auto exposure for found tools: %s", decided)
        return decided

    def _offered_tool_names(self, session: Any, exposure: str) -> list[str]:
        """Names this session may call by their own name: found ones in direct mode, plus activated ones."""
        discovered = self._get_discovered_tools(session)
        if exposure == "direct":
            return discovered
        activated = set(self._get_activated_tools(session))
        return [name for name in discovered if name in activated]

    def _offered_tools(
        self,
        session: Any,
        agent: Any,
        tools: list[Any],
        exposure: str,
    ) -> list[Any]:
        """This session's offered tools from ``tools``, in the order found, that pass the found-tool checks.

        Each goes with its card's current definition, the one the checks compare: ``tools`` is the run's
        tool list, which keeps a definition changed in place until the registry changes.
        """
        names = self._offered_tool_names(session, exposure)
        if not names:
            return []
        ability_manager = getattr(agent, "ability_manager", None)
        tools_by_name = {str(getattr(tool, "name", "") or ""): tool for tool in tools}
        offered: list[Any] = []
        for name in names:
            tool = tools_by_name.get(name)
            if tool is None or self._discovered_tool_error(name, session, ability_manager) is not None:
                continue
            card = ability_manager.get(name)
            offered.append(card.tool_info() if isinstance(card, ToolCard) else tool)
        return offered

    def _meta_tool_for_exposure(self, tool: Any, exposure: str, agent: Any) -> Any:
        """In direct mode, the helpers with their direct-mode descriptions; ``tool_search`` as a ``ToolSearchInfo``.

        The marker lets a provider with a client-run tool search load the found tools in place
        (see ``after_tool_call``). Other tools, and every tool in relay mode, go as they are.
        """
        if exposure != "direct" or not isinstance(tool, ToolInfo):
            return tool
        language = self._resolve_catalog_language(agent)
        if tool.name == ToolCallTool.TOOL_NAME:
            return tool.model_copy(update={"description": tool_call_description(language, "direct")})
        if tool.name != ToolSearchTool.TOOL_NAME:
            return tool
        description = tool_search_description(language, "direct")
        return ToolSearchInfo(type=tool.type, name=tool.name, description=description, parameters=tool.parameters)

    def _is_session_tool_card(self, card: Any) -> bool:
        """Whether ``card`` is a tool activate_tools registered for some sessions only."""
        entry = self._session_tools.get(str(getattr(card, "name", "") or ""))
        return entry is not None and entry[0] is card

    def _kept_by_paused_run(self, card: Any, session: Any) -> bool:
        """Whether ``card`` is a tool activate_tools registered that only this session holds, kept by its paused run."""
        session_id = _session_id_of(session)
        return (
            self._is_session_tool_card(card)
            and self._session_tools[card.name][1] == {session_id}
            and card.name in self._paused_run_tools.get(session_id, set())
        )

    def _is_other_sessions_tool(self, card: Any, session: Any) -> bool:
        """Whether ``card`` was registered by activate_tools for other sessions, not this one."""
        if not self._is_session_tool_card(card):
            return False
        return _session_id_of(session) not in self._session_tools[card.name][1]

    def activate_tools(self, session: Any, names: Iterable[str | Tool]) -> list[str]:
        """Add tools to one running task: this session's next model calls offer them.

        For a rail or an outside app. Each entry is the name of a registered hidden
        (deferred) tool, or a ``Tool``. A tool brand new to the agent is registered
        hidden for this session only (its card is marked deferred): other sessions
        of the agent don't see it in their tool list, the deferred-tool directory or
        search results, while this session's own searches find it. Activated tools
        are offered in the tool list and called by their own name in every exposure
        mode, after the same checks as found tools: still registered, hidden and
        unchanged.

        A tool new to the agent lives for the session's run: when the run ends, the
        session lets go of it and it is unregistered, so a later task may register its
        own tool under that name. A later call to it gets a tool error saying it is no
        longer available (on DeepSeek a tool the session found by search stays loaded
        from the history). A run that paused for input keeps it for the session's
        next run, whatever its input: the agent answers the paused call with that input
        (an ``InteractiveInput``, a dict or plain text) and the paused task goes on, and
        a call that pauses again keeps the run paused. That next run may activate a
        ``Tool`` of its own under the name of one the paused run kept, if no other
        session holds that one: the new tool takes its place. If the session never runs
        again, the paused run's tools stay until the rail is removed. A ``Tool`` that
        several sessions activated stays until the last of their runs ends. The session's
        activation of such a new tool ends with its run; a registered hidden tool
        activated by name stays activated for the rest of the session.

        Args:
            session: The task's session (the one its rails see as ``ctx.session``).
            names: Names of registered hidden tools, or ``Tool`` objects.

        Returns:
            The activated names, in order.

        Raises:
            BaseError: Before anything changes, for an unknown name, a tool that is
                already visible to every session, one of this rail's helper tools,
                or a new tool whose name another tool already holds (other than one
                the session's paused run kept, which it replaces); and when a new
                tool can't be registered, after undoing the batch's registrations and
                replacements.
        """
        if session is None:
            raise build_error(StatusCode.AGENT_TOOL_NOT_FOUND, error_msg="activate_tools needs the task's session")
        registry = self._tool_search_registry
        session_id = _session_id_of(session)
        planned: dict[str, tuple[ToolCard, Tool | None]] = {}
        for entry in names:
            tool = entry if isinstance(entry, Tool) else None
            name = str(tool.card.name if tool is not None else entry or "").strip()
            planned[name] = (self._activation_card(name, tool, registry, session), tool)
        if not planned:
            return []
        if session_id is None and any(entry[1] is not None for entry in planned.values()):
            raise build_error(
                StatusCode.AGENT_TOOL_NOT_FOUND,
                error_msg="activate_tools needs a session with an id to register a new tool",
            )

        self._register_session_tools(registry, planned)
        for name, (card, _tool) in planned.items():
            if self._is_session_tool_card(card):
                self._session_tools[name][1].add(session_id)
        self._paused_run_tools.get(session_id, set()).difference_update(planned)

        fingerprints = {name: BM25ToolIndex.tool_fingerprint(card.tool_info()) for name, (card, _) in planned.items()}
        activated = list(planned)
        self._authorize_discovered_tools(session, activated, fingerprints=fingerprints)
        session.update_state(
            {_ACTIVATED_TOOLS_KEY: list(dict.fromkeys(self._get_activated_tools(session) + activated))}
        )
        self._append_trace(session, {"action": "activate_tools", "names": activated})
        logger.info("[ProgressiveToolRail] activated tools for one session: %s", activated)
        return activated

    def _register_session_tools(self, registry: Any, planned: dict[str, tuple[ToolCard, Tool | None]]) -> None:
        """Register the planned tools new to the agent, hidden; all of them or, on a failure, none.

        A planned tool whose name another card holds takes the place of a tool the session's paused run kept
        (the only such case ``_activation_card`` lets through); on a failure that tool is put back.
        """
        previous: dict[str, tuple[ToolExposure, bool | None]] = {}
        replaced: dict[str, tuple[ToolCard, set[str], Tool]] = {}
        try:
            for name, (card, tool) in planned.items():
                registered = registry.get(name) if tool is not None else None
                if tool is None or registered is card:
                    continue
                if registered is not None:
                    replaced[name] = self._session_tools.pop(name)
                    registry.remove_ability(name)
                previous[name] = (card.exposure, card.get_exposure_declared())
                card.exposure = ToolExposure.DEFERRED
                card.set_exposure_declared(True)
                result = registry.add_ability(card, tool)
                if not getattr(result, "added", False):
                    raise build_error(
                        StatusCode.TOOL_CARD_INVALID,
                        card=name,
                        reason="activate_tools could not register the tool",
                    )
                self._session_tools[name] = (card, set(), tool)
        except Exception:
            for name, (exposure, declared) in previous.items():
                card = planned[name][0]
                if self._is_session_tool_card(card):
                    self._unregister_session_tool(name)
                card.exposure = exposure
                card.set_exposure_declared(declared)
            for name, entry in replaced.items():
                registry.add_ability(entry[0], entry[2])
                self._session_tools[name] = entry
            raise

    def _release_session_tools(self, session: Any) -> None:
        """Let this session go of the tools activate_tools registered; unregister those no session holds."""
        session_id = _session_id_of(session)
        self._paused_run_tools.pop(session_id, None)
        released: set[str] = set()
        for name, (_card, owners, _tool) in list(self._session_tools.items()):
            if session_id is None or session_id not in owners:
                continue
            owners.discard(session_id)
            released.add(name)
            if not owners:
                self._unregister_session_tool(name)
        if released:
            self._invalidate_discovered_tools(session, released)
            session.update_state({_RELEASED_TOOLS_KEY: sorted(set(self._get_released_tools(session)) | released)})
            logger.info("[ProgressiveToolRail] released activated tools of an ended run: %s", sorted(released))

    def _unregister_session_tool(self, name: str) -> None:
        """Forget the tool activate_tools registered as ``name``; unregister it while it still holds the name."""
        card, _owners, _tool = self._session_tools.pop(name)
        registry = self._tool_search_registry
        if registry is None or registry.get(name) is not card:
            return
        try:
            registry.remove_ability(name)
        except Exception as exc:
            logger.warning("[ProgressiveToolRail] failed to remove activated tool '%s': %s", name, exc)

    def _activation_card(
        self,
        name: str,
        tool: Tool | None,
        registry: Any,
        session: Any,
    ) -> ToolCard:
        """The card activate_tools activates for ``name``; raises when it refuses the entry."""
        if not name:
            raise build_error(StatusCode.AGENT_TOOL_NOT_FOUND, error_msg="activate_tools got an empty tool name")
        if name in self._meta_tool_names:
            raise build_error(StatusCode.TOOL_CARD_INVALID, card=name, reason="a tool-search helper can't be activated")
        if registry is None:
            raise build_error(
                StatusCode.AGENT_TOOL_NOT_FOUND,
                error_msg="ProgressiveToolRail is not attached to an agent",
            )
        registered = registry.get(name)
        if tool is None and registered is not None and self._is_other_sessions_tool(registered, session):
            registered = None
        if registered is None:
            if tool is None:
                raise build_error(
                    StatusCode.AGENT_TOOL_NOT_FOUND,
                    error_msg=f"no hidden tool named '{name}' is registered",
                )
            return tool.card
        if not isinstance(registered, ToolCard):
            reason = "it is not a tool"
        elif tool is not None and registered is not tool.card and self._kept_by_paused_run(registered, session):
            return tool.card
        elif tool is not None and registered is not tool.card:
            reason = "another tool with this name is registered"
        elif getattr(registered, "exposure", ToolExposure.DIRECT) != ToolExposure.DEFERRED:
            reason = "it is already visible to every session"
        else:
            return registered
        raise build_error(StatusCode.TOOL_CARD_INVALID, card=name, reason=reason)

    def _get_activated_tools(self, session: Any) -> list[str]:
        if session is None:
            return []
        state = session.get_state(_ACTIVATED_TOOLS_KEY)
        if isinstance(state, list):
            return [str(item).strip() for item in state if str(item).strip()]
        return []

    @staticmethod
    def _get_released_tools(session: Any) -> list[str]:
        state = session.get_state(_RELEASED_TOOLS_KEY) if session is not None else None
        return [str(item) for item in state] if isinstance(state, list) else []

    def _unknown_tool_message(self, name: str, session: Any) -> str:
        """The refusal of a call to a tool this session doesn't have; one an ended run let go of says so."""
        if name in self._get_released_tools(session):
            return f"Tool '{name}' is no longer available. Search again with tool_search for a tool that does this."
        return f"Unknown tool '{name}'."

    def _authorize_discovered_tools(
        self,
        session: Any,
        names: List[str],
        *,
        fingerprints: Optional[Dict[str, str]] = None,
    ) -> None:
        """Record search hits (and activated tools) as callable for this session.

        A name the session holds again this way leaves its released list.
        """
        if session is None:
            return
        current = self._get_discovered_tools(session)
        self._set_discovered_tools(
            session,
            list(dict.fromkeys(current + names)),
            fingerprints=fingerprints,
        )
        released = self._get_released_tools(session)
        if any(name in released for name in names):
            session.update_state({_RELEASED_TOOLS_KEY: [name for name in released if name not in names]})

    def _get_discovered_tools(self, session: Any) -> List[str]:
        if session is None:
            return []
        state = session.get_state(_DISCOVERED_TOOLS_KEY)
        if isinstance(state, list):
            return [str(item).strip() for item in state if str(item).strip()]
        return []

    def _get_discovered_tool_fingerprints(
        self,
        session: Any,
    ) -> Optional[Dict[str, str]]:
        if session is None:
            return None
        state = _decode_name_map(session.get_state(_DISCOVERED_TOOL_FINGERPRINTS_KEY))
        if state is None:
            return None
        return {
            str(name).strip(): fingerprint.strip()
            for name, fingerprint in state.items()
            if str(name).strip() and isinstance(fingerprint, str) and fingerprint.strip()
        }

    def _set_discovered_tools(
        self,
        session: Any,
        names: List[str],
        *,
        fingerprints: Optional[Dict[str, str]] = None,
    ) -> None:
        if session is None:
            return
        normalized_names = list(
            dict.fromkeys(str(name).strip() for name in names if str(name).strip())
        )
        discovered_fingerprints = self._get_discovered_tool_fingerprints(session) or {}
        if fingerprints is not None:
            discovered_fingerprints.update(
                {
                    str(name).strip(): str(fingerprint).strip()
                    for name, fingerprint in fingerprints.items()
                    if str(name).strip() and str(fingerprint).strip()
                }
            )
        session.update_state(
            {
                _DISCOVERED_TOOLS_KEY: normalized_names,
                _DISCOVERED_TOOL_FINGERPRINTS_KEY: _encode_name_map(
                    {
                        name: discovered_fingerprints[name]
                        for name in normalized_names
                        if name in discovered_fingerprints
                    }
                ),
            }
        )

    def _invalidate_discovered_tools(self, session: Any, names: Set[str]) -> None:
        """Forget search authorizations for changed or removed deferred tools."""

        if session is None or not names:
            return
        current = self._get_discovered_tools(session)
        retained = [tool_name for tool_name in current if tool_name not in names]
        if retained != current:
            self._set_discovered_tools(session, retained)
        activated = self._get_activated_tools(session)
        still_activated = [tool_name for tool_name in activated if tool_name not in names]
        if still_activated != activated:
            session.update_state({_ACTIVATED_TOOLS_KEY: still_activated})

    async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
        """In direct mode, list the tools a ``tool_search`` found under ``loaded_tools`` in its result message.

        Where the model's provider runs the tool search on the client's side (DeepSeek's
        deepseek-flash), the request loads them in place from that list; elsewhere the list changes
        nothing. Only tools that still pass the ``tool_call`` checks are listed.
        """
        inputs = getattr(ctx, "inputs", None)
        if getattr(inputs, "tool_name", "") != ToolSearchTool.TOOL_NAME:
            return
        tool_msg = getattr(inputs, "tool_msg", None)
        result = getattr(inputs, "tool_result", None)
        if not isinstance(tool_msg, ToolMessage) or not isinstance(result, ToolOutput) or not result.success:
            return
        session = getattr(ctx, "session", None)
        if self._discovered_exposure(session, ctx.agent) != "direct":
            return
        ability_manager = getattr(ctx.agent, "ability_manager", None)
        loaded = []
        for found in result.data.get("results") or ():
            if self._discovered_tool_error(found["name"], session, ability_manager) is None:
                loaded.append({"name": found["name"], "description": found["description"],
                               "parameters": found["parameters"]})
        tool_msg.metadata = {**tool_msg.metadata, LOADED_TOOLS_KEY: loaded}

    async def before_tool_call(self, ctx: AgentCallbackContext) -> None:
        """Allow direct tools and only wrapper-dispatched deferred tools."""
        inputs = getattr(ctx, "inputs", None)
        tool_name = str(getattr(inputs, "tool_name", "") or "")
        if not tool_name or tool_name in self._meta_tool_names:
            return

        session = getattr(ctx, "session", None)
        ability_manager = getattr(ctx.agent, "ability_manager", None)
        card = ability_manager.get(tool_name) if ability_manager is not None else None
        if not isinstance(card, ToolCard):
            if (
                ctx.extra.get(_NESTED_TOOL_CALL_KEY)
                and tool_name in self._get_discovered_tools(session)
                and tool_name in {
                    str(getattr(tool, "name", "") or "")
                    for tool in self._cached_all_tool_infos
                }
            ):
                return
            self._reject_tool_call(ctx, self._unknown_tool_message(tool_name, session))
            return

        exposure = getattr(card, "exposure", ToolExposure.DIRECT)
        if exposure == ToolExposure.DIRECT:
            return

        if (
            ctx.extra.get(_NESTED_TOOL_CALL_KEY)
            and tool_name in self._get_discovered_tools(session)
        ):
            # Isolated rail tests and lightweight adapters may expose only the
            # cached ToolInfo inventory. The real AbilityManager path still
            # requires a registered card above; the fallback only confirms
            # that the name came from this rail's search catalog.
            return

        discovered_exposure = self._discovered_exposure(session, ctx.agent)
        if tool_name in self._offered_tool_names(session, discovered_exposure):
            # A found (direct mode) or activated tool called by its own name runs
            # after the same checks as the tool_call relay.
            error = self._discovered_tool_error(tool_name, session, ability_manager)
            if error is None:
                return
            self._reject_tool_call(ctx, error)
            return

        if self._is_other_sessions_tool(card, session):
            self._reject_tool_call(ctx, self._unknown_tool_message(tool_name, session))
            return

        self._reject_tool_call(
            ctx,
            f"Deferred tool '{tool_name}' must be found with tool_search before it can be called.",
        )

    @staticmethod
    def _reject_tool_call(ctx: AgentCallbackContext, message: str) -> None:
        """Prevent execution and provide a normal tool result to the model."""
        inputs = getattr(ctx, "inputs", None)
        tool_call = getattr(inputs, "tool_call", None)
        tool_call_id = str(getattr(tool_call, "id", "") or "")
        if not tool_call_id:
            tool_call_id = "unknown-tool-call"
        from openjiuwen.core.foundation.llm.schema.message import ToolMessage

        if hasattr(ctx, "extra"):
            ctx.extra["_skip_tool"] = True
        if inputs is not None:
            inputs.tool_result = {"error": message, "success": False}
            inputs.tool_msg = ToolMessage(content=message, tool_call_id=tool_call_id)

    @staticmethod
    def _build_tool_schema(tool: ToolInfo) -> Dict[str, Any]:
        """Return the exact model-callable schema represented by ToolInfo."""
        return {
            "name": str(getattr(tool, "name", "") or ""),
            "description": str(getattr(tool, "description", "") or ""),
            "parameters": ProgressiveToolRail._safe_serialize_parameters(
                getattr(tool, "parameters", None)
            ),
        }

    async def _sync_deferred_tool_attachment(
        self,
        ctx: AgentCallbackContext,
        *,
        current_tools: Optional[Dict[str, str]] = None,
        catalog_in_attachment: bool = False,
        force_rebuild: bool = False,
    ) -> None:
        """Publish only changes after the initial static catalog.

        The initial deferred-tool directory is captured in the stable system
        prompt for the session.  This attachment section is therefore empty on
        the first unchanged turn and is created only when the registered
        deferred catalog changes.  A full attachment snapshot is still used
        after context compaction or a bounded number of deltas.
        """

        session = getattr(ctx, "session", None)
        if session is None:
            return

        agent = getattr(ctx, "agent", None)
        manager = getattr(agent, "prompt_attachment_manager", None)
        add_section = getattr(manager, "add_section", None)
        if not callable(add_section):
            return

        session_id = self._get_attachment_session_id(ctx)
        if not session_id:
            return

        language = self._resolve_catalog_language(agent)
        current_tools = dict(
            current_tools
            if current_tools is not None
            else self._collect_deferred_tool_descriptions(agent)
        )
        current_tools = self._normalize_deferred_catalog(current_tools) or {}
        current_fingerprints = self._collect_deferred_tool_fingerprints(agent)
        registry_revision = self._get_registry_revision(agent)
        state = _decode_name_map(session.get_state(_DEFERRED_TOOL_CATALOG_STATE_KEY)) or {}

        initial_tools = self._normalize_deferred_catalog(state.get("initial_tools"))
        if initial_tools is None:
            initial_tools = dict(current_tools)
        initial_fingerprints = self._normalize_deferred_catalog(
            state.get(_DEFERRED_TOOL_CATALOG_INITIAL_FINGERPRINTS_STATE_KEY)
        )
        if initial_fingerprints is None:
            initial_fingerprints = dict(current_fingerprints)

        previous_tools = self._normalize_deferred_catalog(state.get("tools")) or {}
        previous_fingerprints = self._normalize_deferred_catalog(
            state.get(_DEFERRED_TOOL_CATALOG_FINGERPRINTS_STATE_KEY)
        )
        if previous_fingerprints is None:
            previous_fingerprints = {}
        initialized = bool(state.get("initialized"))
        previous_language = str(state.get("language") or "")
        try:
            # This is the last directory version, not the next attachment
            # write number.  It is incremented only after a real catalog diff
            # is found below.
            version = int(state.get("version", 1) or 1)
        except (TypeError, ValueError):
            version = 1
        version = max(version, 1)
        try:
            delta_count = int(state.get("delta_count", 0) or 0)
        except (TypeError, ValueError):
            delta_count = 0

        # Session state is normally persistent, but a hot reload, adapter
        # recreation, or a lightweight host can hand the rail a fresh Session
        # object.  The attachment manager still owns the latest materialized
        # directory in that case.  Recover that directory before calculating
        # the diff; otherwise the same removal/addition can be emitted again
        # with a new catalog version on every turn.
        existing_attachment = await self._get_deferred_tool_attachment(
            manager,
            session_id,
        )
        attachment_metadata = getattr(existing_attachment, "metadata", {}) or {}
        attachment_tools = self._normalize_deferred_catalog(
            attachment_metadata.get(_DEFERRED_TOOL_CATALOG_METADATA_KEY)
            if isinstance(attachment_metadata, dict)
            else None
        )
        if attachment_tools is not None:
            previous_tools = attachment_tools
            initialized = True
            attachment_fingerprints = self._normalize_deferred_catalog(
                attachment_metadata.get(_DEFERRED_TOOL_CATALOG_FINGERPRINTS_METADATA_KEY)
                if isinstance(attachment_metadata, dict)
                else None
            )
            if attachment_fingerprints is not None:
                previous_fingerprints = attachment_fingerprints
            attachment_language = (
                str(attachment_metadata.get("catalog_language") or "")
                if isinstance(attachment_metadata, dict)
                else ""
            )
            if attachment_language:
                previous_language = attachment_language
            try:
                attachment_version = int(
                    attachment_metadata.get("catalog_version", 0) or 0
                )
            except (TypeError, ValueError):
                attachment_version = 0
            if attachment_version:
                # The attachment stores the last materialized directory.  A
                # recovery snapshot must keep its directory version; only a
                # real diff below advances it.
                version = max(version, attachment_version)
            try:
                attachment_delta_count = int(
                    attachment_metadata.get("delta_count", 0) or 0
                )
            except (TypeError, ValueError):
                attachment_delta_count = 0
            if attachment_delta_count:
                delta_count = attachment_delta_count

        has_snapshot = False
        has_history_snapshot = getattr(manager, "has_history_snapshot", None)
        context = getattr(ctx, "context", None)
        if callable(has_history_snapshot) and context is not None:
            try:
                has_snapshot = bool(has_history_snapshot(context, session_id))
            except Exception as exc:
                logger.debug(
                    "[ProgressiveToolRail] failed to inspect attachment history: %s",
                    exc,
                )

        baseline_tools = previous_tools if initialized else initial_tools
        baseline_fingerprints = (
            previous_fingerprints if initialized else initial_fingerprints
        )
        added = {
            name: description
            for name, description in current_tools.items()
            if name not in baseline_tools
        }
        updated: Dict[str, str] = {}
        for name, description in current_tools.items():
            if name not in baseline_tools:
                continue
            if baseline_tools[name] != description:
                updated[name] = description
                continue
            if baseline_fingerprints.get(name) != current_fingerprints.get(name):
                updated[name] = description
        removed = sorted(name for name in baseline_tools if name not in current_tools)
        changed = bool(added or updated or removed)
        next_version = version + 1 if changed else version

        # Search authorizations are tied to the catalog entry that was
        # returned. Keep authorizations for unchanged tools, but invalidate
        # entries whose deferred card was modified or removed before the next
        # model call. This is the runtime counterpart of the directory update
        # wording: an old search result must not revive a changed/deleted tool.
        invalidated_names = set(updated) | set(removed)
        if invalidated_names:
            self._invalidate_discovered_tools(session, invalidated_names)

        missing_catalog = catalog_in_attachment and bool(current_tools) and existing_attachment is None
        if force_rebuild or missing_catalog:
            version = next_version
            next_delta_count = 0
            mode = "snapshot"
            content = render_deferred_tool_catalog_snapshot(current_tools, language=str(language), version=version)
        elif not initialized:
            # The initial static prompt is the baseline.  If registration
            # changed between startup and the first model call, report that
            # difference as the first attachment; otherwise emit nothing.
            if not changed:
                session.update_state(
                    {
                        _DEFERRED_TOOL_CATALOG_STATE_KEY: _encode_name_map(
                            {
                                **state,
                                "initialized": True,
                                "version": version,
                                "delta_count": 0,
                                "language": str(language),
                                "initial_tools": dict(initial_tools),
                                "tools": dict(current_tools),
                                _DEFERRED_TOOL_CATALOG_INITIAL_FINGERPRINTS_STATE_KEY: dict(
                                    initial_fingerprints
                                ),
                                _DEFERRED_TOOL_CATALOG_FINGERPRINTS_STATE_KEY: dict(
                                    current_fingerprints
                                ),
                                _DEFERRED_TOOL_REGISTRY_REVISION_METADATA_KEY: registry_revision,
                            }
                        )
                    }
                )
                return

            force_snapshot = False
            version = next_version
            next_delta_count = 1
            mode = "delta"
            content = render_deferred_tool_catalog_delta(
                added,
                updated,
                removed,
                language=str(language),
                version=version,
            )
        else:
            force_snapshot = (
                not has_snapshot
                or previous_language != str(language)
                or delta_count >= _DEFERRED_TOOL_FULL_SNAPSHOT_INTERVAL
            )
            if initialized and not force_snapshot and not changed:
                return

            if force_snapshot:
                version = next_version
                content = render_deferred_tool_catalog_snapshot(
                    current_tools,
                    language=str(language),
                    version=version,
                )
                mode = "snapshot"
                next_delta_count = 0
            else:
                version = next_version
                content = render_deferred_tool_catalog_delta(
                    added,
                    updated,
                    removed,
                    language=str(language),
                    version=version,
                )
                mode = "delta"
                next_delta_count = delta_count + 1

        try:
            await add_section(
                session_id=session_id,
                section=_DEFERRED_TOOL_ATTACHMENT_SECTION,
                content=content,
                kind=PromptAttachmentKind.TOOL,
                source=_DEFERRED_TOOL_ATTACHMENT_SOURCE,
                priority=75,
                metadata={
                    "catalog_version": version,
                    "catalog_mode": mode,
                    "catalog_language": str(language),
                    "delta_count": next_delta_count,
                    _DEFERRED_TOOL_CATALOG_METADATA_KEY: dict(current_tools),
                    _DEFERRED_TOOL_CATALOG_FINGERPRINTS_METADATA_KEY: dict(
                        current_fingerprints
                    ),
                    _DEFERRED_TOOL_REGISTRY_REVISION_METADATA_KEY: registry_revision,
                },
                content_kind="text/markdown",
            )
        except Exception as exc:
            if force_rebuild:
                raise
            logger.warning(
                "[ProgressiveToolRail] failed to update deferred-tool attachment: %s",
                exc,
            )
            return

        session.update_state(
            {
                _DEFERRED_TOOL_CATALOG_STATE_KEY: _encode_name_map(
                    {
                        "initialized": True,
                        "version": version,
                        "delta_count": next_delta_count,
                        "language": str(language),
                        "initial_tools": dict(initial_tools),
                        "tools": dict(current_tools),
                        _DEFERRED_TOOL_CATALOG_INITIAL_FINGERPRINTS_STATE_KEY: dict(
                            initial_fingerprints
                        ),
                        _DEFERRED_TOOL_CATALOG_FINGERPRINTS_STATE_KEY: dict(
                            current_fingerprints
                        ),
                        _DEFERRED_TOOL_REGISTRY_REVISION_METADATA_KEY: registry_revision,
                    }
                )
            }
        )

    @staticmethod
    def _normalize_deferred_catalog(value: Any) -> Optional[Dict[str, str]]:
        """Normalize a serialized deferred-tool directory.

        ``None`` means that no recoverable catalog was supplied.  An empty
        dictionary is a valid catalog: it represents a session whose current
        deferred registry is empty and must not be confused with missing
        state.
        """

        if value is None:
            return None
        if not isinstance(value, dict):
            return None
        # Nested dicts are dotted names expanded by legacy state; drop them.
        return dict(sorted({
            str(name): str(description or "")
            for name, description in value.items()
            if str(name).strip() and not isinstance(description, dict)
        }.items()))

    @staticmethod
    def _get_registry_revision(agent: Any = None) -> Optional[int]:
        """Return the ability-registry revision when the host provides it."""

        ability_manager = getattr(agent, "ability_manager", None)
        revision = getattr(ability_manager, "registry_revision", None)
        return int(revision) if isinstance(revision, int) else None

    @staticmethod
    async def _get_deferred_tool_attachment(
        manager: Any,
        session_id: str,
    ) -> Any:
        """Read the currently materialized deferred catalog attachment."""

        list_by_filter = getattr(manager, "list_by_filter", None)
        if not callable(list_by_filter):
            return None
        try:
            result = list_by_filter(
                session_id=session_id,
                section=_DEFERRED_TOOL_ATTACHMENT_SECTION,
                source=_DEFERRED_TOOL_ATTACHMENT_SOURCE,
            )
            if inspect.isawaitable(result):
                result = await result
            if isinstance(result, (list, tuple)) and result:
                return result[0]
        except Exception as exc:
            logger.debug(
                "[ProgressiveToolRail] failed to recover deferred-tool attachment: %s",
                exc,
            )
        return None

    @staticmethod
    def _get_attachment_session_id(ctx: AgentCallbackContext) -> Optional[str]:
        """Resolve a session id without requiring every callback test double."""

        session = getattr(ctx, "session", None)
        get_session_id = getattr(session, "get_session_id", None)
        if callable(get_session_id):
            try:
                session_id = get_session_id()
                if session_id:
                    return str(session_id)
            except Exception as exc:
                logger.debug(
                    "[ProgressiveToolRail] failed to resolve session id from "
                    "session.get_session_id: %s",
                    exc,
                )

        session_id = getattr(session, "session_id", None)
        if session_id:
            return str(session_id)

        context = getattr(ctx, "context", None)
        get_context_session_id = getattr(context, "session_id", None)
        if callable(get_context_session_id):
            try:
                session_id = get_context_session_id()
                if session_id:
                    return str(session_id)
            except Exception as exc:
                logger.debug(
                    "[ProgressiveToolRail] failed to resolve session id from "
                    "context.session_id: %s",
                    exc,
                )
        elif get_context_session_id:
            return str(get_context_session_id)
        return None

    def _collect_deferred_tool_descriptions(self, agent: Any = None) -> Dict[str, str]:
        """Read the current deferred-tool directory in deterministic order."""
        descriptions = {
            str(getattr(document.tool_info, "name", "") or ""): (
                document.display_description
            )
            for document in self._list_registered_deferred_tool_documents(agent)
            if str(getattr(document.tool_info, "name", "") or "")
        }
        return dict(sorted(descriptions.items()))

    def _collect_deferred_tool_fingerprints(self, agent: Any = None) -> Dict[str, str]:
        """Read schema-aware versions of the current deferred-tool directory."""
        fingerprints = {
            str(getattr(tool, "name", "") or ""): BM25ToolIndex.tool_fingerprint(tool)
            for tool in self._list_registered_deferred_tool_infos(agent)
            if str(getattr(tool, "name", "") or "")
        }
        return dict(sorted(fingerprints.items()))

    def _ensure_initial_deferred_catalog(
        self,
        ctx: AgentCallbackContext,
        *,
        current_tools: Optional[Dict[str, str]] = None,
    ) -> Dict[str, str]:
        """Capture the session's immutable initial deferred-tool directory."""
        session = getattr(ctx, "session", None)
        agent = getattr(ctx, "agent", None)
        if session is None:
            return dict(
                current_tools
                if current_tools is not None
                else self._collect_deferred_tool_descriptions(agent)
            )

        state = _decode_name_map(session.get_state(_DEFERRED_TOOL_CATALOG_STATE_KEY)) or {}

        initial_tools = self._normalize_deferred_catalog(state.get("initial_tools"))
        if initial_tools is not None:
            return initial_tools

        if current_tools is None:
            current_tools = self._collect_deferred_tool_descriptions(agent)
        seed_tools = (
            state.get("tools")
            if state.get("initialized") and isinstance(state.get("tools"), dict)
            else current_tools
        )
        initial_tools = self._normalize_deferred_catalog(seed_tools) or {}
        session.update_state(
            {
                _DEFERRED_TOOL_CATALOG_STATE_KEY: _encode_name_map(
                    {
                        **state,
                        "initial_tools": dict(initial_tools),
                    }
                )
            }
        )
        return initial_tools

    def _append_trace(self, session: Any, event: Dict[str, Any]) -> None:
        """Append progressive-tool discovery trace into session state."""
        if session is None:
            return
        trace = session.get_state(_DISCOVERY_TRACE_KEY)
        if not isinstance(trace, list):
            trace = []
        trace.append(event)
        session.update_state({_DISCOVERY_TRACE_KEY: trace})

    @staticmethod
    def _build_tool_summary(tool: ToolInfo, *, detail_level: int = 1) -> Dict[str, Any]:
        """Build structured tool summary payload."""
        name = str(getattr(tool, "name", "") or "")
        description = str(getattr(tool, "description", "") or "")
        parameters = getattr(tool, "parameters", None)

        payload: Dict[str, Any] = {
            "name": name,
            "description": description,
        }

        if detail_level >= 2:
            payload["parameter_summary"] = ProgressiveToolRail._parameters_summary(parameters)

        if detail_level >= 3:
            payload["parameters"] = ProgressiveToolRail._safe_serialize_parameters(parameters)

        return payload

    @staticmethod
    def _safe_serialize_parameters(parameters: Any) -> Any:
        """Safely serialize tool parameter schema."""
        try:
            if inspect.isclass(parameters) and issubclass(parameters, BaseModel):
                try:
                    return parameters.model_json_schema()
                except Exception:
                    return str(parameters)
            if isinstance(parameters, dict):
                return parameters
            return str(parameters)
        except Exception as exc:
            logger.warning(f"[ProgressiveToolRail] failed to serialize parameters: {exc}")
            return str(parameters)

    @staticmethod
    def _parameters_summary(parameters: Any) -> str:
        """Build a short textual summary of parameters."""
        try:
            if inspect.isclass(parameters) and issubclass(parameters, BaseModel):
                fields = getattr(parameters, "model_fields", None)
                if isinstance(fields, dict):
                    names = list(fields.keys())
                    return f"fields: {', '.join(names)}" if names else "no declared fields"

            if isinstance(parameters, dict):
                props = parameters.get("properties")
                if isinstance(props, dict) and props:
                    return f"fields: {', '.join(props.keys())}"
                if parameters:
                    return f"schema keys: {', '.join(parameters.keys())}"
                return "empty schema"

            if parameters is None:
                return "no parameters"

            return str(parameters)
        except Exception as exc:
            logger.warning(f"[ProgressiveToolRail] failed to summarize parameters: {exc}")
            return "parameter summary unavailable"

    @staticmethod
    def _parameters_to_text(parameters: Any) -> str:
        """Flatten parameter summary and raw schema into searchable text."""
        summary = ProgressiveToolRail._parameters_summary(parameters)
        raw = ProgressiveToolRail._safe_serialize_parameters(parameters)
        return f"{summary} {raw}"

    @staticmethod
    def _get_prompt_builder(ctx: AgentCallbackContext) -> SystemPromptBuilder:
        """Fetch persistent SystemPromptBuilder from agent."""
        agent = getattr(ctx, "agent", None)
        if agent is None:
            raise RuntimeError("ProgressiveToolRail requires ctx.agent to exist.")

        builder = getattr(agent, "system_prompt_builder", None)
        if not isinstance(builder, SystemPromptBuilder):
            raise RuntimeError(
                "ProgressiveToolRail requires agent.system_prompt_builder "
                "to be an instance of SystemPromptBuilder."
            )
        return builder

__all__ = [
    "ProgressiveToolRail",
]
