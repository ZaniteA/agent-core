# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Files, audio and video in model messages (design D-10).

Each type goes natively where the provider documents it, and has one fixed fallback elsewhere:
a file goes as its text (PDFs) or a note, audio and video as a note. Nothing is dropped silently.

- A tool's attachments: :func:`add_tool_attachments` writes the fallback into the tool message's
  text, which is what Chat mode and most Responses providers get, and, where the model sends them
  (:func:`tool_attachment_rules`), keeps the files and videos in the message's metadata, with the data
  of those the row sends. :func:`tool_output_with_files` swaps the text for the file or video where the
  rules row takes it in tool results: PDFs on OpenAI, the ChatGPT login and OpenRouter, video on MiniMax.
  Audio stays a note there: no provider in scope documents audio in tool results.
- A user's attachments in Responses mode: :func:`user_attachment_part` sends a file, audio or video
  part natively where the rules row takes it, and as text or a note elsewhere; a file given by URL
  or ID goes as it is. A PDF is opened on every row, as a tool's is, and one that can't be read goes
  as a note. Opening it takes time, so the client builds such a request off the event loop
  (:func:`reads_user_files`).
- A file, audio or video over the row's size limits (``attachment_limits``) goes as text or a note too,
  and so do a request's oldest files when all it sends are over the row's limit for one request
  (:func:`within_request_file_limit`).
- Logs and an agent's observations leave the stored files out (:func:`without_tool_attachments`,
  :func:`observation_dump`); the history keeps them.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import hashlib
from typing import TYPE_CHECKING, Any, Callable, Optional, TypeVar, Union

from openjiuwen.core.foundation.llm.reasoning import resolve_reasoning_protocol
from openjiuwen.core.foundation.llm.schema.config import LLMApiMode
from openjiuwen.core.foundation.llm.schema.message import OPENJIUWEN_TOOL_ATTACHMENTS_METADATA
from openjiuwen.core.foundation.llm.utils.bounded_cache import BoundedCache
from openjiuwen.core.foundation.llm.utils.endpoint_profiles import resolve_responses_rules
from openjiuwen.core.foundation.tool.attachments import (
    attachment_fallback,
    sniffed_attachment_type,
    tool_result_attachments,
)
from openjiuwen.core.foundation.tool.pdf_text import extract_pdf_text

if TYPE_CHECKING:
    from openjiuwen.core.foundation.llm.utils.endpoint_profiles import ResponsesEndpointRules
    from openjiuwen.core.foundation.llm.utils.responses_plan import ResponsesRequestPlan

# What a tool message keeps of each file or video item; its text is in the message already.
_STORED_FILE_KEYS = ("type", "mime_type", "filename", "data_url", "source", "source_path")
# Audio formats every provider in scope takes as input_audio.
_AUDIO_FORMATS = {"wav": "audio/wav", "mp3": "audio/mpeg"}
# OpenAI's audio_url (the "url" audio_part) also takes these, each "with the media type that matches the file
# format" (https://developers.openai.com/api/docs/guides/audio-understanding, read 14 Dec 2026). PCM also
# needs its sample rate, which only OpenAI's format object carries: {"type": "audio/pcm", "sample_rate": 16000},
# "an integer from 8,000 to 48,000 Hz".
_URL_AUDIO_FORMATS = {
    **_AUDIO_FORMATS, "m4a": "audio/mp4", "webm": "audio/webm", "ogg": "audio/ogg", "pcm": "audio/pcm",
}
_URL_AUDIO_NAMES = "WAV, MP3, M4A, WebM, OGG and PCM"
# The format name of each audio MIME type a data URL or a format object may carry.
_AUDIO_TYPE_FORMATS = {
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/mpeg": "mp3", "audio/mp3": "mp3",
    "audio/mp4": "m4a", "audio/webm": "webm", "audio/ogg": "ogg", "audio/pcm": "pcm",
}
# A user message is sent again with every request, so each PDF's text is kept, keyed by the PDF's
# digest, for every client in the process. A text keeps to pdf_text's budget (about 100,000
# characters) but for its first page, which is kept whole; a text over the cache's size is read
# again each time. A PDF that can't be read is kept as _UNREADABLE.
_PDF_TEXTS: BoundedCache[str] = BoundedCache(max_entries=32, max_size=4 * 1_048_576, size=len)
# Never a PDF's text, which is "" or starts with a page heading.
_UNREADABLE = "\0"
_Built = TypeVar("_Built")


