"""A GenAI span → one training example in ``introspection.training/v1``, and its provider views.

The format is OpenAI chat ``messages`` with ``trainable`` on every message, the
agent's ``tools``, an optional ``rejected`` completion and ``metadata`` no
provider sees (introspection-cloud ``docs/design/training-format.md``). The
Fireworks and Tinker training toolchains both read its SFT view; its DPO view is
the chosen/rejected pair.

One span is one example: its system instructions, its input messages, and its
output as the one trainable reply. A span from a conversation item detail read
carries the whole history in its input messages, so it makes a complete
multi-turn example; one from a list read carries only that call's new messages.

What maps:

- ``system_instructions``, and any ``system`` input message, become one
  leading ``system`` message;
- a text part is text, a thinking part a ``{"type": "thinking"}`` part, a
  compaction part the summary text the model was shown;
- an assistant's tool call parts become its ``tool_calls``, with the arguments
  as a JSON string;
- each tool response part becomes its own ``tool`` message;
- ``gen_ai.tool.definitions`` become OpenAI function ``tools``.

Anything else (an image, a file, an unknown part, a tool call without an id)
raises :class:`TrainingConversionError` rather than being dropped, since an
example missing what the model saw teaches the wrong thing.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from introspection_transform.genai import (
    CompactionPart,
    InputMessage,
    OutputMessage,
    TextPart,
    ThinkingPart,
    ToolCallRequestPart,
    ToolCallResponsePart,
)
from introspection_transform.genai_span import GenAiSpan

__all__ = [
    "TRAINING_FORMAT",
    "TrainingConversionError",
    "TrainingExample",
    "TrainingMessage",
    "TrainingMetadata",
    "TrainingSource",
    "dpo_pair",
    "preference_sides",
    "sft_row",
    "span_to_example",
]

logger = logging.getLogger(__name__)

TRAINING_FORMAT = "introspection.training/v1"

_CONVERSATION_OPENERS = ("system", "user")


class TrainingConversionError(ValueError):
    """The span holds something a training example cannot carry."""


class TrainingMessage(BaseModel):
    """One OpenAI chat message, with whether its tokens are trained on."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict[str, str]] | None = None
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None
    trainable: bool | None = None


class TrainingSource(BaseModel):
    """The span an example came from."""

    conversation_id: str | None = None
    trace_id: str
    span_id: str | None = None


class TrainingMetadata(BaseModel):
    """Lineage and labels; never sent to a provider."""

    model_config = ConfigDict(extra="allow")

    format: Literal["introspection.training/v1"] = TRAINING_FORMAT
    source: TrainingSource
    labels: list[str] = Field(default_factory=list)
    model: str | None = None


class TrainingExample(BaseModel):
    """One line of ``introspection.training/v1``."""

    messages: list[TrainingMessage]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    rejected: list[TrainingMessage] | None = None
    metadata: TrainingMetadata


def span_to_example(
    span: GenAiSpan,
    *,
    labels: list[str] | None = None,
    reply: str | None = None,
    rejected: str | None = None,
) -> TrainingExample:
    """The training example ``span`` makes, its output the trainable reply.

    ``labels`` defaults to the span's annotation labels. ``reply`` replaces the
    reply's content with a target, such as one assembled from labels, keeping
    the span's own reply out of the example. ``rejected`` adds a worse reply
    to the same prompt, which makes the example a preference pair.

    Raises:
        TrainingConversionError: the span has no output, or holds a part a
            training example cannot carry (see the module docstring).
    """
    if not span.output_messages:
        raise TrainingConversionError(
            f"span {span.span_id} has no output to train on"
        )
    system = (
        [
            instruction.content
            for instruction in (
                span.attributes.gen_ai.system_instructions or []
            )
        ]
        if span.attributes.gen_ai
        else []
    )
    history: list[TrainingMessage] = []
    for message in span.input_messages:
        if message.role == "system":
            system.extend(_texts(message))
        else:
            history.extend(_messages(message))
    output: list[TrainingMessage] = []
    for message in span.output_messages:
        output.extend(_messages(message))
    if reply is not None:
        output = [TrainingMessage(role="assistant", content=reply)]
    for message in history:
        message.trainable = False
    for message in output:
        message.trainable = message.role == "assistant"
    leading = (
        [
            TrainingMessage(
                role="system", content="\n\n".join(system), trainable=False
            )
        ]
        if system
        else []
    )
    if span.annotation is not None and labels is None:
        labels = list(span.annotation.labels)
    example = TrainingExample(
        messages=[*leading, *history, *output],
        tools=_tools(span),
        rejected=(
            [TrainingMessage(role="assistant", content=rejected)]
            if rejected is not None
            else None
        ),
        metadata=TrainingMetadata(
            source=TrainingSource(
                conversation_id=span.conversation_id,
                trace_id=span.trace_id,
                span_id=span.span_id,
            ),
            labels=labels or [],
            model=span.model,
        ),
    )
    logger.debug(
        "Converted a span to a training example",
        extra={"span_id": span.span_id, "messages": len(example.messages)},
    )
    return example


