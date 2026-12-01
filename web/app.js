// After the Freeze — the case runs in Relate (WebAssembly) in this tab.
// Every number on the page is read from that graph with Cypher. The shares (CLAIMS)
// and the traced flows (CARRIED) were computed by the Python build and are part of the
// loaded script; REACHES is recomputed here by the same Cypher the build uses.

import init, { RelateDb } from "https://cdn.jsdelivr.net/npm/@relate/relate-wasm@1.3.0/relate.js";

const CASE_INDEX = "../cases/variants/index.json";
const RULE_ORDER = ["case_ratio", "linked_ratio", "traced_fifo", "traced_rolling"];
const REFERENCE = "traced_rolling"; // a share is marked when this rule finds none of the victim's money there

const $ = (id) => document.getElementById(id);
let db;            // the graph of the case on screen
let baseTotals = {}; // rule -> victim -> total share in the example case, for the change column
let cases = [];
const state = { caseId: "story", rule: "case_ratio", victim: null, account: null };

function q(cypher, params) {
  const out = JSON.parse(db.execute(cypher, params ? JSON.stringify(params) : null));
  if (out.error) throw new Error(out.error.message || String(out.error));
  return out;
}
const rows = (cypher, params) => q(cypher, params).rows;

const won = (n) => "₩" + Number(n).toLocaleString("en-US");
const short = (n) => "₩" + Number((Number(n) / 1e6).toFixed(2)) + "M";
const hhmm = (iso) => (iso || "").slice(11, 16);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// ---------- loading ----------

async function openCase(script) {
  const fresh = new RelateDb();
  const text = await (await fetch(script)).text();
  const t0 = performance.now();
  const envelopes = fresh.executeScript(text);
  const ms = Math.round(performance.now() - t0);
  // A failing statement is reported inside its envelope, not thrown; refuse a half-loaded graph.
  for (const env of envelopes) {
    const res = JSON.parse(env);
    if (res && res.error) throw new Error("case script failed: " + (res.error.message || JSON.stringify(res.error)));
  }
  db = fresh;
  return ms;
}

function totalsByRule() {
  const out = {};
  for (const r of rows("MATCH (v:Victim)-[c:CLAIMS]->() RETURN c.rule AS rule, v.id AS v, sum(c.amount) AS won"))
    (out[r.rule] ||= {})[r.v] = r.won;
  return out;
}

async function load() {
  await init();
  cases = await (await fetch(CASE_INDEX)).json();
  await openCase(cases[0].script);
  baseTotals = totalsByRule();
  await applyHash();
  window.addEventListener("hashchange", () => applyHash().catch(fail));
}

// A link can open a scene directly: #case=<id>&rule=<rule>&cell=<victim>,<account>
async function applyHash() {
  const want = new URLSearchParams(location.hash.slice(1));
  const caseId = cases.some((c) => c.id === want.get("case")) ? want.get("case") : cases[0].id;
  if (RULE_ORDER.includes(want.get("rule"))) state.rule = want.get("rule");
  await showCase(caseId);
  const [v, a] = (want.get("cell") || "").split(",");
  if (v && a && document.querySelector(`td.cell[data-v="${CSS.escape(v)}"][data-a="${CSS.escape(a)}"]`)) {
    state.victim = v;
    state.account = a;
    drawSplit();
    drawGraph();
    explain();
    remember();
  }
}

function remember() {
  const p = new URLSearchParams({ case: state.caseId, rule: state.rule });
  if (state.victim) p.set("cell", `${state.victim},${state.account}`);
  history.replaceState(null, "", "#" + p.toString().replace(/%2C/g, ","));
}

async function showCase(id) {
  const c = cases.find((x) => x.id === id);
  const ms = await openCase(c.script);
  state.caseId = id;
  state.victim = state.account = null;
  const [{ lost, victims }] = rows("MATCH (v:Victim) RETURN sum(v.loss) AS lost, count(v) AS victims");
  const [{ frozen, accounts }] = rows("MATCH (f:Freeze) RETURN sum(f.balance) AS frozen, count(f) AS accounts");
  $("facts").textContent =
    `${victims} victims lost ${short(lost)}. ${accounts} accounts were frozen holding ${short(frozen)}. ` +
    `Graph loaded into Relate in this tab in ${ms} ms.`;
  $("case-text").textContent = c.text;
  drawCases();
  drawRules();
  drawSplit();
  drawGraph();
  drawEvents();
  $("why").innerHTML = '<p class="hint">Click a cell in the table.</p>';
  remember();
  if ($("query").value) runConsole(); // keep the console's answer in step with the case on screen
}

