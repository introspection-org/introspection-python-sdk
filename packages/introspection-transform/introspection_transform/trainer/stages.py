"""Several methods in order, in one provider session: SFT then DPO."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from introspection_transform.trainer.adapter import (
    PreferenceAdapter,
    ProviderRefs,
    RenderedExample,
)
from introspection_transform.trainer.dpo import train_dpo
from introspection_transform.trainer.loop import (
    EvalLoss,
    StepReport,
    TrainingRun,
    train,
)
from introspection_transform.trainer.render import ChatTokenizer
from introspection_transform.trainer.sample import SamplingAdapter, sample

DEFAULT_LEARNING_RATES = {"sft": 1e-4, "dpo": 1e-5}
DEFAULT_BATCH_SIZES = {"sft": 16, "dpo": 8}
BASE_REPLY_MAX_TOKENS = 1024
"""Room for a post or an essay section, which a scoring budget is not."""


class Stage(BaseModel):
    """One method a training runs, continuing the weights the stage before left.

    ``rejected`` (DPO only) also pairs each row without ``rejected`` against
    a sampled reply to its prompt, the row's own reply preferred: ``"base"``,
    the base model's, sampled once before training; ``"policy"``, the weights
    the stage starts from, sampled as it starts (on-policy DPO).
    """

    method: Literal["sft", "dpo"]
    epochs: int = Field(1, ge=1)
    max_steps: int | None = Field(None, ge=1)
    batch_size: int | None = Field(None, ge=1)
    learning_rate: float | None = Field(None, gt=0)
    beta: float = Field(0.1, gt=0)
    rejected: Literal["base", "policy"] | None = None

    @model_validator(mode="after")
    def _rejected_needs_dpo(self) -> Stage:
        if self.rejected is not None and self.method != "dpo":
            raise ValueError("rejected applies to method dpo only")
        return self


class StageRun(BaseModel):
    """What one stage did: its steps, and the weights it saved for sampling."""

    method: Literal["sft", "dpo"]
    steps: int
    path: str


class StagedRun(TrainingRun):
    """A :class:`TrainingRun` over every stage, steps numbered across them."""

    stages: list[StageRun]
    base_pairs: int = 0
    """Pairs made from the base model's replies, before training."""
    policy_pairs: int = 0
    """Pairs made from the policy's replies, as the stages that take them start."""


def is_pair(row: Mapping[str, Any]) -> bool:
    return isinstance(row.get("rejected"), list)


def stage_rows(
    rows: Sequence[Mapping[str, Any]], method: str, paired: bool
) -> list[Mapping[str, Any]]:
    """A stage's rows: DPO trains on pairs; SFT on the rest when the training
    has a DPO stage, else on every row."""
    if method == "dpo":
        return [row for row in rows if is_pair(row)]
    return [row for row in rows if not is_pair(row)] if paired else list(rows)


def base_pairs(
    rows: Sequence[Mapping[str, Any]],
    sampler: SamplingAdapter[Any],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    stop_tokens: Sequence[int],
    training_id: str = "",
    lora_rank: int = 8,
    max_tokens: int = BASE_REPLY_MAX_TOKENS,
) -> list[dict[str, Any]]:
    """Each row without ``rejected``, paired against the base model's reply.

    A reply that is empty, does not end within ``max_tokens``, or is the
    row's own is dropped, since it teaches nothing.
    """
    return reply_pairs(
        rows,
        sampler,
        tokenizer,
        base_model=base_model,
        stop_tokens=stop_tokens,
        training_id=training_id,
        lora_rank=lora_rank,
        max_tokens=max_tokens,
    )


