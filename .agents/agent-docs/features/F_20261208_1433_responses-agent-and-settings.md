---
id: F_20261208_1433_responses-agent-and-settings
title: "Responses phase 4: one mode setting, agent updates, tool search and outside apps"
type: F
author: AlbertYulius
author_email: albert.yulius.ramahalim@huawei.com
date: 2026-12-08
designs:
  - D-20261127-1102-responses-native-support
modules:
  - openjiuwen/core/foundation/llm
  - openjiuwen/core/single_agent
  - openjiuwen/core/application
  - openjiuwen/core/controller
  - openjiuwen/harness
  - openjiuwen/harness/cli
  - openjiuwen/harness/manifest
  - openjiuwen/harness/moa
  - openjiuwen/harness/prompts
  - openjiuwen/harness/rails
  - openjiuwen/harness/schema
  - openjiuwen/harness/subagents
  - openjiuwen/harness/tools
  - openjiuwen/harness/tools/browser_move
  - openjiuwen/harness_protocol
  - openjiuwen/harness_providers
  - openjiuwen/agent_teams/harness
files:
  - openjiuwen/agent_teams/harness/protocol_adapter.py
  - openjiuwen/core/application/llm_agent/llm_controller.py
  - openjiuwen/core/application/workflow_agent/workflow_event_handler.py
  - openjiuwen/core/controller/legacy/utils.py
  - openjiuwen/core/foundation/llm/model.py
  - openjiuwen/core/foundation/llm/model_clients/responses_model_client.py
  - openjiuwen/core/foundation/llm/routing/compiler.py
  - openjiuwen/core/foundation/llm/schema/mode_info.py
  - openjiuwen/core/foundation/llm/utils/openai_urls.py
  - openjiuwen/core/foundation/llm/utils/responses_utils.py
  - openjiuwen/core/single_agent/agents/_model_stream.py
  - openjiuwen/core/single_agent/agents/react_agent.py
  - openjiuwen/core/single_agent/legacy/react_agent.py
  - openjiuwen/core/single_agent/rail/base.py
  - openjiuwen/core/single_agent/rail/model_backup.py
  - openjiuwen/harness/cli/agent/config.py
  - openjiuwen/harness/cli/agent/factory.py
  - openjiuwen/harness/cli/cli.py
  - openjiuwen/harness/cli/ui/renderer.py
  - openjiuwen/harness/cli/ui/repl.py
  - openjiuwen/harness/deep_agent.py
  - openjiuwen/harness/manifest/harness_elements.py
  - openjiuwen/harness/moa/proposal.py
  - openjiuwen/harness/prompts/prompt_attachment_manager.py
  - openjiuwen/harness/prompts/sections/progressive_tool_rail.py
  - openjiuwen/harness/prompts/tools/tool_search.py
  - openjiuwen/harness/rails/model_anomaly_detection_rail.py
  - openjiuwen/harness/rails/progressive_tool_rail.py
  - openjiuwen/harness/schema/config.py
  - openjiuwen/harness/schema/deep_agent_spec.py
  - openjiuwen/harness/subagents/browser_agent.py
  - openjiuwen/harness/tools/browser_move/decision/policy_model.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/agents.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/config.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/main.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/runtime.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/service.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime_mcp_server.py
  - openjiuwen/harness/tools/browser_move/utils/env.py
  - openjiuwen/harness/tools/tool_discovery/tool_search.py
  - openjiuwen/harness_protocol/models.py
  - openjiuwen/harness_providers/io_adapter.py
  - openjiuwen/harness_providers/native/__init__.py
  - openjiuwen/harness_providers/native/harness.py
  - openjiuwen/harness_providers/native/model_stream.py
  - tests/system_tests/harness/tools/browser_move/test_browser_tools.py
  - tests/system_tests/harness/tools/browser_move/test_playwright_runtime.py
  - tests/unit_tests/agent/react_agent/test_react_agent_stream_updates.py
  - tests/unit_tests/agent_teams/harness/test_protocol_adapter.py
  - tests/unit_tests/cli/test_auto_harness_cli.py
  - tests/unit_tests/cli/test_cli_api_mode.py
  - tests/unit_tests/cli/test_renderer_stream_restart.py
  - tests/unit_tests/core/foundation/llm/test_api_mode_older_builders.py
  - tests/unit_tests/core/foundation/llm/test_init_model_request_extras.py
  - tests/unit_tests/core/foundation/llm/test_model_group_routing_compiler.py
  - tests/unit_tests/core/foundation/llm/test_responses_reasoning_plan.py
  - tests/unit_tests/core/foundation/llm/test_responses_url_and_headers.py
  - tests/unit_tests/core/single_agent/rail/test_model_backup_rail.py
  - tests/unit_tests/core/single_agent/test_react_agent_model_access.py
  - tests/unit_tests/harness/moa/test_moa_proposal_output_budget.py
  - tests/unit_tests/harness/test_deep_agent.py
  - tests/unit_tests/harness/test_model_anomaly_detection_rail.py
  - tests/unit_tests/harness/test_prompt_attachment_manager.py
  - tests/unit_tests/harness/test_tool_search_contract.py
  - tests/unit_tests/harness/test_tool_search_mid_task.py
  - tests/unit_tests/harness/tools/browser_move/test_browser_api_mode.py
  - tests/unit_tests/harness/tools/browser_move/test_browser_fact_handoff.py
  - tests/unit_tests/harness/tools/browser_move/test_create_browser_agent.py
  - tests/unit_tests/harness_protocol/test_protocol.py
  - tests/unit_tests/harness_providers/test_io_adapter.py
  - tests/unit_tests/harness_providers/test_native_model_stream.py
