"""The local server behind the Council web app.

    uv run council-web            # offline councils only (stand-in members, no cost)
    uv run council-web --live     # also allow live councils, each confirmed in the browser

Then open http://127.0.0.1:8765. (During UI development, `npm run dev` in web/ serves the
app on :5173 and forwards /api here.)

Why a server at all: the browser must never talk to a model provider. Every council runs
here, through the same engine as `council ask`, so the budget ledger, the trace and the
decision log behave exactly as in the terminal. The browser only sends questions and
decisions, and reads results.

Why the standard library: one user on one machine needs no web framework. Fewer
dependencies, and every line of the request handling is readable in this file.

Safety, because a local server is still reachable by other pages in the browser:
    * It listens on 127.0.0.1 only, and refuses requests whose Host header is not local
      (this blocks DNS-rebinding attacks from other websites).
    * State-changing requests must be JSON, which a plain cross-site form cannot send.
    * Live councils need the --live flag at start-up, the API keys in the environment, and
      a per-council cost confirmation in the browser.
    * One council runs at a time, so two rounds never race on the budget ledger.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import mimetypes
import os
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from harness.budget import BudgetLedger
from harness.clock import SystemClock
from harness.config import CONFIG_DIR, HarnessConfig, load_config
from harness.council import cli, prompts
from harness.council.decisions import Decision, DecisionLog
from harness.council.round import CouncilStopped, Member, convene, save, worst_case_round_cost
from harness.trace import Trace, read_trace, summarise

ROOT = CONFIG_DIR.parent
WEB_DIST = ROOT / "web" / "dist"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
MAX_BODY_BYTES = 200_000


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# --- The engine side: councils, decisions, the trace -------------------------------------


@dataclasses.dataclass
class Job:
    """A council started from the browser and running in a background thread."""

    council_id: str
    question: str
    live: bool
    created_at: str
    thread: threading.Thread | None = None
    error: str | None = None
    stopped: str | None = None


class CouncilService:
    """Everything the API does, independent of HTTP, so it can be tested directly."""

    def __init__(self, config: HarnessConfig, allow_live: bool, clock=None):
        if config.council is None:
            raise ValueError("config/harness.toml has no [council] section")
        self.config = config
        self.allow_live = allow_live
        self.clock = clock or SystemClock()
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    # Paths are the CLI's, so the terminal and the browser share councils and decisions.
    @property
    def runs_dir(self) -> Path:
        return cli.RUNS_DIR

    # --- Config and estimates ---------------------------------------------------------

    def live_blockers(self) -> list[str]:
        blockers = []
        if not self.allow_live:
            blockers.append("Live councils are off. Restart the server with --live to allow them.")
        specs = self._specs()
        needed = sorted({cli.KEY_VARIABLES[s.provider] for s in specs
                         if s.provider in cli.KEY_VARIABLES})
        missing = [name for name in needed if not os.environ.get(name)]
        if missing:
            blockers.append(f"Set {', '.join(missing)} in the terminal that starts the server.")
        return blockers

    def config_view(self) -> dict:
        council = self.config.council
        blockers = self.live_blockers()
        return {
            # "rehearsal": stand-in members only. "live": real models are allowed too.
            "engine": "live" if self.allow_live else "rehearsal",
            "members": [self._member_info(seat.name, seat.model) for seat in council.members],
            "chair": self._member_info("Chair", council.chair),
            "critique": True,
            "critique_optional": False,  # this engine always runs the critique round
            "live_available": not blockers,
            "live_blockers": blockers,
            "budget": {
                "spent_usd": self._ledger().spent(),
                "soft_stop_usd": self.config.budget.soft_stop_usd,
                "hard_cap_usd": self.config.budget.hard_cap_usd,
            },
        }

    def estimate(self, body: dict) -> dict:
        question, context, live = self._council_inputs(body, check_secrets=False)
        n = len(self.config.council.members)
        worst = 0.0
        if live:
            brief = prompts.member_brief(question, context, self._decisions_text(live))
            members = [Member(s.name, self.config.models[s.model], None)  # type: ignore[arg-type]
                       for s in self.config.council.members]
            chair_spec = self.config.models[self.config.council.chair]
            worst = worst_case_round_cost(brief, members, Member("Chair", chair_spec, None),  # type: ignore[arg-type]
                                          self.config.council.max_tokens)
        return {"worst_case_usd": worst, "calls": 2 * n + 1,
                "earlier_decisions": len(self._current_decisions(live))}

    # --- Councils ---------------------------------------------------------------------

    def create(self, body: dict) -> dict:
        question, context, live = self._council_inputs(body, check_secrets=True)
        if live and self.live_blockers():
            raise ApiError(HTTPStatus.FORBIDDEN, " ".join(self.live_blockers()))
        with self.lock:
            if any(j.thread and j.thread.is_alive() for j in self.jobs.values()):
                raise ApiError(HTTPStatus.CONFLICT,
                               "A council is already running. Wait for it to finish.")
            council_id = cli.make_council_id(question)
            job = Job(council_id, question, live, self.clock.now().isoformat())
            self.jobs[council_id] = job
            self._write_meta(council_id, {"question": question, "live": live,
                                          "created_at": job.created_at, "closed": False})
            job.thread = threading.Thread(target=self._run, args=(job, context), daemon=True)
            job.thread.start()
        return self.get(council_id)

    def _run(self, job: Job, context: str) -> None:
        """The round itself, exactly as `council ask` runs it."""
        try:
            budget = None
            if job.live:
                members, chair = cli.live_seats(self.config)
                budget = self._ledger()
            else:
                members, chair = cli.standin_seats(self.config)
            trace = Trace(self.clock, runs_dir=self.runs_dir, run_id=job.council_id)
            result = convene(job.council_id, job.question, context, members, chair, trace,
                             earlier_decisions=self._decisions_text(job.live), budget=budget,
                             max_tokens=self.config.council.max_tokens if job.live else None)
            save(result, trace.path.parent)
        except CouncilStopped as exc:
            job.stopped = str(exc)
        except SystemExit as exc:  # the CLI helpers exit on a missing key
            job.error = str(exc)
        except Exception as exc:  # report, never crash the server
            job.error = f"{type(exc).__name__}: {exc}"

    def list(self) -> list[dict]:
        ids = set(self.jobs)
        if self.runs_dir.exists():
            ids |= {p.name for p in self.runs_dir.iterdir()
                    if (p / "trace.jsonl").exists() and not p.name.startswith("decision-")}
        councils = [self._summary(i) for i in ids]
        return sorted([c for c in councils if c], key=lambda c: c["created_at"], reverse=True)

    def get(self, council_id: str) -> dict:
        folder = self._folder(council_id)
        meta = self._read_meta(council_id)
        job = self.jobs.get(council_id)
        events = read_trace(folder / "trace.jsonl") if (folder / "trace.jsonl").exists() else []
        progress = _progress_from_trace(events)
        decision = self._decision_for(council_id, bool(meta.get("live")))
        running = bool(job and job.thread and job.thread.is_alive())
        finished = progress["synthesis_text"] is not None

        if running:
            status = "running"
        elif job and job.error:
            status = "failed"
        elif job and job.stopped:
            status = "stopped"
        elif decision:
            status = "decided"
        elif meta.get("closed"):
            status = "closed"
        elif finished:
            status = "awaiting_decision"
        else:
            status = "stopped"

        council = self.config.council
        return {
            "id": council_id,
            "question": meta.get("question") or progress["question"] or council_id,
            "created_at": meta.get("created_at") or progress["started_at"] or "",
            "status": status,
            "phase": progress["phase"],
            "live": bool(meta.get("live")),
            "critique": True,
            "members": [self._member_info(s.name, s.model) for s in council.members],
            "chair": self._member_info("Chair", council.chair),
            "brief": progress["brief"],
            "answers": progress["answers"],
            "critiques": progress["critiques"],
            "synthesis": _structured_brief(folder),
            "synthesis_text": progress["synthesis_text"],
            "cost_usd": progress["cost_usd"],
            "stopped_reason": (job.error or job.stopped) if job else None,
            "decision": decision,
        }

    def close(self, council_id: str) -> dict:
        self._folder(council_id)
        meta = self._read_meta(council_id)
        meta["closed"] = True
        self._write_meta(council_id, meta)
        return self.get(council_id)

    def trace(self, council_id: str) -> list[dict]:
        path = self._folder(council_id) / "trace.jsonl"
        if not path.exists():
            return []
        return [{"seq": e["seq"], "time": e["time"], "type": e["type"],
                 "summary": summarise(e), "cost_usd": e["data"].get("cost_usd")}
                for e in read_trace(path)]

    # --- Decisions --------------------------------------------------------------------

    def decide(self, council_id: str, body: dict) -> dict:
        council = self.get(council_id)
        if council["status"] != "awaiting_decision":
            raise ApiError(HTTPStatus.CONFLICT, "This council is not waiting for a decision.")
        reason = str(body.get("reason", "")).strip()
        if not reason:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Give a reason; later councils see it.")
        text = str(body.get("text") or "").strip()
        option = body.get("option")
        if option is not None:
            options = (council["synthesis"] or {}).get("options", [])
            if not isinstance(option, int) or not 1 <= option <= len(options):
                raise ApiError(HTTPStatus.BAD_REQUEST, "That option does not exist.")
            text = options[option - 1]["title"]
        if not text:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Choose an option or write your decision.")
        revises = body.get("revises") or None
        trace = Trace(self.clock, runs_dir=self.runs_dir,
                      run_id=f"decision-{datetime.now():%Y%m%d-%H%M%S-%f}")
        log = DecisionLog(self._log_path(council["live"]), trace, self.clock)
        try:
            decision = log.record(council_id, council["question"], text, reason, revises=revises)
        except KeyError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc).strip("'\"")) from exc
        return {**dataclasses.asdict(decision), "rehearsal": not council["live"]}

    def decisions(self) -> list[dict]:
        """Real decisions, then rehearsal ones, each marked. Rehearsal decisions come from
        stand-in councils and are never put into a live council's brief."""
        real = [{**dataclasses.asdict(d), "rehearsal": False} for d in self._all_decisions(True)]
        rehearsal = [{**dataclasses.asdict(d), "rehearsal": True}
                     for d in self._all_decisions(False)]
        return real + rehearsal

    # --- Helpers ----------------------------------------------------------------------

    def _council_inputs(self, body: dict, check_secrets: bool) -> tuple[str, str, bool]:
        question = str(body.get("question", "")).strip()
        context = str(body.get("context", ""))
        live = bool(body.get("live", False))
        if check_secrets and len(question) < 4:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Ask a question first.")
        if check_secrets and cli.SECRET_PATTERNS.search(question + "\n" + context):
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           "The question or context looks like it may contain a secret, such "
                           "as an API key or password. Briefs go to external providers, so "
                           "remove it first.")
        return question, context, live

    def _specs(self):
        council = self.config.council
        return [self.config.models[s.model] for s in council.members] + [
            self.config.models[council.chair]]

    def _member_info(self, name: str, model_name: str) -> dict:
        spec = self.config.models[model_name]
        return {"name": name, "model": spec.name, "provider": spec.provider}

    def _ledger(self) -> BudgetLedger:
        return BudgetLedger(self.config.budget, cli.LEDGER_PATH)

    @staticmethod
    def _log_path(live: bool) -> Path:
        """Real decisions go in the real log. Decisions from rehearsal (stand-in) councils go
        in a separate file, so placeholder answers can never shape a real council's brief."""
        return cli.DECISIONS_PATH if live else cli.DECISIONS_PATH.with_name(
            "rehearsal-decisions.json")

    def _all_decisions(self, live: bool) -> list[Decision]:
        """Read a log without opening it for writing (reading must change nothing)."""
        path = self._log_path(live)
        if not path.exists():
            return []
        return [Decision(**d) for d in json.loads(path.read_text())["decisions"]]

    def _current_decisions(self, live: bool) -> list[Decision]:
        all_ = self._all_decisions(live)
        revised = {d.revises for d in all_ if d.revises}
        return [d for d in all_ if d.decision_id not in revised]

    def _decisions_text(self, live: bool) -> str:
        """The current decisions as members see them in a brief (same format as the CLI)."""
        return "\n".join(
            f"- {d.decision_id} ({d.decided_at[:10]}): {d.question} -> {d.decision}. "
            f"Reason: {d.reason}"
            for d in self._current_decisions(live)
        )

    def _decision_for(self, council_id: str, live: bool) -> dict | None:
        matches = [d for d in self._all_decisions(live) if d.council_id == council_id]
        return ({**dataclasses.asdict(matches[-1]), "rehearsal": not live}
                if matches else None)

    def _folder(self, council_id: str) -> Path:
        if "/" in council_id or council_id.startswith(".") or not council_id:
            raise ApiError(HTTPStatus.NOT_FOUND, "No such council.")
        folder = self.runs_dir / council_id
        if council_id not in self.jobs and not (folder / "trace.jsonl").exists():
            raise ApiError(HTTPStatus.NOT_FOUND, "No such council.")
        return folder

    def _summary(self, council_id: str) -> dict | None:
        try:
            c = self.get(council_id)
        except ApiError:
            return None
        return {k: c[k] for k in ("id", "question", "created_at", "status", "cost_usd", "live")}

    def _read_meta(self, council_id: str) -> dict:
        path = self.runs_dir / council_id / "web.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def _write_meta(self, council_id: str, meta: dict) -> None:
        folder = self.runs_dir / council_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "web.json").write_text(json.dumps(meta, indent=2))


