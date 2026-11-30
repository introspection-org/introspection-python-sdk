"""LoRA SFT on ``introspection.training/v1`` rows, on Fireworks or Tinker.

:func:`train` renders each :func:`~introspection_transform.training.sft_row`
with the base model's chat template and drives one :class:`TrainingAdapter`:
:class:`FireworksAdapter` behind the ``fireworks`` extra or
:class:`TinkerAdapter` behind the ``tinker`` extra. Importing this package
needs neither; an adapter imports its SDK when it is built.
"""

from introspection_transform.trainer.adapter import (
    METADATA_KEY,
    RenderedExample,
    TrainingAdapter,
)
from introspection_transform.trainer.extras import ProviderExtraMissing
from introspection_transform.trainer.fireworks import FireworksAdapter
from introspection_transform.trainer.loop import TrainingRun, train
from introspection_transform.trainer.render import (
    ChatTokenizer,
    RenderError,
    render_example,
)
from introspection_transform.trainer.tinker import TinkerAdapter

__all__ = [
    "METADATA_KEY",
    "ChatTokenizer",
    "FireworksAdapter",
    "ProviderExtraMissing",
    "RenderError",
    "RenderedExample",
    "TinkerAdapter",
    "TrainingAdapter",
    "TrainingRun",
    "render_example",
    "train",
]