def sft_row(example: TrainingExample) -> dict[str, Any]:
    """The SFT row both Fireworks and Tinker read: messages and tools."""
    row: dict[str, Any] = {
        "messages": [_wire(message) for message in example.messages]
    }
    if example.tools:
        row["tools"] = example.tools
    return row


def dpo_pair(example: TrainingExample) -> dict[str, Any]:
    """The chosen/rejected pair, in the Fireworks cookbook's DPO shape.

    The prompt is every message before the first trainable one; ``chosen``
    ends with the example's reply and ``rejected`` with its rejected one.

    Raises:
        TrainingConversionError: the example has no ``rejected`` reply.
    """
    if example.rejected is None:
        raise TrainingConversionError(
            "a preference pair needs a rejected reply"
        )
    first = next(
        index
        for index, message in enumerate(example.messages)
        if message.trainable
    )
    prompt = [
        _wire(message, trainable=False) for message in example.messages[:first]
    ]
    chosen = [
        _wire(message, trainable=False) for message in example.messages[first:]
    ]
    rejected = [
        _wire(message, trainable=False) for message in example.rejected
    ]
    return {
        "chosen": {"messages": prompt + chosen},
        "rejected": {"messages": prompt + rejected},
    }


def preference_sides(
    row: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """A preference row's preferred and rejected side, each an SFT row.

    The preferred side is the row's own ``messages``. How ``rejected`` starts
    says what the rejected side is: an ``assistant`` message replaces the
    row's trailing ``trainable`` messages, so both sides share one history;
    a ``system`` or ``user`` message makes it a whole conversation of its
    own. A rejected message without ``trainable`` is untrained, except the
    last when none carries it, which is the rejected answer. Both sides keep
    the row's ``tools``.

    Raises:
        TrainingConversionError: the row has no ``rejected`` list of
            messages, ``rejected`` starts with another role, or the
            preferred side has no trainable message.
    """
    given_messages = row.get("messages")
    given_rejected = row.get("rejected")
    if not isinstance(given_messages, list) or not isinstance(
        given_rejected, list
    ):
        raise TrainingConversionError(
            "a preference row needs messages and a rejected list"
        )
    messages = [m for m in given_messages if isinstance(m, dict)]
    rejected = [m for m in given_rejected if isinstance(m, dict)]
    if len(messages) != len(given_messages):
        raise TrainingConversionError(
            "a preference row's messages must be a list of messages"
        )
    if not rejected or len(rejected) != len(given_rejected):
        raise TrainingConversionError(
            "a preference row's rejected must be a list of messages"
        )
    first = next(
        (index for index, m in enumerate(messages) if m.get("trainable")),
        None,
    )
    if first is None:
        raise TrainingConversionError(
            "a preference row's messages have no trainable answer"
        )
    opener = rejected[0].get("role")
    if opener == "assistant":
        history = [{**m, "trainable": False} for m in messages[:first]]
    elif opener in _CONVERSATION_OPENERS:
        history = []
    else:
        raise TrainingConversionError(
            "rejected must start with an assistant message, or with a "
            f"system or user one, not {opener!r}"
        )
    marked = any("trainable" in m for m in rejected)
    rejected_messages = [
        {
            **m,
            "trainable": bool(m.get("trainable"))
            if marked
            else index == len(rejected) - 1,
        }
        for index, m in enumerate(rejected)
    ]
    tools = {"tools": row["tools"]} if row.get("tools") else {}
    return (
        {"messages": messages, **tools},
        {"messages": history + rejected_messages, **tools},
    )


def _wire(
    message: TrainingMessage, *, trainable: bool = True
) -> dict[str, Any]:
    wire = message.model_dump(exclude_none=True)
    if not trainable:
        wire.pop("trainable", None)
    return wire


def _texts(message: InputMessage | OutputMessage) -> list[str]:
    texts = []
    for part in message.parts:
        if not isinstance(part, TextPart):
            raise TrainingConversionError(
                f"a {message.role} message holds a {part.type} part"
            )
        texts.append(part.content)
    return texts


def _messages(message: InputMessage | OutputMessage) -> list[TrainingMessage]:
    """One GenAI message as chat messages: tool responses become their own."""
    if message.role == "tool":
        return [_tool_result(part) for part in message.parts]
    parts: list[dict[str, str]] = []
    calls: list[dict[str, Any]] = []
    results: list[TrainingMessage] = []
    for part in message.parts:
        if isinstance(part, TextPart):
            parts.append({"type": "text", "text": part.content})
        elif isinstance(part, CompactionPart):
            parts.append({"type": "text", "text": part.content or ""})
        elif isinstance(part, ThinkingPart):
            if part.content:
                parts.append({"type": "thinking", "thinking": part.content})
        elif isinstance(part, ToolCallRequestPart):
            calls.append(_tool_call(part))
        elif isinstance(part, ToolCallResponsePart):
            results.append(_tool_result(part))
        else:
            raise TrainingConversionError(
                f"a {message.role} message holds a {part.type} part"
            )
    if calls and message.role != "assistant":
        raise TrainingConversionError(
            f"a {message.role} message holds a tool call"
        )
    own = (
        [
            TrainingMessage(
                role=message.role,
                content=_content(parts),
                tool_calls=calls or None,
            )
        ]
        if parts or calls
        else []
    )
    return own + results


def _content(parts: list[dict[str, str]]) -> str | list[dict[str, str]] | None:
    """Plain text when the message is only text, else its parts."""
    if not parts:
        return None
    if all(part["type"] == "text" for part in parts):
        return "".join(part["text"] for part in parts)
    return parts


def _tool_call(part: ToolCallRequestPart) -> dict[str, Any]:
    if not part.id:
        raise TrainingConversionError(f"tool call {part.name!r} has no id")
    arguments = (
        part.arguments
        if isinstance(part.arguments, str)
        else json.dumps(part.arguments if part.arguments is not None else {})
    )
    return {
        "id": part.id,
        "type": "function",
        "function": {"name": part.name, "arguments": arguments},
    }


def _tool_result(part: Any) -> TrainingMessage:
    if not isinstance(part, ToolCallResponsePart):
        raise TrainingConversionError(
            f"a tool message holds a {part.type} part"
        )
    if not part.id:
        raise TrainingConversionError("a tool response has no call id")
    content = (
        part.response
        if isinstance(part.response, str)
        else json.dumps(part.response)
    )
    return TrainingMessage(role="tool", tool_call_id=part.id, content=content)


def _tools(span: GenAiSpan) -> list[dict[str, Any]]:
    gen_ai = span.attributes.gen_ai
    definitions = (
        gen_ai.tool.definitions if gen_ai and gen_ai.tool else None
    ) or []
    tools = []
    for definition in definitions:
        function: dict[str, Any] = {"name": definition.name}
        if definition.description:
            function["description"] = definition.description
        if definition.parameters is not None:
            function["parameters"] = definition.parameters
        tools.append(
            {"type": definition.type or "function", "function": function}
        )
    return tools