def _progress_from_trace(events: list[dict]) -> dict:
    """Rebuild a council's progress from its trace: which member said what, at each stage.

    The engine records `council_step` (stage and member) before each call and
    `model_response` after it, so the trace alone is enough to show progress live, for
    councils started in the browser or in the terminal alike.
    """
    out: dict[str, Any] = {"answers": {}, "critiques": {}, "synthesis_text": None,
                           "brief": "", "question": "", "cost_usd": 0.0, "phase": "brief",
                           "started_at": events[0]["time"] if events else None}
    step: dict | None = None
    for event in events:
        data = event["data"]
        if event["type"] == "council_step":
            step = data
            out["phase"] = {"answer": "answers", "critique": "critiques",
                            "synthesis": "synthesis"}.get(data["stage"], out["phase"])
        elif event["type"] == "user_message" and step and step["stage"] == "answer" \
                and not out["brief"]:
            out["brief"] = data["text"]
            out["question"] = _question_in(data["text"])
        elif event["type"] == "model_response":
            out["cost_usd"] += data.get("cost_usd") or 0.0
            if step is None:
                continue
            if step["stage"] == "answer":
                out["answers"][step["member"]] = data["text"]
            elif step["stage"] == "critique":
                out["critiques"][step["member"]] = data["text"]
            elif step["stage"] == "synthesis":
                out["synthesis_text"] = data["text"]
                out["phase"] = "decision"
    return out


