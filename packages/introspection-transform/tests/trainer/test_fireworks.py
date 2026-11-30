"""The Fireworks adapter, over an injected fake of ``FiretitanServiceClient``.

The fake stands in for the network: it records each call and returns what
the Fireworks training SDK returns (the training client itself, futures of a
response with ``path`` or ``metrics``). ``Datum`` and ``AdamParams`` are the
SDK's own.
"""

from __future__ import annotations

from typing import Any

import fireworks.training.sdk as sdk
import pytest

from introspection_transform.trainer import (
    METADATA_KEY,
    FireworksAdapter,
    train,
)

from .fakes import (
    TRAINING_ID,
    FakeTokenizer,
    FakeTrainingClient,
    assert_datums,
    row,
)


class FakeFireworksService:
    def __init__(self, *, delete_fails: bool = False) -> None:
        self.client = FakeTrainingClient()
        self.delete_fails = delete_fails
        self.calls: list[tuple[str, Any]] = []

    def create_lora_training_client(self, **kwargs: Any) -> FakeTrainingClient:
        self.calls.append(("create_lora_training_client", kwargs))
        return self.client

    def delete_training_session(self) -> None:
        self.calls.append(("delete_training_session", None))
        if self.delete_fails:
            raise RuntimeError("delete failed")

    def close(self) -> None:
        self.calls.append(("close", None))


def test_a_run_on_fireworks() -> None:
    service = FakeFireworksService()
    rows = [row("hi", "ok"), row("yo", "no")]
    base = "accounts/fireworks/models/qwen3-8b"
    outcome = train(
        rows,
        FireworksAdapter(service),
        FakeTokenizer(),
        base_model=base,
        training_id=TRAINING_ID,
        learning_rate=3e-5,
    )
    assert service.calls == [
        (
            "create_lora_training_client",
            {
                "base_model": base,
                "rank": 8,
                "user_metadata": {METADATA_KEY: TRAINING_ID},
            },
        ),
        ("delete_training_session", None),
        ("close", None),
    ]
    backward, optim, sampler = service.client.calls
    assert backward[2] == "cross_entropy"
    assert all(isinstance(datum, sdk.Datum) for datum in backward[1])
    assert_datums(backward[1], rows)
    assert optim[1] == sdk.AdamParams(learning_rate=3e-5)
    assert sampler == ("save_weights_for_sampler", "final", {})
    assert outcome.path == "sampler://final"


def test_close_closes_the_service_when_the_delete_fails() -> None:
    service = FakeFireworksService(delete_fails=True)
    adapter = FireworksAdapter(service)
    session = adapter.open(
        "accounts/fireworks/models/qwen3-8b", 8, TRAINING_ID
    )
    with pytest.raises(RuntimeError, match="delete failed"):
        adapter.close(session, False)
    assert service.calls[-1] == ("close", None)
