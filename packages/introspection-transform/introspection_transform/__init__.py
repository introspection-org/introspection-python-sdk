"""GenAI spans → an ATIF trajectory, an ATIF trajectory → run messages, a span → a training example, and back."""

from introspection_transform.genai_span import GenAiSpan, GenAiSpanList
from introspection_transform.importing import ImportedChat, example_to_chat
from introspection_transform.messages import (
    AtifConversionError,
    atif_to_messages,
)
from introspection_transform.projection import AtifProjection, spans_to_atif
from introspection_transform.training import (
    TRAINING_FORMAT,
    TrainingConversionError,
    TrainingExample,
    TrainingMessage,
    TrainingMetadata,
    TrainingSource,
    dpo_pair,
    preference_sides,
    sft_row,
    span_to_example,
)
from introspection_transform.trajectory import (
    ATIF_SCHEMA_VERSION,
    AtifTrajectory,
)

__all__ = [
    "ATIF_SCHEMA_VERSION",
    "TRAINING_FORMAT",
    "AtifConversionError",
    "AtifProjection",
    "AtifTrajectory",
    "GenAiSpan",
    "GenAiSpanList",
    "ImportedChat",
    "TrainingConversionError",
    "TrainingExample",
    "TrainingMessage",
    "TrainingMetadata",
    "TrainingSource",
    "atif_to_messages",
    "dpo_pair",
    "example_to_chat",
    "preference_sides",
    "sft_row",
    "span_to_example",
    "spans_to_atif",
]
