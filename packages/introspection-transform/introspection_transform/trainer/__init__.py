"""LoRA SFT on ``introspection.training/v1`` rows: Fireworks, Tinker, Loops.

:func:`train` renders each :func:`~introspection_transform.training.sft_row`
with the base model's chat template and drives one :class:`TrainingAdapter`:
:class:`FireworksAdapter`, :class:`TinkerAdapter` or :class:`BasetenAdapter`,
each behind the extra of its name (``fireworks``, ``tinker``, ``baseten``) and
each a :class:`LoraAdapter` that overrides only where its SDK differs.
:func:`sample` samples a base or trained model on the same rows through the
same adapters, with no deployment. Importing this package needs no extra; an
adapter imports its SDK when it is built.
"""

from introspection_transform.trainer.adapter import (
    METADATA_KEY,
    ProviderRefs,
    RenderedExample,
    TrainingAdapter,
)
from introspection_transform.trainer.baseten import BasetenAdapter
from introspection_transform.trainer.extras import ProviderExtraMissing
from introspection_transform.trainer.fireworks import (
    FireworksAdapter,
    PromotionError,
)
from introspection_transform.trainer.loop import (
    EvalLoss,
    StepReport,
    TrainingRun,
    train,
)
from introspection_transform.trainer.lora import (
    STEP_TIMEOUT_SECONDS,
    LoraAdapter,
    LoraSampler,
    LoraSession,
    ProviderStalledError,
)
from introspection_transform.trainer.render import (
    ChatTokenizer,
    RenderError,
    chat_message,
    generation_stop_tokens,
    render_example,
)
from introspection_transform.trainer.sample import (
    Prediction,
    SamplingAdapter,
    prompt_tokens,
    reply_text,
    sample,
)
from introspection_transform.trainer.tinker import TinkerAdapter

__all__ = [
    "METADATA_KEY",
    "BasetenAdapter",
    "ChatTokenizer",
    "EvalLoss",
    "FireworksAdapter",
    "LoraAdapter",
    "LoraSampler",
    "LoraSession",
    "Prediction",
    "PromotionError",
    "ProviderRefs",
    "ProviderExtraMissing",
    "ProviderStalledError",
    "RenderError",
    "RenderedExample",
    "STEP_TIMEOUT_SECONDS",
    "SamplingAdapter",
    "StepReport",
    "TinkerAdapter",
    "TrainingAdapter",
    "TrainingRun",
    "chat_message",
    "generation_stop_tokens",
    "prompt_tokens",
    "render_example",
    "reply_text",
    "sample",
    "train",
]