function drawCases() {
  const box = $("cases");
  box.innerHTML = "";
  for (const c of cases) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = c.title;
    b.setAttribute("aria-pressed", String(c.id === state.caseId));
    b.onclick = () => showCase(c.id).catch(fail);
    box.appendChild(b);
  }
}

function fail(err) {
  $("facts").innerHTML = `<span class="err">Could not load the case: ${esc(err.message || err)}</span>`;
  console.error(err);
}

// ---------- rules ----------

function drawRules() {
  const byId = Object.fromEntries(rows("MATCH (r:Rule) RETURN r.id AS id, r.name AS name, r.summary AS summary").map((r) => [r.id, r]));
  const box = $("rules");
  box.innerHTML = "";
  for (const id of RULE_ORDER) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = byId[id].name;
    b.setAttribute("aria-pressed", String(id === state.rule));
    b.onclick = () => {
      state.rule = id;
      drawRules();
      drawSplit();
      drawGraph();
      if (state.victim) explain();
      remember();
    };
    box.appendChild(b);
  }
  $("rule-summary").textContent = byId[state.rule].summary;
}

// ---------- split table ----------

const BIG = 10; // above this many victims, show one row per victim instead of the account grid

function drawSplitBig(victims) {
  // One row per victim: total under every rule, and how much of the selected rule's
  // total comes from accounts where the victim has no traced money.
  const totals = {};
  for (const r of rows("MATCH (v:Victim)-[c:CLAIMS]->() RETURN v.id AS v, c.rule AS rule, sum(c.amount) AS won"))
    (totals[r.v] ||= {})[r.rule] = r.won;
  const absent = {};
  for (const r of rows(
    "MATCH (v:Victim)-[c:CLAIMS {rule: $rule}]->(a:Account) " +
    "WHERE NOT EXISTS { MATCH (v)-[:CLAIMS {rule: $ref}]->(a) } RETURN v.id AS v, sum(c.amount) AS won",
    { rule: state.rule, ref: REFERENCE })) absent[r.v] = r.won;
  const names = Object.fromEntries(rows("MATCH (r:Rule) RETURN r.id AS id, r.name AS name").map((r) => [r.id, r.name]));
  let html = "<thead><tr><th>Victim</th><th>Loss</th>" + RULE_ORDER.map((r) => `<th${r === state.rule ? ' class="on"' : ""}>${esc(names[r])}</th>`).join("") +
    "<th>From accounts with no traced money</th></tr></thead><tbody>";
  for (const v of victims) {
    const t = totals[v.id] || {};
    html += `<tr><th scope="row">${esc(v.id)}</th><td>${short(v.loss)}</td>` +
      RULE_ORDER.map((r) => `<td class="${r === state.rule ? "on" : ""}">${short(t[r] || 0)}</td>`).join("") +
      `<td class="${absent[v.id] ? "absent" : "zero"}">${absent[v.id] ? short(absent[v.id]) : "—"}</td></tr>`;
  }
  const paidAbsent = Object.values(absent).reduce((a, b) => a + b, 0);
  const [{ frozen }] = rows("MATCH (f:Freeze) RETURN sum(f.balance) AS frozen");
  html += "</tbody>";
  $("split").innerHTML = html;
  drawNote(paidAbsent
    ? `Under this rule, ${short(paidAbsent)} of the ${short(frozen)} frozen (${(100 * paidAbsent / frozen).toFixed(1)}%) goes to victims from accounts where they have no traced money (rolling share).`
    : "");
}

const HINT_GRID = $("split-hint").innerHTML;
const HINT_BIG = "One row per victim: the total each rule pays them, and how much of the selected rule's total comes from accounts where they have no traced money (rolling share). Open the example to click into single shares.";

