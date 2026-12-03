"""A GenAI span → a training example (:mod:`introspection_transform.training`).

Pure-unit tests of a conversion. Spans are built as the JSON a conversation
read returns, with the helpers the projection's tests use.
"""

from __future__ import annotations

from typing import Any

import pytest

from introspection_transform.genai_span import GenAiSpan
from introspection_transform.training import (
    TRAINING_FORMAT,
    TrainingConversionError,
    dpo_pair,
    preference_sides,
    sft_row,
    span_to_example,
)

from .test_atif import (
    ANSWER,
    FIRST_OUTPUT,
    FIRST_OUTPUT_AS_INPUT,
    USER,
    call,
    chat,
    result,
    text,
)

ROUTER_SYSTEM = "You are a prompt-routing classifier."
ROUTE = '{"complexity": 3, "math": true, "code": false, "reasoning": true, "route": "big model"}'
WRONG = '{"complexity": 1, "math": false, "code": false, "reasoning": false, "route": "small model"}'


def with_extras(span: GenAiSpan, **attributes: Any) -> GenAiSpan:
    """``span`` with more of the JSON a read returns."""
    payload = span.model_dump(mode="json", by_alias=True, exclude_none=True)
    for key, value in attributes.items():
        if key == "annotation":
            payload["annotation"] = value
        else:
            payload["attributes"]["gen_ai"][key] = value
    return GenAiSpan.model_validate(payload)


def router_span() -> GenAiSpan:
    return chat(
        1,
        [text("user", "Prove that sqrt(2) is irrational")],
        [text("assistant", ROUTE)],
        system=ROUTER_SYSTEM,
    )


def test_a_one_turn_span_is_a_system_prompt_reply_example() -> None:
    example = span_to_example(router_span())

    assert sft_row(example) == {
        "messages": [
            {"role": "system", "content": ROUTER_SYSTEM, "trainable": False},
            {
                "role": "user",
                "content": "Prove that sqrt(2) is irrational",
                "trainable": False,
            },
            {"role": "assistant", "content": ROUTE, "trainable": True},
        ]
    }
    assert example.metadata.model_dump() == {
        "format": TRAINING_FORMAT,
        "source": {
            "conversation_id": "conv-1",
            "trace_id": "t1",
            "span_id": "chat-1",
        },
        "labels": [],
        "model": "claude-opus-5-5",
    }
    assert example.rejected is None


def test_history_with_tool_calls_and_results_becomes_chat_messages() -> None:
    span = chat(
        3,
        [USER, FIRST_OUTPUT_AS_INPUT, result("c1", "hello")],
        [ANSWER],
        system="Be brief.",
    )

    assert sft_row(span_to_example(span))["messages"] == [
        {"role": "system", "content": "Be brief.", "trainable": False},
        {"role": "user", "content": "Read the file", "trainable": False},
        {
            "role": "assistant",
            "content": "Reading.",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "read",
                        "arguments": '{"path": "a.txt"}',
                    },
                }
            ],
            "trainable": False,
        },
        {
            "role": "tool",
            "content": "hello",
            "tool_call_id": "c1",
            "trainable": False,
        },
        {"role": "assistant", "content": "It says hello.", "trainable": True},
    ]


def test_a_reply_with_thinking_and_a_call_keeps_both() -> None:
    span = chat(1, [USER], [FIRST_OUTPUT])

    assert sft_row(span_to_example(span))["messages"][-1] == {
        "role": "assistant",
        "content": [
            {"type": "thinking", "thinking": "I should read it."},
            {"type": "text", "text": "Reading."},
        ],
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "read", "arguments": '{"path": "a.txt"}'},
            }
        ],
        "trainable": True,
    }


def test_a_target_reply_and_a_rejected_one_make_a_preference_pair() -> None:
    example = span_to_example(
        router_span(), reply=ROUTE, rejected=WRONG, labels=["router-wrong"]
    )

    assert example.metadata.labels == ["router-wrong"]
    assert dpo_pair(example) == {
        "chosen": {
            "messages": [
                {"role": "system", "content": ROUTER_SYSTEM},
                {
                    "role": "user",
                    "content": "Prove that sqrt(2) is irrational",
                },
                {"role": "assistant", "content": ROUTE},
            ]
        },
        "rejected": {
            "messages": [
                {"role": "system", "content": ROUTER_SYSTEM},
                {
                    "role": "user",
                    "content": "Prove that sqrt(2) is irrational",
                },
                {"role": "assistant", "content": WRONG},
            ]
        },
    }


