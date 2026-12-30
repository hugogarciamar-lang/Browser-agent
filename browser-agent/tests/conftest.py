"""Most loop tests use a fake Chrome, so the loop must not really probe it."""
import pytest

import agent.loop as loop


@pytest.fixture(autouse=True)
def fake_verify(monkeypatch):
    if hasattr(loop, "probe"):
        monkeypatch.setattr(loop, "probe", lambda cdp, tab: "BEFORE")
    if hasattr(loop, "wait_for_change"):
        monkeypatch.setattr(loop, "wait_for_change", lambda cdp, tab, before: "page changed")
