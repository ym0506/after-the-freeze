"""Load a case from CSV and check that the money adds up before anything is built."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

EVENT_KINDS = {"SENT", "MOVED", "WITHDREW"}


@dataclass(frozen=True)
class Victim:
    id: str
    loss: int


@dataclass(frozen=True)
class Account:
    id: str
    kind: str
    frozen_at: datetime
    frozen_balance: int


@dataclass(frozen=True)
class Event:
    seq: int
    at: datetime
    kind: str
    src: str
    dst: str
    amount: int


@dataclass(frozen=True)
class Case:
    name: str
    victims: dict[str, Victim]
    accounts: dict[str, Account]
    events: list[Event]

    @property
    def cashouts(self) -> list[str]:
        return sorted({e.dst for e in self.events if e.kind == "WITHDREW"})


class CaseError(ValueError):
    pass


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_case(folder: Path) -> Case:
    folder = Path(folder)
    victims = {r["id"]: Victim(r["id"], int(r["loss"])) for r in _rows(folder / "victims.csv")}
    accounts = {
        r["id"]: Account(
            r["id"],
            r["kind"],
            datetime.fromisoformat(r["frozen_at"]),
            int(r["frozen_balance"]),
        )
        for r in _rows(folder / "accounts.csv")
    }
    raw = _rows(folder / "events.csv")
    events = [
        Event(i, datetime.fromisoformat(r["at"]), r["kind"], r["src"], r["dst"], int(r["amount"]))
        for i, r in enumerate(raw)
    ]
    events.sort(key=lambda e: (e.at, e.seq))
    case = Case(folder.name, victims, accounts, events)
    check_case(case)
    return case


def check_case(case: Case) -> None:
    """Replay every event in time order. Balances may never go below zero,
    and each frozen account must hold exactly its frozen balance at freeze time."""
    balance = {a: 0 for a in case.accounts}
    for e in case.events:
        if e.kind not in EVENT_KINDS:
            raise CaseError(f"event {e.seq}: unknown kind {e.kind}")
        if e.amount <= 0:
            raise CaseError(f"event {e.seq}: amount must be positive")
        if e.kind == "SENT":
            if e.src not in case.victims or e.dst not in case.accounts:
                raise CaseError(f"event {e.seq}: SENT must go from a victim to an account")
        else:
            if e.src not in case.accounts:
                raise CaseError(f"event {e.seq}: {e.kind} must start at an account")
            if e.kind == "MOVED" and e.dst not in case.accounts:
                raise CaseError(f"event {e.seq}: MOVED must end at an account")
            balance[e.src] -= e.amount
            if balance[e.src] < 0:
                raise CaseError(f"event {e.seq}: account {e.src} would go below zero")
        if e.kind in ("SENT", "MOVED"):
            balance[e.dst] += e.amount
    for a in case.accounts.values():
        if any(e.at > a.frozen_at and a.id in (e.src, e.dst) for e in case.events):
            raise CaseError(f"account {a.id} has events after it was frozen")
        if balance[a.id] != a.frozen_balance:
            raise CaseError(
                f"account {a.id}: replayed balance {balance[a.id]} != frozen balance {a.frozen_balance}"
            )
    sent = {v: 0 for v in case.victims}
    for e in case.events:
        if e.kind == "SENT":
            sent[e.src] += e.amount
    for v in case.victims.values():
        if sent[v.id] != v.loss:
            raise CaseError(f"victim {v.id}: sent {sent[v.id]} but loss is {v.loss}")
