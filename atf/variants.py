"""What-if versions of the example case: each changes one fact.

Every variant is a complete case of its own. Frozen balances are recomputed by
replaying the edited events, so each variant passes the same load-time checks as the
example. The build writes each one as a .rl store and a Cypher script, and the
browser page switches between them.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from .build import build
from .case import Case, check_case, load_case
from .generate import write_case

STORY = Path("cases/story")
OUT = Path("cases/variants")


def _at(hhmm: str) -> datetime:
    return datetime.fromisoformat(f"2026-11-02T{hhmm}:00+09:00")


def _rebalance(case: Case, name: str) -> Case:
    """Recompute frozen balances from the events; drop accounts left with nothing."""
    balance = {a.id: a.opening_balance for a in case.accounts.values()}
    for e in sorted(case.events, key=lambda e: (e.at, e.seq)):
        if e.kind != "SENT":
            balance[e.src] -= e.amount
        if e.kind in ("SENT", "MOVED"):
            balance[e.dst] += e.amount
    used = {e.src for e in case.events} | {e.dst for e in case.events}
    accounts = {
        a.id: replace(a, frozen_balance=balance[a.id])
        for a in case.accounts.values()
        if balance[a.id] or a.id in used
    }
    events = sorted(case.events, key=lambda e: (e.at, e.seq))
    out = Case(name, case.victims, accounts, events)
    check_case(out)
    return out


def b_paid_earlier(story: Case) -> Case:
    events = [replace(e, at=_at("10:05")) if (e.kind == "SENT" and e.src == "B") else e for e in story.events]
    return _rebalance(replace(story, events=events), "b-paid-earlier")


def x_not_emptied(story: Case) -> Case:
    events = [e for e in story.events if not (e.kind == "WITHDREW" and e.src == "X")]
    return _rebalance(replace(story, events=events), "x-not-emptied")


def y_frozen_earlier(story: Case) -> Case:
    cut = _at("10:28")
    # Y is frozen before it can send money on to Z, so Z never receives anything.
    events = [e for e in story.events if not (e.src in ("Y", "Z") and e.at > cut)]
    accounts = dict(story.accounts)
    accounts["Y"] = replace(accounts["Y"], frozen_at=cut)
    del accounts["Z"]
    return _rebalance(replace(story, accounts=accounts, events=events), "y-frozen-earlier")


def y_holder_money(story: Case) -> Case:
    accounts = dict(story.accounts)
    accounts["Y"] = replace(accounts["Y"], opening_balance=2_000_000)
    return _rebalance(replace(story, accounts=accounts), "y-holder-money")


def second_scam_uses_y(story: Case) -> Case:
    """A different scam (victims F and G, incident 2) uses mule W, which pays into Y."""
    from .case import Account, Event, Victim

    victims = dict(story.victims)
    victims["F"] = Victim("F", 12_000_000, "2")
    victims["G"] = Victim("G", 6_000_000, "2")
    accounts = dict(story.accounts)
    accounts["W"] = Account("W", "bank", story.accounts["X"].frozen_at, 0)
    n = len(story.events)
    events = list(story.events) + [
        Event(n, _at("10:12"), "SENT", "F", "W", 12_000_000),
        Event(n + 1, _at("10:16"), "SENT", "G", "W", 6_000_000),
        Event(n + 2, _at("10:22"), "MOVED", "W", "Y", 15_000_000),
    ]
    return _rebalance(Case(story.name, victims, accounts, events), "second-scam-uses-y")


VARIANTS = [
    ("story", "The example", "Five victims, three frozen accounts.", None),
    ("b-paid-earlier", "B pays at 10:05", "B pays X at 10:05 instead of 10:20, before X sends money on to Y at 10:10.", b_paid_earlier),
    ("x-not-emptied", "X is not emptied", "Nobody cashes out of X at 09:20, so E's money is still in X when it sends money on.", x_not_emptied),
    ("y-frozen-earlier", "Y frozen at 10:28", "Y is frozen at 10:28, before it can send money on to Z. X is still frozen at 11:00.", y_frozen_earlier),
    ("y-holder-money", "Y held its own ₩2M", "Y's holder already had ₩2M of their own in Y before the scam. That money is not any victim's.", y_holder_money),
    ("second-scam-uses-y", "A second scam uses Y", "F and G lose ₩18M to a different scam. Its mule account W pays ₩15M into Y at 10:22.", second_scam_uses_y),
]


def main() -> None:
    story = load_case(STORY)
    index = []
    for vid, title, text, make in VARIANTS:
        if make is None:
            index.append({"id": vid, "title": title, "text": text, "script": "../cases/story/case.cypher"})
            continue
        case = make(story)
        folder = OUT / vid
        write_case(case, folder, shape=None, seed=None)
        build(load_case(folder), OUT / f"{vid}.rl", folder / "case.cypher")
        index.append({"id": vid, "title": title, "text": text, "script": f"../cases/variants/{vid}/case.cypher"})
        print(f"{vid}: frozen {sum(a.frozen_balance for a in case.accounts.values()):,} in {', '.join(case.accounts)}")
    index.append({
        "id": "large",
        "title": "40 victims",
        "text": "A generated case with 40 victims, 18 accounts and 431 transfers. Of seeds 1 to 12, seed 5 was kept because its figure (20.9%) is the closest to the 100-case median.",
        "script": "../cases/large/case.cypher",
        "compare": False,
    })
    index.append({
        "id": "network",
        "title": "Six scams",
        "text": "A generated network: six scams of eight victims each, with 15% of first-tier transfers going to a shared cash-out pool. Seed 14 is the lowest seed with at least three settlement units, one spanning more than one scam.",
        "script": "../cases/network/case.cypher",
        "compare": False,
    })
    (OUT / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
