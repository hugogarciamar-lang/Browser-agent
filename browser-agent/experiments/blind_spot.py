"""A7: type and scroll for real, then ask observe() if anything changed.

python -m experiments.blind_spot
"""
from websockets.sync.client import connect

from agent.act import type_text
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync
from agent.observe import observe

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    evaluate(cdp, tab, """document.body.innerHTML =
        '<input aria-label=Search><div style="height:5000px">long page</div>'""")
    before = observe(cdp, tab, step=0)
    print("before:", before.ax_text)

    type_text(cdp, tab, next(iter(before.elements.values())), "Oslo")
    evaluate(cdp, tab, "window.scrollTo(0, 500)")

    after = observe(cdp, tab, step=1)
    print("after: ", after.ax_text)
    print("same ax_text?", before.ax_text == after.ax_text)
    print("really in the box:", evaluate(cdp, tab, "document.querySelector('input').value"))
    print("really scrolled to:", evaluate(cdp, tab, "window.scrollY"))
    cdp.call("Page.close", tab)
