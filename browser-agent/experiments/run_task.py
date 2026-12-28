"""A6: the AI does a whole task by itself. Watch it in VNC. Ctrl+C stops it.

python -m experiments.run_task "https://www.wikipedia.org" "find when headphones were invented"
"""
import sys

import anthropic
from dotenv import load_dotenv
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, navigate, new_tab
from agent.env.container import wait_ready_sync
from agent.loop import run

load_dotenv(r'C:\Users\hugog\.browser-agent.env')

url, task = sys.argv[1], sys.argv[2]
with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    navigate(cdp, tab, url)
    try:
        answer = run(anthropic.Anthropic(), cdp, tab, task, max_steps=15)
        print("\nANSWER:", answer if answer is not None else "none, it ran out of steps")
        input("press Enter to close the tab > ")
    finally:
        cdp.call("Page.close", tab)
