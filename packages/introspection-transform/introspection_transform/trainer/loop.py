"""The training loop: render the rows, step through batches, save, close."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from introspection_transform.trainer.adapter import (
    RenderedExample,
    Session,
    TrainingAdapter,
)
from introspection_transform.trainer.render import (
    ChatTokenizer,
    render_example,
)

__all__ = ["StepReport", "TrainingRun", "train"]

logger = logging.getLogger(__name__)


class TrainingRun(BaseModel):
    """A finished run: the sampler weights' path and each step's metrics."""

    path: str
    steps: int
    metrics: list[dict[str, float]]


class StepReport(BaseModel):
    """One optimizer step, as :func:`train` hands it to ``on_step``."""

    step: int
    """1-based."""
    examples: int
    tokens: int
    """Tokens the batch sent, over every example."""
    trained_tokens: int
    """Tokens the batch weighted, over every example."""
    started_ns: int
    ended_ns: int
    metrics: dict[str, float]


def train(
    rows: Sequence[Mapping[str, Any]],
    adapter: TrainingAdapter[Session],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    training_id: str,
    lora_rank: int = 8,
    epochs: int = 1,
    max_steps: int | None = None,
    batch_size: int = 16,
    learning_rate: float = 1e-4,
    seed: int = 0,
    stop_tokens: Sequence[int] | None = None,
    max_seq_len: int | None = None,
    on_step: Callable[[StepReport], None] | None = None,
) -> TrainingRun:
    """LoRA SFT on ``rows`` (:func:`~introspection_transform.training.sft_row`).

    Each epoch shuffles the rows with ``random.Random(seed)``. With
    ``max_steps``, the run takes exactly that many steps, starting a freshly
    shuffled epoch whenever one runs out, and ``epochs`` is ignored. The
    weights are saved for sampling as ``final``. The session is closed either
    way, as failed when anything raised, and the error is re-raised.
    ``stop_tokens`` end each trained reply at the model's stop token (see
    :func:`~introspection_transform.trainer.render_example`); pass
    :func:`~introspection_transform.trainer.generation_stop_tokens`.
    ``on_step`` is called after each step, for progress and telemetry.

    Raises:
        RenderError: a row cannot be rendered, or renders longer than
            ``max_seq_len``; nothing is opened.
    """
    examples = [
        render_example(row, tokenizer, stop_tokens, max_seq_len)
        for row in rows
    ]
    order = random.Random(seed)
    session = adapter.open(base_model, lora_rank, training_id)
    metrics: list[dict[str, float]] = []
    try:
        for batch in _batches(examples, order, epochs, max_steps, batch_size):
            started = time.time_ns()
            result = adapter.step(session, batch, learning_rate)
            metrics.append(result)
            logger.debug(
                "Trained a step",
                extra={"training_id": training_id, "step": len(metrics)},
            )
            if on_step is not None:
                on_step(
                    StepReport(
                        step=len(metrics),
                        examples=len(batch),
                        tokens=sum(len(example.tokens) for example in batch),
                        trained_tokens=int(
                            sum(sum(example.weights) for example in batch)
                        ),
                        started_ns=started,
                        ended_ns=time.time_ns(),
                        metrics=result,
                    )
                )
        path = adapter.save(session, "final")
    except BaseException:
        adapter.close(session, False)
        raise
    adapter.close(session, True)
    return TrainingRun(path=path, steps=len(metrics), metrics=metrics)


def _batches(
    examples: list[RenderedExample],
    order: random.Random,
    epochs: int,
    max_steps: int | None,
    batch_size: int,
) -> Iterator[list[RenderedExample]]:
    """Each step's batch: ``epochs`` shuffled passes, or exactly ``max_steps``."""
    if not examples:
        return
    steps = 0
    epoch = 0
    while (max_steps is None and epoch < epochs) or (
        max_steps is not None and steps < max_steps
    ):
        shuffled = order.sample(examples, len(examples))
        for first in range(0, len(shuffled), batch_size):
            if max_steps is not None and steps >= max_steps:
                return
            yield shuffled[first : first + batch_size]
            steps += 1
        epoch += 1
