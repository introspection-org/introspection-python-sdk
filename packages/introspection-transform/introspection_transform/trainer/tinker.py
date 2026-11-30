"""The Tinker adapter (``pip install "introspection-transform[tinker]"``).

The service, the training run and the sampler weights carry the training id
in ``user_metadata``. The SDK reads ``TINKER_API_KEY`` (and ``TINKER_BASE_URL``)
itself.
"""

from __future__ import annotations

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

__all__ = ["TinkerAdapter", "TinkerSampler", "TinkerSession"]


@dataclass
class TinkerSession:
    service: Any
    client: Any
    metadata: dict[str, str]
    checkpoint: str | None = None


@dataclass(frozen=True)
class TinkerSampler:
    service: Any
    client: Any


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

    def evaluate(
        self, session: TinkerSession, batch: list[RenderedExample]
    ) -> dict[str, float]:
        return lora_forward(self._tinker.types, session.client, batch)

    def refs(self, session: TinkerSession) -> ProviderRefs:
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

    def save(self, session: TinkerSession, name: str) -> str:
        saved = session.client.save_weights_for_sampler(
            name, user_metadata=session.metadata
        )
        session.checkpoint = saved.result().path
        return session.checkpoint

    def close(self, session: TinkerSession, ok: bool) -> None:
        session.service.close("success" if ok else "errored").result()

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any = None,
    ) -> TinkerSampler:
        """A sampling client over ``model`` (a ``tinker://`` sampler path) or
        over ``base_model``; ``rank`` and ``tokenizer`` are unused."""
        service = self.service(training_id)
        client = service.create_sampling_client(
            model_path=model, base_model=None if model else base_model
        ).result()
        return TinkerSampler(service, client)

    def sample(
        self,
        sampler: TinkerSampler,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Sequence[int],
    ) -> Reply:
        types = self._tinker.types
        return Reply(
            sampler.client.sample(
                prompt=types.ModelInput.from_ints(prompt),
                num_samples=1,
                sampling_params=types.SamplingParams(
                    max_tokens=max_tokens,
                    temperature=0.0,
                    stop=list(stop_tokens),
                ),
            )
        )

    def close_sampler(self, sampler: TinkerSampler) -> None:
        sampler.service.close("success").result()
