"""LoRA SFT and DPO on ``introspection.training/v1`` rows: Fireworks, Tinker, Loops.

:func:`train` renders each :func:`~introspection_transform.training.sft_row`
with the base model's chat template and drives one :class:`TrainingAdapter`:
:class:`FireworksAdapter`, :class:`TinkerAdapter` or :class:`BasetenAdapter`,
each behind the extra of its name (``fireworks``, ``tinker``, ``baseten``) and
each a :class:`LoraAdapter` that overrides only where its SDK differs.
:func:`sample` samples a base or trained model on the same rows through the
same adapters, with no deployment. :func:`train_dpo` trains on preference
rows through the same adapters' log-probs and steps. :func:`train_stages` runs them in order in
one session, so DPO follows SFT from the SFT weights. Importing this package needs no extra; an
adapter imports its SDK when it is built.
"""

from introspection_transform.trainer.adapter import (
    METADATA_KEY,
    PreferenceAdapter,
    ProviderRefs,
    RenderedExample,
    TrainingAdapter,
)
from introspection_transform.trainer.baseten import BasetenAdapter
from introspection_transform.trainer.dpo import (
    PreferencePair,
    dpo_pair_loss,
    render_pair,
    train_dpo,
)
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
from introspection_transform.trainer.stages import (
    Stage,
    StagedRun,
    StageRun,
    base_pairs,
    reply_pairs,
    stage_rows,
    train_stages,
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
    "PreferenceAdapter",
    "PreferencePair",
    "PromotionError",
    "ProviderRefs",
    "ProviderExtraMissing",
    "ProviderStalledError",
    "RenderError",
    "RenderedExample",
    "STEP_TIMEOUT_SECONDS",
    "SamplingAdapter",
    "Stage",
    "StageRun",
    "StagedRun",
    "StepReport",
    "TinkerAdapter",
    "TrainingAdapter",
    "TrainingRun",
    "chat_message",
    "dpo_pair_loss",
    "generation_stop_tokens",
    "prompt_tokens",
    "render_example",
    "render_pair",
    "reply_text",
    "sample",
    "train",
    "train_dpo",
    "train_stages",
    "base_pairs",
    "reply_pairs",
    "stage_rows",
]
