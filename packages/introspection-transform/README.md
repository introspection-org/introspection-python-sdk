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
SFT rows on Fireworks, Tinker or Baseten Loops. Each provider is an optional
extra; none pulls in `torch`:

```bash
pip install "introspection-transform[tinker]"     # tinker
pip install "introspection-transform[fireworks]"  # fireworks-ai[training-sdk], transformers
pip install "introspection-transform[baseten]"    # baseten-loops (Python 3.12+), transformers
```

```python
from transformers import AutoTokenizer

from introspection_transform import sft_row
from introspection_transform.trainer import (
    BasetenAdapter,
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
)  # or TinkerAdapter(), or BasetenAdapter()
run = train(
    rows,
    adapter,  # the SDK reads FIREWORKS_API_KEY / TINKER_API_KEY / BASETEN_API_KEY
    tokenizer,
    base_model="accounts/fireworks/models/glm-5p3-flash",  # Tinker: zai-org/GLM-5.3-Flash:peft:262144
    training_id=training_id,  # stamped on provider objects as introspection_training_id
    stop_tokens=stops,
    lora_rank=8,
    epochs=1,
    batch_size=16,
    learning_rate=1e-4,
)
run.path  # accounts/<account>/models/router-<id> on Fireworks; a tinker:// or bt:// path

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

### DPO

`train_dpo` trains on preference rows: a row's `messages` end in the
preferred answer, and `rejected` holds the other. `rejected` starting with an
assistant message replaces the final answer, so both share one history; one
starting with a system or user message is the other attempt's whole
conversation. Only `trainable` tokens are compared: the final answer unless a
row marks more.

```python
from introspection_transform.trainer import train_dpo

pairs = [
    {
        "messages": [
            {
                "role": "user",
                "content": "Can I train with RL yet?",
                "trainable": False,
            },
            {
                "role": "assistant",
                "content": "Not yet: SFT runs today.",
                "trainable": True,
            },
        ],
        "rejected": [
            {"role": "assistant", "content": "Yes, set train.method: rl."}
        ],
    },
]
run = train_dpo(
    pairs,
    adapter,
    tokenizer,
    base_model="accounts/fireworks/models/glm-5p3-flash",
    training_id=training_id,
    stop_tokens=stops,
    beta=0.1,
    batch_size=8,  # pairs
    learning_rate=1e-5,
)
run.metrics[-1]  # loss, pref_accuracy, margin, chosen_logp, rejected_logp
```

No provider computes the DPO loss: each step reads the policy's log-probs
with a forward pass, then takes a cross-entropy step whose token weights are
the loss's gradient, negative on the rejected side. The provider must accept
a negative weight. The reference log-probs are read once, before the first
step, while the new LoRA adapter is still the base model.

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
each provider implements. The three SDKs are shaped like Tinker's, so each
adapter is a `LoraAdapter`: the base sends the batches, saves the weights and
samples, and a provider overrides only where its SDK differs, such as how a run
starts and is tagged, which ids it reports, and how it closes.

`sample` samples a base or trained model on the same rows, with no deployment,
through `SamplingAdapter`, which every adapter also implements: Tinker samples a
`tinker://` path and Loops a `bt://` path directly; Fireworks loads a promoted
adapter into a LoRA session and samples a snapshot of it. Replies are cut at the first stop token, and a
leading reasoning block is dropped; pass `parse` for a model that needs more.

[tinker-cookbook](https://github.com/thinking-machines-lab/tinker-cookbook)
was the reference design (its supervised loop and its per-message
`trainable` weights). Neither it nor `tml-renderers`, its renderer layer, is a
dependency, since both import `torch`. Not mapped: DPO and RL (both need a
custom loss computed client-side in `torch`), and checkpoint and resume.

### Stages

`train_stages` runs `train` and `train_dpo` in order in one provider session,
so a DPO stage after SFT starts from the SFT weights and takes them as its
reference. Rows split by `rejected`: SFT trains on rows without one when a DPO
stage follows, DPO on rows with one. Each earlier stage saves its weights as
`stage-<n>`, the last as `final`, and steps are numbered across stages.

```python
from introspection_transform.trainer import (
    Stage,
    TinkerAdapter,
    generation_stop_tokens,
    train_stages,
)

run = train_stages(
    rows,                         # your posts as replies, any pairs beside them
    TinkerAdapter(),
    tokenizer,
    [
        Stage(method="sft", epochs=2),
        Stage(method="dpo", rejected="base", beta=0.07, learning_rate=1.5e-5),
    ],
    base_model="thinkingmachines/Inkling-2-Mini:peft:65536:free",
    training_id="voice-1",
    lora_rank=32,
    stop_tokens=generation_stop_tokens(tokenizer),
    sampler=TinkerAdapter(),
)
```

`rejected="base"` also pairs every row without `rejected` against the base
model's own reply to its prompt, sampled once before the session opens: the
row's reply is preferred, so DPO moves the model away from its default where
real writing says it should. A reply that echoes the row's, or does not end, is
dropped.

`rejected="policy"` pairs each row against the reply of the weights the stage
starts from, sampled as it starts: after SFT, the tuned model's own, so DPO
learns from the model's current mistakes (on-policy DPO). A reply that does not
end is kept, since a model that runs on is what those pairs teach.

### Baseten Loops

`BasetenAdapter(service=None, scope=None)` trains on
[Baseten Loops](https://www.baseten.co/) through `baseten-loops`, which needs
Python 3.12 or later. Loops takes no metadata on a run, so the run is named
`introspection <training id>`, and `run.refs` carries Loops' session and run
ids. `scope` is `"serverless"` (Baseten's shared capacity) or `"dedicated"`
(the run's own deployment); `None` leaves it to `BASETEN_LOOPS_SCOPE`, else
Baseten. Closing a run, or a sampler, deactivates it first, which stops its
billing; the saved `bt://loops:<run>/sampler_weights/<name>` weights remain.
The `baseten-loops[tinker]` extra is not used: it installs a `tinker` module
that would shadow the real one.

The recipe's target model is GLM-5.3-Flash: `base_model="zai-org/GLM-5.3-Flash"`,
with the `zai-org/GLM-5.3-Flash` tokenizer. Baseten's own GLM-5.3-Flash
renderers only add image parts; text renders with the standard GLM-5.3 chat
template, so the chat-template render above applies.
`ServiceClient().get_server_capabilities()` lists the models a workspace can
train. Loops supports DPO and RL with built-in losses (`dpo`, `ppo`,
`importance_sampling` and others), but this adapter maps only SFT so far.

## Layout

| Module | Holds |
| --- | --- |
| `introspection_transform.projection` | `spans_to_atif` and `AtifProjection`: a conversation's GenAI spans as one ATIF trajectory. |
| `introspection_transform.messages` | `atif_to_messages` and `AtifConversionError`: a trajectory as the `ag_ui.core` messages a run opens with. |
| `introspection_transform.trajectory` | The ATIF models the projection writes, at `ATIF_SCHEMA_VERSION`. |
| `introspection_transform.genai_span` | `GenAiSpan` and `GenAiSpanList`, the span a conversation read returns. |
| `introspection_transform.genai` | The OTel GenAI message and part models. |
| `introspection_transform.annotations` | `AnnotationState`, the annotation a span read can carry. |
| `introspection_transform.trainer` | `train`, `sample` and the `TinkerAdapter` / `FireworksAdapter` / `BasetenAdapter` behind the `tinker` / `fireworks` / `baseten` extras: LoRA SFT on `sft_row` rows, and sampling a base or trained model on them. |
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
