"""The Tinker adapter, over an injected fake of the SDK's ``ServiceClient``.

The fake stands in for the network: it records each call and returns what
Tinker's SDK returns (futures of a training client, of a response with
``path`` or ``metrics``). ``Datum`` and ``AdamParams`` are the SDK's own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import tinker

from introspection_transform.trainer import (
    METADATA_KEY,
    ProviderRefs,
    TinkerAdapter,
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

METADATA = {METADATA_KEY: TRAINING_ID}


class FakeTinkerService:
    holder: Any = None

    def __init__(self) -> None:
        self.client = FakeTrainingClient()
        self.calls: list[tuple[str, Any]] = []

    def create_lora_training_client(self, **kwargs: Any) -> Future:
        self.calls.append(("create_lora_training_client", kwargs))
        return Future(self.client)

    def close(self, status: str) -> Future:
        self.calls.append(("close", status))
        return Future(None)

    def create_sampling_client(self, **kwargs: Any) -> Future:
        self.calls.append(("create_sampling_client", kwargs))
        return Future(self.sampler)

    @property
    def sampler(self) -> FakeTinkerSampler:
        if not hasattr(self, "_sampler"):
            self._sampler = FakeTinkerSampler()
        return self._sampler


@dataclass
class Sequence:
    tokens: list[int]


@dataclass
class Sampled:
    sequences: list[Sequence]


class FakeTinkerSampler:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def sample(self, **kwargs: Any) -> Future:
        self.calls.append(kwargs)
        return Future(Sampled([Sequence([ord("o"), ord("k"), 0])]))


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


def test_sampling_a_trained_checkpoint_on_tinker() -> None:
    service = FakeTinkerService()
    path = "tinker://run/sampler_weights/final"
    (prediction,) = sample(
        [row("hi", "ok")],
        TinkerAdapter(service),
        FakeTokenizer(),
        base_model="Qwen/Qwen3-8B",
        model=path,
        training_id=TRAINING_ID,
        stop_tokens=[0],
        max_tokens=32,
    )
    assert service.calls == [
        ("create_sampling_client", {"model_path": path, "base_model": None}),
        ("close", "success"),
    ]
    (call,) = service.sampler.calls
    assert isinstance(call["prompt"], tinker.types.ModelInput)
    assert call["sampling_params"] == tinker.types.SamplingParams(
        max_tokens=32, temperature=0.0, stop=[0]
    )
    assert call["num_samples"] == 1
    assert (prediction.text, prediction.clean) == ("ok", True)


def test_sampling_the_base_model_on_tinker() -> None:
    service = FakeTinkerService()
    adapter = TinkerAdapter(service)
    adapter.close_sampler(
        adapter.open_sampler("Qwen/Qwen3-8B", None, 8, TRAINING_ID)
    )
    assert service.calls[0] == (
        "create_sampling_client",
        {"model_path": None, "base_model": "Qwen/Qwen3-8B"},
    )


class FakeHolder:
    def __init__(self, session_id: str | None) -> None:
        self.session_id = session_id

    def get_session_id(self) -> str:
        assert self.session_id is not None, "no session"
        return self.session_id


def test_tinker_refs_name_the_session_model_and_checkpoint_and_evaluate_is_forward_only() -> (
    None
):
    service = FakeTinkerService()
    service.holder = FakeHolder("sess-1")
    service.client.model_id = "sess-1:train:0"
    adapter = TinkerAdapter(service)
    session = adapter.open("Qwen/Qwen3-8B", 8, TRAINING_ID)
    examples = [render_example(row("hi", "ok"), FakeTokenizer())]
    assert adapter.evaluate(session, examples) == {"loss:sum": 2.0}
    assert service.client.calls[0][0] == "forward"
    adapter.save(session, "final")
    assert adapter.refs(session) == ProviderRefs(
        session="sess-1", run_id="sess-1:train:0", checkpoint="sampler://final"
    )
    service.holder = FakeHolder(None)
    assert adapter.refs(session).session is None
