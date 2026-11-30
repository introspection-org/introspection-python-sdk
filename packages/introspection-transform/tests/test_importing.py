"""A training row → the chat span it came from (:mod:`introspection_transform.importing`).

Each test reads the span back the way a conversation export returns it, so a row survives the
round trip through :func:`span_to_example`.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from introspection_transform import (
    GenAiSpan,
    ImportedChat,
    TrainingConversionError,
    example_to_chat,
    sft_row,
)
from introspection_transform.training import span_to_example

SYSTEM = "You are a prompt-routing classifier."
ROUTE = '{"complexity": 1, "math": false, "code": false, "reasoning": false, "route": "small model"}'


def as_exported(chat: ImportedChat) -> GenAiSpan:
    """The span ``chat`` describes, nested and parsed as an export returns it."""
    nested: dict[str, Any] = {}
    for key, value in chat.attributes.items():
        node = nested
        *path, leaf = key.split(".")
        for part in path:
            node = node.setdefault(part, {})
        node[leaf] = json.loads(value) if value[:1] in "[{" else value
    return GenAiSpan.model_validate(
        {
            "trace_id": "0" * 32,
            "span_id": "1" * 16,
            "name": "chat",
            "start_time": "2026-11-30T00:00:00Z",
            "attributes": nested,
        }
    )


def round_trip(row: dict[str, Any]) -> dict[str, Any]:
    return sft_row(span_to_example(as_exported(example_to_chat(row))))


def test_a_router_row_is_a_chat_with_its_labels_and_comment() -> None:
    row = {
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Write a haiku about autumn leaves."},
            {"role": "assistant", "content": ROUTE},
        ],
        "metadata": {
            "labels": ["router-correct", "complexity-1"],
            "comment": " seeded ",
            "model": "gpt-5.4-mini",
        },
    }

    chat = example_to_chat(row, labels=["router-seed", "complexity-1"])

    assert chat.labels == ["router-correct", "complexity-1", "router-seed"]
    assert chat.comment == "seeded"
    assert chat.model == "gpt-5.4-mini"
    assert chat.attributes["gen_ai.operation.name"] == "chat"
    assert json.loads(chat.attributes["gen_ai.system_instructions"]) == [
        {"type": "text", "content": SYSTEM}
    ]
    assert json.loads(chat.attributes["gen_ai.output.messages"]) == [
        {
            "role": "assistant",
            "parts": [{"type": "text", "content": ROUTE}],
            "finish_reason": "stop",
        }
    ]
    assert round_trip(row) == {
        "messages": [
            {"role": "system", "content": SYSTEM, "trainable": False},
            {
                "role": "user",
                "content": "Write a haiku about autumn leaves.",
                "trainable": False,
            },
            {"role": "assistant", "content": ROUTE, "trainable": True},
        ]
    }


def test_tool_calls_results_thinking_and_tools_survive_the_round_trip() -> (
    None
):
    tools = [
        {
            "type": "function",
            "function": {
                "name": "search",
                "description": "Find",
                "parameters": {"type": "object"},
            },
        }
    ]
    row = {
        "messages": [
            {"role": "user", "content": "Find the docs", "trainable": False},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {
                            "name": "search",
                            "arguments": '{"q": "docs"}',
                        },
                    }
                ],
                "trainable": False,
            },
            {
                "role": "tool",
                "tool_call_id": "c1",
                "content": "found",
                "trainable": False,
            },
            {
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "It found them."},
                    {"type": "text", "text": "Here."},
                ],
                "trainable": True,
            },
        ],
        "tools": tools,
    }

    assert round_trip(row) == {
        **row,
        "messages": [
            {k: v for k, v in m.items() if v is not None}
            for m in row["messages"]
        ],
    }


def test_a_row_with_no_trainable_flags_imports_its_last_assistant_reply() -> (
    None
):
    row = {
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello"},
        ]
    }

    chat = example_to_chat(row)

    assert chat.labels == []
    assert json.loads(chat.attributes["gen_ai.input.messages"]) == [
        {"role": "user", "parts": [{"type": "text", "content": "Hi"}]}
    ]
    assert "gen_ai.system_instructions" not in chat.attributes


def test_a_rejected_reply_is_kept_beside_the_chat() -> None:
    row = {
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello"},
        ],
        "rejected": [{"role": "assistant", "content": "Go away"}],
    }

    assert json.loads(example_to_chat(row).rejected or "") == [
        {
            "role": "assistant",
            "parts": [{"type": "text", "content": "Go away"}],
        }
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({}, "non-empty messages"),
        (
            {"messages": [{"role": "user", "content": "Hi"}]},
            "needs an assistant reply",
        ),
        (
            {
                "messages": [
                    {"role": "assistant", "content": "A"},
                    {"role": "user", "content": "B"},
                ]
            },
            "must be its last message",
        ),
        (
            {
                "messages": [
                    {"role": "user", "content": "A", "trainable": True},
                    {"role": "assistant", "content": "B"},
                ]
            },
            "must be an assistant message",
        ),
        (
            {
                "messages": [
                    {"role": "assistant", "content": "A", "trainable": True},
                    {"role": "assistant", "content": "B", "trainable": True},
                ]
            },
            "one trainable reply",
        ),
        (
            {
                "messages": [
                    {"role": "user", "content": [{"type": "image_url"}]},
                    {"role": "assistant", "content": "B"},
                ]
            },
            "image_url part",
        ),
        ({"messages": [{"role": "assistant", "content": ""}]}, "is empty"),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "metadata": {"labels": ["x" * 129]},
            },
            "over 128 characters",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "metadata": {"labels": [str(i) for i in range(65)]},
            },
            "at most 64 labels",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "metadata": {"comment": 3},
            },
            "comment must be text",
        ),
        (
            {
                "messages": [
                    {"role": "tool", "content": "r"},
                    {"role": "assistant", "content": "B"},
                ]
            },
            "needs its tool_call_id",
        ),
        (
            {
                "messages": [
                    {"role": "assistant", "content": "B", "tool_calls": [1]}
                ]
            },
            "tool call needs its id",
        ),
        (
            {
                "messages": [
                    {
                        "role": "assistant",
                        "content": "B",
                        "tool_calls": {"id": "c"},
                    }
                ]
            },
            "tool_calls must be a list",
        ),
        (
            {
                "messages": [
                    {
                        "role": "assistant",
                        "content": "B",
                        "tool_calls": [{"id": "c", "function": "f"}],
                    }
                ]
            },
            "tool call needs its id",
        ),
        (
            {
                "messages": [
                    {
                        "role": "assistant",
                        "content": [{"type": "text", "text": 3}],
                    }
                ]
            },
            "text part must be text",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "tools": {"a": 1},
            },
            "tools must be a list",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "tools": [3],
            },
            "a tool needs a function",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "rejected": "no",
            },
            "rejected must be a list",
        ),
        (
            {
                "messages": [{"role": "assistant", "content": "B"}],
                "metadata": {"labels": "x"},
            },
            "labels must be a list",
        ),
        (
            {
                "messages": [
                    {"role": "tool", "tool_call_id": 5, "content": "r"},
                    {"role": "assistant", "content": "B"},
                ]
            },
            "needs its tool_call_id",
        ),
    ],
)
def test_a_row_a_chat_cannot_carry_is_refused(
    row: dict[str, Any], message: str
) -> None:
    with pytest.raises(TrainingConversionError, match=message):
        example_to_chat(row)
