# Ask the case from an agent

Relate ships its own MCP server. This repo uses it as is, read-only, over stdio: no network listener, no token, and no write tool.

```bash
relate serve --mcp stdio --database cases/story.rl --read-only
```

`.mcp.json` at the repo root registers that command for MCP hosts that read project config (Claude Code does). The server lists two tools, `get_schema` and `read_cypher`. `write_cypher` is not listed in read-only mode.

## Questions and the Cypher that answers them

`tests/test_mcp.py` sends these calls through the server over stdio, the way a host does, and checks the rows that come back. It needs the `relate` CLI; set `RELATE_BIN` if it is not on `PATH`. Whether a particular model picks these exact calls is not tested.

`REACHES` means a time-ordered route exists from the victim's payment to the account. A route is needed for the victim's money to be there, but it does not prove it is. The traced shares (`CLAIMS` under `traced_fifo` or `traced_rolling`) say whether it is.

**Why does B get nothing from Y?**

```cypher
MATCH (:Victim {id: 'B'})-[r:REACHES]->(a:Account) RETURN a.id, r.since
// X, 2026-11-02T10:20:00+09:00
MATCH (:Account {id: 'X'})-[m:MOVED]->(:Account {id: 'Y'}) RETURN m.at, m.amount
// 2026-11-02T10:10:00+09:00, 30000000
```

B's money was in X from 10:20. The only transfer from X to Y left at 10:10, so B has no route into Y.

**Where did E's money go?**

```cypher
MATCH (s:Account)-[c:CARRIED {rule: 'traced_fifo', victim: 'E'}]->(o:Cashout)
RETURN s.id, o.id, c.at, c.amount
// X, ATM-1, 2026-11-02T09:20:00+09:00, 7000000
```

E has a route into Y and Z, but all of E's money was cashed out of X at 09:20.

**Who is paid from Z, and is their money there?**

```cypher
MATCH (v:Victim)-[c:CLAIMS]->(z:Account {id: 'Z'})
OPTIONAL MATCH (v)-[r:REACHES]->(z)
OPTIONAL MATCH (v)-[t:CLAIMS {rule: 'traced_rolling'}]->(z)
RETURN c.rule, v.id, c.amount, r IS NOT NULL AS route_exists, coalesce(t.amount, 0) AS traced_money
ORDER BY c.rule, v.id
```

The case-wide ratio pays B, who has no route into Z. The case-wide and linked ratios both pay E, who has a route but no traced money in Z.

**Which accounts do two scams share?** (in `cases/variants/second-scam-uses-y.rl`)

```cypher
MATCH (v:Victim)-[:REACHES]->(a:Account)-[:FROZEN]->(f:Freeze)
WHERE f.balance > 0
WITH a, f, collect(DISTINCT v.incident) AS incidents
WHERE size(incidents) > 1
OPTIONAL MATCH (a)-[p:PROMISED]->(f)
RETURN a.id, incidents, f.balance, coalesce(sum(p.amount), 0) AS promised_one_incident_at_a_time
// Y, ["1", "2"], 33000000, 48000000
// Z, ["1", "2"], 12000000, 12000000
```
