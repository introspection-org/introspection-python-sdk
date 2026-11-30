"""The Tinker adapter, over an injected fake of the SDK's ``ServiceClient``.

The fake stands in for the network: it records each call and returns what
Tinker's SDK returns (futures of a training client, of a response with
``path`` or ``metrics``). ``Datum`` and ``AdamParams`` are the SDK's own.
"""

from __future__ import annotations

from typing import Any

import tinker

from introspection_transform.trainer import METADATA_KEY, TinkerAdapter, train

from .fakes import (
    TRAINING_ID,
    FakeTokenizer,
    FakeTrainingClient,
    Future,
    assert_datums,
    row,
)

METADATA = {METADATA_KEY: TRAINING_ID}


class FakeTinkerService:
    def __init__(self) -> None:
        self.client = FakeTrainingClient()
        self.calls: list[tuple[str, Any]] = []

    def create_lora_training_client(self, **kwargs: Any) -> Future:
        self.calls.append(("create_lora_training_client", kwargs))
        return Future(self.client)

    def close(self, status: str) -> Future:
        self.calls.append(("close", status))
        return Future(None)


def test_a_run_on_tinker() -> None:
    service = FakeTinkerService()
    rows = [row("hi", "ok"), row("yo", "no")]
    outcome = train(
        rows,
        TinkerAdapter(service),
        FakeTokenizer(),
        base_model="Qwen/Qwen3-8B",
        training_id=TRAINING_ID,
        lora_rank=16,
        learning_rate=2e-5,
    )
    assert service.calls == [
        (
            "create_lora_training_client",
            {
                "base_model": "Qwen/Qwen3-8B",
                "rank": 16,
                "user_metadata": METADATA,
            },
        ),
        ("close", "success"),
    ]
    backward, optim, sampler = service.client.calls
    assert backward[2] == "cross_entropy"
    assert all(isinstance(datum, tinker.types.Datum) for datum in backward[1])
    assert_datums(backward[1], rows)
    assert optim[1] == tinker.types.AdamParams(learning_rate=2e-5)
    assert sampler == (
        "save_weights_for_sampler",
        "final",
        {"user_metadata": METADATA},
    )
    assert outcome.path == "sampler://final"
    assert outcome.metrics == [{"loss:sum": 6.0}]


def test_a_failed_run_closes_as_errored() -> None:
    service = FakeTinkerService()
    adapter = TinkerAdapter(service)
    adapter.close(adapter.open("Qwen/Qwen3-8B", 8, TRAINING_ID), False)
    assert service.calls[-1] == ("close", "errored")


def test_without_a_service_one_is_built_tagged_with_the_training_id() -> None:
    service = TinkerAdapter().service(TRAINING_ID)
    assert isinstance(service, tinker.ServiceClient)
    # Tinker builds its session lazily, so this makes no request.
    assert service._user_metadata == METADATA
    assert service._display_name == f"introspection {TRAINING_ID}"
    assert TinkerAdapter(FakeTinkerService()).service(TRAINING_ID) is not None
