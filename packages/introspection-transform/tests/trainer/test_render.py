"""An SFT row as weighted tokens (:mod:`introspection_transform.trainer.render`)."""

from __future__ import annotations

import pytest

from introspection_transform.trainer import (
    RenderedExample,
    RenderError,
    render_example,
)

from .fakes import END, ROLES, FakeTokenizer, row


def test_only_the_reply_tokens_are_weighted() -> None:
    rendered = render_example(row("hi", "ok"), FakeTokenizer())
    prompt = [ROLES["user"], ord("h"), ord("i"), END, ROLES["assistant"]]
    assert rendered.tokens == [*prompt, ord("o"), ord("k"), END]
    assert rendered.weights == [0.0] * 5 + [1.0] * 3


def test_trainable_is_stripped_and_tools_reach_the_template() -> None:
    tokenizer = FakeTokenizer()
    tools = [{"type": "function", "function": {"name": "route"}}]
    rendered = render_example(row("hi", "ok", tools=tools), tokenizer)
    prompt_call, full_call = tokenizer.calls
    assert prompt_call["add_generation_prompt"] is True
    assert full_call["add_generation_prompt"] is False
    for call in (prompt_call, full_call):
        assert call["tools"] == tools
        assert call["return_dict"] is False
        assert all("trainable" not in m for m in call["conversation"])
    assert prompt_call["conversation"] == [{"role": "user", "content": "hi"}]
    assert rendered.tokens[0] == 100


def test_a_row_without_a_trainable_message_is_refused() -> None:
    plain = {"messages": [{"role": "user", "content": "hi"}]}
    with pytest.raises(RenderError, match="no trainable message"):
        render_example(plain, FakeTokenizer())


def test_an_untrained_message_after_the_reply_is_refused() -> None:
    late = row("hi", "ok")
    late["messages"].append({"role": "tool", "content": "x"})
    with pytest.raises(RenderError, match="untrained message follows"):
        render_example(late, FakeTokenizer())


def test_a_template_that_does_not_extend_the_prompt_is_refused() -> None:
    with pytest.raises(RenderError, match="does not extend the prompt"):
        render_example(row("hi", "ok"), FakeTokenizer(rewrites=True))


def test_rendered_tokens_and_weights_align() -> None:
    with pytest.raises(ValueError, match="differ in length"):
        RenderedExample(tokens=[1, 2], weights=[0.0])
    with pytest.raises(ValueError, match="at least two tokens"):
        RenderedExample(tokens=[1], weights=[1.0])