def _question_in(brief: str) -> str:
    lines = brief.splitlines()
    for i, line in enumerate(lines):
        if line.lower().startswith("# question") and i + 1 < len(lines):
            return lines[i + 1].strip()
    return ""


def _structured_brief(folder: Path) -> dict | None:
    """The chair's brief as structured data, when the engine saved one (brief.json)."""
    path = folder / "brief.json"
    if not path.exists():
        return None
    try:
        saved = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    data = saved.get("structured")  # brief.json holds the whole council; this is the brief
    if not data or data.get("parse_error"):
        return None  # the UI then shows the chair's text as written
    checks = [c for p in data.get("agreements", []) for c in p.get("checks", [])]
    checks += [p["check"] for d in data.get("disagreements", []) for p in d.get("positions", [])
               if p.get("check")]
    return {
        "summary": data.get("summary", ""),
        "agreements": data.get("agreements", []),
        "disagreements": data.get("disagreements", []),
        "options": data.get("options", []),
        "recommended_option": data.get("recommended_option"),
        "reasoning": data.get("reasoning", ""),
        "would_change_if": data.get("would_change_if", ""),
        "open_questions": data.get("open_questions", []),
        "chair_additions": data.get("chair_additions", []),
        "provenance": {"verified": sum(bool(c.get("verified")) for c in checks),
                       "total": len(checks),
                       "unknown_labels": data.get("unknown_labels", [])},
    }