def test_a_target_reply_replaces_the_span_s_own() -> None:
    span = chat(1, [USER], [FIRST_OUTPUT])

    assert sft_row(span_to_example(span, reply="Done."))["messages"][-1] == {
        "role": "assistant",
        "content": "Done.",
        "trainable": True,
    }


def test_labels_default_to_the_span_s_annotation() -> None:
    span = with_extras(
        router_span(),
        annotation={
            "trace_id": "t1",
            "span_id": "chat-1",
            "labels": ["router-correct", "complexity-3"],
            "assignee_member_ids": [],
            "reviewer_member_ids": [],
            "comment_count": 0,
            "updated_at": "2026-10-09T10:00:05Z",
            "updated_by_member_id": "019d8186-fa1a-712d-ada8-870bcdbde1c4",
        },
    )

    assert span_to_example(span).metadata.labels == [
        "router-correct",
        "complexity-3",
    ]
    assert span_to_example(span, labels=["mine"]).metadata.labels == ["mine"]


def test_system_input_messages_join_the_system_instructions() -> None:
    span = chat(
        1,
        [text("system", "Answer in JSON."), USER],
        [ANSWER],
        system="Be brief.",
    )

    assert sft_row(span_to_example(span))["messages"][0] == {
        "role": "system",
        "content": "Be brief.\n\nAnswer in JSON.",
        "trainable": False,
    }


def test_a_span_without_system_instructions_has_no_system_message() -> None:
    assert (
        sft_row(span_to_example(chat(1, [USER], [ANSWER])))["messages"][0][
            "role"
        ]
        == "user"
    )


def test_tool_definitions_become_openai_functions() -> None:
    span = with_extras(
        router_span(),
        tool={
            "definitions": [
                {
                    "type": "function",
                    "name": "read",
                    "description": "Read a file",
                    "parameters": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                    },
                },
                {"name": "now"},
            ]
        },
    )

    assert sft_row(span_to_example(span))["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "read",
                "description": "Read a file",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                },
            },
        },
        {"type": "function", "function": {"name": "now"}},
    ]


def test_compaction_is_the_summary_the_model_saw_and_empty_thinking_is_dropped() -> (
    None
):
    span = chat(
        1,
        [
            {
                "role": "user",
                "parts": [
                    {"type": "compaction", "content": "Earlier: read a.txt."}
                ],
            }
        ],
        [
            {
                "role": "assistant",
                "parts": [
                    {"type": "thinking"},
                    {"type": "text", "content": "Done."},
                ],
            }
        ],
    )

    assert sft_row(span_to_example(span))["messages"] == [
        {
            "role": "user",
            "content": "Earlier: read a.txt.",
            "trainable": False,
        },
        {"role": "assistant", "content": "Done.", "trainable": True},
    ]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [('{"path": "a.txt"}', '{"path": "a.txt"}'), (None, "{}")],
)
def test_tool_call_arguments_are_one_json_string(
    arguments: Any, expected: str
) -> None:
    span = chat(
        1, [USER], [{"role": "assistant", "parts": [call("c1", arguments)]}]
    )

    reply = sft_row(span_to_example(span))["messages"][-1]
    assert reply["tool_calls"][0]["function"]["arguments"] == expected
    assert "content" not in reply


def test_a_structured_tool_response_is_json_text() -> None:
    span = chat(
        1, [USER, FIRST_OUTPUT_AS_INPUT, result("c1", {"lines": 2})], [ANSWER]
    )

    assert (
        sft_row(span_to_example(span))["messages"][2]["content"]
        == '{"lines": 2}'
    )


def test_a_tool_response_inside_a_user_message_is_its_own_tool_message() -> (
    None
):
    span = chat(
        1,
        [
            FIRST_OUTPUT_AS_INPUT,
            {
                "role": "user",
                "parts": [
                    {
                        "type": "tool_call_response",
                        "id": "c1",
                        "response": "hello",
                    },
                    {"type": "text", "content": "Summarize it."},
                ],
            },
        ],
        [ANSWER],
    )

    assert [m["role"] for m in sft_row(span_to_example(span))["messages"]] == [
        "assistant",
        "user",
        "tool",
        "assistant",
    ]


