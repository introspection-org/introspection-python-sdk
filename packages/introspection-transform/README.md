# introspection-transform

GenAI spans to a [Harbor](https://github.com/laude-institute/harbor) ATIF
trajectory, and an ATIF trajectory back to the AG-UI messages that open a
run. It is the projection `introspection-sdk` uses, published on its own so
an eval adapter can read a conversation's spans without installing the SDK.

```bash
pip install introspection-transform
```

```python
from introspection_transform import (
    GenAiSpanList,
    atif_to_messages,
    sft_row,
    span_to_example,
    spans_to_atif,
)

spans = GenAiSpanList.model_validate_json(body).items
trajectory = spans_to_atif(spans, session_id="conv-1")
messages = atif_to_messages(trajectory, prompt="Continue the task")

# One annotated span as a training example; an item-detail read carries the whole history.
example = span_to_example(span, labels=["router-correct"])
row = sft_row(example)  # {"messages": [...]} for Fireworks or Tinker SFT
```

## Training

`introspection_transform.trainer` runs LoRA SFT on `introspection.training/v1`
SFT rows on Fireworks or Tinker. Each provider is an optional extra; neither
pulls in `torch`:

```bash
pip install "introspection-transform[tinker]"     # tinker
pip install "introspection-transform[fireworks]"  # fireworks-ai[training-sdk], transformers
```

```python
from transformers import AutoTokenizer

from introspection_transform import sft_row
from introspection_transform.trainer import TinkerAdapter, train

rows = [sft_row(example) for example in examples]
run = train(
    rows,
    TinkerAdapter(),  # or FireworksAdapter(); the SDK reads TINKER_API_KEY / FIREWORKS_API_KEY
    AutoTokenizer.from_pretrained("Qwen/Qwen3-8B"),
    base_model="Qwen/Qwen3-8B",  # Fireworks: accounts/fireworks/models/qwen3-8b
    training_id=training_id,     # stamped on provider objects as introspection_training_id
    lora_rank=8,
    epochs=1,
    batch_size=16,
    learning_rate=1e-4,
)
run.path  # the sampler weights: a tinker:// path, or a Fireworks snapshot
```

Each row is rendered with the base model's chat template: the tokens of the
trainable reply get weight 1, everything before it 0. The adapter then opens a
LoRA training client, sends each batch as `forward_backward(datums,
"cross_entropy")` and `optim_step(AdamParams(learning_rate))`, saves the
weights for sampling and closes the session (deleting it on Fireworks).
`TrainingAdapter` is the protocol each provider implements.

[tinker-cookbook](https://github.com/thinking-machines-lab/tinker-cookbook)
was the reference design (its supervised loop and its per-message
`trainable` weights). Neither it nor `tml-renderers`, its renderer layer, is a
dependency, since both import `torch`. Not mapped: DPO and RL (both need a
custom loss computed client-side in `torch`), checkpoint and resume, promoting
Fireworks weights to a model, sampling and evaluation.

## Layout

| Module | Holds |
| --- | --- |
| `introspection_transform.projection` | `spans_to_atif` and `AtifProjection`: a conversation's GenAI spans as one ATIF trajectory. |
| `introspection_transform.messages` | `atif_to_messages` and `AtifConversionError`: a trajectory as the `ag_ui.core` messages a run opens with. |
| `introspection_transform.trajectory` | The ATIF models the projection writes, at `ATIF_SCHEMA_VERSION`. |
| `introspection_transform.genai_span` | `GenAiSpan` and `GenAiSpanList`, the span a conversation read returns. |
| `introspection_transform.genai` | The OTel GenAI message and part models. |
| `introspection_transform.annotations` | `AnnotationState`, the annotation a span read can carry. |
| `introspection_transform.trainer` | `train` and the `TinkerAdapter` / `FireworksAdapter` behind the `tinker` / `fireworks` extras: LoRA SFT on `sft_row` rows. |
| `introspection_transform.training` | `span_to_example`: one span as an `introspection.training/v1` example (OpenAI chat messages with `trainable` on each, `tools`, an optional `rejected` reply), and its `sft_row` and `dpo_pair` views, which the Fireworks and Tinker training toolchains read. |

`introspection-sdk` re-exports each of these from its old module
(`introspection_sdk.atif`, `introspection_sdk.atif_messages`,
`introspection_sdk.schemas.atif`, `.genai`, `.genai_span`), so code that
imports them from the SDK keeps working.

## Development

```bash
uv sync --all-extras
uv run ruff format --check . && uv run ruff check .
uv run ty check introspection_transform tests
uv run pytest tests/ --cov=introspection_transform
uv run deptry .
npx --yes jscpd@5.4.1
```
