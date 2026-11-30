"""The training loop (:mod:`introspection_transform.trainer.loop`), over a fake adapter."""

from __future__ import annotations

import pytest

from introspection_transform.trainer import (
    ProviderRefs,
    RenderedExample,
    RenderError,
    StepReport,
    render_example,
    train,
)
from introspection_transform.training import (
    TrainingExample,
    TrainingMessage,
    TrainingMetadata,
    TrainingSource,
    sft_row,
)

from .fakes import TRAINING_ID, FakeAdapter, FakeTokenizer, row

ROWS = [row(f"q{index}", f"a{index}") for index in range(5)]


def run(adapter: FakeAdapter, rows=ROWS, **settings):
    return train(
        rows,
        adapter,
        FakeTokenizer(),
        base_model="Qwen/Qwen3-8B",
        training_id=TRAINING_ID,
        **settings,
    )


def test_a_run_opens_steps_saves_and_closes() -> None:
    adapter = FakeAdapter()
    outcome = run(adapter, batch_size=2, epochs=2, lora_rank=16)
    assert adapter.calls == [
        ("open", "Qwen/Qwen3-8B", 16, TRAINING_ID),
        *[("step", n, 1e-4) for n in (2, 2, 1, 2, 2, 1)],
        ("save", "final"),
        ("close", True),
    ]
    assert outcome.path == "fake://sampler/final"
    assert outcome.steps == 6
    assert outcome.metrics[0] == {"loss:sum": 1.0}
    first_epoch = [
        ex.tokens[2] for batch in adapter.batches[:3] for ex in batch
    ]
    assert sorted(first_epoch) == [ord(str(n)) for n in range(5)]


def test_the_seed_fixes_the_order() -> None:
    rows = [row(chr(65 + index), "a") for index in range(8)]
    orders = []
    for seed in (0, 0, 1):
        adapter = FakeAdapter()
        run(adapter, rows, batch_size=8, seed=seed)
        orders.append([ex.tokens[1] for ex in adapter.batches[0]])
    assert orders[0] == orders[1] != orders[2]


def test_a_failed_step_closes_the_session_as_failed_and_reraises() -> None:
    adapter = FakeAdapter(fail_at_step=2)
    with pytest.raises(RuntimeError, match="failed the step"):
        run(adapter, batch_size=1)
    assert adapter.calls[-1] == ("close", False)
    assert ("save", "final") not in adapter.calls


def test_a_row_that_cannot_render_fails_before_opening() -> None:
    adapter = FakeAdapter()
    with pytest.raises(RenderError):
        run(adapter, [{"messages": []}])
    assert adapter.calls == []


def test_an_sft_row_of_a_training_example_trains() -> None:
    example = TrainingExample(
        messages=[
            TrainingMessage(role="user", content="hi", trainable=False),
            TrainingMessage(role="assistant", content="ok", trainable=True),
        ],
        metadata=TrainingMetadata(source=TrainingSource(trace_id="t")),
    )
    adapter = FakeAdapter()
    run(adapter, [sft_row(example)])
    assert adapter.batches[0][0].weights[-3:] == [1.0, 1.0, 1.0]


def test_max_steps_takes_exactly_that_many_steps_across_epochs() -> None:
    adapter = FakeAdapter()
    run = train(
        [row("a", "1"), row("b", "2"), row("c", "3")],
        adapter,
        FakeTokenizer(),
        base_model="base",
        training_id=TRAINING_ID,
        batch_size=2,
        epochs=50,
        max_steps=5,
    )
    assert run.steps == 5
    # Three rows in batches of two: 2, 1, then a fresh epoch's 2, 1, 2.
    assert [len(batch) for batch in adapter.batches] == [2, 1, 2, 1, 2]


def test_on_step_reports_each_step() -> None:
    reports: list[StepReport] = []
    train(
        [row("hi", "ok"), row("yo", "no")],
        FakeAdapter(),
        FakeTokenizer(),
        base_model="base",
        training_id=TRAINING_ID,
        batch_size=1,
        on_step=reports.append,
    )
    assert [report.step for report in reports] == [1, 2]
    first = reports[0]
    assert (first.examples, first.trained_tokens) == (1, 3)
    assert first.tokens == len(
        render_example(row("hi", "ok"), FakeTokenizer()).tokens
    )
    assert first.metrics == {"loss:sum": 1.0}
    # The provider's ids reach each step, so a run can be linked to while it goes on.
    assert first.refs == ProviderRefs(
        session="fake-session",
        run_id="run-1",
        checkpoint="fake://sampler/final",
    )
    assert first.ended_ns >= first.started_ns


def test_a_row_over_max_seq_len_opens_nothing() -> None:
    adapter = FakeAdapter()
    with pytest.raises(RenderError, match="over max_seq_len 4"):
        train(
            [row("hello", "ok")],
            adapter,
            FakeTokenizer(),
            base_model="base",
            training_id=TRAINING_ID,
            max_seq_len=4,
        )
    assert adapter.calls == []


def test_no_rows_trains_no_steps() -> None:
    adapter = FakeAdapter()
    run = train(
        [],
        adapter,
        FakeTokenizer(),
        base_model="base",
        training_id=TRAINING_ID,
        max_steps=3,
    )
    assert run.steps == 0


def test_held_out_rows_are_scored_forward_only_every_n_steps_and_after_the_last() -> (
    None
):
    adapter = FakeAdapter()
    reports: list[StepReport] = []
    held_out = [row("x", "ok"), row("y", "no")]
    run = train(
        ROWS,
        adapter,
        FakeTokenizer(),
        base_model="base",
        training_id=TRAINING_ID,
        batch_size=1,
        max_steps=5,
        eval_rows=held_out,
        eval_every=2,
        on_step=reports.append,
    )
    assert [(e.step, e.loss) for e in run.eval_losses] == [
        (2, 0.5),
        (4, 0.5),
        (5, 0.5),
    ]
    assert [r.eval_loss for r in reports] == [None, 0.5, None, 0.5, 0.5]
    # Forward passes batch the held-out rows; none is a training step.
    assert [call for call in adapter.calls if call[0] == "evaluate"] == [
        ("evaluate", 1)
    ] * 6
    assert (run.train_examples, run.eval_examples) == (5, 2)
    assert run.refs == ProviderRefs(
        session="fake-session",
        run_id="run-1",
        checkpoint="fake://sampler/final",
    )


def test_without_held_out_rows_nothing_is_evaluated() -> None:
    adapter = FakeAdapter()
    run = train(
        ROWS,
        adapter,
        FakeTokenizer(),
        base_model="base",
        training_id=TRAINING_ID,
        eval_every=1,
    )
    assert run.eval_losses == [] and run.eval_examples == 0
    assert not [call for call in adapter.calls if call[0] == "evaluate"]


class NoLossAdapter(FakeAdapter):
    def evaluate(
        self, session: str, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return {"total_tokens:sum": 4.0}


def test_a_forward_pass_without_a_loss_fails_rather_than_scoring_zero() -> (
    None
):
    with pytest.raises(ValueError, match="reported no loss:sum"):
        train(
            ROWS,
            NoLossAdapter(),
            FakeTokenizer(),
            base_model="base",
            training_id=TRAINING_ID,
            eval_rows=[row("x", "ok")],
        )


def test_held_out_rows_with_no_weighted_tokens_are_refused() -> None:
    from introspection_transform.trainer.loop import _held_out_loss

    unweighted = RenderedExample(tokens=[1, 2], weights=[0.0, 0.0])
    with pytest.raises(ValueError, match="no weighted tokens"):
        _held_out_loss(FakeAdapter(), "session", [unweighted], batch_size=4)
