"""Cypher the project runs against the Relate graph.

Whose money could have reached a frozen account? A route counts only if every hop
happened after the money arrived at the account it leaves from, and before that
account was frozen. "After" means later in the replay order: every transfer carries
`ord`, its position when events are sorted by time and then by input order, so two
events with the same timestamp are ordered the same way here as in the replay. This is a necessary condition, not a sufficient one: money can
arrive, drain to zero, and the account can refill with other money. The traced rules
handle that case.

Two ways to ask it:

REACH_SEED + REACH_STEP spread the earliest time each victim's money can be in each
account, one hop per run, and store it as (:Victim)-[:REACHES {since}]->(:Account).
Keeping only the earliest time is enough: if money could leave at some time, it could
also leave at any later time. The build repeats REACH_STEP until nothing changes.

REACHED_BY lists the actual routes. It is used to explain one account, not to
compute reach for the whole case, because the number of routes grows quickly.
"""

REACH_SEED = """
MATCH (v:Victim)-[s:SENT]->(a:Account)-[:FROZEN]->(f:Freeze)
WHERE s.at <= f.at
WITH v, a, min(s.ord) AS o
MATCH (v)-[first:SENT {ord: o}]->(a)
MERGE (v)-[r:REACHES]->(a)
SET r.since = first.at, r.since_ord = o
"""

REACH_STEP = """
MATCH (v:Victim)-[r:REACHES]->(:Account)-[m:MOVED]->(b:Account)-[:FROZEN]->(f:Freeze)
WHERE m.ord > r.since_ord AND m.at <= f.at
WITH v, b, min(m.ord) AS o
OPTIONAL MATCH (v)-[old:REACHES]->(b)
WITH v, b, o, old WHERE old IS NULL OR o < old.since_ord
MATCH ()-[arrive:MOVED {ord: o}]->(b)
MERGE (v)-[r2:REACHES]->(b)
SET r2.since = arrive.at, r2.since_ord = o
RETURN count(*) AS changed
"""

REACHES = """
MATCH (v:Victim)-[r:REACHES]->(:Account {id: $account})
RETURN v.id AS victim, r.since AS since
ORDER BY victim
"""

REACHED_BY = """
MATCH (acc:Account {id: $account})-[:FROZEN]->(f:Freeze)
MATCH p = (v:Victim)-[s:SENT]->(:Account)-[m:MOVED*0..6]->(acc)
WHERE s.at <= f.at
  AND all(i IN range(0, size(m) - 1)
          WHERE (CASE WHEN i = 0 THEN s.ord ELSE m[i - 1].ord END) < m[i].ord
            AND m[i].at <= f.at)
RETURN v.id AS victim, [n IN nodes(p) | n.id] AS path, s.at AS sent_at
ORDER BY victim, size(path)
"""

# One victim's share of one account under one rule.
SHARE = """
MATCH (v:Victim {id: $victim})-[c:CLAIMS {rule: $rule}]->(a:Account {id: $account})
RETURN c.amount AS amount
"""

# The route one victim's money took into an account under a traced rule.
MONEY_PATH = """
MATCH p = (v:Victim {id: $victim})-[s:SENT]->(:Account)-[c:CARRIED*0..8]->(a:Account {id: $account})
WHERE all(x IN c WHERE x.victim = $victim AND x.rule = $rule)
  AND all(i IN range(0, size(c) - 1)
          WHERE (CASE WHEN i = 0 THEN s.ord ELSE c[i - 1].ord END) < c[i].ord)
RETURN [n IN nodes(p) | n.id] AS path, s.amount AS sent, [x IN c | x.amount] AS carried
ORDER BY size(path)
"""

# Where a victim's money left the traceable system under a traced rule.
CASHED_OUT = """
MATCH (src:Account)-[c:CARRIED {rule: $rule, victim: $victim}]->(out:Cashout)
RETURN src.id AS account, out.id AS cashout, c.at AS at, c.amount AS amount
ORDER BY at
"""

# Every victim's share of an account under every rule, side by side.
ACCOUNT_SPLIT = """
MATCH (v:Victim)-[c:CLAIMS]->(a:Account {id: $account})
RETURN v.id AS victim, c.rule AS rule, c.amount AS amount
ORDER BY victim, rule
"""


