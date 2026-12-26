import time

from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, navigate, new_tab
from agent.env.container import wait_ready_sync

ws_url = wait_ready_sync("http://127.0.0.1:9223")

with connect(ws_url, max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    for url in ["https://www.wikipedia.org", "https://en.wikipedia.org/wiki/Linux"]:
        navigate(cdp, tab, url)
        print(evaluate(cdp, tab, "document.title"))
        time.sleep(3)   # only so you have time to watch