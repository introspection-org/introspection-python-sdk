"""The training loop: render the rows, step through batches, save, close."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any, TypeVar

from pydantic import BaseModel

from introspection_transform.trainer.adapter import (
    ProviderRefs,
    RenderedExample,
    Session,
    TrainingAdapter,
)
from introspection_transform.trainer.render import (
    ChatTokenizer,
    render_example,
)

__all__ = ["EvalLoss", "StepReport", "TrainingRun", "train"]

logger = logging.getLogger(__name__)

Item = TypeVar("Item")


class EvalLoss(BaseModel):
    """The held-out loss after a training step: per weighted token for SFT,
    per pair for DPO."""

    step: int
    loss: float
    metrics: dict[str, float] = {}
    """The method's other held-out measures, such as DPO's ``pref_accuracy``."""


class TrainingRun(BaseModel):
    """A finished run: the sampler weights' path, each step's metrics, the held-out losses."""

    path: str
    steps: int
    metrics: list[dict[str, float]]
    eval_losses: list[EvalLoss] = []
    train_examples: int = 0
    eval_examples: int = 0
    refs: ProviderRefs = ProviderRefs()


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
    eval_loss: float | None = None
    """The held-out loss after this step, when the run evaluated after it."""
    eval_metrics: dict[str, float] = {}
    """The held-out measures beside ``eval_loss``, when the method has any."""
    refs: ProviderRefs = ProviderRefs()
    """Where the run lives on the provider's side, known from its first step: a page can link
    to the provider while the run goes on."""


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
    eval_rows: Sequence[Mapping[str, Any]] = (),
    eval_every: int | None = None,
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
    With ``eval_rows``, a forward pass with no backward pass or step scores
    them after every ``eval_every`` steps and after the last one, as the loss
    summed over their weighted tokens per weighted token.

    Raises:
        RenderError: a row cannot be rendered, or renders longer than
            ``max_seq_len``; nothing is opened.
    """
    examples = [
        render_example(row, tokenizer, stop_tokens, max_seq_len)
        for row in rows
    ]
    held_out = [
        render_example(row, tokenizer, stop_tokens, max_seq_len)
        for row in eval_rows
    ]
    order = random.Random(seed)
    batches = list(_batches(examples, order, epochs, max_steps, batch_size))
    session = adapter.open(base_model, lora_rank, training_id)
    metrics: list[dict[str, float]] = []
    eval_losses: list[EvalLoss] = []
    try:
        for batch in batches:
            started = time.time_ns()
            result = adapter.step(session, batch, learning_rate)
            metrics.append(result)
            step = len(metrics)
            logger.debug(
                "Trained a step",
                extra={"training_id": training_id, "step": step},
            )
            eval_loss = None
            if held_out and (
                step == len(batches) or (eval_every and step % eval_every == 0)
            ):
                eval_loss = _held_out_loss(
                    adapter, session, held_out, batch_size
                )
                eval_losses.append(EvalLoss(step=step, loss=eval_loss))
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
                        eval_loss=eval_loss,
                        refs=adapter.refs(session),
                    )
                )
        path = adapter.save(session, "final")
        refs = adapter.refs(session)
    except BaseException:
        adapter.close(session, False)
        raise
    adapter.close(session, True)
    return TrainingRun(
        path=path,
        steps=len(metrics),
        metrics=metrics,
        eval_losses=eval_losses,
        train_examples=len(examples),
        eval_examples=len(held_out),
        refs=refs,
    )


def _held_out_loss(
    adapter: TrainingAdapter[Session],
    session: Session,
    held_out: list[RenderedExample],
    batch_size: int,
) -> float:
    """The held-out loss per weighted token, from forward passes in batches."""
    total = 0.0
    weighted = 0.0
    for first in range(0, len(held_out), batch_size):
        batch = held_out[first : first + batch_size]
        metrics = adapter.evaluate(session, batch)
        if "loss:sum" not in metrics:
            raise ValueError("the adapter's forward pass reported no loss:sum")
        total += float(metrics["loss:sum"])
        weighted += sum(sum(example.weights[1:]) for example in batch)
    if weighted == 0:
        raise ValueError("the held-out rows have no weighted tokens to score")
    return total / weighted


def _batches(
    examples: list[Item],
    order: random.Random,
    epochs: int,
    max_steps: int | None,
    batch_size: int,
) -> Iterator[list[Item]]:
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
