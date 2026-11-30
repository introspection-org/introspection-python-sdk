"""The Tinker adapter (``pip install "introspection-transform[tinker]"``).

The service, the training run and the sampler weights carry the training id
in ``user_metadata``. The SDK reads ``TINKER_API_KEY`` (and ``TINKER_BASE_URL``)
itself.
"""

from __future__ import annotations

from typing import Any

from introspection_transform.trainer.adapter import METADATA_KEY, ProviderRefs
from introspection_transform.trainer.extras import require
from introspection_transform.trainer.lora import (
    LoraAdapter,
    LoraSampler,
    LoraSession,
)

__all__ = ["TinkerAdapter"]


class TinkerAdapter(LoraAdapter):
    """Trains a LoRA adapter on Tinker.

    ``service`` is a ``tinker.ServiceClient``; without one, each session
    builds one named ``introspection <training id>``.
    """

    def __init__(self, service: Any = None) -> None:
        self._tinker = require("tinker", "tinker")
        super().__init__(self._tinker.types)
        self._service = service

    def service(self, training_id: str | None = None) -> Any:
        """The injected service, or a new one tagged with ``training_id``."""
        return self._service or self._tinker.ServiceClient(
            user_metadata={METADATA_KEY: training_id},
            display_name=f"introspection {training_id}",
        )

    def training_client(
        self, service: Any, base_model: str, rank: int, training_id: str
    ) -> Any:
        return service.create_lora_training_client(
            base_model=base_model,
            rank=rank,
            user_metadata={METADATA_KEY: training_id},
        ).result()

    def refs(self, session: LoraSession) -> ProviderRefs:
        """The Tinker session's id, the training model's id and the saved sampler path."""
        try:
            session_id = session.service.holder.get_session_id()
        except (AttributeError, AssertionError):
            session_id = None  # a fake, or a client with no session yet
        return ProviderRefs(
            session=session_id,
            run_id=getattr(session.client, "model_id", None),
            checkpoint=session.checkpoint,
        )

    def save_weights(self, session: LoraSession, name: str) -> Any:
        return session.client.save_weights_for_sampler(
            name, user_metadata={METADATA_KEY: session.training_id}
        )

    def close(self, session: LoraSession, ok: bool) -> None:
        session.service.close("success" if ok else "errored").result()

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
        """Over ``model`` (a ``tinker://`` sampler path) or ``base_model``;
        ``rank`` and ``tokenizer`` are unused."""
        return service.create_sampling_client(
            model_path=model, base_model=None if model else base_model
        ).result()

    def close_sampler(self, sampler: LoraSampler) -> None:
        sampler.service.close("success").result()
