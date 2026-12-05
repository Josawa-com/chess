# Local browser observer fixtures

These files are served by an in-test HTTP server bound to `127.0.0.1`. They are
not deployed and do not depend on a chess website.

- `index.html`: 8x8 board, pieces with `data-piece`/`data-square`/`aria-label`,
  mutation controls, password input, sensitive data attribute, canvas, SVG,
  table, dialog, open shadow root, closed shadow root, and an iframe.
- `iframe.html`: same-origin iframe board with its own mutation function.
- `nav.html`: navigation target used to test `PAGE_NAVIGATED`.

The page intentionally plants `localStorage` and cookie-like values to prove that
the inspector never reads them.
