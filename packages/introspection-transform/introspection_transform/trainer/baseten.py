"""The Baseten Loops adapter (``pip install "introspection-transform[baseten]"``).

A Loops run takes no metadata, so it is named ``introspection <training id>``.
The SDK reads ``BASETEN_API_KEY`` (and ``LOOPS_BASE_URL``) itself. It needs
Python 3.12 or later.
"""

from __future__ import annotations

from concurrent.futures import Future
from types import ModuleType
from typing import Any

from introspection_transform.trainer.adapter import ProviderRefs
from introspection_transform.trainer.extras import require
from introspection_transform.trainer.lora import (
    LoraAdapter,
    LoraSampler,
    LoraSession,
)

__all__ = ["BasetenAdapter", "LoopsTypes"]

DTYPES = {"target_tokens": "int64", "weights": "float32"}


class LoopsTypes:
    """``baseten.loops`` as :class:`~introspection_transform.trainer.lora.LoraAdapter`
    builds a batch with: Loops' ``Datum`` takes ``TensorData``, not the lists
    Tinker's and Fireworks' convert themselves."""

    def __init__(self, loops: ModuleType) -> None:
        self.ModelInput = loops.ModelInput
        self.AdamParams = loops.AdamParams
        self.SamplingParams = loops.SamplingParams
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


class BasetenAdapter(LoraAdapter):
    """Trains a LoRA adapter on Baseten Loops.

    ``service`` is a ``baseten.loops.ServiceClient``; without one, the first
    call builds one, which opens a Loops session. ``scope`` places the
    trainer and samplers: ``"serverless"`` or ``"dedicated"``; ``None``
    leaves it to ``BASETEN_LOOPS_SCOPE``, else Baseten.
    """

    def __init__(self, service: Any = None, scope: str | None = None) -> None:
        self._loops = require("baseten.loops", "baseten")
        super().__init__(LoopsTypes(self._loops))
        self._service = service
        self._scope = scope

    def service(self, training_id: str | None = None) -> Any:
        """The injected service, or the one this adapter built; a Loops
        service takes no training id."""
        if self._service is None:
            self._service = self._loops.ServiceClient()
        return self._service

    def training_client(
        self, service: Any, base_model: str, rank: int, training_id: str
    ) -> Any:
        """A LoRA run; Loops blocks until its trainer is ready."""
        return service.create_lora_training_client(
            base_model=base_model,
            rank=rank,
            name=f"introspection {training_id}",
            scope=self._scope,
        )

    def refs(self, session: LoraSession) -> ProviderRefs:
        """The Loops session, the run and the saved ``bt://`` sampler path."""
        return ProviderRefs(
            session=session.service.session_id,
            run_id=session.client.run_id,
            checkpoint=session.checkpoint,
        )

    def close(self, session: LoraSession, ok: bool) -> None:
        """Deactivates the run, which stops its billing, then closes the
        client; a Loops run has no succeeded or failed state to set."""
        try:
            session.client.deactivate()
        finally:
            session.client.close()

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
        """Over ``model`` (a ``bt://`` sampler path) or ``base_model``;
        ``rank``, ``training_id`` and ``tokenizer`` are unused."""
        return service.create_sampling_client(
            base_model=None if model else base_model,
            model_path=model,
            scope=self._scope,
        )

    def sampled(self, submitted: Any) -> Any:
        """Loops' ``sample`` returns once it is done: its response, as a future."""
        done: Future[Any] = Future()
        done.set_result(submitted)
        return done

    def close_sampler(self, sampler: LoraSampler) -> None:
        """Deactivates the sampler, which stops its billing, then closes it."""
        try:
            sampler.client.deactivate()
        finally:
            sampler.client.close()
