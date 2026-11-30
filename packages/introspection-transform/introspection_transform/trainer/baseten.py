"""The Baseten Loops adapter (``pip install "introspection-transform[baseten]"``).

A Loops run takes no metadata, so it is named ``introspection <training id>``.
The SDK reads ``BASETEN_API_KEY`` (and ``LOOPS_BASE_URL``) itself. It needs
Python 3.12 or later.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from types import ModuleType
from typing import Any

from introspection_transform.trainer.adapter import (
    ProviderRefs,
    RenderedExample,
)
from introspection_transform.trainer.extras import require
from introspection_transform.trainer.lora import Reply, lora_forward, lora_step

__all__ = ["BasetenAdapter", "BasetenSampler", "BasetenSession", "LoopsTypes"]

DTYPES = {"target_tokens": "int64", "weights": "float32"}


class LoopsTypes:
    """``baseten.loops`` as :mod:`~introspection_transform.trainer.lora`
    builds a batch with: Loops' ``Datum`` takes ``TensorData``, not the lists
    Tinker's and Fireworks' convert themselves."""

    def __init__(self, loops: ModuleType) -> None:
        self.ModelInput = loops.ModelInput
        self.AdamParams = loops.AdamParams
        self.Datum = self._datum
        self._loops = loops

    def _datum(
        self, model_input: Any, loss_fn_inputs: dict[str, list[Any]]
    ) -> Any:
        return self._loops.Datum(
            model_input=model_input,
            loss_fn_inputs={
                key: self._loops.TensorData.from_list(values, DTYPES[key])
                for key, values in loss_fn_inputs.items()
            },
        )


@dataclass
class BasetenSession:
    service: Any
    client: Any
    checkpoint: str | None = None


@dataclass(frozen=True)
class BasetenSampler:
    client: Any


class BasetenAdapter:
    """Trains a LoRA adapter on Baseten Loops.

    ``service`` is a ``baseten.loops.ServiceClient``; without one, the first
    call builds one, which opens a Loops session. ``scope`` places the
    trainer and samplers: ``"serverless"`` or ``"dedicated"``; ``None``
    leaves it to ``BASETEN_LOOPS_SCOPE``, else Baseten.
    """

    def __init__(self, service: Any = None, scope: str | None = None) -> None:
        self._loops = require("baseten.loops", "baseten")
        self._types = LoopsTypes(self._loops)
        self._service = service
        self._scope = scope

    def service(self) -> Any:
        """The injected service, or the one this adapter built."""
        if self._service is None:
            self._service = self._loops.ServiceClient()
        return self._service

    def open(
        self, base_model: str, rank: int, training_id: str
    ) -> BasetenSession:
        """A LoRA run; Loops blocks until its trainer is ready."""
        service = self.service()
        client = service.create_lora_training_client(
            base_model=base_model,
            rank=rank,
            name=f"introspection {training_id}",
            scope=self._scope,
        )
        return BasetenSession(service, client)

    def step(
        self,
        session: BasetenSession,
        batch: list[RenderedExample],
        learning_rate: float,
    ) -> dict[str, float]:
        return lora_step(self._types, session.client, batch, learning_rate)

    def evaluate(
        self, session: BasetenSession, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return lora_forward(self._types, session.client, batch)

    def refs(self, session: BasetenSession) -> ProviderRefs:
        """The Loops session, the run and the saved sampler path."""
        return ProviderRefs(
            session=session.service.session_id,
            run_id=session.client.run_id,
            checkpoint=session.checkpoint,
        )

    def save(self, session: BasetenSession, name: str) -> str:
        """Saves the sampler weights; returns their ``bt://`` path."""
        saved = session.client.save_weights_for_sampler(name)
        session.checkpoint = saved.result().path
        return session.checkpoint

    def close(self, session: BasetenSession, ok: bool) -> None:
        """Deactivates the run, which stops its billing, then closes the
        client; a Loops run has no succeeded or failed state to set."""
        try:
            session.client.deactivate()
        finally:
            session.client.close()

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any = None,
    ) -> BasetenSampler:
        """A sampler over ``model`` (a ``bt://`` sampler path) or over
        ``base_model``; ``rank``, ``training_id`` and ``tokenizer`` are
        unused."""
        return BasetenSampler(
            self.service().create_sampling_client(
                base_model=None if model else base_model,
                model_path=model,
                scope=self._scope,
            )
        )

    def sample(
        self,
        sampler: BasetenSampler,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Sequence[int],
    ) -> Reply:
        """One greedy sample; Loops' ``sample`` returns once it is done."""
        done: Future[Any] = Future()
        done.set_result(
            sampler.client.sample(
                prompt=self._loops.ModelInput.from_ints(prompt),
                num_samples=1,
                sampling_params=self._loops.SamplingParams(
                    max_tokens=max_tokens,
                    temperature=0.0,
                    stop=list(stop_tokens),
                ),
            )
        )
        return Reply(done)

    def close_sampler(self, sampler: BasetenSampler) -> None:
        """Deactivates the sampler, which stops its billing, then closes it."""
        try:
            sampler.client.deactivate()
        finally:
            sampler.client.close()
