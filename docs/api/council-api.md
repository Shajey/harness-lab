# Council API (web app ↔ harness)

The contract between the Council web app (`web/`) and the local harness server (`src/harness/web/server.py`). The TypeScript mirror is `web/src/api/types.ts`; keep the two in step.

The browser never talks to a model provider. Every council runs in the server, through the same engine as `uv run council ask`, so the budget ledger, the trace and the decision log behave exactly as in the terminal.

The server listens on `127.0.0.1:8765` only. It refuses requests whose `Host` is not local, and every `POST` must send `Content-Type: application/json`. Errors come back as `{"detail": "plain-language reason"}` with an HTTP status.

| Method and path | Body | Returns | Notes |
| --- | --- | --- | --- |
| `GET /api/config` | | `CouncilConfig` | Members, chair, budget, whether live is available and, if not, why |
| `POST /api/estimate` | `{question, context, critique, live}` | `{worst_case_usd, calls, earlier_decisions}` | Worst case assumes every reply uses its full token cap |
| `POST /api/councils` | `{question, context, critique, live}` | `Council` | Starts a round in the background. 403 if live is not allowed; 409 if a council is already running; 400 if the text looks like it holds a secret |
| `GET /api/councils` | | `CouncilSummary[]` | Newest first; includes councils started in the terminal |
| `GET /api/councils/{id}` | | `Council` | Poll while `status` is `running`; progress is rebuilt from the trace |
| `GET /api/councils/{id}/trace` | | `TraceEvent[]` | One readable line per event, as `python -m harness.trace` prints |
| `POST /api/councils/{id}/decision` | `{option?, text?, reason, revises?}` | `Decision` | Only while `awaiting_decision`; a reason is required; `revises` names a decision this one replaces |
| `POST /api/councils/{id}/close` | `{}` | `Council` | Closes without a decision; records nothing |
| `GET /api/decisions` | | `Decision[]` | Every decision, oldest first, including revised ones. "Current" means not revised by any other |

## Council status

`running` → `awaiting_decision` → `decided` or `closed`. A round can also end `stopped` (usually the budget refused a call) or `failed` (an error; see `stopped_reason`).

## Synthesis

`synthesis` is the structured decision brief when the engine saved one (`brief.json`: agreements, disagreements with each member's position, options with pros and cons, recommendation, open questions, the chair's own points, and the provenance count). Otherwise it is `null`, and `synthesis_text` carries the chair's reply as written.
