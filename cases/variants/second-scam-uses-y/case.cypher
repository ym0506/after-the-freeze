CREATE INDEX victim_id IF NOT EXISTS FOR (n:Victim) ON (n.id);
CREATE INDEX account_id IF NOT EXISTS FOR (n:Account) ON (n.id);
CREATE INDEX cashout_id IF NOT EXISTS FOR (n:Cashout) ON (n.id);
CREATE (:Victim {id: 'A', loss: 30000000, incident: '1'});
CREATE (:Victim {id: 'B', loss: 10000000, incident: '1'});
CREATE (:Victim {id: 'C', loss: 5000000, incident: '1'});
CREATE (:Victim {id: 'D', loss: 8000000, incident: '1'});
CREATE (:Victim {id: 'E', loss: 7000000, incident: '1'});
CREATE (:Victim {id: 'F', loss: 12000000, incident: '2'});
CREATE (:Victim {id: 'G', loss: 6000000, incident: '2'});
CREATE (a:Account {id: 'X', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 15000000});
CREATE (a:Account {id: 'Y', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 33000000});
CREATE (a:Account {id: 'Z', kind: 'crypto_exchange', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 12000000});
CREATE (a:Account {id: 'W', kind: 'bank', opening_balance: 0})-[:FROZEN]->(:Freeze {at: datetime('2026-11-02T11:00:00+09:00'), balance: 3000000});
CREATE (:Cashout {id: 'ATM-1'});
CREATE (:Cashout {id: 'WALLET-1'});
MATCH (s:Victim {id: 'E'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 0, ord: 0, at: datetime('2026-11-02T09:00:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:WITHDREW {seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Victim {id: 'A'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 2, ord: 2, at: datetime('2026-11-02T10:00:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'C'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 3, ord: 3, at: datetime('2026-11-02T10:05:00+09:00'), amount: 5000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:MOVED {seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Victim {id: 'F'}), (d:Account {id: 'W'}) CREATE (s)-[:SENT {seq: 5, ord: 5, at: datetime('2026-11-02T10:12:00+09:00'), amount: 12000000}]->(d);
MATCH (s:Victim {id: 'G'}), (d:Account {id: 'W'}) CREATE (s)-[:SENT {seq: 6, ord: 6, at: datetime('2026-11-02T10:16:00+09:00'), amount: 6000000}]->(d);
MATCH (s:Victim {id: 'B'}), (d:Account {id: 'X'}) CREATE (s)-[:SENT {seq: 7, ord: 7, at: datetime('2026-11-02T10:20:00+09:00'), amount: 10000000}]->(d);
MATCH (s:Account {id: 'W'}), (d:Account {id: 'Y'}) CREATE (s)-[:MOVED {seq: 8, ord: 8, at: datetime('2026-11-02T10:22:00+09:00'), amount: 15000000}]->(d);
MATCH (s:Victim {id: 'D'}), (d:Account {id: 'Y'}) CREATE (s)-[:SENT {seq: 9, ord: 9, at: datetime('2026-11-02T10:25:00+09:00'), amount: 8000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:MOVED {seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 20000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:WITHDREW {seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 8000000}]->(d);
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
MATCH (a:Account)<-[:REACHES]-(:Victim)-[:REACHES]->(b:Account)
WHERE a.unit IS NOT NULL AND b.unit IS NOT NULL AND b.unit < a.unit
WITH a, min(b.unit) AS u
SET a.unit = u
RETURN count(*) AS changed;
CREATE (:Rule {id: 'case_ratio', name: 'Case-wide ratio', summary: 'Every victim in the case shares every frozen account, by loss.'});
CREATE (:Rule {id: 'linked_ratio', name: 'Linked ratio', summary: 'Victims with a time-ordered path into the account share it, by loss.'});
CREATE (:Rule {id: 'traced_fifo', name: 'Traced, first in first out', summary: 'Replay the money; payouts take the oldest money first.'});
CREATE (:Rule {id: 'traced_rolling', name: 'Traced, rolling share', summary: 'Replay the money; payouts take from everyone in proportion.'});
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1153846}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 384615}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 192308}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 307692}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 269231}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 461539}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 230769}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 5769231}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1923077}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 961538}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1538462}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1346154}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2307692}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1153846}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 12692308}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 4230769}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2115385}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 3384615}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2961538}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 5076923}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 2538462}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 4615385}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1538461}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 769231}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1230769}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1076923}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 1846154}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'case_ratio', amount: 923077}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 8653846}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2884615}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1442308}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2019231}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 14558823}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2426471}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 3882353}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 3397059}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 5823529}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2911765}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 5294118}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 882353}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1411765}]->(a);
MATCH (v:Victim {id: 'E'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1235294}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 2117647}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'linked_ratio', amount: 1058823}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 3000000}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 5000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 8000000}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 12000000}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 3000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_fifo', amount: 12000000}]->(a);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 30000000}]->(d);
MATCH (s:Account {id: 'W'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'F', seq: 8, ord: 8, at: datetime('2026-11-02T10:22:00+09:00'), amount: 12000000}]->(d);
MATCH (s:Account {id: 'W'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'G', seq: 8, ord: 8, at: datetime('2026-11-02T10:22:00+09:00'), amount: 3000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 20000000}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_fifo', victim: 'A', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 8000000}]->(d);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 2000000}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'W'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 1000000}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4285714}]->(a);
MATCH (v:Victim {id: 'B'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 10000000}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'X'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 714286}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 16010782}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 2668463}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 4981132}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 6226415}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Y'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 3113208}]->(a);
MATCH (v:Victim {id: 'A'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 5822102}]->(a);
MATCH (v:Victim {id: 'C'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 970351}]->(a);
MATCH (v:Victim {id: 'D'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 1811321}]->(a);
MATCH (v:Victim {id: 'F'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 2264151}]->(a);
MATCH (v:Victim {id: 'G'}), (a:Account {id: 'Z'}) CREATE (v)-[:CLAIMS {rule: 'traced_rolling', amount: 1132075}]->(a);
MATCH (s:Account {id: 'X'}), (d:Cashout {id: 'ATM-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'E', seq: 1, ord: 1, at: datetime('2026-11-02T09:20:00+09:00'), amount: 7000000}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 25714286}]->(d);
MATCH (s:Account {id: 'X'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 4, ord: 4, at: datetime('2026-11-02T10:10:00+09:00'), amount: 4285714}]->(d);
MATCH (s:Account {id: 'W'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'F', seq: 8, ord: 8, at: datetime('2026-11-02T10:22:00+09:00'), amount: 10000000}]->(d);
MATCH (s:Account {id: 'W'}), (d:Account {id: 'Y'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'G', seq: 8, ord: 8, at: datetime('2026-11-02T10:22:00+09:00'), amount: 5000000}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 9703504}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 1617251}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'F', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 3773585}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'G', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 1886792}]->(d);
MATCH (s:Account {id: 'Y'}), (d:Account {id: 'Z'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'D', seq: 10, ord: 10, at: datetime('2026-11-02T10:30:00+09:00'), amount: 3018868}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'A', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 3881402}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'C', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 646900}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'F', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 1509434}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'G', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 754717}]->(d);
MATCH (s:Account {id: 'Z'}), (d:Cashout {id: 'WALLET-1'}) CREATE (s)-[:CARRIED {rule: 'traced_rolling', victim: 'D', seq: 11, ord: 11, at: datetime('2026-11-02T10:40:00+09:00'), amount: 1207547}]->(d);
MATCH (a:Account {id: 'X'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:PROMISED {incident: '1', amount: 15000000}]->(f);
MATCH (a:Account {id: 'Y'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:PROMISED {incident: '1', amount: 33000000}]->(f);
MATCH (a:Account {id: 'Z'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:PROMISED {incident: '1', amount: 12000000}]->(f);
MATCH (a:Account {id: 'W'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:PROMISED {incident: '2', amount: 3000000}]->(f);
MATCH (a:Account {id: 'Y'})-[:FROZEN]->(f:Freeze) CREATE (a)-[:PROMISED {incident: '2', amount: 15000000}]->(f);
