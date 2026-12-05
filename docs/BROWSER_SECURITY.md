# Browser Security Model

Phase 2 is **read-only browser observation**. The security boundary is enforced by
configuration validation, process ownership, and a deliberately narrow read
surface.

## 1. Network exposure

- CDP endpoint must use `127.0.0.1`, `localhost`, or `::1`.
- Port must be 1024–65535.
- Credentials in the endpoint are rejected.
- Paths other than `/` are rejected.
- No remote debugging on `0.0.0.0`, LAN, or public interfaces.
- No `--remote-allow-origins=*`.

## 2. Profile isolation

- Default profile: `%LOCALAPPDATA%\NexusChess\ChromeProfile`.
- The user's main Chrome profile path is rejected by validation.
- The profile is never deleted automatically.
- Stale registry entries are cleared only after process identity checks.

## 3. Process ownership

`browser stop` can terminate only a browser whose registry says `MANAGED`, and
only when:

- the PID still exists;
- process creation time matches;
- image path matches the recorded Chrome executable.

Termination is by verified PID/process tree, never by image name alone.

`ATTACHED` Chrome is never stopped. No code performs a global `chrome.exe` kill.

## 4. Read surface

Allowed:

- URL/title metadata;
- viewport/document dimensions;
- ready state;
- element tags, IDs, classes, safe data/ARIA attributes;
- role, accessible name, bounding boxes, visibility;
- short text content;
- canvas geometry;
- DOM mutation summaries.

Explicitly disallowed:

- password fields (skipped);
- form values;
- cookies;
- `localStorage` / `sessionStorage`;
- session tokens;
- authorization headers;
- network traffic capture;
- full website source download.

## 5. Redaction

- Sensitive query parameters (`token`, `password`, `session`, `key`, `secret`,
  `authorization`, etc.) are replaced with `[redacted]` before display.
- Sensitive attribute names (token/password/secret/cookie/session/auth) have
  their values redacted.
- Text and identifiers are length-bounded and stripped of control characters.
- Logs contain lifecycle/statistics, not page content.

## 6. No page modification

Phase 2 does not:

- click;
- fill;
- type;
- submit;
- select;
- drag;
- scroll;
- execute arbitrary user-supplied scripts;
- take over the user's active tab.

The only JavaScript executed is fixed, repository-owned inspection/observer code.

## 7. CSP and iframe boundaries

- JavaScript evaluation may be limited by page CSP or browser access rules.
- Cross-origin iframes and closed shadow roots are best-effort or unavailable.
- Failure is reported as reduced observation coverage, not hidden.

## 8. Local files

Runtime state:

```text
%LOCALAPPDATA%\NexusChessAI\browser-state.json
%LOCALAPPDATA%\NexusChessAI\observer-state.json
%LOCALAPPDATA%\NexusChessAI\logs\chess-ai.log
```

No credentials are written. State files contain ownership, PID, endpoint, profile
path, selected target ID, and observer counters.

## 9. Residual risk

- A same-user process can read or modify runtime state files.
- A same-user process can attach to the loopback CDP port while Chrome is running.
- A malicious page can change DOM content; all page content remains untrusted.
- Cooperative stop files are not an OS-level kill switch.
- Chrome’s own process tree is outside the Python observer’s memory/CPU accounting.
- Browser vulnerabilities are outside this project’s control; keep Chrome updated.