function drawSplit() {
  const victims = rows("MATCH (v:Victim) RETURN v.id AS id, v.loss AS loss ORDER BY id");
  if (victims.length > BIG) {
    $("split-hint").textContent = HINT_BIG;
    return drawSplitBig(victims);
  }
  $("split-hint").innerHTML = HINT_GRID;
  const accounts = rows("MATCH (a:Account)-[:FROZEN]->(f:Freeze) RETURN a.id AS id, f.balance AS balance ORDER BY id");
  const share = {};
  for (const r of rows("MATCH (v:Victim)-[c:CLAIMS {rule: $rule}]->(a:Account) RETURN a.id AS a, v.id AS v, c.amount AS amount", { rule: state.rule }))
    share[r.a + "|" + r.v] = r.amount;
  const ref = new Set(rows("MATCH (v:Victim)-[:CLAIMS {rule: $rule}]->(a:Account) RETURN a.id AS a, v.id AS v", { rule: REFERENCE }).map((r) => r.a + "|" + r.v));
  const left = {};
  for (const r of rows("MATCH (a:Account)-[l:LEFT_OVER {rule: $rule}]->() RETURN a.id AS a, l.amount AS amount", { rule: state.rule })) left[r.a] = r.amount;

  let html = "<thead><tr><th>Frozen account</th>" + victims.map((v) => `<th>${esc(v.id)}</th>`).join("") + "<th>Left over</th></tr></thead><tbody>";
  for (const a of accounts) {
    html += `<tr><th scope="row">${esc(a.id)} <span class="hint">${short(a.balance)}</span></th>`;
    for (const v of victims) {
      const key = a.id + "|" + v.id;
      const amt = share[key] || 0;
      const cls = ["cell", amt ? "" : "zero", amt && !ref.has(key) ? "absent" : "", state.victim === v.id && state.account === a.id ? "selected" : ""].join(" ");
      html += `<td class="${cls}" tabindex="0" data-v="${esc(v.id)}" data-a="${esc(a.id)}">${amt ? short(amt) : "—"}</td>`;
    }
    html += `<td class="zero">${left[a.id] ? short(left[a.id]) : "—"}</td></tr>`;
  }
  const total = {};
  for (const [k, amt] of Object.entries(share)) total[k.split("|")[1]] = (total[k.split("|")[1]] || 0) + amt;
  html += `<tr class="total"><th scope="row">Total <span class="hint">of loss</span></th>` +
    victims.map((v) => `<td>${short(total[v.id] || 0)}<br><span class="hint">of ${short(v.loss)}</span></td>`).join("") + "<td></td></tr>";
  if (state.caseId !== "story" && (cases.find((c) => c.id === state.caseId) || {}).compare !== false) {
    const base = baseTotals[state.rule] || {};
    const sign = (d) => (d > 0 ? "+" : d < 0 ? "−" : "±") + short(Math.abs(d)).slice(0);
    html += `<tr class="delta"><th scope="row">Change <span class="hint">vs the example</span></th>` +
      victims.map((v) => {
        const d = (total[v.id] || 0) - (base[v.id] || 0);
        return `<td class="${d > 0 ? "up" : d < 0 ? "down" : "zero"}">${d ? sign(d) : "—"}</td>`;
      }).join("") + "<td></td></tr>";
  }
  html += "</tbody>";
  drawNote();
  const t = $("split");
  t.innerHTML = html;
  for (const td of t.querySelectorAll("td.cell")) {
    const pick = () => {
      state.victim = td.dataset.v;
      state.account = td.dataset.a;
      drawSplit();
      drawGraph();
      explain();
      remember();
    };
    td.onclick = pick;
    td.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
  }
}

const SHARED_ACCOUNTS =
  "MATCH (v:Victim)-[:REACHES]->(a:Account)-[:FROZEN]->(f:Freeze)\nWHERE f.balance > 0\n" +
  "WITH a, f, collect(DISTINCT v.incident) AS incidents\nWHERE size(incidents) > 1\n" +
  "OPTIONAL MATCH (a)-[p:PROMISED]->(f)\n" +
  "RETURN a.id AS account, incidents, f.balance AS balance, coalesce(sum(p.amount), 0) AS promised_one_incident_at_a_time\nORDER BY account";

const UNITS =
  "MATCH (a:Account)-[:FROZEN]->(f:Freeze)\nWHERE a.unit IS NOT NULL\n" +
  "WITH a.unit AS unit, collect(a.id) AS accounts, sum(f.balance) AS frozen\n" +
  "OPTIONAL MATCH (v:Victim)-[:REACHES]->(b:Account {unit: unit})\n" +
  "WITH unit, accounts, frozen, collect(DISTINCT v.id) AS victims, collect(DISTINCT v.incident) AS scams\n" +
  "RETURN unit, accounts, frozen, size(victims) AS victims, scams\nORDER BY frozen DESC";

