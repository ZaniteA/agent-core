# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2025-2026. All rights reserved.

from typing import Any, Optional

from pydantic import ConfigDict, Field

from openjiuwen.core.foundation.llm.schema.message import BaseMessage, AssistantMessage, ToolMessage
from openjiuwen.core.foundation.llm.schema.stream_event import ModelStreamEvent
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall


def merge_parser_content(left: Any, right: Any) -> Any:
    """
    Intelligently merge parser_content fields.
    
    Merge strategy:
    - If right is empty, return left
    - If left is empty, return right
    - If both are strings, concatenate them
    - If both are lists, merge (concatenate) them
    - If both are dicts, recursively merge the dicts
    - If object implements __add__ method, use + operator
    - If it's a Pydantic Model, recursively merge fields
    - Otherwise, return right (keep the latest value)
    """
    if right is None:
        return left
    if left is None:
        return right
    
    # String concatenation
    if isinstance(left, str) and isinstance(right, str):
        return left + right
    
    # List concatenation
    if isinstance(left, list) and isinstance(right, list):
        return left + right
    
    # Dictionary recursive merge
    if isinstance(left, dict) and isinstance(right, dict):
        return merge_dicts(left, right)
    
    # Handle custom objects: check if __add__ method is implemented
    if (hasattr(left, '__add__') and 
        type(left) is type(right) and
        not isinstance(left, (int, float, bool))):  # Exclude basic numeric types
        try:
            return left + right
        except (TypeError, NotImplementedError):
            pass
    
    # Handle Pydantic Model objects
    if hasattr(left, 'model_fields') and hasattr(right, 'model_fields'):
        try:
            return merge_pydantic_models(left, right)
        except Exception:
            pass
    
    # Otherwise, keep the latest value
    return right


def merge_dicts(left: dict, right: dict) -> dict:
    """
    Recursively merge two dictionaries.
    
    For the same key:
    - If both values are strings, concatenate them
    - If both values are lists, concatenate them
    - If both values are dicts, recursively merge them
    - Otherwise, use the value from the right side
    """
    result = left.copy()
    
    for key, right_value in right.items():
        if key in result:
            left_value = result[key]
            
            # Recursively handle same types
            if isinstance(left_value, str) and isinstance(right_value, str):
                result[key] = left_value + right_value
            elif isinstance(left_value, list) and isinstance(right_value, list):
                result[key] = left_value + right_value
            elif isinstance(left_value, dict) and isinstance(right_value, dict):
                result[key] = merge_dicts(left_value, right_value)
            else:
                # For different types or other types, use the new value from the right side
                result[key] = right_value
        else:
            result[key] = right_value
    
    return result


def merge_pydantic_models(left: Any, right: Any) -> Any:
    """
    Merge two Pydantic Model instances.
    
    Strategy:
    - Iterate through all fields
    - For string fields, concatenate them
    - For list fields, concatenate them
    - For dict fields, recursively merge them
    - For nested Pydantic Models, recursively merge them
    - For other fields, use the non-empty value from the right side
    """
    if type(left) is not type(right):
        return right
    
    # Get all fields of the model
    merged_data = {}
    
    # First get all field values from the left side
    left_dict = left.model_dump() if hasattr(left, 'model_dump') else left.dict()
    right_dict = right.model_dump() if hasattr(right, 'model_dump') else right.dict()
    
    for field_name in left_dict.keys() | right_dict.keys():
        left_value = left_dict.get(field_name)
        right_value = right_dict.get(field_name)
        
        # Use the common merge logic
        merged_data[field_name] = merge_parser_content(left_value, right_value)
    
    # Create new model instance
    try:
        return type(left)(**merged_data)
    except Exception:
        # If creation fails, return right side
        return right


def merge_reply_metadata(left: dict, right: dict) -> dict:
    """Merge the ``metadata`` of two chunks of one reply, key by key; ``right`` wins for a shared key.

    A reply's metadata may come from more than one writer (the Responses item collector,
    a provider's own keys), so neither side's keys are dropped. Values are not merged.
    """
    return {**(left or {}), **(right or {})}