@dataclasses.dataclass
class RequestFileBudget:
    """The files one request sends natively, counted against the row's limit for all of them.

    ``over`` is how many of the oldest go as their text or a note instead (see
    :func:`within_request_file_limit`); ``sizes`` holds each file's size as it is counted, oldest first.
    """

    limit: int
    over: int = 0
    sizes: list[int] = dataclasses.field(default_factory=list)

    def keeps(self, file_data: str) -> bool:
        """Count the next file the request would send natively; False when it is one of the oldest left out."""
        self.sizes.append(_file_bytes(file_data))
        return len(self.sizes) > self.over

    def files_over(self) -> int:
        """How many of the oldest files counted don't fit in the limit, the newest kept first."""
        total = 0
        for index in range(len(self.sizes) - 1, -1, -1):
            total += self.sizes[index]
            if total > self.limit:
                return index + 1
        return 0


def within_request_file_limit(
    build: Callable[[Optional[ResponsesRequestPlan]], _Built], plan: Optional[ResponsesRequestPlan]
) -> _Built:
    """``build(plan)``, the request's input, with the files it sends natively kept to the row's limit for all.

    Where the row has one (``max_request_file_bytes``), the files are counted as the input is built.
    When they are over it, the input is built again: the newest are kept while they fit, and the older
    ones go as their text or a note, saying they are over the size limit. Files given by a link or an
    ID have no bytes to count.
    """
    limits = plan.rules.attachment_limits if plan is not None else None
    limit = limits.max_request_file_bytes if limits is not None else None
    if limit is None:
        return build(plan)
    counted = RequestFileBudget(limit)
    built = build(dataclasses.replace(plan, file_budget=counted))
    over = counted.files_over()
    if not over:
        return built
    return build(dataclasses.replace(plan, file_budget=RequestFileBudget(limit, over=over)))


def add_tool_attachments(
    tool_message: Any, tool_result: Any, *, keep: Union[bool, ResponsesEndpointRules] = True
) -> None:
    """Give ``tool_message`` the file, audio and video attachments of ``tool_result``.

    The message's text gets what the model reads in place of each one (see ``attachment_fallback``).
    Files and videos are also kept in its metadata, each with that text, for :func:`tool_output_with_files`.
    ``keep`` says which, and which keep their data, the part a provider is sent:

    - a rules row (see :func:`tool_attachment_rules`): files where it takes files in tool results, only
      a PDF with its data, and videos where it takes video there, with their data if it takes their type;
    - True: those any row takes, a PDF and a video with their data;
    - False, as in Chat mode: none. The data is kept nowhere, so a model that takes them later gets the text.

    A file that can't be read (``unreadable``) isn't kept, since a provider would refuse it. A message
    that already has them is left as it is.
    """
    items = tool_result_attachments(tool_result)
    if tool_message is None or not items:
        return
    fallbacks = [attachment_fallback(item) for item in items]
    text = "\n\n".join(fallbacks)
    content = tool_message.content
    if isinstance(content, list):
        if {"type": "text", "text": text} in content:
            return
        tool_message.content = [*content, {"type": "text", "text": text}]
    else:
        if text in str(content or ""):
            return
        tool_message.content = f"{content}\n\n{text}" if content else text
    kept = []
    for item, fallback in zip(items, fallbacks):
        entry = _kept_entry(item, keep)
        if entry is not None:
            kept.append({**entry, "fallback": fallback})
    if kept:
        tool_message.metadata = {**tool_message.metadata, OPENJIUWEN_TOOL_ATTACHMENTS_METADATA: kept}


def tool_attachment_rules(config: Any) -> Optional[ResponsesEndpointRules]:
    """The rules row of a model of client config ``config``, which says which tool attachments it sends natively.

    The row in Responses mode (``api_mode="responses"`` or the ChatGPT login), for
    :func:`add_tool_attachments`; None in Chat mode and without a config.
    """
    if resolve_reasoning_protocol(config) != LLMApiMode.Responses.value:
        return None
    return resolve_responses_rules(config)


