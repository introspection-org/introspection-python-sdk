"""The Fireworks adapter (``pip install "introspection-transform[fireworks]"``).

It trains on Fireworks' serverless training surface. The service and the
training run carry the training id in ``user_metadata``; Fireworks sampler
weights take no metadata and are found through their session. The SDK reads
``FIREWORKS_API_KEY`` itself. ``close`` deletes the training session, which
frees its concurrent-run slot.

A session's checkpoints cannot be reached once the session is deleted, so
with ``output_model_id`` :meth:`FireworksAdapter.save` promotes the saved
weights to ``accounts/<account>/models/<output_model_id>`` first, and that
model is what the run returns. Without one, the run returns the session-only
sampler path, which is usable only until :meth:`FireworksAdapter.close`.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from introspection_transform.trainer.adapter import (
    METADATA_KEY,
    ProviderRefs,
    RenderedExample,
)
from introspection_transform.trainer.extras import require
from introspection_transform.trainer.lora import Reply, lora_forward, lora_step

__all__ = [
    "SERVERLESS_URL",
    "FireworksAdapter",
    "FireworksSampler",
    "FireworksSession",
    "PromotionError",
]

SERVERLESS_URL = "https://api.fireworks.ai/training/v1/serverless"
CONTROL_PLANE_URL = "https://api.fireworks.ai"


class PromotionError(RuntimeError):
    """The saved weights could not be promoted to a model."""


@dataclass
class FireworksSession:
    service: Any
    client: Any
    base_model: str
    checkpoint: str | None = None


@dataclass(frozen=True)
class FireworksSampler:
    session: FireworksSession
    client: Any


class FireworksAdapter:
    """Trains a LoRA adapter on Fireworks serverless training.

    ``service`` is a ``FiretitanServiceClient``; without one, :meth:`open`
    builds one on ``base_url``. ``output_model_id`` (1-63 lowercase letters,
    digits or hyphens) promotes the final weights to a model; ``platform``
    is the ``FireworksClient`` that promotes them, built from
    ``FIREWORKS_API_KEY`` when not given.
    """

    def __init__(
        self,
        service: Any = None,
        base_url: str = SERVERLESS_URL,
        *,
        output_model_id: str | None = None,
        platform: Any = None,
    ) -> None:
        self._sdk = require("fireworks.training.sdk", "fireworks")
        self._service = service
        self._base_url = base_url
        self._output_model_id = output_model_id
        self._platform = platform

    def open(
        self, base_model: str, rank: int, training_id: str
    ) -> FireworksSession:
        metadata = {METADATA_KEY: training_id}
        service = self.service(training_id)
        client = service.create_lora_training_client(
            base_model=base_model, rank=rank, user_metadata=metadata
        )
        return FireworksSession(service, client, base_model)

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

    def evaluate(
        self, session: FireworksSession, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return lora_forward(self._sdk, session.client, batch)

    def refs(self, session: FireworksSession) -> ProviderRefs:
        """The training session's name, the run's ``run-<hex>`` id and the saved sampler weights."""
        return ProviderRefs(
            session=getattr(session.service, "training_session_name", None),
            run_id=getattr(session.client, "run_id", None),
            checkpoint=session.checkpoint,
        )

    def save(self, session: FireworksSession, name: str) -> str:
        """Saves the weights for sampling; with ``output_model_id``, promotes
        them and returns the model's name.

        Raises:
            PromotionError: the session lists no promotable checkpoint named
                ``name``.
        """
        path = session.client.save_weights_for_sampler(name).result().path
        session.checkpoint = path
        if not self._output_model_id:
            return path
        platform = self._platform or self._sdk.FireworksClient(
            api_key=os.environ["FIREWORKS_API_KEY"],
            base_url=os.environ.get("FIREWORKS_BASE_URL", CONTROL_PLANE_URL),
        )
        session_name = session.service.training_session_name
        saved = [
            checkpoint
            for checkpoint in platform.list_training_session_checkpoints(
                session_name
            )
            if checkpoint.get("promotable")
            and name
            in (checkpoint.get("checkpointName") or checkpoint["name"])
        ]
        if not saved:
            raise PromotionError(
                f"{session_name} lists no promotable checkpoint named {name!r}"
            )
        latest = max(
            saved, key=lambda checkpoint: checkpoint.get("createTime", "")
        )
        model = platform.promote_session_checkpoint(
            name=latest["name"],
            output_model_id=self._output_model_id,
            base_model=session.base_model,
        )
        account = session_name.split("/")[1]
        return model.get("name") or (
            f"accounts/{account}/models/{self._output_model_id}"
        )

    def close(self, session: FireworksSession, ok: bool) -> None:
        try:
            session.service.delete_training_session()
        finally:
            session.service.close()

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any = None,
    ) -> FireworksSampler:
        """A LoRA session on ``base_model`` with ``model`` (a promoted
        ``accounts/<a>/models/<m>``) loaded into it, or untrained for the base
        model, and a sampler over a snapshot of its weights. ``rank`` must be
        the adapter's. The sampler needs ``tokenizer`` to send integer stop
        tokens: Fireworks' completions API takes stop strings."""
        session = self.open(base_model, rank, training_id)
        try:
            if model:
                session.client.load_adapter(model).result()
            path = (
                session.client.save_weights_for_sampler("sample").result().path
            )
            client = session.service.create_sampling_client(
                model_path=path, tokenizer=tokenizer
            )
        except BaseException:
            self.close(session, False)
            raise
        return FireworksSampler(session, client)

    def sample(
        self,
        sampler: FireworksSampler,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Sequence[int],
    ) -> Reply:
        return Reply(
            sampler.client.sample(
                prompt=self._sdk.ModelInput.from_ints(prompt),
                num_samples=1,
                sampling_params=self._sdk.SamplingParams(
                    max_tokens=max_tokens,
                    temperature=0.0,
                    stop=list(stop_tokens),
                ),
            )
        )

    def close_sampler(self, sampler: FireworksSampler) -> None:
        try:
            getattr(sampler.client, "close", lambda: None)()
        finally:
            self.close(sampler.session, True)