class BaseMessageChunk(BaseMessage):
    model_config = ConfigDict(arbitrary_types_allowed=True, json_encoders={type(None): lambda _: None})


    def __add__(self, other: "BaseMessageChunk") -> "BaseMessageChunk":
        if not isinstance(other, BaseMessageChunk):
            raise TypeError(f"Cannot add {self.__class__.__name__} to {type(other)}")

        if isinstance(self.content, str) and isinstance(other.content, str):
            combined_content = self.content + other.content
        elif isinstance(self.content, list) and isinstance(other.content, list):
            combined_content = self.content + other.content
        else:
            combined_content = other.content


        return self.__class__(role=self.role, content=combined_content, name=self.name or other.name)


class AssistantMessageChunk(AssistantMessage, BaseMessageChunk):
    # Typed stream updates, only for a caller that asks (``Model.stream(stream_events=True)``).
    # Left out of model_dump(), model_dump_json() and repr; merging chunks with + drops them.
    stream_events: tuple[ModelStreamEvent, ...] = Field(default=(), exclude=True, repr=False)

    def __add__(self, other: Any) -> "AssistantMessageChunk":
        if not isinstance(other, AssistantMessageChunk):
            raise TypeError(f"Cannot add AssistantMessageChunk to {type(other)}")

        # Handle content merging based on type (consistent with BaseMessageChunk)
        if isinstance(self.content, str) and isinstance(other.content, str):
            combined_content = self.content + other.content
        elif isinstance(self.content, list) and isinstance(other.content, list):
            combined_content = self.content + other.content
        else:
            combined_content = other.content

        # merge tool_calls by concatenating fragments of the same call instead of appending new elements
        merged_tool_calls = []
        if self.tool_calls:
            for tc in self.tool_calls:
                merged_tool_calls.append(ToolCall(
                    id=tc.id,
                    type=tc.type,
                    name=tc.name,
                    arguments=tc.arguments,
                    index=tc.index,
                    response_item_id=tc.response_item_id,
                ))

        if other.tool_calls:
            for incoming in other.tool_calls:
                position = _tool_call_merge_position(merged_tool_calls, incoming)
                if position is not None:
                    current = merged_tool_calls[position]
                    merged_tool_calls[position] = ToolCall(
                        id=current.id or incoming.id,
                        type=current.type or incoming.type,
                        name=(current.name if current.name else incoming.name) or "",
                        arguments=(current.arguments or "") + (incoming.arguments or ""),
                        index=current.index,
                        response_item_id=current.response_item_id or incoming.response_item_id,
                    )
                    continue
                # otherwise, push as a new tool_call
                merged_tool_calls.append(ToolCall(
                    id=incoming.id,
                    type=incoming.type,
                    name=incoming.name,
                    arguments=incoming.arguments,
                    index=len(merged_tool_calls),
                    response_item_id=incoming.response_item_id,
                ))

        merged_finish_reason = other.finish_reason if other.finish_reason != "null" else self.finish_reason

        # Token-level fields from streaming providers (e.g. vLLM):
        # - prompt_token_ids only ships in the first chunk; keep whichever side has it.
        # - completion_token_ids streams as deltas per chunk; concatenate.
        # - logprobs streams as a per-chunk object (typically with a "content" list);
        #   merge content lists when both sides are dicts, otherwise prefer the latest.
        merged_prompt_token_ids = self.prompt_token_ids or other.prompt_token_ids
        merged_completion_token_ids = _concat_token_ids(
            self.completion_token_ids, other.completion_token_ids
        )
        merged_logprobs = _merge_logprobs(self.logprobs, other.logprobs)

        return AssistantMessageChunk(
            role=self.role,
            content=combined_content,
            metadata=merge_reply_metadata(self.metadata, other.metadata),
            tool_calls=merged_tool_calls if merged_tool_calls else None,
            usage_metadata=other.usage_metadata or self.usage_metadata,
            finish_reason=merged_finish_reason,
            parser_content=(
                other.parser_content
                if other.parser_content is not None
                else self.parser_content
            ),
            reasoning_content=(self.reasoning_content or '') + (other.reasoning_content or ''),
            prompt_token_ids=merged_prompt_token_ids,
            completion_token_ids=merged_completion_token_ids,
            logprobs=merged_logprobs,
            response_id=other.response_id or self.response_id,
            response_model=other.response_model or self.response_model,
            provider_metadata={**self.provider_metadata, **other.provider_metadata},
            provider_content=(
                other.provider_content
                if other.provider_content is not None
                else self.provider_content
            ),
        )

    def carries_output_token(self) -> bool:
        """Return whether this chunk carries model output rather than stream framing.

        A chunk counts once it holds a non-empty content or reasoning fragment
        (whitespace included, since it is still a generated token), or a tool
        call fragment that names the tool or extends its arguments. Role-only
        deltas, heartbeat deltas, and usage-only or finish-only frames do not
        count. Latency metrics (time to first token) and the stream idle
        timeout share this definition so both measure the same progress.
        """
        if self.content:
            return True
        if self.reasoning_content:
            return True
        return any(call.name or call.arguments for call in self.tool_calls or ())

    def carries_only_stream_events(self) -> bool:
        """Return whether this chunk holds typed stream updates and nothing else.

        Such chunks reach only a caller that asks for updates. They hold no model output,
        usage or finish reason, so stream timing, chunk counts and traces skip them.
        """
        if not self.stream_events:
            return False
        return all(
            getattr(self, name) == field.get_default(call_default_factory=True)
            for name, field in type(self).model_fields.items()
            if name != "stream_events"
        )


