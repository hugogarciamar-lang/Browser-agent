from websockets.sync.client import connect
from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    evaluate(cdp, tab, "document.body.innerHTML = '<button id=pay><span>Pay now</span></button>'")
    for n in cdp.call("Accessibility.getFullAXTree", tab)["nodes"]:
        print("AX ", n["ignored"], n.get("role", {}).get("value"), n.get("name", {}).get("value"))
        if n.get("role", {}).get("value") == "button":
            dom = cdp.call("DOM.describeNode", tab, backendNodeId=n["backendDOMNodeId"])["node"]
            print("DOM", dom["nodeName"], dom["attributes"])
    cdp.call("Page.close", tab)