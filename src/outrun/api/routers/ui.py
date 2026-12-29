# ruff: noqa: E501
"""Lightweight interactive read-only web console for trying Outrun's autonomous intelligence."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(include_in_schema=False)

CONSOLE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Outrun — Autonomous Financial &amp; Event Intelligence</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #131a2e;
      --panel-2: #1a233d;
      --border: #273355;
      --text: #e6ecf8;
      --muted: #93a3c7;
      --accent: #38bdf8;
      --green: #34d399;
      --amber: #fbbf24;
      --red: #f87171;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    header {
      border-bottom: 1px solid var(--border);
      padding: 16px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      background: #0e1427;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--green); box-shadow: 0 0 10px var(--green); }
    .brand h1 { margin: 0; font-size: 18px; letter-spacing: 0.4px; }
    .brand span { font-size: 12px; color: var(--muted); }
    .nav-links a {
      color: var(--accent);
      text-decoration: none;
      margin-left: 16px;
      font-size: 13px;
    }
    main { max-width: 1280px; margin: 0 auto; padding: 20px 24px 48px; display: grid; gap: 20px; }
    .stats-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
    }
    .stat {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }
    .stat .label { font-size: 11px; text-transform: uppercase; color: var(--muted); letter-spacing: 0.5px; }
    .stat .value { font-size: 22px; font-weight: 700; margin-top: 4px; }
    .panel {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px;
    }
    .panel h2 {
      margin: 0 0 12px;
      font-size: 15px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .query-bar { display: flex; gap: 10px; }
    .query-bar input {
      flex: 1;
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 11px 14px;
      border-radius: 8px;
      font-size: 14px;
    }
    button {
      background: var(--accent);
      color: #061224;
      border: none;
      border-radius: 8px;
      padding: 9px 16px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
    }
    button.secondary {
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--border);
    }
    button.small { padding: 4px 10px; font-size: 12px; }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
    .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .chip {
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 12px;
      cursor: pointer;
    }
    .chip:hover { color: var(--text); border-color: var(--accent); }
    .answer-box {
      margin-top: 16px;
      background: #0d1324;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
      display: none;
    }
    .section-title {
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.6px;
      color: var(--muted);
      margin: 14px 0 6px;
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
    }
    .b-ok { background: rgba(52, 211, 153, 0.16); color: var(--green); }
    .b-warn { background: rgba(251, 191, 36, 0.16); color: var(--amber); }
    .b-err { background: rgba(248, 113, 113, 0.16); color: var(--red); }
    .b-info { background: rgba(56, 189, 248, 0.16); color: var(--accent); }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 20px; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { font-size: 11px; text-transform: uppercase; color: var(--muted); font-weight: 600; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
    .muted { color: var(--muted); }
    ul.clean { margin: 4px 0; padding-left: 18px; }
    ul.clean li { margin-bottom: 5px; font-size: 13px; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="dot" id="worker-dot"></div>
      <div>
        <h1>OUTRUN — Autonomous Intelligence Runtime</h1>
        <span id="runtime-subtitle">Loading autonomous runtime telemetry...</span>
      </div>
    </div>
    <div class="nav-links">
      <a href="/docs" target="_blank">OpenAPI Docs</a>
      <a href="/api/v1/runtime/status" target="_blank">Runtime JSON</a>
      <a href="/health" target="_blank">Health</a>
    </div>
  </header>

  <main>
    <div class="stats-grid" id="stats-grid"></div>

    <section class="panel">
      <h2>
        <span>Natural-Language Financial Intelligence Query</span>
        <span class="badge b-info">Read-Only &middot; Evidence-Grounded</span>
      </h2>
      <form class="query-bar" id="query-form">
        <input id="question-input" type="text" placeholder="Ask Outrun about markets, gold, Bitcoin, NVIDIA, unusual activity, or central bank events..." value="What happened in global markets today?" />
        <button type="submit" id="ask-btn">Investigate</button>
      </form>
      <div class="chips">
        <span class="chip" data-q="What happened in global markets today?">What happened in global markets today?</span>
        <span class="chip" data-q="What is happening with gold?">What is happening with gold?</span>
        <span class="chip" data-q="Why is Bitcoin moving?">Why is Bitcoin moving?</span>
        <span class="chip" data-q="Which assets are showing unusual activity?">Which assets are showing unusual activity?</span>
        <span class="chip" data-q="What could the latest economic event affect?">What could the latest economic event affect?</span>
        <span class="chip" data-q="Why is NVIDIA moving?">Why is NVIDIA moving?</span>
      </div>
      <div class="answer-box" id="answer-box"></div>
    </section>

    <div class="two-col">
      <section class="panel">
        <h2>
          <span>Live Market Snapshots &amp; Cross-Venue Spreads</span>
          <button class="secondary small" id="refresh-btn">Refresh</button>
        </h2>
        <div id="markets-container" class="muted">Loading live observations...</div>
      </section>

      <section class="panel">
        <h2>
          <span>Ingested Central Bank &amp; Global Events</span>
          <span class="badge b-ok">Auto-Analyzed</span>
        </h2>
        <div id="events-container" class="muted">Loading events...</div>
      </section>
    </div>

    <section class="panel">
      <h2>
        <span>Autonomous Ingestion Jobs &amp; Source Health</span>
        <button class="secondary small" id="run-cycle-btn">Run Due Jobs Now</button>
      </h2>
      <div id="jobs-container" class="muted">Loading jobs...</div>
    </section>

    <section class="panel">
      <h2>
        <span>Automatic Entity Discovery &amp; Reconciliation Log</span>
        <span class="badge b-info" id="discovery-badge">Loading</span>
      </h2>
      <div id="discovery-container" class="muted">Loading discoveries...</div>
    </section>
  </main>

  <script>
    const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

    function statusBadge(st) {
      if (st === "succeeded" || st === "auto_created" || st === "matched_existing" || st === "approved") return `<span class="badge b-ok">${esc(st)}</span>`;
      if (st === "credentials_required" || st === "needs_review" || st === "degraded" || st === "running") return `<span class="badge b-warn">${esc(st)}</span>`;
      if (st === "failed" || st === "rejected") return `<span class="badge b-err">${esc(st)}</span>`;
      return `<span class="badge b-info">${esc(st)}</span>`;
    }

    async function askQuestion(question, eventId = null) {
      const box = document.getElementById("answer-box");
      const btn = document.getElementById("ask-btn");
      btn.disabled = true;
      box.style.display = "block";
      box.innerHTML = `<span class="muted">Retrieving verified observations, spreads, events, and transmission hypotheses...</span>`;
      try {
        const res = await fetch("/api/v1/intelligence/query", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question, event_id: eventId }),
        });
        const data = await res.json();
        const factsHtml = (data.verified_facts || []).length
          ? `<ul class="clean">${data.verified_facts.slice(0, 8).map(f => `<li>${esc(f.headline || JSON.stringify(f))}</li>`).join("")}</ul>`
          : `<div class="muted">No live verified observations stored yet for this query.</div>`;
        const hypHtml = (data.hypotheses || []).length
          ? `<ul class="clean">${data.hypotheses.slice(0, 6).map(h => `<li>${statusBadge(h.epistemic_status || "hypothesis")} ${esc(h.summary || h.transmission_mechanism || JSON.stringify(h))}</li>`).join("")}</ul>`
          : `<div class="muted">No additional hypotheses recorded.</div>`;
        const uncHtml = (data.uncertainties || []).length
          ? `<ul class="clean">${data.uncertainties.map(u => `<li class="muted">${esc(u)}</li>`).join("")}</ul>`
          : `<div class="muted">None flagged.</div>`;
        const srcHtml = (data.sources || []).length
          ? data.sources.map(s => `<span class="badge b-info mono" style="margin-right:6px;">${esc(s)}</span>`).join("")
          : `<span class="muted">None</span>`;
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong>${esc(data.question)}</strong>
            <span class="mono muted">${esc(data.analysis_id)} &middot; intent=${esc(data.intent)}</span>
          </div>
          <p style="margin:10px 0 4px;font-size:14px;">${esc(data.answer)}</p>
          <div class="section-title">Verified Facts &amp; Observations (${(data.verified_facts || []).length})</div>
          ${factsHtml}
          <div class="section-title">Analytical Hypotheses &amp; Spreads (${(data.hypotheses || []).length})</div>
          ${hypHtml}
          <div class="section-title">Uncertainties &amp; Data Gaps</div>
          ${uncHtml}
          <div class="section-title">Cited Sources</div>
          <div>${srcHtml}</div>
        `;
      } catch (err) {
        box.innerHTML = `<span class="badge b-err">Query failed</span> ${esc(err)}`;
      } finally {
        btn.disabled = false;
      }
    }

    async function loadDashboard() {
      const [statusRes, anomaliesRes, eventsRes, jobsRes, discRes] = await Promise.all([
        fetch("/api/v1/runtime/status").then(r => r.json()),
        fetch("/api/v1/intelligence/anomalies").then(r => r.json()),
        fetch("/api/v1/events?limit=8&include_test_fixtures=false").then(r => r.json()),
        fetch("/api/v1/runtime/jobs").then(r => r.json()),
        fetch("/api/v1/discovery/candidates?limit=12").then(r => r.json()),
      ]);

      const c = statusRes.registry_counts;
      const w = statusRes.worker;
      document.getElementById("runtime-subtitle").textContent =
        `Worker: ${w.worker_running ? "AUTONOMOUSLY RUNNING" : "IDLE"} | Cycles: ${w.cycles_completed || 0} | Native Stats: ${statusRes.native_stats_backend.toUpperCase()}`;
      document.getElementById("worker-dot").style.background = w.worker_running ? "var(--green)" : "var(--amber)";

      document.getElementById("stats-grid").innerHTML = [
        ["Canonical Assets", c.assets],
        ["Markets", c.markets],
        ["Live Observations", c.live_observations],
        ["Global Events", c.events],
        ["Discoveries", c.discovery_candidates],
        ["Traceable Analyses", c.analyses],
      ].map(([lbl, val]) => `<div class="stat"><div class="label">${lbl}</div><div class="value">${val}</div></div>`).join("");

      const snaps = anomaliesRes.snapshots || [];
      const spreads = anomaliesRes.cross_venue_spreads || [];
      const macros = anomaliesRes.macro_benchmarks || [];
      let mHtml = "";
      if (snaps.length) {
        mHtml += `<table><thead><tr><th>Market</th><th>Price</th><th>24h</th><th>Source</th></tr></thead><tbody>`;
        for (const s of snaps) {
          const mv = s.pct_change_24h === null ? "—" : `${s.pct_change_24h >= 0 ? "+" : ""}${s.pct_change_24h.toFixed(2)}%`;
          mHtml += `<tr><td class="mono">${esc(s.market_id)}</td><td class="mono">${esc(Number(s.last_price).toLocaleString(undefined, {maximumFractionDigits: 4}))} ${esc(s.quote_currency)}</td><td class="mono">${mv}</td><td class="mono muted">${esc(s.source_id)}</td></tr>`;
        }
        mHtml += `</tbody></table>`;
      } else {
        mHtml += `<div class="muted">Waiting for first live ingestion cycle...</div>`;
      }
      if (spreads.length) {
        mHtml += `<div class="section-title">Cross-Venue Spreads</div><ul class="clean">`;
        for (const sp of spreads) {
          mHtml += `<li class="mono">${esc(sp.instrument_id)}: ${sp.spread_bps} bps (${esc(sp.low_venue)} ${esc(sp.low_price)} vs ${esc(sp.high_venue)} ${esc(sp.high_price)})</li>`;
        }
        mHtml += `</ul>`;
      }
      if (macros.length) {
        mHtml += `<div class="section-title">Official Sovereign &amp; Macro Benchmarks</div><ul class="clean">`;
        for (const m of macros) {
          mHtml += `<li class="mono">${esc(m.asset_name)}: ${esc(m.value)} ${esc(m.unit || "")} (${esc(m.source_id)})</li>`;
        }
        mHtml += `</ul>`;
      }
      document.getElementById("markets-container").innerHTML = mHtml;

      const evs = eventsRes.items || [];
      if (evs.length) {
        document.getElementById("events-container").innerHTML = `<table><thead><tr><th>Event</th><th>Category</th><th>Action</th></tr></thead><tbody>` +
          evs.map(e => `<tr><td><div><strong>${esc(e.title)}</strong></div><div class="muted mono">${esc(e.occurred_at.slice(0,10))} &middot; ${esc(e.region || "Global")} &middot; ${e.entities.length} linked entities</div></td><td>${statusBadge(e.category)}</td><td><button class="secondary small" onclick="askQuestion('What could this economic event affect?', '${esc(e.id)}')">Analyze</button></td></tr>`).join("") +
          `</tbody></table>`;
      } else {
        document.getElementById("events-container").innerHTML = `<div class="muted">No live events ingested yet.</div>`;
      }

      document.getElementById("jobs-container").innerHTML = `<table><thead><tr><th>Job ID</th><th>Status</th><th>Interval</th><th>Runs / Fails</th><th>Last Success</th><th>Action</th></tr></thead><tbody>` +
        jobsRes.map(j => `<tr><td class="mono">${esc(j.id)}<div class="muted">${esc(j.description || "")}</div></td><td>${statusBadge(j.status)}${j.last_error ? `<div class="muted mono" style="max-width:240px;overflow:hidden;text-overflow:ellipsis;">${esc(j.last_error)}</div>` : ""}</td><td class="mono">${j.interval_seconds}s</td><td class="mono">${j.total_runs} / ${j.total_failures}</td><td class="mono muted">${j.last_success_at ? esc(j.last_success_at.slice(0, 19).replace("T", " ")) + "Z" : "—"}</td><td><button class="secondary small" ${j.credentials_configured ? "" : "disabled"} onclick="triggerJob('${esc(j.id)}')">Run</button></td></tr>`).join("") +
        `</tbody></table>`;

      document.getElementById("discovery-badge").textContent = `${discRes.total} total`;
      const cands = discRes.items || [];
      if (cands.length) {
        document.getElementById("discovery-container").innerHTML = `<table><thead><tr><th>Source</th><th>Type</th><th>Name</th><th>Status</th><th>Canonical ID</th></tr></thead><tbody>` +
          cands.map(d => `<tr><td class="mono muted">${esc(d.source_id)}</td><td class="mono">${esc(d.entity_type)}</td><td>${esc(d.proposed_name)}${d.ambiguity_reason ? `<div class="muted">${esc(d.ambiguity_reason)}</div>` : ""}</td><td>${statusBadge(d.resolution_status)}</td><td class="mono">${esc(d.resolved_entity_id || d.proposed_canonical_id)}</td></tr>`).join("") +
          `</tbody></table>`;
      } else {
        document.getElementById("discovery-container").innerHTML = `<div class="muted">No entity discoveries recorded yet.</div>`;
      }
    }

    async function triggerJob(jobId) {
      await fetch(`/api/v1/runtime/jobs/${encodeURIComponent(jobId)}/run`, { method: "POST" });
      await loadDashboard();
    }

    document.getElementById("query-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const q = document.getElementById("question-input").value.trim();
      if (q) askQuestion(q);
    });
    document.querySelectorAll(".chip").forEach(el => {
      el.addEventListener("click", () => {
        const q = el.getAttribute("data-q");
        document.getElementById("question-input").value = q;
        askQuestion(q);
      });
    });
    document.getElementById("refresh-btn").addEventListener("click", loadDashboard);
    document.getElementById("run-cycle-btn").addEventListener("click", async () => {
      await fetch("/api/v1/runtime/run-cycle", { method: "POST" });
      await loadDashboard();
    });

    loadDashboard();
    setInterval(loadDashboard, 20000);
  </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
def intelligence_console() -> HTMLResponse:
    return HTMLResponse(content=CONSOLE_HTML)
