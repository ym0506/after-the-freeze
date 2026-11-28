CREATE INDEX victim_id IF NOT EXISTS FOR (n:Victim) ON (n.id);
CREATE INDEX account_id IF NOT EXISTS FOR (n:Account) ON (n.id);
CREATE INDEX cashout_id IF NOT EXISTS FOR (n:Cashout) ON (n.id);
CREATE (:Victim {id: 'A', loss: 30000000, incident: '1'});
CREATE (:Victim {id: 'B', loss: 10000000, incident: '1'});
CREATE (:Victim {id: 'C', loss: 5000000, incident: '1'});
CREATE (:Victim {id: 'D', loss: 8000000, incident: '1'});
CREATE (:Victim {id: 'E', loss: 7000000, incident: '1'});
CREATE (a:Account {id: 'X', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 15000000});
CREATE (a:Account {id: 'Y', kind: 'bank', opening_balance: 2000000})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 20000000});
CREATE (a:Account {id: 'Z', kind: 'crypto_exchange', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 12000000});
CREATE (:Cashout {id: 'ATM-1'});
CREATE (:Cashout {id: 'WALLET-1'});
MATCH (s:Victim {id: 'E'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 0, ord: 0, at: datetime('2026-11-02T09:00:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:WITHDREW {seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Victim {id: 'A'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 2, ord: 2, at: datetime('2026-11-02T10:00:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'C'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 3, ord: 3, at: datetime('2026-11-02T10:05:00+09:00'), amount: 5000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:MOVED {seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'B'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 5, ord: 5, at: datetime('2026-11-02T10:20:00+09:00'), amount: 10000000}]->(d);
MATCH (s:Victim {id: 'D'}), (d:Account {id: 'Y'}) CREATE (s)-[:SENT {seq: 6, ord: 6, at: datetime('2026-11-02T10:25:00+09:00'), amount: 8000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:MOVED {seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 20000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:WITHDREW {seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 8000000}]->(d);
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
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 7500000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2500000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1250000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1750000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 3333333}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1666667}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2666667}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2333333}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 6000000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1000000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1600000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1400000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 8653846}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2884615}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1442308}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2019231}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 12000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 3200000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2800000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 7200000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1200000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1920000}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1680000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 5000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 12000000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 8000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 12000000}]->(a);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 18000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'holder:Y', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 2000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 6000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'holder:Y', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 2000000}]->(d);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4285714}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 714286}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 12857143}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 2142857}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 7714286}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 1285714}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 2400000}]->(a);
MATCH (a:Account {id: 'Y'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:LEFT_OVER {rule: 'traced_rolling', amount: 1000000}]->(f);
MATCH (a:Account {id: 'Z'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:LEFT_OVER {rule: 'traced_rolling', amount: 600000}]->(f);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 25714286}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 4285714}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 12857143}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 2142857}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'D', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 4000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'holder:Y', seq: 7, ord: 7, at: datetime('2026-11-02T10:30:00+09:00'), amount: 1000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 5142857}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 857143}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'D', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 1600000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'holder:Y', seq: 8, ord: 8, at: datetime('2026-11-02T10:40:00+09:00'), amount: 400000}]->(d);
