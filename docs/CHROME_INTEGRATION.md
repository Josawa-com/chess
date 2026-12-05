# Chrome Integration

Phase 2 connects NEXUS CHESS AI to a **dedicated** Google Chrome instance through
the Chrome DevTools Protocol (CDP), using Playwright's async API.

Tested with:

- Windows 11
- Google Chrome `157.0.8103.81`
- Playwright Python `1.65.3`
- Python `3.12.16`

## 1. Chrome discovery

`ChromeLocator` checks, in order:

1. `CHESS_AI_BROWSER__CHROME_EXECUTABLE`
2. `%ProgramFiles%\Google\Chrome\Application\chrome.exe`
3. `%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe`
4. `%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe`
5. Windows registry `App Paths\chrome.exe`
6. `chrome.exe` on `PATH`

If the configured path exists but the file is missing, the command fails with a
clear error. It does not silently try a different Chrome.

## 2. Dedicated profile

Default:

```text
%LOCALAPPDATA%\NexusChess\ChromeProfile
```

The main Chrome profile is rejected by configuration validation. Chrome 136+
requires a non-default user-data directory for remote debugging; this dedicated
directory satisfies that requirement.

Override:

```powershell
$env:CHESS_AI_BROWSER__USER_DATA_DIR = "D:\NexusChess\ChromeProfile"
```

## 3. Launch

```powershell
uv run chess-ai browser launch
```

The launcher:

1. discovers Chrome;
2. refuses to launch if the configured port already hosts an external CDP
   endpoint;
3. starts a detached managed process with:
   - `--remote-debugging-port=<port>`
   - `--remote-debugging-address=127.0.0.1`
   - `--user-data-dir=<dedicated profile>`
   - `--no-first-run`
   - `--no-default-browser-check`
   - `--headless=new` only when configured
4. writes ownership (`PID`, creation time, executable, endpoint, profile) before
   waiting for CDP;
5. polls `/json/version`;
6. attaches with Playwright `chromium.connect_over_cdp()`;
7. enumerates tabs and selects the first tab;
8. disconnects Playwright while leaving Chrome running.

Unsafe arguments are rejected, including:

- `--remote-allow-origins=*`
- `--disable-web-security`
- `--no-sandbox`

## 4. Status

```powershell
uv run chess-ai browser status
uv run chess-ai browser status --json
```

Shows:

- ownership (`MANAGED`, `ATTACHED`, `NONE`)
- actual CDP reachability
- Chrome version from `/json/version`
- PID
- endpoint
- dedicated profile
- selected tab ID
- whether Playwright connects on demand

`CDP reachable: yes` means the localhost endpoint actually responded; it does not
claim that a persistent Playwright connection is currently held.

## 5. Connection lifecycle

`CDPManager` supports:

- connect;
- disconnect;
- reconnect;
- health check;
- timeout;
- browser-disconnected detection.

`browser.close()` on a Playwright CDP Browser closes the client connection, not
the Chrome process. This was verified in tests: the endpoint remains reachable
after `browser disconnect`.

## 6. Ownership and stop

```powershell
uv run chess-ai browser disconnect   # close CDP, leave Chrome
uv run chess-ai browser stop         # stop owned Chrome only
```

`browser stop`:

- requires a managed registry;
- verifies PID and process creation time;
- verifies executable path;
- terminates only that verified process tree;
- clears the registry.

It never kills processes by the name `chrome.exe`.

If the endpoint is reachable but no managed registry exists, the browser is treated
as **attached** and is not stopped. A stale managed registry whose PID is gone is
cleared without killing anything.

## 7. Tabs

```powershell
uv run chess-ai browser tabs
uv run chess-ai browser select --tab <target-id>
```

Tab IDs are CDP target IDs from `Target.getTargetInfo().targetId`. They are stable
for the life of the page target and are not list indexes. Selection is persisted
in `data/browser-state.json`; selecting a tab does not focus or navigate it.

## 8. Common errors

| Error | Action |
| --- | --- |
| `CHROME_NOT_FOUND` | Install Chrome or set `CHESS_AI_BROWSER__CHROME_EXECUTABLE`. |
| `BROWSER_LAUNCH_ERROR` | Check the port, profile lock, and Chrome installation. |
| `BROWSER_NOT_RUNNING` | Run `chess-ai browser launch` or start Chrome with remote debugging. |
| `BROWSER_CONNECTION_ERROR` | Install the browser group: `uv sync --group browser`. |
| `BROWSER_OWNERSHIP_ERROR` | The PID/executable no longer matches the managed browser. |
| `INVALID_TAB` | Run `browser tabs` and select a fresh target ID. |

## 9. Headless mode

Headless is opt-in and primarily for tests:

```powershell
$env:CHESS_AI_BROWSER__HEADLESS = "true"
```

The automated integration suite uses headless Chrome with temporary dedicated
profiles and loopback HTTP fixtures.
