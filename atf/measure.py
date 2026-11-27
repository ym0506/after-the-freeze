"""How much frozen money does a ratio rule send to victims whose money is not there?

For each synthetic case, a won is counted when a ratio rule pays it to a
victim who has no money in that account once the money is traced. The traced
reference is the rolling share: it spreads every payout over everyone present, so it
leaves money with more victims than first-in-first-out does. That makes it the
cautious reference; the first-in-first-out figure is reported next to it.

All cases are synthetic (see generate.py). The figure describes these cases, not
real ones.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from statistics import median, quantiles

from .allocate import paid_without_traced_money
from .build import build
from .generate import Shape, generate


def measure(seeds: range, shape: Shape) -> dict:
    rows = []
    for seed in seeds:
        case = generate(seed, shape)
        frozen = sum(a.frozen_balance for a in case.accounts.values())
        if frozen == 0:
            continue
        r = build(case, None)
        row = {"seed": seed, "victims": len(case.victims), "frozen": frozen}
        for rule in ("case_ratio", "linked_ratio"):
            for ref in ("traced_rolling", "traced_fifo"):
                row[f"{rule}_vs_{ref}"] = paid_without_traced_money(case, r[rule], r[ref]) / frozen
        rows.append(row)

    def summary(key: str) -> dict:
        xs = sorted(row[key] for row in rows)
        q = quantiles(xs, n=10)
        return {"median": median(xs), "p10": q[0], "p90": q[-1], "min": xs[0], "max": xs[-1]}

    keys = [k for k in rows[0] if "_vs_" in k]
    return {
        "synthetic": True,
        "shape": asdict(shape),
        "cases": len(rows),
        "seeds": [seeds.start, seeds.stop],
        "share_paid_without_traced_money": {k: summary(k) for k in keys},
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cases", type=int, default=100)
    p.add_argument("--out", type=Path, default=Path("results/headline.json"))
    args = p.parse_args(argv)
    out = measure(range(args.cases), Shape())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for k, s in out["share_paid_without_traced_money"].items():
        print(f"{k:34} median {s['median']:.1%}  (p10 {s['p10']:.1%}, p90 {s['p90']:.1%})")
    print(f"{out['cases']} synthetic cases -> {args.out}")


if __name__ == "__main__":
    main()
