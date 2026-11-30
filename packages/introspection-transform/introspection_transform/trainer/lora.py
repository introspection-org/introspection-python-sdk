"""The training step both SDKs share: the same ``Datum``, loss and optimizer call."""

from __future__ import annotations

from typing import Any

from introspection_transform.trainer.adapter import RenderedExample

__all__ = ["LOSS", "Reply", "datums", "lora_forward", "lora_step"]

LOSS = "cross_entropy"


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
    """``forward_backward(..., "cross_entropy")`` then ``optim_step``."""
    backward = client.forward_backward(datums(sdk_types, batch), LOSS)
    optimized = client.optim_step(
        sdk_types.AdamParams(learning_rate=learning_rate)
    )
    metrics = backward.result().metrics
    optimized.result()
    return {key: float(value) for key, value in metrics.items()}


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
    forward = client.forward(datums(sdk_types, batch), LOSS).result()
    metrics = {key: float(value) for key, value in forward.metrics.items()}
    if "loss:sum" not in metrics:
        outputs = forward.loss_fn_outputs or []
        if len(outputs) != len(batch) or any(
            "logprobs" not in o for o in outputs
        ):
            raise ValueError(
                "the forward pass reported neither loss:sum nor each target "
                "token's logprobs"
            )
        metrics["loss:sum"] = -sum(
            logprob * weight
            for output, example in zip(outputs, batch, strict=True)
            for logprob, weight in zip(
                _floats(output["logprobs"]), example.weights[1:], strict=True
            )
        )
    return metrics


def _floats(tensor: Any) -> list[float]:
    """A provider's tensor (``TensorData``, an array or a list) as floats."""
    if hasattr(tensor, "tolist"):
        return [float(v) for v in tensor.tolist()]
    if hasattr(tensor, "data"):
        return [float(v) for v in tensor.data]
    return [float(v) for v in tensor]
