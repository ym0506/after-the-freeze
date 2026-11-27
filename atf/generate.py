"""Synthetic mule-chain cases.

Real transaction data is private, so every case here is made up. The shape follows
the pattern the statute describes (Art. 2(4)): victims pay first-tier accounts, money
is moved on through further tiers, some of it ends in crypto-exchange accounts, and
some is withdrawn before the freeze. The sizes and probabilities are assumptions and
are written into each generated case so they can be questioned.

Rough calibration: the withdrawal rate is set so that about a third of the losses is
still frozen. The only public anchor at hand is a refund rate (the author's earlier
project cites the Financial Supervisory Service for 2023: 65.2bn of 196.5bn won lost,
33.2%, refunded; not re-checked against the original release). A refund rate is not the
same quantity as the share still frozen, so this is a loose target, not a fit. With the
default shape, seeds 0-19 give a frozen share from 13% to 63% (mean 31%).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .case import Account, Case, Event, Victim, check_case


@dataclass(frozen=True)
class Shape:
    victims: int = 30
    tiers: int = 3  # bank tiers before the crypto tier
    per_tier: int = 4
    crypto_accounts: int = 2
    loss_min: int = 1_000_000
    loss_max: int = 50_000_000
    payments_max: int = 3  # a victim may pay in up to this many times
    move_prob: float = 0.55  # chance an account with money moves some on at each step
    withdraw_prob: float = 0.06  # tuned so about a third of the losses is still there at the freeze (see shape note)
    minutes: int = 240  # length of the day before the freeze
    opening_prob: float = 0.0  # chance an account already holds the holder's own money
    opening_max: int = 5_000_000


def generate(seed: int, shape: Shape = Shape(), start: str = "2026-11-02T09:00:00+09:00") -> Case:
    rnd = random.Random(seed)
    t0 = datetime.fromisoformat(start)
    tiers = [[f"T{t}-{i}" for i in range(shape.per_tier)] for t in range(shape.tiers)]
    crypto = [f"CX-{i}" for i in range(shape.crypto_accounts)]
    accounts_order = [a for tier in tiers for a in tier] + crypto
    kind = {a: "bank" for tier in tiers for a in tier} | {a: "crypto_exchange" for a in crypto}

    # Victim payments, spread over the day.
    payments: list[tuple[int, str, str, int]] = []
    for i in range(shape.victims):
        v = f"V{i:03d}"
        n = rnd.randint(1, shape.payments_max)
        for _ in range(n):
            minute = rnd.randrange(shape.minutes - 10)
            amount = rnd.randrange(shape.loss_min // n, shape.loss_max // n + 1, 10_000)
            payments.append((minute, v, rnd.choice(tiers[0]), amount))
    payments.sort()

    # Draw nothing when opening balances are off, so older seeds give the same cases.
    opening = {a: 0 for a in accounts_order}
    if shape.opening_prob > 0:
        for a in accounts_order:
            if rnd.random() < shape.opening_prob:
                opening[a] = rnd.randrange(10_000, shape.opening_max + 1, 10_000)
    balance = dict(opening)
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
        # Accounts act in a random order; each event gets its own second so times stay strictly ordered.
        second = 1
        for acc in rnd.sample(accounts_order, len(accounts_order)):
            if balance[acc] <= 0:
                continue
            tier = next((i for i, t in enumerate(tiers) if acc in t), None)
            when = at + timedelta(seconds=second)
            if rnd.random() < shape.withdraw_prob / 4:
                amount = _part(rnd, balance[acc])
                cashouts += 1
                events.append(Event(len(events), when, "WITHDREW", acc, f"OUT-{cashouts:04d}", amount))
                balance[acc] -= amount
                second += 1
            elif tier is not None and rnd.random() < shape.move_prob / 4:
                nxt = tiers[tier + 1] if tier + 1 < len(tiers) else crypto
                if not nxt:
                    continue
                dst = rnd.choice(nxt)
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
        name=f"synthetic-{seed}",
        victims={v: Victim(v, loss) for v, loss in sorted(losses.items())},
        accounts={a: Account(a, kind[a], frozen_at, balance[a], opening[a]) for a in accounts_order},
        events=events,
    )
    check_case(case)
    return case


def _part(rnd: random.Random, have: int) -> int:
    """Move all of it, or a round share of it."""
    if have < 20_000 or rnd.random() < 0.3:
        return have
    share = rnd.choice((0.3, 0.5, 0.7, 0.9))
    return max(10_000, int(have * share) // 10_000 * 10_000)


def write_case(case: Case, folder: Path, shape: Shape | None, seed: int | None) -> None:
    """Write a case as CSV. shape.json is written only for generated cases."""
    folder.mkdir(parents=True, exist_ok=True)
    incidents = any(v.incident != "1" for v in case.victims.values())
    openings = any(a.opening_balance for a in case.accounts.values())
    with (folder / "victims.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "loss"] + (["incident"] if incidents else []))
        for v in case.victims.values():
            w.writerow([v.id, v.loss] + ([v.incident] if incidents else []))
    with (folder / "accounts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "kind", "frozen_at", "frozen_balance"] + (["opening_balance"] if openings else []))
        for a in case.accounts.values():
            w.writerow([a.id, a.kind, a.frozen_at.isoformat(), a.frozen_balance] + ([a.opening_balance] if openings else []))
    with (folder / "events.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["at", "kind", "src", "dst", "amount"])
        for e in case.events:
            w.writerow([e.at.isoformat(), e.kind, e.src, e.dst, e.amount])
    if shape is not None:
        (folder / "shape.json").write_text(
            json.dumps({"seed": seed, "synthetic": True, **asdict(shape)}, indent=2) + "\n", encoding="utf-8"
        )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Write a synthetic case as CSV.")
    p.add_argument("folder", type=Path)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--victims", type=int, default=Shape.victims)
    p.add_argument("--tiers", type=int, default=Shape.tiers)
    p.add_argument("--per-tier", type=int, default=Shape.per_tier)
    p.add_argument("--crypto", type=int, default=Shape.crypto_accounts)
    args = p.parse_args(argv)
    shape = Shape(victims=args.victims, tiers=args.tiers, per_tier=args.per_tier, crypto_accounts=args.crypto)
    case = generate(args.seed, shape)
    write_case(case, args.folder, shape, args.seed)
    print(f"{args.folder}: {len(case.victims)} victims, {len(case.accounts)} accounts, {len(case.events)} events")


if __name__ == "__main__":
    main()
