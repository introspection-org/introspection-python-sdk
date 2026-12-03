"""What the Tinker-shaped SDKs share: the ``Datum``, the loss and optimizer
calls, and :class:`LoraAdapter`, which each provider's adapter overrides only
where its SDK differs."""

from __future__ import annotations

import concurrent.futures
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from introspection_transform.trainer.adapter import (
    ProviderRefs,
    RenderedExample,
)

__all__ = [
    "LOSS",
    "STEP_TIMEOUT_SECONDS",
    "ProviderStalledError",
    "LoraAdapter",
    "LoraSampler",
    "LoraSession",
    "Reply",
    "datums",
    "lora_forward",
    "lora_logprobs",
    "lora_step",
]

LOSS = "cross_entropy"

# How long a step's call may wait on the provider. Fireworks expires a serverless training
# session after 10 minutes without an active run, so a step its provider has not run in that
# time never will.
STEP_TIMEOUT_SECONDS = 600.0


class ProviderStalledError(RuntimeError):
    """The provider accepted a step's call and never ran it: its training session stalled or
    expired. The run up to the last step it reported trained; a new session can go on from its
    checkpoint."""


def _wait(
    future: Any, what: str, timeout: float = STEP_TIMEOUT_SECONDS
) -> Any:
    """``future.result()``, bounded by ``timeout``: a call the provider dropped is raised as
    :class:`ProviderStalledError`, not waited on until the SDK gives up."""
    try:
        return future.result(timeout=timeout)
    except (TimeoutError, concurrent.futures.TimeoutError) as exc:
        raise ProviderStalledError(
            f"the provider returned no {what} in {round(timeout / 60)} minutes: "
            "its training session stalled or expired"
        ) from exc
    except Exception as exc:
        if "session or run not found" in str(exc):
            raise ProviderStalledError(
                f"the provider lost the training session during the {what}: {exc}"
            ) from exc
        raise


class Reply:
    """A submitted sample: ``result()`` is the reply's token ids."""

    def __init__(self, future: Any) -> None:
        self._future = future

    def result(self) -> list[int]:
        return list(self._future.result().sequences[0].tokens)


def datums(sdk_types: Any, batch: list[RenderedExample]) -> list[Any]:
    """``batch`` as the SDK's next-token ``Datum``: inputs, targets, weights.

    ``sdk_types`` is the SDK's types module, or an object with its
    ``Datum``, ``ModelInput`` and ``AdamParams``.
    """
    return [
        sdk_types.Datum(
            model_input=sdk_types.ModelInput.from_ints(example.tokens[:-1]),
            loss_fn_inputs={
                "target_tokens": example.tokens[1:],
                "weights": example.weights[1:],
            },
        )
        for example in batch
    ]


def lora_step(
    sdk_types: Any,
    client: Any,
    batch: list[RenderedExample],
    learning_rate: float,
) -> dict[str, float]:
    """``forward_backward(..., "cross_entropy")`` then ``optim_step``.

    The step's ``loss:sum`` is the forward pass's: the provider's, else
    computed from each target token's logprob, so a step's loss and the
    held-out loss are the same quantity on every provider. Baseten reports a
    step's loss only as ``loss``, a per-batch mean, beside each target
    token's logprob. A step whose provider reports neither keeps its metrics
    as they are; the step still trained.
    """
    backward = client.forward_backward(datums(sdk_types, batch), LOSS)
    optimized = client.optim_step(
        sdk_types.AdamParams(learning_rate=learning_rate)
    )
    result = _wait(backward, "forward-backward pass")
    _wait(optimized, "optimizer step")
    metrics = {key: float(value) for key, value in result.metrics.items()}
    if "loss:sum" not in metrics:
        summed = _summed_loss(getattr(result, "loss_fn_outputs", None), batch)
        if summed is not None:
            metrics["loss:sum"] = summed
    return metrics


def lora_forward(
    sdk_types: Any, client: Any, batch: list[RenderedExample]
) -> dict[str, float]:
    """``forward(..., "cross_entropy")``: the loss with no backward pass or step.

    Tinker reports the summed loss as ``loss:sum``; Fireworks' forward pass
    reports only each target token's log-probability, so ``loss:sum`` is
    computed from those: minus their sum, each times its weight.

    Raises:
        ValueError: the provider reported neither.
    """
    forward = _wait(
        client.forward(datums(sdk_types, batch), LOSS), "forward pass"
    )
    metrics = {key: float(value) for key, value in forward.metrics.items()}
    if "loss:sum" not in metrics:
        summed = _summed_loss(forward.loss_fn_outputs, batch)
        if summed is None:
            raise ValueError(
                "the forward pass reported neither loss:sum nor each target "
                "token's logprobs"
            )
        metrics["loss:sum"] = summed
    return metrics


