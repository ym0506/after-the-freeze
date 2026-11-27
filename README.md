# After the Freeze

When a scam's money has passed through several mule accounts and the banks freeze what is left, the frozen money has to be split among the victims. This project traces whose money is actually in each frozen account, splits it under four rules, and keeps the route behind every share in a Relate graph.

The example uses Korean law because Korea has a statutory refund procedure for this, including crypto-exchange accounts since October 2026. The question is the same wherever frozen mule-account balances are returned to victims. All data is synthetic.

![The browser page: the case switcher, the four rules, and each victim's share of each frozen account. Shaded cells are shares paid from an account where the victim has no traced money.](docs/img/page.png)

## Use case

In the example case, five people (A–E) are scammed on the same morning and pay into mule account X. Part of the money moves on to Y and then to a crypto-exchange account Z, and some is withdrawn. When the banks freeze X, Y and Z, KRW 45M of the KRW 60M lost is still there.

Korean law treats every account the money was moved on to as a fraud account, and it splits each frozen balance in proportion to the victims' losses ([docs/statute.md](docs/statute.md)). The published rules do not say whose loss counts at an account two or three transfers down. Timing and balances decide that. Two examples:

- B paid X at 10:20. X had already sent money on to Y at 10:10, so none of B's money can be in Y.
- E paid X at 09:00, before the X-to-Y transfer, but X was emptied at 09:20. So even though there is a time-ordered route from E to Y, none of E's money is in Y.

A split by total loss pays both of them a share of Y anyway. This project replays the transfers and records in the graph how much of each transfer was each victim's money. For each rule it shows every victim's share and the route it is based on. It does not pick a rule.

## The four rules

- **Case-wide ratio** (`case_ratio`): every victim in the case shares every frozen account, by loss. A simple baseline that ignores where the money went; it is the weighting the author's earlier relational version of this procedure used.
- **Linked ratio** (`linked_ratio`): only victims with a time-ordered route into the account share it, by loss.
- **First in, first out** (`traced_fifo`): replay the transfers; when an account pays out, the oldest money leaves first (English courts call this the rule in Clayton's Case).
- **Rolling share** (`traced_rolling`): replay the transfers; each payout takes from every victim's money in the account in proportion to what is there at that moment.

Both traced rules lose a victim's money for good once the account holding it runs down to zero, even if the account later refills. In tracing law this is the lowest-intermediate-balance idea.

Account Y in the example (frozen balance KRW 18M), in KRW:

| Rule | A | B | C | D | E |
|---|---|---|---|---|---|
| Case-wide ratio | 9,000,000 | 3,000,000 | 1,500,000 | 2,400,000 | 2,100,000 |
| Linked ratio | 10,800,000 | 0 | 1,800,000 | 2,880,000 | 2,520,000 |
| First in, first out | 10,000,000 | 0 | 0 | 8,000,000 | 0 |
| Rolling share | 12,180,451 | 0 | 2,030,075 | 3,789,474 | 0 |

Shares are rounded to whole won (KRW 1). The tests check the example case, its what-ifs and 100 random synthetic cases: 30 with no withdrawals, so that the cap and the remainder are exercised, and 30 where accounts start with the holder's own money. For every rule: shares are positive whole won and add up to the frozen balance (any remainder is recorded as unallocated), and no victim's total across all accounts exceeds their loss. For the two traced rules, every account also reconciles: for each victim, money sent in, plus money carried in, minus money carried out equals their share. That reconciliation is also checked as a Cypher query against the graph.

## What we measured

`python -m atf.measure` runs 100 synthetic cases from the generator in [atf/generate.py](atf/generate.py). It counts the frozen money that each ratio rule pays to victims who, once the transfers are traced, have no money in that account.

| Ratio rule | Traced with | Median share of frozen money | 10th–90th percentile |
|---|---|---|---|
| Case-wide ratio | Rolling share | 22.5% | 9.8%–53.5% |
| Case-wide ratio | First in, first out | 53.6% | 24.1%–82.1% |
| Linked ratio | Rolling share | 20.9% | 9.0%–49.7% |
| Linked ratio | First in, first out | 53.0% | 24.0%–80.4% |

The figure depends on how the synthetic money moves. With 30 cases per setting ([results/sensitivity.json](results/sensitivity.json)):

| Generator setting | Case-wide ratio vs rolling share, median |
|---|---|
| default | 22.2% |
| money moved on less often (`move_prob` 0.55 → 0.2) | 46.1% |
| freeze comes later (`minutes` 240 → 600) | 54.4% |
| 10 victims per case | 27.4% |
| 60 victims per case | 29.5% |

The default setting gives the lowest of these figures. In the 100 default cases, the choice of tracing rule moves the answer about as much as whether the money is traced at all (22.5% against 53.6%). Checking time order alone helps little in these cases: on average 85.6% of victims have a time-ordered route into a frozen account, so balances do most of the work. No real case data was available.

## How it uses Relate

- Mode: single file (`cases/story.rl`, and `cases/large.rl` for a 40-victim case)
- Why this mode: each case is a single file that can be handed to the person who has to check the split and opened on a laptop with no server.
- What the graph models: victims, accounts, cash-outs, timestamped transfers and freezes.
- Results stored in the graph: `REACHES` (a time-ordered route exists from the victim's payment to the account, and since when; a route is needed for the victim's money to be there, but does not prove it is), `CARRIED` (how many won of each transfer were each victim's money, per traced rule) and `CLAIMS` (each victim's share under each rule). See [docs/model.md](docs/model.md).

`REACHES` is computed in Cypher. Each run of the query moves the earliest time each victim's money can be in each account one transfer further, and the build repeats it until nothing changes. A second query lists the actual routes into one account, and the tests check that the two agree. The replay that splits money by balance is written in Python. Its results are written back into the graph, so "why does B get nothing from Y?" can be answered with a query.

## Query it from an AI agent (MCP)

This uses Relate's own MCP server, read-only, over stdio ([docs/agent.md](docs/agent.md)).

```bash
relate serve --mcp stdio --database cases/story.rl --read-only
```

`.mcp.json` registers this command for MCP hosts that read project config, such as Claude Code. The server lists `get_schema` and `read_cypher`, and no write tool in read-only mode. [docs/agent.md](docs/agent.md) has the `read_cypher` calls that answer "Why does B get nothing from Y?" and "Where did E's money go?"; `tests/test_mcp.py` sends them through the server over stdio.

## Try it in the browser

`web/` is a static page that loads Relate compiled to WebAssembly (`@relate/relate-wasm@1.3.0` from jsDelivr) and reads `cases/story/case.cypher` into an in-memory graph. Every table, explanation and console query on the page reads the graph with Cypher in the browser tab. The shares themselves were computed by the Python build and written into the graph; the page recomputes `REACHES` with the same Cypher. The browser build cannot open a `.rl` file, which is why the build also writes the graph as a Cypher script.

The page can also switch to five what-if versions of the example, each changing one fact, and shows how each victim's total moves against the example under the selected rule:

- B pays at 10:05 instead of 10:20. B now has a route into Y. The two traced rules disagree: under first in, first out the older money leaves X first and B still gets nothing from Y, while under the rolling share B gets KRW 3,157,895 from Y and loses about KRW 1.4M overall, because more of B's money is carried along into the cash-out from Z.
- Nobody cashes out of X at 09:20. Under the rolling share E now gets KRW 5,947,368. Under first in, first out E still gets nothing: E's money is the oldest in every account it reaches, so it leaves first each time and ends up cashed out of Z.
- Y is frozen at 10:28, before it can send money on to Z. Freeze times now differ, so the cap is applied in freeze order: under the linked ratio Y pays A KRW 22.8M first, and X then pays A only the KRW 7.2M A is still owed.

- Y's holder already had KRW 2M of their own in Y. The ratio rules hand all KRW 20M in Y to victims. The traced rules trace the holder's money like anyone else's: under first in, first out it is the oldest money in Y and leaves first, while under the rolling share KRW 1M of it is still in Y and KRW 600,000 in Z, recorded as left over rather than paid to a victim.
- A second scam uses Y. F and G lose KRW 18M to a different scam whose mule account W pays KRW 15M into Y at 10:22. Victims of both scams now have routes into Y and Z. If each scam were settled from its own case file, Y (KRW 33M) would be promised KRW 33M to the first scam's victims and KRW 15M to the second's, KRW 48M in all. In the graph this is one query (`SHARED_ACCOUNTS` in [atf/queries.py](atf/queries.py)), and all four rules split Y across the victims of both scams.

These are built by `python -m atf.variants` and tested in `tests/test_variants.py`.

```bash
python -m http.server 8000      # from the repo root, then open http://localhost:8000/web/
```

## Setup and run

Requires Python 3.10 or later, and the Relate CLI for the MCP server and the `relate` command ([install](https://relatedb.ai/docs/get-started/install)).

```bash
curl -sSfL https://relatedb.ai/install.sh | bash   # Relate CLI (macOS, Linux)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt                    # relate-db 1.3.0
python -m atf.build cases/story                    # writes cases/story.rl and cases/story/case.cypher
python -m unittest discover -s tests -t .          # 30 tests; the 4 MCP tests are skipped without the relate CLI
python -m atf.measure                              # the 100-case table above, about 30 s
```

To look at the store with the Relate CLI:

```bash
relate -d cases/story.rl "MATCH (v:Victim)-[c:CLAIMS]->(:Account {id:'Y'}) RETURN c.rule, v.id, c.amount ORDER BY c.rule, v.id"
```

## Where the data lives

- `cases/story.rl`: the example case as a Relate store, with results
- `cases/story/*.csv`: the input data for that case (synthetic)
- `cases/story/case.cypher`: the graph as a Cypher script, for the browser
- `cases/variants/`: the five what-if versions, each as a `.rl` store, CSV input and a Cypher script; `index.json` lists them for the page
- `cases/large.rl`, `cases/large/`: a 40-victim synthetic case; its seed was picked as the one closest to the 100-case median, not the most striking one
- `results/headline.json`, `results/sensitivity.json`: the measurements above
