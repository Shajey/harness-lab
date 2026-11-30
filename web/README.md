# Council web app

The browser front end for the Council. It talks only to the local harness server; it never calls a model.

```bash
npm install          # once
npm run build        # then `uv run council-web` (from the repository root) serves it on :8765
npm run dev          # development on :5173, forwarding /api to :8765
npm test             # UI tests (demo backend, no server needed)
npm run lint
```

Open http://127.0.0.1:5173/?demo to use the built-in demo without the server.

| Path | What it is |
| --- | --- |
| `src/api/types.ts` | The API contract (mirrors `docs/api/council-api.md`) |
| `src/api/client.ts` | Server backend, and the choice between server and demo |
| `src/api/demo.ts` | The in-browser demo council |
| `src/pages/` | New council, Council, Councils, Decisions |
| `src/components/` | Decision brief, decide panel, members, chips |
| `src/styles.css` | Design tokens (light and dark) and layout |

See `docs/decisions/0010-council-web-app.md` and `docs/lab-notes/008-council-web-app.md`.
