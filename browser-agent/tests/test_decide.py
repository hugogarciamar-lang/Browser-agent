"""A5, part 2: one call to the LLM. A fake client, so no API key and no cost."""
import base64
from types import SimpleNamespace

import pytest
from anthropic.types import Message

from agent.plan import TOOLS, BadDecision, decide
from agent.types import Action, ElementRef, Observation

PNG = b"\x89PNG fake"
OBS = Observation(
    step=0, url="https://shop.test/cart", title="My cart", loader_id="L1",
    ax_text='[7] button "Pay now"', elements={7: ElementRef(7, "button", "Pay now")},
    screenshot_png=PNG, taken_at=0.0,
)


class FakeClient:
    """Looks like anthropic.Anthropic(), but remembers the request and answers at once."""

    def __init__(self, element_id=7):
        self.requests = []
        self.element_id = element_id
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **request):
        self.requests.append(request)
        return Message.model_validate({
            "id": "msg_1", "type": "message", "role": "assistant", "model": "fake",
            "stop_reason": "tool_use", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [{"type": "tool_use", "id": "toolu_1", "name": "click",
                         "input": {"element_id": self.element_id, "reason": "pay"}}],
        })


def sent_blocks():
    client = FakeClient()
    decide(client, "buy the lamp", OBS)
    [request] = client.requests  # exactly one call
    [message] = request["messages"]
    assert message["role"] == "user"
    return request, message["content"]


def test_returns_the_action():
    assert decide(FakeClient(), "buy the lamp", OBS) == Action("click", target=7, reason="pay")


def test_reply_is_checked_by_parse_action():
    with pytest.raises(BadDecision):
        decide(FakeClient(element_id=999), "buy the lamp", OBS)


def test_sends_task_and_page_as_text():
    _, blocks = sent_blocks()
    text = "\n".join(b["text"] for b in blocks if b["type"] == "text")
    for needed in ("buy the lamp", OBS.url, OBS.title, OBS.ax_text):
        assert needed in text


def test_sends_the_screenshot():
    _, blocks = sent_blocks()
    [image] = [b for b in blocks if b["type"] == "image"]
    assert image["source"] == {"type": "base64", "media_type": "image/png",
                               "data": base64.b64encode(PNG).decode()}


def test_request_settings():
    request, _ = sent_blocks()
    assert request["tools"] == TOOLS
    assert request["system"].strip()
    assert request["model"] and request["max_tokens"] >= 4000


def test_tools_menu_matches_parse_action():
    fields = {t["name"]: set(t["input_schema"]["properties"]) for t in TOOLS}
    assert fields == {
        "click": {"element_id", "reason"},
        "type_text": {"element_id", "text", "reason"},
        "press_key": {"key", "reason"},
        "scroll": {"direction", "reason"},
        "go_back": {"reason"},
        "open_url": {"url", "reason"},
        "select_option": {"element_id", "option", "reason"},
        "wait": {"reason"},
        "done": {"text", "reason"},
    }
    for tool in TOOLS:
        schema = tool["input_schema"]
        assert tool["strict"] is True and tool["description"]
        assert set(schema["required"]) == set(schema["properties"])
        assert schema["additionalProperties"] is False
