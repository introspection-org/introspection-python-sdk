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
    PromotionError,
    ProviderRefs,
    render_example,
    sample,
    train,
)

from .fakes import (
    TRAINING_ID,
    FakeTokenizer,
    FakeTrainingClient,
    Future,
    assert_datums,
    row,
)

SESSION = "accounts/acme/trainingSessions/ts-1"
BASE = "accounts/fireworks/models/qwen3-8b"


class FakeFireworksTrainingClient(FakeTrainingClient):
    def load_adapter(self, adapter_path: str) -> Future:
        self.calls.append(("load_adapter", adapter_path, None))
        return Future(None)


class FakeFireworksSampler:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def sample(self, **kwargs: Any) -> Future:
        self.calls.append(kwargs)
        return Future(
            type(
                "Sampled",
                (),
                {"sequences": [type("Seq", (), {"tokens": [ord("o"), 0]})()]},
            )()
        )

    def close(self) -> None:
        self.calls.append({"close": True})


class FakeFireworksService:
    training_session_name = SESSION

    def __init__(
        self, *, delete_fails: bool = False, sampler_fails: bool = False
    ) -> None:
        self.client = FakeFireworksTrainingClient()
        self.sampler = FakeFireworksSampler()
        self.delete_fails = delete_fails
        self.sampler_fails = sampler_fails
        self.calls: list[tuple[str, Any]] = []

    def create_sampling_client(self, **kwargs: Any) -> FakeFireworksSampler:
        self.calls.append(("create_sampling_client", kwargs))
        if self.sampler_fails:
            raise RuntimeError("no sampler")
        return self.sampler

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


class FakePlatform:
    """``FireworksClient``: lists a session's checkpoints and promotes one."""

    def __init__(self, checkpoints: list[dict[str, Any]]) -> None:
        self.checkpoints = checkpoints
        self.calls: list[tuple[str, Any]] = []

    def list_training_session_checkpoints(
        self, name: str
    ) -> list[dict[str, Any]]:
        self.calls.append(("list", name))
        return self.checkpoints

    def promote_session_checkpoint(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("promote", kwargs))
        return {"name": f"accounts/acme/models/{kwargs['output_model_id']}"}


def test_a_run_promotes_its_weights_before_the_session_is_deleted() -> None:
    service = FakeFireworksService()
    platform = FakePlatform(
        [
            {
                "name": f"{SESSION}/checkpoints/run-1-final-a",
                "promotable": True,
                "createTime": "1",
            },
            {
                "name": f"{SESSION}/checkpoints/run-1-final-b",
                "promotable": True,
                "createTime": "2",
            },
            {
                "name": f"{SESSION}/checkpoints/run-1-step-3",
                "promotable": True,
                "createTime": "3",
            },
            {
                "name": f"{SESSION}/checkpoints/run-1-final-dcp",
                "promotable": False,
                "createTime": "4",
            },
        ]
    )
    outcome = train(
        [row("hi", "ok")],
        FireworksAdapter(
            service, output_model_id="router-1", platform=platform
        ),
        FakeTokenizer(),
        base_model=BASE,
        training_id=TRAINING_ID,
    )
    assert platform.calls == [
        ("list", SESSION),
        (
            "promote",
            {
                "name": f"{SESSION}/checkpoints/run-1-final-b",
                "output_model_id": "router-1",
                "base_model": BASE,
            },
        ),
    ]
    assert outcome.path == "accounts/acme/models/router-1"
    assert service.calls[-2:] == [
        ("delete_training_session", None),
        ("close", None),
    ]


class NamelessPlatform(FakePlatform):
    """A promotion whose response carries no model name."""

    def promote_session_checkpoint(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("promote", kwargs))
        return {}


def test_a_model_name_is_built_when_promotion_returns_none() -> None:
    platform = NamelessPlatform(
        [{"checkpointName": "final", "name": "c", "promotable": True}]
    )
    adapter = FireworksAdapter(
        FakeFireworksService(), output_model_id="m-1", platform=platform
    )
    session = adapter.open(BASE, 8, TRAINING_ID)
    assert adapter.save(session, "final") == "accounts/acme/models/m-1"


def test_no_promotable_checkpoint_fails_the_run() -> None:
    service = FakeFireworksService()
    adapter = FireworksAdapter(
        service, output_model_id="router-1", platform=FakePlatform([])
    )
    with pytest.raises(
        PromotionError, match="no promotable checkpoint named 'final'"
    ):
        train(
            [row("hi", "ok")],
            adapter,
            FakeTokenizer(),
            base_model=BASE,
            training_id=TRAINING_ID,
        )
    assert service.calls[-2:] == [
        ("delete_training_session", None),
        ("close", None),
    ]


def test_sampling_a_promoted_adapter_on_fireworks() -> None:
    service = FakeFireworksService()
    (prediction,) = sample(
        [row("hi", "ok")],
        FireworksAdapter(service),
        FakeTokenizer(),
        base_model=BASE,
        model="accounts/acme/models/router-1",
        training_id=TRAINING_ID,
        stop_tokens=[0],
        max_tokens=16,
    )
    load, save = service.client.calls
    assert load == ("load_adapter", "accounts/acme/models/router-1", None)
    assert save == ("save_weights_for_sampler", "sample", {})
    model_path, tokenizer = service.calls[1][1].values()
    assert model_path == "sampler://sample"
    assert hasattr(tokenizer, "apply_chat_template")
    (call, closed) = service.sampler.calls
    assert isinstance(call["prompt"], sdk.ModelInput)
    assert call["sampling_params"] == sdk.SamplingParams(
        max_tokens=16, temperature=0.0, stop=[0]
    )
    assert closed == {"close": True}
    assert service.calls[-2:] == [
        ("delete_training_session", None),
        ("close", None),
    ]
    assert (prediction.text, prediction.clean) == ("o", True)


def test_sampling_the_base_model_loads_no_adapter() -> None:
    service = FakeFireworksService()
    adapter = FireworksAdapter(service)
    adapter.close_sampler(adapter.open_sampler(BASE, None, 8, TRAINING_ID))
    assert [call[0] for call in service.client.calls] == [
        "save_weights_for_sampler"
    ]


def test_a_sampler_that_fails_to_open_closes_its_session() -> None:
    service = FakeFireworksService(sampler_fails=True)
    with pytest.raises(RuntimeError, match="no sampler"):
        FireworksAdapter(service).open_sampler(BASE, None, 8, TRAINING_ID)
    assert service.calls[-2:] == [
        ("delete_training_session", None),
        ("close", None),
    ]


class FakeRunClient(FakeFireworksTrainingClient):
    run_id = "run-abc"


def test_fireworks_refs_name_the_session_run_and_checkpoint_and_evaluate_is_forward_only() -> (
    None
):
    service = FakeFireworksService()
    service.client = FakeRunClient()
    adapter = FireworksAdapter(service)
    session = adapter.open(BASE, 8, TRAINING_ID)
    assert adapter.refs(session).checkpoint is None
    examples = [render_example(row("hi", "ok"), FakeTokenizer())]
    assert adapter.evaluate(session, examples) == {"loss:sum": 2.0}
    (forward,) = service.client.calls
    assert forward[0] == "forward" and forward[2] == "cross_entropy"
    adapter.save(session, "final")
    assert adapter.refs(session) == ProviderRefs(
        session=SESSION, run_id="run-abc", checkpoint="sampler://final"
    )
