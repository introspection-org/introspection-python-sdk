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
from introspection_transform.trainer import (
    FireworksAdapter,
    TinkerAdapter,
    generation_stop_tokens,
    sample,
    train,
)

rows = [sft_row(example) for example in examples]
tokenizer = AutoTokenizer.from_pretrained("zai-org/GLM-5.3-Flash")
stops = generation_stop_tokens("zai-org/GLM-5.3-Flash")
adapter = FireworksAdapter(
    output_model_id=f"router-{training_id}"
)  # or TinkerAdapter()
run = train(
    rows,
    adapter,  # the SDK reads FIREWORKS_API_KEY / TINKER_API_KEY
    tokenizer,
    base_model="accounts/fireworks/models/glm-5p3-flash",  # Tinker: zai-org/GLM-5.3-Flash:peft:262144
    training_id=training_id,  # stamped on provider objects as introspection_training_id
    stop_tokens=stops,
    lora_rank=8,
    epochs=1,
    batch_size=16,
    learning_rate=1e-4,
)
run.path  # accounts/<account>/models/router-<id> on Fireworks; a tinker:// path on Tinker

predictions = sample(
    holdout_rows,
    adapter,
    tokenizer,
    base_model="accounts/fireworks/models/glm-5p3-flash",
    model=run.path,  # None samples the base model
    stop_tokens=stops,
)
[(p.text, p.reference, p.clean) for p in predictions]  # score them your way
```

Each row is rendered with the base model's chat template: the tokens of the
trainable reply get weight 1, everything before it 0. With `stop_tokens` (the
model's generation `eos_token_id` list), the trained reply ends right after its
first stop token, so the model learns to stop where the server stops it. Chat
templates disagree there: Qwen's writes a newline after `<|im_end|>`, and GLM's
ends the reply with no stop token at all (the next turn's `<|user|>` ends it),
so without `stop_tokens` a GLM model never learns to stop. With them, rendering
matched the Fireworks and Tinker cookbooks' renderers token for token on Muse
Glimmer 30B, GLM 5.3 Flash, Inkling 2 Mini and Qwen3-8B.

The adapter then opens a LoRA training client, sends each batch as
`forward_backward(datums, "cross_entropy")` and `optim_step(AdamParams(learning_rate))`,
saves the weights for sampling and closes the session (deleting it on
Fireworks). A Fireworks session's checkpoints are unreachable once it is
deleted, so with `output_model_id` the adapter promotes the final weights to a
model first, and the run returns that model. `TrainingAdapter` is the protocol
each provider implements.

`sample` samples a base or trained model on the same rows, with no deployment,
through `SamplingAdapter`, which both adapters also implement: Tinker samples a
`tinker://` path directly; Fireworks loads a promoted adapter into a LoRA session
and samples a snapshot of it. Replies are cut at the first stop token, and a
leading reasoning block is dropped; pass `parse` for a model that needs more.

[tinker-cookbook](https://github.com/thinking-machines-lab/tinker-cookbook)
was the reference design (its supervised loop and its per-message
`trainable` weights). Neither it nor `tml-renderers`, its renderer layer, is a
dependency, since both import `torch`. Not mapped: DPO and RL (both need a
custom loss computed client-side in `torch`), and checkpoint and resume.

## Layout

| Module | Holds |
| --- | --- |
| `introspection_transform.projection` | `spans_to_atif` and `AtifProjection`: a conversation's GenAI spans as one ATIF trajectory. |
| `introspection_transform.messages` | `atif_to_messages` and `AtifConversionError`: a trajectory as the `ag_ui.core` messages a run opens with. |
| `introspection_transform.trajectory` | The ATIF models the projection writes, at `ATIF_SCHEMA_VERSION`. |
| `introspection_transform.genai_span` | `GenAiSpan` and `GenAiSpanList`, the span a conversation read returns. |
| `introspection_transform.genai` | The OTel GenAI message and part models. |
| `introspection_transform.annotations` | `AnnotationState`, the annotation a span read can carry. |
| `introspection_transform.trainer` | `train`, `sample` and the `TinkerAdapter` / `FireworksAdapter` behind the `tinker` / `fireworks` extras: LoRA SFT on `sft_row` rows, and sampling a base or trained model on them. |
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