function drawNote(lead) {
  // Sentences about the whole case: the caller's lead, accounts reached by more than one
  // scam, and settlement units when there is more than one or one spans several scams.
  const parts = lead ? [lead] : [];
  const shared = rows(SHARED_ACCOUNTS);
  if (shared.length) {
    parts.push("Reached by more than one scam: " + shared.map((s) => {
      const over = s.promised_one_incident_at_a_time > s.balance;
      const inc = s.incidents.sort();
      const list = inc.length > 2 ? inc.slice(0, -1).join(", ") + " and " + inc[inc.length - 1] : inc.join(" and ");
      return `${s.account} (incidents ${list})` +
        (over ? `, which separate case files for each incident would promise ${short(s.promised_one_incident_at_a_time)} against ${short(s.balance)} frozen` : "");
    }).join("; ") + ". The rules above split each account across every victim in the graph.");
  }
  const us = rows(UNITS);
  if (us.length > 1 || us.some((u) => u.scams.length > 1)) {
    const big = us[0];
    parts.push(`Settlement units: ${us.length}. Accounts that share a victim have to be settled together, because what a victim gets from one changes what they are still owed from the other. ` +
      `The largest unit links ${big.accounts.length} accounts, ${big.victims} victims and ${big.scams.length} scam${big.scams.length > 1 ? "s" : ""} (${short(big.frozen)} frozen).`);
  }
  const note = $("note");
  note.hidden = !parts.length;
  note.textContent = parts.join(" ");
}

// ---------- graph ----------

function layout() {
  const victims = rows("MATCH (v:Victim) RETURN v.id AS id ORDER BY id").map((r) => r.id);
  const accounts = rows("MATCH (a:Account) RETURN a.id AS id ORDER BY id").map((r) => r.id);
  const cashouts = rows("MATCH (c:Cashout) RETURN c.id AS id ORDER BY id").map((r) => r.id);
  const moves = rows("MATCH (s:Account)-[:MOVED]->(d:Account) RETURN DISTINCT s.id AS s, d.id AS d");
  const depth = Object.fromEntries(accounts.map((a) => [a, 1]));
  for (let i = 0; i < accounts.length; i++) for (const m of moves) depth[m.d] = Math.max(depth[m.d], depth[m.s] + 1);
  const cols = [victims];
  for (const a of accounts) (cols[depth[a]] ||= []).push(a);
  const pos = {};
  const W = 900, colW = W / (cols.length + 0.6), rowH = 56;
  const bandH = Math.max(...cols.map((c) => c.length)) * rowH + 20;
  cols.forEach((col, ci) => col.forEach((id, ri) => {
    const offset = (bandH - col.length * rowH) / 2;
    pos[id] = { x: colW * ci + colW / 2, y: offset + ri * rowH + rowH / 2, kind: ci === 0 ? "victim" : "account" };
  }));
  // Cash-outs sit in a band under the accounts, just right of the account the money left from,
  // so their lines do not cross the accounts further down the chain.
  const outs = rows("MATCH (s:Account)-[:WITHDREW]->(c:Cashout) RETURN c.id AS c, min(s.id) AS s");
  const from = Object.fromEntries(outs.map((r) => [r.c, r.s]));
  const taken = {};
  for (const c of cashouts) {
    const src = pos[from[c]];
    const slot = (taken[from[c]] = (taken[from[c]] || 0) + 1) - 1;
    pos[c] = { x: src.x + colW * 0.5, y: bandH + 30 + slot * 40, kind: "cashout" };
  }
  const H = Math.max(bandH, ...Object.values(pos).map((p) => p.y)) + 30;
  return { pos, W, H, colW };
}

function onEdges() {
  // Edges that carry the selected victim's money under the selected rule.
  const on = {};
  if (!state.victim) return on;
  const add = (s, d, amt) => { const k = s + "|" + d; on[k] = (on[k] || 0) + (amt || 0); };
  for (const r of rows("MATCH (v:Victim {id: $v})-[s:SENT]->(a:Account) RETURN a.id AS a, s.amount AS amount", { v: state.victim })) add(state.victim, r.a, r.amount);
  if (state.rule.startsWith("traced")) {
    for (const r of rows("MATCH (s)-[c:CARRIED {rule: $rule, victim: $v}]->(d) RETURN s.id AS s, d.id AS d, c.amount AS amount", { rule: state.rule, v: state.victim }))
      add(r.s, r.d, r.amount);
  } else {
    for (const r of rows("MATCH (:Victim {id: $v})-[r:REACHES]->(a:Account)-[m:MOVED]->(b:Account) WHERE m.ord > r.since_ord RETURN DISTINCT a.id AS s, b.id AS d", { v: state.victim }))
      add(r.s, r.d, null);
  }
  return on;
}

