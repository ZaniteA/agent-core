---
id: F_20261202_2259_responses-separate-connector
title: "Responses phase 1: a separate ResponsesModelClient"
type: F
author: AlbertYulius
author_email: albert.yulius.ramahalim@huawei.com
date: 2026-12-02
designs:
  - D-20261127-1102-responses-native-support
design_note: The design is a proposal that is not in this repository yet, so the index cannot link it.
modules:
  - openjiuwen/core/foundation/llm
  - openjiuwen/core/single_agent
files:
  - openjiuwen/core/foundation/llm/__init__.py
  - openjiuwen/core/foundation/llm/model.py
  - openjiuwen/core/foundation/llm/model_clients/__init__.py
  - openjiuwen/core/foundation/llm/model_clients/base_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/dashscope_media.py
  - openjiuwen/core/foundation/llm/model_clients/intelli_router_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/openai_account_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/openai_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/responses_model_client.py
  - openjiuwen/core/foundation/llm/utils/openai_urls.py
  - openjiuwen/core/foundation/llm/utils/provider_utils.py
  - openjiuwen/core/foundation/llm/utils/responses_transport.py
  - openjiuwen/core/foundation/llm/utils/responses_utils.py
  - openjiuwen/core/single_agent/agents/react_agent.py
  - tests/unit_tests/fixtures/fake_llm_servers.py
  - tests/unit_tests/conftest.py
---

# Responses phase 1: a separate ResponsesModelClient

## Basis

