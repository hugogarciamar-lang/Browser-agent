# Browser Agent

A browser-controlling AI agent, built from scratch in Python on raw CDP (Chrome DevTools Protocol), without Playwright or Selenium. Chromium runs inside a Docker container with its own macOS-style Linux desktop, so you can watch it work.

![The desktop inside the container: searching Wikipedia, then opening a terminal from the dock](docs/desktop.gif)

> **Status: early.** The desktop and the connection to Chromium work. The agent itself is not built yet. The GIF shows the desktop, driven by a script.

## How it works

```
Windows                             Docker container
───────                             ─────────────────────────────────
Python  ── CDP, port 9223 ───────►  socat ──► Chromium
VNC viewer ── port 5900 ─────────►  x11vnc ──► desktop (Xvfb + xfwm4)
```

- **Chromium** runs in a visible window on a virtual screen.
- **socat** forwards port 9223, because Chromium only accepts CDP connections from inside the container.
- **A healthcheck** asks Chromium for its version every 5 seconds.
- **`wait_ready_sync()`** waits until Chromium answers, then returns the address used to control it.

## Quick start

You need Docker Desktop, Python 3.11 and, to see the desktop, a VNC viewer such as TigerVNC.

1. Create `browser-agent/docker/.env` with a password of up to 8 characters (VNC ignores the rest):

   ```
   VNC_PASSWORD=choose-1
   ```

2. Start the desktop:

   ```powershell
   cd browser-agent/docker
   docker compose up -d --build
   docker compose ps
   ```

   Wait until the status says `(healthy)`.

3. Open `127.0.0.1:5900` in your VNC viewer to see the desktop.

4. Check that Chromium can be reached:

   ```powershell
   curl.exe http://127.0.0.1:9223/json/version
   ```

To stop it, run `docker compose down`.

## Tests

From the `browser-agent` folder:

```powershell
python -m pip install pytest httpx websockets
python -m pytest -q
```

One test needs the running container and is skipped by default. To include it:

```powershell
$env:REAL_CHROME = "1"
python -m pytest -q
```

## Roadmap

- [x] Chromium in a container, reachable from Windows
- [ ] Open a page and read its title over CDP
- [ ] Observe: screenshot and accessibility tree
- [ ] Act: click and type
- [ ] Plan: an LLM chooses the next action
- [ ] Loop: observe, plan, act
- [ ] Verify that each action worked
- [ ] Async version with crash recovery and pause/stop

The full design is in [docs/part1-system-map.md](docs/part1-system-map.md).

## Security

- Anyone who can reach port 9223 has full control of the browser. Both ports are only open to your own PC, so keep it that way.
- Chromium runs with `--no-sandbox`, so avoid untrusted websites and do not sign in to personal accounts.
