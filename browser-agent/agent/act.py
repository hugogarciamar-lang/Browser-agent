from agent.cdp.cdp_client import CDP


def click(cdp: CDP, session_id: str, x: float, y: float) -> None:
    cdp.call('Input.dispatchMouseEvent', session_id, type='mousePressed', x=x, y=y, button='left', clickCount=1)
    cdp.call('Input.dispatchMouseEvent', session_id, type='mouseReleased', x=x, y=y, button='left', clickCount=1)

