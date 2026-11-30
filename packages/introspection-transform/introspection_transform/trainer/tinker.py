"""The Tinker adapter (``pip install "introspection-transform[tinker]"``).

The service, the training run and the sampler weights carry the training id
in ``user_metadata``. The SDK reads ``TINKER_API_KEY`` (and ``TINKER_BASE_URL``)
itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from introspection_transform.trainer.adapter import (
    METADATA_KEY,
    RenderedExample,
)
from introspection_transform.trainer.extras import require
from introspection_transform.trainer.lora import lora_step

__all__ = ["TinkerAdapter", "TinkerSession"]


@dataclass(frozen=True)
class TinkerSession:
    service: Any
    client: Any
    metadata: dict[str, str]


class TinkerAdapter:
    """Trains a LoRA adapter on Tinker.

    ``service`` is a ``tinker.ServiceClient``; without one, :meth:`open`
    builds one named ``introspection <training id>``.
    """

    def __init__(self, service: Any = None) -> None:
        self._tinker = require("tinker", "tinker")
        self._service = service

    def open(
        self, base_model: str, rank: int, training_id: str
    ) -> TinkerSession:
        metadata = {METADATA_KEY: training_id}
        service = self.service(training_id)
        client = service.create_lora_training_client(
            base_model=base_model, rank=rank, user_metadata=metadata
        ).result()
        return TinkerSession(service, client, metadata)

    def service(self, training_id: str) -> Any:
        """The injected service, or a new one tagged with ``training_id``."""
        return self._service or self._tinker.ServiceClient(
            user_metadata={METADATA_KEY: training_id},
            display_name=f"introspection {training_id}",
        )

    def step(
        self,
        session: TinkerSession,
        batch: list[RenderedExample],
        learning_rate: float,
    ) -> dict[str, float]:
        return lora_step(
            self._tinker.types, session.client, batch, learning_rate
        )

    def save(self, session: TinkerSession, name: str) -> str:
        saved = session.client.save_weights_for_sampler(
            name, user_metadata=session.metadata
        )
        return saved.result().path

    def close(self, session: TinkerSession, ok: bool) -> None:
        session.service.close("success" if ok else "errored").result()
