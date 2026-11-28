CREATE INDEX victim_id IF NOT EXISTS FOR (n:Victim) ON (n.id);
CREATE INDEX account_id IF NOT EXISTS FOR (n:Account) ON (n.id);
CREATE INDEX cashout_id IF NOT EXISTS FOR (n:Cashout) ON (n.id);
CREATE (:Victim {id: 'A', loss: 30000000, incident: '1'});
CREATE (:Victim {id: 'B', loss: 10000000, incident: '1'});
CREATE (:Victim {id: 'C', loss: 5000000, incident: '1'});
CREATE (:Victim {id: 'D', loss: 8000000, incident: '1'});
CREATE (:Victim {id: 'E', loss: 7000000, incident: '1'});
CREATE (a:Account {id: 'X', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 15000000});
CREATE (a:Account {id: 'Y', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T10:28:00+09:00'), balance: 38000000});
CREATE (:Cashout {id: 'ATM-1'});
MATCH (s:Victim {id: 'E'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 0, ord: 0, at: datetime('2026-11-02T09:00:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:WITHDREW {seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Victim {id: 'A'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 2, ord: 2, at: datetime('2026-11-02T10:00:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'C'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 3, ord: 3, at: datetime('2026-11-02T10:05:00+09:00'), amount: 5000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:MOVED {seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'B'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 5, ord: 5, at: datetime('2026-11-02T10:20:00+09:00'), amount: 10000000}]->(d);
MATCH (s:Victim {id: 'D'}), (d:Account {id: 'Y'}) CREATE (s)-[:SENT {seq: 6, ord: 6, at: datetime('2026-11-02T10:25:00+09:00'), amount: 8000000}]->(d);
MATCH (v:Victim)-[s:SENT]->(a:Account)-[:FROZEN]->(f:Freeze)
WHERE s.at <= f.at
WITH v, a, min(s.ord) AS o
MATCH (v)-[first:SENT {ord: o}]->(a)
MERGE (v)-[r:REACHES]->(a)
SET r.since = first.at, r.since_ord = o;
MATCH (v:Victim)-[r:REACHES]->(:Account)-[m:MOVED]->(b:Account)-[:FROZEN]->(f:Freeze)
WHERE m.ord > r.since_ord AND m.at <= f.at
WITH v, b, min(m.ord) AS o
OPTIONAL MATCH (v)-[old:REACHES]->(b)
WITH v, b, o, old WHERE old IS NULL OR o < old.since_ord
MATCH ()-[arrive:MOVED {ord: o}]->(b)
MERGE (v)-[r2:REACHES]->(b)
SET r2.since = arrive.at, r2.since_ord = o
RETURN count(*) AS changed;
MATCH (v:Victim)-[r:REACHES]->(:Account)-[m:MOVED]->(b:Account)-[:FROZEN]->(f:Freeze)
WHERE m.ord > r.since_ord AND m.at <= f.at
WITH v, b, min(m.ord) AS o
OPTIONAL MATCH (v)-[old:REACHES]->(b)
WITH v, b, o, old WHERE old IS NULL OR o < old.since_ord
MATCH ()-[arrive:MOVED {ord: o}]->(b)
MERGE (v)-[r2:REACHES]->(b)
SET r2.since = arrive.at, r2.since_ord = o
RETURN count(*) AS changed;
MATCH (a:Account)-[:FROZEN]->(f:Freeze)
WHERE f.balance > 0
SET a.unit = a.id;
MATCH (a:Account)<-[:REACHES]-(:Victim)-[:REACHES]->(b:Account)
WHERE a.unit IS NOT NULL AND b.unit IS NOT NULL AND b.unit < a.unit
WITH a, min(b.unit) AS u
SET a.unit = u
RETURN count(*) AS changed;
MATCH (a:Account)<-[:REACHES]-(:Victim)-[:REACHES]->(b:Account)
WHERE a.unit IS NOT NULL AND b.unit IS NOT NULL AND b.unit < a.unit
WITH a, min(b.unit) AS u
SET a.unit = u
RETURN count(*) AS changed;
CREATE (:Rule {id: 'case_ratio', name: 'Case-wide ratio', summary: 'Every victim in the case shares every frozen account, by loss.'});
CREATE (:Rule {id: 'linked_ratio', name: 'Linked ratio', summary: 'Victims with a time-ordered path into the account share it, by loss.'});
CREATE (:Rule {id: 'traced_fifo', name: 'Traced, first in first out', summary: 'Replay the money; payouts take the oldest money first.'});
CREATE (:Rule {id: 'traced_rolling', name: 'Traced, rolling share', summary: 'Replay the money; payouts take from everyone in proportion.'});
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 19000000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 6333333}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 3166667}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 5066667}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 4433333}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 7500000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2500000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1250000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1750000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 22800000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 3800000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 6080000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 5320000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 7200000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 4920000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1200000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1680000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 30000000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 8000000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 5000000}]->(a);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 25714286}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4285714}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 8000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4285714}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 714286}]->(a);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 25714286}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 4285714}]->(d);
