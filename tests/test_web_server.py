"""Tests for the Council web server. Offline: stand-in members, a real HTTP server on a
free local port, and temporary folders for runs, decisions and the ledger."""

import json
import threading
import time
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from harness.config import load_config
from harness.council import cli
from harness.web.server import CouncilService, make_handler


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(cli, "DECISIONS_PATH", tmp_path / "data" / "decisions.json")
    monkeypatch.setattr(cli, "LEDGER_PATH", tmp_path / "data" / "ledger.json")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    service = CouncilService(load_config(), allow_live=False)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_address[1], service, tmp_path
    httpd.shutdown()


def request(port, method, path, body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = {"Host": f"127.0.0.1:{port}"}
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=hdrs)
    response = conn.getresponse()
    return response.status, json.loads(response.read() or b"null")


def wait_for(port, council_id, status="awaiting_decision"):
    for _ in range(100):
        code, council = request(port, "GET", f"/api/councils/{council_id}")
        if council["status"] == status:
            return council
        time.sleep(0.05)
    raise AssertionError(f"council never reached {status}: {council['status']}")


def test_config_says_live_is_off_and_why(server):
    port, _, _ = server
    code, config = request(port, "GET", "/api/config")
    assert code == 200
    assert config["engine"] == "rehearsal"
    assert [m["name"] for m in config["members"]] == ["Claude", "ChatGPT"]
    assert config["live_available"] is False
    assert any("--live" in b for b in config["live_blockers"])
    assert config["critique_optional"] is False


def test_full_council_from_the_browser(server):
    port, _, tmp_path = server
    code, council = request(port, "POST", "/api/councils",
                            {"question": "SQLite or JSON?", "context": "", "critique": True,
                             "live": False})
    assert code == 200 and council["status"] in ("running", "awaiting_decision")
    council = wait_for(port, council["id"])

    assert set(council["answers"]) == {"Claude", "ChatGPT"}
    assert set(council["critiques"]) == {"Claude", "ChatGPT"}
    assert council["synthesis_text"]
    brief = council["synthesis"]  # the structured brief the engine saved, with names restored
    assert brief["options"] and brief["provenance"]["total"] > 0
    assert brief["provenance"]["verified"] == brief["provenance"]["total"]
    sources = {s for o in brief["options"] for s in o["sources"]}
    assert sources <= {"Claude", "ChatGPT", "chair"}
    assert council["question"] == "SQLite or JSON?"
    assert "SQLite or JSON?" in council["brief"]
    assert council["cost_usd"] == 0

    code, decision = request(port, "POST", f"/api/councils/{council['id']}/decision",
                             {"text": "JSON for now", "reason": "one user"})
    assert code == 200 and decision["decision_id"] == "D1"
    assert wait_for(port, council["id"], "decided")["decision"]["decision"] == "JSON for now"

    code, decisions = request(port, "GET", "/api/decisions")
    assert [d["decision"] for d in decisions] == ["JSON for now"]
    # A stand-in council's decision is a rehearsal: kept apart from the real log, so it
    # can never appear in a live council's brief.
    assert decisions[0]["rehearsal"] is True
    assert not cli.DECISIONS_PATH.exists()

    code, events = request(port, "GET", f"/api/councils/{council['id']}/trace")
    assert any(e["type"] == "council_started" for e in events)
    assert all("summary" in e for e in events)

    code, listed = request(port, "GET", "/api/councils")
    assert [c["id"] for c in listed] == [council["id"]]


def test_later_council_brief_includes_the_decision(server):
    port, _, _ = server
    _, first = request(port, "POST", "/api/councils", {"question": "First question?"})
    wait_for(port, first["id"])
    request(port, "POST", f"/api/councils/{first['id']}/decision",
            {"text": "Keep it small", "reason": "focus"})
    time.sleep(1.1)  # council ids carry the second they were made
    _, second = request(port, "POST", "/api/councils", {"question": "Second question?"})
    second = wait_for(port, second["id"])
    assert "Keep it small" in second["brief"]


def test_cannot_decide_twice_or_without_a_reason(server):
    port, _, _ = server
    _, council = request(port, "POST", "/api/councils", {"question": "Decide twice?"})
    wait_for(port, council["id"])
    code, body = request(port, "POST", f"/api/councils/{council['id']}/decision",
                         {"text": "x", "reason": ""})
    assert code == 400 and "reason" in body["detail"]
    request(port, "POST", f"/api/councils/{council['id']}/decision", {"text": "x", "reason": "y"})
    code, _ = request(port, "POST", f"/api/councils/{council['id']}/decision",
                      {"text": "again", "reason": "y"})
    assert code == 409


def test_closing_records_nothing(server):
    port, _, _ = server
    _, council = request(port, "POST", "/api/councils", {"question": "Close me?"})
    wait_for(port, council["id"])
    code, closed = request(port, "POST", f"/api/councils/{council['id']}/close", {})
    assert closed["status"] == "closed"
    assert request(port, "GET", "/api/decisions")[1] == []


def test_live_is_refused_without_the_flag(server):
    port, _, _ = server
    code, body = request(port, "POST", "/api/councils", {"question": "Live?", "live": True})
    assert code == 403 and "--live" in body["detail"]


def test_secrets_in_context_are_refused(server):
    port, _, _ = server
    code, body = request(port, "POST", "/api/councils",
                         {"question": "Review this",
                          "context": "my api_key is " + "x" * 24})
    assert code == 400 and "secret" in body["detail"]


def test_requests_from_other_hosts_are_refused(server):
    """A page on another site that resolves to 127.0.0.1 (DNS rebinding) is blocked."""
    port, _, _ = server
    code, body = request(port, "GET", "/api/config", headers={"Host": "evil.example:80"})
    assert code == 403


def test_posts_must_be_json(server):
    port, _, _ = server
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("POST", "/api/councils", body="question=hi",
                 headers={"Host": "127.0.0.1", "Content-Type": "application/x-www-form-urlencoded"})
    assert conn.getresponse().status == 415


def test_unknown_council_and_path_traversal(server):
    port, _, _ = server
    assert request(port, "GET", "/api/councils/nope")[0] == 404
    assert request(port, "GET", "/api/councils/..%2F..%2Fetc")[0] == 404
