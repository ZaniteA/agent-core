---
id: F_20261208_1345_responses-four-abilities
title: "Responses phase 3: reasoning back, tools mid-task, tool images and files, stream updates"
type: F
author: AlbertYulius
author_email: albert.yulius.ramahalim@huawei.com
date: 2026-12-08
designs:
  - D-20261127-1102-responses-native-support
modules:
  - openjiuwen/core/foundation/llm
  - openjiuwen/core/foundation/tool
  - openjiuwen/core/single_agent
  - openjiuwen/core/context_engine
  - openjiuwen/core/session
  - openjiuwen/core/common
  - openjiuwen/extensions/observability
  - openjiuwen/harness
  - openjiuwen/harness/rails
  - openjiuwen/harness/subagents
  - openjiuwen/harness/tools
  - openjiuwen/harness/tools/browser_move
files:
  - openjiuwen/core/common/exception/codes.py
  - openjiuwen/core/context_engine/token/base.py
  - openjiuwen/core/context_engine/token/native_tokenizer_counter.py
  - openjiuwen/core/context_engine/token/string_length_counter.py
  - openjiuwen/core/context_engine/token/tiktoken_counter.py
  - openjiuwen/core/context_engine/token/tiktoken_model_counter.py
  - openjiuwen/core/foundation/llm/__init__.py
  - openjiuwen/core/foundation/llm/model.py
  - openjiuwen/core/foundation/llm/model_clients/__init__.py
  - openjiuwen/core/foundation/llm/model_clients/openai_account_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/openai_model_client.py
  - openjiuwen/core/foundation/llm/model_clients/responses_model_client.py
  - openjiuwen/core/foundation/llm/schema/__init__.py
  - openjiuwen/core/foundation/llm/schema/config.py
  - openjiuwen/core/foundation/llm/schema/message.py
  - openjiuwen/core/foundation/llm/schema/message_chunk.py
  - openjiuwen/core/foundation/llm/schema/stream_event.py
  - openjiuwen/core/foundation/llm/utils/endpoint_profiles.py
  - openjiuwen/core/foundation/llm/utils/image_fit.py
  - openjiuwen/core/foundation/llm/utils/message_attachments.py
  - openjiuwen/core/foundation/llm/utils/request_parameter_fallback.py
  - openjiuwen/core/foundation/llm/utils/responses_items.py
  - openjiuwen/core/foundation/llm/utils/responses_plan.py
  - openjiuwen/core/foundation/llm/utils/responses_tool_images.py
  - openjiuwen/core/foundation/llm/utils/responses_tool_layout.py
  - openjiuwen/core/foundation/llm/utils/responses_transport.py
  - openjiuwen/core/foundation/llm/utils/responses_utils.py
  - openjiuwen/core/foundation/tool/__init__.py
  - openjiuwen/core/foundation/tool/attachments.py
  - openjiuwen/core/foundation/tool/base.py
  - openjiuwen/core/foundation/tool/client.py
  - openjiuwen/core/foundation/tool/mcp/base.py
  - openjiuwen/core/foundation/tool/pdf_text.py
  - openjiuwen/core/session/tracer/decorator.py
  - openjiuwen/core/single_agent/agents/react_agent.py
  - openjiuwen/extensions/observability/callback_handler.py
  - openjiuwen/harness/image_modality_probe.py
  - openjiuwen/harness/rails/multimodal_context_summarizer_rail.py
  - openjiuwen/harness/subagents/browser_agent.py
  - openjiuwen/harness/tools/browser_move/clients/result_content.py
  - openjiuwen/harness/tools/browser_move/clients/stdio_client.py
  - openjiuwen/harness/tools/browser_move/clients/streamable_http_client.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/agents.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/browser_working_context.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/config.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/runtime.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/runtime_tools.py
  - openjiuwen/harness/tools/browser_move/playwright_runtime/service.py
  - openjiuwen/harness/tools/filesystem.py
  - pyproject.toml
  - tests/unit_tests/agent/react_agent/test_multimodal_tool_results.py
  - tests/unit_tests/agent/react_agent/test_react_agent_api_modes.py
  - tests/unit_tests/agent/react_agent/test_react_agent_session_header.py
  - tests/unit_tests/core/context_engine/test_saved_reasoning_tokens.py
  - tests/unit_tests/core/foundation/llm/saved_requests/api_key_responses_tool_round_trip.json
  - tests/unit_tests/core/foundation/llm/saved_requests/chatgpt_login_reasoning_and_limits.json
  - tests/unit_tests/core/foundation/llm/saved_requests/chatgpt_login_tool_round_trip.json
  - tests/unit_tests/core/foundation/llm/stream_fixtures/chunks_without_updates.json
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openai-summary-reasoning.sse
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openai-two-calls.sse
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openrouter-incomplete-in-reasoning.sse
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openrouter-keepalive-two-calls.sse
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openrouter-reasoning-text-message-two-calls.sse
  - tests/unit_tests/core/foundation/llm/stream_fixtures/openrouter-sealed-reasoning-no-deltas.sse
  - tests/unit_tests/core/foundation/llm/test_model_stream_timeout.py
  - tests/unit_tests/core/foundation/llm/test_reasoning_resolver.py
  - tests/unit_tests/core/foundation/llm/test_responses_files_audio_video.py
  - tests/unit_tests/core/foundation/llm/test_responses_image_fit.py
  - tests/unit_tests/core/foundation/llm/test_responses_native_input.py
  - tests/unit_tests/core/foundation/llm/test_responses_reasoning_plan.py
  - tests/unit_tests/core/foundation/llm/test_responses_reasoning_replay.py
  - tests/unit_tests/core/foundation/llm/test_responses_reply_items.py
  - tests/unit_tests/core/foundation/llm/test_responses_request_plan.py
  - tests/unit_tests/core/foundation/llm/test_responses_stream_events.py
  - tests/unit_tests/core/foundation/llm/test_responses_tool_images.py
  - tests/unit_tests/core/foundation/llm/test_responses_tool_layout.py
  - tests/unit_tests/core/foundation/tool/test_streamable_http_client.py
  - tests/unit_tests/core/foundation/tool/test_tool_attachments.py
  - tests/unit_tests/core/foundation/tool/test_tool_render_for_llm.py
  - tests/unit_tests/core/session/tracer/test_decorator.py
  - tests/unit_tests/core/single_agent/test_client_tools.py
  - tests/unit_tests/extensions/observability/test_callback_handler.py
  - tests/unit_tests/fixtures/fake_llm_servers.py
  - tests/unit_tests/fixtures/tiny_pdf.py
  - tests/unit_tests/harness/rails/test_multimodal_context_summarizer_rail.py
  - tests/unit_tests/harness/test_deep_agent_terminal_stream.py
  - tests/unit_tests/harness/test_image_modality_probe.py
  - tests/unit_tests/harness/tools/browser_move/test_browser_runtime_rail.py
  - tests/unit_tests/harness/tools/browser_move/test_browser_runtime_tools.py
  - tests/unit_tests/harness/tools/browser_move/test_browser_worker_allowlist.py
  - tests/unit_tests/harness/tools/browser_move/test_config.py
  - tests/unit_tests/harness/tools/browser_move/test_create_browser_agent.py
  - tests/unit_tests/harness/tools/browser_move/test_service.py
  - uv.lock