def reply_pairs(
    rows: Sequence[Mapping[str, Any]],
    sampler: SamplingAdapter[Any],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    stop_tokens: Sequence[int],
    model: str | None = None,
    keep_unfinished: bool = False,
    training_id: str = "",
    lora_rank: int = 8,
    max_tokens: int = BASE_REPLY_MAX_TOKENS,
) -> list[dict[str, Any]]:
    """Each row without ``rejected``, paired against ``model``'s reply (the
    base model's when None).

    An empty reply, or the row's own, teaches nothing and is dropped; so is
    one that does not end within ``max_tokens``, unless ``keep_unfinished``:
    a policy that runs on is the failure its pairs are there to teach.
    """
    plain = [row for row in rows if not is_pair(row)]
    if not plain:
        return []
    predictions = sample(
        plain,
        sampler,
        tokenizer,
        base_model=base_model,
        model=model,
        stop_tokens=stop_tokens,
        training_id=training_id,
        lora_rank=lora_rank,
        max_tokens=max_tokens,
    )
    return [
        {
            **plain[prediction.index],
            "rejected": [{"role": "assistant", "content": prediction.text}],
        }
        for prediction in predictions
        if (prediction.clean or keep_unfinished)
        and prediction.text.strip()
        and prediction.text.strip() != (prediction.reference or "").strip()
    ]


class _SharedSession:
    """Hands each stage's trainer one session: the first stage's ``open``
    opens it and the last stage's ``close`` ends it. Each earlier stage saves
    its weights under its own name, the last as ``final``."""

    def __init__(self, adapter: PreferenceAdapter[Any]) -> None:
        self.adapter = adapter
        self.session: Any = None
        self.closed = False

    def close(self, ok: bool) -> None:
        if self.session is not None and not self.closed:
            self.closed = True
            self.adapter.close(self.session, ok)


