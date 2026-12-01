"""The loss of a forward-only pass and of a training step (:mod:`introspection_transform.trainer.lora`)."""

from __future__ import annotations

from typing import Any

import fireworks.training.sdk as sdk
import pytest

from introspection_transform.trainer import RenderedExample
from introspection_transform.trainer.lora import lora_forward, lora_step

from .fakes import Future


class Tensor:
    def __init__(self, values: list[float]) -> None:
        self.values = values

    def tolist(self) -> list[float]:
        return self.values


class Forwarded:
    def __init__(
        self, metrics: dict[str, float], outputs: list[dict[str, Any]] | None
    ) -> None:
        self.metrics = metrics
        self.loss_fn_outputs = outputs


class Client:
    def __init__(self, result: Forwarded) -> None:
        self.result = result
        self.stepped = False

    def forward(self, data: list[Any], loss_fn: str) -> Future:
        assert loss_fn == "cross_entropy"
        return Future(self.result)

    def forward_backward(self, data: list[Any], loss_fn: str) -> Future:
        assert loss_fn == "cross_entropy"
        return Future(self.result)

    def optim_step(self, params: Any) -> Future:
        self.stepped = True
        return Future(None)


EXAMPLE = RenderedExample(tokens=[1, 2, 3, 4], weights=[0.0, 0.0, 1.0, 1.0])


def test_a_reported_loss_is_kept() -> None:
    client = Client(Forwarded({"loss:sum": 3.5}, None))
    assert lora_forward(sdk, client, [EXAMPLE]) == {"loss:sum": 3.5}


def test_without_a_reported_loss_it_is_computed_from_the_target_logprobs() -> (
    None
):
    # Fireworks' forward reports only each target token's logprob; the targets
    # are tokens[1:], weighted by weights[1:] = [0, 1, 1].
    client = Client(
        Forwarded(
            {"total_tokens:sum": 4.0},
            [{"logprobs": Tensor([-9.0, -0.5, -0.25])}],
        )
    )
    assert lora_forward(sdk, client, [EXAMPLE]) == {
        "total_tokens:sum": 4.0,
        "loss:sum": 0.75,
    }


def test_plain_and_data_tensors_are_read_too() -> None:
    class Data:
        data = [-9.0, -1.0, -1.0]

    for logprobs in ([-9.0, -1.0, -1.0], Data()):
        client = Client(Forwarded({}, [{"logprobs": logprobs}]))
        assert lora_forward(sdk, client, [EXAMPLE])["loss:sum"] == 2.0


def test_neither_a_loss_nor_logprobs_is_refused() -> None:
    for outputs in (None, [{}]):
        with pytest.raises(ValueError, match="neither loss:sum nor"):
            lora_forward(sdk, Client(Forwarded({}, outputs)), [EXAMPLE])


def test_a_step_without_a_summed_loss_takes_it_from_the_target_logprobs() -> (
    None
):
    # Baseten's step reports `loss`, a per-batch mean, and each target
    # token's logprob; the step's loss:sum is computed as the held-out one is.
    client = Client(
        Forwarded(
            {"loss": 0.0777, "skip_token_normalization": 1.0},
            [{"logprobs": Tensor([-9.0, -0.5, -0.25])}],
        )
    )
    metrics = lora_step(sdk, client, [EXAMPLE], 1e-4)
    assert client.stepped
    assert metrics["loss:sum"] == 0.75
    assert metrics["loss"] == 0.0777


def test_a_step_keeps_a_reported_summed_loss_and_one_with_neither_as_it_is() -> (
    None
):
    reported = Client(Forwarded({"loss:sum": 3.5}, None))
    assert lora_step(sdk, reported, [EXAMPLE], 1e-4) == {"loss:sum": 3.5}
    neither = Client(Forwarded({"loss": 0.5}, None))
    assert lora_step(sdk, neither, [EXAMPLE], 1e-4) == {"loss": 0.5}
