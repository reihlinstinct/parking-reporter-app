#!/usr/bin/env python3
"""Mock of the municipal 106 API for tests and load tests. Standard library only.

Mimics the submission path the app uses (see MunicipalClient.kt): POST Login,
createupdatecontact, CreateCase, AddFileToCase and GET GetSubjectCategories under
/CRMCityConnect/api/jerusalem/. All data is synthetic. Nothing is persisted:
request bodies are not persisted; case payloads are hashed for duplicate detection. It never talks to the real city.

Behaviour that is NOT known from the real API is marked "assumed" below; the
mock only needs to be a stable stand-in, not a replica.

Scenarios (set at start with --scenario or at runtime with POST /__mock/scenario):
  ok            normal Success=true answers
  rate_limit    HTTP 429 with Retry-After: 1
  server_error  HTTP 500
  slow          answer after --delay seconds (default 3)
  bad_json      HTTP 200 with a body that is not JSON
  bad_success   HTTP 200 JSON with "Success": "true" (a string, not a boolean)
  failure       HTTP 200 JSON with "Success": false
  duplicate     (assumed) CreateCase with an identical body to an earlier one gets
                Success=false; a different body succeeds
  redirect      HTTP 302 (the client must refuse it)
  drop          close the connection with no answer
Optional "endpoint" limits a scenario to one endpoint; "count" applies it to the
next N matching requests, then falls back to ok.

Runtime control: POST /__mock/scenario {"mode":..., "endpoint":..., "count":..., "delay":...}
                 GET /__mock/stats (per-endpoint request counts, to assert "no retry")
                 POST /__mock/reset
"""
import argparse
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit
import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PREFIX = "/CRMCityConnect/api/jerusalem/"
ENDPOINTS = {"Login", "createupdatecontact", "CreateCase", "AddFileToCase", "GetSubjectCategories", "GetContactCases"}
# Field names match CityTopicCache.flatten; labels/codes are synthetic, not a city snapshot.
CATEGORIES = [
    {"categoryName": "בדיקה", "children": [
        {"subjectCode": "900001", "categoryName": "מפגע סינתטי", "children": []},
        {"subjectCode": "900002", "categoryName": "בדיקה נוספת", "children": []},
    ]},
]
MODES = {"ok", "rate_limit", "server_error", "slow", "bad_json", "bad_success", "failure", "duplicate", "redirect", "drop", "missing_success", "non_object", "oversized", "unauthorized", "missing_token", "bad_cases_list", "bad_case_item", "queued_case"}
MAX_BODY = 16 * 1024 * 1024


class BadRequest(Exception):
    def __init__(self, code=400):
        self.code = code


LOCK = threading.Lock()
STATE = {}


def reset(initial="ok", delay=3.0):
    with LOCK:
        STATE.clear()
        STATE.update(mode=initial, endpoint=None, count=None, delay=delay,
                     stats={}, seen_cases={}, next_case=1, tokens=set(),
                     created_refs={}, strict_refs=False)