const boxW = (id) => Math.max(64, String(id).length * 8 + 20);

function drawGraph() {
  const [{ n }] = rows("MATCH (x) WHERE x:Victim OR x:Account RETURN count(x) AS n");
  const svg0 = $("graph");
  if (n > 30) {
    svg0.setAttribute("viewBox", "0 0 900 60");
    svg0.innerHTML = `<text x="450" y="34" text-anchor="middle">${n} victims and accounts are too many to draw here. The console below can query any of them.</text>`;
    return;
  }
  const { pos, W, H, colW } = layout();
  const edges = rows(
    "MATCH (s)-[e]->(d) WHERE type(e) IN ['SENT', 'MOVED', 'WITHDREW'] " +
    "RETURN s.id AS s, d.id AS d, sum(e.amount) AS amount, count(e) AS n"
  );
  const on = onEdges();
  const svg = $("graph");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  let out = "";
  for (const e of edges) {
    const a = pos[e.s], b = pos[e.d];
    if (!a || !b) continue;
    const k = e.s + "|" + e.d;
    const lit = k in on;
    const label = lit && on[k] ? short(on[k]) : short(e.amount);
    let d, lx, ly;
    if (b.kind === "cashout") {
      // Straight down-and-right into the cash-out band.
      const left = b.x - boxW(e.d) / 2;
      d = `M${a.x},${a.y + 14} C${a.x},${b.y} ${a.x},${b.y} ${left},${b.y}`;
      lx = a.x + 8; ly = (a.y + b.y) / 2 + 4;
    } else {
      const x1 = a.x + 34, x2 = b.x - 34;
      const skips = Math.round((b.x - a.x) / colW) > 1;
      if (skips) {
        // A transfer that jumps a column dips under the boxes in between.
        const dip = Math.max(a.y, b.y) + 40;
        d = `M${x1},${a.y} C${x1 + 60},${dip} ${x2 - 60},${dip} ${x2},${b.y}`;
        lx = x1 + (x2 - x1) * 0.72; ly = dip - 4;
      } else {
        const mx = (x1 + x2) / 2;
        d = `M${x1},${a.y} C${mx},${a.y} ${mx},${b.y} ${x2},${b.y}`;
        lx = mx; ly = (a.y + b.y) / 2 - 6;
      }
    }
    out += `<path class="edge${lit ? " on" : ""}" d="${d}"/>`;
    const anchor = b.kind === "cashout" ? "start" : "middle";
    out += `<text class="edge-label${lit ? " on" : ""}" x="${lx}" y="${ly}" text-anchor="${anchor}">${label}</text>`;
  }
  for (const [id, p] of Object.entries(pos)) {
    const w = boxW(id);
    out += `<g class="node ${p.kind}"><rect x="${p.x - w / 2}" y="${p.y - 14}" width="${w}" height="28" rx="6"/>` +
      `<text x="${p.x}" y="${p.y + 4}" text-anchor="middle">${esc(id)}</text></g>`;
  }
  svg.innerHTML = out;
}

// ---------- why ----------

