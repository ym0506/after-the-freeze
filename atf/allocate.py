"""Split each frozen balance among victims under four rules.

case_ratio      Every victim in the case shares every frozen account, by loss. A
                simple baseline: it is the weighting the author's earlier
                relational version used, and it ignores where the money went.
linked_ratio    Only victims with a time-ordered route into the account share it,
                by loss. The route comes from a Cypher query on the Relate graph.
traced_fifo     Replay the money; when an account pays out, the oldest money leaves
                first (the rule in Clayton's Case).
traced_rolling  Replay the money; every payout takes from everyone's money in the
                account in proportion to what is there at that moment (a rolling
                charge).

Both traced rules drop a victim's money once the account it sits in runs down to
zero, so money that drained away cannot come back from later deposits. That is what
the lowest-intermediate-balance idea asks for. Money that was in an account before any
victim paid in (the holder's own balance) is traced too, and whatever of it is still
there at the freeze is left over. The ratio rules split the whole frozen balance.

All shares are whole won. Rounding uses largest remainder; ties go to the victim
who paid in first, then by id. The ratio rules cap each victim at their loss across
all accounts, settling accounts in freeze order, then by id; the traced rules never
need the cap because they only move money the victim actually sent.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from fractions import Fraction

from .case import Case

RULES = ("case_ratio", "linked_ratio", "traced_fifo", "traced_rolling")


@dataclass
class Carried:
    """Part of one transfer that is one victim's money under a traced rule."""

    rule: str
    victim: str
    seq: int
    src: str
    dst: str
    amount: int  # whole won; the portions of one transfer add up to the transfer


@dataclass
class Result:
    rule: str
    shares: dict[str, dict[str, int]]  # account -> victim -> won
    unallocated: dict[str, int]  # account -> won no victim can claim
    carried: list[Carried] = field(default_factory=list)

    def victim_total(self, victim: str) -> int:
        return sum(s.get(victim, 0) for s in self.shares.values())


def first_paid(case: Case) -> dict[str, int]:
    """Position of each victim's first payment, used to break rounding ties."""
    order: dict[str, int] = {}
    for e in case.events:
        if e.kind == "SENT" and e.src not in order:
            order[e.src] = len(order)
    return order


