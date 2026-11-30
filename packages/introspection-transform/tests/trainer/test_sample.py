"""Sampling a model on SFT rows (:mod:`introspection_transform.trainer.sample`).

The adapter fake implements our own ``SamplingAdapter`` protocol and returns
the token ids it was told to.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from introspection_transform.trainer import (
    prompt_tokens,
    reply_text,
    sample,
)

from .fakes import END, ROLES, TRAINING_ID, FakeTokenizer, Future, row


def tokens(text: str) -> list[int]:
    return [ord(char) for char in text]


@dataclass
class FakeSampler:
    replies: list[list[int]]
    fail: bool = False
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any,
    ) -> str:
        assert hasattr(tokenizer, "apply_chat_template")
        self.calls.append(("open", base_model, model, rank, training_id))
        return "sampler"

    def sample(
        self,
        sampler: str,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Any,
    ) -> Future:
        self.calls.append(("sample", prompt, max_tokens, list(stop_tokens)))
        if self.fail:
            raise RuntimeError("the provider failed the sample")
        return Future(self.replies[len(self.calls) - 2])

    def close_sampler(self, sampler: str) -> None:
        self.calls.append(("close",))


def test_each_row_is_sampled_on_its_prompt_and_scored_text_comes_back() -> (
    None
):
    rows = [row("hi", "ok"), row("yo", "no")]
    adapter = FakeSampler([[*tokens("ok"), END, 55], tokens("n")])
    predictions = sample(
        rows,
        adapter,
        FakeTokenizer(),
        base_model="base",
        model="trained",
        training_id=TRAINING_ID,
        stop_tokens=[END],
        max_tokens=64,
    )
    hi = [ROLES["user"], *tokens("hi"), END, ROLES["assistant"]]
    assert adapter.calls[0] == ("open", "base", "trained", 8, TRAINING_ID)
    assert adapter.calls[1] == ("sample", hi, 64, [END])
    assert adapter.calls[-1] == ("close",)
    first, second = predictions
    assert (first.text, first.clean, first.reference) == ("ok", True, "ok")
    assert (second.text, second.clean, second.reference) == ("n", False, "no")


def test_reasoning_is_dropped_from_the_reply() -> None:
    tokenizer = FakeTokenizer()
    assert reply_text(tokens("<think>hm</think> {}"), tokenizer, [END]) == (
        "{}",
        False,
    )
    # A prompt that opens the reasoning block leaves only its close in the reply.
    assert reply_text([*tokens("hm</think>{}"), END], tokenizer, [END]) == (
        "{}",
        True,
    )


def test_a_row_without_a_trainable_message_is_all_prompt() -> None:
    plain = {"messages": [{"role": "user", "content": "hi"}]}
    assert prompt_tokens(plain, FakeTokenizer()) == [
        ROLES["user"],
        *tokens("hi"),
        END,
        ROLES["assistant"],
    ]
    adapter = FakeSampler([[*tokens("ok"), END]])
    (prediction,) = sample(
        [plain], adapter, FakeTokenizer(), base_model="base", stop_tokens=[END]
    )
    assert prediction.reference is None
    assert adapter.calls[0] == ("open", "base", None, 8, "")


def test_parse_replaces_the_default_reading() -> None:
    adapter = FakeSampler([tokens("raw")])
    (prediction,) = sample(
        [row("hi", "ok")],
        adapter,
        FakeTokenizer(),
        base_model="base",
        stop_tokens=[END],
        parse=lambda ids: (f"{len(ids)} tokens", True),
    )
    assert (prediction.text, prediction.clean) == ("3 tokens", True)


def test_the_sampler_is_closed_when_sampling_fails() -> None:
    adapter = FakeSampler([], fail=True)
    with pytest.raises(RuntimeError, match="failed the sample"):
        sample(
            [row("hi", "ok")],
            adapter,
            FakeTokenizer(),
            base_model="base",
            stop_tokens=[END],
        )
    assert adapter.calls[-1] == ("close",)


def test_the_text_is_what_follows_the_last_special_token() -> None:
    # Muse Glimmer: " to=user<|message|>{...}<|eot|>"; 5 stands in for <|message|>.
    reply = [*tokens(" to=user"), 5, *tokens('{"a": 1}'), END]
    assert reply_text(reply, FakeTokenizer(), [END]) == ('{"a": 1}', True)
    # Inkling: "<|message_model|><|content_text|>{...}<|end_message|><|stop|>".
    closed = [6, 7, *tokens('{"a": 1}'), 8, END]
    assert reply_text(closed, FakeTokenizer(), [END]) == ('{"a": 1}', True)
    # A tokenizer that names no special tokens keeps the whole reply.
    plain = type("Plain", (FakeTokenizer,), {"all_special_ids": None})()
    assert reply_text(tokens("ok"), plain, [END]) == ("ok", False)