class _StageAdapter:
    def __init__(self, shared: _SharedSession, name: str, final: bool) -> None:
        self.shared = shared
        self.name = name
        self.final = final

    def open(self, base_model: str, rank: int, training_id: str) -> Any:
        if self.shared.session is None:
            self.shared.session = self.shared.adapter.open(
                base_model, rank, training_id
            )
        return self.shared.session

    def save(self, session: Any, name: str) -> str:
        return self.shared.adapter.save(
            session, name if self.final else self.name
        )

    def close(self, session: Any, ok: bool) -> None:
        if self.final or not ok:
            self.shared.close(ok)

    def step(
        self, session: Any, batch: list[RenderedExample], learning_rate: float
    ) -> dict[str, float]:
        return self.shared.adapter.step(session, batch, learning_rate)

    def evaluate(
        self, session: Any, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return self.shared.adapter.evaluate(session, batch)

    def logprobs(
        self, session: Any, batch: list[RenderedExample]
    ) -> list[list[float]]:
        return self.shared.adapter.logprobs(session, batch)

    def refs(self, session: Any) -> ProviderRefs:
        return self.shared.adapter.refs(session)


def train_stages(
    rows: Sequence[Mapping[str, Any]],
    adapter: PreferenceAdapter[Any],
    tokenizer: ChatTokenizer,
    stages: Sequence[Stage],
    *,
    base_model: str,
    training_id: str,
    lora_rank: int = 8,
    seed: int = 0,
    stop_tokens: Sequence[int] | None = None,
    max_seq_len: int | None = None,
    on_step: Callable[[StepReport], None] | None = None,
    eval_rows: Sequence[Mapping[str, Any]] = (),
    eval_every: int | None = None,
    sampler: SamplingAdapter[Any] | None = None,
) -> StagedRun:
    """Runs ``stages`` in order in one session of ``adapter``.

    Each stage is :func:`train` or :func:`train_dpo` on its rows
    (:func:`stage_rows`), so a DPO stage after SFT takes the SFT model as its
    reference. A stage's ``batch_size`` and ``learning_rate`` default to its
    method's. Steps, and the held-out losses, are numbered across stages.
    The session is closed once, after the last stage, or as failed when a
    stage raised. A stage with ``rejected`` needs ``sampler``: with
    ``"base"`` it samples the base model on every row and held-out row
    without ``rejected`` before the session opens (:func:`base_pairs`); with
    ``"policy"``, the weights the stage before saved, as the stage starts
    (:func:`reply_pairs`).

    Raises:
        ValueError: no stages; a stage has no rows to train on; or a stage
            samples a model and ``sampler`` is missing.
    """
    if not stages:
        raise ValueError("a training needs at least one stage")
    rows, eval_rows = list(rows), list(eval_rows)
    counts = (len(rows), len(eval_rows))
    made = policy_made = 0
    settings: dict[str, Any] = {
        "base_model": base_model,
        "stop_tokens": stop_tokens,
        "training_id": training_id,
        "lora_rank": lora_rank,
    }
    if any(stage.rejected for stage in stages) and (
        sampler is None or stop_tokens is None
    ):
        raise ValueError(
            "a stage with rejected needs a sampler and stop_tokens"
        )
    if any(stage.rejected == "base" for stage in stages):
        assert sampler is not None
        extra = base_pairs(rows, sampler, tokenizer, **settings)
        made = len(extra)
        rows += extra
        eval_rows += base_pairs(eval_rows, sampler, tokenizer, **settings)
    paired = any(stage.method == "dpo" for stage in stages)
    shared = _SharedSession(adapter)
    metrics: list[dict[str, float]] = []
    eval_losses: list[EvalLoss] = []
    done: list[StageRun] = []
    run: TrainingRun | None = None
    try:
        for index, stage in enumerate(stages, start=1):
            stage_train = stage_rows(rows, stage.method, paired)
            stage_eval = stage_rows(eval_rows, stage.method, paired)
            if stage.rejected == "policy":
                assert sampler is not None
                policy: dict[str, Any] = {
                    **settings,
                    "model": run.path if run is not None else None,
                    "keep_unfinished": True,
                }
                sampled = reply_pairs(rows, sampler, tokenizer, **policy)
                policy_made += len(sampled)
                stage_train += sampled
                stage_eval += reply_pairs(
                    eval_rows, sampler, tokenizer, **policy
                )
            if not stage_train:
                raise ValueError(
                    f"stage {index} ({stage.method}) has no rows to train on"
                )
            offset = len(metrics)

            def report(step: StepReport, offset: int = offset) -> None:
                if on_step is not None:
                    on_step(
                        step.model_copy(update={"step": step.step + offset})
                    )

            common: dict[str, Any] = {
                "base_model": base_model,
                "training_id": training_id,
                "lora_rank": lora_rank,
                "epochs": stage.epochs,
                "max_steps": stage.max_steps,
                "batch_size": stage.batch_size
                or DEFAULT_BATCH_SIZES[stage.method],
                "learning_rate": stage.learning_rate
                or DEFAULT_LEARNING_RATES[stage.method],
                "seed": seed,
                "stop_tokens": stop_tokens,
                "max_seq_len": max_seq_len,
                "on_step": report,
                "eval_rows": stage_eval,
                "eval_every": eval_every,
            }
            staged = _StageAdapter(
                shared, f"stage-{index}", final=index == len(stages)
            )
            if stage.method == "dpo":
                run = train_dpo(
                    stage_train, staged, tokenizer, beta=stage.beta, **common
                )
            else:
                run = train(stage_train, staged, tokenizer, **common)
            metrics += run.metrics
            eval_losses += [
                point.model_copy(update={"step": point.step + offset})
                for point in run.eval_losses
            ]
            done.append(
                StageRun(method=stage.method, steps=run.steps, path=run.path)
            )
    finally:
        shared.close(False)
    assert run is not None
    return StagedRun(
        path=run.path,
        steps=len(metrics),
        metrics=metrics,
        eval_losses=eval_losses,
        train_examples=counts[0],
        eval_examples=counts[1],
        refs=run.refs,
        stages=done,
        base_pairs=made,
        policy_pairs=policy_made,
    )
