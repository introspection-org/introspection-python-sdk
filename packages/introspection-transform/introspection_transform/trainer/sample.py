"""Sample a base or trained model on SFT rows, with no deployment.

Each row's prompt (every message before its first trainable one, or every
message when none is trainable) is rendered with the base model's chat
template and the generation prompt, sampled at temperature 0, and cut at the
first stop token. The reply's text is what follows its last special token
(the chat format's content marker), without a ``<think>...</think>`` block;
pass ``parse`` for a model whose replies need more. Scoring is the caller's: :class:`Prediction` carries the row's
reference reply, its last trainable message, beside the text.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from introspection_transform.trainer.render import ChatTokenizer

__all__ = [
    "Prediction",
    "Sampler",
    "SamplingAdapter",
    "prompt_tokens",
    "reply_text",
    "sample",
]

Sampler = TypeVar("Sampler")

_REASONING = re.compile(r"^.*?</think>", re.DOTALL)


class Prediction(BaseModel):
    """One row's sampled reply."""

    index: int
    text: str
    reference: str | None
    clean: bool
    """The reply ended at a stop token, not at ``max_tokens``."""
    tokens: list[int]


class SamplingAdapter(Protocol[Sampler]):
    """One provider's sampling calls, as :func:`sample` makes them."""

    def open_sampler(
        self,
        base_model: str,
        model: str | None,
        rank: int,
        training_id: str,
        tokenizer: Any,
    ) -> Sampler:
        """A sampler over trained ``model`` on ``base_model``, or over
        ``base_model`` itself when ``model`` is None. ``tokenizer`` is the
        one prompts are rendered with, for a provider that needs it (Fireworks
        turns stop token ids into stop strings with it)."""
        ...

    def sample(
        self,
        sampler: Sampler,
        prompt: list[int],
        max_tokens: int,
        stop_tokens: Sequence[int],
    ) -> Any:
        """Submits one greedy sample; returns a future whose ``result()``
        is the reply's token ids."""
        ...

    def close_sampler(self, sampler: Sampler) -> None:
        """Ends the sampling session."""
        ...


def _messages(
    row: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], str | None]:
    messages = [
        {key: value for key, value in message.items() if key != "trainable"}
        for message in row["messages"]
    ]
    flags = [bool(message.get("trainable")) for message in row["messages"]]
    if True not in flags:
        return messages, None
    first = flags.index(True)
    return messages[:first], str(messages[-1].get("content") or "")


def prompt_tokens(
    row: Mapping[str, Any], tokenizer: ChatTokenizer
) -> list[int]:
    """The row's prompt, rendered with the generation prompt."""
    messages, _ = _messages(row)
    return list(
        tokenizer.apply_chat_template(
            messages,
            tools=row.get("tools") or None,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=False,
        )
    )


def reply_text(
    tokens: Sequence[int], tokenizer: Any, stop_tokens: Sequence[int]
) -> tuple[str, bool]:
    """The reply's text through its first stop token, and whether it had one.

    Chat formats put a header before the content and mark where the content
    starts with a special token (Muse Glimmer's `` to=user<|message|>``,
    Inkling's ``<|content_text|>``, GLM's ``</think>``), so the text is what
    follows the reply's last special token, once closing ones are dropped
    (Inkling ends its content with ``<|end_message|>``). A reasoning block
    written as plain text (``<think>...</think>``) is dropped as well.
    """
    stops = set(stop_tokens)
    end = next((i for i, token in enumerate(tokens) if token in stops), None)
    kept = list(tokens if end is None else tokens[:end])
    special = set(getattr(tokenizer, "all_special_ids", ()) or ())
    while (
        kept and kept[-1] in special
    ):  # a closing marker (Inkling's <|end_message|>)
        kept.pop()
    marks = [i for i, token in enumerate(kept) if token in special]
    if marks:
        kept = kept[marks[-1] + 1 :]
    text = tokenizer.decode(kept, skip_special_tokens=True)
    if "</think>" in text:
        text = _REASONING.sub("", text, count=1)
    return text.strip(), end is not None


def sample(
    rows: Sequence[Mapping[str, Any]],
    adapter: SamplingAdapter[Sampler],
    tokenizer: ChatTokenizer,
    *,
    base_model: str,
    stop_tokens: Sequence[int],
    model: str | None = None,
    training_id: str = "",
    lora_rank: int = 8,
    max_tokens: int = 256,
    parse: Callable[[list[int]], tuple[str, bool]] | None = None,
) -> list[Prediction]:
    """Each row's reply from ``model`` (or ``base_model``), in row order.

    Every prompt is submitted before any result is read. The sampling
    session is closed either way.
    """
    prompts = [prompt_tokens(row, tokenizer) for row in rows]
    sampler = adapter.open_sampler(
        base_model, model, lora_rank, training_id, tokenizer
    )
    try:
        futures = [
            adapter.sample(sampler, prompt, max_tokens, stop_tokens)
            for prompt in prompts
        ]
        predictions = []
        for index, (row, future) in enumerate(zip(rows, futures, strict=True)):
            tokens = list(future.result())
            text, clean = (
                parse(tokens)
                if parse
                else reply_text(tokens, tokenizer, stop_tokens)
            )
            predictions.append(
                Prediction(
                    index=index,
                    text=text,
                    reference=_messages(row)[1],
                    clean=clean,
                    tokens=tokens,
                )
            )
    finally:
        adapter.close_sampler(sampler)
    return predictions
