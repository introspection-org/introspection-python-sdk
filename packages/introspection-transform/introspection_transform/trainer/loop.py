"""The training loop: render the rows, step through batches, save, close."""

from __future__ import annotations

import logging
import random
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from introspection_transform.trainer.adapter import Session, TrainingAdapter
from introspection_transform.trainer.render import (
    ChatTokenizer,
    render_example,
)

__all__ = ["TrainingRun", "train"]

logger = logging.getLogger(__name__)


class TrainingRun(BaseModel):
    """A finished run: the sampler weights' path and each step's metrics."""

    path: str
    steps: int
    metrics: list[dict[str, float]]


def train(
    rows: Sequence[Mapping[str, Any]],
    adapter: TrainingAdapter[Session],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    training_id: str,
    lora_rank: int = 8,
    epochs: int = 1,
    batch_size: int = 16,
    learning_rate: float = 1e-4,
    seed: int = 0,
    stop_tokens: Sequence[int] | None = None,
) -> TrainingRun:
    """LoRA SFT on ``rows`` (:func:`~introspection_transform.training.sft_row`).

    Each epoch shuffles the rows with ``random.Random(seed)``. The weights
    are saved for sampling as ``final``. The session is closed either way,
    as failed when anything raised, and the error is re-raised.
    ``stop_tokens`` end each trained reply at the model's stop token (see
    :func:`~introspection_transform.trainer.render_example`); pass
    :func:`~introspection_transform.trainer.generation_stop_tokens`.

    Raises:
        RenderError: a row cannot be rendered; nothing is opened.
    """
    examples = [render_example(row, tokenizer, stop_tokens) for row in rows]
    order = random.Random(seed)
    session = adapter.open(base_model, lora_rank, training_id)
    metrics: list[dict[str, float]] = []
    try:
        for _ in range(epochs):
            shuffled = order.sample(examples, len(examples))
            for first in range(0, len(shuffled), batch_size):
                batch = shuffled[first : first + batch_size]
                metrics.append(adapter.step(session, batch, learning_rate))
                logger.debug(
                    "Trained a step",
                    extra={"training_id": training_id, "step": len(metrics)},
                )
        path = adapter.save(session, "final")
    except BaseException:
        adapter.close(session, False)
        raise
    adapter.close(session, True)
    return TrainingRun(path=path, steps=len(metrics), metrics=metrics)
