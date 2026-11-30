"""The training loop (:mod:`introspection_transform.trainer.loop`), over a fake adapter."""

from __future__ import annotations

import pytest

from introspection_transform.trainer import RenderError, train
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
