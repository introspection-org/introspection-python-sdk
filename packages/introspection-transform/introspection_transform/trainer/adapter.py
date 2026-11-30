"""The interface a provider implements, and the rendered example it trains on."""

from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, model_validator

__all__ = ["METADATA_KEY", "RenderedExample", "Session", "TrainingAdapter"]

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

    def save(self, session: Session, name: str) -> str:
        """Saves the weights for sampling; returns their path."""
        ...

    def close(self, session: Session, ok: bool) -> None:
        """Ends the session, as succeeded or failed."""
        ...