def round_shares(exact: dict[str, Fraction], total: int, order: dict[str, int]) -> dict[str, int]:
    """Whole-won shares that add up to `total`, from exact shares that add up to `total`."""
    floors = {k: v.numerator // v.denominator for k, v in exact.items()}
    left = total - sum(floors.values())
    if left < 0 or left > len(exact):
        raise ValueError("exact shares do not add up to the total")
    rank = sorted(exact, key=lambda k: (-(exact[k] - floors[k]), order.get(k, 1 << 30), k))
    for k in rank[:left]:
        floors[k] += 1
    return floors


def _settle_order(case: Case) -> list[str]:
    return sorted(case.accounts, key=lambda a: (case.accounts[a].frozen_at, a))


def ratio_split(
    case: Case,
    rule: str,
    candidates: dict[str, list[str]],
) -> Result:
    """Statutory split (Art. 10(2)) of each account among `candidates[account]`, weighted by loss,
    with a running cap so nobody is paid more than they lost across all accounts."""
    order = first_paid(case)
    unpaid = {v: case.victims[v].loss for v in case.victims}
    shares: dict[str, dict[str, int]] = {}
    unallocated: dict[str, int] = {}
    for acc in _settle_order(case):
        balance = case.accounts[acc].frozen_balance
        active = [v for v in candidates.get(acc, []) if unpaid[v] > 0]
        fixed: dict[str, int] = {}
        remaining = balance
        while active:
            weight = sum(case.victims[v].loss for v in active)
            if weight <= remaining:
                # Art. 10(2)(2): the claims fit, so each gets what is still owed.
                for v in active:
                    fixed[v] = unpaid[v]
                    remaining -= unpaid[v]
                active = []
                break
            exact = {v: Fraction(remaining * case.victims[v].loss, weight) for v in active}
            over = [v for v in active if exact[v] > unpaid[v]]
            if not over:
                for v, won in round_shares(exact, remaining, order).items():
                    fixed[v] = won
                remaining = 0
                active = []
                break
            for v in over:
                fixed[v] = unpaid[v]
                remaining -= unpaid[v]
            active = [v for v in active if v not in over]
        for v, won in fixed.items():
            unpaid[v] -= won
        shares[acc] = {v: w for v, w in sorted(fixed.items()) if w > 0}
        unallocated[acc] = remaining
    return Result(rule, shares, unallocated)


def case_ratio(case: Case) -> Result:
    everyone = sorted(case.victims)
    return ratio_split(case, "case_ratio", {a: everyone for a in case.accounts})


def linked_ratio(case: Case, reached: dict[str, list[str]]) -> Result:
    return ratio_split(case, "linked_ratio", {a: sorted(reached.get(a, [])) for a in case.accounts})


def _take_fifo(pool: deque, amount: int) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    while amount:
        victim, have = pool[0]
        take = min(have, amount)
        out.append((victim, take))
        amount -= take
        if take == have:
            pool.popleft()
        else:
            pool[0] = (victim, have - take)
    return out


def traced(case: Case, mode: str) -> Result:
    """Replay every event in time order and keep, for each account, how many whole won of
    each victim's money it holds. A payout takes the oldest money first (fifo) or a share
    of everyone's money in proportion to what is there (rolling, rounded to whole won at
    each transfer by largest remainder). Because every won is moved, never re-rounded at
    the end, each account reconciles exactly: what a victim sent in, plus what was
    carried in, minus what was carried out, is their share at the freeze."""
    if mode not in ("fifo", "rolling"):
        raise ValueError(mode)
    rule = f"traced_{mode}"
    order = first_paid(case)
    fifo: dict[str, deque] = {a: deque() for a in case.accounts}
    roll: dict[str, dict[str, int]] = {a: {} for a in case.accounts}
    carried: list[Carried] = []
    # The holder's own money is in the account before any victim pays in. It is traced
    # like everyone else's, under the owner name holder:<account>, and is never a share.
    for a in case.accounts.values():
        if a.opening_balance:
            fifo[a.id].append((holder(a.id), a.opening_balance))
            roll[a.id][holder(a.id)] = a.opening_balance

    for e in case.events:
        if e.kind == "SENT":
            if mode == "fifo":
                fifo[e.dst].append((e.src, e.amount))
            else:
                roll[e.dst][e.src] = roll[e.dst].get(e.src, 0) + e.amount
            continue
        # MOVED or WITHDREW: money leaves e.src.
        if mode == "fifo":
            parts = _take_fifo(fifo[e.src], e.amount)
            portions: dict[str, int] = {}
            for v, won in parts:
                portions[v] = portions.get(v, 0) + won
            if e.kind == "MOVED":
                fifo[e.dst].extend(parts)
        else:
            pool = roll[e.src]
            held = sum(pool.values())
            exact = {v: Fraction(amt * e.amount, held) for v, amt in pool.items()}
            portions = round_shares(exact, e.amount, order)
            for v, won in portions.items():
                pool[v] -= won
                if pool[v] < 0:
                    raise AssertionError(f"{rule}: {e.src} paid out more of {v}'s money than it held")
                if not pool[v]:
                    del pool[v]
            if e.kind == "MOVED":
                for v, won in portions.items():
                    if won:
                        roll[e.dst][v] = roll[e.dst].get(v, 0) + won
        for v in sorted(portions, key=lambda x: (order.get(x, 1 << 30), x)):
            if portions[v]:
                carried.append(Carried(rule, v, e.seq, e.src, e.dst, portions[v]))

    shares: dict[str, dict[str, int]] = {}
    unallocated: dict[str, int] = {}
    for acc in _settle_order(case):
        balance = case.accounts[acc].frozen_balance
        held: dict[str, int] = {}
        if mode == "fifo":
            for v, won in fifo[acc]:
                held[v] = held.get(v, 0) + won
        else:
            held = dict(roll[acc])
        if sum(held.values()) != balance:
            raise AssertionError(f"{acc}: traced money {sum(held.values())} != frozen {balance}")
        shares[acc] = {v: w for v, w in sorted(held.items()) if w > 0 and v in case.victims}
        # Money traced to no victim (a holder's own balance) is left over, not shared out.
        unallocated[acc] = sum(w for v, w in held.items() if v not in case.victims)
    return Result(rule, shares, unallocated, carried)


def holder(account: str) -> str:
    return f"holder:{account}"


def one_incident_at_a_time(case: Case, reached: dict[str, list[str]]) -> dict[str, dict[str, int]]:
    """What each incident's own case file would promise if incidents were settled
    separately: for every account its victims reach, a case-wide ratio among that
    incident's victims only, against the account's whole frozen balance. When two
    incidents share an account, the promises can add up to more than the account holds.
    This is a diagnostic, not a rule: it is the error a per-incident view makes.
    Returns incident -> account -> promised won."""
    incidents = sorted({v.incident for v in case.victims.values()})
    out: dict[str, dict[str, int]] = {}
    for inc in incidents:
        mine = [v for v in sorted(case.victims) if case.victims[v].incident == inc]
        sub = Case(case.name, {v: case.victims[v] for v in mine}, case.accounts, case.events)
        touched = {a: mine for a in case.accounts if set(reached.get(a, [])) & set(mine)}
        r = ratio_split(sub, f"incident_{inc}", touched)
        out[inc] = {a: sum(s.values()) for a, s in r.shares.items() if s}
    return out


def settled_one_account_at_a_time(case: Case, reached: dict[str, list[str]]) -> int:
    """Won paid beyond victims' losses if every frozen account were split among the
    victims with a route into it (Art. 10(2), by loss) on its own, without looking at
    what the same victims get from other accounts. Accounts in one settlement unit
    share victims, so settling them separately can pay someone twice."""
    order = first_paid(case)
    paid = {v: 0 for v in case.victims}
    for acc in _settle_order(case):
        balance = case.accounts[acc].frozen_balance
        vs = [v for v in sorted(reached.get(acc, [])) if v in case.victims]
        if not vs or not balance:
            continue
        weight = sum(case.victims[v].loss for v in vs)
        if weight <= balance:
            for v in vs:
                paid[v] += case.victims[v].loss
        else:
            exact = {v: Fraction(balance * case.victims[v].loss, weight) for v in vs}
            for v, won in round_shares(exact, balance, order).items():
                paid[v] += won
    return sum(max(0, paid[v] - case.victims[v].loss) for v in case.victims)


def allocate_all(case: Case, reached: dict[str, list[str]]) -> dict[str, Result]:
    return {
        "case_ratio": case_ratio(case),
        "linked_ratio": linked_ratio(case, reached),
        "traced_fifo": traced(case, "fifo"),
        "traced_rolling": traced(case, "rolling"),
    }


def check_result(case: Case, r: Result) -> None:
    """Invariants every rule must keep. Raises AssertionError on the first broken one."""
    for acc, a in case.accounts.items():
        shares = r.shares.get(acc, {})
        assert all(isinstance(w, int) and w > 0 for w in shares.values()), (r.rule, acc, "share not a positive whole won")
        assert isinstance(r.unallocated.get(acc, 0), int), (r.rule, acc, "remainder not whole won")
        assert sum(shares.values()) + r.unallocated.get(acc, 0) == a.frozen_balance, (r.rule, acc, "does not add up")
    for v in case.victims.values():
        assert r.victim_total(v.id) <= v.loss, (r.rule, v.id, "paid more than lost")
    if r.rule.startswith("traced"):
        by_event: dict[int, int] = {}
        for c in r.carried:
            by_event[c.seq] = by_event.get(c.seq, 0) + c.amount
        for e in case.events:
            if e.kind != "SENT":
                assert by_event.get(e.seq, 0) == e.amount, (r.rule, e.seq, "portions do not add up")
        bad = reconcile(case, r)
        assert not bad, (r.rule, "account does not reconcile", bad[:3])


def reconcile(case: Case, r: Result) -> list[tuple[str, str, int, int]]:
    """For a traced rule: per account and victim, money sent in + carried in - carried out
    must equal the victim's share at the freeze. Returns the (account, victim, expected,
    share) rows that do not match."""
    flow: dict[tuple[str, str], int] = {}
    for a in case.accounts.values():
        if a.opening_balance:
            flow[(a.id, holder(a.id))] = a.opening_balance
    for e in case.events:
        if e.kind == "SENT":
            flow[(e.dst, e.src)] = flow.get((e.dst, e.src), 0) + e.amount
    for c in r.carried:
        flow[(c.src, c.victim)] = flow.get((c.src, c.victim), 0) - c.amount
        if c.dst in case.accounts:
            flow[(c.dst, c.victim)] = flow.get((c.dst, c.victim), 0) + c.amount
    bad = []
    left: dict[str, int] = {}
    for (acc, v), expected in sorted(flow.items()):
        if v not in case.victims:
            if acc in case.accounts:
                left[acc] = left.get(acc, 0) + expected
            continue
        got = r.shares.get(acc, {}).get(v, 0)
        if expected != got:
            bad.append((acc, v, expected, got))
    for acc in case.accounts:
        if left.get(acc, 0) != r.unallocated.get(acc, 0):
            bad.append((acc, "(not a victim)", left.get(acc, 0), r.unallocated.get(acc, 0)))
    return bad


def paid_without_traced_money(case: Case, r: Result, reference: Result) -> int:
    """Won that `r` pays to a victim who has no money in that account under the traced
    rule `reference`."""
    total = 0
    for acc, s in r.shares.items():
        ref = reference.shares.get(acc, {})
        total += sum(w for v, w in s.items() if v not in ref)
    return total