# --- HTTP ---------------------------------------------------------------------------------


def make_handler(service: CouncilService):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CouncilHarness/1"

        def log_message(self, fmt: str, *args) -> None:  # keep the terminal readable
            if not self.path.startswith("/api/councils/") or "trace" in self.path:
                return
            super().log_message(fmt, *args)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def _dispatch(self, method: str) -> None:
            try:
                self._check_host()
                url = urlparse(self.path)
                if not url.path.startswith("/api/"):
                    if method != "GET":
                        raise ApiError(HTTPStatus.METHOD_NOT_ALLOWED, "Not allowed.")
                    return self._static(url.path)
                body = self._json_body() if method == "POST" else {}
                self._send_json(HTTPStatus.OK, self._route(method, url.path, body))
            except ApiError as exc:
                self._send_json(exc.status, {"detail": exc.detail})
            except Exception as exc:  # never leak a stack trace to the page
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                {"detail": f"Server error: {type(exc).__name__}"})
                raise

        def _route(self, method: str, path: str, body: dict) -> Any:
            parts = [unquote(p) for p in path.split("/")[2:] if p]
            match (method, parts):
                case ("GET", ["config"]):
                    return service.config_view()
                case ("POST", ["estimate"]):
                    return service.estimate(body)
                case ("GET", ["councils"]):
                    return service.list()
                case ("POST", ["councils"]):
                    return service.create(body)
                case ("GET", ["councils", council_id]):
                    return service.get(council_id)
                case ("GET", ["councils", council_id, "trace"]):
                    return service.trace(council_id)
                case ("POST", ["councils", council_id, "decision"]):
                    return service.decide(council_id, body)
                case ("POST", ["councils", council_id, "close"]):
                    return service.close(council_id)
                case ("GET", ["decisions"]):
                    return service.decisions()
            raise ApiError(HTTPStatus.NOT_FOUND, "No such endpoint.")

        def _check_host(self) -> None:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in LOCAL_HOSTS:
                raise ApiError(HTTPStatus.FORBIDDEN, "Only local requests are accepted.")

        def _json_body(self) -> dict:
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Send JSON.")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request too large.")
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError as exc:
                raise ApiError(HTTPStatus.BAD_REQUEST, "Invalid JSON.") from exc
            if not isinstance(data, dict):
                raise ApiError(HTTPStatus.BAD_REQUEST, "Send a JSON object.")
            return data

        def _send_json(self, status: HTTPStatus, payload: Any) -> None:
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _static(self, path: str) -> None:
            """Serve the built app; unknown paths get index.html (the app does routing)."""
            if not (WEB_DIST / "index.html").exists():
                return self._send_json(HTTPStatus.NOT_FOUND, {
                    "detail": "The web app is not built. Run `npm install && npm run build` "
                              "in web/, or use `npm run dev` there during development."})
            target = (WEB_DIST / path.lstrip("/")).resolve()
            if not target.is_file() or WEB_DIST.resolve() not in target.parents:
                target = WEB_DIST / "index.html"
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type",
                             mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="council-web", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--live", action="store_true",
                        help="allow live councils (each one is still confirmed in the browser)")
    args = parser.parse_args(argv)
    os.chdir(ROOT)  # the CLI's relative paths (runs/, data/) resolve from the repository
    service = CouncilService(load_config(), allow_live=args.live)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(service))
    mode = "live councils allowed (confirmed per council)" if args.live else "offline only"
    print(f"Council web app on http://127.0.0.1:{args.port}  ({mode}). Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
