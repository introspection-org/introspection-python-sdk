"""An SFT row as weighted tokens, rendered with the base model's chat template.

The prompt is every message before the first trainable one, rendered with the
generation prompt; the full row is rendered without it. Only the tokens the
full rendering adds after the prompt are trained on, so every message after
the first trainable one must be trainable too. A template that does not
reproduce the prompt as the start of the full rendering (one that rewrites
earlier turns, such as dropping past thinking) is refused rather than
mis-weighted.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from introspection_transform.trainer.adapter import RenderedExample

__all__ = ["ChatTokenizer", "RenderError", "render_example"]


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


def render_example(
    row: Mapping[str, Any], tokenizer: ChatTokenizer
) -> RenderedExample:
    """``row``, an :func:`~introspection_transform.training.sft_row`, as tokens.

    Raises:
        RenderError: the row has no trainable message, has an untrained one
            after it, or the template does not extend the prompt.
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
    plain = [
        {key: value for key, value in message.items() if key != "trainable"}
        for message in messages
    ]
    tools = row.get("tools") or None
    prompt = list(
        tokenizer.apply_chat_template(
            plain[:first],
            tools=tools,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=False,
        )
    )
    full = list(
        tokenizer.apply_chat_template(
            plain, tools=tools, tokenize=True, return_dict=False
        )
    )
    if len(full) <= len(prompt) or full[: len(prompt)] != prompt:
        raise RenderError(
            "the chat template does not extend the prompt with the reply"
        )
    return RenderedExample(
        tokens=full,
        weights=[0.0] * len(prompt) + [1.0] * (len(full) - len(prompt)),
    )