---

# Responses phase 4: one mode setting, agent updates, tool search and outside apps

## Basis

- Design: `D-20261127-1102-responses-native-support` (native Responses API support, issue #2898). The phase-4 rows of the roadmap in section 6.1 ("Agent and settings"), with:
  - section 5.3.5 (D-02) for the mode setting;
  - section 5.7 (D-11, D-12), the agent and outside-apps parts, for passing updates on, stopping, retrying and outside apps;
  - section 5.5 (D-09), the tool-search part, for direct tool search and `activate_tools`;
  - sections 5.8 and 8.4 (V-11 to V-13) for the failure rules and the checks.
- Specs: the tool-search change updates the harness tools spec S_05, and the outside-apps change the harness-providers spec S_19. The rails spec S_04 is not updated; see the known leftovers.
- Date: 2026-12-08.
- Delivered: phase 4, in four changes, each on its own branch:
  - on the reasoning change: the mode-setting change;
  - on the stream-updates change: the agent-updates change;
  - on the tools-mid-task change: the tool-search change;
  - on the agent-updates change: the outside-apps change.

## Decision ownership

This record continues the phase 3 record, `F_20261208_1345_responses-four-abilities`. Phase 3's decisions stay there. This record adds the decisions made while building phase 4 and the points where the work differs from the design.

It closes two of the three phase 3 hand-offs to this phase. The third stays open:

- **Code that counts or times chunks skips update-only chunks.** Done by the agent-updates change: ReActAgent's chunk count and first-token time, its chunk inspectors, the MoA proposal model and the browser policy model. The context engine needed no change: it reads ReActAgent's count.
- **A `Model.stream` timeout gets a closing update.** Done by the agent-updates change. `Model.stream` is unchanged; the agent writes its own `stream_interrupted` update with reason `timeout`.
- **Rewritten text and the updates.** Still open. Phase 3 asked for a decision before the outside-apps change passed updates to other apps; none was made, and updates are kept as received, as phase 3 left them. The agent passes a chunk's updates on after the stream's output callbacks ran, and does not match them to rewritten text. The outside-apps change sends no text from the updates: hosts get text and reasoning from the agent's output frames, which carry any rewrite. Only tool-call arguments reach hosts from the updates, as received; see the known leftovers.

The phase 3 leftover about a refused image layout that arrives as a stream error after HTTP 200 stays open. The agent-updates change retries broken streams only.

## What was built

1. **One mode setting wherever a model is built.**
   - `init_model(..., api_mode=None)` and `ReActAgentConfig.configure_model_client(..., api_mode=None)`. The value goes to `ModelClientConfig.api_mode` and is never sent. Unset means Chat Completions; nothing picks a mode on its own.
   - Four older `model_info` builders (`LLMController`, `IntentDetector`, the legacy controller's `ReasonerUtils`, the legacy ReActAgent) move `api_mode` from the model info's extra fields into the client config. Before, it went out as a stray request field and the client stayed on Chat.
   - CLI: `--api-mode`, then `OPENJIUWEN_API_MODE`, then `apiMode` in `settings.json`. An unknown value is refused, naming all three places. The auto-harness and REPL auto-harness models take the mode too.
   - Browser worker: the parent model's mode goes through `BrowserAgentRuntime`, `BrowserService` and `build_browser_worker_agent`. The separate MCP-server process reads `MODEL_API_MODE`. The two browser system tests pass the mode the same way.
   - Prompt attachments stay user messages in Responses mode, as on Anthropic routes, even on DashScope.
   - Wrong addresses: a GLM Chat base (Zhipu, Z.ai and the coding plan's base) in Responses mode is refused when the client is built, and the error names GLM's Responses base. A 404 or 405 from `/responses` adds a hint to check `api_base` or leave `api_mode` unset.
   - A model group with a routing strategy logs one warning per route that asks for Responses, and still calls every route through Chat. A group without a strategy keeps Responses and logs nothing.
2. **The agent passes updates on, stops an answer partway and retries broken streams.**
   - `stream_model_events` and `interrupt_stream_on_steer` on `ReActAgentConfig` and `DeepAgentConfig`, both off. DeepAgent copies them to the inner ReAct agent, on create and on hot reload.
   - With `stream_model_events` on, the agent asks `Model.stream` for updates and writes each as an `llm_stream_event` frame, before the chunk's text or reasoning frames. Update-only chunks are never counted, timed or shown to chunk inspectors.
   - Closing update: when updates started and none closed them, the agent writes its own `stream_interrupted` update with the open item ids. Its reason is the broken stream's own reason, `timeout`, `model_error` or `stream_stopped`.
   - Stop: a rail calls `ctx.request_model_stream_stop(reason)`; the first request wins. With `interrupt_stream_on_steer` on, a waiting steer does the same (reason `steering`). The agent checks after every chunk and leaves the stream. The stopped answer keeps its text and drops its tool calls unrun. The turn then takes a waiting steer, honours a force-finish, or ends with that text and the new termination reason `stream_stopped`.
   - Restart notice: when a failed attempt showed something (an update, text or reasoning) and the call is retried, the new attempt first writes an `llm_stream_restart` frame (`reason`, `retry`) to every caller, with updates on or off.
   - Retry: `ModelAnomalyDetectionRail` retries a `ResponsesStreamInterruptedError` up to `stream_interrupt_max_retries` times (default 2), with its backoff schedule, whatever was shown. Each model call has its own budget. Cancelled streams, context-length errors and "don't retry" markers are not retried. Broken streams no longer use the transient-failure budget (3) before output.
   - `ModelBackupRail`: a cancelled stream switches nothing. A broken stream that another rail already retries keeps the model; the backup takes over once those retries are used up.
   - The CLI prints one dim line on a restart: "connection lost, retrying", or "answer interrupted, retrying" for other reasons. It is meant to drop the partial answer too, but doesn't; see the known leftovers.
3. **Tool search offers found tools directly, and code adds tools to one task.**
   - `DeepAgentConfig.progressive_tool_discovered_exposure`: `"relay"` (default, as before), `"direct"` or `"auto"`. The spec and manifest inputs take it as `discovered_exposure`.
   - Direct mode: the session's found tools go at the end of the tool list, in the order found, while they are still registered, still hidden and unchanged (same fingerprint). The model calls them by their own name. A direct call runs the same checks as `tool_call` and gets the same refusals. The rules section, the `tool_search` description and its result say so, in English and Chinese. Relay text is unchanged.
   - `"auto"` is direct when the model is in Responses mode and its request plan announces tools added mid-task (OpenAI's own host, the ChatGPT login, Moonshot, unless `announce_tools` is off). It is relay everywhere else. The rail decides at the session's first model call, keeps the result in session state and logs it.
   - `ProgressiveToolRail.activate_tools(session, names)` takes names of hidden tools already on the agent, or `Tool` objects new to it. Activated tools are offered in every mode. A new tool is registered hidden and belongs to its session: other sessions don't see it in the catalog, the search index or the fingerprints, and their direct calls to it are refused as an unknown tool. The rail removes it in `uninit`. A refusal raises `AGENT_TOOL_NOT_FOUND` or `TOOL_CARD_INVALID`.
4. **Outside apps ask for live model updates.**
   - `HostCapability.MODEL_STREAM_OBSERVATION`, optional. The `native` and `native_v2` harnesses list it.
   - When a host declares it, the harness turns on `stream_model_events`: on the DeepAgent config, so a hot reload keeps it, and on the live inner agent. `native_v2` does this after `agent.start`, which may rebuild the inner agent.
   - Each output item the model writes becomes one `ItemLifecycleEvent` sequence with its own item type. STARTED; for a call, `UPDATED` events with its arguments in batches (at 1 KB, at the next update once the first delta is 200 ms old, or before the item completes); then one COMPLETED with a `status`, and for a call its `call_id`, `name` and whole `arguments`.
   - A closing update completes every open item (`interrupted`, `failed`, `cancelled` or the response's status) with its reason. Items still open at the turn's end complete as `interrupted`, reason `aborted` or `turn_ended`.
   - Item ids are unique within a turn: a provider id seen before gets `#n`, and an item without one gets `model-item:n`.
   - On a restart, for every host, the turn result drops the failed attempt's text and reasoning, and the restart goes out as the same `llm_stream_restart` provider event as before. An observing host first gets the open items closed and a SNAPSHOT of each output block that changed.
   - Hosts that don't declare the capability get no model items; `llm_stream_event` frames are dropped for them.
   - `HarnessIOAdapter` turns the restart provider event back into an `llm_stream_restart` chunk.

## Development decisions

The mode-setting change:

- **The browser worker gets the mode only,** not the whole client config (the design allows either). The diff stays small and away from the browser-screenshot fix's hunks. Custom headers and client extensions still don't reach the worker, as before.
- **The browser variable is `MODEL_API_MODE`,** like `MODEL_PROVIDER`, `MODEL_API_BASE` and `MODEL_NAME`. A bare `API_MODE` is too generic to read from the environment.
- **The CLI keeps its own list of modes.** Its config module is imported before the SDK's logger is set up, so it must not import core. A test keeps the list equal to `LLMApiMode`.
- **The CLI checks the mode in `CLIConfig.validate`,** not with `click.Choice`, so values from the variable and `settings.json` are checked too.
- **The GLM check runs when the client is built,** so a wrong base fails before the first call.
- **The address hint sits in the shared HTTP error helper,** so the ChatGPT-login transport gets it too. Its wording names no field and no refusal marker, so the refused-setting retry can't read it as a refused field.
- **The routing warning is per route.** It reads the route's `client_options`, where a route's mode is set.

The agent-updates change:

- **The restart notice goes out only when the failed attempt showed something.** If nothing was shown, there is nothing to drop. The new attempt writes it, so it goes out only when a retry really happens, whichever rail asked and whatever the failure.
- **`retry` is the new attempt's number,** 1 for the first retry.
- **Timeouts and other model errors close the updates too,** with reasons `timeout` and `model_error`. They are kept apart from the broken-stream reasons because the provider may still be working. A timeout is retried by the rail's existing timeout path, not from the broken-stream budget.
- **One closing update per sequence that started;** none if updates never started.
- **The retry limit follows the design's suggestion:** 2 by default, with backoff. A drop while tool-call arguments are written counts the same as a drop during text.
- **The backup rail leaves a cancel alone, and a drop another rail retries.** A cancel is deliberate. The anomaly rail runs first (priority 70 against 50), so the backup rail sees its retry request. The anomaly rail resets its count when the budget runs out, so the backup model gets its own retries. Without the anomaly rail, a broken stream switches at once, as before.
- **A stop takes effect at the next chunk,** update-only chunks included. A stop asked for while no answer streams is dropped when the next model call starts. A non-streamed `invoke` can't be stopped.
- **The stopped text is stored, without tool calls,** so the next model call sees what the user saw. A blank answer stores nothing.
- **Chunk inspectors don't see update-only chunks,** since those hold no output.
- **The CLI's partial answer** is everything since the last frame that is not text, reasoning, an update or a restart. This misses the answer when a `context.usage` frame comes between; see the known leftovers.

The tool-search change:

- **Why "auto" decides as it does.** Where the model announces tools, a found tool goes into an `additional_tools` item, so the top-level list and the cached start of the request stay the same. Elsewhere, direct mode would change the top-level list mid-task and miss the cache. Deciding once per session keeps a session from switching mid-task.
- **`tool_call` stays in direct mode,** as a backup for a model that ignores the rule (one OpenRouter run did). The top-level list then doesn't change when the mode is decided.
- **Direct calls and `tool_call` share one set of checks,** so a tool that changed or left gets the same message either way, and the model can search again.
- **Activated tools show in relay mode too:** a tool added to a running task should reach the model. They are also recorded as found, with fingerprints, so the same checks and `tool_call` work for them.
- **A `Tool` passed to `activate_tools` is set to hidden and registered with `add_ability`;** the rail records which sessions own it. So a `Tool` needs a session id. The parameter keeps the design's name, `names`.
- **All or nothing.** Every entry is checked before anything changes, so one bad entry leaves the session as it was.
- **No change to `deep_agent.py` or `factory.py`.** `create_deep_agent` already passes the field to `DeepAgentConfig`, and the rail reads it there.

The outside-apps change:

- **Items carry structure, not text.** Text and reasoning stay output deltas, unchanged for every host, so nothing is sent twice. Tool-call arguments are the exception, since no output event carries them.
- **Declaring the capability only observes.** It does not set `interrupt_stream_on_steer`; whether a steer cuts an answer stays with the agent's owner.
- **The restart stays a provider event,** so hosts that already match `llm_stream_restart` keep working. Observing hosts get the item closes and snapshots first, so they never rebuild the text themselves.
- **The failed answer is the last run of answer frames** (text, reasoning, updates). Any other frame ends a run, so the `context.usage` frame that the agent writes between the failed attempt and the restart doesn't hide it.
- **Argument batches are checked at the next update,** not by a timer: no task per item, nothing to cancel at the turn's end, and a COMPLETED always sends the batch first.
- **Every item type passes through,** hosted-tool types included.
- **A broken item completes with a status** (`interrupted`, `failed`, `cancelled`). The protocol has no failed item kind.
- **A bad update payload is dropped,** never raised.

## Deviations from the design

- **The mode-setting change:** four older builders get the fix, not three. The legacy ReActAgent had the same stray-field bug.
- **The agent-updates change:**
  - No restart notice when the failed attempt showed nothing. Section 5.7 sends one before each retry.
  - The agent's own closing update, and its reasons `timeout`, `model_error` and `stream_stopped`, are not in the design.
  - The backup rail's rule is not in the design.
  - The CLI says "answer interrupted, retrying" for reasons other than a lost connection. The design names only the connection-lost line.
  - Section 6.3 does not list the backup rail, the MoA proposal model, the browser policy model or the CLI renderer.
- **The tool-search change:**
  - Section 6.3 lists `deep_agent.py`, `factory.py` and an agent-mode-rail test for it. None needed a change.
  - `activate_tools` takes `Tool` objects as well as names, and relay mode shows activated tools. Section 5.5 says neither how a new tool is passed nor whether relay mode shows it.
  - DeepSeek's client-run tool search, which section 5.5 offers for deepseek-flash, is not done.
- **The outside-apps change:**
  - Every item type passes through. The design names three.
  - Observing hosts get SNAPSHOT events on a restart. The design has none.
  - The restart also trims the turn result for hosts that don't observe. Before, the final text was the partial answer followed by the retried one. It is the only change in the protocol events those hosts get.
  - The IO adapter now turns the restart event into a chunk. Before, it dropped it like other provider events.
- **New public names not in the design's tables,** all additive:
  - `AgentTerminationReason.STREAM_STOPPED`, and `consume_model_stream_stop()`, `has_model_stream_stop_request` and `has_retry_request` on the callback context;
  - the `llm_stream_restart` output frame;
  - `MODEL_API_MODE` and `RuntimeSettings.api_mode` for the browser runtime;
  - `discovered_exposure` on `ProgressiveToolSpec` and the manifest's `ProgressiveToolInput`;
  - `STREAM_RESTART_EVENT_TYPE` and `enable_model_stream_events` in `openjiuwen.harness_providers.native`, and `STREAM_RESTART` in the IO adapter.

## Evidence

| Date / scope | Version and environment | Command or record | Result | Gaps |
| --- | --- | --- | --- | --- |
| 2026-12-08, mode-setting change: the LLM tests | the change's tip `39e6ad8ae`; Windows 11, Python 3.11, fake model servers | pytest on the folder | 1413 passed, 3 skipped, the saved request copies included | no wide run; the new tests not run without the change |
| 2026-12-08, mode-setting change: the LLM-agent, workflow-agent and single-agent tests; the CLI tests; the prompt-attachment tests | same | pytest on those folders and files | 281 passed; 50 passed; 26 passed | — |
| 2026-12-08, mode-setting change: the browser tests | same, with `PYTHONUTF8=1` | pytest on `harness/tools/browser_move/`, then on the browser rail and subagent tests | 1562 passed, 66 skipped; then 66 passed. Without UTF-8 mode, `test_browser_task_integrity.py` fails on the Windows console's cp1252 encoding; the change doesn't touch it | browser system tests not run |
| 2026-12-08, mode-setting change, live | `39e6ad8ae`; Windows 11, Python 3.11; real OpenRouter calls | three ways of building a model on `openai/gpt-5.6-luna`; each request's address and body keys recorded, never headers | `init_model(api_mode="responses")` and a ReAct agent's `configure_model_client`: `ResponsesModelClient`, one request each to `/responses`, no `api_mode` in the body, answer "ok". The CLI's `run` with `OPENJIUWEN_API_MODE=responses`: two model requests to `/responses` (the image probe, then the turn with 25 tools), exit 0. No request went to `/chat/completions` | the `--api-mode` flag by a unit test only; no GLM endpoint called |
| 2026-12-08, agent-updates change: its new and changed test files, the saved request copies and the stream-updates tests | the change's tip `1e44cbf78`; Windows 11, Python 3.11, fake model servers and scripted streams | pytest on those files | 400 passed | — |
| 2026-12-08, agent-updates change: neighbour tests | same | pytest on `agent/react_agent`, `core/single_agent`, `harness/moa`, `cli`, and the inner max-iterations and rail event-routing tests | 1108 passed, 2 errors: setup errors in one budget test, which fail the same way on the base `4f808bab3` | no wide run; the new tests not run without the change |
| 2026-12-08, agent-updates change, live | `1e44cbf78`; Windows 11, Python 3.11; real OpenRouter calls, a real ChatGPT login and a fake server | a ReAct agent with updates on; a rail that stops the answer after 60 characters of text, and one that stops it at the first tool-call chunk; a fake server that cuts the stream after a text delta, then replies in full | OpenRouter `openai/gpt-5.6-luna`: 44 update frames beside 40 text frames; every update rebuilt as a `ModelStreamEvent`; the deltas equal the text frames and the answer. The text stop: `stream_stopped`, 65 characters of output, a closing update with the stop's reason. The tool-call stop: `stream_stopped`, no output, the tool not run, a closing update naming the open call. ChatGPT login `gpt-6.2-sol`: the same three results. Fake server: 2 requests; text, then `llm_stream_restart` (`connection_lost`, retry 1), then text; the closing update named the open message; the answer was the second reply whole | one run each; no live broken stream or timeout; no steer stop |
| 2026-12-08, tool-search change: the two tool-search test files | the change's tip `d51b14370`; Windows 11, Python 3.11, fake model servers | pytest | 34 passed. Neighbouring harness suites: 236 passed. The saved request copies: 34 passed | no wide run; the new tests not run without the change |
| 2026-12-08, tool-search change, live | `d51b14370`; Windows 11, Python 3.11; a real ChatGPT login and real OpenRouter calls | an agent that searches for a price tool, then calls it; an agent whose first tool activates the price tool; a second task on the same agent; requests recorded | ChatGPT login `gpt-5.6-luna`, `"auto"` (decided direct): search 1 of 1, activation 1 of 1. The top-level list stayed fixed; the price tool was announced in place on calls 2 and 3. OpenRouter `openai/gpt-5.6-luna`, `"direct"`: the price tool joined the top-level list from call 2; it was called by its own name in 3 of 4 runs and through `tool_call` in the other, still with the right answer; activation 1 of 1. The second task never saw the activated tool | Kimi and DeepSeek not called |
| 2026-12-08, outside-apps change: `harness_providers`, `harness_protocol`, `agent_teams/harness` and the external member-runtime test | the change's tip `1012f40e2`; Windows 11, Python 3.11, scripted streams | pytest | 458 passed, 2 skipped, 8 failed, all in files the change doesn't touch, and the same 8 fail without the change: two Codex tests (the Codex package isn't installed; a test expects `/` paths) and six skills tests (three need symlinks; three expect an executable bit, which Windows doesn't keep) | no wide run |
| 2026-12-08, outside-apps change, live | `1012f40e2`; Windows 11, Python 3.11; real OpenRouter calls, a real ChatGPT login and a fake server | a native harness host, with and without the capability; a tool call, then an answer; a fake stream cut after 5 events, then retried | OpenRouter `openai/gpt-5.6-luna`: the call's STARTED, one UPDATED with its arguments, and COMPLETED with name and arguments, all before the tool's own item; then the message's STARTED, 6 answer deltas and COMPLETED; nothing left open. Without the capability: no model items, the same tool items and answer. ChatGPT login `gpt-6.2-sol`: the same. Fake server: the first message completed `interrupted` (`connection_lost`), an empty answer snapshot, the restart event, then the second message; the final answer held only the retried text | no live model streamed a reasoning item: those by unit tests only |
| 2026-12-08, merge checks | each change's tip and its base, against the browser-screenshot fix's tip `fc16809f8` | `git merge-tree`, conflicts compared with the base's; for the agent-updates change, its `react_agent.py` hunks also compared by line | Mode setting and outside apps: the same conflicts as their bases, all from the earlier stack; these changes add none. Agent updates: its `react_agent.py` hunks don't overlap those of the browser-screenshot fix or the tool-images change, but it adds one conflict each in `harness/schema/config.py` and `test_deep_agent.py`. Tool search: adds 10 conflicts in four files: the rail (3), the rules prompt section (5), the `tool_search` description (1) and the schema config (1). These come from newer `develop` commits under the fix: a prompt rewrite, a refusal status for tool search, and per-tool timeouts | conflicts not resolved; the direct-mode prompts need rework at the merge |

Saved request copies (from phase 1's Chat safety net):

- No saved request copy moved in any of the four changes, and none was rewritten. The agent-updates change left the saved chunks unchanged too.
- The mode-setting change edits one existing test: the reasoning-plan test sent GLM's Chat base in Responses mode, which the new check refuses. It now uses GLM's Responses base; the expected request is the same.

## Verification conclusion

- Shown, on each change's own branch:
  - Each change's behaviour, by unit tests against fake servers and scripted streams.
  - Chat requests unchanged by all four, by the saved copies.
  - V-11 to V-13, at unit level: a broken stream retried up to the limit, with a restart notice, and no half-written tool call stored; updates closed on every path; a stop ending the turn after one model call, with no tool call.
  - Live: `init_model`, the ReAct agent's setup and the CLI reached Responses mode; every request went to `/responses`, none carried `api_mode`.
  - Live: updates passed on in order, and a rail stopped an answer in its text and in a tool call (the tool not run), on OpenRouter and the ChatGPT login. A cut stream was retried with a restart notice on a fake server.
  - Live: found tools were called by their own name in 4 of 5 runs and announced in place on the ChatGPT login. An activated tool stayed in its own task.
  - Live: a host that declared the capability got item events for calls and answers, all closed; a host that didn't got today's events.
- Not covered:
  - The four changes together, and with phase 3's changes and the browser-screenshot fix.
  - Wide runs for all four, and checks that their new tests fail without them.
  - The design's pass bar of 4 of 5 live runs per feature change. Most cases ran once.
  - A live broken stream or timeout, a steer stop through DeepAgent, and reasoning items for outside apps.
  - The browser system tests in Responses mode (phase 5).
  - Kimi, DeepSeek, GLM and api.openai.com for the new abilities.
  - Linux and macOS.
  - Lint and type checks (not run, by the repository rule).
- Phase 4's scope is met on each change's own branch, as far as these checks reach.

### Docs sync

Updated:

- the CLI README (the settings table and `--api-mode`), by the mode-setting change;
- the "Building ReActAgent" guide, in English and Chinese, by the agent-updates change: the two options, the stop, the closing update, the restart frame, the retry limit and `stream_stopped`;
- the harness API pages for rails and config, in English and Chinese, and spec S_05 (invariant 3), by the tool-search change;
- the harness-protocol README, SPEC and `AGENTS.md`, the protocol integration guide, the `AGENTS.md` of the providers and of the team harness, and spec S_19's capability table, by the outside-apps change.

Section 6.4 also lists the agent-teams harness interaction spec (S_18). It names no host capabilities, so it was left alone. Spec S_04 was not updated; see the known leftovers. The phase 3 record is not edited here.

## Known leftovers

| Item | Nature | Impact and handling | Follow-up |
| --- | --- | --- | --- |
| The four changes are not merged or tested together | not done yet | each was tested on its own branch, on a different base. Against newer `develop`, the agent-updates and tool-search changes add conflicts (see the merge checks) | merge with phase 3's stack and run the tests on the merged tree before release |
| Spec S_04 (rails contract) doesn't describe the stop, `stream_stopped`, the anomaly and backup rail rules, or the `llm_stream_restart` frame | not done | left alone because the browser-screenshot fix edits S_04; the ReAct guide describes them | add them when the stack is rebuilt for upstream |
| No public per-chunk hook for rails | known limit | a rail stops an answer from a task it started, or through the private chunk-inspector key (the live check used it) | a public hook, so a rail can stop on content |
| A stop waits for the next chunk | known limit | a stalled stream is cut only when a chunk arrives or the idle timeout fires; no task is cancelled | none planned |
| A steer stop through `DeepAgent.steer()` is not tested end to end | not checked | only the ReAct path is tested; the inner agent gets the steer queue through its inputs | an end-to-end test |
| The model cache key and `query_rewriter` ignore `api_mode` | known, not fixed | the cache key is key, base and provider, so builders that share `Runner.resource_mgr` (the legacy builders, `IntentDetector`) could reuse one model across modes; `query_rewriter` builds its model without extras | add the mode to the key; pass it in `query_rewriter` |
| Routed model groups stay on Chat | known limit, as the design says | they only log a warning | Responses support in IntelliRouter, later |
| Only the main model gets the mode | known limit | CLI vision and audio models stay on Chat; the browser worker gets the mode, not custom headers or client extensions, as before | none planned |
| No test for the REPL auto-harness path | gap | a one-line change | add a test |
| User docs miss some new settings | found while writing this record | `api_mode` on `init_model` and `configure_model_client`, the browser runtime's `MODEL_API_MODE`, and `DeepAgentConfig`'s two stream options are in docstrings only; the ReAct guide covers the ReAct options | add them to `llm.md`, the Connect to LLM guide and the harness config page |
| DeepSeek's client-run tool search is not done | not done; optional in the design | on DeepSeek "auto" is relay, and explicit "direct" sends the whole top-level list; DeepSeek never gets an announcement | a follow-up change for deepseek-flash |
| No way to deactivate tools | not done | found and activated tools stay offered for the rest of the session while they pass the checks | add one if needed |
| A session's own tools live in the rail's memory | known limit | after a restart, a restored session may name activated tools that are no longer registered; they are quietly not offered, and the app must activate them again | none planned |
| `activate_tools` changes the caller's `Tool` card | known | the card is set to hidden | none planned |
| Explicit "direct" on a route that doesn't announce changes the top-level list | on purpose | that turn misses the cache; "auto" avoids it | none |
| Models sometimes still use `tool_call` in direct mode | accepted | 1 of 4 OpenRouter runs; the answer was still right | none |
| A stalled stream holds an arguments batch under 1 KB until the next update | known limit | there is no timer; the item's COMPLETED or a closing update always sends it | a timer, if hosts need one |
| Response-level updates give hosts no event | known | `response_started` beyond its id, and provider events, are not passed on | none planned |
| Updates carry the provider's output as received | open decision, documented | outside apps get text from the output frames, so a rewrite shows; tool-call arguments in item events, and the deltas in `llm_stream_event` frames, stay raw | decide whether a transform must rewrite the updates too |
| After merging `develop`, the IO adapter's `_answer_segment` is not trimmed on a restart | found, not fixed | `_answer_segment` is new on `develop`; a host reading chunks through the adapter still gets the `llm_stream_restart` chunk to act on | a follow-up once merged |
| The CLI keeps the partial answer on a restart | found, not fixed | the CLI renderer starts a new answer on any frame that is not text, reasoning, an update or a restart. After a failed attempt the agent writes a `context.usage` frame, before the restart, so the restart drops nothing: the result holds the partial text, then the retried answer. Shown by feeding the renderer those frames; not run through the CLI end to end. The native harness avoids this with runs of answer frames | use the native harness's rule in the renderer, with a test |
| `native_v2` leaves the option on | known | a custom factory's agent stays switched on after the cycle | none planned |
| Not tried live: Kimi with "auto", DeepSeek, GLM's address check, api.openai.com, a broken stream or timeout, reasoning items for outside apps | not checked | covered by unit tests and fake servers | the live provider matrix in phase 5 |
| Test runs on Windows only | not checked elsewhere | — | upstream CI |
