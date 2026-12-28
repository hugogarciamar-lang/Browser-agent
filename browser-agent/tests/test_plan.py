"""A5, part 1: turn the LLM's reply into an Action. No Docker, no API key."""
import pytest
from anthropic.types import Message

from agent.plan import BadDecision, parse_action
from agent.types import Action, ElementRef, Observation

OBS = Observation(
    step=0, url="https://shop.test", title="Shop", loader_id="L1",
    ax_text='[7] button "Pay now"\n[9] textbox "Email"',
    elements={7: ElementRef(7, "button", "Pay now"), 9: ElementRef(9, "textbox", "Email")},
    screenshot_png=b"", taken_at=0.0,
)
TEXT = {"type": "text", "text": "Let me do that."}


def call(name, **fields):
    return {"type": "tool_use", "id": "toolu_1", "name": name, "input": fields}


def reply(*blocks, stop_reason="tool_use"):
    return Message.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": "fake",
        "content": list(blocks), "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    })


CLICK = call("click", element_id=7, reason="pay")


@pytest.mark.parametrize("block, expected", [
    (CLICK, Action(kind="click", target=7, reason="pay")),
    (call("type_text", element_id=9, text="a@b.c", reason="fill it"),
     Action(kind="type_text", target=9, text="a@b.c", reason="fill it")),
    (call("done", text="It costs 5 euros", reason="found it"),
     Action(kind="done", text="It costs 5 euros", reason="found it")),
])
def test_good_replies(block, expected):
    assert parse_action(reply(TEXT, block), OBS) == expected  # text first is normal


@pytest.mark.parametrize("message", [
    pytest.param(reply(TEXT, stop_reason="end_turn"), id="only talked"),
    pytest.param(reply(CLICK, stop_reason="max_tokens"), id="cut off in the middle"),
    pytest.param(reply(CLICK, stop_reason="refusal"), id="refused"),
    pytest.param(reply(CLICK, CLICK), id="two actions at once"),
    pytest.param(reply(call("fly", reason="why not")), id="unknown tool"),
    pytest.param(reply(call("click", element_id=999, reason="x")), id="invented ID"),
    pytest.param(reply(call("type_text", element_id=9, reason="x")), id="text missing"),
])
def test_bad_replies_are_refused(message):
    with pytest.raises(BadDecision):
        parse_action(message, OBS)