def observation_dump(tool_message: Any) -> dict[str, Any]:
    """``tool_message`` as JSON for an agent's observations: without its files, whose text stays in its content."""
    return tool_message.model_dump(mode="json", exclude={"metadata": {OPENJIUWEN_TOOL_ATTACHMENTS_METADATA}})


def without_tool_attachments(messages: Any) -> Any:
    """``messages`` without the files kept in tool messages' metadata, for logs; their text stays.

    Takes one message (object or dict), a list of them, or anything else. A message that holds the
    key is copied, so the caller's messages never change.
    """
    if isinstance(messages, list):
        return [without_tool_attachments(message) for message in messages]
    if isinstance(messages, dict):
        metadata = messages.get("metadata")
    else:
        metadata = getattr(messages, "metadata", None)
    if not isinstance(metadata, dict) or OPENJIUWEN_TOOL_ATTACHMENTS_METADATA not in metadata:
        return messages
    rest = {key: value for key, value in metadata.items() if key != OPENJIUWEN_TOOL_ATTACHMENTS_METADATA}
    if isinstance(messages, dict):
        return {**messages, "metadata": rest}
    return messages.model_copy(update={"metadata": rest})


def tool_output_with_files(
    item: dict[str, Any],
    message: dict[str, Any],
    plan: ResponsesRequestPlan,
) -> dict[str, Any]:
    """``item``, the ``function_call_output`` of tool message ``message``, with its PDFs and videos sent natively.

    Only where the rules row takes them in tool results (``tool_result_files``, ``tool_result_video``).
    Each one's text or note in the output is swapped for a label and an ``input_file`` or ``input_video``
    part. One whose text isn't in the output (changed since, by a context processor say) is left as text,
    and so is one over the row's size limits, with a note saying so. Other files stay as their text or
    note, which says only PDFs are sent, and a video of a type the row doesn't take keeps a note saying so.
    """
    metadata = message.get("metadata")
    kept = metadata.get(OPENJIUWEN_TOOL_ATTACHMENTS_METADATA) if isinstance(metadata, dict) else None
    text = item.get("output")
    rules = plan.rules
    takes = rules.tool_result_files or rules.tool_result_video
    if not takes or not isinstance(kept, list) or not isinstance(text, str):
        return item
    native: list[dict[str, Any]] = []
    for file in kept:
        if not isinstance(file, dict):
            continue
        if _is_video_in(file, text):
            if rules.tool_result_video:
                text = _with_native_video(file, text, rules, native)
            continue
        if not rules.tool_result_files:
            continue
        if _is_other_file_in(file, text):
            # The row may take this type too, but only PDFs are sent.
            fallback = file["fallback"]
            other_text = fallback.partition("\n")[2]
            note = attachment_fallback({**file, "text": other_text}, reason="only PDFs are sent to this model here")
            text = text.replace(fallback, note, 1)
            continue
        if not _is_pdf_in(file, text):
            continue
        fallback = file["fallback"]
        if _file_too_large(file["data_url"], rules) or not _fits_request(file["data_url"], plan):
            pdf_text = fallback.partition("\n")[2]
            text = text.replace(fallback, attachment_fallback({**file, "text": pdf_text}, too_large=True), 1)
            continue
        text = _without_fallback(text, fallback)
        native.append({"type": "input_text", "text": _loaded_label("File", file)})
        native.append(_input_file(file.get("filename"), file["data_url"], rules))
    if not native:
        return {**item, "output": text}
    output = [{"type": "input_text", "text": text}] if text else []
    return {**item, "output": output + native}


def user_attachment_part(part: Any, plan: ResponsesRequestPlan) -> Optional[dict[str, Any]]:
    """The Responses part for a file, audio or video part of a user message; None for any other part.

    Native where the rules row takes it, otherwise an ``input_text`` with the file's text or a note.
    """
    if not isinstance(part, dict):
        return None
    part_type = part.get("type")
    if part_type in ("file", "input_file"):
        return _user_file_part(part, plan)
    if part_type == "input_audio":
        return _user_audio_part(part, plan)
    if part_type in ("video_url", "input_video"):
        return _user_video_part(part, plan)
    return None


