"""The interface a provider implements, and the rendered example it trains on."""

from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, model_validator

__all__ = [
    "METADATA_KEY",
    "PreferenceAdapter",
    "ProviderRefs",
    "RenderedExample",
    "Session",
    "TrainingAdapter",
]

METADATA_KEY = "introspection_training_id"

Session = TypeVar("Session")


class RenderedExample(BaseModel):
    """One example as tokens, each weighted 1 when it is trained on, else 0."""

    model_config = ConfigDict(frozen=True)

    tokens: list[int]
    weights: list[float]

    @model_validator(mode="after")
    def _aligned(self) -> RenderedExample:
        if len(self.tokens) != len(self.weights):
            raise ValueError("tokens and weights differ in length")
        if len(self.tokens) < 2:
            raise ValueError("an example needs at least two tokens")
        return self


class ProviderRefs(BaseModel):
    """Where a run lives on the provider's side, for links and cleanup."""

    session: str | None = None
    """The provider's session: a Fireworks training session name, a Tinker session id."""
    run_id: str | None = None
    """The provider's training run: Fireworks' ``run-<hex>``, Tinker's model id."""
    checkpoint: str | None = None
    """The sampler weights the run saved, a session-scoped path."""


class TrainingAdapter(Protocol[Session]):
    """One provider's LoRA training calls, as :func:`train` makes them.

    Every provider object that takes metadata carries
    ``{"introspection_training_id": training_id}``.
    """

    def open(self, base_model: str, rank: int, training_id: str) -> Session:
        """A new LoRA training client on ``base_model``."""
        ...

    def step(
        self,
        session: Session,
        batch: list[RenderedExample],
        learning_rate: float,
    ) -> dict[str, float]:
        """One cross-entropy forward/backward and one Adam step; its metrics."""
        ...

    def evaluate(
        self, session: Session, batch: list[RenderedExample]
    ) -> dict[str, float]:
        """One cross-entropy forward pass, no backward pass or step; its metrics."""
        ...

    def save(self, session: Session, name: str) -> str:
        """Saves the weights for sampling; returns their path."""
        ...

    def refs(self, session: Session) -> ProviderRefs:
        """The session's provider ids, and its saved checkpoint once saved."""
        ...

    def close(self, session: Session, ok: bool) -> None:
        """Ends the session, as succeeded or failed."""
        ...


class PreferenceAdapter(TrainingAdapter[Session], Protocol[Session]):
    """A :class:`TrainingAdapter` that also reads the policy's log-probs, as
    :func:`~introspection_transform.trainer.train_dpo` needs.

    Its ``step`` takes any per-token weight, a negative one included.
    """

    def logprobs(
        self, session: Session, batch: list[RenderedExample]
    ) -> list[list[float]]:
        """Each example's log-prob of each target token, ``tokens[1:]``, from
        one forward pass with no backward pass or step."""
        ...
