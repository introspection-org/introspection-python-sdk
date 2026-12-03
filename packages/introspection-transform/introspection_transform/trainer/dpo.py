"""DPO on preference rows: answer-only by default, through the same LoRA calls as SFT.

A row's two sides (:func:`~introspection_transform.training.preference_sides`)
are rendered as two sequences, each weighting only its ``trainable`` tokens:
the final answer, unless the row marks more. The loss is DPO's,
``-log σ(β((πc − rc) − (πr − rr)))`` per pair, where ``π`` is a side's summed
log-prob under the policy and ``r`` under the base model.

No provider computes this loss, and none needs to. Each step reads the
policy's log-probs with a forward pass, then takes one cross-entropy
``forward_backward`` whose per-token weight on a side is the loss's gradient
with respect to that side's log-prob: ``β·σ(−z)`` on the preferred side and
its negative on the rejected one, over the pairs in the batch. That is the
gradient of the DPO loss, so the step is DPO's, with no ``torch`` and no
custom loss. A provider must take a negative weight for it.

The reference log-probs are read once, before the first step, from the same
session: a new LoRA adapter is zero, so the policy is still the base model.
"""

from __future__ import annotations

import logging
import math
import random
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from introspection_transform.trainer.adapter import (
    PreferenceAdapter,
    RenderedExample,
    Session,
)
from introspection_transform.trainer.loop import (
    EvalLoss,
    StepReport,
    TrainingRun,
    _batches,
)
from introspection_transform.trainer.render import (
    ChatTokenizer,
    render_example,
)
from introspection_transform.training import preference_sides

__all__ = ["PreferencePair", "dpo_pair_loss", "render_pair", "train_dpo"]

logger = logging.getLogger(__name__)


class PreferencePair(BaseModel):
    """One row's two sides, rendered."""

    chosen: RenderedExample
    rejected: RenderedExample


def render_pair(
    row: Mapping[str, Any],
    tokenizer: ChatTokenizer,
    stop_tokens: Sequence[int] | None = None,
    max_seq_len: int | None = None,
) -> PreferencePair:
    """A preference row as its two rendered sides.

    Raises:
        TrainingConversionError: the row is not a preference row.
        RenderError: a side cannot be rendered, or renders longer than
            ``max_seq_len``.
    """
    chosen, rejected = preference_sides(dict(row))
    return PreferencePair(
        chosen=render_example(chosen, tokenizer, stop_tokens, max_seq_len),
        rejected=render_example(rejected, tokenizer, stop_tokens, max_seq_len),
    )


def dpo_pair_loss(margin: float) -> tuple[float, float]:
    """The DPO loss of one pair whose ``margin`` is ``β((πc − rc) − (πr − rr))``,
    and its gradient's size, ``σ(−margin)``, which the preferred side's
    log-prob is pushed up by (times ``β``) and the rejected side's down by."""
    loss = max(-margin, 0.0) + math.log1p(math.exp(-abs(margin)))
    if margin >= 0:
        push = math.exp(-margin) / (1.0 + math.exp(-margin))
    else:
        push = 1.0 / (1.0 + math.exp(margin))
    return loss, push


