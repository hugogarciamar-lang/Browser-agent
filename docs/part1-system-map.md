# Part 1 — The whole picture

## How to read this

**Tags.** `V` = VERIFIED: I read it in the code at the commit below, or it is Chromium source I fetched. `V(code)` = I followed it in the code but did **not** run it. `A` = ASSUMED: general knowledge or an inference I did not check. Nothing here was run on a real machine: **Docker is not installed on this PC** (`docker: command not found`), so every Docker claim is `V(code)` or `A` until you run it.

**What I read (commit hashes):**

| Short | Repo | Commit | Date |
|---|---|---|---|
| BU | browser-use | `b9e14693e63f32154d30ba1959d7f83ac35800ab` (the one you named; HEAD `68dd14f` only changed `agent/loop.py` for HTTP 429 retries) | 2026-12-11 |
| BH | browser-harness | `7e378be413d4d16eefd72b7592453b8d5cafea17` | 2026-12-08 |
| CU | cdp-use | `41efa2308c74f78344289848f939b1ad49ff5b97` | 2026-11-29 |
| ST | steel-browser (a browser API for AI agents, Chrome in Docker) | `bd457d0345cce36d7b107cc5e79b4b0474549ab0` | 2026-12-22 |
| AC | Zenika/alpine-chrome (a widely used headless Chrome image) | `3c33c2a1de2fbf81405a42e69040ad9cc17486d0` | 2025-11-15 |
| CR | chromium/chromium, files at `main`: `devtools_http_handler.cc` @`ef62e9c`, `remote_debugging_server.cc` @`9bb1a1e`, `headless_devtools.cc` @`6fee475`, `base_switches.h` @`9980261` | | 2026-12 |

