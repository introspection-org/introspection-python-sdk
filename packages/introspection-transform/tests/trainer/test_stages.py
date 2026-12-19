from __future__ import annotations

from typing import Any

import pytest

from introspection_transform.trainer import Stage, StepReport, train_stages

from .fakes import (
    END,
    TRAINING_ID,
    FakePreferenceAdapter,
    FakeTokenizer,
    pair,
    row,
)


class FakeBaseSampler:
    """Answers each prompt with the next reply, as the base model would."""

    def __init__(self, replies: list[str]) -> None:
        self.replies = iter(replies)
        self.calls: list[tuple[Any, ...]] = []

    def open_sampler(self, base_model, model, rank, training_id, tokenizer):
        self.calls.append(("open", model))
        return "sampler"

    def sample(self, sampler, prompt, max_tokens, stop_tokens):
        reply = next(self.replies)
        tokens = [ord(char) for char in reply] + (
            [END] if reply != "..." else []
        )
        return type(
            "Future", (), {"result": lambda self, timeout=None: tokens}
        )()

    def close_sampler(self, sampler):
        self.calls.append(("close",))


def run(adapter, rows, stages, **settings):
    return train_stages(
        rows,
        adapter,
        FakeTokenizer(),
        stages,
        base_model="base",
        training_id=TRAINING_ID,
        stop_tokens=[END],
        **settings,
    )


def test_stages_share_one_session_each_on_its_own_rows() -> None:
    adapter = FakePreferenceAdapter()
    steps: list[StepReport] = []

    result = run(
        adapter,
        [row("a", "x"), pair("b", "good", "bad"), row("c", "y")],
        [
            Stage(method="sft", max_steps=2, batch_size=1),
            Stage(method="dpo", max_steps=1, batch_size=1, beta=0.2),
        ],
        on_step=steps.append,
        eval_rows=[row("d", "z"), pair("e", "yes", "no")],
    )

    names = [call[0] for call in adapter.calls]
    assert names.count("open") == 1 and adapter.calls[-1] == ("close", True)
    assert [call for call in adapter.calls if call[0] == "save"] == [
        ("save", "stage-1"),
        ("save", "final"),
    ]
    assert [call for call in adapter.calls if call[0] == "step"] == [
        ("step", 1, 1e-4),
        ("step", 1, 1e-4),
        ("step", 2, 1e-5),
    ]
    assert [step.step for step in steps] == [1, 2, 3]
    assert [point.step for point in result.eval_losses] == [2, 3]
    assert [
        (stage.method, stage.steps, stage.path) for stage in result.stages
    ] == [
        ("sft", 2, "fake://sampler/stage-1"),
        ("dpo", 1, "fake://sampler/final"),
    ]
    assert (result.steps, result.path, result.train_examples) == (
        3,
        "fake://sampler/final",
        3,
    )


def test_a_failing_stage_closes_the_session_as_failed_once() -> None:
    adapter = FakePreferenceAdapter()

    with pytest.raises(ValueError, match="stage 2 \\(dpo\\) has no rows"):
        run(
            adapter,
            [row("a", "x")],
            [Stage(method="sft", max_steps=1), Stage(method="dpo")],
        )

    assert [call for call in adapter.calls if call[0] == "close"] == [
        ("close", False)
    ]


def test_a_dpo_stage_on_base_replies_pairs_each_row_against_the_base_models() -> (
    None
):
    adapter = FakePreferenceAdapter()
    sampler = FakeBaseSampler(["Dear valued customer", "x", "..."])

    result = run(
        adapter,
        [row("a", "i fix bikes"), row("b", "x"), row("c", "y")],
        [
            Stage(method="sft", max_steps=1),
            Stage(method="dpo", max_steps=1, rejected="base"),
        ],
        sampler=sampler,
    )

    # One base sampler, before training; the echo and the unfinished reply are dropped.
    assert sampler.calls == [("open", None), ("close",)]
    assert result.base_pairs == 1
    assert [call for call in adapter.calls if call[0] == "step"][-1] == (
        "step",
        2,
        1e-5,
    )


def test_base_replies_need_a_sampler_and_only_dpo_takes_them() -> None:
    with pytest.raises(ValueError, match="sampler"):
        run(
            FakePreferenceAdapter(),
            [row("a", "x")],
            [Stage(method="dpo", rejected="base")],
        )
    with pytest.raises(ValueError, match="dpo only"):
        Stage(method="sft", rejected="base")
    with pytest.raises(ValueError, match="at least one stage"):
        run(FakePreferenceAdapter(), [row("a", "x")], [])


def test_a_dpo_stage_on_policy_replies_samples_the_stage_befores_weights() -> (
    None
):
    adapter = FakePreferenceAdapter()
    sampler = FakeBaseSampler(["...", "x"])

    result = run(
        adapter,
        [row("a", "i fix bikes"), row("b", "x")],
        [
            Stage(method="sft", max_steps=1),
            Stage(method="dpo", max_steps=1, rejected="policy"),
        ],
        sampler=sampler,
    )

    # The SFT stage's saved weights answer, as the DPO stage starts; a reply
    # that runs on is kept, since it is the failure the pair teaches.
    assert sampler.calls == [("open", result.stages[0].path), ("close",)]
    assert (result.policy_pairs, result.base_pairs) == (1, 0)
