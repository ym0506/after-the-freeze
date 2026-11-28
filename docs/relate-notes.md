# Notes from building on Relate 1.3.0

What I ran into while building this, and what I did about it. Written for the Relate team as much as for anyone reusing the code.

## What worked out of the box

- `pip install relate-db` and `relate.connect("case.rl")` gave a single-file store with no server. One case per file turned out to be the right unit for this problem.
- Cypher 25 features this project leans on all worked: variable-length paths with list predicates over the relationships, `MERGE ... ON CREATE / ON MATCH`, `OPTIONAL MATCH` with aggregation, and `toString()` on temporal values.
- `relate serve --mcp stdio --read-only` exposed `get_schema` and `read_cypher` and hid `write_cypher`, with no configuration. The tests drive it over stdio.
- The MCP responses carry notifications. One reported `MissingIndex` on `:Victim(id)` and `:Account(id)`, which is why the build now creates those indexes.
- `DO_NOT_TRACK=1` turned telemetry off for the runs in this repo without touching the user's config.

## Friction and workarounds

- **The WebAssembly build cannot open a `.rl` file.** It runs in memory or on OPFS with a JSON snapshot codec. The build therefore writes every graph twice, as a `.rl` store and as a Cypher script, from the same list of statements. An export from a store to a Cypher script (or a way for the WASM build to load a `.rl` snapshot fetched over HTTP) would remove that duplication.
- **Listing every route got slow.** A variable-length path query with a time-ordering predicate over `relationships(p)` was fine on the five-victim example but took about 0.6 s per small random case once it had to enumerate every route. Spreading the earliest arrival time with a repeated `MERGE` query fixed it. A built-in for earliest-arrival or time-respecting reachability would make this a single call.
- **`executeScript` reports a failing statement inside its result instead of throwing.** That is documented, but easy to miss; the page now checks every envelope and refuses a half-loaded graph.
- **The pip package does not include the CLI.** The MCP server and the `relate` command need the separate installer, so the README lists both steps.
