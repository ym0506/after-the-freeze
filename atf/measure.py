"""How much frozen money does a ratio rule send to victims whose money is not there?

For each synthetic case, a won is counted when a ratio rule pays it to a victim who has
no money in that account once the money is traced. The traced reference is the rolling
share, and the first-in-first-out figure is reported next to it.

The same run also records, for these cases:
- the average share of victims with a time-ordered route into a frozen account, and
- how many account-victim pairs were reconciled for each traced rule, and how many
  did not match (sent in + carried in - carried out = share).

`--sensitivity` repeats the main comparison under other generator settings.

All cases are synthetic (see generate.py). The figures describe these cases, not real
ones.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean, median, quantiles

import relate

from .allocate import allocate_all, check_result, paid_without_traced_money, reconcile
from .build import case_statements
from .generate import Shape, generate
from .queries import reaches, spread_reach


def _summary(xs: list[float]) -> dict:
    xs = sorted(xs)
    q = quantiles(xs, n=10)
    return {"median": median(xs), "p10": q[0], "p90": q[-1], "min": xs[0], "max": xs[-1]}


def measure(seeds: range, shape: Shape) -> dict:
    rows = []
    route_shares: list[float] = []
    pairs = {"traced_fifo": 0, "traced_rolling": 0}
    mismatches = {"traced_fifo": 0, "traced_rolling": 0}
    for seed in seeds:
        case = generate(seed, shape)
        frozen = sum(a.frozen_balance for a in case.accounts.values())
        if frozen == 0:
            continue
        db = relate.connect(":memory:")
        for s in case_statements(case):
            db.execute(s)
        spread_reach(db)
        reached = {a: sorted(reaches(db, a)) for a in case.accounts}
        db.close()
        r = allocate_all(case, reached)
        for rule in r:
            check_result(case, r[rule])
        for a, acc in case.accounts.items():
            if acc.frozen_balance:
                route_shares.append(len(reached[a]) / len(case.victims))
        for rule in pairs:
            pairs[rule] += len(case.accounts) * len(case.victims)
            mismatches[rule] += len(reconcile(case, r[rule]))
        row = {"seed": seed}
        for rule in ("case_ratio", "linked_ratio"):
            for ref in ("traced_rolling", "traced_fifo"):
                row[f"{rule}_vs_{ref}"] = paid_without_traced_money(case, r[rule], r[ref]) / frozen
        rows.append(row)
    keys = [k for k in rows[0] if "_vs_" in k]
    return {
        "synthetic": True,
        "shape": asdict(shape),
        "cases": len(rows),
        "seeds": [seeds.start, seeds.stop],
        "share_paid_without_traced_money": {k: _summary([row[k] for row in rows]) for k in keys},
        "mean_share_of_victims_with_a_route_into_a_frozen_account": mean(route_shares),
        "frozen_accounts": len(route_shares),
        "reconciliation": {rule: {"account_victim_pairs": pairs[rule], "mismatches": mismatches[rule]} for rule in pairs},
    }


SENSITIVITY = {
    "default": {},
    "money moved on less often (move_prob 0.2)": {"move_prob": 0.2},
    "freeze comes later (minutes 600)": {"minutes": 600},
    "10 victims per case": {"victims": 10},
    "60 victims per case": {"victims": 60},
}


def sensitivity(cases: int) -> dict:
    out = {}
    for name, change in SENSITIVITY.items():
        m = measure(range(cases), replace(Shape(), **change))
        out[name] = {"shape_change": change, **m["share_paid_without_traced_money"]["case_ratio_vs_traced_rolling"]}
    return {"synthetic": True, "cases_per_setting": cases, "metric": "case_ratio vs traced_rolling", "settings": out}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cases", type=int, default=100)
    p.add_argument("--out", type=Path, default=Path("results/headline.json"))
    p.add_argument("--sensitivity", action="store_true", help="also write results/sensitivity.json (30 cases per setting)")
    args = p.parse_args(argv)
    out = measure(range(args.cases), Shape())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for k, s in out["share_paid_without_traced_money"].items():
        print(f"{k:34} median {s['median']:.1%}  (p10 {s['p10']:.1%}, p90 {s['p90']:.1%})")
    print(f"victims with a route into a frozen account: {out['mean_share_of_victims_with_a_route_into_a_frozen_account']:.1%} "
          f"(mean over {out['frozen_accounts']} frozen accounts)")
    for rule, rec in out["reconciliation"].items():
        print(f"reconciliation {rule}: {rec['mismatches']} mismatches in {rec['account_victim_pairs']:,} account-victim pairs")
    print(f"{out['cases']} synthetic cases -> {args.out}")
    if args.sensitivity:
        sens = sensitivity(30)
        path = args.out.parent / "sensitivity.json"
        path.write_text(json.dumps(sens, indent=2) + "\n", encoding="utf-8")
        for name, s in sens["settings"].items():
            print(f"  {name:45} median {s['median']:.1%}")
        print(f"30 cases per setting -> {path}")


if __name__ == "__main__":
    main()
