"""GenAI spans → an ATIF trajectory, an ATIF trajectory → run messages, and a span → a training example."""

from introspection_atif.genai_span import GenAiSpan, GenAiSpanList
from introspection_atif.messages import AtifConversionError, atif_to_messages
from introspection_atif.projection import AtifProjection, spans_to_atif
from introspection_atif.training import (
    TRAINING_FORMAT,
    TrainingConversionError,
    TrainingExample,
    TrainingMessage,
    TrainingMetadata,
    TrainingSource,
    dpo_pair,
    sft_row,
    span_to_example,
)
from introspection_atif.trajectory import ATIF_SCHEMA_VERSION, AtifTrajectory

__all__ = [
    "ATIF_SCHEMA_VERSION",
    "TRAINING_FORMAT",
    "AtifConversionError",
    "AtifProjection",
    "AtifTrajectory",
    "GenAiSpan",
    "GenAiSpanList",
    "TrainingConversionError",
    "TrainingExample",
    "TrainingMessage",
    "TrainingMetadata",
    "TrainingSource",
    "atif_to_messages",
    "dpo_pair",
    "sft_row",
    "span_to_example",
    "spans_to_atif",
]