@pytest.mark.parametrize(
    ("inputs", "outputs", "error"),
    [
        ([USER], [], "has no output"),
        (
            [
                {
                    "role": "user",
                    "parts": [
                        {"type": "url", "url": "https://example.com/a.png"}
                    ],
                }
            ],
            [ANSWER],
            "url part",
        ),
        ([USER], [{"role": "assistant", "parts": [call(None)]}], "has no id"),
        (
            [{"role": "user", "parts": [call("c1")]}],
            [ANSWER],
            "user message holds a tool call",
        ),
        (
            [{"role": "tool", "parts": [{"type": "text", "content": "x"}]}],
            [ANSWER],
            "tool message holds a text part",
        ),
        (
            [
                {
                    "role": "tool",
                    "parts": [{"type": "tool_call_response", "response": "x"}],
                }
            ],
            [ANSWER],
            "no call id",
        ),
        (
            [{"role": "system", "parts": [call("c1")]}],
            [ANSWER],
            "system message holds a tool_call part",
        ),
    ],
)
def test_what_an_example_cannot_carry_raises(
    inputs: list[dict[str, Any]], outputs: list[dict[str, Any]], error: str
) -> None:
    with pytest.raises(TrainingConversionError, match=error):
        span_to_example(chat(1, inputs, outputs))


def test_a_preference_pair_needs_a_rejected_reply() -> None:
    with pytest.raises(
        TrainingConversionError, match="needs a rejected reply"
    ):
        dpo_pair(span_to_example(router_span()))


SYSTEM = {"role": "system", "content": "s", "trainable": False}
ASK = {"role": "user", "content": "q", "trainable": False}
SEARCH = {
    "role": "assistant",
    "content": None,
    "trainable": False,
    "tool_calls": [
        {
            "id": "c1",
            "type": "function",
            "function": {"name": "search", "arguments": "{}"},
        }
    ],
}
FOUND = {
    "role": "tool",
    "tool_call_id": "c1",
    "content": "r",
    "trainable": False,
}
GOOD = {"role": "assistant", "content": "good", "trainable": True}
TOOLS = [{"type": "function", "function": {"name": "search"}}]


def test_a_rejected_answer_shares_the_history() -> None:
    row = {
        "messages": [SYSTEM, ASK, SEARCH, FOUND, GOOD],
        "rejected": [{"role": "assistant", "content": "bad"}],
        "tools": TOOLS,
        "metadata": {"labels": ["x"]},
    }
    chosen, rejected = preference_sides(row)
    assert chosen == {
        "messages": [SYSTEM, ASK, SEARCH, FOUND, GOOD],
        "tools": TOOLS,
    }
    assert rejected == {
        "messages": [
            SYSTEM,
            ASK,
            SEARCH,
            FOUND,
            {"role": "assistant", "content": "bad", "trainable": True},
        ],
        "tools": TOOLS,
    }


def test_a_rejected_conversation_keeps_its_own_run() -> None:
    other = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "bad"},
    ]
    chosen, rejected = preference_sides(
        {"messages": [SYSTEM, ASK, SEARCH, FOUND, GOOD], "rejected": other}
    )
    assert chosen == {"messages": [SYSTEM, ASK, SEARCH, FOUND, GOOD]}
    assert [m["trainable"] for m in rejected["messages"]] == [
        False,
        False,
        True,
    ]
    assert [m["content"] for m in rejected["messages"]] == ["s", "q", "bad"]


def test_trainable_marked_on_rejected_is_kept() -> None:
    other = [
        {"role": "user", "content": "q", "trainable": False},
        {"role": "assistant", "content": "step", "trainable": True},
        {"role": "assistant", "content": "bad", "trainable": True},
    ]
    _, rejected = preference_sides(
        {"messages": [ASK, GOOD], "rejected": other}
    )
    assert [m["trainable"] for m in rejected["messages"]] == [
        False,
        True,
        True,
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"messages": [ASK, GOOD]}, "needs messages and a rejected list"),
        ({"rejected": [GOOD]}, "needs messages and a rejected list"),
        (
            {"messages": [ASK, GOOD], "rejected": []},
            "must be a list of messages",
        ),
        (
            {"messages": [ASK, GOOD], "rejected": ["bad"]},
            "must be a list of messages",
        ),
        (
            {"messages": [ASK, "good"], "rejected": [GOOD]},
            "messages must be a list of messages",
        ),
        (
            {
                "messages": [ASK],
                "rejected": [{"role": "assistant", "content": "b"}],
            },
            "no trainable answer",
        ),
        (
            {"messages": [ASK, GOOD], "rejected": [FOUND]},
            "not 'tool'",
        ),
    ],
)
def test_a_row_that_is_not_a_pair_is_refused(row, message) -> None:
    with pytest.raises(TrainingConversionError, match=message):
        preference_sides(row)
