"""An SFT row as weighted tokens (:mod:`introspection_transform.trainer.render`)."""

from __future__ import annotations

import pytest

from introspection_transform.trainer import (
    RenderedExample,
    RenderError,
    chat_message,
    generation_stop_tokens,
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


def test_stop_tokens_leave_a_reply_that_ends_at_one_unchanged() -> None:
    plain = render_example(row("hi", "ok"), FakeTokenizer())
    assert render_example(row("hi", "ok"), FakeTokenizer(), [END]) == plain


def test_a_reply_ends_at_its_first_stop_token() -> None:
    # Qwen's template writes a newline after <|im_end|>: trained, never sampled.
    rendered = render_example(
        row("hi", "ok"), FakeTokenizer(reply_end="newline"), [END]
    )
    assert rendered.tokens[-3:] == [ord("o"), ord("k"), END]
    assert rendered.weights[-3:] == [1.0, 1.0, 1.0]


def test_a_reply_without_a_stop_token_ends_where_the_next_turn_opens() -> None:
    # GLM's template ends the reply with nothing; the next turn's <|user|> stops it.
    rendered = render_example(
        row("hi", "ok"), FakeTokenizer(reply_end="open"), [ROLES["user"]]
    )
    assert rendered.tokens[-3:] == [ord("o"), ord("k"), ROLES["user"]]
    assert rendered.weights[-3:] == [1.0, 1.0, 1.0]


def test_a_reply_no_stop_token_ends_is_refused() -> None:
    with pytest.raises(RenderError, match="no stop token ends the reply"):
        render_example(row("hi", "ok"), FakeTokenizer(reply_end="open"), [77])


def test_generation_stop_tokens_reads_the_generation_config(tmp_path) -> None:
    (tmp_path / "generation_config.json").write_text(
        '{"eos_token_id": [7, 9]}'
    )
    assert generation_stop_tokens(str(tmp_path)) == [7, 9]
    (tmp_path / "generation_config.json").write_text('{"eos_token_id": 7}')
    assert generation_stop_tokens(str(tmp_path)) == [7]


class RewritingTurnTokenizer(FakeTokenizer):
    """Opening another turn rewrites the reply, as some templates do."""

    def apply_chat_template(self, conversation, **kwargs):  # type: ignore[override]
        tokens = super().apply_chat_template(conversation, **kwargs)
        return [55, *tokens] if len(conversation) > 2 else tokens


def test_a_template_that_rewrites_the_reply_on_the_next_turn_is_not_read_on() -> (
    None
):
    with pytest.raises(RenderError, match="no stop token ends the reply"):
        render_example(
            row("hi", "ok"),
            RewritingTurnTokenizer(reply_end="open"),
            [ROLES["user"]],
        )


def test_content_parts_reach_the_template_as_text_and_reasoning() -> None:
    message = {
        "role": "assistant",
        "trainable": True,
        "content": [
            {"type": "thinking", "thinking": "hm"},
            {"type": "text", "text": "o"},
            {"type": "text", "text": "k"},
        ],
    }
    assert chat_message(message) == {
        "role": "assistant",
        "content": "ok",
        "reasoning_content": "hm",
    }
    assert chat_message({"role": "user", "content": None}) == {
        "role": "user",
        "content": "",
    }
    tokenizer = FakeTokenizer()
    parts = {"messages": [row("hi", "ok")["messages"][0], message]}
    assert render_example(parts, tokenizer) == render_example(
        row("hi", "ok"), tokenizer
    )


def test_text_parts_without_thinking_carry_no_reasoning() -> None:
    parts = {"role": "user", "content": [{"type": "text", "text": "hi"}]}
    assert chat_message(parts) == {"role": "user", "content": "hi"}
