from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)

    def buttons():
        nodes = cdp.call("Accessibility.getFullAXTree", tab)["nodes"]
        return [n for n in nodes if not n["ignored"] and n["role"]["value"] == "button"]

    draw = "document.body.innerHTML = '<button>Pay now</button>'"
    evaluate(cdp, tab, draw)
    old = buttons()[0]
    print("before:", old["backendDOMNodeId"], old["name"]["value"])
    evaluate(cdp, tab, draw)          # the page re-renders, same look
    new = buttons()[0]
    print("after: ", new["backendDOMNodeId"], new["name"]["value"])
    try:
        print(cdp.call("DOM.getBoxModel", tab, backendNodeId=old["backendDOMNodeId"]))
    except RuntimeError as error:
        print("old id:", error)
    cdp.call("Page.close", tab)