- Design: `D-20261127-1102-responses-native-support` (native Responses API support, issue #2898), section 5.3 (F1, a separate Responses connector) and the phase-1 rows of the roadmap in section 6.1. It is still a proposal and is not in this repository yet.
- Specs: none changed. No spec covers the LLM model clients.
- Date: 2026-12-02.
- Delivered: phase 1, in the four changes below. The same branch also carries the stream-reading fix (design section 5.7, phase 2), which merges before the move; that fix is not recorded here, and neither is anything from phase 2 on.

## Decision ownership

A new record: no F, B or S record covered the Responses clients before. The design's decisions stay in the design; this record keeps what development added or changed.

## What was built

1. **Chat safety net (tests only).** A stricter fake model server (`tests/unit_tests/fixtures/fake_llm_servers.py`); 33 saved exact request copies (Chat, ChatGPT login and API-key Responses), among them a routing table of 13 configurations; the ReAct agent tested in both modes. Later changes may alter a saved copy only on purpose.
2. **Responses requests set up like Chat.** One set of OpenAI address rules for both protocols (`utils/openai_urls.py`), so a base address ending in `/chat/completions` also works in Responses mode. No `Authorization` header without a key. The API-key client sends session headers only to `api.openai.com` and its regional hosts. Ready-made Responses items and `input_image` / `input_file` parts are sent as they are, and agent-core image parts become `input_image`.
3. **Responses connections reused and closed.** One long-lived HTTP client per connection identity (Chat's `connection_key`) and event loop, the timeout sent with each request, `aclose()` / `aclose_connections()`, and streams closed when the reader stops early. ChatGPT-login clients are keyed by their token store.
4. **The move into `ResponsesModelClient`.** The new exported class holds the API-key Responses code. `create_model_client`, and so `Model`, give it to OpenAI-compatible providers with `api_mode="responses"`. `OpenAIAccountModelClient` is now a subclass of it. An `OpenAIModelClient` built with `api_mode="responses"` passes its calls to one (deprecated; one warning per process). DashScope media generation moved into a mixin (`dashscope_media.py`) that both clients use.

## Development decisions

- **KV-cache affinity off in Responses mode (D-05), with the move.** The affinity gateway speaks Chat Completions only, so its code stays in `OpenAIModelClient`. `ResponsesModelClient.supports_kv_cache_affinity()` returns `False` and warns once per client, and the hand-off asks it, so both ways of building the client agree.
- **A hand-off, not a removal,** for `OpenAIModelClient(api_mode="responses")`, so code that builds it directly keeps working. The hand-off client is rebuilt when either config object is replaced. Subclass overrides do not apply to these calls; this is listed as a behaviour change, with no new hook, since the path is deprecated.
- **`api_mode` on a directly built `ResponsesModelClient`.** Left unset, the client works on a config copy with `"responses"`; any other value is a config error. `OpenAIAccountModelClient` keeps its own check, since its provider or login already selects the Responses rules.
- **One Responses client cache** for `OpenAIModelClient` and `ResponsesModelClient`; the ChatGPT-login client keeps its own.
- **Read-only shared defaults.** The reasoning default in `ResponsesRequestDefaults` is held as a `MappingProxyType`.
- **`_endpoint_profile_name` on `BaseModelClient`,** so building a Chat request does not depend on the media mixin.

Not chosen:

- A hook that lets the hand-off build a subclass's own client: it would enlarge a path that is being removed.
- A lock around building the hand-off client: see the known leftovers.

## Deviations from the design

- D-05 was planned with the provider-settings change (section 6.1, item 6). It landed with the move, and only in part: `Model` and the ReAct hook add no affinity fields, but fields passed by hand to `invoke` or `stream` still reach the request body. The design removes them; the provider-settings change will.
- The design says the move changes nothing that is sent. The affinity fields are the one change. The routing table's three API-key Responses rows also changed: they now name the new class.

## Evidence

| Date / scope | Version and environment | Command or record | Result | Gaps |
| --- | --- | --- | --- | --- |
| 2026-12-02, the LLM tests and the ReAct, KV-cache, model-anomaly rail, MoA, Symphony fallback, external-provider and context-processor tests | the code at this record's commit; Windows 11, Python 3.11, fake model servers | pytest on those files and folders | 1860 passed, 3 skipped | Windows only |
| 2026-12-02, the 9 test files that touch KV-cache affinity | same | pytest on those files | 230 passed | — |
| 2026-12-02, `tests/unit_tests/core` | same | pytest on the folder | 7530 passed, 58 skipped; 14 failed and 23 errors, the same 37 as in the runs before the review fixes | known failures on this machine, outside the LLM clients |
| 2026-12-02, `tests/unit_tests/harness` | same | pytest on the folder, without the `personal_context` capacity worker tests and one `subagent_runtime` test that can hang | 9231 passed, 136 skipped, 43 failed: the 42 that also fail on `develop` on this machine, and one shell-output test that hit a Windows file lock under load and passes when run alone (3 of 3) | known failures on this machine, outside the LLM clients |
| 2026-12-02, `tests/unit_tests/agent` | same | pytest on the folder | 383 passed, 3 skipped | — |
| 2026-12-02, live OpenRouter, `api_mode="responses"` | same; real OpenRouter calls | `Model` with `client_provider="OpenRouter"`; a text prompt and a two-tool prompt | `openai/gpt-5.6-luna`, `deepseek/deepseek-v4.1-flash` and `qwen/qwen3.8-flash`, invoke and stream: 12 of 12 OK, all through `ResponsesModelClient`; one call through the `OpenAIModelClient` hand-off OK | native DeepSeek and DashScope endpoints not called |
| 2026-12-02, live ChatGPT login | same; a real ChatGPT login | a text prompt and a two-tool prompt | `gpt-6.2-sol` and `gpt-5.6-luna`: streams equal to `response.completed`; invoke OK | one account |
| 2026-12-02, live connection reuse (change 3) | the connection change, before the move | OpenRouter, `openai/gpt-5.6-luna` | one client and one connection for three calls; no busy connection after an early stop (Responses and Chat); calls in separate `asyncio.run()`s work | ChatGPT login checked by unit tests only |

The saved copies were taken from the code before phase 1 and compare every address, header and body byte for byte. The request-setup change updated three API-key Responses copies on purpose; the move changed only the routing table's three API-key Responses rows (the class name). This evidence holds for the code at this record's commit; the same unit tests recheck any change to request building, routing or the fake servers.

## Verification conclusion

- Shown: Chat and ChatGPT-login requests unchanged; API-key Responses requests changed only where the request-setup change meant to, and by the move only in the affinity fields; routing as designed; connections reused and closed; live calls through the new class on OpenRouter (three model families) and with a ChatGPT login.
- Not covered: Linux and macOS; lint and type checks (not run, by the repository rule); live calls to the native DeepSeek and DashScope Responses endpoints.
- Phase 1's scope is met as far as these checks reach.

### Docs sync

Updated: `llm.md` (en and zh), the LLM protocol consolidation pages and the `llm` README tables. No spec or module `AGENTS.md` describes the model clients, so none changed.

## Known leftovers

| Item | Nature | Impact and handling | Follow-up |
| --- | --- | --- | --- |
| Affinity fields passed by hand to `invoke` / `stream` still reach the Responses body | not done yet | OpenAI refuses such a request; nothing in the repository passes them | removed by the provider-settings change |
| The `OpenAIModelClient` hand-off has no removal release | on purpose | one warning per process | remove in a later release |
| Subclass overrides do not apply to Responses calls through the hand-off | behaviour change, documented in `llm.md` | — | put the overrides in a `ResponsesModelClient` subclass |
| The hand-off client is built without a lock | accepted | threads that share one client can build two at once: at most one extra refused request; answers are never wrong | none planned |
| The DashScope profile refusal names `OpenAIModelClient` even when `ResponsesModelClient` raises it | accepted, on purpose | wording only | could use `type(self).__name__` later |
| Test runs on Windows only | not checked elsewhere | — | upstream CI |
