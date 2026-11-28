"""Synthetic networks where several scams share cash-out accounts.

Each scam has its own first-tier mule accounts, which its victims pay into, its own
second-tier account and its own crypto-exchange account. With probability share_prob a
transfer out of a first-tier account goes instead to a small pool of cash-out accounts
that every scam in the network may use, the way one cash-out crew can work for several
groups; the pool pays on to one shared exchange account. Everything here is synthetic,
and share_prob is the assumption the results depend on most, so it is varied.

The question this answers needs the graph: which frozen accounts can victims of more
than one scam reach, and what would separate per-scam case files promise from them?
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median, quantiles

import relate

from .allocate import one_incident_at_a_time, settled_one_account_at_a_time
from .build import case_statements
from .case import Account, Case, Event, Victim, check_case
from .generate import _part
from .queries import reaches, spread_reach, spread_units, units


@dataclass(frozen=True)
class NetShape:
    scams: int = 6
    victims_per_scam: int = 8
    first_tier_per_scam: int = 2
    shared_pool: int = 3  # cash-out accounts any scam may use
    share_prob: float = 0.3  # chance a first-tier transfer goes to the shared pool
    loss_min: int = 1_000_000
    loss_max: int = 50_000_000
    move_prob: float = 0.55
    withdraw_prob: float = 0.06
    minutes: int = 240


def generate_network(seed: int, shape: NetShape = NetShape(), start: str = "2026-11-02T09:00:00+09:00") -> Case:
    rnd = random.Random(seed)
    t0 = datetime.fromisoformat(start)
    scams = range(1, shape.scams + 1)
    first = {s: [f"S{s}-M{i}" for i in range(shape.first_tier_per_scam)] for s in scams}
    second_tier = {s: f"S{s}-N" for s in scams}
    own_cx = {s: f"S{s}-CX" for s in scams}
    pool = [f"P-{i}" for i in range(shape.shared_pool)]
    pool_cx = "P-CX"
    accounts_order = [a for s in scams for a in first[s]] + [second_tier[s] for s in scams] + pool + [own_cx[s] for s in scams] + [pool_cx]
    kind = {a: "bank" for a in accounts_order} | {own_cx[s]: "crypto_exchange" for s in scams} | {pool_cx: "crypto_exchange"}
    scam_of = {a: s for s in scams for a in first[s]}
    next_of = {second_tier[s]: [own_cx[s]] for s in scams} | {a: [pool_cx] for a in pool}

    payments: list[tuple[int, str, str, int]] = []
    incident: dict[str, str] = {}
    for s in first:
        for i in range(shape.victims_per_scam):
            v = f"V{s}-{i:02d}"
            incident[v] = str(s)
            amount = rnd.randrange(shape.loss_min, shape.loss_max + 1, 10_000)
            payments.append((rnd.randrange(shape.minutes - 10), v, rnd.choice(first[s]), amount))
    payments.sort()

    balance = {a: 0 for a in accounts_order}
    events: list[Event] = []
    cashouts = 0
    pay_i = 0
    for minute in range(shape.minutes):
        at = t0 + timedelta(minutes=minute)
        while pay_i < len(payments) and payments[pay_i][0] == minute:
            _, v, acc, amount = payments[pay_i]
            events.append(Event(len(events), at, "SENT", v, acc, amount))
            balance[acc] += amount
            pay_i += 1
        second = 1
        for acc in rnd.sample(accounts_order, len(accounts_order)):
            if balance[acc] <= 0:
                continue
            when = at + timedelta(seconds=second)
            if rnd.random() < shape.withdraw_prob / 4:
                amount = _part(rnd, balance[acc])
                cashouts += 1
                events.append(Event(len(events), when, "WITHDREW", acc, f"OUT-{cashouts:04d}", amount))
                balance[acc] -= amount
                second += 1
            elif (acc in scam_of or acc in next_of) and rnd.random() < shape.move_prob / 4:
                if acc in scam_of:
                    s = scam_of[acc]
                    dst = rnd.choice(pool) if rnd.random() < shape.share_prob else second_tier[s]
                else:
                    dst = rnd.choice(next_of[acc])
                amount = _part(rnd, balance[acc])
                events.append(Event(len(events), when, "MOVED", acc, dst, amount))
                balance[acc] -= amount
                balance[dst] += amount
                second += 1

    frozen_at = t0 + timedelta(minutes=shape.minutes)
    losses: dict[str, int] = {}
    for e in events:
        if e.kind == "SENT":
            losses[e.src] = losses.get(e.src, 0) + e.amount
    case = Case(
        name=f"network-{seed}",
        victims={v: Victim(v, loss, incident[v]) for v, loss in sorted(losses.items())},
        accounts={a: Account(a, kind[a], frozen_at, balance[a]) for a in accounts_order},
        events=events,
    )
    check_case(case)
    return case


def network_figures(case: Case) -> dict:
    """Frozen money in accounts reachable from more than one scam, and what separate
    per-scam case files would promise beyond what those accounts hold."""
    db = relate.connect(":memory:")
    for s in case_statements(case):
        db.execute(s)
    spread_reach(db)
    spread_units(db)
    found = units(db)
    reached = {a: sorted(reaches(db, a)) for a in case.accounts}
    db.close()
    frozen = sum(a.frozen_balance for a in case.accounts.values())
    shared_money = 0
    for a, vs in reached.items():
        if len({case.victims[v].incident for v in vs}) > 1:
            shared_money += case.accounts[a].frozen_balance
    promised = one_incident_at_a_time(case, reached)
    over = 0
    for a, acc in case.accounts.items():
        total = sum(p.get(a, 0) for p in promised.values())
        over += max(0, total - acc.frozen_balance)
    return {
        "frozen": frozen,
        "share_in_accounts_reached_by_several_scams": shared_money / frozen if frozen else 0.0,
        "promised_beyond_frozen": over / frozen if frozen else 0.0,
        "settlement_units": len(found),
        "most_scams_in_one_unit": max((len(u["scams"]) for u in found), default=0),
        "paid_beyond_loss_if_settled_one_account_at_a_time": settled_one_account_at_a_time(case, reached) / frozen if frozen else 0.0,
    }


def measure_networks(seeds: range, shape: NetShape = NetShape()) -> dict:
    rows = []
    for seed in seeds:
        case = generate_network(seed, shape)
        f = network_figures(case)
        if f["frozen"]:
            rows.append(f)

    def summary(key: str) -> dict:
        xs = sorted(r[key] for r in rows)
        q = quantiles(xs, n=10)
        return {"median": median(xs), "p10": q[0], "p90": q[-1], "min": xs[0], "max": xs[-1]}

    keys = ("share_in_accounts_reached_by_several_scams", "promised_beyond_frozen", "settlement_units",
            "most_scams_in_one_unit", "paid_beyond_loss_if_settled_one_account_at_a_time")
    return {
        "synthetic": True,
        "shape": asdict(shape),
        "networks": len(rows),
        "seeds": [seeds.start, seeds.stop],
        **{k: summary(k) for k in keys},
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Measure synthetic networks where scams share cash-out accounts.")
    p.add_argument("--networks", type=int, default=100)
    p.add_argument("--out", type=Path, default=Path("results/network.json"))
    args = p.parse_args(argv)
    runs = {}
    settings = {
        "share_prob 0.1": NetShape(share_prob=0.1),
        "share_prob 0.3": NetShape(share_prob=0.3),
        "share_prob 0.5": NetShape(share_prob=0.5),
        "share_prob 0.3, nothing withdrawn before the freeze": NetShape(share_prob=0.3, withdraw_prob=0.0),
    }
    for name, shape in settings.items():
        out = measure_networks(range(args.networks), shape)
        runs[name] = out
        for key in ("share_in_accounts_reached_by_several_scams", "promised_beyond_frozen", "paid_beyond_loss_if_settled_one_account_at_a_time"):
            s = out[key]
            print(f"{name:52} {key:50} median {s['median']:.1%}")
        print(f"{name:52} settlement units median {out['settlement_units']['median']}, most scams in one unit median {out['most_scams_in_one_unit']['median']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    print(f"{args.networks} synthetic networks per setting -> {args.out}")


if __name__ == "__main__":
    main()