def user_image_part(image: dict[str, Any], plan: ResponsesRequestPlan) -> dict[str, Any]:
    """A user message's ``input_image`` part, whatever shape it came in; on a row that takes only base64
    images, a note when it holds a link."""
    image_url = image.get("image_url")
    url = image_url.get("url") if isinstance(image_url, dict) else image_url
    if plan.rules.images_need_data_url and isinstance(url, str) and url.startswith(("http://", "https://")):
        return _note("[Image not attached: this model takes only base64 images, not links.]")
    return image


def reads_user_files(messages: Any) -> bool:
    """Whether building a request reads a user file: true when a user message has a file part.

    :func:`user_attachment_part` opens every PDF, on rows that take files to see that it can be read,
    and elsewhere for its text.
    """
    if not isinstance(messages, list):
        return False
    for message in messages:
        is_dict = isinstance(message, dict)
        role = message.get("role") if is_dict else getattr(message, "role", None)
        content = message.get("content") if is_dict else getattr(message, "content", None)
        if role != "user" or not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") in ("file", "input_file"):
                return True
    return False


def _kept_entry(item: dict[str, Any], keep: Union[bool, ResponsesEndpointRules]) -> Optional[dict[str, Any]]:
    """What a tool message keeps of attachment ``item`` with ``keep`` (see :func:`add_tool_attachments`), or None."""
    if keep is False or item.get("unreadable"):
        return None
    entry = {key: item[key] for key in _STORED_FILE_KEYS if key in item}
    if item.get("type") == "file" and (keep is True or keep.tool_result_files):
        if entry.get("mime_type") != "application/pdf":
            entry.pop("data_url", None)  # its note is all that is sent
        return entry
    if item.get("type") == "video" and (keep is True or keep.tool_result_video):
        if keep is not True and entry.get("mime_type") not in keep.tool_result_video:
            entry.pop("data_url", None)  # a type the row doesn't take: its note says so
        return entry
    return None


def _with_native_video(
    video: dict[str, Any], text: str, rules: ResponsesEndpointRules, native: list[dict[str, Any]]
) -> str:
    """``text`` with stored ``video``'s note swapped for its label and ``input_video`` part, added to ``native``.

    A video of a type the row doesn't take in tool results, or over its size limit, keeps a note saying so.
    """
    fallback = video["fallback"]
    data_url = str(video.get("data_url") or "")
    if video.get("mime_type") not in rules.tool_result_video or not data_url.startswith("data:video/"):
        note = attachment_fallback(video, reason="this model can't take this type of video here")
        return text.replace(fallback, note, 1)
    if _media_too_large(rules, data_url):
        return text.replace(fallback, attachment_fallback(video, too_large=True), 1)
    native.append({"type": "input_text", "text": _loaded_label("Video", video)})
    native.append({"type": "input_video", "video_url": data_url})
    return _without_fallback(text, fallback)


def _without_fallback(text: str, fallback: str) -> str:
    """The tool output ``text`` without an attachment's ``fallback``, and the blank line before it."""
    separated = f"\n\n{fallback}"
    return text.replace(separated, "", 1) if separated in text else text.replace(fallback, "", 1)


def _loaded_label(noun: str, stored: dict[str, Any]) -> str:
    """The label sent before a tool's attachment ``stored``, such as "File loaded from reports: /data/q3.pdf"."""
    source_path = stored.get("source_path") or stored.get("filename") or noun.lower()
    return f"{noun} loaded from {stored.get('source') or 'tool'}: {source_path}"


def _is_video_in(file: dict[str, Any], text: str) -> bool:
    """Whether ``file`` is a stored video whose note is in the tool output ``text``."""
    fallback = file.get("fallback")
    return file.get("type") == "video" and isinstance(fallback, str) and bool(fallback) and fallback in text


