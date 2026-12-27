from agent.cdp.cdp_client import CDP


def click(cdp: CDP, session_id: str, x: float, y: float) -> None:
    """Left-click once at (x, y): press the mouse button, then release it."""