function explain() {
  const { victim: v, account: a, rule } = state;
  const ruleName = rows("MATCH (r:Rule {id: $rule}) RETURN r.name AS name", { rule })[0].name;
  const used = [];
  const run = (cypher, params) => { used.push(cypher.trim()); return rows(cypher, params); };

  const amount = (run("MATCH (:Victim {id: $v})-[c:CLAIMS {rule: $rule}]->(:Account {id: $a}) RETURN c.amount AS amount", { v, a, rule })[0] || {}).amount || 0;
  const parts = [`<p><strong>${esc(ruleName)}:</strong> ${esc(v)} gets <strong>${won(amount)}</strong> from ${esc(a)}.</p>`];

  const reach = run("MATCH (:Victim {id: $v})-[r:REACHES]->(:Account {id: $a}) RETURN toString(r.since) AS since", { v, a })[0];
  if (!reach) {
    const where = run("MATCH (:Victim {id: $v})-[r:REACHES]->(x:Account) RETURN x.id AS x, toString(r.since) AS since ORDER BY since", { v });
    const into = run("MATCH (s:Account)-[m:MOVED]->(:Account {id: $a}) RETURN s.id AS s, toString(m.at) AS at ORDER BY at", { a });
    const was = where.map((w) => `${w.x} from ${hhmm(w.since)}`).join(", ") || "no frozen account";
    const moved = into.map((m) => `${m.s} at ${hhmm(m.at)}`).join(", ");
    parts.push(`<p>No time-ordered route runs from ${esc(v)}'s payment into ${esc(a)}, so none of the money can be there. ${esc(v)}'s money was in ${esc(was)}.` +
      (moved ? ` Money moved into ${esc(a)} only from ${esc(moved)}.` : ` ${esc(a)} only received money directly from victims.`) + "</p>");
  } else {
    parts.push(`<p>A time-ordered route runs from ${esc(v)}'s payment into ${esc(a)} from ${hhmm(reach.since)} on. That is needed for the money to be there, not proof that it is.</p>`);
    for (const traced of ["traced_fifo", "traced_rolling"]) {
      const held = (run("MATCH (:Victim {id: $v})-[c:CLAIMS {rule: $rule}]->(:Account {id: $a}) RETURN c.amount AS amount", { v, a, rule: traced })[0] || {}).amount || 0;
      const label = traced === "traced_fifo" ? "first in, first out" : "rolling share";
      if (held) {
        parts.push(`<p>Traced (${label}), ${won(held)} of it is still there.</p>`);
      } else {
        // Where did it go? First what left this account, then any cash-out on the way here.
        const onward = run("MATCH (:Account {id: $a})-[c:CARRIED {rule: $rule, victim: $v}]->(d) RETURN d.id AS d, toString(c.at) AS at, c.amount AS amount ORDER BY at", { a, v, rule: traced });
        const outs = onward.length ? [] : run("MATCH (s:Account)-[c:CARRIED {rule: $rule, victim: $v}]->(o:Cashout) RETURN s.id AS s, o.id AS o, toString(c.at) AS at, c.amount AS amount ORDER BY at", { v, rule: traced });
        const elsewhere = onward.length ? [] : run("MATCH (:Victim {id: $v})-[c:CLAIMS {rule: $rule}]->(x:Account) RETURN x.id AS x, c.amount AS amount ORDER BY x", { v, rule: traced });
        const said = [
          ...onward.map((o) => `${short(o.amount)} left ${a} for ${o.d} at ${hhmm(o.at)}`),
          ...elsewhere.map((x) => `${short(x.amount)} of it stayed in ${x.x}`),
          ...outs.map((o) => `${short(o.amount)} left ${o.s} to ${o.o} at ${hhmm(o.at)}`),
        ].join("; ");
        parts.push(`<p>Traced (${label}), none of it is in ${esc(a)}${said ? ": " + esc(said) : ""}.</p>`);
      }
    }
  }
  parts.push(`<details><summary>Cypher used (${used.length})</summary><pre>${esc(used.join(";\n\n"))}</pre></details>`);
  $("why").innerHTML = parts.join("");
}

// ---------- events ----------

function drawEvents() {
  const evs = rows(
    "MATCH (s)-[e]->(d) WHERE type(e) IN ['SENT', 'MOVED', 'WITHDREW'] " +
    "RETURN e.seq AS seq, type(e) AS kind, s.id AS s, d.id AS d, toString(e.at) AS at, e.amount AS amount ORDER BY seq"
  );
  const verb = { SENT: "pays", MOVED: "moves money on to", WITHDREW: "cashes out to" };
  const more = evs.length > 40 ? evs.length - 15 : 0;
  if (more) evs.length = 15;
  $("events").innerHTML = evs.map((e) =>
    `<li><span class="t">${hhmm(e.at)}</span>${esc(e.s)} ${verb[e.kind]} ${esc(e.d)}: ${won(e.amount)}</li>`
  ).join("") + rows(
    "MATCH (a:Account)-[:FROZEN]->(f:Freeze) RETURN toString(f.at) AS at, collect(a.id) AS accounts ORDER BY at"
  ).map((f) => `<li><span class="t">${hhmm(f.at)}</span>${esc(f.accounts.sort().join(", "))} frozen.</li>`).join("") +
    (more ? `<li class="hint">… and ${more} more transfers before the freeze (ask the console for any of them).</li>` : "");
}

