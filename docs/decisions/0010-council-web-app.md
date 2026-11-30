# 0010: The Council web app is a React front end on a local harness server

- Status: accepted
- Date: 2026-11-30
- Increment: web app V1

## Context

Shajey asked for a proper user experience in front of the harness, built while they were away. The charter already planned a browser view on the same engine as the terminal. Two goals pull in different directions: a polished interface, and an engine that stays the single place where models are called, money is spent and decisions are written.

## Decision

1. **A React and TypeScript app in `web/`, built with Vite.** It has four screens:
   - New council: the question, context, who sits on the council, and the cost estimate.
   - Council: a progress tracker, the decision brief with source chips and quote checks, the decide panel, the members side by side, and the timeline from the trace.
   - Councils: past councils.
   - Decisions: decisions in force, and the history of each.
2. **The browser never calls a model.** A small local server, `src/harness/web/server.py` (`uv run council-web`), runs councils through the same engine and the same file locations as `council ask`. The budget ledger, the trace and the decision log are shared between the terminal and the browser.
3. **A written API contract** (`docs/api/council-api.md`, mirrored in `web/src/api/types.ts`) is the only coupling. The UI was built against this contract while the engine was still changing, and it shows the structured brief when the engine saves one, or the chair's text when it doesn't.
4. **Standard library for the server.** One user on one machine needs no web framework. Progress is rebuilt from the trace (`council_step` before each call, `model_response` after it), so the engine needed no changes for the browser to show live progress.
5. **Demo mode.** If no server answers, or the URL has `?demo`, the app runs a simulated council in the browser. It includes a finished example, so the app can be seen and tested without the harness.
6. **Safety lives in the server, not the page:**
   - It listens on 127.0.0.1 only and refuses requests whose Host is not local.
   - State-changing requests must be JSON.
   - Live councils need `--live` at start-up, the API keys in the environment, and a per-council cost confirmation.
   - Text that looks like a secret is refused, because briefs go to external providers.
   - Only one council runs at a time.
   - Model text is rendered as text, never as HTML.

## Alternatives considered

- **FastAPI or Flask.** Pleasant, but it adds dependencies, and the server is one readable file of about 550 lines, explanations included. We can revisit if it grows.
- **Server-sent events for progress.** Smoother, but polling every 0.8 seconds is simpler and robust. A council takes seconds to minutes, so polling is enough.
- **A UI component library** (MUI, shadcn and similar). That means faster widgets, but more weight and less control over a calm, readable brief. The app uses plain CSS with light and dark tokens instead.
- **Let the browser call providers directly.** Rejected: the keys would be in the browser, and the budget and trace would be bypassed.

## Consequences

- There are two toolchains: `uv` for the harness and `npm` for `web/`. Running the app needs `npm install` once. CI runs the UI tests and the build alongside the Python tests.
- The terminal and the browser see the same councils and decisions, because they share `runs/council/` and `data/council/`.
- The API contract must change in step on both sides; the server tests and the UI tests check each side.
