"""Does Enter submit a form? Compare a keyDown without text and one with text."""
from websockets.sync.client import connect

from agent.cdp.cdp_client import CDP, evaluate, new_tab
from agent.env.container import wait_ready_sync

FORM = """document.title = 'nothing happened';
document.body.innerHTML = '<form><input></form>';
document.querySelector('form').onsubmit = () => { document.title = 'SENT'; return false };
document.querySelector('input').focus()"""

with connect(wait_ready_sync("http://127.0.0.1:9223"), max_size=50 * 1024 * 1024) as ws:
    cdp = CDP(ws)
    tab = new_tab(cdp)
    for extra in ({}, {"text": "\r"}):
        evaluate(cdp, tab, FORM)
        key = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13}
        cdp.call("Input.dispatchKeyEvent", tab, type="keyDown", **key, **extra)
        cdp.call("Input.dispatchKeyEvent", tab, type="keyUp", **key)
        print(extra, "->", evaluate(cdp, tab, "document.title"))
    cdp.call("Page.close", tab)
