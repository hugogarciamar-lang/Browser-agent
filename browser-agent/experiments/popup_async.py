"""B1: the same stuck popup as popup.py, but now we can close it while a call is waiting.

python -m experiments.popup_async
"""
import asyncio

from websockets.asyncio.client import connect

from agent.cdp.client import AsyncCDP
from agent.env.container import wait_ready_sync


async def main(ws_url: str) -> None:
    async with connect(ws_url, max_size=50 * 1024 * 1024) as ws:
        cdp = AsyncCDP(ws)
        cdp.start()
        target = await cdp.call("Target.createTarget", url="about:blank")
        attached = await cdp.call("Target.attachToTarget", targetId=target["targetId"], flatten=True)
        tab = attached["sessionId"]
        await cdp.call("Page.enable", tab)

        stuck = asyncio.create_task(cdp.call("Runtime.evaluate", tab, expression="alert('Hi!'); 1 + 1"))
        await asyncio.sleep(1)
        print("is the first call finished?", stuck.done())
        await cdp.call("Page.handleJavaScriptDialog", tab, accept=True)
        print("popup closed, the first call now answers:", (await stuck)["result"]["value"])
        await cdp.call("Target.closeTarget", targetId=target["targetId"])
        await cdp.close()


if __name__ == "__main__":
    asyncio.run(main(wait_ready_sync("http://127.0.0.1:9223")))