def _is_other_file_in(file: dict[str, Any], text: str) -> bool:
    """Whether ``file`` is a stored file other than a PDF whose text or note is in the tool output ``text``."""
    fallback = file.get("fallback")
    if file.get("mime_type") == "application/pdf" or not isinstance(fallback, str) or not fallback:
        return False
    return fallback in text


def _is_pdf_in(file: dict[str, Any], text: str) -> bool:
    """Whether ``file`` is a stored PDF whose text is in the tool output ``text``."""
    fallback = file.get("fallback")
    if file.get("mime_type") != "application/pdf" or not isinstance(fallback, str) or not fallback:
        return False
    return fallback in text and str(file.get("data_url") or "").startswith("data:application/pdf")


def _user_file_part(part: dict[str, Any], plan: ResponsesRequestPlan) -> dict[str, Any]:
    rules = plan.rules
    fields = part.get("file") if part.get("type") == "file" and isinstance(part.get("file"), dict) else part
    filename = fields.get("filename")
    file_data = fields.get("file_data")
    has_bytes = isinstance(file_data, str) and bool(file_data)
    if has_bytes:
        file_data = _without_whitespace(file_data)
    mime_type = _file_type(file_data) if has_bytes else ""
    text = _pdf_text(file_data) if mime_type == "application/pdf" else ""
    if text is None:
        # Providers refuse such a PDF ("badly formatted or corrupted"), and the history would resend it,
        # so it goes as a note on every row, as a tool's does. Checked first, so it doesn't count in
        # the request's file budget.
        unreadable = {"type": "file", "filename": filename, "mime_type": mime_type, "unreadable": True}
        return _note(attachment_fallback(unreadable))
    too_large = has_bytes and _file_too_large(file_data, rules)
    too_large = too_large or (has_bytes and rules.user_files and not _fits_request(file_data, plan))
    reference = {key: fields[key] for key in ("file_id", "file_url") if fields.get(key)}
    if rules.user_files and not too_large:
        if part.get("type") == "input_file" and rules.file_names and not (has_bytes and _is_bare(file_data)):
            return {**part, "file_data": file_data} if has_bytes else dict(part)
        if has_bytes:
            return _input_file(filename, file_data, rules, mime_type)
        return {"type": "input_file", **reference}
    if reference and not has_bytes:
        # A file given by URL or ID has no bytes to read as text, so it goes as it is: DashScope
        # documents file URLs, DeepSeek the IDs of uploaded files, and the default row (Azure OpenAI,
        # a LiteLLM proxy) both, as OpenAI does. Other rows get it as it is too, as before.
        return dict(part) if part.get("type") == "input_file" else {"type": "input_file", **reference}
    item = {"type": "file", "filename": filename, "mime_type": mime_type or None, "text": text}
    return _note(attachment_fallback(item, too_large=too_large))


