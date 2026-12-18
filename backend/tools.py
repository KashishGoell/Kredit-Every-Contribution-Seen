"""Tools the agents can call.

Each function mirrors a real API the production version would use:

    teams.*     Microsoft Graph API (chat and channel messages)
    devops.*    Azure DevOps REST API (pull requests, work items)
    incidents.* the incident tool (ServiceNow, PagerDuty, ...)
    sharepoint.* Microsoft Graph API (documents and view analytics)

In the demo they read data/seed.json. Swapping in the live APIs changes this
file only; the agents don't know the difference. The same functions are also
published as an MCP server in mcp_server.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

SEED = Path(__file__).resolve().parent.parent / "data" / "seed.json"


@lru_cache(maxsize=1)
def _data() -> dict:
    if not SEED.exists():
        from . import seed
        seed.main()
    return json.loads(SEED.read_text())


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def people() -> list[dict]:
    return _data()["people"]


def person(pid: str) -> dict:
    return next(p for p in people() if p["id"] == pid)


def review_on_file() -> dict:
    return _data()["review_on_file"]


def meta() -> dict:
    return _data()["meta"]


# --- teams.* ---------------------------------------------------------------
def teams_search_messages(channel_suffix: str = "", since: str | None = None) -> list[dict]:
    """Channel messages, optionally only channels ending in channel_suffix."""
    out = [m for m in _data()["messages"] if m["channel"].endswith(channel_suffix)]
    if since:
        out = [m for m in out if m["ts"] >= since]
    return out


def teams_get_message(mid: str) -> dict | None:
    return next((m for m in _data()["messages"] if m["id"] == mid), None)


# --- devops.* --------------------------------------------------------------
def devops_find_activity(person_id: str, after: str, within_hours: int, topic: str) -> list[dict]:
    """Pull requests a person merged on a topic within a time window."""
    start, end = _t(after), _t(after) + timedelta(hours=within_hours)
    return sorted(
        (p for p in _data()["pull_requests"]
         if p["author"] == person_id and p["topic"] == topic and start <= _t(p["merged"]) <= end),
        key=lambda p: p["merged"])


def devops_reviews_by(person_id: str) -> list[dict]:
    out = []
    for p in _data()["pull_requests"]:
        for r in p["reviews"]:
            if r["by"] == person_id:
                out.append({"pr": p, "review": r})
    return out


def devops_work_items(assignee: str | None = None, feature: str | None = None) -> list[dict]:
    items = _data()["work_items"]
    if assignee:
        items = [w for w in items if w["assignee"] == assignee]
    if feature:
        items = [w for w in items if w["feature"] == feature]
    return items


# --- incidents.* -------------------------------------------------------------
def incidents_resolved_by(person_id: str) -> list[dict]:
    return [i for i in _data()["incidents"] if i["resolved_by"] == person_id]


# --- sharepoint.* ------------------------------------------------------------
def sharepoint_docs_by(person_id: str) -> list[dict]:
    return [d for d in _data()["docs"] if d["author"] == person_id]
