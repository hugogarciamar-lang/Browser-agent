"""Real page, real AI, ONE step. Needs Docker, API access and decide().

python -m experiments.one_decision "https://www.wikipedia.org" "search for headphones"
"""
import sys
import time

import anthropic
from dotenv import load_dotenv
from websockets.sync.client import connect


from agent.act import click, type_text
from agent.cdp.cdp_client import CDP, navigate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import check_not_covered, resolve_point
from agent.observe import observe
from agent.plan import decide

load_dotenv(r'C:\Users\hugog\.browser-agent.env')    

url, task = sys.argv[1], sys.argv[2]
with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    navigate(cdp, tab, url)
    time.sleep(3)  # crude: let the page settle
    obs = observe(cdp, tab, step=0)
    action = decide(anthropic.Anthropic(), task, obs)
    print(action)
    if action.target is not None:
        el = obs.elements[action.target]
        print("element:", el)
        if input("do it? y/n > ") == "y":
            if action.kind == "click":
                x, y = resolve_point(cdp, tab, el)
                check_not_covered(cdp, tab, el, x, y)
                click(cdp, tab, x, y)
            else:
                type_text(cdp, tab, el, action.text)
            input("look at VNC, then press Enter to close the tab > ")
    cdp.call("Page.close", tab)
