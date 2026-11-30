"""An SFT row as weighted tokens, rendered with the base model's chat template.

The prompt is every message before the first trainable one, rendered with the
generation prompt; the full row is rendered without it. Only the tokens the
full rendering adds after the prompt are trained on, so every message after
the first trainable one must be trainable too. A template that does not
reproduce the prompt as the start of the full rendering (one that rewrites
earlier turns, such as dropping past thinking) is refused rather than
mis-weighted.

With ``stop_tokens`` (the ids sampling stops on: the model's generation
``eos_token_id`` list, see :func:`generation_stop_tokens`), the trained reply
ends right after its first stop token, so the model learns to stop where the
server stops it. Templates disagree here: some write a newline after the stop
token, which would be trained but never sampled, and some (GLM) end the reply
without one, because the next turn's opening token is what ends it. Such a
reply is extended with how the template opens a following user turn, and cut
after the first stop token that brings.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from introspection_transform.trainer.adapter import RenderedExample
from introspection_transform.trainer.extras import require

__all__ = [
    "ChatTokenizer",
    "RenderError",
    "chat_message",
    "generation_stop_tokens",
    "render_example",
]


class RenderError(ValueError):
    """An SFT row cannot be rendered into weighted tokens."""


class ChatTokenizer(Protocol):
    """The part of a Hugging Face tokenizer rendering uses."""

    def apply_chat_template(
        self,
        conversation: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        add_generation_prompt: bool = False,
        tokenize: bool = True,
        return_dict: bool = False,
    ) -> Any: ...


def chat_message(message: Mapping[str, Any]) -> dict[str, Any]:
    """A training message as a chat template reads it.

    ``trainable`` is dropped. Content given as parts (``span_to_example``
    writes a thinking part as ``{"type": "thinking"}``) becomes the text parts'
    text, and the thinking parts' text becomes ``reasoning_content``, the key
    chat templates read reasoning from.
    """
    rendered = {
        key: value
        for key, value in message.items()
        if key not in ("trainable", "content")
    }
    content = message.get("content")
    if isinstance(content, list):
        rendered["content"] = "".join(
            part.get("text", "")
            for part in content
            if part.get("type") == "text"
        )
        thinking = "".join(
            part.get("thinking", "")
            for part in content
            if part.get("type") == "thinking"
        )
        if thinking:
            rendered["reasoning_content"] = thinking
    else:
        rendered["content"] = content if content is not None else ""
    return rendered


def generation_stop_tokens(model: str) -> list[int]:
    """The token ids generation stops on for ``model``, from its Hugging Face
    ``generation_config``: what to pass as ``stop_tokens``.

    Needs ``transformers``, which both extras install.
    """
    transformers = require("transformers", "fireworks")
    ids = transformers.GenerationConfig.from_pretrained(model).eos_token_id
    return [ids] if isinstance(ids, int) else list(ids or [])


def _template(
    tokenizer: ChatTokenizer,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    *,
    add_generation_prompt: bool = False,
) -> list[int]:
    return list(
        tokenizer.apply_chat_template(
            messages,
            tools=tools,
            add_generation_prompt=add_generation_prompt,
            tokenize=True,
            return_dict=False,
        )
    )


def _end_at_stop(
    reply: list[int], stops: set[int], following: list[int]
) -> list[int]:
    """``reply`` through its first stop token, reading on into ``following``."""
    tokens = reply + following
    for index, token in enumerate(tokens):
        if token in stops:
            return tokens[: index + 1]
    raise RenderError(
        "no stop token ends the reply, even after the template opens the "
        "next turn; pass the model's generation stop tokens"
    )


def render_example(
    row: Mapping[str, Any],
    tokenizer: ChatTokenizer,
    stop_tokens: Sequence[int] | None = None,
    max_seq_len: int | None = None,
) -> RenderedExample:
    """``row``, an :func:`~introspection_transform.training.sft_row`, as tokens.

    ``stop_tokens``, when given, end the trained reply (see the module).
    Messages go to the template as :func:`chat_message` makes them.

    Raises:
        RenderError: the row has no trainable message, has an untrained one
            after it, the template does not extend the prompt, no stop token
            ends the reply, or it renders longer than ``max_seq_len``.
    """
    messages = row["messages"]
    flags = [bool(message.get("trainable")) for message in messages]
    if True not in flags:
        raise RenderError("the row has no trainable message")
    first = flags.index(True)
    if not all(flags[first:]):
        raise RenderError(
            "an untrained message follows the first trainable one"
        )
    plain = [chat_message(message) for message in messages]
    tools = row.get("tools") or None
    prompt = _template(
        tokenizer, plain[:first], tools, add_generation_prompt=True
    )
    full = _template(tokenizer, plain, tools)
    if len(full) <= len(prompt) or full[: len(prompt)] != prompt:
        raise RenderError(
            "the chat template does not extend the prompt with the reply"
        )
    reply = full[len(prompt) :]
    if stop_tokens:
        stops = set(stop_tokens)
        following: list[int] = []
        if not stops.intersection(reply):
            opened = _template(
                tokenizer, [*plain, {"role": "user", "content": ""}], tools
            )
            if opened[: len(full)] == full:
                following = opened[len(full) :]
        reply = _end_at_stop(reply, stops, following)
    if max_seq_len is not None and len(prompt) + len(reply) > max_seq_len:
        raise RenderError(
            f"the row renders to {len(prompt) + len(reply)} tokens, "
            f"over max_seq_len {max_seq_len}"
        )
    return RenderedExample(
        tokens=prompt + reply,
        weights=[0.0] * len(prompt) + [1.0] * len(reply),
    )