# Frozen accounts still holding money that victims of more than one incident can reach,
# and what separate per-incident case files would promise from them.
SHARED_ACCOUNTS = """
MATCH (v:Victim)-[:REACHES]->(a:Account)-[:FROZEN]->(f:Freeze)
WHERE f.balance > 0
WITH a, f, collect(DISTINCT v.incident) AS incidents
WHERE size(incidents) > 1
OPTIONAL MATCH (a)-[p:PROMISED]->(f)
RETURN a.id AS account, incidents, f.balance AS balance, coalesce(sum(p.amount), 0) AS promised_one_incident_at_a_time
ORDER BY account
"""


# Settlement units. Two frozen accounts that a victim can both reach are coupled under a
# ratio split: what the victim gets from one changes what they are still owed from the
# other, because nobody may be paid more than they lost. Accounts linked through shared
# victims, directly or through a chain, form one unit that has to be settled together.
# Each account starts as its own unit and repeatedly takes the smallest unit id among
# the accounts it shares a victim with, until nothing changes.
UNIT_SEED = """
MATCH (a:Account)-[:FROZEN]->(f:Freeze)
WHERE f.balance > 0
SET a.unit = a.id
"""

UNIT_STEP = """
MATCH (a:Account)<-[:REACHES]-(:Victim)-[:REACHES]->(b:Account)
WHERE a.unit IS NOT NULL AND b.unit IS NOT NULL AND b.unit < a.unit
WITH a, min(b.unit) AS u
SET a.unit = u
RETURN count(*) AS changed
"""

UNITS = """
MATCH (a:Account)-[:FROZEN]->(f:Freeze)
WHERE a.unit IS NOT NULL
WITH a.unit AS unit, collect(a.id) AS accounts, sum(f.balance) AS frozen
OPTIONAL MATCH (v:Victim)-[:REACHES]->(b:Account {unit: unit})
WITH unit, accounts, frozen, collect(DISTINCT v.id) AS victims, collect(DISTINCT v.incident) AS scams
RETURN unit, accounts, frozen, size(victims) AS victims, scams
ORDER BY frozen DESC
"""


def spread_units(db, max_steps: int = 64) -> int:
    """Run UNIT_SEED, then UNIT_STEP until nothing changes. Returns the number of steps run."""
    db.execute(UNIT_SEED)
    for step in range(1, max_steps + 1):
        changed = sum(r["changed"] for r in db.execute(UNIT_STEP))
        if not changed:
            return step
    raise RuntimeError("units did not settle")


def units(db) -> list[dict]:
    return [dict(r) for r in db.execute(UNITS)]


def spread_reach(db, max_steps: int = 64) -> int:
    """Run REACH_SEED, then REACH_STEP until nothing changes. Returns the number of steps run."""
    db.execute(REACH_SEED)
    for step in range(1, max_steps + 1):
        changed = sum(r["changed"] for r in db.execute(REACH_STEP))
        if not changed:
            return step
    raise RuntimeError("reach did not settle; is there a cycle with equal timestamps?")


def reaches(db, account: str) -> list[str]:
    """Victims whose money can be in the account, from the stored REACHES relationships."""
    return [r["victim"] for r in db.execute(REACHES, {"account": account})]


def reached_by(db, account: str) -> dict[str, list[list[str]]]:
    """victim id -> every time-respecting path from that victim to the account."""
    out: dict[str, list[list[str]]] = {}
    for row in db.execute(REACHED_BY, {"account": account}):
        out.setdefault(row["victim"], []).append(list(row["path"]))
    return out


def share(db, victim: str, account: str, rule: str) -> int:
    rows = list(db.execute(SHARE, {"victim": victim, "account": account, "rule": rule}))
    return sum(r["amount"] for r in rows)


def money_paths(db, victim: str, account: str, rule: str) -> list[dict]:
    return [dict(r) for r in db.execute(MONEY_PATH, {"victim": victim, "account": account, "rule": rule})]


def cashed_out(db, victim: str, rule: str) -> list[dict]:
    return [dict(r) for r in db.execute(CASHED_OUT, {"victim": victim, "rule": rule})]
