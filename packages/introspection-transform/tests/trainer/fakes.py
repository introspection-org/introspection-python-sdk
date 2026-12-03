"""Hand-written fakes: a chat-template tokenizer, an adapter, SDK clients.

The adapter fake implements our own ``TrainingAdapter`` protocol. The SDK
fakes are injected into the adapters as their service; they record each call
and return results shaped as the SDK's (a future with ``result()``, a
response with ``path`` or ``metrics``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from introspection_transform.trainer import (
    ProviderRefs,
    RenderedExample,
    render_example,
)

ROLES = {"system": 1, "user": 2, "assistant": 3, "tool": 4}
END = 0
TRAINING_ID = "0190a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b"


NEWLINE = 10


class FakeTokenizer:
    """Renders each message as its role id, its characters, then ``END``.

    ``rewrites`` makes the generation prompt differ from the start of the
    full rendering, as a template that drops past thinking does. ``reply_end``
    shapes how an assistant message ends: ``"end"`` (``END``), ``"newline"``
    (``END`` then a newline, as Qwen's template) or ``"open"`` (nothing: the
    next turn's role id ends it, as GLM's template).
    """

    def __init__(
        self, *, rewrites: bool = False, reply_end: str = "end"
    ) -> None:
        self.rewrites = rewrites
        self.reply_end = reply_end
        self.calls: list[dict[str, Any]] = []

    all_special_ids = list(range(32))
    """Role ids, ``END`` and the newline: everything below 32."""

    def decode(
        self, tokens: list[int], skip_special_tokens: bool = False
    ) -> str:
        return "".join(
            chr(token)
            for token in tokens
            if token >= 32 or not skip_special_tokens
        )

    def apply_chat_template(
        self,
        conversation: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        add_generation_prompt: bool = False,
        tokenize: bool = True,
        return_dict: bool = False,
    ) -> list[int]:
        self.calls.append(
            {
                "conversation": conversation,
                "tools": tools,
                "add_generation_prompt": add_generation_prompt,
                "tokenize": tokenize,
                "return_dict": return_dict,
            }
        )
        tokens = [100] if tools else []
        for message in conversation:
            tokens.append(ROLES[message["role"]])
            tokens.extend(ord(char) for char in str(message["content"]))
            if message["role"] != "assistant" or self.reply_end == "end":
                tokens.append(END)
            elif self.reply_end == "newline":
                tokens.extend([END, NEWLINE])
        if add_generation_prompt:
            tokens.append(ROLES["assistant"])
            if self.rewrites:
                tokens.append(99)
        return tokens


def row(prompt: str, reply: str, **extra: Any) -> dict[str, Any]:
    return {
        "messages": [
            {"role": "user", "content": prompt, "trainable": False},
            {"role": "assistant", "content": reply, "trainable": True},
        ],
        **extra,
    }


@dataclass
class FakeAdapter:
    """Records what the loop asks of a provider; fails where told to."""

    fail_at_step: int | None = None
    calls: list[tuple[Any, ...]] = field(default_factory=list)
    batches: list[list[RenderedExample]] = field(default_factory=list)

    def open(self, base_model: str, rank: int, training_id: str) -> str:
        self.calls.append(("open", base_model, rank, training_id))
        return "session"

    def step(
        self, session: str, batch: list[RenderedExample], learning_rate: float
    ) -> dict[str, float]:
        self.batches.append(batch)
        if self.fail_at_step == len(self.batches):
            raise RuntimeError("the provider failed the step")
        self.calls.append(("step", len(batch), learning_rate))
        return {"loss:sum": float(len(self.batches))}

    def evaluate(
        self, session: str, batch: list[RenderedExample]
    ) -> dict[str, float]:
        self.calls.append(("evaluate", len(batch)))
        # Half a unit of loss per weighted token.
        return {
            "loss:sum": 0.5
            * sum(sum(example.weights[1:]) for example in batch)
        }

    def save(self, session: str, name: str) -> str:
        self.calls.append(("save", name))
        return f"fake://sampler/{name}"

    def refs(self, session: str) -> ProviderRefs:
        return ProviderRefs(
            session="fake-session",
            run_id="run-1",
            checkpoint="fake://sampler/final",
        )

    def close(self, session: str, ok: bool) -> None:
        self.calls.append(("close", ok))


@dataclass
class Future:
    value: Any

    def result(self, timeout: float | None = None) -> Any:
        return self.value


@dataclass
class Saved:
    path: str


@dataclass
class Backward:
    metrics: dict[str, float]


class FakeTrainingClient:
    """The training client both SDKs return, recording every call."""

    model_id: str | None = None

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any, Any]] = []

    def forward_backward(self, data: list[Any], loss_fn: str) -> Future:
        self.calls.append(("forward_backward", data, loss_fn))
        return Future(Backward({"loss:sum": 6.0}))

    def forward(self, data: list[Any], loss_fn: str) -> Future:
        self.calls.append(("forward", data, loss_fn))
        return Future(Backward({"loss:sum": 2.0}))

    def optim_step(self, adam_params: Any) -> Future:
        self.calls.append(("optim_step", adam_params, None))
        return Future(None)

    def save_weights_for_sampler(self, name: str, **kwargs: Any) -> Future:
        self.calls.append(("save_weights_for_sampler", name, kwargs))
        return Future(Saved(f"sampler://{name}"))


def assert_datums(data: list[Any], rows: list[dict[str, Any]]) -> None:
    """``data`` are the next-token datums of ``rows``, in some order."""
    expected = {
        tuple(example.tokens[:-1]): example
        for example in (render_example(r, FakeTokenizer()) for r in rows)
    }
    assert len(data) == len(expected)
    for datum in data:
        example = expected[tuple(datum.model_input.to_ints())]
        targets = datum.loss_fn_inputs["target_tokens"].tolist()
        assert targets == example.tokens[1:]
        assert datum.loss_fn_inputs["weights"].tolist() == example.weights[1:]


@dataclass
class FakePreferenceAdapter(FakeAdapter):
    """A :class:`FakeAdapter` whose policy learns: each step moves a
    sequence's log-prob per target token by the weights it was given."""

    learned: dict[tuple[int, ...], float] = field(default_factory=dict)
    wrong_count: bool = False
    wrong_length: bool = False

    def step(
        self, session: str, batch: list[RenderedExample], learning_rate: float
    ) -> dict[str, float]:
        metrics = super().step(session, batch, learning_rate)
        for example in batch:
            key = tuple(example.tokens)
            self.learned[key] = self.learned.get(key, 0.0) + sum(
                example.weights
            )
        return metrics

    def logprobs(
        self, session: str, batch: list[RenderedExample]
    ) -> list[list[float]]:
        self.calls.append(("logprobs", len(batch)))
        out = [
            [-1.0 + self.learned.get(tuple(example.tokens), 0.0)]
            * (len(example.tokens) - 1 - (1 if self.wrong_length else 0))
            for example in batch
        ]
        return out[:-1] if self.wrong_count else out


def pair(prompt: str, good: str, bad: str) -> dict[str, Any]:
    return {
        **row(prompt, good),
        "rejected": [{"role": "assistant", "content": bad}],
    }