def _user_audio_part(part: dict[str, Any], plan: ResponsesRequestPlan) -> dict[str, Any]:
    nested = part.get("input_audio") if isinstance(part.get("input_audio"), dict) else part
    # Chat names the format ("wav"); OpenAI's Responses API gives an object with its MIME type.
    format_object = nested.get("format") if isinstance(nested.get("format"), dict) else None
    if format_object:
        given_type = str(format_object.get("type") or "").lower()
        declared = _AUDIO_TYPE_FORMATS.get(given_type, given_type.partition("/")[2])
    else:
        declared = str(nested.get("format") or "").lower()
    data = _without_whitespace(str(nested.get("data") or ""))
    audio_url = nested.get("audio_url")
    if isinstance(audio_url, str) and audio_url.startswith("data:"):
        audio_url = _without_whitespace(audio_url)  # a link goes as it is
    file_id = nested.get("file_id")
    # A data URL's own type wins over the declared format when it's a known one: it describes the bytes,
    # and OpenAI refuses a "declared audio format" that doesn't match it.
    url_type = _data_url_type(data or str(audio_url or ""))
    audio_format = _AUDIO_TYPE_FORMATS.get(url_type) or declared
    data = data.partition(",")[2] if data.startswith("data:") else data
    mime_type = _URL_AUDIO_FORMATS.get(audio_format, f"audio/{audio_format or 'unknown'}")
    url_row = plan.rules.audio_part == "url"
    if not _takes(plan.rules.audio, plan.model):
        return _note(attachment_fallback({"type": "audio", "mime_type": mime_type}))
    if file_id and not data and not audio_url and not url_row:
        return _note(f"[Audio attachment ({mime_type}) not attached: audio given by a file ID can't be sent here.]")
    if (audio_format or not file_id) and audio_format not in (_URL_AUDIO_FORMATS if url_row else _AUDIO_FORMATS):
        names = _URL_AUDIO_NAMES if url_row else "WAV and MP3"
        return _note(f"[Audio attachment ({mime_type}) not attached: only {names} audio can be sent here.]")
    rate = format_object.get("sample_rate") if format_object else None
    good_rate = isinstance(rate, int) and 8000 <= rate <= 48000  # True is 1, so a bool is out of range too
    if audio_format == "pcm" and not good_rate:
        return _note(
            "[Audio attachment (audio/pcm) not attached: PCM audio needs its sample rate, from 8,000 to 48,000 Hz.]"
        )
    # Rebuilt from the type settled on: OpenAI takes only its own type names, and refuses a sample rate
    # on an encoded format ("Encoded audio must not specify a sample rate").
    rebuilt = {"type": mime_type, **({"sample_rate": rate} if audio_format == "pcm" else {})}
    kept_format = {"format": rebuilt} if format_object else {}
    if file_id and not data and not audio_url:
        # OpenAI documents an uploaded file as {"type": "input_audio", "file_id": "file-abc123"}.
        return {"type": "input_audio", "file_id": file_id, **kept_format}
    # Measured as the data URL that is sent, without building it.
    too_large = bool(data) and _media_too_large(plan.rules, "data:", mime_type, ";base64,", data)
    if not data and isinstance(audio_url, str) and audio_url.startswith("data:"):
        too_large = _media_too_large(plan.rules, audio_url)
    if too_large:
        return _note(attachment_fallback({"type": "audio", "mime_type": mime_type}, too_large=True))
    if not data and not audio_url:
        return _note(f"[Audio attachment ({mime_type}) not attached: it holds no audio data or link.]")
    if plan.rules.audio_part == "flat":
        source = {"audio_url": audio_url} if audio_url and not data else {"data": f"data:{mime_type};base64,{data}"}
        return {"type": "input_audio", "format": audio_format, **source}
    if url_row and (data or str(audio_url).startswith("data:")):
        if data or url_type != mime_type:  # an alias such as audio/x-wav goes as OpenAI's own name
            source = f"data:{mime_type};base64,{data or audio_url.partition(',')[2]}"
        else:
            source = audio_url
        return {"type": "input_audio", "audio_url": source, **kept_format}
    if not data and str(audio_url).startswith("data:"):
        data = audio_url.partition(",")[2]  # OpenAI's audio_url goes in the row's own shape, as Chat's data does
    if not data:
        return _note(f"[Audio attachment ({mime_type}) not attached: only base64 audio can be sent here, not links.]")
    return {"type": "input_audio", "input_audio": {"data": data, "format": audio_format}}


def _user_video_part(part: dict[str, Any], plan: ResponsesRequestPlan) -> dict[str, Any]:
    video_url = part.get("video_url")
    url = video_url.get("url") if isinstance(video_url, dict) else video_url
    if isinstance(url, str) and url.startswith("data:"):
        url = _without_whitespace(url)  # a link goes as it is
    mime_type = _data_url_type(url) if isinstance(url, str) else ""
    if not _takes(plan.rules.video, plan.model) or not isinstance(url, str) or not url:
        return _note(attachment_fallback({"type": "video", "mime_type": mime_type or None}))
    if mime_type and plan.rules.video_needs_link:
        return _note(f"[Video attachment ({mime_type}) not attached: only video links can be sent here, not base64.]")
    if mime_type and _media_too_large(plan.rules, url):
        return _note(attachment_fallback({"type": "video", "mime_type": mime_type}, too_large=True))
    return {"type": "input_video", "video_url": url}


