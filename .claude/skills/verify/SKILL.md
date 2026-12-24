---
name: verify
description: Prove an energy hub change works by using the app like a visitor - a private copy of this checkout's API and frontend on free ports, on a copy of the data snapshot the site serves, driven in a headless browser (Playwright MCP) with screenshots, then stopped. Use before calling any energy backend or frontend change done, and when the user says "verify", "check it in the browser", "does it actually work", "show me", "screenshot it" or "reproduce the bug". Never touches energy-api on :8004, the live snapshot or frontend/dist, and never runs refresh.py.
---

# Verify a change in the running energy hub

pytest and vitest run on seeded data. This shows the page a visitor gets, on the current snapshot.
A UI bug is reproduced here **before** the fix, and the same steps are replayed after it.

`verify.sh` works from the live checkout or a worktree and runs the code of the checkout it
sits in, uncommitted changes included.

**Never run `scripts/refresh.py` to verify.** It replaces the live snapshot, calls every external
source and issues the hub's own forecasts into the insert-only ledger.

## 1. Start

```bash
.claude/skills/verify/verify.sh up
```

About 13 s (plus `npm ci` in a new worktree). It prints `RUN=<folder>` and the address to open.
It stops with `STOP:` unless all of these hold:

- the API imports this checkout's code, not the live one;
- the home folder is read-only for the API (a systemd sandbox, not a convention) and
  PostgreSQL refuses writes;
- the page's `/api` reaches this run's API and not :8004.

It serves `<RUN>/energy_hub.duckdb`, a copy of the live snapshot (47 MB). A table that only the
next refresh will create is missing from it, and `app/db.py` turns a missing table or column into
**an empty panel, not an error**. So when the change adds a table, build that one table into the
copy with the function from `analytics/` that makes it, then `restart-api`; or start from a
snapshot of your own with `SNAPSHOT=<file> .claude/skills/verify/verify.sh up`.

## 2. Use it

Playwright MCP tools, starting at the printed address. `browser_resize` to 1440 x 900 first; also
390 x 844 when the change touches layout.

1. **Go to what changed the way a visitor would**, from the nav bar or the command palette
   (`Ctrl K`, type, Enter). Click, change a value, reload.
2. **Try one awkward case.** For a zone panel: Corsica (`FR-COR`), which has no market price. For
   a form: a value the API must refuse. On /pricing, *Vol σ* = -0.2 must show
   "422: sigma: Input should be greater than 0" under the button.
3. **Read the date on the panel.** Data that lags must say so.
4. **Check the plumbing.** `browser_console_messages` at level `error` must hold nothing but the
   refusals you caused, `browser_network_requests` filtered on `/api/` must show no 5xx, and:

   ```bash
   .claude/skills/verify/verify.sh errors <RUN>
   ```
5. **Screenshot** into `<RUN>/shots/` with an absolute path. `Read` each one before showing it.

Good to know:

- On /power the map's zones have no names in the snapshot. Open *Zone table* and click a row.
- `/` opens the command palette, which covers the page: press Escape before clicking behind it.
- "GPU stall due to ReadPixels" warnings come from the headless browser, not the app.
- The pricers run for real from the sibling projects, inside the same read-only sandbox.
- In a worktree the map has no `frontend/.env`, so its tiles may show a missing-key watermark.

After a backend edit (Vite reloads the frontend by itself):

```bash
.claude/skills/verify/verify.sh restart-api <RUN>
```

When the change touches `vite.config.ts`, lazy routes or a dependency, check the production build
too (about 30 s). It is served on the same address, from the run folder. Never `npm run build` to
verify: that publishes to the live site.

```bash
.claude/skills/verify/verify.sh build <RUN>
```

## 3. Stop

```bash
.claude/skills/verify/verify.sh down <RUN>
```

Then `browser_close`. Delete the run folder once the user has seen the screenshots.

## Report

Say what was tested live (pages, inputs, the awkward case), what only unit tests cover, and what
was not checked. Attach the screenshots.
