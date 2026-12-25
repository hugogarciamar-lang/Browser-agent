def wait_ready_sync(base_url: str, *, timeout: float = 30.0) -> str:
    """Poll {base_url}/json/version until Chrome is ready.

    Return webSocketDebuggerUrl.
    Not ready yet: connection error, dropped connection, non-200 status,
    invalid JSON, or missing key. Wait briefly, then try again.
    Raise TimeoutError at the deadline, including the last error seen.
    One request that hangs must not outlast the deadline.
    """