def scenario_for(endpoint):
    with LOCK:
        mode, ep, count = STATE["mode"], STATE["endpoint"], STATE["count"]
        cases_only = (mode in {"bad_cases_list", "bad_case_item"} and endpoint != "GetContactCases") or (mode == "queued_case" and endpoint != "CreateCase")
        if mode == "ok" or cases_only or (ep and ep != endpoint):
            return "ok", STATE["delay"]
        if count is not None:
            if count <= 0:
                STATE["mode"] = "ok"
                return "ok", STATE["delay"]
            STATE["count"] = count - 1
        return mode, STATE["delay"]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    timeout = 5

    def log_message(self, *args):  # quiet
        pass

    def _send(self, code, payload=None, raw=None, headers=None):
        body = raw if raw is not None else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest()
        if self.headers.get("Transfer-Encoding") or n < 0:
            raise BadRequest()
        if n > MAX_BODY:
            raise BadRequest(413)
        return self.rfile.read(n) if n else b""

    def _control(self, method, path):
        if path == "/__mock/stats" and method == "GET":
            with LOCK:
                return self._send(200, {"requests": dict(STATE["stats"]), "mode": STATE["mode"]})
        if path == "/__mock/reset" and method == "POST":
            self._body()
            reset(); return self._send(200, {"ok": True})
        if path == "/__mock/scenario" and method == "POST":
            try:
                req = json.loads(self._body() or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad json"})
            if not isinstance(req, dict):
                raise BadRequest()
            mode, endpoint, count = req.get("mode", "ok"), req.get("endpoint"), req.get("count")
            delay = req.get("delay", 3.0)
            if (not isinstance(mode, str) or mode not in MODES
                    or (endpoint is not None and (not isinstance(endpoint, str) or endpoint not in ENDPOINTS))
                    or (count is not None and (type(count) is not int or not 1 <= count <= 100000))
                    or type(delay) not in (int, float) or not 0 <= delay <= 60):
                raise BadRequest()
            with LOCK:
                STATE.update(mode=mode, endpoint=endpoint, count=count, delay=delay)
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "unknown control path"})

    def _handle(self, method):
        target = urlsplit(self.path)
        path = target.path
        if path == "/__mock/redirect-target" and method == "GET":
            with LOCK:
                STATE["stats"]["RedirectTarget"] = STATE["stats"].get("RedirectTarget", 0) + 1
            return self._send(200, {"synthetic_redirect_target": True})
        if path.startswith("/__mock/"):
            return self._control(method, path)
        if not path.startswith(PREFIX):
            return self._send(404, {"Success": False})
        parts = path[len(PREFIX):].split("/")
        endpoint = parts[0]
        cases = endpoint == "GetContactCases"
        if endpoint not in ENDPOINTS:
            return self._send(404, {"Success": False})
        if cases:
            # Synthetic route validation, not authentication. Never retain the
            # token, contact type, identity or complete request path in state.
            if (len(parts) != 4 or not 1 <= len(unquote(parts[1])) <= 4096
                    or not re.fullmatch(r"[0-9]{9}", parts[2])
                    or not re.fullmatch(r"[0-9]{9}", parts[3])):
                return self._send(404, {"Success": False})
        elif len(parts) != 1:
            return self._send(404, {"Success": False})
        if (method == "GET") != (endpoint in {"GetSubjectCategories", "GetContactCases"}):
            return self._send(405, {"Success": False})
        raw = self._body() if method == "POST" else b""
        with LOCK:
            STATE["stats"][endpoint] = STATE["stats"].get(endpoint, 0) + 1
        mode, delay = scenario_for(endpoint)
        success_key = "is_success" if cases else "Success"
        if mode == "unauthorized":
            return self._send(401, {success_key: False})
        if mode == "rate_limit":
            return self._send(429, {"Success": False}, headers={"Retry-After": "1"})
        if mode == "server_error":
            return self._send(500, {"Success": False})
        if mode == "slow":
            time.sleep(delay)
        if mode == "bad_json":
            return self._send(200, raw=b"<html>not json</html>")
        # Keep the remaining fields valid when changing only a success flag.
        # Otherwise a permissive flag parser could fail on a missing token/list
        # and the integration test would falsely credit the strictness guard.
        flag_fields = {"incidents": []} if cases else ({"Token": "mock-token"} if endpoint == "Login" else {})
        if mode == "bad_success":
            return self._send(200, {**flag_fields, success_key: "true"})
        if mode == "missing_success":
            return self._send(200, flag_fields)
        if mode == "non_object":
            return self._send(200, None)
        if mode == "missing_token":
            return self._send(200, {success_key: True})
        if mode == "oversized":
            # Otherwise-successful JSON plus whitespace, so only the bounded
            # reader can reject it. At most one bounded 16MiB buffer per call.
            payload = ({"is_success": True, "incidents": []} if cases else
                       CATEGORIES if endpoint == "GetSubjectCategories" else
                       {"Success": True, "Token": "mock-large-token"})
            return self._send(200, raw=json.dumps(payload).encode() + b" " * MAX_BODY)
        if mode == "bad_cases_list":
            return self._send(200, {"is_success": True, "incidents": "not-a-list"})
        if mode == "bad_case_item":
            return self._send(200, {"is_success": True, "incidents": [None]})
        if mode == "failure":
            return self._send(200, {**flag_fields, success_key: False, "Message": "mock failure"})
        if mode == "redirect":
            return self._send(302, raw=b"", headers={"Location": "/__mock/redirect-target"})
        if mode == "drop":
            self.close_connection = True
            return
        if not self.headers.get("Ocp-Apim-Subscription-Key"):
            return self._send(401, {"Success": False})
        if cases:
            # Field names and route shape follow the bounded reader's contract.
            # Contents and date mix are fixtures, not a captured municipal reply.
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if (set(query) != {"from", "caseType"} or len(query["from"]) != 1
                        or query["caseType"] != ["2"]
                        or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", query["from"][0])):
                    raise ValueError()
                day = date.fromisoformat(query["from"][0])
                previous = day - timedelta(days=1)
            except (ValueError, OverflowError):
                return self._send(400, {"is_success": False})
            return self._send(200, {"is_success": True, "incidents": [
                {"createdon": day.isoformat() + "T12:00:00+02:00", "ticketnumber": "MOCK-CASE-TODAY"},
                {"createdon": previous.isoformat() + "T12:00:00+02:00", "ticketnumber": "MOCK-CASE-PRIOR-DAY"},
                {"createdon": day.isoformat() + "T23:30:00Z", "ticketnumber": "MOCK-CASE-CROSSES-MIDNIGHT"},
            ]})
        if method == "GET":  # GetSubjectCategories
            return self._send(200, CATEGORIES)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            return self._send(400, {"Success": False})
        if not isinstance(body, dict):
            return self._send(400, {"Success": False})
        if endpoint == "Login":
            with LOCK:
                token = "mock-token-%d" % (len(STATE["tokens"]) + 1)
                STATE["tokens"].add(token)
            return self._send(200, {"Success": True, "Token": token})
        if endpoint == "createupdatecontact":
            return self._send(200, {"Success": True, "ContactIdInCRM": "mock-contact-1"})
        if endpoint == "CreateCase":
            key = hashlib.sha256(json.dumps({k: v for k, v in body.items() if k != "Token"},
                                            sort_keys=True).encode()).hexdigest()
            with LOCK:
                if mode == "duplicate" and key in STATE["seen_cases"]:
                    return self._send(200, {"Success": False, "Message": "duplicate (assumed)"})
                n = STATE["next_case"]; STATE["next_case"] += 1
                STATE["seen_cases"][key] = n
                crm = "00000000-0000-0000-0000-000000000000" if mode == "queued_case" else "mock-case-%d" % n
                web = "mock-web-%d" % n
                STATE["created_refs"][web] = crm
                if mode == "queued_case":
                    STATE["strict_refs"] = True
            result = {"Success": True, "CaseIdInCRM": crm, "WebCaseIdInCRM": web}
            if mode != "queued_case":
                result["CaseNumberInCRM"] = "0000-%07d" % n
            return self._send(200, result)
        if endpoint == "AddFileToCase":
            with LOCK:
                strict = STATE["strict_refs"]
                refs = dict(STATE["created_refs"])
            crm, web = body.get("caseIdInCRM"), body.get("webCaseIdInCRM")
            if strict and (not isinstance(crm, str) or not isinstance(web, str) or refs.get(web) != crm):
                return self._send(422, {"Success": False})
            content = body.get("fileContent", "")
            if not isinstance(content, str):
                raise BadRequest()
            size = len(content)
            return self._send(200, {"Success": True, "ReceivedBase64Chars": size})
        self._send(404, {"Success": False})

    def _safe_handle(self, method):
        try:
            self._handle(method)
        except BadRequest as e:
            self.close_connection = True
            self._send(e.code, {"Success": False, "Message": "Invalid mock request"})
        except (BrokenPipeError, ConnectionResetError):
            # Expected when exercising timeouts; never log request content.
            self.close_connection = True

    def do_GET(self):
        self._safe_handle("GET")

    def do_POST(self):
        self._safe_handle("POST")


def make_server(port=0, scenario="ok", delay=3.0):
    if scenario not in MODES or not 0 <= delay <= 60:
        raise ValueError("Invalid startup scenario or delay")
    reset(scenario, delay)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def publish_ready(path, origin):
    """Publish complete readiness JSON atomically, never overwrite a file/link."""
    with tempfile.TemporaryDirectory(prefix="mock-ready-", dir=path.parent) as tmp:
        candidate = Path(tmp) / "ready.json"
        candidate.write_text(json.dumps({"base_url": origin + PREFIX,
                                         "control_url": origin}), encoding="utf-8")
        os.link(candidate, path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8106)
    ap.add_argument("--scenario", default="ok")
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--ready-file", type=Path,
                    help="exclusively create a synthetic host/port readiness JSON file")
    a = ap.parse_args()
    srv = make_server(a.port, a.scenario, a.delay)
    origin = "http://127.0.0.1:%d" % srv.server_address[1]
    try:
        if a.ready_file:
            publish_ready(a.ready_file, origin)
        print("mock municipal API on " + origin + PREFIX, flush=True)
        srv.serve_forever()
    finally:
        srv.server_close()
