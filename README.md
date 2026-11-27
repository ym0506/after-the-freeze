# After the Freeze

When scam money has passed through several mule accounts and the banks freeze what is left, the frozen money has to be split among the victims. This project works out whose money is in each frozen account and splits it under four rules. The route behind each share is stored in a Relate graph.

I used Korean law for the example, because Korea has a statutory procedure for refunding frozen scam money and has included crypto-exchange accounts since October 2026. Other countries that return frozen mule-account balances to victims face the same question. All cases in this repository are synthetic, since no real case data was available.

![The browser page: the case switcher, the four rules, and each victim's share of each frozen account. Shaded cells are shares paid from an account where the victim has no traced money.](docs/img/page.png)

## Use case

In the example case, five people (A to E) are scammed on the same morning and pay into mule account X. Part of the money is moved on to Y and then to a crypto-exchange account Z, and some is withdrawn. When the banks freeze X, Y and Z, KRW 45M of the KRW 60M lost is still in them.

Korean law treats every account the money was moved on to as a fraud account and splits each frozen balance in proportion to the victims' losses ([docs/statute.md](docs/statute.md)). The published rules do not say whose loss counts at an account two or three transfers down, and in this example that depends on when each payment arrived and what each account held at the time.

- B paid X at 10:20. X had already sent money on to Y at 10:10, so none of B's money can be in Y.
- E paid X at 09:00, before the transfer from X to Y, but X was emptied at 09:20. There is a time-ordered route from E to Y, yet none of E's money is in Y.

A split in proportion to total loss still gives both of them a share of Y. This project replays the transfers and records in the graph how much of each transfer was each victim's money. It then shows every victim's share under each rule, with the route the share is based on, and leaves the choice of rule to the reader.

## The four rules

- **Case-wide ratio** (`case_ratio`). Every victim in the case shares every frozen account in proportion to their total loss. This is a simple baseline that ignores where the money went. My earlier relational-database version of this procedure weighted victims this way.
- **Linked ratio** (`linked_ratio`). Only victims with a time-ordered route into the account share it, in proportion to their loss.
- **First in, first out** (`traced_fifo`). The transfers are replayed, and when an account pays out, the oldest money leaves first. English courts call this the rule in Clayton's Case.
- **Rolling share** (`traced_rolling`). The transfers are replayed, and each payout takes from every victim's money in the account in proportion to what is there at that moment.

Under both traced rules, once an account holding a victim's money runs down to zero, that money is gone for good, even if the account later refills. Tracing law calls this the lowest intermediate balance rule.

Shares of account Y in the example (frozen balance KRW 18M), in KRW:

| Rule | A | B | C | D | E |
|---|---|---|---|---|---|
| Case-wide ratio | 9,000,000 | 3,000,000 | 1,500,000 | 2,400,000 | 2,100,000 |
| Linked ratio | 10,800,000 | 0 | 1,800,000 | 2,880,000 | 2,520,000 |
| First in, first out | 10,000,000 | 0 | 0 | 8,000,000 | 0 |
| Rolling share | 12,180,451 | 0 | 2,030,075 | 3,789,474 | 0 |

Shares are rounded to whole won. The tests cover the example, its what-ifs and 100 random synthetic cases, including 30 with no withdrawals (so that the cap and the left-over amount come into play) and 30 where accounts start with the holder's own money. For every rule they check that shares are whole won, that each account's shares plus any left-over amount equal its frozen balance, and that no victim is paid more in total than they lost. For the two traced rules they also check that every account reconciles for each victim, meaning money sent in plus money carried in minus money carried out equals that victim's share. That check runs once in Python and once as a Cypher query against the graph.

## Measurements

`python -m atf.measure` runs 100 synthetic cases from the generator in [atf/generate.py](atf/generate.py) and counts the frozen money that each ratio rule pays to victims who have no money in that account once the transfers are traced.

| Ratio rule | Compared against | Median share of frozen money | 10th–90th percentile |
|---|---|---|---|
| Case-wide ratio | Rolling share | 22.5% | 9.8%–53.5% |
| Case-wide ratio | First in, first out | 53.6% | 24.1%–82.1% |
| Linked ratio | Rolling share | 20.9% | 9.0%–49.7% |
| Linked ratio | First in, first out | 53.0% | 24.0%–80.4% |

In these cases the case-wide ratio pays a median of 22.5% to victims with no traced money under the rolling share and 53.6% under first in, first out, so the choice of tracing rule matters about as much as whether the money is traced at all. Checking time order alone (the linked ratio) changes little here. On average 85.6% of victims have a time-ordered route into each frozen account, so most of the difference comes from the balances.

The figures depend on how the synthetic money moves. The next table repeats the case-wide ratio against the rolling share with 30 cases per setting ([results/sensitivity.json](results/sensitivity.json)), which is why its default row reads 22.2% rather than the 22.5% from 100 cases. The default setting gave the lowest median of the settings tried.

| Generator setting | Median |
|---|---|
| default | 22.2% |
| money moved on less often (`move_prob` 0.55 → 0.2) | 46.1% |
| freeze comes later (`minutes` 240 → 600) | 54.4% |
| 10 victims per case | 27.4% |
| 60 victims per case | 29.5% |

## How it uses Relate

- Mode: single file (`cases/story.rl`; `cases/large.rl` holds a 40-victim case)
- Why this mode: each case is one file that can be handed to the person who has to check the split and opened on a laptop with no server.
- What the graph models: victims, accounts, cash-outs, timestamped transfers and freezes.
- Results stored in the graph: `REACHES` (a time-ordered route runs from the victim's payment to the account, and since when), `CARRIED` (how many won of each transfer were each victim's money, per traced rule) and `CLAIMS` (each victim's share under each rule). See [docs/model.md](docs/model.md).

A victim's money can only be in an account their payment has a time-ordered route to, but the route alone does not show that the money is there. `REACHES` is computed in Cypher. Each run of the query pushes the earliest time each victim's money can reach each account one transfer further along, and the build repeats it until nothing changes. A second query lists the actual routes into a single account, and the tests check that the two agree. The replay that splits money by balance is written in Python, and its results are written back into the graph, so a question like "why does B get nothing from Y?" can be answered with a query.

## Query it from an AI agent (MCP)

This uses Relate's own MCP server, read-only, over stdio ([docs/agent.md](docs/agent.md)).

```bash
relate serve --mcp stdio --database cases/story.rl --read-only
```

`.mcp.json` registers this command for MCP hosts that read project config, such as Claude Code. In read-only mode the server exposes `get_schema` and `read_cypher` and no write tool. [docs/agent.md](docs/agent.md) lists the `read_cypher` calls that answer "Why does B get nothing from Y?" and "Where did E's money go?", and `tests/test_mcp.py` sends them through the server over stdio.

## Try it in the browser

`web/` is a static page. It loads Relate compiled to WebAssembly (`@relate/relate-wasm@1.3.0` from jsDelivr), reads `cases/story/case.cypher` into an in-memory graph and answers every table, explanation and console query with Cypher in the browser tab. The shares were computed by the Python build step, and the page recomputes `REACHES` itself. The WebAssembly version cannot open a `.rl` file, so the build also writes each graph out as a Cypher script.

```bash
python -m http.server 8000      # from the repo root, then open http://localhost:8000/web/
```

A link can open the page on a given case, rule and share, for example `web/#case=b-paid-earlier&rule=traced_rolling&cell=B,Y`.

### What-ifs

The page switches between the example and five versions of it that each change one fact. Under the selected rule it shows how each victim's total changes compared with the example.

- B pays at 10:05 instead of 10:20, so B now has a route into Y. Here the two traced rules disagree. Under first in, first out the older money leaves X first and B still gets nothing from Y. Under the rolling share B gets KRW 3,157,895 from Y but ends up about KRW 1.4M worse off overall than in the example, because more of B's money is carried along into the cash-out from Z.
- Nobody cashes out of X at 09:20. Under the rolling share E now gets KRW 5,947,368. Under first in, first out E still gets nothing, because E's money is the oldest in every account it reaches, so it leaves first each time and ends up cashed out of Z.
- Y is frozen at 10:28, before it can send money on to Z. Because the freeze times now differ, the cap on each victim's total is applied in freeze order. Under the linked ratio, Y pays A KRW 22.8M first and X then pays A only the KRW 7.2M A is still owed.
- Y's holder already had KRW 2M of their own in Y. The ratio rules give all KRW 20M in Y to victims. The traced rules follow the holder's money the same way as a victim's. Under first in, first out it is the oldest money in Y and leaves first. Under the rolling share KRW 1M of it is still in Y and KRW 600,000 in Z, and both are recorded as left over rather than paid to a victim.
- A second scam uses Y. F and G lose KRW 18M to a different scam whose mule account W pays KRW 15M into Y at 10:22, so victims of both scams have routes into Y and Z. If each scam were settled from its own case file, the first scam's victims would be promised KRW 33M from Y and the second's KRW 15M, KRW 48M in all, though Y holds only KRW 33M. Finding the account the two scams share takes one query in the graph (`SHARED_ACCOUNTS` in [atf/queries.py](atf/queries.py)), and all four rules split Y across the victims of both scams.

`python -m atf.variants` builds them, and `tests/test_variants.py` checks them.

## Setup and run

Requires Python 3.10 or later. The MCP server and the `relate` command also need the Relate CLI ([install](https://relatedb.ai/docs/get-started/install)).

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
- `cases/story/*.csv`: the input data for that case
- `cases/story/case.cypher`: the graph as a Cypher script, for the browser
- `cases/variants/`: the five what-ifs, each as a `.rl` store, CSV input and a Cypher script, listed for the page in `index.json`
- `cases/large.rl`, `cases/large/`: a 40-victim case whose seed was chosen because its result is closest to the 100-case median
- `results/headline.json`, `results/sensitivity.json`: the measurements above
