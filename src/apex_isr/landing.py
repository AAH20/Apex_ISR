"""Self-contained landing console served at ``GET /``.

The page is a single HTML document with inline CSS and JavaScript — no external
requests, fonts or CDNs — so it renders on an air-gapped network. It lists the
service's live capabilities (from ``service.get_info()``) and offers two small
forms that exercise the API from the browser: SGP4 propagation and CoT encoding.
"""

from __future__ import annotations

import html
from typing import Any

__all__ = ["render_landing"]

_ISS_LINE1 = "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927"
_ISS_LINE2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"

_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Apex ISR · v__VERSION__</title>
<style>
:root{color-scheme:light dark;--bg:#f4f6f9;--fg:#141821;--muted:#5b6676;--card:#ffffff;--border:#d8dfe9;--accent:#0a66d0;--accent-fg:#ffffff;--code:#0d1420;--code-fg:#d7e3f4;}
@media (prefers-color-scheme:dark){:root{--bg:#0b0f16;--fg:#e7edf5;--muted:#93a1b3;--card:#131a24;--border:#263243;--accent:#5aa9ff;--accent-fg:#07121f;--code:#070b11;--code-fg:#cfe0f3;}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:1080px;margin:0 auto;padding:36px 20px 56px}
.hero{display:flex;flex-wrap:wrap;gap:16px;justify-content:space-between;align-items:flex-start;margin-bottom:18px}
.eyebrow{margin:0 0 6px;text-transform:uppercase;letter-spacing:.12em;font-size:11px;font-weight:700;color:var(--accent)}
h1{margin:0 0 8px;font-size:32px;letter-spacing:-.02em}
.lede{margin:0;max-width:640px;color:var(--muted)}
.badges{display:flex;gap:8px;flex-wrap:wrap}
.badge{border:1px solid var(--border);border-radius:999px;padding:4px 10px;font-size:12px;color:var(--muted);background:var(--card)}
.links{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 22px}
.btn{display:inline-block;padding:7px 13px;border-radius:8px;border:1px solid var(--border);background:var(--card);color:var(--fg);text-decoration:none;font-size:13px;font-weight:600}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:18px;min-width:0}
.card h2{margin:0 0 4px;font-size:16px}
.hint{margin:0 0 12px;color:var(--muted);font-size:12.5px}
label{display:block;font-size:12px;font-weight:600;color:var(--muted);margin-bottom:10px}
input{width:100%;margin-top:4px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--bg);color:var(--fg);font:inherit}
input.mono,.result{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
input.mono{font-size:11.5px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:10px}
button{margin-top:2px;padding:9px 16px;border:0;border-radius:8px;background:var(--accent);color:var(--accent-fg);font-weight:700;font-size:13px;cursor:pointer}
button:hover{filter:brightness(1.08)}
.result{margin-top:12px;padding:10px;border-radius:8px;background:var(--code);color:var(--code-fg);font-size:12px;overflow:auto;max-height:340px;white-space:pre-wrap;word-break:break-word}
.result:empty{display:none}
.result table{border-collapse:collapse;font-size:11.5px;white-space:nowrap}
.result th,.result td{padding:4px 8px;border-bottom:1px solid #2a3648;text-align:right}
.result th:first-child,.result td:first-child{text-align:left}
.meta{margin:8px 0 0;color:#8ea3bd}
.list{margin:0;padding-left:18px;font-size:13px}
.list li{margin:4px 0}
.muted{color:var(--muted)}
footer{margin-top:26px;color:var(--muted);font-size:12px}
footer a{color:var(--accent);text-decoration:none}
@media (max-width:480px){h1{font-size:26px}.row{grid-template-columns:1fr}}
</style>
</head>
<body>
<main>
  <header class="hero">
    <div>
      <p class="eyebrow">Intelligence · Surveillance · Reconnaissance</p>
      <h1>Apex ISR</h1>
      <p class="lede">SGP4/SDP4 orbital propagation, conjunction screening, Cursor-on-Target output, multi-INT entity resolution and threat scoring — one HTTP API, CLI and MCP server.</p>
    </div>
    <div class="badges">
      <span class="badge">v__VERSION__</span>
      <span class="badge">__LICENSE__</span>
      <span class="badge">Vallado-validated SGP4</span>
    </div>
  </header>

  <nav class="links" aria-label="Service links">
    <a class="btn" href="/docs">Swagger UI</a>
    <a class="btn" href="/redoc">ReDoc</a>
    <a class="btn" href="/openapi.json">OpenAPI JSON</a>
    <a class="btn" href="/health">/health</a>
    <a class="btn" href="/v1/info">/v1/info</a>
  </nav>

  <section class="grid">
    <article class="card">
      <h2>SGP4 propagate</h2>
      <p class="hint"><code>POST /v1/propagate</code> — TLE pair and times since epoch (minutes, comma-separated).</p>
      <form id="propagate-form">
        <label>TLE line 1
          <input id="prop-line1" class="mono" value="__ISS_LINE1__" spellcheck="false" autocomplete="off" required>
        </label>
        <label>TLE line 2
          <input id="prop-line2" class="mono" value="__ISS_LINE2__" spellcheck="false" autocomplete="off" required>
        </label>
        <label>tsince (minutes)
          <input id="prop-minutes" value="0, 10, 20" inputmode="decimal">
        </label>
        <button type="submit">Propagate</button>
      </form>
      <div id="prop-result" class="result" aria-live="polite"></div>
    </article>

    <article class="card">
      <h2>Cursor-on-Target</h2>
      <p class="hint"><code>POST /v1/format/cot</code> — encode a track as a CoT v2.0 XML event.</p>
      <form id="cot-form">
        <div class="row">
          <label>UID <input id="cot-uid" value="TRK-1" required></label>
          <label>Callsign <input id="cot-callsign" value="EAGLE"></label>
        </div>
        <div class="row">
          <label>Latitude <input id="cot-lat" type="number" step="any" min="-90" max="90" value="30.0444" required></label>
          <label>Longitude <input id="cot-lon" type="number" step="any" min="-180" max="180" value="31.2357" required></label>
        </div>
        <button type="submit">Encode</button>
      </form>
      <div id="cot-result" class="result" aria-live="polite"></div>
    </article>

    <article class="card">
      <h2>Capabilities</h2>
      <ul class="list">__CAPABILITIES__</ul>
    </article>

    <article class="card">
      <h2>Not implemented</h2>
      <ul class="list muted">__NOT_IMPLEMENTED__</ul>
    </article>
  </section>

  <footer>
    <p>AGPL-3.0 · <a href="/openapi.json">OpenAPI</a> · <a href="/docs">docs</a> · <a href="/redoc">ReDoc</a> · <a href="/health">health</a></p>
  </footer>
</main>
<script>
(function () {
  'use strict';

  async function callApi(method, path, body) {
    var options = { method: method, headers: {} };
    if (body !== undefined) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    var response = await fetch(path, options);
    var text = await response.text();
    var data = null;
    try { data = JSON.parse(text); } catch (error) { data = null; }
    return { response: response, data: data, text: text };
  }

  var propagateForm = document.getElementById('propagate-form');
  propagateForm.addEventListener('submit', async function (event) {
    event.preventDefault();
    var out = document.getElementById('prop-result');
    out.textContent = 'Propagating…';
    var minutes = document.getElementById('prop-minutes').value.split(',')
      .map(function (part) { return parseFloat(part.trim()); })
      .filter(function (value) { return Number.isFinite(value); });
    try {
      var result = await callApi('POST', '/v1/propagate', {
        line1: document.getElementById('prop-line1').value.trim(),
        line2: document.getElementById('prop-line2').value.trim(),
        tsince_minutes: minutes
      });
      if (!result.response.ok || !result.data || !Array.isArray(result.data.states)) {
        out.textContent = 'HTTP ' + result.response.status + '\n\n' + result.text;
        return;
      }
      out.replaceChildren();
      var table = document.createElement('table');
      var head = table.insertRow();
      ['t (min)', 'x (km)', 'y (km)', 'z (km)', 'vx (km/s)', 'vy (km/s)', 'vz (km/s)'].forEach(function (label) {
        var cell = document.createElement('th');
        cell.textContent = label;
        head.appendChild(cell);
      });
      result.data.states.forEach(function (state) {
        var row = table.insertRow();
        var cells = [String(state.tsince_minutes)]
          .concat(state.position_km.map(function (value) { return Number(value).toFixed(3); }))
          .concat(state.velocity_km_s.map(function (value) { return Number(value).toFixed(5); }));
        cells.forEach(function (value) { row.insertCell().textContent = value; });
      });
      out.appendChild(table);
      var meta = document.createElement('p');
      meta.className = 'meta';
      meta.textContent = 'satellite ' + result.data.satellite_number + ' · frame ' + result.data.frame + ' · HTTP ' + result.response.status;
      out.appendChild(meta);
    } catch (error) {
      out.textContent = 'Request failed: ' + error;
    }
  });

  var cotForm = document.getElementById('cot-form');
  cotForm.addEventListener('submit', async function (event) {
    event.preventDefault();
    var out = document.getElementById('cot-result');
    out.textContent = 'Encoding…';
    try {
      var result = await callApi('POST', '/v1/format/cot', {
        uid: document.getElementById('cot-uid').value.trim(),
        lat: parseFloat(document.getElementById('cot-lat').value),
        lon: parseFloat(document.getElementById('cot-lon').value),
        callsign: document.getElementById('cot-callsign').value.trim() || undefined
      });
      out.textContent = 'HTTP ' + result.response.status + '\n\n' + (result.data && result.data.cot_xml ? result.data.cot_xml : result.text);
    } catch (error) {
      out.textContent = 'Request failed: ' + error;
    }
  });
})();
</script>
</body>
</html>
"""


def _escape(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render_landing(info: dict[str, Any]) -> str:
    """Render the landing console HTML from a ``service.get_info()`` mapping."""
    capabilities = "".join(f"<li>{_escape(item)}</li>" for item in info.get("capabilities", []))
    not_implemented = "".join(f"<li>{_escape(item)}</li>" for item in info.get("not_implemented", []))
    page = _TEMPLATE
    replacements = {
        "__VERSION__": _escape(info.get("version", "unknown")),
        "__LICENSE__": _escape(info.get("license", "")),
        "__CAPABILITIES__": capabilities,
        "__NOT_IMPLEMENTED__": not_implemented,
        "__ISS_LINE1__": _escape(_ISS_LINE1),
        "__ISS_LINE2__": _escape(_ISS_LINE2),
    }
    for token, value in replacements.items():
        page = page.replace(token, value)
    return page