def _tool_call_merge_position(merged: list[ToolCall], incoming: ToolCall) -> Optional[int]:
    """Return the position of the call that ``incoming`` continues, or None if it starts a new call.

    Responses API fragments carry their item id (``response_item_id``), so a fragment joins the
    call with the same item id wherever it is: calls written at the same time can interleave.
    Two calls whose call ids are both set and differ are never joined, even with the same item
    id (a gateway may reuse one). If no item id matches, a fragment joins the call with the same
    call id (a gateway may change the item id). Chat Completions fragments have no item id and
    join the last call, as before.
    """
    if incoming.response_item_id:
        for position, call in enumerate(merged):
            if call.response_item_id == incoming.response_item_id and not (
                call.id and incoming.id and call.id != incoming.id
            ):
                return position
        if incoming.id:
            for position, call in enumerate(merged):
                if call.id == incoming.id:
                    return position
        return None
    if not merged:
        return None
    last = merged[-1]
    same_id = (last.id and incoming.id and last.id == incoming.id) or (not last.id or not incoming.id)
    if (same_id and hasattr(last, 'type') and last.type == 'function'
            and hasattr(incoming, 'type') and incoming.type == 'function'):
        return len(merged) - 1
    return None


def _concat_token_ids(left: Any, right: Any) -> Any:
    """Concatenate streaming completion_token_ids deltas."""
    if not left:
        return right
    if not right:
        return left
    if isinstance(left, list) and isinstance(right, list):
        return left + right
    return right


def _merge_logprobs(left: Any, right: Any) -> Any:
    """Merge per-chunk logprobs payloads.

    Streaming providers emit logprobs as ``{"content": [...]}`` per chunk;
    concatenate the ``content`` lists so the accumulated message exposes
    the full sequence. Falls back to keeping the latest when shapes differ.
    """
    if left is None:
        return right
    if right is None:
        return left
    if isinstance(left, dict) and isinstance(right, dict):
        merged = dict(left)
        for key, right_val in right.items():
            left_val = merged.get(key)
            if isinstance(left_val, list) and isinstance(right_val, list):
                merged[key] = left_val + right_val
            elif left_val is None:
                merged[key] = right_val
            else:
                merged[key] = right_val
        return merged
    if isinstance(left, list) and isinstance(right, list):
        return left + right
    return right


class ToolMessageChunk(ToolMessage, BaseMessageChunk):
    def __add__(self, other: Any) -> "ToolMessageChunk":
        if not isinstance(other, ToolMessageChunk):
            raise TypeError(f"Cannot add ToolMessageChunk to {type(other)}")

        return ToolMessageChunk(
            role="tool",
            content=(self.content or "") + (other.content or ""),
            tool_call_id=other.tool_call_id or self.tool_call_id
        )