def _input_file(filename: Any, data_url: str, rules: ResponsesEndpointRules, mime_type: str = "") -> dict[str, Any]:
    """An ``input_file`` part in the row's shape: a data URL, with the filename where the row takes one.

    Bare base64 is wrapped in a data URL of ``mime_type``, the type its first bytes show (see ``_file_type``).
    """
    if _is_bare(data_url):
        data_url = f"data:{mime_type or 'application/octet-stream'};base64,{data_url}"
    named = {"filename": str(filename)} if filename and rules.file_names else {}
    return {"type": "input_file", **named, "file_data": data_url}


def _file_too_large(file_data: str, rules: ResponsesEndpointRules) -> bool:
    """Whether base64 ``file_data`` (a data URL or bare) is over the row's file size limit."""
    limit = rules.attachment_limits.max_file_bytes if rules.attachment_limits else None
    return limit is not None and _file_bytes(file_data) > limit


def _fits_request(file_data: str, plan: ResponsesRequestPlan) -> bool:
    """Whether a file the request would send natively stays native, counting it (see ``RequestFileBudget``)."""
    return plan.file_budget is None or plan.file_budget.keeps(file_data)


def _file_bytes(file_data: str) -> int:
    """The size of base64 ``file_data`` (a data URL or bare), counted from its length.

    Whitespace in the base64 makes it a little high.
    """
    payload_chars = len(file_data) - file_data.find(",") - 1 if file_data.startswith("data:") else len(file_data)
    padding = 2 if file_data.endswith("==") else int(file_data.endswith("="))
    return payload_chars * 3 // 4 - padding


def _media_too_large(rules: ResponsesEndpointRules, *data_url: str) -> bool:
    """Whether an audio or video data URL, given whole or in pieces, is over the row's limit for them."""
    limit = rules.attachment_limits.max_media_data_url_chars if rules.attachment_limits else None
    return limit is not None and sum(map(len, data_url)) > limit


def _takes(models: bool | tuple[str, ...], model: str) -> bool:
    """Whether a rules field that is True, False or model-name prefixes covers ``model``."""
    if isinstance(models, bool):
        return models
    name = str(model or "").lower()
    return any(name.startswith(prefix) for prefix in models)


def _pdf_text(data_url: str) -> Optional[str]:
    """The text of a PDF data URL or bare base64, without whitespace (see ``_without_whitespace``): "" when it has
    none, None when it can't be read (see ``_PDF_TEXTS``)."""
    payload = data_url if _is_bare(data_url) else data_url.partition(",")[2]
    key = hashlib.sha256(payload.encode("utf-8", "surrogatepass")).digest()
    kept = _PDF_TEXTS.get(key)
    if kept is not None:
        return None if kept == _UNREADABLE else kept
    try:
        text = extract_pdf_text(base64.b64decode(payload, validate=True))
    except (binascii.Error, ValueError):
        text = None  # not base64, so no PDF either
    except MemoryError:
        return None  # not the PDF's fault, so it isn't cached: the next request reads it again
    _PDF_TEXTS.put(key, _UNREADABLE if text is None else text)
    return text


def _file_type(file_data: str) -> str:
    """The MIME type of base64 ``file_data``, without whitespace: its data URL's, or what its first bytes show when
    it gives none or only ``application/octet-stream`` (bare base64 is untyped); "" when neither says."""
    given = _data_url_type(file_data)
    if given and given != "application/octet-stream":
        return given
    payload = file_data if _is_bare(file_data) else file_data.partition(",")[2]
    try:
        head = base64.b64decode(payload[:16], validate=True)
    except (binascii.Error, ValueError):
        return given
    return sniffed_attachment_type(head) or given


def _is_bare(file_data: str) -> bool:
    return not file_data.startswith("data:")


def _without_whitespace(base64_data: str) -> str:
    """Base64 ``base64_data``, bare or a data URL, as it is sent: without whitespace. Base64 often comes in lines
    (``base64.encodebytes`` writes LF, MIME CRLF), which OpenAI refuses in audio and files; video goes the same way."""
    return "".join(base64_data.split())


def _data_url_type(url: str) -> str:
    if not url.startswith("data:"):
        return ""
    return url[len("data:"):].partition(",")[0].split(";")[0].lower()


def _note(text: str) -> dict[str, Any]:
    return {"type": "input_text", "text": text}
