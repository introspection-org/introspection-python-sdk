"""One ``introspection.training/v1`` row → the chat span it would have come from, and its labels.

The inverse of :func:`~introspection_transform.training.span_to_example`, for
importing a dataset as conversations (introspection-cloud
``docs/design/conversation-import.md``): exporting the span with
``format=training`` returns the row's messages and tools.

The row's leading ``system`` messages become ``gen_ai.system_instructions``,
the messages before its reply ``gen_ai.input.messages``, and the reply
``gen_ai.output.messages``. The reply is the last ``trainable`` message, or
the last assistant message when the row marks none, and must end the row.
Message parts follow the GenAI semantic conventions: text, thinking, an
assistant's tool calls, and each ``tool`` message as a tool call response.

``metadata.labels`` and ``metadata.comment`` are the reply span's annotation,
and ``metadata.model`` its model.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from introspection_transform.training import TrainingConversionError

__all__ = ["ImportedChat", "example_to_chat"]

#: A label's longest spelling and a row's most labels: the annotation write's own limits.
MAX_LABEL_LENGTH = 128
MAX_LABELS = 64


class ImportedChat(BaseModel):
    """One chat span, as flat OpenTelemetry attributes, and the annotation on it."""

    attributes: dict[str, str]
    labels: list[str] = Field(default_factory=list)
    comment: str | None = None
    model: str | None = None
    rejected: str | None = None
    """A worse reply to the same prompt (the row's ``rejected``), as JSON GenAI output messages."""


def example_to_chat(
    row: dict[str, Any], *, labels: list[str] | None = None
) -> ImportedChat:
    """The chat span ``row`` describes. ``labels`` are added to the row's own.

    Raises:
        TrainingConversionError: the row has no reply to annotate, a message
            after it, or a part a chat span cannot carry.
    """
    messages = row.get("messages")
    if not isinstance(messages, list) or not messages:
        raise TrainingConversionError("a row needs a non-empty messages list")
    reply_at = _reply_index(messages)
    if reply_at != len(messages) - 1:
        raise TrainingConversionError(
            "a row's trainable reply must be its last message"
        )
    system: list[str] = []
    history = []
    for message in messages[:reply_at]:
        if not isinstance(message, dict):
            raise TrainingConversionError("a message must be an object")
        if message.get("role") == "system":
            system.append(_text(message))
        else:
            history.append(_message(message))
    attributes = {
        "gen_ai.operation.name": "chat",
        "gen_ai.input.messages": json.dumps(history),
        "gen_ai.output.messages": json.dumps(
            [{**_message(messages[reply_at]), "finish_reason": "stop"}]
        ),
    }
    if system:
        attributes["gen_ai.system_instructions"] = json.dumps(
            [{"type": "text", "content": "\n\n".join(system)}]
        )
    tools = row.get("tools")
    if tools:
        if not isinstance(tools, list):
            raise TrainingConversionError("a row's tools must be a list")
        attributes["gen_ai.tool.definitions"] = json.dumps(
            [_tool(tool) for tool in tools]
        )
    metadata = row.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise TrainingConversionError("a row's metadata must be an object")
    model = metadata.get("model")
    if model:
        attributes["gen_ai.request.model"] = str(model)
    rejected = row.get("rejected")
    if rejected is not None and (
        not isinstance(rejected, list)
        or not all(isinstance(message, dict) for message in rejected)
    ):
        raise TrainingConversionError(
            "a row's rejected must be a list of messages"
        )
    row_labels = metadata.get("labels") or []
    if not isinstance(row_labels, list):
        raise TrainingConversionError("a row's metadata.labels must be a list")
    return ImportedChat(
        attributes=attributes,
        labels=_labels([*row_labels, *(labels or [])]),
        comment=_comment(metadata.get("comment")),
        model=str(model) if model else None,
        rejected=json.dumps([_message(message) for message in rejected])
        if rejected
        else None,
    )


def _reply_index(messages: list[Any]) -> int:
    marked = [
        i
        for i, m in enumerate(messages)
        if isinstance(m, dict) and m.get("trainable") is True
    ]
    if marked:
        if len(marked) > 1:
            raise TrainingConversionError(
                "a row imports as one chat, so it may mark one trainable reply"
            )
        index = marked[0]
    else:
        assistants = [
            i
            for i, m in enumerate(messages)
            if isinstance(m, dict) and m.get("role") == "assistant"
        ]
        if not assistants:
            raise TrainingConversionError("a row needs an assistant reply")
        index = assistants[-1]
    if messages[index].get("role") != "assistant":
        raise TrainingConversionError(
            "a row's trainable reply must be an assistant message"
        )
    return index


def _text(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list) and all(
        isinstance(p, dict)
        and p.get("type") == "text"
        and isinstance(p.get("text", ""), str)
        for p in content
    ):
        return "".join(p.get("text", "") for p in content)
    raise TrainingConversionError(
        f"a {message.get('role')} message must be text"
    )


def _message(message: dict[str, Any]) -> dict[str, Any]:
    """A chat message as a GenAI message: role and parts."""
    role = message.get("role")
    if role == "tool":
        if (
            not isinstance(message.get("tool_call_id"), str)
            or not message["tool_call_id"]
        ):
            raise TrainingConversionError(
                "a tool message needs its tool_call_id"
            )
        return {
            "role": "tool",
            "parts": [
                {
                    "type": "tool_call_response",
                    "id": message["tool_call_id"],
                    "response": _text(message),
                }
            ],
        }
    if role not in ("user", "assistant"):
        raise TrainingConversionError(f"a {role!r} message cannot be imported")
    parts: list[dict[str, Any]] = []
    content = message.get("content")
    if isinstance(content, str):
        if content:
            parts.append({"type": "text", "content": content})
    elif isinstance(content, list):
        for part in content:
            kind = part.get("type") if isinstance(part, dict) else None
            key = {"text": "text", "thinking": "thinking"}.get(str(kind))
            if key is None:
                raise TrainingConversionError(
                    f"a {role} message holds a {kind} part"
                )
            value = part.get(key, "")
            if not isinstance(value, str):
                raise TrainingConversionError(
                    f"a {role} message's {kind} part must be text"
                )
            parts.append({"type": kind, "content": value})
    elif content is not None:
        raise TrainingConversionError(
            f"a {role} message's content must be text or parts"
        )
    calls = message.get("tool_calls") or []
    if not isinstance(calls, list):
        raise TrainingConversionError(
            f"a {role} message's tool_calls must be a list"
        )
    for call in calls:
        if role != "assistant":
            raise TrainingConversionError(
                f"a {role} message holds a tool call"
            )
        function = call.get("function") if isinstance(call, dict) else None
        if (
            not isinstance(function, dict)
            or not isinstance(call.get("id"), str)
            or not call["id"]
            or not isinstance(function.get("name"), str)
            or not function["name"]
        ):
            raise TrainingConversionError(
                "a tool call needs its id and function name"
            )
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments else {}
            except json.JSONDecodeError:
                pass
        parts.append(
            {
                "type": "tool_call",
                "id": call["id"],
                "name": function["name"],
                "arguments": arguments,
            }
        )
    if not parts:
        raise TrainingConversionError(f"a {role} message is empty")
    return {"role": role, "parts": parts}


def _tool(tool: dict[str, Any]) -> dict[str, Any]:
    function = tool.get("function") if isinstance(tool, dict) else None
    if not isinstance(function, dict) or not function.get("name"):
        raise TrainingConversionError("a tool needs a function with a name")
    definition: dict[str, Any] = {
        "type": tool.get("type") or "function",
        "name": function["name"],
    }
    for key in ("description", "parameters"):
        if function.get(key) is not None:
            definition[key] = function[key]
    return definition


def _labels(labels: list[Any]) -> list[str]:
    unique = list(
        dict.fromkeys(
            str(label).strip() for label in labels if str(label).strip()
        )
    )
    if len(unique) > MAX_LABELS:
        raise TrainingConversionError(
            f"a row may carry at most {MAX_LABELS} labels"
        )
    for label in unique:
        if len(label) > MAX_LABEL_LENGTH:
            raise TrainingConversionError(
                f"label {label[:32]!r}… is over {MAX_LABEL_LENGTH} characters"
            )
    return unique


def _comment(comment: Any) -> str | None:
    if comment is None:
        return None
    if not isinstance(comment, str):
        raise TrainingConversionError("a row's metadata.comment must be text")
    return comment.strip() or None
