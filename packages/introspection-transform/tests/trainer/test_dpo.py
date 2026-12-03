"""DPO (:mod:`introspection_transform.trainer.dpo`), over a fake adapter whose policy learns."""

from __future__ import annotations

import math

import pytest

from introspection_transform.trainer import (
    StepReport,
    dpo_pair_loss,
    render_example,
    render_pair,
    train_dpo,
)
from introspection_transform.training import TrainingConversionError

from .fakes import (
    TRAINING_ID,
    FakePreferenceAdapter,
    FakeTokenizer,
    pair,
    row,
)

PAIRS = [pair("q0", "good0", "bad0"), pair("q1", "good1", "bad1")]


def run(adapter: FakePreferenceAdapter, rows=PAIRS, **settings):
    return train_dpo(
        rows,
        adapter,
        FakeTokenizer(),
        base_model="Qwen/Qwen3-8B",
        training_id=TRAINING_ID,
        **settings,
    )


def test_a_run_reads_the_reference_then_steps_saves_and_closes() -> None:
    adapter = FakePreferenceAdapter()
    outcome = run(adapter, batch_size=2, max_steps=2, lora_rank=4)
    assert adapter.calls == [
        ("open", "Qwen/Qwen3-8B", 4, TRAINING_ID),
        ("logprobs", 4),
        ("logprobs", 4),
        ("step", 4, 1e-5),
        ("logprobs", 4),
        ("step", 4, 1e-5),
        ("save", "final"),
        ("close", True),
    ]
    assert outcome.path == "fake://sampler/final"
    assert outcome.steps == 2
    assert outcome.train_examples == 2


def test_each_step_weights_the_preferred_answer_up_and_the_rejected_down() -> (
    None
):
    adapter = FakePreferenceAdapter()
    run(adapter, batch_size=2, max_steps=1, beta=0.2)
    weighted = adapter.batches[0]
    # At the first step the policy is the base: every margin is 0, σ(0) is a
    # half, and the batch's two pairs share the gradient.
    expected = 0.2 * 0.5 / 2
    for chosen, rejected in zip(weighted[0::2], weighted[1::2], strict=True):
        assert [w for w in chosen.weights if w] == pytest.approx(
            [expected] * sum(1 for w in chosen.weights if w)
        )
        assert [w for w in rejected.weights if w] == pytest.approx(
            [-expected] * sum(1 for w in rejected.weights if w)
        )


def test_the_policy_learns_to_prefer_the_chosen_answers() -> None:
    adapter = FakePreferenceAdapter()
    outcome = run(adapter, batch_size=2, max_steps=3)
    first, second, _ = outcome.metrics
    assert first["loss"] == pytest.approx(math.log(2))
    assert first["pref_accuracy"] == 0.0
    assert first["margin"] == 0.0
    assert second["pref_accuracy"] == 1.0
    assert second["margin"] > 0
    assert second["loss"] < math.log(2)
    assert second["chosen_logp"] > first["chosen_logp"]
    assert second["rejected_logp"] < first["rejected_logp"]


def test_held_out_pairs_are_scored_every_eval_every_and_after_the_last() -> (
    None
):
    adapter = FakePreferenceAdapter()
    reports: list[StepReport] = []
    held = [pair("h", "good", "bad")]
    outcome = run(
        adapter,
        batch_size=1,
        max_steps=3,
        eval_rows=held,
        eval_every=2,
        on_step=reports.append,
    )
    assert [point.step for point in outcome.eval_losses] == [2, 3]
    assert outcome.eval_examples == 1
    assert set(outcome.eval_losses[0].metrics) == {"pref_accuracy", "margin"}
    assert [r.eval_loss is not None for r in reports] == [False, True, True]
    assert reports[0].eval_metrics == {}
    assert reports[1].eval_metrics == outcome.eval_losses[0].metrics
    first = reports[0]
    assert first.examples == 1
    assert first.metrics == outcome.metrics[0]
    assert first.trained_tokens > 0
    assert first.refs.session == "fake-session"


def test_a_pair_in_two_conversations_renders_each_side_on_its_own() -> None:
    tokenizer = FakeTokenizer()
    own_run = {
        **row("q", "good"),
        "rejected": [
            {"role": "user", "content": "q"},
            {"role": "assistant", "content": "look"},
            {"role": "user", "content": "more"},
            {"role": "assistant", "content": "bad"},
        ],
    }
    rendered = render_pair(own_run, tokenizer)
    assert rendered.chosen == render_example(row("q", "good"), tokenizer)
    bad = render_example(
        {
            "messages": [
                {"role": "user", "content": "q", "trainable": False},
                {"role": "assistant", "content": "look", "trainable": False},
                {"role": "user", "content": "more", "trainable": False},
                {"role": "assistant", "content": "bad", "trainable": True},
            ]
        },
        tokenizer,
    )
    assert rendered.rejected == bad


def test_beta_must_be_positive() -> None:
    adapter = FakePreferenceAdapter()
    with pytest.raises(ValueError, match="beta"):
        run(adapter, beta=0.0)
    assert adapter.calls == []


def test_a_row_that_is_not_a_pair_opens_nothing() -> None:
    adapter = FakePreferenceAdapter()
    with pytest.raises(TrainingConversionError):
        run(adapter, rows=[row("q", "a")])
    assert adapter.calls == []


def test_a_failed_step_closes_the_session_as_failed() -> None:
    adapter = FakePreferenceAdapter(fail_at_step=1)
    with pytest.raises(RuntimeError, match="failed the step"):
        run(adapter, batch_size=2)
    assert adapter.calls[-1] == ("close", False)


@pytest.mark.parametrize(
    ("setting", "message"),
    [
        ({"wrong_count": True}, "a log-prob list per side"),
        ({"wrong_length": True}, "do not match its target tokens"),
    ],
)
def test_logprobs_that_do_not_fit_the_sides_fail_the_run(
    setting, message
) -> None:
    adapter = FakePreferenceAdapter(**setting)
    with pytest.raises(ValueError, match=message):
        run(adapter)
    assert adapter.calls[-1] == ("close", False)


@pytest.mark.parametrize("margin", [-30.0, -1.0, 0.0, 1.0, 30.0])
def test_the_pair_loss_is_softplus_of_minus_the_margin(margin: float) -> None:
    loss, push = dpo_pair_loss(margin)
    assert loss == pytest.approx(math.log1p(math.exp(-margin)))
    assert push == pytest.approx(1.0 / (1.0 + math.exp(margin)))
