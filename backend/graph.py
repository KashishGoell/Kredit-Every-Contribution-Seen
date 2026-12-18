"""Wires the agents into a LangGraph state graph and shapes the output for the UI.

    Spotter -> Linker -> Impact -> Storyteller

If LangGraph isn't installed, the same nodes run in order with the same state,
so the demo still works on a bare Python install.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from . import agents, tools
from .llm import LLM


class LedgerState(TypedDict, total=False):
    subject: str
    llm: Any
    trace: Annotated[list, operator.add]
    moments: list
    reviews: list
    incidents: list
    docs: list
    links: list
    dropped: list
    team_links: list
    caught: list
    doc_links: list
    feature: dict
    totals: dict
    statement: list


NODES = [("spotter", agents.spotter), ("linker", agents.linker),
         ("impact", agents.impact), ("storyteller", agents.storyteller)]


def _run_graph(state: dict) -> tuple[dict, str]:
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError:
        for _, fn in NODES:
            out = fn(state)
            state = {**state, **out, "trace": state.get("trace", []) + out.get("trace", [])}
        return state, "sequential (LangGraph not installed)"
    g = StateGraph(LedgerState)
    for name, fn in NODES:
        g.add_node(name, fn)
    g.add_edge(START, "spotter")
    for (a, _), (b, _) in zip(NODES, NODES[1:]):
        g.add_edge(a, b)
    g.add_edge("storyteller", END)
    return g.compile().invoke(state), "LangGraph"


def _name(pid: str) -> str:
    return tools.person(pid)["name"]


def _msg(m: dict) -> dict:
    return {"type": "teams", "id": m["id"], "ts": m["ts"], "channel": m["channel"],
            "author": _name(m["author"]), "text": m["text"]}


def _pr(p: dict) -> dict:
    return {"type": "pr", "id": p["id"], "ts": p["merged"], "title": p["title"],
            "author": _name(p["author"]), "work_item": p["work_item"]}


def _entries(s: dict) -> list[dict]:
    rows = []
    for l in s["links"]:
        rows.append({"id": l["answer"]["id"], "date": l["answer"]["ts"], "kind": "answer", "status": "kept",
                     "text": f"Answered a question on {agents.topic_label(l['topic'])}",
                     "who": _name(l["asker"]), "team": tools.person(l["asker"])["team"],
                     "outcome": f"{l['pr']['id']} merged {l['gap']} later",
                     "late": int(l["answer"]["ts"][11:13]) >= 21,
                     "proofs": [_msg(l["question"]), _msg(l["answer"]), _pr(l["pr"])], "value": 1})
    for d in s["dropped"]:
        rows.append({"id": d["answer"]["id"], "date": d["answer"]["ts"], "kind": "answer", "status": "dropped",
                     "text": f"Replied to a question on {agents.topic_label(d['topic'])}", "who": _name(d["asker"]),
                     "team": tools.person(d["asker"])["team"], "outcome": d["reason"],
                     "proofs": [_msg(d["question"]), _msg(d["answer"])], "value": 0})
    for r in s["caught"]:
        rows.append({"id": r["pr"]["id"], "date": r["review"]["ts"], "kind": "review", "status": "kept",
                     "text": "Stopped a double-charge bug in review", "who": _name(r["pr"]["author"]),
                     "team": "Checkout", "outcome": "Fixed before release",
                     "proofs": [{"type": "review", "id": r["pr"]["id"], "ts": r["review"]["ts"],
                                 "title": r["pr"]["title"], "author": _name(r["pr"]["author"]),
                                 "text": r["review"]["comment"]}], "value": 0})
    for i in s["incidents"]:
        rows.append({"id": i["id"], "date": i["opened"], "kind": "incident", "status": "kept",
                     "text": f"Resolved {i['id']}: {i['title']}", "who": "Every customer at checkout",
                     "team": "All", "outcome": f"{i['severity']}, fixed at {i['resolved'][11:]}", "late": True,
                     "proofs": [{"type": "incident", "id": i["id"], "ts": i["resolved"], "title": i["title"],
                                 "text": i["fix"], "author": _name(i["resolved_by"]),
                                 "acknowledged_by": _name(i["acknowledged_by"])}], "value": 0})
    for d in s["doc_links"]:
        rows.append({"id": d["doc"]["id"], "date": d["doc"]["created"], "kind": "doc", "status": "kept",
                     "text": f"Wrote \u201c{d['doc']['title']}\u201d", "who": f"{len(d['joiners'])} new joiners",
                     "team": "All", "outcome": "Used in their first week",
                     "proofs": [{"type": "doc", "id": d["doc"]["id"], "ts": d["doc"]["created"],
                                 "title": d["doc"]["title"], "author": _name(d["doc"]["author"]),
                                 "viewers": [_name(j["by"]) for j in d["joiners"]]}], "value": 0})
    return sorted(rows, key=lambda r: r["date"])


def run(subject: str = "ananya") -> dict:
    llm = LLM()
    state, engine = _run_graph({"subject": subject, "llm": llm, "trace": []})
    who = tools.person(subject)
    return {
        "meta": {**tools.meta(), "engine": engine, "model": llm.label},
        "subject": {"id": subject, "name": who["name"], "team": who["team"],
                    "manager": _name(tools.meta()["manager"])},
        "review_on_file": tools.review_on_file(),
        "trace": state["trace"],
        "entries": _entries(state),
        "totals": state["totals"],
        "feature": state["feature"],
        "statement": state["statement"],
        "team": agents.team_view(state["team_links"]),
    }