The clones are in a temp folder that can be wiped. To get them back at the same commits, clone outside OneDrive (so it doesn't sync thousands of files):

```bash
git clone https://github.com/browser-use/browser-use && git -C browser-use checkout b9e1469
git clone https://github.com/browser-use/browser-harness && git -C browser-harness checkout 7e378be
git clone https://github.com/browser-use/cdp-use && git -C cdp-use checkout 41efa23
git clone https://github.com/steel-dev/steel-browser && git -C steel-browser checkout bd457d0
git clone https://github.com/Zenika/alpine-chrome && git -C alpine-chrome checkout 3c33c2a
```

### First: browser-use is not built the way your piece list assumes

Your list (Observation → plan → ground → act → verify) describes a **classic tool-calling agent**: each step, the program takes an observation, the LLM picks one action from a fixed menu, and the program runs it.

browser-use 1.0 is a **code-acting agent**. The LLM writes a **Python cell** (a block of code) that runs in a **persistent REPL** (Read-Eval-Print Loop: a Python process that keeps its variables between runs). That code calls helpers such as `click_at_xy()` and `screenshot()` itself.
- `BU agent/prompt.py:7` — "python runs code in a persistent Python REPL … All browser helpers below are synchronous" `V`
- `BU agent/views.py:40-41` — "0.x methods built on per-step browser state. 1.0 runs Python cells, so these have no faithful equivalent." `V`
- `BU tools.py:135,147` — "there are no built-in actions … the model acts in Python", "the agent clicks with Python (click_at_xy, raw CDP)" `V`

So in browser-use there is **no `Observation` or `Action` class**. "Observe", "ground" and "act" happen *inside the model's code*. `ActionResult` still exists, but only for custom tools (`BU tools.py:71-77`) `V`. Your project will use the classic design, because it makes each piece visible and testable. I point to the browser-use code that does the same *job*, even when the shape differs.

### The real process layout of browser-use (it matters for concurrency)

Four OS processes, verified from the code:

```
 [1] YOUR PYTHON PROCESS (asyncio)          [2] REPL WORKER PROCESS (plain sync Python)
     Agent.run  BU agent/service.py:452         runs model-written cells  BU repl/worker.py:1326-1347
     Pydantic AI loop  BU agent/loop.py:1372    browser_harness.helpers (sync, blocking sockets)
     Repl.call ──JSON lines over 127.0.0.1──►   BH helpers.py:72 _send() ─┐
          BU repl/session.py:572-576                                    │ local socket (IPC)
                                                                        ▼
 [4] CHROME  ◄── one WebSocket (CDP) ──  [3] BROWSER-HARNESS DAEMON (asyncio)
                                             BH daemon.py:1216 Daemon.start, 1521 serve()
                                             cdp-use CDPClient: CU client.py:229
```

**IPC** means inter-process communication: two processes talking over a local socket.

---

## 1. PIECE MAP

Each piece lists five things. **Job**: its responsibility. **In BU/BH**: where browser-use (or the harness) does it. **In/Out**: the data types it receives and returns. **Calls**: which other pieces it uses. **Hotspot**: the shared thing that changes, and who touches it.

### Piece 0 — Browser runtime (CDP connection, launch, tabs, targets, sessions)
- **Job:** start or find Chrome, hold one CDP WebSocket, and turn "tab" into a `(targetId, sessionId)` pair that commands can be sent to.
- **In BU/BH:**
  - Launch: `BU browser/local.py:412-465` (`LocalBrowser._start/_launch`); flags in `local.py:332-360` `V`.
  - Connect: `CU client.py:264-278` (`start`: `websockets.connect`, then `create_task(self._handle_messages())`) `V`.
  - Send: `CU client.py:361-389` (`send_raw`) `V`.
  - Tabs and sessions: `BH daemon.py:878-887` (`_current`: one tab per owner) and `889-913` (`_session`: attaches once, `Target.attachToTarget` with `flatten=True` at `899`) `V`.
  - Stale session: re-attach once, `BH daemon.py:1490-1498` `V`.
- **In/Out:** in: launch config or a CDP URL. Out: a WebSocket URL (`str`), a client, and a `session_id: str` per tab. A command returns `dict` (the CDP `result`) or raises.
- **Calls:** nothing above it. Every other piece calls it.
- **Hotspot:** `pending_requests: Dict[int, Future]` (`CU client.py:241`). Every sender adds to it (`384`) and the reader task removes from it (`314`). In the daemon, `Owner.tabs` / `Owner.current` (`BH daemon.py:663-664`) are changed by concurrent IPC requests; `Owner.lock: asyncio.Lock` (`670`) guards "is it attached? if not, attach" (`880`, `892`) `V`.

### Piece 1 — Observation (screenshots, DOM, accessibility tree, OCR)
- **Job:** turn the page into something an LLM can read: an image, a text tree, page metrics.
- **In BU/BH:**
  - Screenshot: `BU repl/capture.py:108-132` (`capture`, with a fallback for hidden tabs that never render on Linux headless, `109-111`) and `BH helpers.py:391-413` `V`.
  - Accessibility tree (**AX tree**: the tree of roles and names Chrome builds for screen readers): `BU ax.py:461-487` (`_capture` → `Accessibility.getFullAXTree` at `465`), printed by `state()` at `488` `V`.
  - Page metrics: `BH helpers.py:209-229` (`page_info`) `V`.
  - DOM: read with `js(...)` in the model's own code (`BU agent/prompt.py:26`) `V`.
  - **OCR** (optical character recognition: reading text from pixels): **does not exist** in BU or BH. A grep for `ocr|tesseract|easyocr|paddleocr` found nothing `V`. You would add it as a CPU-bound function run via `asyncio.to_thread` (`pytesseract` is one option `A`).
- **In/Out:** in: a tab session. Out: PNG `bytes`, AX text (`str`) plus `{backendDOMNodeId: node}`, `dict` metrics.
- **Calls:** piece 0.
- **Hotspot:** an open JS dialog (`alert`/`confirm`) **freezes the page**, so every CDP call on it hangs (`BH helpers.py:212-214`, `BU ax.py:300`, `BU repl/capture.py:140-141`) `V`. BU watches for dialogs on a **background thread** (`BU ax.py:301`, `_watch` at `305-311`). That thread changes `self.dialogs`/`self.inflight` while the main thread reads them, guarded by `threading.Lock` (`ax.py:297`, `314`) `V`.

### Piece 2 — Grounding (element → coordinates)
- **Job:** turn "the Submit button" into a point `(x, y)` that clicking will actually hit.
- **In BU/BH:**
  - Element ids are Chrome's `backendDOMNodeId` (`BU ax.py:546`, `749`) `V`.
  - `_point` (`BU ax.py:702-755`): scroll into view (`705`), compute the centre in JS (`708`), and if something is on top, re-centre (`714`) and hit-test with `DOM.getNodeForLocation` (`721`). It raises `"Target covered by …; nothing was clicked"` (`755`) `V`.
  - Recipe given to the model: `DOM.getBoxModel` and the average of the 4 corners (`BU agent/prompt.py:19-21`) `V`.
  - **Visual grounding** (the model reads pixel coordinates off a screenshot) has no dedicated code. The model looks at the screenshot and calls `click_at_xy(x, y)` (`BU agent/prompt.py:14-15`) `V`.
- **In/Out:** in: an element id, or `(x, y)` read from an image. Out: `(x, y)` in CSS viewport pixels, or an error (covered / stale).
- **Calls:** piece 0, piece 1.
- **Hotspot:** a race with **the page**, not with your threads. Between "observe" and "click", the page can move, re-render or navigate. This is a **TOCTOU** race (time-of-check to time-of-use). "IDs expire after navigation" (`BU agent/prompt.py:22`) `V`. The fix is to re-check at use time (the hit-test at `ax.py:721`).

### Piece 3 — Planning (decomposition, reasoning, context)
- **Job:** pick the next action from the task, the history and the current observation.
- **In BU:**
  - The loop is Pydantic AI's `Agent` (a third-party agent framework), built in `BU agent/loop.py:1174-1266`. BU adds hooks it calls "capabilities": `BrowserLoop` `457`, `Compaction` `810` `V`.
  - System prompt: `BU agent/prompt.py:5-42` `V`.
  - Time and step budgets: a forced "deliver now" turn at 90 % of the time (`loop.py:161-168`, `475-488`) `V`.
  - **Task decomposition** (splitting a task into subgoals) has **no module**. The model plans in its own reasoning `V` (no planner class exists in the tree).
- **In/Out:** in: messages (task, past steps, observation). Out: one or more tool calls. In your design: one `Action`.
- **Calls:** piece 8 (to build the context), piece 1 (the observation comes in through messages).
- **Hotspot:** the model can return **several tool calls in one response**. BU forces them to run one after another: `Tool(python, …, sequential=True)` (`loop.py:1252-1255`) plus `Repl.lock` (`BU repl/session.py:348`, used at `473`) `V`.

### Piece 4 — Action execution (mouse, keyboard, browser, OS APIs)
- **Job:** turn an `Action` into input events Chrome treats as real.
- **In BU/BH:**
  - `click_at_xy`: two separate CDP commands, `mousePressed` and `mouseReleased` (`BH helpers.py:234-254`) `V`.
  - `type_text`: `Input.insertText` (`256-257`); `press_key` (`355`); `scroll` (`386-387`); `goto_url` (`196-201`) `V`.
  - AX-based `click(id)` / `type(id, text)`: `BU ax.py:803-860` `V`.
  - **OS APIs** (real OS mouse/keyboard, outside the browser) are **not in BU**. BH has `macos.py`, but it only clicks Chrome's "Allow remote debugging?" popup through AppleScript (`BH macos.py:1`, `131`) `V`. Everything else goes through CDP `Input.*`.
- **In/Out:** in: an `Action` and a grounded point. Out: `ActionResult`; in BU, the cell's stdout and error text (`BU repl/session.py:603-611`).
- **Calls:** piece 0, piece 2.
- **Hotspot:** **one action is several CDP commands, and it is not atomic.** Cancel or time out between `mousePressed` and `mouseReleased` and the mouse stays "down" in the page `A` (I followed the code, I did not run it). BU's own warning: "A failed call may have partially executed: inspect, never replay uncertain actions automatically" (`BU agent/prompt.py:36`), and after a timeout: "Actions may already have happened; inspect before retrying" (`BU repl/session.py:608`) `V`.

### Piece 5 — State management (task environment, execution state)
- **Job:** one place that knows the run status, the current tab, the step count and the budget.
- **In BU/BH:**
  - Per-run state: the `Session` dataclass (`BU agent/loop.py:131-176`): `started`, `finalizing`, `budget_hit`, `messages`, `success`… `V`.
  - Per-tab state: the `Owner` dataclass in the daemon (`BH daemon.py:660-674`) `V`.
  - "One run at a time" guards: `Agent._running` and `browser._user` (`BU agent/service.py:462-473`) refuse a second concurrent run on the same Agent or Browser `V`.
- **In/Out:** in: step results. Out: `AgentState` snapshots.
- **Calls:** read by pieces 3, 6, 7 and 8.
- **Hotspot:** status changes from two directions: the loop sets `running → done`, while a human or a timeout sets `stopping`. In the daemon, `_switch` runs three changes concurrently with `asyncio.gather` and commits `o.current = tid` only after all succeed (`BH daemon.py:915-931`) `V`.

### Piece 6 — Verification (did the action work?)
- **Job:** compare the world before and after an action, and wait until the page has settled first.
- **In BU/BH:**
  - `AxHelpers._act` (`BU ax.py:765-788`): probe before (`775`), act (`779`), `settle()` (`783`, defined `406`), then `_change(before, after)` returns `navigated to … / page changed / no change` (`790-801`) `V`.
  - Network idle: `BU repl/network_idle.py:19-55` and `BH helpers.py:633-682`, which poll `drain_events()` for `Network.*` events `V`.
  - The prompt makes the model verify after every mutation (`BU agent/prompt.py:22`) `V`.
  - End-of-run **judge** (a second LLM call that grades the whole run): `BU agent/judge.py:69-80` (`Judgement`), `143` (`judge_run`); called from `BU agent/service.py:571-576`, `638` `V`.
- **In/Out:** in: before/after probes and the `Action`. Out: `verified: bool | None` plus a reason.
- **Calls:** pieces 0 and 1.
- **Hotspot:** the **event buffer**. Events wait in a per-owner `deque(maxlen=500)` (`BH daemon.py:665`, `BUF = 500` at `40`), and `drain_events` **empties** it (`BH daemon.py:1326-1329`). Two readers steal each other's events. BU says so: "That buffer is shared by every client of one daemon … another agent … would miss the dialogs and network events bu reads" (`BU ax.py:4-7`) `V`.

### Piece 7 — Recovery (timeouts, retries, stuck states, errors)
- **Job:** turn failures into either a retry, a "look again", a restart, or a clean stop.
- **In BU/BH:**
  - Per-cell timeout: kill and restart the worker (`BU repl/session.py:574`, `599-611`) `V`.
  - Run cancelled: kill the worker, then re-raise (`612-614`) `V`.
  - Browser lost: re-attach the daemon (`session.py:475-491`) `V`.
  - Stale CDP session: re-attach once (`BH daemon.py:1490-1498`) `V`.
  - Model errors: one retry per run, plus a per-request deadline (`BU agent/loop.py:490-540`, `746-754`) `V`.
  - Context too long: compact the history and retry (`loop.py:865-871`) `V`.
  - Whole-run budget: `asyncio.timeout(session.timeout_s)` (`loop.py:1367-1382`) `V`.
  - Dialog-aware CDP timeout (`BU repl/capture.py:151-176`) `V`.
  - No usable sandbox: launch again with `--no-sandbox` (`BU browser/local.py:431-435`) `V`.
  - **Stuck detection** ("same screen N times"): I found no stuck detector in BU `V` (none in the files I read). Only the step and time budgets end a looping run (`BU agent/loop.py:476-479`) `V`.
- **In/Out:** in: an exception and the context. Out: a decision (retry / re-observe / restart / fatal).
- **Calls:** everything.
- **Hotspot:** **where** the cancel lands. BU accepts that a cell may be half done and tells the model to look before redoing it (above).

### Piece 8 — Memory (history, previous actions, useful context)
- **Job:** keep what matters across steps within the context-window budget.
- **In BU:**
  - The message list *is* the memory: `Session.messages` (`BU agent/loop.py:145`) `V`.
  - **Compaction** (replace old messages with a summary written by the model): `Compaction` (`loop.py:810-863`) and `_compact` (`1014-1028`), which keeps the last 2 tool rounds `V`.
  - Only the last few screenshots are kept: `_prune_images` (`loop.py:1093-1118`) `V`.
  - Long-lived memory = REPL variables (`BU agent/prompt.py:7`) + files in the workspace + `checkpoint(..., partial=True)` → `partial.json` (`prompt.py:31`, `loop.py:170-176`) `V`.
  - Follow-up tasks resend the old transcript: `message_history` (`loop.py:1356`, `BU agent/service.py:553`) `V`.
- **In/Out:** in: `Step`s. Out: a list of LLM messages within the budget.
- **Calls:** piece 3 (the LLM writes the summaries).
- **Hotspot:** small. Compaction runs inside the same coroutine, just before a request (`loop.py:827-844`), so nothing else touches the list at that moment `A` (I saw no other writer).

### Piece 9 — Environment (Chrome in Docker)
- **Job:** start an isolated Chrome, know when it is *ready*, connect from the host, reset between tasks, and always clean up.
- **In BU:** BU's `Dockerfile` puts **the agent and Chromium in one container** (`BU Dockerfile:6-7`, `158-177`, `ENTRYPOINT ["browser-use"]` at `215`). Chrome runs with `--remote-debugging-port=0` (random port, `local.py:333`), and the healthcheck is commented out (`Dockerfile:212-213`) `V`. Smoke test: `BU docker/smoke.py:27-31` `V`. Container detection adds `--no-sandbox` (`local.py:354-357`) `V`. So BU does **not** cover your setup (Chrome in the container, agent on the host).
- **Who does:**
  - **steel-browser:** flags at `ST api/src/services/cdp/cdp.service.ts:1160-1230`. An nginx proxy publishes port 9223 and forwards to Chrome's `127.0.0.1:9222` (`ST api/nginx.conf:11-18`). Compose with a healthcheck: `ST docker-compose.yml:1-20` `V`.
  - **alpine-chrome:** `AC Dockerfile:1-28`; host connection and sandbox options in `AC README.md:68-108` `V`.
  - **Docker SDK from Python:** **none** of the projects I read uses it `V`. You'll be first-hand here.
- **In/Out:** in: image name and options. Out: a `ContainerHandle` and a CDP HTTP endpoint (`http://127.0.0.1:9223`).
- **Calls:** piece 0 connects to what it returns.
- **Hotspot:** "container running" ≠ "Chrome ready" (see traps). The Docker SDK is **blocking**, so calling it directly inside `async def` freezes the event loop `A` (standard asyncio fact). BU itself wraps every blocking browser call in `asyncio.to_thread` (`BU browser/browser.py:747`, `761`, `941-947`, `1001-1017`) `V`.

### The Chrome-in-Docker traps you listed, checked

| # | Trap | Status | Evidence |
|---|---|---|---|
| T1 | Host header must be an IP or `localhost` | **V (source)** | `CR devtools_http_handler.cc:140-148` `RequestIsSafeToServe`: no Host header → OK; otherwise `HostIsIPAddress() \|\| IsLocalHostname()`. Applied to HTTP (`500-504`) **and** WebSocket (`554-558`): "Host header is specified and is not an IP address or localhost." So `http://chrome:9222` from another container is refused. **Bonus:** `/json/version` builds `webSocketDebuggerUrl` from *your* Host header (`670-673`), so the URL it returns matches the address you used. Not run. |
| T2 | (new) DevTools binds to **127.0.0.1 only** | **V (source)**, surprising | Chrome: `CR remote_debugging_server.cc:86-95`, `131-157` listen on `"127.0.0.1"` or `"::1"` only. Headless: same (`CR headless_devtools.cc:41-55`). No bind-address flag is read in those files. So `-p 9222:9222` alone reaches nothing. Fix: a proxy *inside* the container that listens on `0.0.0.0` and forwards to `127.0.0.1:9222`. ST does exactly this with nginx (`nginx.conf:11-18`), even though it also passes `--remote-debugging-address=${env.HOST}` (`cdp.service.ts:1219`, HOST default `0.0.0.0` at `api/src/env.ts:10`). AC's README still says `--remote-debugging-address=0.0.0.0` works (`README.md:108`): **A** it was written for an older Chrome. I did not find the commit that removed the flag, so check this with a real run (`curl` from Windows). Note: ST's nginx forwards the client's Host unchanged (`nginx.conf:18`), so T1 still applies through it. |
| T3 | Sandbox in containers | **V** for what projects do; **A** for the kernel reason | `--no-sandbox`: "Disables the sandbox for all process types … for testing purposes only" (`CR sandbox/policy/switches.cc:42-44`). BU adds it when root or in a container (`local.py:354-357`) and retries with it on "No usable sandbox" (`431-435`). ST adds `--no-sandbox --disable-setuid-sandbox --no-zygote` when root or configured (`cdp.service.ts:1160-1162`, `1193-1195`). AC lists 3 options: `--no-sandbox`, `--cap-add=SYS_ADMIN`, or (best) a seccomp profile `chrome.json` (`README.md:68-94`). Why it fails at all: **A** Chrome's Linux sandbox needs user namespaces or a setuid helper, and Docker's default seccomp profile blocks the syscalls. Not read in source. |
| T4 | `/dev/shm` size | **V** flag meaning; **A** the default size | `--disable-dev-shm-usage`: "The /dev/shm partition is too small in certain VM environments, causing Chrome to fail or crash … a temporary directory will always be used" (`CR base/base_switches.h:150-154`). ST uses it (`cdp.service.ts:1166`), AC too (`Dockerfile:27`). Neither project's compose sets `shm_size` (`ST docker-compose.yml`) `V`. Docker's default `/dev/shm` is 64 MB: **A** (not checked). Verify with `docker exec <c> df -h /dev/shm`. Pick one: the flag, or `shm_size: 1gb`. |
| T5 | (new) Profile directory | **V (source)** | Google-branded Chrome **refuses** remote debugging on the default user-data-dir (`CR remote_debugging_server.cc:168-180`); Chromium builds skip the check (`171-173`). BU always passes `--user-data-dir` (`local.py:333`) `V`. Use a fresh `--user-data-dir` anyway: it gives you isolation and a cheap reset. |
| T6 | What "ready" means | **V** for what projects do | Process started ≠ DevTools answering. BU polls the `DevToolsActivePort` file or stderr `DevTools listening on ws://…` (`local.py:363-376`, loop `452-465`) `V`. BH reads `/json/version` → `webSocketDebuggerUrl` (`BH daemon.py:519`, `554`) `V`. ST's compose healthcheck polls its API with `start_period: 30s` (`docker-compose.yml:15-20`) `V`. Working definition for you: **ready = `GET /json/version` from the host returns 200 JSON with `webSocketDebuggerUrl`, AND a WebSocket connect + `Browser.getVersion` succeeds.** A "running" container can fail either one. |
| — | `--remote-allow-origins` | **V** meaning | "Enables web socket connections from the specified origins only" (`CR content_switches.cc:578-580`). ST passes `*` (`cdp.service.ts:1165`). It matters only if your client sends an `Origin` header; Python `websockets` does not by default **A**. |

### Piece 9 addition (2026-12-24): a visible, modern-looking desktop over VNC

**Decision:** Chrome runs **headed** (no `--headless`) on a virtual screen that you can watch over VNC. The desktop should look modern, not like an old Linux desktop.

**The stack inside the container, bottom to top** (all of it **A**: Debian bookworm package names and behaviour not yet checked by a real run):

| Layer | Program (Debian package) | Job |
|---|---|---|
| Fake monitor | `Xvfb` (`xvfb`) | A screen in memory, e.g. `:99`, `1920x1080x24`. **Depth 24 is required**: a compositor needs it for transparency. |
| Window manager | `xfwm4` (`xfwm4`) | Draws title bars and lets windows move, resize and maximize. Start it with **its own compositor off** (`--compositor=off`), because picom does that job. Two compositors fight. |
| Compositor | `picom` (`picom`) | Shadows, rounded corners, fades, transparency. On Xvfb use `--backend xrender`: Xvfb usually has no GPU or OpenGL, so the `glx` backend fails. |
| Dock | `plank` (`plank`) | A macOS-style dock. It probably needs a D-Bus session (`dbus-x11`, start it with `dbus-launch`). |
| Look | GTK theme + icons (`arc-theme`, `papirus-icon-theme`), fonts, wallpaper (`feh --bg-fill <image>`) | xfwm4 draws no wallpaper (that is xfdesktop's job), so something else must set it. |
| Screen sharing | `x11vnc` (`x11vnc`) | Sends the screen out on port 5900. Publish it as `127.0.0.1:5900:5900` only, and set a password. |
| Readiness tool | `xdpyinfo` (`x11-utils`) | `xdpyinfo -display :99` succeeds only once the screen is up. |

**Start order matters (the same "running ≠ ready" race as Chrome, one level down):** Xvfb → *wait until `xdpyinfo` succeeds* → D-Bus → xfwm4 → picom → plank and wallpaper → x11vnc → Chrome (`--start-maximized`, `DISPLAY=:99`) → socat. If you start xfwm4 before the screen is ready, it exits with "cannot open display". The entrypoint must still exit if **Chrome, Xvfb or socat** dies. Whether a dock or compositor crash should stop everything is your decision: write down your choice.

**Costs, to know rather than to avoid:**
- More RAM and CPU, and a bigger image. picom on xrender uses CPU for effects.
- CDP `Page.captureScreenshot` captures **only the page**, so the desktop does not change what the agent sees in Stage A. It **does** matter later for desktop-level CUAs, which take screenshots of the whole screen: shadows, animations and the dock then become part of the observation. For a reproducible evaluation set, turn animations off or keep them fixed.

**Build it in sub-stages, with one commit each:** 3a Xvfb + x11vnc + Chrome (plain, no window manager), *see it in a VNC viewer* → 3b + xfwm4 → 3c + picom → 3d + plank, theme, wallpaper.

---

## 2. ONE STEP, TRACED (browser-use, real code)

Markers: **[C]** = runs concurrently with something else, **[R]** = a recovery point.

1. `BU agent/service.py:452` `Agent.run`. Refuses a second concurrent run (`462-468`), then `_run` (`471`).
2. `service.py:537-552` builds the `Repl`; `555` builds the `Session`; `560` calls `loop.run`.
3. `BU agent/loop.py:1367` `budget = asyncio.timeout(session.timeout_s)` **[R: whole-run timeout]**, then `1372` `agent.run(...)` (Pydantic AI; I did not read its internals **A**).
4. **Before the LLM is asked** (each step):
   - `loop.py:468` `BrowserLoop.before_model_request`: drops old screenshots (`471`, `_prune_images` `1093`), then checks budgets (`476-483`) and forces a delivery turn **[R]**.
   - `loop.py:827` `Compaction.prepare_model_request` (memory, piece 8).
   - `loop.py:490-495` sets a deadline for this request (`_deadlines` `746`) **[R]**.
5. **LLM decides:** it returns a `python` tool call whose `code` contains observe + ground + act in one cell. Provider errors are retried in `loop.py:501-540` **[R]**.
6. `loop.py:179` `python()` → `195` `await repl.call('exec', code, min(cell_timeout + grace, time_left))`.
7. `BU repl/session.py:470` `Repl.call`:
   - `async with self.lock` (`473`) **[C: serialises parallel tool calls]**.
   - `_call` (`563`): (re)starts the worker if dead (`567-568`) **[R]**; writes one JSON line (`572-573`); waits under `asyncio.timeout(timeout)` (`574`) for the reply whose `n` matches (`595`: "never hand one call another call's answer").
   - On timeout: kill the worker, return `CellTimeout` (`599-611`) **[R]**. On cancel: kill, re-raise (`612-614`) **[R]**.
8. **Worker process** `BU repl/worker.py:1326`: reads the line; starts an output pump thread (`1337`) **[C]**; `_back_to_agent_tab()` (`1345`); runs the cell (`1347`).
9. **Observe** (inside the cell): `screenshot()` → `BU repl/capture.py:108-132` (hidden-tab fallback **[R]**), or `cdp('Accessibility.getFullAXTree')` (`BU agent/prompt.py:18`), or `bu.state()` (`BU ax.py:488`).
10. **Ground:** `DOM.getBoxModel` centre (`prompt.py:19-21`), or `bu.click(id)` → `BU ax.py:803` → `_point` (`702-755`): hit-test (`721`), "Target covered" error (`755`) **[R]**.
11. **Act:** `click_at_xy` (`BH helpers.py:234`) → `cdp()` (`96`) → `_send()` (`72-93`): a blocking socket with `settimeout` (`79`), raising `_IPCResponseTimeout` (`82-89`) **[R]**. BU wraps `cdp` with a dialog-aware timeout (`BU repl/capture.py:151-176`) **[R]**.
12. **Daemon:**
    - `_ipc_handler` (`BH daemon.py:1502`). `asyncio.start_server` (`BH _ipc.py:249`) runs one handler task per connection **[C]** (stdlib behaviour, **A** for the docs).
    - `Daemon.handle` (`1256`) → `_handle` (`1288`) → `_send` (`1445`).
    - `_current` (`1482`→`878`, holds `o.lock`) → `_session` (`1485`→`889`, holds `o.lock`, attaches with `flatten=True` at `899`) → `self.cdp.send_raw(...)` (`1489`).
    - Stale session: re-attach (`1490-1498`) **[R]**.
13. **cdp-use** `CU client.py:361` `send_raw`: `msg_id += 1` (`372`), creates a `Future` (`383`), stores it in `pending_requests` (`384`), `ws.send` (`386`), `return await future` (`389`). **No timeout here.**
14. **Reader task** `CU client.py:302` `_handle_messages` **[C: runs alongside every sender]**:
    - `recv` (`309`). Response → pop the Future, set its result or exception (`313-327`).
    - Event → `await self._event_registry.handle_event(...)` (`336`). The daemon has wrapped that function (`BH daemon.py:1241-1245`) → `_record_event` (`1032`) → `_route_event` (`1038`) → `o.events.append(...)` (`1065`).
    - On socket close: fail every pending Future (`346-352`) **[R]**.
15. **Verify:**
    - ultrafast mode: `_act` does before/after + `settle` (`BU ax.py:775-785`).
    - default mode: the model's own code checks (`prompt.py:22`).
    - `wait_for_network_idle` drains the event buffer (`BU repl/network_idle.py:19-55`).
16. Worker after the cell: prints `bu.state()` if anything acted (`worker.py:1361-1363`), then sends the result (`1388-1401`).
17. Back in `Repl.call`:
    - Browser connection lost → reattach (`session.py:475-491`) **[R]**.
    - `after_cell` notices (blocked domains) (`492-500`).
    - Secrets redacted (`501`).
18. `python()` returns `[text, *screenshots]` (`loop.py:201-213`). It joins the message list (state + memory). Next step → back to 4.
19. End of run: final screenshot and judge (`service.py:571-576`, `638`; `BU agent/judge.py:143`).

**What runs concurrently in BU:**
- **Your process:** the agent coroutine, plus `asyncio.to_thread` workers for blocking browser calls (`BU browser/browser.py:747…1420`).
- **Worker process:** the output pump thread (`worker.py:1337`), the AX event thread (`ax.py:301`), and a `ThreadPoolExecutor(8)` (`ax.py:298`).
- **Daemon:** IPC handler tasks, `sweeper`, `_watch_cdp`, `stop.wait` (`BH daemon.py:1527-1528`), and cdp-use's reader task (`CU client.py:278`).

---

## 3. DIAGRAM (your project)

```
╔══════════════════════ HOST: your Python process, ONE asyncio event loop ═══════════════════════╗
║                                                                                                ║
║  [control task]──stop/pause (asyncio.Event)──┐                                                 ║
║   (keyboard / UI)                            ▼                                                 ║
║  ┌───────────────────────────── AGENT LOOP task  (loop.py) ─────────────────────────────────┐  ║
║  │  AgentState (state.py)  ◄────────── Step ───────────┐      Memory (memory.py)            │  ║
║  │        │                                            │        ▲ steps   │ context         │  ║
║  │        ▼                                            │        │         ▼                 │  ║
║  │   ┌─────────┐  Observation  ┌──────────┐  Action  ┌──────────┐ point ┌───────┐           │  ║
║  │   │ OBSERVE │──────────────►│   PLAN   │─────────►│  GROUND  │──────►│  ACT  │           │  ║
║  │   │ (1)     │               │ (3) LLM  │          │   (2)    │       │  (4)  │           │  ║
║  │   └─────────┘               └──────────┘          └──────────┘       └───┬───┘           │  ║
║  │        ▲                                                                 │ ActionResult  │  ║
║  │        │          ┌──────────── VERIFY (6) ◄────────────────────────────┘               │  ║
║  │        └──────────┤  before/after probe, settle                                         │  ║
║  │                   └─ RECOVER (7) wraps act+verify: timeouts, retries, re-observe         │  ║
║  └──────────────────────────────┬───────────────────────────────────────────────────────────┘  ║
║          await cdp.send(method, params, session_id=..., timeout=...)  │  await subscription    ║
║  ┌──────────────────────────────▼──────────────── CDP CLIENT (cdp/client.py) ─────────────────┐║
║  │  pending: {id → Future}   ◄── SHARED: send() adds, reader pops, close() fails all         │║
║  │  per-tab asyncio.Lock      ◄── SHARED: two coroutines on one tab                          │║
║  │  [READER task]  ws.recv() forever ── has id? → future.set_result / set_exception          │║
║  │                                  └── event?  → events Queue(maxsize=N) ──► [DISPATCHER     │║
║  │                                                 (backpressure point)        task]→handlers │║
║  └──────────────────────────────▲────────────────────────────────────────────────────────────┘║
║  ENV (env/container.py): Docker SDK via asyncio.to_thread → start, wait_ready, reset, remove   ║
╚═════════════════════════════════╪══════════════════════════════════════════════════════════════╝
       WebSocket  ws://127.0.0.1:9223/devtools/browser/<id>     (Host header must be IP or localhost: T1)
       HTTP       http://127.0.0.1:9223/json/version            (ready check: T6)
╔═════════════════════════════════╪════════════════ DOCKER CONTAINER ════════════════════════════╗
║   0.0.0.0:9223  [proxy: socat/nginx] ─────► 127.0.0.1:9222  Chrome DevTools server (T2)        ║
║   Chrome browser process ── target A (tab) ⇄ session S1 ── renderer process                    ║
║                          └─ target B (tab) ⇄ session S2 ── renderer process                    ║
║   /dev/shm (T4)        /tmp/profile = --user-data-dir (T5), thrown away on reset               ║
╚════════════════════════════════════════════════════════════════════════════════════════════════╝
```

Concurrent tasks in *your* process: **reader task** (1 per connection), **dispatcher task** (1 or more), **agent loop task**, **control task**, plus short-lived **`to_thread`** jobs (Docker SDK, OCR, `/json/version` if you use a sync HTTP lib).

---

## 4. SKELETON

### Layout

```
browser-agent/
  pyproject.toml
  docker/
    Dockerfile            # Chrome-only image (sketch below)
    entrypoint.sh         # starts Chrome + proxy, exits if either dies
    docker-compose.yml
  agent/
    types.py              # core data types (everything else imports these)
    cdp/
      client.py           # piece 0a: async CDP client (reader task, pending map, events)
      browser.py          # piece 0b: targets, sessions, tabs, per-tab locks
    observe.py            # piece 1
    ground.py             # piece 2
    plan.py               # piece 3
    act.py                # piece 4
    state.py              # piece 5
    verify.py             # piece 6
    recover.py            # piece 7
    memory.py             # piece 8
    env/
      container.py        # piece 9
    control.py            # human stop/pause (concurrency track)
    loop.py               # wires one step: observe → plan → ground → act → verify → record
  experiments/            # tiny scripts that SHOW each race (one per concept)
  tests/                  # one test per fix, fails without it
```

### `agent/types.py` — core data types (define these first)

```python
"""Plain data passed between pieces. No I/O, no asyncio in here."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal

ActionKind = Literal["click", "type", "press", "scroll", "navigate", "wait", "done"]
Change = Literal["navigated", "page_changed", "no_change", "unknown"]
RunStatus = Literal["starting", "running", "paused", "stopping", "done", "failed"]

@dataclass(frozen=True)
class ElementRef:
    """One interactive node from the AX tree, as the LLM sees it."""
    backend_node_id: int          # Chrome's id; dies on navigation
    role: str                     # "button", "textbox", ...
    name: str                     # accessible name ("Submit")
    bbox: tuple[float, float, float, float] | None  # x, y, w, h at observe time (may be stale)

@dataclass(frozen=True)
class Observation:
    """What the agent saw at one moment. Immutable: a later change is a new Observation."""
    step: int
    url: str
    title: str
    loader_id: str                # changes on every navigation; used by verify
    ax_text: str                  # compact text for the LLM
    elements: dict[int, ElementRef]
    screenshot_png: bytes | None
    taken_at: float               # time.monotonic()
    errors: tuple[str, ...] = ()  # partial failures (e.g. screenshot timed out)

@dataclass(frozen=True)
class Action:
    """One decision from the planner."""
    kind: ActionKind
    target: int | None = None     # backend_node_id, if element-based
    x: float | None = None        # if coordinate-based (visual grounding)
    y: float | None = None
    text: str | None = None
    url: str | None = None
    reason: str = ""              # the model's short why (for memory/debugging)

@dataclass(frozen=True)
class ActionResult:
    """What executing an Action produced (before verification)."""
    ok: bool
    error: str | None = None
    change: Change = "unknown"
    extracted: str | None = None
    duration_s: float = 0.0
    maybe_partial: bool = False   # True if interrupted mid-action: inspect before retrying

@dataclass
class Step:
    """One full turn of the loop."""
    index: int
    observation: Observation
    action: Action | None = None
    result: ActionResult | None = None
    verified: bool | None = None  # None = could not tell
    started_at: float = 0.0
    ended_at: float = 0.0

@dataclass
class AgentState:
    """Execution state of one task. Only state.py mutates it."""
    task: str
    status: RunStatus = "starting"
    steps: list[Step] = field(default_factory=list)
    target_id: str | None = None
    session_id: str | None = None
    consecutive_failures: int = 0
    started_at: float = 0.0
    max_steps: int = 30
```

### `agent/cdp/client.py` — piece 0a: one WebSocket, many concurrent commands

```python
"""Async CDP client: one reader task owns ws.recv(); senders await Futures."""
from collections.abc import Awaitable, Callable

class CDPError(Exception):
    """Chrome answered {"error": {...}}. Carries .code, .message, .method."""

class CDPTimeout(TimeoutError):
    """No answer within the per-command timeout. Carries .method, .timeout."""

class CDPConnectionClosed(ConnectionError):
    """The socket closed (or the reader died) while this command was pending."""

class EventSubscription:
    """A bounded buffer of matching events, created BEFORE you trigger them."""
    async def next(self, timeout: float) -> dict:
        """Return the next matching event's params, or raise CDPTimeout."""
    def close(self) -> None:
        """Stop receiving events; drop the buffer."""

class CDPClient:
    def __init__(self, ws_url: str, *, default_timeout: float = 10.0, event_queue_size: int = 1000) -> None:
        """Store config only. No I/O."""
    async def connect(self) -> None:
        """Open the WebSocket, start the reader and dispatcher tasks, KEEP references to both."""
    async def close(self) -> None:
        """Cancel tasks, fail every pending Future with CDPConnectionClosed, close the socket. Idempotent."""
    async def send(self, method: str, params: dict | None = None, *,
                   session_id: str | None = None, timeout: float | None = None) -> dict:
        """Send one command, await its result. On timeout OR cancellation, remove its id from
        the pending map before re-raising. Raises CDPError / CDPTimeout / CDPConnectionClosed."""
    def subscribe(self, method: str, *, session_id: str | None = None, maxsize: int = 100) -> EventSubscription:
        """Register interest in an event. Call this BEFORE the command that causes it."""
    def on(self, method: str, handler: Callable[[dict, str | None], Awaitable[None] | None]) -> None:
        """Register a handler. Handlers run in the dispatcher task, never in the reader."""
    async def _reader(self) -> None:
        """The ONLY caller of ws.recv(). Responses resolve Futures; events go to the bounded queue.
        Whatever ends this loop (close, bad JSON, bug), fail all pending before returning."""
    async def _dispatcher(self) -> None:
        """Pull events from the queue, feed subscriptions and handlers. A slow or raising handler
        must not stop the reader."""
    def _fail_all_pending(self, exc: BaseException) -> None:
        """Set exc on every pending Future that is not done; clear the map."""
```

### `agent/cdp/browser.py` — piece 0b: targets, sessions, tabs

```python
"""Tabs as (target_id, session_id) with one asyncio.Lock each."""
import asyncio
from dataclasses import dataclass, field

@dataclass
class Tab:
    target_id: str
    session_id: str
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)  # one action at a time per tab

class BrowserRuntime:
    @classmethod
    async def connect(cls, http_endpoint: str, *, timeout: float = 10.0) -> "BrowserRuntime":
        """GET {http_endpoint}/json/version, read webSocketDebuggerUrl, connect a CDPClient."""
    async def new_tab(self, url: str = "about:blank") -> Tab:
        """Target.createTarget, Target.attachToTarget(flatten=True), enable Page/Network/Runtime."""
    async def get_tab(self, target_id: str) -> Tab:
        """Return the Tab, attaching once even if two coroutines ask at the same moment."""
    async def list_tabs(self) -> list[dict]:
        """Target.getTargets filtered to type == 'page'."""
    async def close_tab(self, tab: Tab) -> None:
        """Target.closeTarget; forget its session."""
    async def close(self) -> None:
        """Close the CDP client. Does NOT stop Chrome (env/container.py owns that)."""
```

### Pieces 1–8

```python
# agent/observe.py — piece 1: turn the page into an Observation
async def take_screenshot(tab: Tab, *, timeout: float = 10.0) -> bytes:
    """Page.captureScreenshot (PNG). Raises CDPTimeout on a frozen/hidden page."""
async def get_ax_snapshot(tab: Tab) -> tuple[str, dict[int, ElementRef]]:
    """Accessibility.getFullAXTree → interactive nodes keyed by backendDOMNodeId + compact text."""
async def get_page_info(tab: Tab) -> dict:
    """url, title, loaderId, viewport size, scroll position."""
async def observe(tab: Tab, step: int, *, with_screenshot: bool = True) -> Observation:
    """Run the reads concurrently (gather); one failing read degrades the Observation, not the step."""
def ocr(png: bytes) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Optional, CPU-bound: call through asyncio.to_thread. (Not in browser-use.)"""

# agent/ground.py — piece 2: Action target → viewport point
class TargetCovered(Exception):
    """Another element is on top of the target at the click point."""
class StaleElement(Exception):
    """The backend_node_id no longer exists (navigation, re-render)."""
async def resolve_point(tab: Tab, el: ElementRef) -> tuple[float, float]:
    """Scroll into view, box centre via DOM.getBoxModel, hit-test with DOM.getNodeForLocation."""
def image_to_viewport(x: float, y: float, *, image_size: tuple[int, int],
                      viewport: tuple[float, float]) -> tuple[float, float]:
    """Map screenshot pixels to CSS pixels (device pixel ratio, resized images)."""

# agent/plan.py — piece 3: messages → Action
SYSTEM_PROMPT: str
def build_messages(state: AgentState, obs: Observation, memory: "Memory") -> list[dict]:
    """System prompt + compacted history + current observation (text + optional image)."""
async def decide(messages: list[dict], *, timeout: float) -> Action:
    """One LLM call (async HTTP client), parsed into an Action. Raises on timeout/invalid output."""
def parse_action(tool_call: dict) -> Action:
    """Validate the model's tool call; reject unknown kinds and missing fields."""

# agent/act.py — piece 4: Action → CDP Input.* commands
async def execute(tab: Tab, action: Action, point: tuple[float, float] | None) -> ActionResult:
    """Dispatch on action.kind. A multi-command action must not be cut in half by cancellation."""
async def click(tab: Tab, x: float, y: float) -> None:
    """mouseMoved, mousePressed, mouseReleased."""
async def type_text(tab: Tab, text: str) -> None:
    """Input.insertText into the focused element."""
async def press_key(tab: Tab, key: str) -> None:
    """keyDown + keyUp with the right code/keyCode."""
async def scroll(tab: Tab, x: float, y: float, dy: float) -> None:
    """mouseWheel at (x, y)."""
async def navigate(tab: Tab, url: str) -> None:
    """Page.navigate; does NOT wait for load (verify does)."""

# agent/state.py — piece 5: the only writer of AgentState
class StateStore:
    def __init__(self, task: str, *, max_steps: int) -> None:
        """Create AgentState(status='starting')."""
    def start_step(self, obs: Observation) -> Step:
        """Append a new Step; refuse if status is not 'running'."""
    def finish_step(self, step: Step, action: Action, result: ActionResult, verified: bool | None) -> None:
        """Fill the Step, update consecutive_failures."""
    def set_status(self, new: RunStatus) -> None:
        """Allow only legal transitions (e.g. never done → running)."""
    def snapshot(self) -> AgentState:
        """A copy for readers (UI, memory) so they never see a half-updated state."""

# agent/verify.py — piece 6: did it work?
@dataclass(frozen=True)
class PageProbe:
    url: str
    loader_id: str
    node_count: int
    focused_node: int | None
async def probe(tab: Tab) -> PageProbe:
    """Cheap snapshot of 'what page is this and roughly how big'."""
async def wait_settled(tab: Tab, sub: EventSubscription, *, quiet_ms: int = 500, cap_s: float = 5.0) -> bool:
    """True when no Network/DOM activity for quiet_ms (sub was made BEFORE the action)."""
def classify_change(before: PageProbe, after: PageProbe) -> Change:
    """navigated / page_changed / no_change."""
def check_expectation(action: Action, before: PageProbe, after: PageProbe) -> bool | None:
    """Did the change match what this kind of action should do? None = cannot tell."""

# agent/recover.py — piece 7
def classify_error(exc: BaseException) -> Literal["retry", "reobserve", "restart_browser", "fatal"]:
    """Map exceptions (CDPTimeout, StaleElement, CDPConnectionClosed, ...) to a decision."""
async def with_retry(fn: Callable[[], Awaitable[T]], *, attempts: int, base_delay: float,
                     retry_on: tuple[type[BaseException], ...]) -> T:
    """Retry with exponential backoff; never swallow CancelledError."""
class StuckDetector:
    def __init__(self, window: int = 3) -> None:
        """Remember the last `window` (url, ax_text hash, action) triples."""
    def update(self, obs: Observation, action: Action | None) -> bool:
        """True if the agent repeats itself with no change."""
async def dismiss_dialog_if_open(tab: Tab) -> str | None:
    """If a JS dialog froze the page, handle it and return its message."""

# agent/memory.py — piece 8
class Memory:
    def add(self, step: Step) -> None:
        """Record a finished Step."""
    def recent(self, n: int) -> list[Step]:
        """Last n steps, full detail."""
    async def compact(self, summarize: Callable[[str], Awaitable[str]], *, keep_last: int) -> None:
        """Replace older steps with one summary; drop old screenshots."""
    def to_messages(self, *, max_chars: int) -> list[dict]:
        """History for the planner, within budget."""
```

### Piece 9 and control

```python
# agent/env/container.py — piece 9
@dataclass(frozen=True)
class ContainerHandle:
    id: str
    name: str
    cdp_http: str   # e.g. "http://127.0.0.1:9223"

class ChromeContainer:
    def __init__(self, image: str, *, host_port: int | None = None, shm_size: str = "1g") -> None:
        """Config only. host_port None = let Docker pick a free one."""
    async def start(self) -> ContainerHandle:
        """docker SDK run(...) through asyncio.to_thread (the SDK blocks)."""
    async def wait_ready(self, *, timeout: float = 30.0) -> str:
        """Poll /json/version until 200 + webSocketDebuggerUrl; return it. Fail fast if the container exited."""
    async def reset(self) -> None:
        """Clean state between tasks (restart container, or close targets + fresh profile)."""
    async def stop(self) -> None:
        """Remove the container. Call it from `finally`, so it also runs after cancellation."""
    async def logs(self, tail: int = 100) -> str:
        """Last lines of Chrome's output, for error messages."""

# agent/control.py — human stop / pause
class StopRequested(Exception):
    """Raised at a safe point when a stop was requested."""
class RunControl:
    def request_stop(self) -> None:
        """Set the stop flag (asyncio.Event). Safe to call from the control task."""
    def pause(self) -> None:
        """Clear the 'running' Event."""
    def resume(self) -> None:
        """Set the 'running' Event."""
    async def checkpoint(self) -> None:
        """Called by the loop BETWEEN actions: raise StopRequested, or wait while paused."""

# agent/loop.py — wiring
async def run_step(store: StateStore, tab: Tab, memory: Memory, control: RunControl) -> Step:
    """observe → plan → ground → act → verify → record, with control.checkpoint() between phases."""
async def run_task(task: str, *, env: ChromeContainer, control: RunControl,
                   max_steps: int = 30, step_timeout: float = 60.0) -> AgentState:
    """Start env, wait ready, connect, loop run_step, ALWAYS clean up (finally)."""
```

### Docker sketch (comments only; you write the commands)

```dockerfile
# docker/Dockerfile — Chrome ONLY. The agent stays on the host.
# FROM a slim Debian image                         [A: any base with a `chromium` package]
# RUN install: chromium, fonts (else text renders as boxes), socat (T2 proxy), curl (healthcheck)
#     (steel-browser installs chromium at ST api/Dockerfile:92; alpine-chrome adds fonts at AC Dockerfile:4-11)
# RUN create a non-root user, USER it               (T3: BU and AC both run Chrome non-root:
#                                                    BU Dockerfile:103-114,207; AC Dockerfile:15-20)
# COPY entrypoint.sh, which must:
#   1) start chromium --headless=new --remote-debugging-port=9222 --user-data-dir=<fresh tmp dir>
#      --no-first-run --no-default-browser-check   + your T3 choice (sandbox) + your T4 choice (shm)
#   2) start the proxy: listen 0.0.0.0:9223 → 127.0.0.1:9222   (T2; ST uses nginx: ST api/nginx.conf:11-18)
#   3) exit if EITHER process dies, so Docker sees the failure  [A]
# HEALTHCHECK: curl http://127.0.0.1:9222/json/version INSIDE the container (Host = 127.0.0.1, so T1 passes)
# EXPOSE 9223
```

```yaml
# docker/docker-compose.yml
# services:
#   chrome:
#     build: .
#     ports: ["127.0.0.1:9223:9223"]   # bind to host loopback ONLY: CDP = full control of the browser
#     shm_size: "1gb"                  # T4, if you don't use --disable-dev-shm-usage
#     init: true                       # [A] reap zombie child processes; ST uses tini (ST api/Dockerfile:112)
#     healthcheck: interval/timeout/retries/start_period   (pattern: ST docker-compose.yml:15-20)
#     # security_opt: ["seccomp=./chrome.json"]   # T3, safest option (AC README.md:85-94, AC chrome.json)
```

---

## 5. BUILD ORDER

**Stage A: thin end-to-end, sync is fine.** The goal is one ugly task working from start to finish.

| Step | Build | Teaches | Your client covers? |
|---|---|---|---|
| A1 | Run the Chrome container with the CLI; `curl` `/json/version` from Windows. Hit T1/T2 on purpose (try `-p 9222:9222` without a proxy). | "running" ≠ "ready"; reading a failure | — |
| A2 | Connect your **sync** client to `webSocketDebuggerUrl`; `Target.createTarget` + `attachToTarget(flatten=True)`; `Page.navigate`. | targets vs sessions | **Yes**: `call()`, `sessionId`, flatten |
| A3 | `observe`: screenshot + AX tree → `Observation`. | the CDP data shapes | yes (just calls) |
| A4 | `ground` + `act`: box centre → `Input.dispatchMouseEvent`. | CSS pixels vs image pixels | yes |
| A5 | `plan`: one LLM call → `Action`. | tool-call parsing | — |
| A6 | `loop`: observe → plan → act for N steps; `state` + `memory` as plain lists. | the whole shape | — |
| A7 | `verify`: before/after `PageProbe`. | "no change" is information | partly (your events list) |

**Where sync stops working (A8): async becomes NECESSARY here.** Make a page that calls `alert()` when you click. Chrome sends `Page.javascriptDialogOpening` while your next command is still waiting for its answer. That command will never be answered until someone handles the dialog: "the page's JS thread is frozen until the dialog is handled" (`BH helpers.py:212-214`; `BU ax.py:300`) `V`.

A sync `call()` sits in `recv()` waiting for *its* id, so it cannot react to the event that is blocking that id. You can patch it (check the events list inside `call`), but then you also need:
- a per-command timeout,
- a human "stop" signal arriving during `recv()`,
- a second tab working at the same time.

Each of those means "wait for several things at once". That is exactly what one reader task plus Futures gives you. **That is the moment.**

**Stage B: make it robust (async).**

| Step | Build | Concurrency concept (experiment → fix → test) |
|---|---|---|
| B1 | Async `CDPClient`: reader task, pending map, per-command timeout, cleanup on cancel, fail all pending on close | event loop, `create_task` **and keeping a reference**, `Future`, `asyncio.timeout`/`wait_for`, `CancelledError` + `finally`, `gather`. Contrast: CU has no per-command timeout (`client.py:389`). A cancelled or timed-out command **stays in `pending_requests`**; when its late reply arrives, the code takes the `future.done()` branch and logs a misleading "duplicate response" (`client.py:316-327`). If the reader dies from a non-close error (`353-359`), the socket stays open, so a later `send_raw` waits **forever**. BH works around this with `asyncio.wait_for` at call sites (`BH daemon.py:923,1024,1139,1636`) and ends the whole daemon when the reader task ends (`1595-1604`). All `V(code)`, not run. |
| B2 | Event dispatch that cannot block the reader | slow-handler bug: CU **awaits each handler inside the reader** (`client.py:336`, `registry.py:63-69`), so a slow handler delays every response. If a handler raises past the registry, the reader dies, and BH's comment says so: "an error here would end the websocket reader and with it the daemon" (`BH daemon.py:1033`). Fix: bounded `asyncio.Queue` + dispatcher task → **backpressure** decision (block / drop oldest / drop newest). BH chose drop-oldest: `deque(maxlen=500)` (`daemon.py:665`). |
| B3 | `BrowserRuntime.get_tab` + per-tab lock | **check-then-act race** (two coroutines both see "not attached" and attach twice) → `asyncio.Lock`. Same pattern as BH `_session` under `o.lock` (`daemon.py:892-913`). Then two coroutines acting on one tab → `Tab.lock`. |
| B4 | `EventSubscription` + `wait_settled` | **lost-wakeup race**: subscribing *after* `Page.navigate` misses a fast `loadEventFired`. Fix: subscribe first. `asyncio.Event`. Plus the multi-consumer drain problem BU documents (`ax.py:4-7`). |
| B5 | `ChromeContainer` with the Docker SDK | blocking code inside async → `asyncio.to_thread` (the experiment: a heartbeat task that stops ticking while `docker.run` blocks). Readiness poll with a deadline. Cleanup in `finally` even when cancelled. |
| B6 | Recovery: retries, stuck detection, browser restart | `with_retry` that never swallows `CancelledError`; reconnect = fail pending, then a new client; backoff. |
| B7 | `RunControl`: human stop/pause | **cooperative cancellation at safe points**: `checkpoint()` between actions; `asyncio.shield` around a multi-command action (so press/release isn't split); the difference between "stop requested" and `task.cancel()`. BU's only stop is `task.cancel()` (`BU agent/service.py:77-78`; pause/resume were removed: `183-194`) `V`. |
| B8 | Memory compaction, screenshot pruning | (little concurrency) the background-summary variant: summary finishing *after* the next step started → stale context. |
| B9 | Several tasks at once, one container each | `gather` + `asyncio.Semaphore` as backpressure on how many Chromes run; one asyncio primitive per loop (BU recreates its lock when the loop changes: `BU repl/session.py:471-472`). |
