"""B1 stage 1: one reader task, many callers. Uses a fake Chrome, no Docker needed."""
import asyncio
import json

import pytest

from agent.cdp.client import AsyncCDP


class FakeChrome:
    """Looks like a websocket. The test decides what Chrome says, and when."""

    def __init__(self):
        self.sent = []
        self.inbox = asyncio.Queue()
        self.instant = False

    async def send(self, text):
        message = json.loads(text)
        self.sent.append(message)
        if self.instant:
            self.says(id=message["id"], result={"fast": True})
        await asyncio.sleep(0.01)  # other tasks run here, as they can with a real socket

    async def recv(self):
        return await self.inbox.get()

    def says(self, **message):
        self.inbox.put_nowait(json.dumps(message))


def run(scenario):
    """Start a client, run the scenario, give up after 2 seconds instead of hanging."""
    async def main():
        chrome = FakeChrome()
        cdp = AsyncCDP(chrome)
        cdp.start()
        try:
            await asyncio.wait_for(scenario(cdp, chrome), timeout=2)
        finally:
            await cdp.close()
    asyncio.run(main())


def test_call_sends_the_message_and_returns_the_result():
    async def scenario(cdp, chrome):
        chrome.instant = True
        assert await cdp.call("Page.navigate", "TAB", url="about:blank") == {"fast": True}
        assert chrome.sent == [
            {"id": 1, "method": "Page.navigate", "params": {"url": "about:blank"}, "sessionId": "TAB"}
        ]
    run(scenario)


def test_no_session_id_key_when_there_is_no_session():
    async def scenario(cdp, chrome):
        chrome.instant = True
        await cdp.call("Target.getTargets")
        assert "sessionId" not in chrome.sent[0]
    run(scenario)


def test_answers_in_the_wrong_order_reach_the_right_caller():
    async def scenario(cdp, chrome):
        first = asyncio.create_task(cdp.call("First"))
        second = asyncio.create_task(cdp.call("Second"))
        await asyncio.sleep(0.05)
        chrome.says(id=2, result={"for": "second"})
        assert await second == {"for": "second"}
        assert not first.done()
        chrome.says(id=1, result={"for": "first"})
        assert await first == {"for": "first"}
    run(scenario)


def test_an_error_reply_raises_in_the_caller_and_the_reader_survives():
    async def scenario(cdp, chrome):
        bad = asyncio.create_task(cdp.call("Bad"))
        await asyncio.sleep(0.05)
        chrome.says(id=1, error={"code": -32601, "message": "no such method"})
        with pytest.raises(RuntimeError, match="no such method"):
            await bad
        chrome.instant = True
        assert await cdp.call("Good") == {"fast": True}
    run(scenario)


def test_events_are_kept_even_when_nobody_is_calling():
    async def scenario(cdp, chrome):
        chrome.says(method="Page.loadEventFired", sessionId="TAB", params={})
        await asyncio.sleep(0.05)
        assert [event["method"] for event in cdp.events] == ["Page.loadEventFired"]
    run(scenario)


def test_an_answered_call_leaves_nothing_in_pending():
    async def scenario(cdp, chrome):
        chrome.instant = True
        await cdp.call("Anything")
        assert cdp.pending == {}
    run(scenario)