---

# Responses phase 3: reasoning back, tools mid-task, tool images and files, stream updates

## Basis

- Design: `D-20261127-1102-responses-native-support` (native Responses API support, issue #2898). The phase-3 rows of the roadmap in section 6.1 ("The four abilities"), with:
  - section 5.4 (F2, D-08) for sending reasoning back;
  - section 5.5 (F3, D-09) for tools added mid-task;
  - section 5.6 (F4, D-10) for browser screenshots, tool images, PDFs, audio and video;
  - section 5.7 (F5, D-12), the typed-updates part, for stream updates;
  - section 5.9 for the provider facts behind the rules rows.
- The session-header fix is not in the roadmap; see the deviations.
- Specs: the browser-screenshot fix updates the harness specs S_04, S_05 and S_18 (see its B record). The tool-images and files changes change what S_05 says about tool images and what S_04 says about the summarizer rail, but update neither. No spec covers the LLM model clients, so the other four changes need none.
- Date: 2026-12-08.
- Delivered: phase 3, in seven changes, each on its own branch:
  - on the saved-items change: the stream-updates change, the tool-images change and the session-header fix;
  - on the provider-settings change: the reasoning change;
  - on the session-header fix: the tools-mid-task change;
  - on the tool-images change: the files change (PDFs, audio and video);
  - on `develop`, alone: the browser-screenshot fix (upstream pull request #3373).

## Decision ownership

This record continues the phase 2 record, `F_20261208_1130_responses-shared-building-blocks`. Phase 2's decisions stay there. This record adds the decisions made while building phase 3 and the points where the work differs from the design.

It closes the two phase 2 leftovers handed to the reasoning change:

- **Saved items are matched to tool calls by `call_id`.** Done: a reply's saved reasoning goes before the tool call with the same `call_id`. A saved call that the message no longer has (an extension replaced it) drops its reasoning.
- **Sealed reasoning is kept out of trace bodies.** Done for `encrypted_content`, which recorded request bodies cut down to its length.

The browser-screenshot fix has its own record, `B_20261127_1146_browser-screenshots-reach-model` (on the upstream pull request's branch, under `bugfix/harness/`). Its symptom, causes, decisions and evidence are there and are not repeated here.

## What was built

1. **Earlier reasoning goes back at every step.**
   - Each earlier reply's saved reasoning items go back in the request, each just before the first text or tool call that followed it in the reply. Text and tool calls still come from the message.
   - The rules row gives the shape (`reasoning_replay`):
     - `sealed` (OpenAI, ChatGPT login, OpenRouter): the saved item whole, to the same provider, host and model; otherwise its readable summary as an assistant text message that starts with `[Earlier reasoning]`;
     - `sealed_or_text` (DashScope, SGLang): the same, with a readable reasoning item as the fallback;
     - `text` (DeepSeek, Zhipu, Moonshot, vLLM): always a readable reasoning item, never `encrypted_content`;
     - `none` (unknown servers): nothing, as before.
   - Dropped with a debug log: reasoning whose call or text the message no longer has, reasoning that led to nothing, an unknown saved version, and reasoning with no readable text where its sealed copy can't go.
   - A reasoning request (effort not `"none"`) to the OpenAI, ChatGPT-login or OpenRouter row asks for `summary: "auto"` and `include: ["reasoning.encrypted_content"]`, unless the call set them. On OpenAI's own host, models named in the row (`gpt-5.6`, `gpt-6.1-sol`) also get `context: "all_turns"`.
   - A refused `reasoning.summary` is sent again without it, and left out for that model from then on.
   - A replayed tool call's item id goes out only when it is real (starts with `fc_`).
   - Trace frames get the request body with each `encrypted_content` cut to its length.
   - All four token counters add the saved reasoning text, plus the reply's `reasoning_tokens` when an item holds only a sealed copy. Messages without saved items count as before, so Chat-mode counts don't change.
   - Off switch: `extensions.responses.reasoning_replay: "off"` (default `"on"`).
2. **Tools added mid-task are announced in place.**
   - Where the rules row allows it (`announces_tools`: OpenAI's own host, the ChatGPT login, Moonshot), the top-level tool list stays as first sent. A new tool goes in an `additional_tools` input item at the end of the input. Earlier announcements are sent again in place, before the reply that followed them.
   - A planner (`llm/utils/responses_tool_layout.py`) works this out from a note saved with each reply (`responses_items["tool_layout"]`: the top-level names, the names announced, the count and a digest of every definition sent).
   - It falls back to the whole list at the top, with one INFO log line giving the reason, when: a tool has no unique name, a reply came from another origin, earlier replies have no note, a tool was removed, an earlier announcement is no longer in the history, or a definition changed.
   - A 4xx that names `additional_tools` is retried once with the tools at the top, and that model's later requests are built that way from the start.
   - Off switch: `extensions.responses.announce_tools: "off"` (default `"auto"`). DeepSeek, OpenRouter, DashScope, Zhipu, vLLM, SGLang and unknown servers keep the whole list.
3. **Browser screenshots reach vision models.** In both modes. Only a successful capture by the browser's own screenshot tool, whose receipt says it ran, counts as task evidence, and the evidence names the tab open at the capture. See its B record.
4. **Tools hand images to the model.**
   - `make_tool_image` and `tool_output_with_attachments` in `openjiuwen.core.foundation.tool`, and a new error code `TOOL_ATTACHMENT_INVALID` (182013). MCP and client-tool images go through `make_tool_image`.
   - ReActAgent records which call made each tool image, in the picture message's metadata, and keeps it through an approval pause.
   - At request time, where the row allows it (`tool_result_images`: OpenAI, ChatGPT login, OpenRouter, DeepSeek, Moonshot, DashScope, MiniMax), each image moves into its call's `function_call_output`, with its label. An image whose call isn't in the request stays in the user message. Option: `extensions.responses.tool_image_placement` (`"auto"`, `"inside"`, `"separate"`).
   - Tool images are fitted to the row's `image_limits` (`llm/utils/image_fit.py`, Pillow): converted to PNG when the format isn't taken, resized, re-encoded, or replaced by a note (`[Image not sent: <reason>.]`) when unreadable or far too large.
   - A refused list output is retried once with the images in a user message, and that model's later requests are built that way.
   - The image-support probe's cache key includes the mode.
   - Pillow is now a direct core dependency.
5. **Tools hand PDFs, audio and video to the model.**
   - `make_tool_attachment` (bytes, base64 or a data URL; the type is sniffed; a PDF's text is extracted when the item is made), and a PDF text helper shared with `ReadFileTool`.
   - ReActAgent writes each attachment's fallback (a PDF's text, or a note) into the tool message, and keeps file items (not audio or video) in its metadata. MCP audio and binary resources, and client-tool file, audio and video blocks, become attachments or a short note, never base64 in the tool text.
   - Responses mode, tool results: a PDF goes as `input_file` inside its call's output on the OpenAI, ChatGPT-login and OpenRouter rows; its text goes elsewhere.
   - Responses mode, user messages:
     - `input_file` goes on OpenAI, ChatGPT login, OpenRouter and Zhipu (bare base64 for Zhipu), and becomes text elsewhere;
     - WAV and MP3 audio and video go on OpenRouter and Qwen's omni model, and become a note elsewhere;
     - on Moonshot an image link becomes a note.
   - The context summarizer rail also trims old files and audio.
6. **Typed stream updates for callers that ask.**
   - `ModelStreamEvent` and `ModelStreamEventKind` (`llm/schema/stream_event.py`), exported from `openjiuwen.core.foundation.llm` and its `schema`.
   - `Model.stream(..., stream_events=True)` asks for them. They ride on chunks, in `AssistantMessageChunk.stream_events`; a chunk may carry updates only.
   - Order per stream: `response_started`; per item, `item_started`, its deltas and `item_done`; then exactly one of `response_done`, `response_failed` or `stream_interrupted`. Provider events may come anywhere in between.
   - A broken or failed stream reports the failure, yields its closing update, then raises as before.
   - The option never reaches a request body. With it off, output is unchanged.
7. **Agent runs send their session id.** In Responses mode, ReActAgent passes the session id on each model call of its loop, streamed or not. The client sends it as a header where it already sends session headers (OpenAI's hosts and the ChatGPT backend). New `uses_responses_api(config)` in `model_clients`.

## Development decisions

The reasoning change:

- **Where a reasoning item goes:** before the next text or tool-call item in the reply's saved order, so the original order holds (DeepSeek saves reasoning, text, call). If that text or call is gone from the message, the reasoning is dropped, not moved.
- **Each reply's reasoning is matched only within that reply,** so call ids that repeat across replies (Kimi's `get_weather:0`) never cross.
- **The host in the origin includes the port,** as saved. A plan without an origin sends nothing sealed.
- **"Sealed" counts `signature` too,** for OpenRouter's non-OpenAI reasoning items.
- **The readable fallback starts with `[Earlier reasoning]`,** a plain prefix rather than XML-like tags, so the model has less markup to copy.
- **A refused summary is retried.** OpenAI refuses `reasoning.summary` until the organisation is verified. Without a retry, a direct API-key user of an unverified organisation would get a 400 where the request used to work.
- **The asks sit in the shared request builder,** so both clients follow them. The ChatGPT login's default `{effort: "medium", summary: "auto"}` is unchanged.
- **The off switch removes everything the feature adds:** no reasoning back, no asks, no ChatGPT summary change. It does not cover the item-id fix, the trace cut or the summary retry, which act only on a bug, a trace or a refusal.

The tools-mid-task change:

- **The note lives inside the saved items,** which stay version 1. The Chat strip, the log scrub and the trace summary already cover it.
- **The note records the planned layout, not the accepted one.** The client works it out from the body before the refusal retry. After a refusal, that model's requests are built the same way every time, so they still share their start. The transport only carries the note.
- **Notes only where the plan announces.** Other rows and `announce_tools: "off"` save none, so their saved items are unchanged.
- **The note keeps a count beside the digest,** to tell a dropped announcement from a changed definition in the log, and to find where a layout started (a request that announced nothing).
- **A request without tools saves no note.** So a tool-less first round followed by a tool sends the whole list once. Keeping an empty top-level list instead would push every later tool into items after any tool-less call, such as a summary.
- **Cutting only the last reply is no reset:** its tools are announced again at the end. Cutting an earlier announcing reply resets.
- **The refusal match is on the item type's name in any 4xx** (not 401, 403, 408 or 429). A real schema error then comes back from the retry and is raised.
- **Origin is computed by one function,** `request_origin()`, for both the plan and the saved reply, since the planner compares them.

Not chosen:

- Codex-style tool updates instead of a reset.
- A "tools changed" hint text for the model.

The tool-images change:

- **Images move when the request is built; the stored history keeps the old layout** (tool message, then a picture message). The summarizer rail, Chat mode and sessions saved before keep working; only a metadata key is added.
- **Call ids are kept per content index** in the picture message, since one picture message holds images from several calls. Messages without the key stay separate.
- **Only tool images are fitted, in both layouts, on rows with limits.** User-message images and Chat stay as they are, so no saved copy moved.
- **Fitting never decodes what it can't afford:** an image over ten times a byte limit becomes a note at once; others are opened and verified before the pixels are read, so a header-only 9000×9000 PNG allocates nothing. A side under the minimum is enlarged; an aspect ratio over the limit becomes a note.
- **Fitted results are cached** (128 entries), since images stay in the history and would be re-encoded on every request.
- **DeepSeek's 32 MiB limit is on the data URL's length,** not the decoded bytes: its guide counts the encoded string.
- **The layout retry is a body change inside the existing refusal fallback,** beside `stop`, `temperature` and `top_p`, so both clients get it with one flag. It is strict: the error must name the tool output and a shape (string, array, list) and must not describe an image problem. Otherwise an unrelated string error, in `instructions` say, would be retried and remembered.
- **The probe key includes the mode** because image support can differ between Chat and Responses for one model and endpoint.

The files change:

- **Fallback text in the tool message, files in its metadata.** Chat and every row without native files read the text with no work at request time, and base64 never reaches a Chat request. The PDF replaces its text only if the text is still in the tool message, so a message a context processor rewrote stays text.
- **Only PDFs go natively in tool results,** as the design names. Other file types get a note there.
- **Audio and video are not kept in tool messages,** only their note: no provider in scope takes them in tool results.
- **Only WAV and MP3 go natively as audio:** OpenRouter documents those two, and Qwen omni's examples match.
- **`audio` and `video` are a switch or a list of model-name prefixes:** OpenRouter is on (the model decides); DashScope only `qwen3.8-omni`.
- **Qwen user files become text,** since DashScope takes them there by URL only.
- **A broken MCP blob becomes a note,** not an exception, so one bad resource doesn't fail the whole tool result.
- **Moonshot image links are not fetched:** the request builder makes no network calls.

The stream-updates change:

- **Each update carries the item's whole identity** (id, type, output index, call id, name, tool-call index once known). `response_failed` also carries the open item ids and a status (`failed` or `cancelled`).
- **Updates follow the reader's chunks.** An update goes to the item the reader put the event's output in. Text that a done event adds comes as one last delta, so the joined deltas always equal the merged chunks.
- **The failure is reported before its update reaches the caller,** so a reader that stops at the update still has the failure reported. The transport hands the closing update on the error, and the client reports the failure (error callback and log) before yielding it.
- **The option reaches a client's internals only when a caller asks,** so an override or custom transport written before it existed keeps working while it is off. With it on, such an override fails with a wrapped `TypeError`.
- **Support is checked before the KV-cache lease is taken,** so a failing check leaves no lease open.
- **A client that can't give updates warns once per `Model`,** and the option goes nowhere.
- **Updates carry the provider's output as received.** A transform that changes a chunk's text must change or drop the matching deltas; the docs say so.
- **A guard file** of 66 chunks and replies, recorded before the change, checks that output without updates is unchanged.

The session-header fix:

- **The id is the session's cache identity,** else the context's session id. That is the runtime id, except for team members (their own id) and an explicit affinity id.
- **DeepAgent's inner agent sends DeepAgent's id; subagents send their own.** With no session, the agent's automatic session id goes out; a shared `default_session` only lowers hit rates.
- **Ids that can't be headers go as a hash.** The id is stripped; a blank one sends nothing; printable ASCII up to 256 characters goes as it is; anything else goes as `sha256-` and the first 32 hex digits of its hash.
- **Only Responses models get it,** decided from the config, because a Chat client in affinity mode turns `session_id` into `agent_hint`.
- **Only the agent loop's model call sends it.** Rails' own model calls don't. Compressors and the session-memory updater, which run their own agent, send their throwaway session's id.
- **The clients are untouched:** they already send session headers only to OpenAI's hosts and the ChatGPT backend.

## Deviations from the design

- **The session-header fix is not in the roadmap.** It fixes a bug: agent runs in Responses mode sent no session id, so the ChatGPT backend's prompt cache missed. The tools-mid-task change builds on it.
- **The reasoning change:**
  - `reasoning_replay` takes `"on"` or `"off"`, default `"on"`. Section 6.2 names `"auto"` or `"off"`, and the block's other two switches use `"auto"`.
  - Section 5.2 gives the rules field three shapes; there are four. `sealed_or_text` is separate because the 5.4 table gives OpenAI and OpenRouter a text message as the fallback, but Qwen and SGLang a readable reasoning item.
  - Reasoning that led to a text answer also goes back, before the text. Section 5.4 places reasoning only before its tool call; D-08 says every earlier turn, and OpenAI's `all_turns` uses it.
  - A refused summary is retried without it. Section 9.1 expected the request to work, with only the fallback after a model switch losing its text.
  - After a model switch, DeepSeek and GLM get the readable text from the saved items, not from `reasoning_content` as the 5.4 table says. A history without saved items (from Chat mode, or built by hand) gets no reasoning back, as section 5.8 says for such turns.
  - Three saved request copies changed on purpose, two of them ChatGPT-login copies, which section 7 does not list. The API-key and ChatGPT-login tool round trips lose a made-up item id (`call_1`). The ChatGPT-login reasoning copy gains `summary: "auto"`, because an explicit effort now asks for the summary there too.
- **The tools-mid-task change:** a refused announcement has a retry. Section 5.8 lists no fallback for it.
- **The tool-images change:**
  - The DeepSeek row puts tool images inside for every DeepSeek model; section 5.6 names only its flash model.
  - A new MiniMax Responses row (images inside, 10 MiB, aspect ratio 200); the design's rows have no MiniMax.
  - Moonshot's base64-only rule (`images_need_data_url`) came with the files change, not this one. An image link in a user message becomes a note.
  - Client-tool image items gain a `mime_type` key; section 5.6 asked for identical output. MCP output is identical, and the agent ignores the key.
  - After a refused layout, the separate layout has no "Images loaded by tool results:" line; each image keeps its label.
- **The files change:** a user `input_file` part sent to a row that takes no files (unknown servers, DeepSeek, Kimi, Qwen) becomes the PDF's text or a note. Before, it went on unchanged. Section 5.9 asks for this, but section 7 doesn't list it as a change.
- **The stream-updates change:** section 5.7 leaves update-only chunks out of timing, chunk counts and the session tracer. They are also left out of `Model.stream`'s completed message and the trace export.
- **New public names not in the design's tables,** all additive:
  - on the rules row: `all_turns_models`, `ImageLimits`, `file_data_url` (Zhipu takes bare base64 with no filename) and `audio_part` (Qwen omni's audio part is flat, OpenRouter's nested);
  - on the request plan: `origin`, `request_origin()` and the `announces_tools` property;
  - in the saved items: the `tool_layout` key;
  - `AssistantMessageChunk.stream_events` and `carries_only_stream_events()`, and a `stream_update` attribute on a stream error;
  - `ModelStreamEvent` and `ModelStreamEventKind` also exported from `openjiuwen.core.foundation.llm`;
  - `uses_responses_api()` in `openjiuwen.core.foundation.llm.model_clients`.

## Evidence

| Date / scope | Version and environment | Command or record | Result | Gaps |
| --- | --- | --- | --- | --- |
| 2026-12-08, reasoning back: the LLM tests, the context-engine tests and the ReAct API-mode tests | the reasoning change; Windows 11, Python 3.11, fake model servers | pytest on those folders and file; each commit alone on the LLM and ReAct API-mode tests; the new tests on the provider-settings change | 2000 passed, 5 failed: a compression-recall symlink test and four compression-state tests, which fail the same way without the change. Each commit alone: all passed (1367 on the first, 1404 on the last). Without the change, 39 of the 41 new cases fail (33 because their file can't load); 2 are guards (a real item id still goes out) | no wide run |
| 2026-12-08, reasoning back, live | the reasoning change; Windows 11, Python 3.11; real OpenRouter, ChatGPT-login and DeepSeek calls | a three-round tool loop, five runs per route; request bodies recorded | All 141 requests accepted. OpenRouter `openai/gpt-5.6-luna`: `summary` and `include` asked, no `context`; 12 sealed items went back whole, each just before its call. Each run's history then went to `openai/gpt-5-mini`: its 9 sealed items had no summary, so all were dropped and nothing sealed went (in an earlier single run, one with a summary went as `[Earlier reasoning]` text). ChatGPT login `gpt-5.6-luna`: 8 sealed items went back whole. DeepSeek `deepseek-flash`: no `summary` or `include`; 17 readable reasoning items went back before the reply's text or call. OpenRouter `deepseek/deepseek-v4.1-flash`, `moonshotai/kimi-k3`, `z-ai/glm-5.3` and `qwen/qwen3.8-flash`: the asks were accepted, and their readable reasoning went back as `[Earlier reasoning]` text. Kimi began 4 of its 20 replies with that prefix, Qwen 1 of 20. Every run ended with an answer but one DeepSeek V4.1 run, whose second reply held only reasoning | **No key:** api.openai.com, so `context` and the summary retry are covered by unit tests only; the native Kimi, Qwen and GLM endpoints |
| 2026-12-04, session header: the ReAct, LLM, single-agent and KV-cache tests; whole folders | the session-header fix; Windows 11, Python 3.11, fake model servers | pytest on those folders; then on `agent`, `core` and `harness` (without the personal-context worker tests and one test that can hang) | 1812 passed. Without the fix, 7 of the 9 new cases fail; 2 are guards (blank id, Chat run). Undoing each part of the fix in turn fails its own case. Whole folders: agent 392 passed; core 7577 passed, 14 failed and 23 errors: the 37 known failures on this machine, the errors from a missing optional package; harness 9233 passed, 42 failed, all known | whole folders run before the review fixes, which change only the id helper, its tests, a docstring and the guide |
| 2026-12-04, session header, live | the session-header fix; Windows 11, Python 3.11; a real ChatGPT login and real OpenRouter calls | two ReActAgent rounds in one session, system prompt padded to about 1,600 tokens | ChatGPT login `gpt-5.6-luna`: without the fix, no header and round 2 cached 0 of 2,440 input tokens; with it, the id went out and 2,304 were cached; a Chinese session name went out as its hash, also 2,304. OpenRouter `openai/gpt-5.6-luna`: no header (not an OpenAI host), 2,422 cached. The bug's reproduction on a local server: no id on `develop`, the session id with the fix | **No key:** api.openai.com |
| 2026-12-08, tools mid-task: the LLM, ReAct and single-agent tests, and the other tests that use Responses mode | the tools-mid-task change; Windows 11, Python 3.11, fake model servers | pytest on those folders; the other tests are the external-provider, MoA, context-processor rail, anomaly rail and two Symphony files; the new tests on the session-header fix | 1811 passed (one earlier run hit the known ReAct latency flake, which passed on rerun); the other tests: 666 passed. Its first two commits alone also passed. Without the change, 25 of the 27 new cases fail (19 because their file can't load); 2 are guards (a self-hosted reply saves no note) | no wide run |
| 2026-12-08, tools mid-task, live | the tools-mid-task change; Windows 11, Python 3.11; a real ChatGPT login, real OpenRouter and DeepSeek calls | a ReActAgent whose first tool adds a second tool mid-task; system prompt padded to about 2,480 tokens, a fresh nonce each run; bodies and cached tokens recorded | ChatGPT login `gpt-5.6-luna`, 5 runs: the item went before reply 2; the added tool was used 5 of 5; call 2 read round 1 from the cache (2,304 tokens) in 4 of 5. With `announce_tools: "off"`, 2 runs: the whole list at the top, call 2 cached 0. OpenRouter `openai/gpt-5.6-luna` with the rules forced on in the probe, 5 runs: used 5 of 5, call 2 cached about 2,480 of 2,647; with the shipped rules, 2 runs: the whole list, call 2 cached 0. DeepSeek `deepseek-flash`, 5 runs: no item, the whole list as before; the model used the added tool in 2 of 5 (2 of 3 without the change) | **No key:** Kimi's own endpoint and api.openai.com. Also: no live refusal of the item |
| 2026-12-08, browser screenshots | the browser-screenshot fix, on `develop`; Windows 11, Python 3.11, `PYTHONUTF8=1` | pytest on the browser, ReAct, core tool and core LLM tests and the related harness tests; then the screenshot tests alone; the live reproduction rerun | 3390 passed, 4 failed: stream-watchdog tests that fail on `develop` too. The screenshot tests: 189 passed. Live: the task completed, the model read the code from the screenshot, and the evidence names the page's real URL. Other runs: see its B record | not run in Responses mode or with the tool-images change |
| 2026-12-08, tool images: 12 files (the new and changed tests, tool render, MCP client, sampling, stop and the saved request copies) | the tool-images change; Windows 11, Python 3.11, fake model servers | pytest on those files; the new tests on the saved-items change | 234 passed. The MCP image output, client-tool, default-row camera and saved-copy tests passed unedited. Without the change, all 27 new cases fail (24 because their file can't load) | no wide run |
| 2026-12-08, tool images, live | the tool-images change; Windows 11, Python 3.11; real OpenRouter and DeepSeek calls and a real ChatGPT login | a ReActAgent whose tool returns a picture of a code (built with `make_tool_image`), then types the code into another tool, five runs per case; direct calls with pictures of three sizes in both layouts; bodies recorded | Agent, a 320×110 picture: OpenRouter `qwen/qwen3.8-flash` and `moonshotai/kimi-k3`, the ChatGPT login `gpt-5.6-luna` and DeepSeek `deepseek-flash`, 5 of 5 each; OpenRouter `openai/gpt-5.6-luna` 4 of 5 (one letter misread). A 7000×2400 picture fitted to 6000×2057: Qwen 4 of 5 and Kimi 3 of 5 (each had one run stop at the 800-token output limit; Kimi misread one code); gpt-5.6-luna wrong in 3 of 3 earlier runs. Every image went inside its call's output. Direct calls to gpt-5.6-luna: it misread 6000×2057 in both layouts (2 of 2 each), and read 1750×600 and 320×110 in both. ChatGPT login, direct calls: 320×110 and 1750×600, inside and separate, all read correctly. No refusal and no retry anywhere | **No key:** the native Qwen and Kimi endpoints |
| 2026-12-08, PDFs, audio and video: the new and changed test files | the files change; Windows 11, Python 3.11, fake model servers | pytest on those files; the new tests on the tool-images change; then on `agent`, `core` and `harness` (the session-header run's exclusions) | 289 passed, 5 failed: the grep-tool tests ("command not allowed by allowlist"), which fail the same way without the change. Client-tool and DashScope media tests: 49 passed. Without the change, all 32 new cases fail (28 because their file can't load). Whole folders: agent 390 passed, 1 failed: the known ReAct latency flake, which passed alone; core 7629 passed, 14 failed and 23 errors: the 37 known failures; harness 9235 passed, 42 failed, all known | known failures on this machine |
| 2026-12-08, PDFs, audio and video, live | the files change; Windows 11, Python 3.11; real OpenRouter and DeepSeek calls and a real ChatGPT login | a ReActAgent whose tool returns a one-page PDF holding the only copy of a code, and a half-second WAV memo; the code is typed into another tool; five runs per route. `Model.invoke` with a user message holding a spoken code (WAV) or a short video showing one; bodies recorded | Agent: 20 of 20 codes correct. OpenRouter `openai/gpt-5.6-luna` and the ChatGPT login `gpt-5.6-luna`: the PDF went as `input_file` inside its call's output. OpenRouter `deepseek/deepseek-v4.1-flash` with a profile that takes no files, and DeepSeek `deepseek-flash`: the PDF's text in the output. In every run the memo became a note, its base64 was never sent, and the model said it could not listen to it. User messages: OpenRouter `qwen/qwen3.8-omni-flash` and `google/gemini-3.8-flash` took the audio and the video natively and gave both codes right; with a profile that takes neither, each became a note and the model said it could not hear or see it | **No key:** Qwen's own endpoint. Also: user-message audio and video one run each |
| 2026-12-04 to 2026-12-08, stream updates: the LLM, KV-cache, tracer and observability tests; whole folders | the stream-updates change; Windows 11, Python 3.11, fake model servers | pytest on each commit alone except one docs-only commit (the first four on the tests they touch, the later six on the LLM and KV-cache tests); on the whole change, those four folders, then `core`, `harness` (same exclusions) and `agent` | Each commit passed (the LLM tests 1244 on the first; the LLM and KV-cache tests 1315 on the last). The chunk-count, tracer and trace-export tests, and the tests added with each fix, fail with their commit undone. The four folders: 1606 passed, 1 failed: a span-record test that also fails without the change (equal start and end times on Windows). Whole folders: core 7640 passed, 15 failed and 23 errors: the 37 known failures, plus a lock-cleanup test that passes alone with and without the change (3 of 3 each); harness 9233 passed, 42 failed, all known; agent 387 passed | known failures on this machine, outside the LLM clients |
| 2026-12-08, stream updates, live | the stream-updates change; Windows 11, Python 3.11; real OpenRouter and DeepSeek calls and a real ChatGPT login | each stream read with updates on; order, deltas and the rebuild checked; the same bytes replayed with updates off and compared | 20 of 20. OpenRouter `deepseek/deepseek-v4.1-flash`, `z-ai/glm-5.3`, `moonshotai/kimi-k3` and `qwen/qwen3.8-flash` (text, two tools), `openai/gpt-5.6-luna` (text, two tools, and a reply cut by the output limit: `response_done`, `incomplete`). DeepSeek `deepseek-flash`: text, two tools. ChatGPT login `gpt-5.6-luna`: text, two tools, high effort with summary deltas. Four streams cut on purpose after the first text delta: the failure was reported, then a `stream_interrupted` update came. The two read on (OpenRouter DeepSeek and Kimi) then raised the error; the two read only up to the update (the ChatGPT login and DeepSeek's own endpoint) got no error. With updates off: the same chunks and the same error | **No key:** the native Kimi, Qwen and GLM endpoints |

Saved request copies (from phase 1's Chat safety net):

- **The reasoning change:** three Responses copies moved on purpose, listed in the deviations. No Chat copy moved.
- **The tools-mid-task, tool-images, files, stream-updates and session-header changes:** no copy moved.
- The browser-screenshot fix is on `develop`, which has no saved copies.

## Verification conclusion

- Shown, on each change's own branch:
  - Each change's behaviour, by unit tests against fake servers in each provider's style.
  - Chat requests unchanged by all seven, by the saved copies.
  - Live: reasoning went back in the right shape on five OpenRouter models, the ChatGPT login and DeepSeek, five runs each, and nothing sealed reached another model.
  - Live: an announced tool kept round 1 in the provider's cache and was used 10 of 10 times.
  - Live: tool images went inside their call's output on three OpenRouter models, the ChatGPT login and DeepSeek. A code was read from a PDF in 20 of 20 runs, natively and as text. User-message audio and video reached two OpenRouter models.
  - Live: stream updates came in order on 20 streams, cut streams included, and output was unchanged with them off.
  - Live: the session id brought ChatGPT-login cache hits (0 to 2,304 of 2,440 tokens).
- Not covered:
  - The seven changes together, and screenshots in Responses mode.
  - Wide runs for the reasoning, tools-mid-task and tool-images changes.
  - The design's pass bar of 4 of 5 live runs per feature change, for the stream-updates change (one stream per case) and the oversized tool image on Kimi (3 of 5).
  - api.openai.com and the native Kimi, Qwen and GLM endpoints (no keys).
  - Live refusals of announcements, list outputs and summaries.
  - Linux and macOS.
- Phase 3's scope is met on each change's own branch, as far as these checks reach.

### Docs sync

Updated, in English and Chinese:

- `llm.md`, by the reasoning, tools-mid-task, tool-images, files and stream-updates changes;
- `tool.md`, for `make_tool_image`, `tool_output_with_attachments` and `make_tool_attachment`;
- the Connect to LLM guide, by the session-header fix and the stream-updates change;
- the Async Callback Framework guide, by the stream-updates change.

The new error code is on the Chinese status-code page; the English page lists no code after 182005 and was left as it was. The browser-screenshot fix updated its own pages and specs (see its B record). The tool-images and files changes left S_05 and S_04 as they were. No spec or module `AGENTS.md` describes the model clients, so none changed for the other four. The phase 2 record is not edited here.

## Known leftovers

| Item | Nature | Impact and handling | Follow-up |
| --- | --- | --- | --- |
| The seven changes are not merged or tested together | not done yet | Each was tested on its own branch. The reasoning and tools-mid-task changes both add the plan's `origin` and `request_origin()`, with different defaults (`None` and `{}`). Both insert items per reply: an announcement must stay before the reply's first item, reasoning included. The browser-screenshot fix sits on a newer `develop`, which conflicts with every fork branch in `responses_utils.py`, `react_agent.py`, the anomaly-rail test and two generated indexes. The fix itself adds one conflict, in the multimodal tool-result test, with the tool-images and files changes | merge the stack, keep one `origin`, and run the tests on the merged tree before release |
| Built-in tool items between a reasoning item and its text are skipped and not sent back | not checked | OpenAI may want a reasoning item followed by its own output item | check live once built-in tools are used |
| The token budget counts saved reasoning even when it isn't sent (switch off, or a target that drops sealed-only reasoning), because the counters know neither | accepted | compression may start a little early | none planned |
| The `[Earlier reasoning]` prefix is fixed English text | accepted | no option changes it | none planned |
| Models copy the `[Earlier reasoning]` prefix into their own replies | found live | through OpenRouter, Kimi began 4 of 20 replies with it and Qwen 1 of 20, followed by notes that read like reasoning, in the reply's visible text | try a fallback shape that models don't copy |
| Not tried live: api.openai.com (`context: "all_turns"` and its model list, the summary retry, announcements), Kimi announcements, the native Kimi, Qwen and GLM endpoints for images, files and user-message audio and video | not checked | no OpenAI, Moonshot, DashScope or Zhipu key; covered by unit tests and fake servers. The same abilities ran live through OpenRouter and on DeepSeek's own endpoint | live checks with keys; the live provider matrix in phase 5 |
| OpenRouter keeps the whole tool list | on purpose: OpenRouter doesn't document the item | its OpenAI models took an announcement live, with the row forced on, and kept the cache | turn it on if OpenRouter documents the item |
| The layout planner keys a nameless tool by its `type`; not tested with the built-in tools the provider-settings change passes through | not checked | the two changes are on different branches | test after the merge |
| A refused inside layout that arrives as a stream error after HTTP 200 is not retried with the separate layout | not done | only refusals when the response opens are caught. The tool-images change left this to the agent-updates change, but that change retries broken streams only and is built without the tool-images change | a follow-up change |
| Fitting meets provider limits, not readability | open decision | `openai/gpt-5.6-luna` misread a 6000-pixel-wide picture in both layouts | decide on a readability target (OpenAI scales to 2048 anyway) |
| Only tool images that carry their call id are fitted or moved | known limit; D-10 asks for every image to be checked | pictures from other producers (`read_file`, computer use, reward checks) and sessions saved before stay separate and unfitted | move those producers to `make_tool_image` |
| `uv.lock` edited by hand | known | two lines added, since `uv lock` hung on a mirror; `uv lock --check --offline` passes | regenerate with `uv lock` before upstream |
| ReActAgent's iteration observations and the model call's INFO log line (`llm_call_end`) dump tool messages with their metadata | not done | a stored file's base64 appears in observability output and in the INFO log (seen live with the PDF), not in model requests | leave the attachments key out there |
| No size checks for PDFs, audio or video | not done | an oversized file is sent and the provider refuses it (OpenAI: PDFs under 50 MB; Qwen omni: video under 10 MB as base64) | add per-row size limits |
| Non-PDF files in tool results get a note even on rows that take `input_file`; ready-made `input_file` parts that a caller writes into a tool output are not adjusted per row | known limit | — | none planned |
| Code that counts or times chunks must skip update-only ones | handed over | the stream-updates change documents it only | done by the agent-updates change in phase 4: the MoA proposal model, ReActAgent's first-token time and chunk count, the browser policy model; the context engine reads ReActAgent's count |
| No closing update when `Model.stream` times out | handed over | a caller that opened items can't close them | the agent-updates change adds its own `stream_interrupted` update with reason `timeout` |
| A transform that rewrites chunk text leaves the update deltas raw | open decision, documented | callers that show deltas can see text a transform removed; the agent-updates change kept it as is | decide before the outside-apps change passes updates to other apps |
| A reader that stops at the failure update leaves the session tracer's span ended as a normal end | known | the trace export still records the error | later |
| The stream reader makes two calls of an item whose first event has no `call_id` | from the stream-reading change | the updates follow the chunks | fix in the stream-reading change: a call id made from the item id counts as the same call |
| API-key runs on OpenAI's own host send no cache routing key | not done | the `session_id` header is undocumented there; `prompt_cache_key` is OpenAI's documented key | a small change that sends the same id as `prompt_cache_key` |
| Compressors and the session-memory updater send a new session id on every call | known | successive compressions share no cache | reuse the stable compressor identity from KV-cache affinity |
| A Responses client registered under its own provider name gets no session id | known, not a regression | `uses_responses_api()` follows the built-in routing only | decide from the client the model holds |
| Test runs on Windows only | not checked elsewhere | — | upstream CI |
