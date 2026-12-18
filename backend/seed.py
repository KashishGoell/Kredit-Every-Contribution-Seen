"""Generates a realistic, fully synthetic workspace for the demo.

Nothing here is real employee data. The team, messages, pull requests and
incidents are invented, but shaped like the signals Microsoft Teams, Azure
DevOps and an incident tool would expose. Output is deterministic (fixed seed),
so every demo run tells the same story.

    python -m backend.seed      ->  data/seed.json
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

RNG = random.Random(7)
START = datetime(2026, 7, 1, 9, 0)
END = datetime(2026, 12, 12, 18, 0)

PEOPLE = [
    # id, name, team, joined (None = before the period)
    ("ananya", "Ananya Rao", "Payments", None),
    ("rohit", "Rohit Mehta", "Payments", None),
    ("zoya", "Zoya Sheikh", "Payments", None),
    ("priya", "Priya Nair", "Payments", "2026-08-03"),
    ("tara", "Tara Menon", "Payments", "2026-10-05"),
    ("arjun", "Arjun Das", "Payments", None),
    ("karthik", "Karthik Subramanian", "Checkout", None),
    ("meera", "Meera Iyer", "Checkout", None),
    ("nikhil", "Nikhil Rao", "Checkout", None),
    ("aditi", "Aditi Kapoor", "Checkout", None),
    ("harsh", "Harsh Vardhan", "Checkout", None),
    ("dev", "Dev Malhotra", "Checkout", "2026-09-07"),
    ("neha", "Neha Kulkarni", "Mobile", None),
    ("farah", "Farah Siddiqui", "Mobile", None),
    ("rahul", "Rahul Pillai", "Mobile", None),
    ("anjali", "Anjali Verma", "Mobile", None),
    ("kabir", "Kabir Sethi", "Mobile", "2026-11-02"),
    ("sana", "Sana Khan", "Risk", None),
    ("omar", "Omar Farooq", "Risk", None),
    ("lakshmi", "Lakshmi Narayan", "Risk", None),
    ("yusuf", "Yusuf Ali", "Risk", None),
    ("vikram", "Vikram Joshi", "Data", None),
    ("pooja", "Pooja Hegde", "Data", None),
    ("siddharth", "Siddharth Rao", "Data", None),
    ("ritu", "Ritu Sharma", "Data", None),
    ("ishaan", "Ishaan Bose", "Data", "2026-08-17"),
]
TEAM_OF = {p[0]: p[2] for p in PEOPLE}
MANAGER = "arjun"

# Who knows what. Questions on a topic usually go to its experts.
LABEL = {"upi-intent": "UPI intent", "deep-links": "deep links", "fraud-rules": "fraud rules"}

TOPICS = {
    "refunds": ("Payments", ["ananya"]),
    "settlement": ("Payments", ["ananya", "zoya"]),
    "idempotency": ("Payments", ["ananya"]),
    "webhooks": ("Payments", ["ananya", "rohit"]),
    "ledger": ("Payments", ["ananya"]),
    "capture": ("Checkout", ["karthik", "ananya"]),
    "cart": ("Checkout", ["meera", "karthik"]),
    "latency": ("Checkout", ["karthik", "meera"]),
    "upi-intent": ("Mobile", ["ananya", "neha"]),
    "deep-links": ("Mobile", ["neha"]),
    "chargebacks": ("Risk", ["sana", "ananya"]),
    "fraud-rules": ("Risk", ["sana"]),
    "reconciliation": ("Data", ["ananya", "vikram"]),
    "dashboards": ("Data", ["vikram"]),
}

QUESTIONS = {   # one question per topic, so every answer matches its question
    "refunds": ["Partial refunds are showing twice in the merchant report. Is that expected?"],
    "settlement": ["Why do T+1 settlements skip this year's public holidays in staging?"],
    "idempotency": ["We get 409s on retry after the gateway upgrade. Anyone seen this?"],
    "webhooks": ["Webhook signature check fails only in the Singapore region. Ideas?"],
    "ledger": ["Ledger entries and the wallet balance disagree by a few paise. Where do I look?"],
    "capture": ["Delayed capture expires after 5 days for some cards. Can we extend it?"],
    "cart": ["Cart totals round differently on web and app. Which one is right?"],
    "latency": ["p95 on /checkout jumped after Tuesday's deploy. Where would you start?"],
    "upi-intent": ["UPI intent flow hangs on some Android 14 phones. Any known workaround?"],
    "deep-links": ["Deep links open the browser instead of the app on iOS 18."],
    "chargebacks": ["What evidence do we need to auto-contest a chargeback under 2,000 rupees?"],
    "fraud-rules": ["Can a fraud rule be tested in shadow mode first?"],
    "reconciliation": ["Recon job flags 300 mismatches every Monday. Is that a real problem?"],
    "dashboards": ["Which dashboard shows authorisation rate by bank?"],
}

ANSWERS = {
    "refunds": "They're two ledger rows for one refund: the reversal and the fee adjustment. Filter on entry_type='refund' and group by refund_id. I've added the query to the runbook.",
    "settlement": "The cutoff is in settlement_calendar, not in code. Staging still has the 2025 holiday list, so I've raised a PR to load the 2026 one.",
    "idempotency": "The gateway now hashes the request body into the key. Generate the key once per refund attempt and reuse it on retry; don't rebuild it from the payload.",
    "webhooks": "Singapore runs behind a proxy that rewrites the body encoding. Verify the signature on the raw bytes before parsing. There's a helper in payments-common.",
    "ledger": "Rounding happens in the FX step. The source of truth is ledger_entries; wallet_balance is a cache that's rebuilt nightly. Compare against ledger_entries.",
    "capture": "Network rules allow 7 days for most cards. Set capture_window per BIN range, not globally. The config lives in capture_policies.",
    "cart": "Web is right. The app rounds each line item; it should round only the total. The fix is in CartTotals.kt.",
    "latency": "Check the new N+1 query on order_items. The deploy dropped a prefetch. A trace from Tuesday shows it.",
    "upi-intent": "Android 14 kills the activity while it waits. Use the result API and poll status for 30 seconds when you come back with no result.",
    "deep-links": "The apple-app-site-association file is cached with the old paths. Bump it and wait for the CDN to refresh.",
    "chargebacks": "Below 2,000 rupees, the order record plus delivery proof is enough. The template is in disputes/auto_contest.yaml.",
    "fraud-rules": "Yes. Set mode: shadow in the rule file and it logs decisions without blocking.",
    "reconciliation": "Most of those are weekend settlements landing Monday. Match on settlement_date, not txn_date, and the count drops to about 5.",
    "dashboards": "It's 'Auth by issuer' in the Payments workspace. Filter by acquirer to split it.",
}

PR_TITLES = {
    "refunds": "Fix duplicate partial refund rows in merchant report",
    "settlement": "Load 2026 holiday calendar for settlement cutoffs",
    "idempotency": "Reuse idempotency key across refund retries",
    "webhooks": "Verify webhook signatures on raw body",
    "ledger": "Read balances from ledger_entries in wallet API",
    "capture": "Per-BIN capture windows",
    "cart": "Round cart totals once on mobile",
    "latency": "Restore order_items prefetch on checkout",
    "upi-intent": "Handle UPI intent return on Android 14",
    "deep-links": "Refresh apple-app-site-association paths",
    "chargebacks": "Auto-contest low-value chargebacks",
    "fraud-rules": "Ship velocity rule in shadow mode",
    "reconciliation": "Match recon on settlement_date",
    "dashboards": "Add issuer split to auth dashboard",
}


def _ts(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M")


def _rand_time(rng: random.Random, late: bool = False) -> datetime:
    span = (END - START).days
    while True:
        day = START + timedelta(days=rng.randrange(span))
        if day.weekday() < 5:
            break
    hour = rng.choice([21, 22, 23]) if late else rng.randint(9, 18)
    return day.replace(hour=hour, minute=rng.randrange(60))


def build() -> dict:
    rng = RNG
    messages, prs, work_items, incidents, docs = [], [], [], [], []
    mid, pid, wid = [1000], [2200], [4400]

    def msg(ts, channel, author, text, reply_to=None, topic=None):
        mid[0] += 1
        m = {"id": f"T-{mid[0]}", "ts": _ts(ts), "channel": channel, "author": author,
             "text": text, "reply_to": reply_to, "topic": topic}
        messages.append(m)
        return m

    def pr(author, title, merged, topic, created=None, work_item=None, reviews=None):
        pid[0] += 1
        p = {"id": f"!{pid[0]}", "title": title, "author": author, "topic": topic,
             "created": _ts(created or merged - timedelta(hours=3)), "merged": _ts(merged),
             "work_item": work_item, "reviews": reviews or []}
        prs.append(p)
        return p

    def wi(assignee, title, closed, topic, feature=None):
        wid[0] += 1
        w = {"id": f"WI-{wid[0]}", "title": title, "assignee": assignee, "topic": topic,
             "closed": _ts(closed), "feature": feature}
        work_items.append(w)
        return w

    def channel_for(topic):
        return f"#{TOPICS[topic][0].lower()}-help"

    def help_thread(helper, asker, topic, when, outcome_after_h=None, rohit_feature=False):
        q = msg(when, channel_for(topic), asker, rng.choice(QUESTIONS[topic]), topic=topic)
        a_ts = when + timedelta(minutes=rng.randint(4, 35))
        msg(a_ts, q["channel"], helper, ANSWERS[topic], reply_to=q["id"], topic=topic)
        if rng.random() < 0.5:
            msg(a_ts + timedelta(minutes=rng.randint(1, 20)), q["channel"], asker,
                rng.choice(["thanks!", "That was it, thank you", "Perfect, thanks"]),
                reply_to=q["id"], topic=topic)
        if outcome_after_h is not None:
            done = a_ts + timedelta(hours=outcome_after_h)
            item = wi(asker, PR_TITLES[topic], done, topic,
                      feature="Refund retry" if rohit_feature else None)
            pr(asker, PR_TITLES[topic], done, topic, created=a_ts + timedelta(minutes=40),
               work_item=item["id"])
        return q

    # --- Hero stories -----------------------------------------------------
    d = datetime(2026, 9, 14, 10, 2)
    q = msg(d, "#payments-help", "rohit",
            "Refund retries are failing with 409 after the gateway upgrade. Any idea why?",
            topic="idempotency")
    msg(d + timedelta(minutes=10), "#payments-help", "ananya", ANSWERS["idempotency"],
        reply_to=q["id"], topic="idempotency")
    msg(d + timedelta(minutes=13), "#payments-help", "rohit", "That was it, thank you",
        reply_to=q["id"], topic="idempotency")
    item = wi("rohit", "Refund retry: reuse idempotency key", d + timedelta(hours=2, minutes=4),
              "idempotency", feature="Refund retry")
    pr("rohit", "Fix refund retry idempotency", d + timedelta(hours=2, minutes=4), "idempotency",
       created=d + timedelta(minutes=50), work_item=item["id"],
       reviews=[{"by": "ananya", "ts": _ts(d + timedelta(hours=1, minutes=40)),
                 "comment": "Looks right. Add a test for the second retry too.", "caught": False}])

    # Rohit's other "Refund retry" tickets; two more moved after Ananya's help
    for topic, when in (("refunds", datetime(2026, 9, 22, 15, 10)),
                        ("webhooks", datetime(2026, 10, 6, 11, 25))):
        help_thread("ananya", "rohit", topic, when, outcome_after_h=rng.randint(3, 20),
                    rohit_feature=True)
    for i in range(12):
        wi("rohit", f"Refund retry: part {i + 2}", _rand_time(rng), "refunds", feature="Refund retry")

    # Double-charge bug caught in review
    d = datetime(2026, 10, 21, 16, 30)
    pr("karthik", "Parallel capture for split payments", d + timedelta(days=2), "capture",
       created=d, reviews=[{"by": "ananya", "ts": _ts(d + timedelta(hours=2)),
                            "comment": "This retries capture without checking the earlier status. "
                                       "Customers paying with a split tender would be charged twice.",
                            "caught": True}])

    # Diwali sale incident at 2 am
    incidents.append({
        "id": "INC-339", "title": "Checkout p95 latency at 9s during the Diwali sale",
        "service": "payments-api", "severity": "Sev 1",
        "opened": "2026-11-08T01:58", "resolved": "2026-11-08T02:51",
        "acknowledged_by": "karthik", "resolved_by": "ananya",
        "fix": "Added a composite index on ledger_entries(merchant_id, created_at); p95 back to 380 ms.",
    })
    incidents.append({
        "id": "INC-312", "title": "Webhook delivery delays for one acquirer",
        "service": "webhooks", "severity": "Sev 3",
        "opened": "2026-10-02T14:10", "resolved": "2026-10-02T15:05",
        "acknowledged_by": "rohit", "resolved_by": "karthik",
        "fix": "Raised consumer concurrency from 4 to 12.",
    })

    # Onboarding guide used by every new joiner
    joiners = [(p[0], p[3]) for p in PEOPLE if p[3]]
    views = []
    for who, joined in joiners:
        jd = datetime.fromisoformat(joined)
        views.append({"by": who, "ts": _ts(jd + timedelta(days=rng.randint(0, 3), hours=11))})
    docs.append({"id": "DOC-77", "title": "Payments service: your first week",
                 "author": "ananya", "created": "2026-07-20T18:40", "views": views})
    docs.append({"id": "DOC-81", "title": "Checkout on-call runbook", "author": "meera",
                 "created": "2026-08-11T12:00",
                 "views": [{"by": "dev", "ts": "2026-09-09T10:00"}]})

    # A help moment that led nowhere: the Linker must drop it
    q = msg(datetime(2026, 8, 26, 17, 5), "#mobile-help", "farah", QUESTIONS["deep-links"][0],
            topic="deep-links")
    msg(datetime(2026, 8, 26, 17, 30), "#mobile-help", "ananya",
        "Not my area, but it might be the association file. Worth checking with Neha.",
        reply_to=q["id"], topic="deep-links")

    # --- Bulk signals -------------------------------------------------------
    ananya_topics = [t for t, (_, ex) in TOPICS.items() if "ananya" in ex]
    others = [p[0] for p in PEOPLE if p[0] not in ("ananya", MANAGER)]
    for _ in range(54):
        asker = rng.choice(others)
        topic = rng.choice(ananya_topics)
        late = rng.random() < 0.3
        outcome = rng.randint(1, 40) if rng.random() < 0.78 else None
        help_thread("ananya", asker, topic, _rand_time(rng, late), outcome_after_h=outcome)

    helpers = {"karthik": 16, "meera": 9, "sana": 7, "vikram": 6, "neha": 4, "rohit": 3,
               "zoya": 2, "omar": 1, "pooja": 1}
    for helper, n in helpers.items():
        topics = [t for t, (_, ex) in TOPICS.items() if helper in ex] or \
                 [t for t, (team, _) in TOPICS.items() if team == TEAM_OF[helper]]
        for _ in range(n):
            asker = rng.choice([o for o in others if o != helper])
            outcome = rng.randint(1, 40) if rng.random() < 0.7 else None
            help_thread(helper, asker, rng.choice(topics), _rand_time(rng), outcome_after_h=outcome)

    # Chatter the Spotter must ignore
    for text in ("Anyone up for chai at 4?", "Reminder: town hall moved to Thursday",
                 "Happy Diwali, everyone!"):
        msg(_rand_time(rng), "#payments-general", rng.choice(others + ["ananya"]), text)

    # Pull requests that Ananya and others review
    authors = [o for o in others if o not in ("rohit",)]
    for i in range(137):
        author = rng.choice(authors)
        topic = rng.choice(list(TOPICS))
        merged = _rand_time(rng)
        reviews = [{"by": "ananya", "ts": _ts(merged - timedelta(hours=rng.randint(1, 20))),
                    "comment": rng.choice(["Nice. One nit inline.", "Please add a test for the timeout path.",
                                           "Move this constant to config.", "LGTM"]),
                    "caught": False}]
        if rng.random() < 0.4:
            reviews.append({"by": rng.choice(["karthik", "meera", "rohit"]),
                            "ts": _ts(merged - timedelta(hours=1)), "comment": "LGTM", "caught": False})
        pr(author, f"{PR_TITLES[topic]} ({i % 9 + 1})", merged, topic, reviews=reviews)
    for i in range(60):
        author = rng.choice(authors)
        topic = rng.choice(list(TOPICS))
        pr(author, f"{PR_TITLES[topic]} [{i}]", _rand_time(rng), topic,
           reviews=[{"by": rng.choice(["karthik", "meera", "rohit", "sana"]),
                     "ts": _ts(_rand_time(rng)), "comment": "LGTM", "caught": False}])

    # Ananya's own closed work items: the only thing the review tool sees
    for title, day in (("Settlement cutoff config", "2026-07-28"), ("Ledger export v2", "2026-09-02"),
                       ("Payout batching", "2026-10-15"), ("Refund report filters", "2026-11-24")):
        wi("ananya", title, datetime.fromisoformat(day + "T17:00"), "ledger")

    messages.sort(key=lambda m: m["ts"])
    return {
        "meta": {"org": "Payments Platform (synthetic)", "period": "H2 2026",
                 "start": _ts(START), "end": _ts(END), "manager": MANAGER,
                 "note": "All people and events are synthetic, generated for the demo."},
        "people": [{"id": p[0], "name": p[1], "team": p[2], "joined": p[3]} for p in PEOPLE],
        "messages": messages, "pull_requests": prs, "work_items": work_items,
        "incidents": incidents, "docs": docs,
        "review_on_file": {"person": "ananya", "closed_items": 4, "rating": "Meets expectations",
                           "manager_note": "Things were smooth this half. Would like to see more visible impact."},
    }


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "data" / "seed.json"
    out.write_text(json.dumps(build(), indent=1))
    d = json.loads(out.read_text())
    print(f"wrote {out}: {len(d['messages'])} messages, {len(d['pull_requests'])} PRs, "
          f"{len(d['work_items'])} work items")


if __name__ == "__main__":
    main()
