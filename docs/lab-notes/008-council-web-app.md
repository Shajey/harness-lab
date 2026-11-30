# Lab note 008: The Council web app (V1)

- Date: 2026-11-30
- Cost: $0 (offline engine and demo mode only)
- Decision record: [0010](../decisions/0010-council-web-app.md)
- API contract: [council-api.md](../api/council-api.md)

## What changed, in product terms

The Council now has a browser front end. You ask a question, watch the members answer, read the decision brief, decide with one click, and look back at decisions and their history. The terminal command still works, and both share the same councils and decisions.

![Decision brief](img/web-decision-brief.png)

## Try it

Once, to install the front end:

```bash
cd web && npm install && npm run build && cd ..
```

Then start the server and open http://127.0.0.1:8765:

```bash
uv run council-web
```

Add `--live` to allow real models. Each live council still shows its worst-case cost and needs a tick in the browser before anything is sent.

To see the app with no harness at all, run `npm run dev` in `web/` and open http://127.0.0.1:5173/?demo. It includes a finished example council.

## How it fits together

```mermaid
flowchart LR
    B[Browser: React app] -->|JSON over localhost| S[council-web server]
    S --> E[Council engine: convene]
    E --> K[Kernel turns]
    K --> P[Provider adapters]
    K --> L[(Budget ledger)]
    K --> T[(Trace)]
    S -->|progress rebuilt from| T
    S --> D[(Decision log)]
    C[Terminal: council ask / decide] --> E
    C --> D
```

## Design ideas to take away

1. **The browser is a window, not an engine.** It never calls a model, holds a key or writes a file. Everything that spends money or records a decision happens in the server, through the same code the terminal uses.
2. **A contract decouples the two halves.** The UI was built against `docs/api/council-api.md` while the engine was still changing. The contract allows a structured brief or plain text, so the UI works with both.
3. **The trace is the progress feed.** The engine already writes "about to ask Claude for an answer" and "Claude answered" into the trace. The server reads that, so the browser shows each member arriving without any change to the engine.
4. **Provenance is visible where you decide.** Every point carries chips for who said it, and every quote is marked verified or not found. The chair's own ideas are in their own box.
5. **Deciding is explicit.** You pick an option or write your own, add a reason (required), and can mark the decision as replacing an earlier one. "Close without deciding" records nothing.
6. **Local-only by design.** The server refuses anything that isn't from this machine, and refuses text that looks like a secret before it could reach a provider.

## Screens

| Screen | What it is for |
| --- | --- |
| New council | Ask, add context (paste or file), see who sits on the council and the cost estimate |
| Council | Progress, decision brief, decide panel, members side by side, timeline from the trace |
| Councils | Every council, from the browser or the terminal |
| Decisions | Decisions in force; the history behind each one |

Dark mode and phone widths are supported:

| Dark | Phone |
| --- | --- |
| ![Dark mode](img/web-dark.png) | ![Phone](img/web-mobile.jpg) |

## Experiments (no code changes)

1. Start a council in the browser, then run `uv run python -m harness.trace runs/council/<id>/trace.jsonl` in the terminal. The browser's timeline and the terminal show the same events.
2. Record a decision in the browser, then run `uv run council log`. It's there. Start another council and open "The brief every member received": your decision is in it.
3. Paste a line such as `my api_key is not-a-real-key` into the context. The server refuses it before anything is sent.
4. Start the server without `--live`, and read why the live switch is off. Then compare with `--live`.

## What we predicted, what we saw

- Prediction: the engine would need changes to report progress. Observed: it didn't. The trace already had what the browser needs.
- Not yet observed: how the brief reads with real models. That comes with the first live councils.

## Next

- A side-by-side "compare councils" view, once there are several real councils.
- Server-sent events, if polling ever feels slow.
- Decide whether the UI should run in CI against the real server, as well as against demo mode.