def lora_logprobs(
    sdk_types: Any, client: Any, batch: list[RenderedExample]
) -> list[list[float]]:
    """``forward(..., "cross_entropy")``: each example's target-token
    log-probs, aligned with ``tokens[1:]``.

    Raises:
        ValueError: the provider returned no log-probs for some example.
        ProviderStalledError: the provider never ran the pass.
    """
    forward = _wait(
        client.forward(datums(sdk_types, batch), LOSS), "forward pass"
    )
    outputs = getattr(forward, "loss_fn_outputs", None) or []
    if len(outputs) != len(batch) or any("logprobs" not in o for o in outputs):
        raise ValueError(
            "the forward pass returned no logprobs for every example"
        )
    return [_floats(output["logprobs"]) for output in outputs]


def _summed_loss(
    outputs: list[dict[str, Any]] | None, batch: list[RenderedExample]
) -> float | None:
    """Minus each target token's logprob times its weight, summed; ``None``
    when the provider returned no logprobs for some example. The targets are
    ``tokens[1:]``, weighted by ``weights[1:]``."""
    outputs = outputs or []
    if len(outputs) != len(batch) or any("logprobs" not in o for o in outputs):
        return None
    return -sum(
        logprob * weight
        for output, example in zip(outputs, batch, strict=True)
        for logprob, weight in zip(
            _floats(output["logprobs"]), example.weights[1:], strict=True
        )
    )


def _floats(tensor: Any) -> list[float]:
    """A provider's tensor (``TensorData``, an array or a list) as floats."""
    if hasattr(tensor, "tolist"):
        return [float(v) for v in tensor.tolist()]
    if hasattr(tensor, "data"):
        return [float(v) for v in tensor.data]
    return [float(v) for v in tensor]


@dataclass
class LoraSession:
    """One training run: the SDK's service and training client."""

    service: Any
    client: Any
    base_model: str
    training_id: str
    checkpoint: str | None = None


@dataclass(frozen=True)
class LoraSampler:
    """A sampling client and the service it came from."""

    client: Any
    service: Any


class LoraAdapter(ABC):
    """A :class:`~introspection_transform.trainer.adapter.TrainingAdapter`
    and sampling adapter for an SDK shaped like Tinker's.

    ``types`` is the SDK's module of ``Datum``, ``ModelInput``,
    ``AdamParams`` and ``SamplingParams``, or an object with them.
    """

    def __init__(self, types: Any) -> None:
        self.types = types

    @abstractmethod
    def service(self, training_id: str | None = None) -> Any:
        """The SDK's service client, tagged with ``training_id`` where it takes one."""

    @abstractmethod
    def training_client(
        self, service: Any, base_model: str, rank: int, training_id: str
    ) -> Any:
        """A ready LoRA training client on ``base_model``."""

    @abstractmethod
    def refs(self, session: LoraSession) -> ProviderRefs:
        """The session's provider ids, and its saved checkpoint once saved."""

    @abstractmethod
    def close(self, session: LoraSession, ok: bool) -> None:
        """Ends the session, as succeeded or failed."""

    @abstractmethod
    def sampling_client(
        self,
        service: Any,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        *,
        tokenizer: Any = None,
    ) -> Any:
        """A ready sampling client over ``model``, or ``base_model`` when none."""

    @abstractmethod
    def close_sampler(self, sampler: LoraSampler) -> None:
        """Ends the sampler and whatever it holds open."""

    def open(
        self, base_model: str, rank: int, training_id: str
    ) -> LoraSession:
        service = self.service(training_id)
        client = self.training_client(service, base_model, rank, training_id)
        return LoraSession(service, client, base_model, training_id)

    def step(
        self,
        session: LoraSession,
        batch: list[RenderedExample],
        learning_rate: float,
    ) -> dict[str, float]:
        return lora_step(self.types, session.client, batch, learning_rate)

    def evaluate(
        self, session: LoraSession, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return lora_forward(self.types, session.client, batch)

    def logprobs(
        self, session: LoraSession, batch: list[RenderedExample]
    ) -> list[list[float]]:
        return lora_logprobs(self.types, session.client, batch)

    def save_weights(self, session: LoraSession, name: str) -> Any:
        """The SDK's future of the saved sampler weights."""
        return session.client.save_weights_for_sampler(name)

    def save(self, session: LoraSession, name: str) -> str:
        """Saves the weights for sampling; returns their path."""
        session.checkpoint = self.save_weights(session, name).result().path
        return session.checkpoint

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any = None,
    ) -> LoraSampler:
        service = self.service(training_id)
        client = self.sampling_client(
            service, base_model, model, rank, training_id, tokenizer=tokenizer
        )
        return LoraSampler(client, service)

    def sampled(self, submitted: Any) -> Any:
        """What ``sample`` returned, as a future of the response."""
        return submitted

    def sample(
        self,
        sampler: LoraSampler,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Sequence[int],
    ) -> Reply:
        """One greedy sample of ``prompt``."""
        return Reply(
            self.sampled(
                sampler.client.sample(
                    prompt=self.types.ModelInput.from_ints(prompt),
                    num_samples=1,
                    sampling_params=self.types.SamplingParams(
                        max_tokens=max_tokens,
                        temperature=0.0,
                        stop=list(stop_tokens),
                    ),
                )
            )
        )
