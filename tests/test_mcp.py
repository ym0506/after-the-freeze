"""Ask the case questions through Relate's own MCP server, the way an agent host would.

Needs the `relate` binary (https://relatedb.ai/docs/get-started/install). Set
RELATE_BIN to its path if it is not on PATH. Skipped when neither is found.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from atf.build import build
from atf.case import load_case

STORY = Path(__file__).resolve().parent.parent / "cases" / "story"
RELATE = os.environ.get("RELATE_BIN") or shutil.which("relate")

WHY_B_NOT_IN_Y = [
    # Since when can B's money be anywhere?
    ("MATCH (:Victim {id: 'B'})-[r:REACHES]->(a:Account) RETURN a.id AS account, toString(r.since) AS since", {}),
    # When did money last leave X for Y?
    ("MATCH (:Account {id: 'X'})-[m:MOVED]->(:Account {id: 'Y'}) RETURN toString(m.at) AS at, m.amount AS amount", {}),
]

WHERE_DID_E_GO = (
    "MATCH (s:Account)-[c:CARRIED {rule: $rule, victim: 'E'}]->(o:Cashout) "
    "RETURN s.id AS account, o.id AS cashout, toString(c.at) AS at, c.amount AS amount",
    {"rule": "traced_fifo"},
)

SPLIT_OF_Z = (
    "MATCH (v:Victim)-[c:CLAIMS]->(z:Account {id: 'Z'}) "
    "OPTIONAL MATCH (v)-[r:REACHES]->(z) "
    "OPTIONAL MATCH (v)-[t:CLAIMS {rule: 'traced_rolling'}]->(z) "
    "RETURN c.rule AS rule, v.id AS victim, c.amount AS amount, r IS NOT NULL AS route_exists, "
    "coalesce(t.amount, 0) AS traced_money ORDER BY rule, victim",
    {},
)


def ask(store: Path, calls: list[dict]) -> dict[int, dict]:
    msgs = [
        {"jsonrpc": "2.0", "id": 0, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]
    for i, call in enumerate(calls, start=1):
        msgs.append({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": call})
    msgs.append({"jsonrpc": "2.0", "id": len(calls) + 1, "method": "tools/list", "params": {}})
    proc = subprocess.run(
        [RELATE, "serve", "--mcp", "stdio", "--database", str(store), "--read-only"],
        input="\n".join(json.dumps(m) for m in msgs) + "\n",
        capture_output=True, text=True, timeout=60, env={**os.environ, "DO_NOT_TRACK": "1"},
    )
    out = {}
    for line in proc.stdout.splitlines():
        m = json.loads(line)
        if "id" in m:
            out[m["id"]] = m
    return out


def rows(reply: dict) -> list[dict]:
    assert not reply["result"].get("isError"), reply
    return json.loads(reply["result"]["content"][0]["text"])["rows"]


def cypher(statement: str, parameters: dict) -> dict:
    return {"name": "read_cypher", "arguments": {"statement": statement, "parameters": parameters}}


@unittest.skipUnless(RELATE, "relate binary not found; set RELATE_BIN")
class AgentQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = Path(cls.tmp.name) / "story.rl"
        build(load_case(STORY), cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_read_only_server_has_no_write_tool(self):
        out = ask(self.store, [{"name": "write_cypher", "arguments": {"statement": "CREATE (:Note)"}}])
        self.assertTrue(out[1]["result"]["isError"])
        self.assertEqual(sorted(t["name"] for t in out[2]["result"]["tools"]), ["get_schema", "read_cypher"])

    def test_why_b_gets_nothing_from_y(self):
        out = ask(self.store, [cypher(*q) for q in WHY_B_NOT_IN_Y])
        self.assertEqual(rows(out[1]), [{"account": "X", "since": "2026-11-02T10:20:00+09:00"}])
        self.assertEqual(rows(out[2]), [{"at": "2026-11-02T10:10:00+09:00", "amount": 30_000_000}])

    def test_where_e_money_went(self):
        out = ask(self.store, [cypher(*WHERE_DID_E_GO)])
        self.assertEqual(
            rows(out[1]),
            [{"account": "X", "cashout": "ATM-1", "at": "2026-11-02T09:20:00+09:00", "amount": 7_000_000}],
        )

    def test_who_is_paid_from_z(self):
        out = ask(self.store, [cypher(*SPLIT_OF_Z)])
        got = rows(out[1])
        no_route = {(r["rule"], r["victim"]) for r in got if not r["route_exists"]}
        no_money = {(r["rule"], r["victim"]) for r in got if r["traced_money"] == 0}
        # B has no route into Z; only the case-wide ratio pays B from it.
        self.assertEqual(no_route, {("case_ratio", "B")})
        # E has a route but no traced money; both ratio rules pay E anyway.
        self.assertIn(("case_ratio", "E"), no_money)
        self.assertIn(("linked_ratio", "E"), no_money)
        self.assertFalse({r for r, _ in no_money} & {"traced_fifo", "traced_rolling"})

if __name__ == "__main__":
    unittest.main()
