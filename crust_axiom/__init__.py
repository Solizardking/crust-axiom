"""Crust Axiom: bounded, opt-in host telemetry. Never a proof or an audit log."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler

# Explicitly fixed destination; a configuration value cannot redirect credentials.
ENDPOINT = "https://api.axiom.co/v1/datasets/"
ID = re.compile(r"[A-Za-z0-9_.-]{1,96}\Z")
REV = re.compile(r"[a-f0-9]{40,64}\Z")
STATES = {"open", "active", "accepted", "paid"}
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
TRACKS = {"Bitcoin / Clarity": "bitcoin-clarity", "CUDA": "cuda", "Launchpad": "launchpad", "Percolator": "percolator", "Post-quantum": "post-quantum", "Research infrastructure": "research-infrastructure", "SVM Notes": "svm-notes", "Verification infrastructure": "verification-infrastructure"}
LOG_CODES = {"startup", "health", "catalog_snapshot", "export_failed"}
MAX_BATCH = 100

def safe_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("invalid event identifier")
    return value

def bounty(slot):
    status = slot["status"]
    if status not in STATES:
        raise ValueError("invalid bounty status")
    amount = slot["reward_sol"]
    if type(amount) not in (int, float) or not 0 <= amount <= 100:
        raise ValueError("invalid reward")
    return {"kind": "bounty", "slot_id": safe_id(slot["slot_id"]),
            "status": status, "reward_sol": amount}

def research(record):
    track = record["track"]
    track = TRACKS.get(track, track)
    if track not in TRACKS.values():
        raise ValueError("unknown research track")
    event = {"kind": "research", "track": track}
    revision = record.get("revision")
    if isinstance(revision, str) and REV.fullmatch(revision):
        event["revision"] = revision
    pr = record.get("pr")
    if type(pr) is int and 0 < pr < 1_000_000:
        event["pr"] = pr
    return event

def snapshot(catalog):
    events = [bounty(s) for s in catalog["slots"]] + [research(r) for r in catalog["research"]]
    for event in events:
        event["event_id"] = hashlib.sha256(json.dumps(event, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return events

def log_event(code, level="INFO"):
    if code not in LOG_CODES or level not in LEVELS:
        raise ValueError("unsupported structured log event")
    return {"kind": "log", "code": code, "level": level}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def send(events, *, environ=None, opener=None):
    """Send only canonical events, with no retries or arbitrary URL. Return counts only."""
    env = os.environ if environ is None else environ
    if env.get("CRUST_AXIOM_ENABLED") != "1":
        return {"enabled": False, "sent": 0}
    token = env.get("AXIOM_TOKEN", "").strip()
    dataset = safe_id(env.get("AXIOM_DATASET", ""))
    if dataset in (".", ".."):
        raise ValueError("invalid dataset")
    if not token:
        raise ValueError("missing Axiom token")
    # Validate exact schema before any outbound request. Never serialize free text.
    for event in events:
        kind = event.get("kind")
        if kind == "bounty":
            clean = bounty(event)
        elif kind == "research":
            clean = research(event)
        elif kind == "log":
            clean = log_event(event.get("code"), event.get("level"))
        else:
            raise ValueError("unsupported event kind")
        if "event_id" in event:
            clean["event_id"] = hashlib.sha256(json.dumps(clean, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if clean != event:
            raise ValueError("unexpected event fields")
    sent = 0
    opener = opener or build_opener(NoRedirect())
    for start in range(0, len(events), MAX_BATCH):
        chunk = events[start:start + MAX_BATCH]
        req = Request(ENDPOINT + dataset + "/ingest", data=json.dumps(chunk, allow_nan=False).encode(),
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                      method="POST")
        try:
            with opener.open(req, timeout=5) as response:
                if not 200 <= response.status < 300:
                    raise OSError("ingest rejected")
        except Exception:
            raise RuntimeError("Axiom ingest failed; inspect configuration privately") from None
        sent += len(chunk)
    return {"enabled": True, "sent": sent}

class CrustLogHandler(logging.Handler):
    """Adapter for a dedicated logger. Only fixed event codes are forwarded."""
    def emit(self, record):
        try:
            event = log_event(getattr(record, "crust_event", None), record.levelname)
            send([event])
        except (ValueError, RuntimeError):
            # Do not recurse into logging or disclose the failing request.
            return