def train_dpo(
    rows: Sequence[Mapping[str, Any]],
    adapter: PreferenceAdapter[Session],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    training_id: str,
    beta: float = 0.1,
    lora_rank: int = 8,
    epochs: int = 1,
    max_steps: int | None = None,
    batch_size: int = 8,
    learning_rate: float = 1e-5,
    seed: int = 0,
    stop_tokens: Sequence[int] | None = None,
    max_seq_len: int | None = None,
    on_step: Callable[[StepReport], None] | None = None,
    eval_rows: Sequence[Mapping[str, Any]] = (),
    eval_every: int | None = None,
) -> TrainingRun:
    """LoRA DPO on preference ``rows``; ``batch_size`` counts pairs.

    Batches, ``epochs``, ``max_steps``, ``seed``, saving and closing are
    :func:`~introspection_transform.trainer.train`'s. Each step reports
    ``loss`` (the batch's mean DPO loss), ``pref_accuracy`` (the share of
    pairs the policy prefers the right way), ``margin`` (their mean
    ``β((πc − rc) − (πr − rr))``) and ``chosen_logp`` and ``rejected_logp``
    (each side's mean summed log-prob), all as the policy stood before the
    step. With ``eval_rows``, the held-out pairs' mean loss is the
    :class:`EvalLoss`, with their ``pref_accuracy`` and ``margin`` beside it.

    Raises:
        ValueError: ``beta`` is not positive.
        TrainingConversionError, RenderError: a row is not a pair that
            renders (see :func:`render_pair`); nothing is opened.
    """
    if beta <= 0:
        raise ValueError("beta must be positive")
    pairs = [render_pair(r, tokenizer, stop_tokens, max_seq_len) for r in rows]
    held_out = [
        render_pair(r, tokenizer, stop_tokens, max_seq_len) for r in eval_rows
    ]
    batches = list(
        _batches(
            list(range(len(pairs))),
            random.Random(seed),
            epochs,
            max_steps,
            batch_size,
        )
    )
    session = adapter.open(base_model, lora_rank, training_id)
    metrics: list[dict[str, float]] = []
    eval_losses: list[EvalLoss] = []
    try:
        reference = _side_logps(adapter, session, pairs + held_out, batch_size)
        held_reference = reference[len(pairs) :]
        for indices in batches:
            started = time.time_ns()
            batch = [pairs[index] for index in indices]
            policy = _side_logps(adapter, session, batch, batch_size)
            result, push = _measure(
                policy, [reference[index] for index in indices], beta
            )
            weighted: list[RenderedExample] = []
            for pair, size in zip(batch, push, strict=True):
                weight = beta * size / len(batch)
                weighted.append(_scaled(pair.chosen, weight))
                weighted.append(_scaled(pair.rejected, -weight))
            adapter.step(session, weighted, learning_rate)
            metrics.append(result)
            step = len(metrics)
            logger.debug(
                "Trained a DPO step",
                extra={"training_id": training_id, "step": step},
            )
            held = None
            if held_out and (
                step == len(batches) or (eval_every and step % eval_every == 0)
            ):
                measured, _ = _measure(
                    _side_logps(adapter, session, held_out, batch_size),
                    held_reference,
                    beta,
                )
                held = EvalLoss(
                    step=step,
                    loss=measured["loss"],
                    metrics={
                        "pref_accuracy": measured["pref_accuracy"],
                        "margin": measured["margin"],
                    },
                )
                eval_losses.append(held)
            if on_step is not None:
                sides = [s for p in batch for s in (p.chosen, p.rejected)]
                on_step(
                    StepReport(
                        step=step,
                        examples=len(batch),
                        tokens=sum(len(side.tokens) for side in sides),
                        trained_tokens=int(
                            sum(sum(side.weights) for side in sides)
                        ),
                        started_ns=started,
                        ended_ns=time.time_ns(),
                        metrics=result,
                        eval_loss=held.loss if held else None,
                        eval_metrics=held.metrics if held else {},
                        refs=adapter.refs(session),
                    )
                )
        path = adapter.save(session, "final")
        refs_after = adapter.refs(session)
    except BaseException:
        adapter.close(session, False)
        raise
    adapter.close(session, True)
    return TrainingRun(
        path=path,
        steps=len(metrics),
        metrics=metrics,
        eval_losses=eval_losses,
        train_examples=len(pairs),
        eval_examples=len(held_out),
        refs=refs_after,
    )


def _side_logps(
    adapter: PreferenceAdapter[Session],
    session: Session,
    pairs: list[PreferencePair],
    batch_size: int,
) -> list[tuple[float, float]]:
    """Each pair's (preferred, rejected) summed log-prob over its weighted
    tokens, in order, from forward passes of at most ``batch_size`` pairs."""
    summed: list[tuple[float, float]] = []
    for first in range(0, len(pairs), batch_size):
        chunk = pairs[first : first + batch_size]
        sides = [s for pair in chunk for s in (pair.chosen, pair.rejected)]
        logps = adapter.logprobs(session, sides)
        if len(logps) != len(sides):
            raise ValueError(
                "the forward pass returned a log-prob list per side"
            )
        totals = [
            _weighted_sum(logp, side)
            for logp, side in zip(logps, sides, strict=True)
        ]
        summed.extend(zip(totals[0::2], totals[1::2], strict=True))
    return summed


def _weighted_sum(logps: list[float], side: RenderedExample) -> float:
    targets = side.weights[1:]
    if len(logps) != len(targets):
        raise ValueError("a side's log-probs do not match its target tokens")
    return sum(
        logp for logp, weight in zip(logps, targets, strict=True) if weight
    )


def _measure(
    policy: list[tuple[float, float]],
    reference: list[tuple[float, float]],
    beta: float,
) -> tuple[dict[str, float], list[float]]:
    """The pairs' mean DPO measures, and each pair's gradient size, from each
    pair's (preferred, rejected) log-probs under the policy and the base."""
    losses: list[float] = []
    margins: list[float] = []
    pushes: list[float] = []
    chosen: list[float] = []
    rejected: list[float] = []
    for (pol_chosen, pol_rejected), (ref_chosen, ref_rejected) in zip(
        policy, reference, strict=True
    ):
        margin = beta * (
            (pol_chosen - ref_chosen) - (pol_rejected - ref_rejected)
        )
        loss, push = dpo_pair_loss(margin)
        losses.append(loss)
        margins.append(margin)
        pushes.append(push)
        chosen.append(pol_chosen)
        rejected.append(pol_rejected)
    count = len(policy)
    return {
        "loss": sum(losses) / count,
        "pref_accuracy": sum(m > 0 for m in margins) / count,
        "margin": sum(margins) / count,
        "chosen_logp": sum(chosen) / count,
        "rejected_logp": sum(rejected) / count,
    }, pushes


def _scaled(side: RenderedExample, weight: float) -> RenderedExample:
    return RenderedExample(
        tokens=side.tokens, weights=[w * weight for w in side.weights]
    )