// ---------- console ----------

const PRESETS = {
  "Why does B get nothing from Y?":
    "MATCH (:Victim {id: 'B'})-[r:REACHES]->(a:Account)\nOPTIONAL MATCH (a)-[m:MOVED]->(:Account {id: 'Y'})\nRETURN a.id AS b_money_in, toString(r.since) AS since, toString(m.at) AS moved_to_y_at",
  "Where did E's money go?":
    "MATCH (s:Account)-[c:CARRIED {rule: 'traced_fifo', victim: 'E'}]->(o:Cashout)\nRETURN s.id AS account, o.id AS cashout, toString(c.at) AS at, c.amount AS amount",
  "Who is paid from Z, and is their money there?":
    "MATCH (v:Victim)-[c:CLAIMS]->(z:Account {id: 'Z'})\nOPTIONAL MATCH (v)-[r:REACHES]->(z)\nOPTIONAL MATCH (v)-[t:CLAIMS {rule: 'traced_rolling'}]->(z)\nRETURN c.rule AS rule, v.id AS victim, c.amount AS amount,\n       r IS NOT NULL AS route_exists, coalesce(t.amount, 0) AS traced_money\nORDER BY rule, victim",
  "Which accounts do two scams share?": SHARED_ACCOUNTS,
  "Settlement units": UNITS,
  "Reconcile every account (rolling share)":
    "MATCH (a:Account), (v:Victim)\nOPTIONAL MATCH (v)-[s:SENT]->(a)\nWITH a, v, coalesce(sum(s.amount), 0) AS sent\nOPTIONAL MATCH ()-[i:CARRIED {rule: 'traced_rolling', victim: v.id}]->(a)\nWITH a, v, sent, coalesce(sum(i.amount), 0) AS carried_in\nOPTIONAL MATCH (a)-[o:CARRIED {rule: 'traced_rolling', victim: v.id}]->()\nWITH a, v, sent, carried_in, coalesce(sum(o.amount), 0) AS carried_out\nOPTIONAL MATCH (v)-[c:CLAIMS {rule: 'traced_rolling'}]->(a)\nRETURN a.id AS account, v.id AS victim, sent, carried_in, carried_out,\n       coalesce(c.amount, 0) AS share, sent + carried_in - carried_out = coalesce(c.amount, 0) AS reconciles\nORDER BY account, victim",
};

// show the whole preset query, not just its first five lines
function setQuery(cypher) {
  $("query").value = cypher;
  $("query").rows = Math.max(5, cypher.split("\n").length + 1);
}

function setupConsole() {
  const box = $("presets");
  for (const [label, cypher] of Object.entries(PRESETS)) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.onclick = () => { setQuery(cypher); runConsole(); };
    box.appendChild(b);
  }
  setQuery(Object.values(PRESETS)[0]);
  $("run").onclick = runConsole;
  $("query").onkeydown = (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) runConsole(); };
  runConsole();
}

function runConsole() {
  const cypher = $("query").value;
  const t = $("result");
  if (/\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP)\b/i.test(cypher)) {
    t.innerHTML = `<tbody><tr><td class="err">This console is read-only. Reload the page to reset the graph.</td></tr></tbody>`;
    return;
  }
  try {
    const out = q(cypher);
    $("elapsed").textContent = `${out.rows.length} rows, ${out.elapsed_ms.toFixed(1)} ms in Relate`;
    const cols = out.columns;
    t.innerHTML = "<thead><tr>" + cols.map((c) => `<th>${esc(c)}</th>`).join("") + "</tr></thead><tbody>" +
      out.rows.map((r) => "<tr>" + cols.map((c) => `<td>${esc(typeof r[c] === "object" ? JSON.stringify(r[c]) : r[c])}</td>`).join("") + "</tr>").join("") +
      "</tbody>";
  } catch (err) {
    $("elapsed").textContent = "";
    t.innerHTML = `<tbody><tr><td class="err">${esc(err.message || err)}</td></tr></tbody>`;
  }
}

// ---------- start ----------

load()
  .then(setupConsole)
  .catch(fail);
