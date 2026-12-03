"""The loss of a forward-only pass and of a training step (:mod:`introspection_transform.trainer.lora`)."""

from __future__ import annotations

from typing import Any

import fireworks.training.sdk as sdk
import pytest

from introspection_transform.trainer import (
    LoraSession,
    RenderedExample,
    TinkerAdapter,
)
from introspection_transform.trainer.lora import (
    ProviderStalledError,
    lora_forward,
    lora_logprobs,
    lora_step,
)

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


class Stalled:
    """A future the provider never resolves: its call times out, or comes back not found."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.timeouts: list[float | None] = []

    def result(self, timeout: float | None = None) -> Any:
        self.timeouts.append(timeout)
        raise self.error


class StallingClient(Client):
    def __init__(self, error: Exception) -> None:
        super().__init__(Forwarded({}, None))
        self.stalled = Stalled(error)

    def forward_backward(self, data: list[Any], loss_fn: str) -> Any:
        return self.stalled

    def forward(self, data: list[Any], loss_fn: str) -> Any:
        return self.stalled


def test_a_step_the_provider_never_runs_is_a_stall_within_its_session_expiry() -> (
    None
):
    client = StallingClient(TimeoutError())
    with pytest.raises(
        ProviderStalledError, match="no forward-backward pass in 10 minutes"
    ):
        lora_step(sdk, client, [EXAMPLE], 1e-4)
    assert client.stalled.timeouts == [600.0]


def test_a_lost_session_is_a_stall_and_any_other_error_is_raised_as_it_is() -> (
    None
):
    lost = StallingClient(
        RuntimeError(
            "retrieve_future: session or run not found or not accessible"
        )
    )
    with pytest.raises(
        ProviderStalledError,
        match="lost the training session during the forward pass",
    ):
        lora_forward(sdk, lost, [EXAMPLE])
    other = StallingClient(RuntimeError("401 unauthorized"))
    with pytest.raises(RuntimeError, match="401 unauthorized"):
        lora_forward(sdk, other, [EXAMPLE])


def test_logprobs_are_each_examples_target_tokens() -> None:
    client = Client(
        Forwarded(
            {"loss:sum": 9.0},
            [
                {"logprobs": Tensor([-9.0, -0.5, -0.25])},
                {"logprobs": [-1.0, -2.0, -3.0]},
            ],
        )
    )
    assert lora_logprobs(sdk, client, [EXAMPLE, EXAMPLE]) == [
        [-9.0, -0.5, -0.25],
        [-1.0, -2.0, -3.0],
    ]


@pytest.mark.parametrize(
    "outputs", [None, [{"logprobs": [-1.0, -1.0, -1.0]}], [{}, {}]]
)
def test_logprobs_missing_for_an_example_are_refused(outputs) -> None:
    client = Client(Forwarded({}, outputs))
    with pytest.raises(ValueError, match="no logprobs"):
        lora_logprobs(sdk, client, [EXAMPLE, EXAMPLE])


def test_a_lora_adapter_reads_logprobs_from_its_session_client() -> None:
    client = Client(Forwarded({}, [{"logprobs": [-1.0, -2.0, -3.0]}]))
    session = LoraSession(
        service=None, client=client, base_model="m", training_id="t"
    )
    adapter = TinkerAdapter(service=object())
    assert adapter.logprobs(session, [EXAMPLE]) == [[-1.0, -2.0, -3.0]]
