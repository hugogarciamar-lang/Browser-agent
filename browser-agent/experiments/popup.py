"""A8: a click opens an alert(). Who is waiting for whom?

python -m experiments.popup
"""
import time

from websockets.sync.client import connect

from agent.act import click
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.ground import resolve_point
from agent.observe import observe

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    evaluate(cdp, tab, "document.body.innerHTML = '<button onclick=\"alert(`Hi!`)\">Buy</button>'")
    button = next(iter(observe(cdp, tab, step=0).elements.values()))
    x, y = resolve_point(cdp, tab, button)

    print("clicking... look at VNC")
    start = time.monotonic()
    try:
        click(cdp, tab, x, y)
        print("the click finished")
    except TimeoutError as error:
        print("TimeoutError:", error)
    print(f"stuck for {time.monotonic() - start:.0f} seconds")

    popups = [e for e in cdp.events if e["method"] == "Page.javascriptDialogOpening"]
    print("popup events already in our list:", len(popups), [e["params"]["message"] for e in popups])
    cdp.call("Page.handleJavaScriptDialog", tab, accept=True)
    print("popup closed, the page answers again:", evaluate(cdp, tab, "1 + 1"))
    cdp.call("Page.close", tab)
