import httpx
import time

def wait_ready_sync(base_url: str, *, timeout: float = 30.0) -> str:
    """Poll {base_url}/json/version until Chrome is ready.

    Return webSocketDebuggerUrl.
    Not ready yet: connection error, dropped connection, non-200 status,
    invalid JSON, or missing key. Wait briefly, then try again.
    Raise TimeoutError at the deadline, including the last error seen.
    One request that hangs must not outlast the deadline.
    """
    deadline = time.monotonic() + timeout
    last_error = None

    while time.monotonic() < deadline:
        try:
            url = base_url + "/json/version"
            response = httpx.get(url, timeout = 1.0)
            response.raise_for_status()
            data = response.json()
            return data["webSocketDebuggerUrl"]
        except (httpx.HTTPError, ValueError, KeyError) as error:
            last_error = error
        time.sleep(0.2)

    raise TimeoutError(f"Chrome not ready after {timeout}s, last error: {last_error!r}")

            

    
    