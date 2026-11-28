"""Write a case and its splits into a Relate store (.rl single file) and a Cypher script.

The browser build of Relate runs in memory and cannot open a .rl file, so the page
loads the same graph from the script. Both are written from the same statement list,
so they hold the same graph.

Order of work: write the case graph, let Cypher spread REACHES (which victims' money
can be in which account, and since when), split the frozen balances under every rule,
then write the splits back into the graph as CLAIMS and CARRIED relationships.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from .allocate import RULES, Result, allocate_all, check_result, one_incident_at_a_time
from .case import Case, load_case
from .queries import REACH_SEED, REACH_STEP, UNIT_SEED, UNIT_STEP, reaches, spread_reach, spread_units

RULE_TEXT = {
    "case_ratio": ("Case-wide ratio", "Every victim in the case shares every frozen account, by loss."),
    "linked_ratio": ("Linked ratio", "Victims with a time-ordered path into the account share it, by loss."),
    "traced_fifo": ("Traced, first in first out", "Replay the money; payouts take the oldest money first."),
    "traced_rolling": ("Traced, rolling share", "Replay the money; payouts take from everyone in proportion."),
}


def _q(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


INDEXES = [
    "CREATE INDEX victim_id IF NOT EXISTS FOR (n:Victim) ON (n.id)",
    "CREATE INDEX account_id IF NOT EXISTS FOR (n:Account) ON (n.id)",
    "CREATE INDEX cashout_id IF NOT EXISTS FOR (n:Cashout) ON (n.id)",
]


def case_statements(case: Case) -> list[str]:
    out: list[str] = list(INDEXES)
    for v in case.victims.values():
        out.append(f"CREATE (:Victim {{id: {_q(v.id)}, loss: {v.loss}, incident: {_q(v.incident)}}})")
    for a in case.accounts.values():
        out.append(
            f"CREATE (a:Account {{id: {_q(a.id)}, kind: {_q(a.kind)}, opening_balance: {a.opening_balance}}})"
            f"-[:FROZEN]->(:Freeze {{at: datetime({_q(a.frozen_at.isoformat())}), balance: {a.frozen_balance}}})"
        )
    for c in case.cashouts:
        out.append(f"CREATE (:Cashout {{id: {_q(c)}}})")
    labels = {"SENT": ("Victim", "Account"), "MOVED": ("Account", "Account"), "WITHDREW": ("Account", "Cashout")}
    # ord is the position in replay order (time, then input order); case.events is sorted that way.
    for ord_, e in enumerate(case.events):
        src_label, dst_label = labels[e.kind]
        out.append(
            f"MATCH (s:{src_label} {{id: {_q(e.src)}}}), (d:{dst_label} {{id: {_q(e.dst)}}}) "
            f"CREATE (s)-[:{e.kind} {{seq: {e.seq}, ord: {ord_}, at: datetime({_q(e.at.isoformat())}), amount: {e.amount}}}]->(d)"
        )
    return out


def result_statements(case: Case, results: dict[str, Result]) -> list[str]:
    at = {e.seq: e.at for e in case.events}
    ords = {e.seq: i for i, e in enumerate(case.events)}
    dst_label = {e.seq: ("Cashout" if e.kind == "WITHDREW" else "Account") for e in case.events}
    out: list[str] = []
    for rule in RULES:
        name, text = RULE_TEXT[rule]
        out.append(f"CREATE (:Rule {{id: {_q(rule)}, name: {_q(name)}, summary: {_q(text)}}})")
    for rule in RULES:
        r = results[rule]
        for acc, shares in r.shares.items():
            for victim, won in shares.items():
                out.append(
                    f"MATCH (v:Victim {{id: {_q(victim)}}}), (a:Account {{id: {_q(acc)}}}) "
                    f"CREATE (v)-[:CLAIMS {{rule: {_q(rule)}, amount: {won}}}]->(a)"
                )
        for acc, won in r.unallocated.items():
            if won:
                out.append(
                    f"MATCH (a:Account {{id: {_q(acc)}}})-[:FROZEN]->(f:Freeze) "
                    f"CREATE (a)-[:LEFT_OVER {{rule: {_q(rule)}, amount: {won}}}]->(f)"
                )
        for c in r.carried:
            out.append(
                f"MATCH (s:Account {{id: {_q(c.src)}}}), (d:{dst_label[c.seq]} {{id: {_q(c.dst)}}}) "
                f"CREATE (s)-[:CARRIED {{rule: {_q(rule)}, victim: {_q(c.victim)}, seq: {c.seq}, ord: {ords[c.seq]}, "
                f"at: datetime({_q(at[c.seq].isoformat())}), amount: {c.amount}}}]->(d)"
            )
    return out


def _fresh(path: Path) -> None:
    if path.exists():
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def build(case: Case, store: Path | None, script: Path | None = None) -> dict[str, Result]:
    """store=None builds in memory (used by the randomized tests)."""
    import relate

    if store is not None:
        _fresh(store)
    base = case_statements(case)
    db = relate.connect(str(store) if store is not None else ":memory:")
    for s in base:
        db.execute(s)
    steps = spread_reach(db)
    unit_steps = spread_units(db)
    reached = {a: sorted(reaches(db, a)) for a in case.accounts}
    results = allocate_all(case, reached)
    for r in results.values():
        check_result(case, r)
    extra = result_statements(case, results)
    if len({v.incident for v in case.victims.values()}) > 1:
        # Record what separate per-incident files would promise from each account.
        for inc, promised in one_incident_at_a_time(case, reached).items():
            for acc, won in promised.items():
                extra.append(
                    f"MATCH (a:Account {{id: {_q(acc)}}})-[:FROZEN]->(f:Freeze) "
                    f"CREATE (a)-[:PROMISED {{incident: {_q(inc)}, amount: {won}}}]->(f)"
                )
    for s in extra:
        db.execute(s)
    db.close()
    if script is not None:
        # The browser recomputes REACHES with the same Cypher, running the step as many
        # times as the build needed (the last run changes nothing).
        reach = [REACH_SEED.strip()] + [REACH_STEP.strip()] * steps + [UNIT_SEED.strip()] + [UNIT_STEP.strip()] * unit_steps
        script.write_text(";\n".join(base + reach + extra) + ";\n", encoding="utf-8")
    return results


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Build a case into a Relate store and a Cypher script.")
    p.add_argument("case_dir", type=Path)
    p.add_argument("--store", type=Path, help="default: <case_dir>.rl")
    p.add_argument("--script", type=Path, help="default: <case_dir>/case.cypher")
    args = p.parse_args(argv)
    case = load_case(args.case_dir)
    store = args.store or args.case_dir.with_suffix(".rl")
    script = args.script or args.case_dir / "case.cypher"
    results = build(case, store, script)
    print(f"{case.name}: {len(case.victims)} victims, {len(case.accounts)} accounts, "
          f"{len(case.events)} events -> {store}, {script}")
    for rule in RULES:
        r = results[rule]
        totals = ", ".join(f"{v} {r.victim_total(v):,}" for v in sorted(case.victims))
        print(f"  {rule:15} {totals}")


if __name__ == "__main__":
    main()
