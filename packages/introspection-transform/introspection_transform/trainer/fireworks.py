"""The Fireworks adapter (``pip install "introspection-transform[fireworks]"``).

It trains on Fireworks' serverless training surface. The service and the
training run carry the training id in ``user_metadata``; Fireworks sampler
weights take no metadata and are found through their session. The SDK reads
``FIREWORKS_API_KEY`` itself. ``close`` deletes the training session, which
frees its concurrent-run slot.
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

__all__ = ["SERVERLESS_URL", "FireworksAdapter", "FireworksSession"]

SERVERLESS_URL = "https://api.fireworks.ai/training/v1/serverless"


@dataclass(frozen=True)
class FireworksSession:
    service: Any
    client: Any


class FireworksAdapter:
    """Trains a LoRA adapter on Fireworks serverless training.

    ``service`` is a ``FiretitanServiceClient``; without one, :meth:`open`
    builds one on ``base_url``.
    """

    def __init__(
        self, service: Any = None, base_url: str = SERVERLESS_URL
    ) -> None:
        self._sdk = require("fireworks.training.sdk", "fireworks")
        self._service = service
        self._base_url = base_url

    def open(
        self, base_model: str, rank: int, training_id: str
    ) -> FireworksSession:
        metadata = {METADATA_KEY: training_id}
        service = self.service(training_id)
        client = service.create_lora_training_client(
            base_model=base_model, rank=rank, user_metadata=metadata
        )
        return FireworksSession(service, client)

    def service(self, training_id: str) -> Any:
        """The injected service, or a new one tagged with ``training_id``.

        Building one connects to Fireworks.
        """
        return self._service or self._sdk.FiretitanServiceClient(
            base_url=self._base_url,
            user_metadata={METADATA_KEY: training_id},
        )

    def step(
        self,
        session: FireworksSession,
        batch: list[RenderedExample],
        learning_rate: float,
    ) -> dict[str, float]:
        return lora_step(self._sdk, session.client, batch, learning_rate)

    def save(self, session: FireworksSession, name: str) -> str:
        return session.client.save_weights_for_sampler(name).result().path

    def close(self, session: FireworksSession, ok: bool) -> None:
        try:
            session.service.delete_training_session()
        finally:
            session.service.close()
