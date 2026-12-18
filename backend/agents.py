"""The four agents.

    Spotter      finds moments of help in work signals
    Linker       follows each moment forward to the outcome it enabled, or drops it
    Impact       turns kept links into numbers people understand
    Storyteller  writes the statement; every line must carry a source link

Each agent is a plain function: state in, partial state out. graph.py wires
them together with LangGraph. Every tool call and decision is written to
state["trace"], which is what the UI replays.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from . import tools

HOURS_PER_UNBLOCK = 1.5          # conservative estimate, shown as "est." in the UI
LINK_WINDOW_HOURS = 72
HERO = {("rohit", "idempotency"), ("farah", "deep-links")}   # moments narrated step by step
JOINERS = {"priya", "tara", "dev", "kabir", "ishaan"}        # plus the first link found for each new joiner


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _name(pid: str) -> str:
    return tools.person(pid)["name"]


def _first(pid: str) -> str:
    return _name(pid).split()[0]


def _ev(agent: str, kind: str, text: str, **extra) -> dict:
    return {"agent": agent, "kind": kind, "text": text, **extra}


def _gap(a: str, b: str) -> str:
    m = int((_t(b) - _t(a)).total_seconds() // 60)
    if m < 60:
        return f"{m} min"
    h, m = divmod(m, 60)
    if h >= 24:
        return f"{h // 24} d {h % 24} h" if h % 24 else f"{h // 24} d"
    return f"{h} h {m:02d} min" if m else f"{h} h"


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _day(s: str) -> str:
    return f"{int(s[8:10])} {MONTHS[int(s[5:7]) - 1]}, {s[11:16]}"


def topic_label(t: str) -> str:
    from .seed import LABEL
    return LABEL.get(t, t)


# --- Spotter ------------------------------------------------------------------
def _looks_helpful(llm, reply: dict, question: dict) -> tuple[bool, str]:
    ans = llm.json(
        "You read workplace chat. Decide if a reply is a substantive attempt to help with the "
        "question (an explanation, a fix, a pointer). Thank-yous, jokes and 'same here' are not. "
        'Answer JSON: {"help": true|false, "reason": "<8 words>"}',
        f"Question: {question['text']}\nReply: {reply['text']}")
    if ans is not None and isinstance(ans.get("help"), bool):
        return ans["help"], ans.get("reason", "")
    text = reply["text"].lower()
    trivial = len(text) < 40 or text.startswith(("thanks", "thank you", "+1", "same"))
    return (not trivial), ("explains a fix" if not trivial else "too short to be help")


def spotter(state: dict) -> dict:
    llm, who = state["llm"], state["subject"]
    trace = [_ev("Spotter", "start", f"Reading H2 2026 work signals for {_name(who)}'s team")]
    start = tools.meta()["start"]

    help_msgs = tools.teams_search_messages("-help", since=start)
    channels = sorted({m["channel"] for m in help_msgs})
    trace.append(_ev("Spotter", "tool", f"{len(help_msgs)} messages in {len(channels)} help channels",
                     call=f'teams.search_messages(channel="*-help", since="{start[:10]}")'))
    social = [m for m in tools.teams_search_messages(since=start) if not m["channel"].endswith("-help")]
    trace.append(_ev("Spotter", "skip", f"Skipped {len(social)} social messages "
                                        f"(\u201c{social[0]['text']}\u201d and others)"))

    by_id = {m["id"]: m for m in help_msgs}
    moments, thanks = [], 0
    for m in help_msgs:
        q = by_id.get(m["reply_to"]) if m["reply_to"] else None
        if not q:
            continue
        if m["author"] == q["author"]:
            thanks += 1
            continue
        ok, why = _looks_helpful(llm, m, q) if m["author"] == who else (True, "")
        if ok:
            moments.append({"kind": "answer", "helper": m["author"], "asker": q["author"],
                            "topic": m["topic"], "ts": m["ts"], "question": q, "answer": m})
    trace.append(_ev("Spotter", "skip", f"Ignored {thanks} thank-you replies: thanks is not help"))
    mine = [x for x in moments if x["helper"] == who]
    trace.append(_ev("Spotter", "found", f"{len(mine)} answers by {_first(who)} that explain a fix "
                                         f"({len(moments)} across the whole team)"))

    reviews = tools.devops_reviews_by(who)
    trace.append(_ev("Spotter", "tool", f"{len(reviews)} pull request reviews",
                     call=f'devops.reviews_by(reviewer="{who}")'))
    incs = tools.incidents_resolved_by(who)
    trace.append(_ev("Spotter", "tool", f"{len(incs)} incident resolved: {incs[0]['id']}" if incs
                     else "no incidents", call=f'incidents.resolved_by("{who}")'))
    docs = tools.sharepoint_docs_by(who)
    trace.append(_ev("Spotter", "tool", f"{len(docs)} document written", call=f'sharepoint.docs_by("{who}")'))
    return {"moments": moments, "reviews": reviews, "incidents": incs, "docs": docs, "trace": trace}


# --- Linker -------------------------------------------------------------------
def linker(state: dict) -> dict:
    who = state["subject"]
    trace = [_ev("Linker", "start", "Following each moment forward to see what it enabled")]
    links, dropped, team_links = [], [], []
    narrated = set()

    for mo in sorted(state["moments"], key=lambda x: x["ts"]):
        acts = tools.devops_find_activity(mo["asker"], mo["answer"]["ts"], LINK_WINDOW_HOURS, mo["topic"])
        key = (mo["asker"], mo["topic"])
        narrate = mo["helper"] == who and (
            (key in HERO and key not in narrated) or
            (mo["asker"] in JOINERS and acts and mo["asker"] not in narrated and len(narrated) < 4))
        if narrate:
            narrated.add(key if key in HERO else mo["asker"])
            trace.append(_ev("Linker", "tool",
                             f"Looking for {_first(mo['asker'])}'s work on {topic_label(mo['topic'])} after {_day(mo['answer']['ts'])}",
                             call=f'devops.find_activity(person="{mo["asker"]}", topic="{mo["topic"]}", within="72h")'))
        if acts:
            pr = acts[0]
            link = {**mo, "pr": pr, "gap": _gap(mo["answer"]["ts"], pr["merged"])}
            team_links.append(link)
            if mo["helper"] == who:
                links.append(link)
                if narrate:
                    trace.append(_ev("Linker", "link", f"{_first(mo['asker'])} merged {pr['id']} "
                                     f"\u201c{pr['title']}\u201d {link['gap']} after {_first(who)}'s answer",
                                     ref=mo["answer"]["id"]))
        elif mo["helper"] == who:
            dropped.append({**mo, "reason": f"No outcome found within {LINK_WINDOW_HOURS} h"})
            if narrate:
                trace.append(_ev("Linker", "drop", f"Nothing followed {_first(who)}'s reply to "
                                 f"{_first(mo['asker'])}. Dropped: no proof, no credit", ref=mo["answer"]["id"]))
    trace.append(_ev("Linker", "found", f"{len(links)} answers linked to a merged change; "
                                        f"{len(dropped)} dropped for lack of proof"))

    caught = [r for r in state["reviews"] if r["review"]["caught"]]
    for r in caught:
        trace.append(_ev("Linker", "link", f"Review on {r['pr']['id']} stopped a bug before release: "
                         f"\u201c{r['review']['comment'][:72]}\u2026\u201d", ref=r["pr"]["id"]))
    for inc in state["incidents"]:
        trace.append(_ev("Linker", "link", f"{inc['id']} ({inc['severity']}) resolved at "
                         f"{inc['resolved'][11:]} by {_first(who)}, {_gap(inc['opened'], inc['resolved'])} "
                         f"after it opened", ref=inc["id"]))

    joiners = {p["id"]: p for p in tools.people() if p["joined"]}
    doc_links = []
    for d in state["docs"]:
        early = [v for v in d["views"] if v["by"] in joiners and
                 _t(v["ts"]) <= _t(joiners[v["by"]]["joined"] + "T00:00") + timedelta(days=7)]
        doc_links.append({"doc": d, "joiners": early})
        trace.append(_ev("Linker", "link", f"\u201c{d['title']}\u201d opened by {len(early)} new joiners "
                         f"in their first week", ref=d["id"]))

    feature = tools.devops_work_items(feature="Refund retry")
    helped = {l["pr"]["work_item"] for l in links if l["asker"] == "rohit"}
    feat = {"name": "Refund retry", "owner": "rohit", "items": len(feature),
            "moved_after_help": sum(1 for w in feature if w["id"] in helped)}
    trace.append(_ev("Linker", "link", f"{feat['moved_after_help']} of the {feat['items']} items in Rohit's "
                     f"\u201c{feat['name']}\u201d feature moved forward after {_first(who)}'s help"))
    return {"links": links, "dropped": dropped, "team_links": team_links, "caught": caught,
            "doc_links": doc_links, "feature": feat, "trace": trace}


# --- Impact -------------------------------------------------------------------
def impact(state: dict) -> dict:
    who = state["subject"]
    links = state["links"]
    people = {l["asker"] for l in links}
    teams = {tools.person(p)["team"] for p in people}
    late = [l for l in links if int(l["answer"]["ts"][11:13]) >= 21]
    joiners = {j["by"] for d in state["doc_links"] for j in d["joiners"]}
    totals = {
        "people_unblocked": len(people),
        "teams_helped": len(teams),
        "answers_linked": len(links),
        "answers_dropped": len(state["dropped"]),
        "hours_saved_est": round(len(links) * HOURS_PER_UNBLOCK),
        "reviews": len(state["reviews"]),
        "bugs_stopped": len(state["caught"]),
        "incidents_resolved": len(state["incidents"]),
        "joiners_onboarded": len(joiners),
        "late_night_answers": len(late),
        "closed_items_on_file": len(tools.devops_work_items(assignee=who)),
    }
    trace = [
        _ev("Impact", "metric", f"{totals['people_unblocked']} people unblocked across {totals['teams_helped']} teams"),
        _ev("Impact", "metric", f"About {totals['hours_saved_est']} hours of colleagues' time saved "
                                f"(est. {HOURS_PER_UNBLOCK} h per unblock)"),
        _ev("Impact", "metric", f"{totals['reviews']} reviews, {totals['bugs_stopped']} bug stopped before customers saw it"),
        _ev("Impact", "metric", f"{totals['late_night_answers']} answers given after 9 pm. "
                                f"Flagged privately to {_first(who)} only"),
    ]
    return {"totals": totals, "trace": trace}


# --- Storyteller --------------------------------------------------------------
def storyteller(state: dict) -> dict:
    who, t, llm = state["subject"], state["totals"], state["llm"]
    first = _first(who)
    inc = state["incidents"][0] if state["incidents"] else None
    caught = state["caught"][0] if state["caught"] else None
    doc = state["doc_links"][0] if state["doc_links"] else None
    rohit = next((l for l in state["links"] if l["asker"] == "rohit"), None)
    f = state["feature"]

    lines = [
        {"id": "unblocked", "text": f"Unblocked {t['people_unblocked']} colleagues across {t['teams_helped']} teams, "
                                     f"saving them about {t['hours_saved_est']} hours.",
         "proofs": [l["answer"]["id"] for l in state["links"][:3]]},
        {"id": "bug", "text": f"Stopped a double-charge bug in review before it reached customers.",
         "proofs": [caught["pr"]["id"]] if caught else []},
        {"id": "incident", "text": f"Resolved {inc['id']}, the {inc['severity']} checkout slowdown during the "
                                   f"Diwali sale, at {inc['resolved'][11:]} am.",
         "proofs": [inc["id"]]} if inc else None,
        {"id": "doc", "text": f"Wrote \u201c{doc['doc']['title']}\u201d, used by all {len(doc['joiners'])} new "
                              f"joiners in their first week.", "proofs": [doc["doc"]["id"]]} if doc else None,
        {"id": "feature", "text": f"Moved {f['moved_after_help']} of the {f['items']} items in Rohit's "
                                  f"\u201c{f['name']}\u201d feature forward with her answers.",
         "proofs": [rohit["answer"]["id"], rohit["pr"]["id"]] if rohit else []},
        {"id": "reviews", "text": f"Reviewed {t['reviews']} pull requests from {len({tools.person(r['pr']['author'])['team'] for r in state['reviews']})} teams.",
         "proofs": [r["pr"]["id"] for r in state["reviews"][:2]]},
        {"id": "late", "text": f"Answered {t['late_night_answers']} questions after 9 pm. "
                               f"Private to {first}: worth rebalancing.", "proofs": [], "private": True},
    ]
    lines = [l for l in lines if l]

    trace = [_ev("Storyteller", "start", f"Drafting {first}'s statement")]
    polished = llm.json(
        "Rewrite each line of a contribution statement in plain, factual English. Keep every number. "
        'Return JSON {"lines": ["..."]} in the same order.',
        "\n".join(l["text"] for l in lines))
    if polished and len(polished.get("lines", [])) == len(lines):
        for l, txt in zip(lines, polished["lines"]):
            l["text"] = txt
        trace.append(_ev("Storyteller", "note", f"Wording polished by {llm.label}"))

    kept = []
    for l in lines:
        if l.get("private") or l["proofs"]:
            kept.append(l)
        else:
            trace.append(_ev("Storyteller", "drop", f"Removed a line with no source: \u201c{l['text']}\u201d"))
    trace.append(_ev("Storyteller", "done", f"{len(kept)} lines, every claim linked to its source. "
                                            f"Waiting for {first} to review before anything is shared"))
    return {"statement": kept, "trace": trace}


# --- Team view (anonymous by default) -----------------------------------------
def team_view(team_links: list[dict]) -> dict:
    given, edges = Counter(), Counter()
    for l in team_links:
        given[l["helper"]] += 1
        edges[(l["helper"], l["asker"])] += 1
    total = sum(given.values())
    top3 = given.most_common(3)
    topic_helpers = defaultdict(Counter)
    for l in team_links:
        topic_helpers[l["topic"]][l["helper"]] += 1
    risks = []
    for topic, c in topic_helpers.items():
        helper, n = c.most_common(1)[0]
        share = n / sum(c.values())
        if share >= 0.8 and sum(c.values()) >= 3:
            risks.append({"topic": topic_label(topic).capitalize(), "person": helper, "share": round(share * 100), "answers": sum(c.values())})
    risks.sort(key=lambda r: (-r["answers"]))
    return {
        "nodes": [{"id": p["id"], "name": p["name"], "team": p["team"], "given": given.get(p["id"], 0)}
                  for p in tools.people()],
        "edges": [{"from": a, "to": b, "n": n} for (a, b), n in edges.items()],
        "total": total,
        "top3_share": round(sum(n for _, n in top3) / total * 100) if total else 0,
        "top3": [p for p, _ in top3],
        "risks": risks,
    }
