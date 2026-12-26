// Headless-Chrome UI smoke test for the Apex ISR console.
//
// Usage: node scripts/ui_smoke.mjs [baseUrl] [--shots <dir>]
//   baseUrl defaults to http://127.0.0.1:8000
//   screenshots default to <tmpdir>/apex-isr-ui-shots (override with UI_SHOTS)
//   Chrome/Chromium path override: CHROME_PATH
//
// Requires Node >= 22 (global WebSocket) and a local Chrome/Chromium. No npm
// dependencies: it talks to Chrome DevTools Protocol directly.
//
// Covers: boot, health pill, globe pixels + live layer overlays (plot, layer
// toggle, click-to-inspect), cursor coordinate readout, Live activity filters + selection, timeline transport + target UTC + theater presets, expanded globe + measure tool + shortcut sheet, catalog search/filter/select, screening + CDM KVN,
// threat presets, entity resolution, CoT encoding, API reference + console,
// command palette (objects + live features), horizontal-overflow gate at
// 320/390/768/1024/1440/1920 across all ten views, buyer-fit/growth checks, and JS error capture.

import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

function parseArgs(argv) {
  let base = 'http://127.0.0.1:8000';
  let shots = process.env.UI_SHOTS || join(tmpdir(), 'apex-isr-ui-shots');
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--shots') shots = argv[++i];
    else if (!argv[i].startsWith('--')) base = argv[i];
  }
  return { base, shots };
}

const { base: BASE, shots: SHOTS } = parseArgs(process.argv.slice(2));
const PORT = Number(process.env.UI_CDP_PORT || 9339);
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);
const CHROME = CHROME_CANDIDATES.find((candidate) => existsSync(candidate));
if (!CHROME) {
  console.error('ui_smoke: no Chrome/Chromium found; set CHROME_PATH');
  process.exit(2);
}
mkdirSync(SHOTS, { recursive: true });
const PROFILE = mkdtempSync(join(tmpdir(), 'apex-ui-smoke-'));

const chrome = spawn(
  CHROME,
  [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--hide-scrollbars',
    '--disable-extensions',
    '--mute-audio',
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${PROFILE}`,
    '--window-size=1440,1080',
    'about:blank',
  ],
  { stdio: 'ignore' },
);

let ws = null;
let nextId = 1;
const pending = new Map();
const errors = [];

async function connect() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const list = await res.json();
      const page = list.find((target) => target.type === 'page');
      if (page) {
        ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((resolve, reject) => {
          ws.onopen = resolve;
          ws.onerror = reject;
        });
        ws.onmessage = (event) => {
          const msg = JSON.parse(event.data);
          if (msg.id && pending.has(msg.id)) {
            const { resolve, reject } = pending.get(msg.id);
            pending.delete(msg.id);
            if (msg.error) reject(new Error(JSON.stringify(msg.error)));
            else resolve(msg.result);
          } else if (msg.method === 'Runtime.exceptionThrown') {
            const details = msg.params.exceptionDetails;
            errors.push(`EXCEPTION: ${details.text} ${details.exception?.description || ''}`);
          } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
            errors.push(`CONSOLE: ${msg.params.args.map((a) => a.value ?? a.description).join(' ')}`);
          } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
            errors.push(`LOG: ${msg.params.entry.text}`);
          }
        };
        return;
      }
    } catch {
      /* Chrome not ready yet */
    }
    await sleep(250);
  }
  throw new Error('Chrome did not expose a page target');
}

function send(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(expression) {
  const result = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) {
    const details = result.exceptionDetails;
    throw new Error(`eval failed: ${details.text} ${details.exception?.description || ''}`);
  }
  return result.result.value;
}

async function waitFor(expression, label, timeout = 20000) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    try {
      if (await evaluate(expression)) return true;
    } catch {
      /* page may be navigating */
    }
    await sleep(150);
  }
  throw new Error(`timeout waiting for ${label}`);
}

async function shot(name) {
  const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  writeFileSync(join(SHOTS, `${name}.png`), Buffer.from(result.data, 'base64'));
}

async function setViewport(width, height) {
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 640 });
}

async function clickView(view) {
  await evaluate(`document.querySelector('.nav-btn[data-view="${view}"]').click(); true`);
  await waitFor(`!document.getElementById('view-${view}').hidden`, `view ${view}`);
}

const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok: Boolean(ok), detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ` — ${detail}` : ''}`);
}

const layoutProbe = `(() => {
  const vw = document.documentElement.clientWidth;
  const offenders = [];
  for (const el of document.querySelectorAll('body *')) {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 1 || rect.height <= 1) continue;
    let scrollable = false;
    for (let node = el; node && node !== document.body; node = node.parentElement) {
      const s = getComputedStyle(node);
      if ((s.overflowX === 'auto' || s.overflowX === 'scroll') && node.scrollWidth > node.clientWidth + 1) { scrollable = true; break; }
    }
    if (scrollable) continue;
    const name = el.tagName + '.' + String(el.className || '').split(' ').join('.');
    if (rect.right > vw + 1.5) offenders.push(name + ' right=' + Math.round(rect.right) + ' vw=' + vw);
    if (rect.left < -1.5) offenders.push(name + ' left=' + Math.round(rect.left));
    if (style.overflowX === 'hidden' && el.scrollWidth > el.clientWidth + 2 && el.clientWidth > 2) {
      offenders.push('CLIP ' + name + ' sw=' + el.scrollWidth + ' cw=' + el.clientWidth);
    }
  }
  return offenders.slice(0, 12);
})()`;

try {
  await connect();
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Log.enable');
  await setViewport(1440, 1080);
  await send('Page.navigate', { url: `${BASE}/` });
  await waitFor("document.readyState === 'complete'", 'load');
  await waitFor("document.getElementById('tile-objects').textContent === '16'", 'catalog tile', 25000);
  await waitFor("document.getElementById('cdm-badge').textContent === 'CDM ready'", 'initial CDM', 30000);
  check('overview boots, catalog loads, screening + CDM complete', true);
  check('api status online', (await evaluate("document.getElementById('api-status-text').textContent")).includes('online'));
  check(
    'globe canvas has drawn pixels',
    await evaluate(
      "(() => { const c = document.getElementById('globe'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++; return n > 20000; })()"
    )
  );
  await waitFor(
    "['count-globe-hazards', 'count-globe-conflicts', 'count-globe-aircraft'].every((id) => /^[0-9]+$/.test(document.getElementById(id).textContent))",
    'globe live layers',
    60000
  );
  const layerCounts = await evaluate(
    "`hazards ${document.getElementById('count-globe-hazards').textContent} · conflicts ${document.getElementById('count-globe-conflicts').textContent} · aircraft ${document.getElementById('count-globe-aircraft').textContent}`"
  );
  check(
    'globe live layers plot hazards, conflicts and aircraft',
    await evaluate(
      "['count-globe-hazards', 'count-globe-conflicts', 'count-globe-aircraft'].every((id) => Number(document.getElementById(id).textContent) >= 1)"
    ),
    layerCounts
  );
  check(
    'globe live layer status is healthy',
    await evaluate(
      "document.getElementById('globe-layers-status').textContent.includes('updated') && !document.getElementById('globe-layers-status').classList.contains('is-warn')"
    ),
    await evaluate("document.getElementById('globe-layers-status').textContent")
  );
  await evaluate("document.getElementById('layer-aircraft').click(); true");
  check(
    'globe layer toggle hides aircraft and marks count off',
    await evaluate(
      "document.getElementById('count-globe-aircraft').textContent === 'off' && !document.getElementById('layer-aircraft').checked"
    )
  );
  await evaluate("document.getElementById('layer-aircraft').click(); true");
  await waitFor(
    "/^[0-9]+$/.test(document.getElementById('count-globe-aircraft').textContent) && document.getElementById('layer-aircraft').checked",
    'aircraft layer restored',
    15000
  );
  await waitFor("document.querySelectorAll('#live-activity-list .activity-item').length >= 1", 'live activity ranked', 10000);
  check(
    'live activity ranks top features',
    await evaluate(
      "document.getElementById('live-activity-summary').textContent.includes('top') && document.querySelectorAll('#live-activity-list .activity-item').length >= 1 && !!document.querySelector('#live-activity-list .activity-item .activity-title').textContent"
    ),
    await evaluate(
      "document.getElementById('live-activity-summary').textContent + ' · ' + document.querySelector('#live-activity-list .activity-item .activity-title').textContent"
    )
  );
  await evaluate("document.querySelector('.activity-filter[data-activity-filter=\"aircraft\"]').click(); true");
  check(
    'activity Aircraft filter shows only aircraft',
    await evaluate(
      "document.querySelector('.activity-filter[data-activity-filter=\"aircraft\"]').getAttribute('aria-pressed') === 'true' && document.querySelectorAll('#live-activity-list .activity-item').length >= 1 && document.querySelectorAll('#live-activity-list .activity-item:not([data-kind=\"aircraft\"])').length === 0"
    ),
    await evaluate("document.getElementById('live-activity-summary').textContent")
  );
  const filterCounts = await evaluate(
    "['all', 'hazard', 'conflict', 'aircraft'].map((k) => k + ' ' + document.getElementById('activity-count-' + k).textContent).join(' · ')"
  );
  check(
    'activity filter counts match layers',
    await evaluate(
      "['all', 'hazard', 'conflict', 'aircraft'].every((k) => /^[0-9]+$/.test(document.getElementById('activity-count-' + k).textContent))"
    ),
    filterCounts
  );
  await evaluate("document.querySelector('.activity-filter[data-activity-filter=\"all\"]').click(); true");
  await shot('01-overview-1440');

  const eventsPayload = await (await fetch(`${BASE}/v1/live/events?limit=15`)).json();
  const DEG = Math.PI / 180;
  const LAT0 = 16 * DEG;
  const LON0 = 20;
  await evaluate("document.getElementById('globe').scrollIntoView({ block: 'center' }); true");
  await sleep(180);
  const globeRect = await evaluate(
    "(() => { const r = document.getElementById('globe').getBoundingClientRect(); return { left: r.left, top: r.top, width: r.width, height: r.height }; })()"
  );
  function projectOverlay(lat, lon) {
    const la = lat * DEG;
    const dl = (lon - LON0) * DEG;
    const cosC = Math.sin(LAT0) * Math.sin(la) + Math.cos(LAT0) * Math.cos(la) * Math.cos(dl);
    const x = Math.cos(la) * Math.sin(dl);
    const y = Math.cos(LAT0) * Math.sin(la) - Math.sin(LAT0) * Math.cos(la) * Math.cos(dl);
    const radius = globeRect.width * 0.38;
    return { x: globeRect.left + globeRect.width / 2 + x * radius, y: globeRect.top + globeRect.height / 2 - y * radius, visible: cosC > 0.25 };
  }
  const conflictTargets = (eventsPayload.conflicts || [])
    .filter((item) => Number.isFinite(Number(item.latitude)) && Number.isFinite(Number(item.longitude)))
    .map((item) => ({ item, point: projectOverlay(Number(item.latitude), Number(item.longitude)) }))
    .filter((entry) => entry.point.visible);
  if (conflictTargets.length && globeRect.top < 1000) {
    const target = conflictTargets[0];
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: target.point.x, y: target.point.y, button: 'none' });
    await sleep(100);
    const cursorReadout = await evaluate("document.getElementById('globe-coords').textContent");
    const cursorMatch = cursorReadout.match(/([0-9.]+)°([NS]) · ([0-9.]+)°([EW])/);
    const gotLat = cursorMatch ? (cursorMatch[2] === 'N' ? 1 : -1) * Number(cursorMatch[1]) : NaN;
    const gotLon = cursorMatch ? (cursorMatch[4] === 'E' ? 1 : -1) * Number(cursorMatch[3]) : NaN;
    check(
      'globe cursor readout matches pointer lat/lon',
      Boolean(cursorMatch) && Math.abs(gotLat - Number(target.item.latitude)) < 0.5 && Math.abs(gotLon - Number(target.item.longitude)) < 0.5,
      `${cursorReadout} vs ${target.item.name} (${target.item.latitude}, ${target.item.longitude})`
    );
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: target.point.x, y: target.point.y, button: 'left', buttons: 1, clickCount: 1 });
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: target.point.x, y: target.point.y, button: 'left', buttons: 0, clickCount: 1 });
    await waitFor("!document.getElementById('overlay-detail').hidden", 'overlay inspector', 5000);
    check(
      'globe overlay click opens live feature inspector',
      await evaluate(
        "document.querySelector('#overlay-detail [data-overlay-nav]') !== null && ['HAZARD', 'CONFLICT', 'AIRCRAFT'].includes(document.getElementById('inspector-badge').textContent)"
      ),
      await evaluate(
        "document.getElementById('inspector-badge').textContent + ' · ' + document.querySelector('#overlay-detail .inspector-title').textContent"
      )
    );
    await shot('01b-overview-feature-1440');
  } else {
    check('globe overlay click opens live feature inspector', false, 'no visible conflict overlay was clickable');
  }
  await evaluate("document.querySelector('#live-activity-list .activity-item').click(); true");
  await waitFor(
    "!document.getElementById('overlay-detail').hidden && document.querySelectorAll('#live-activity-list .activity-item[aria-pressed=\"true\"]').length === 1",
    'live activity select',
    5000
  );
  check(
    'live activity row selects feature + inspector',
    await evaluate(
      "document.querySelector('#live-activity-list .activity-item[aria-pressed=\"true\"]').dataset.overlayKey !== '' && ['HAZARD', 'CONFLICT', 'AIRCRAFT'].includes(document.getElementById('inspector-badge').textContent)"
    ),
    await evaluate(
      "document.querySelector('#live-activity-list .activity-item[aria-pressed=\"true\"] .activity-title').textContent + ' · ' + document.getElementById('inspector-badge').textContent"
    )
  );
  await evaluate("window.scrollTo(0, 0); true");
  await sleep(120);

  await evaluate("document.getElementById('time-now').click(); true");
  await evaluate("document.getElementById('time-forward').click(); true");
  check(
    'timeline step +15 advances offset',
    (await evaluate("document.getElementById('time-offset-out').textContent")) === 'T+15 min',
    await evaluate("document.getElementById('time-offset-out').textContent")
  );
  const timeSubtitle = await evaluate("document.getElementById('globe-sub').textContent");
  check(
    'timeline subtitle shows target UTC',
    /T\+15 min · \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC/.test(timeSubtitle),
    timeSubtitle
  );
  await evaluate("document.getElementById('time-back').click(); true");
  check(
    'timeline step -15 returns to T+0',
    (await evaluate("document.getElementById('time-offset-out').textContent")) === 'T+0 min'
  );
  await evaluate("document.getElementById('time-play').click(); true");
  await waitFor("document.getElementById('time-play').getAttribute('aria-pressed') === 'true'", 'timeline playing');
  await sleep(1600);
  const playedOffset = await evaluate("document.getElementById('time-offset-out').textContent");
  check('timeline playback advances the picture', playedOffset !== 'T+0 min' && playedOffset.startsWith('T+'), playedOffset);
  await evaluate("document.getElementById('time-play').click(); true");
  await waitFor("document.getElementById('time-play').getAttribute('aria-pressed') === 'false'", 'timeline paused');
  await evaluate("document.getElementById('time-now').click(); true");
  await sleep(150);
  check(
    'timeline Now resets to T+0',
    (await evaluate("document.getElementById('time-offset-out').textContent")) === 'T+0 min'
  );
  await evaluate("document.querySelector('.theater-btn[data-theater=\"europe\"]').click(); true");
  check(
    'theater preset sets Europe active',
    await evaluate(
      "document.querySelector('.theater-btn[data-theater=\"europe\"]').getAttribute('aria-pressed') === 'true' && document.querySelector('.theater-btn[data-theater=\"global\"]').getAttribute('aria-pressed') === 'false'"
    )
  );
  await evaluate("document.getElementById('globe-reset').click(); true");
  check(
    'reset view restores Global theater',
    await evaluate("document.querySelector('.theater-btn[data-theater=\"global\"]').getAttribute('aria-pressed') === 'true'")
  );

  await evaluate("document.getElementById('globe-expand').click(); true");
  await waitFor(
    "document.getElementById('globe-panel').classList.contains('globe-panel--expanded') && document.getElementById('globe-expand').getAttribute('aria-pressed') === 'true'",
    'globe expanded',
    5000
  );
  await sleep(200);
  const expanded = await evaluate(
    "(() => { const p = document.getElementById('globe-panel'); const r = p.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), vw: window.innerWidth, vh: window.innerHeight, inert: document.querySelector('.topbar').hasAttribute('inert'), role: p.getAttribute('role'), bodyLocked: document.body.classList.contains('globe-expanded') }; })()"
  );
  check(
    'globe expand fills viewport and isolates background',
    expanded.w === expanded.vw && expanded.h === expanded.vh && expanded.inert && expanded.role === 'dialog' && expanded.bodyLocked,
    JSON.stringify(expanded)
  );
  await shot('01c-globe-expanded-1440');
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); true");
  await waitFor(
    "!document.getElementById('globe-panel').classList.contains('globe-panel--expanded') && !document.querySelector('.topbar').hasAttribute('inert')",
    'globe collapsed',
    5000
  );
  check(
    'Escape collapses globe and restores console',
    await evaluate(
      "document.getElementById('globe-expand').getAttribute('aria-pressed') === 'false' && !document.body.classList.contains('globe-expanded') && !document.getElementById('globe-panel').hasAttribute('role')"
    ),
    'collapsed, background interactive'
  );
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'f', bubbles: true })); true");
  await waitFor(
    "document.getElementById('globe-panel').classList.contains('globe-panel--expanded')",
    'F expands globe',
    5000
  );
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'f', bubbles: true })); true");
  await waitFor(
    "!document.getElementById('globe-panel').classList.contains('globe-panel--expanded')",
    'F collapses globe',
    5000
  );
  check('F shortcut toggles expanded globe', true, 'expanded → collapsed');
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: '?', bubbles: true })); true");
  await waitFor("document.getElementById('shortcuts').open", 'shortcuts dialog', 5000);
  check(
    'shortcuts sheet opens from ? with key rows',
    await evaluate(
      "document.querySelectorAll('#shortcuts .shortcuts-row').length === 9 && document.getElementById('shortcuts-title').textContent.includes('Keyboard shortcuts')"
    ),
    await evaluate("document.querySelectorAll('#shortcuts .shortcuts-row').length + ' rows'")
  );
  await shot('01d-shortcuts-1440');
  await evaluate("document.getElementById('shortcuts-close').click(); true");
  await waitFor("!document.getElementById('shortcuts').open", 'shortcuts closed', 5000);

  await evaluate("document.getElementById('globe').scrollIntoView({ block: 'center' }); true");
  await sleep(220);
  const measureRect = await evaluate(
    "(() => { const r = document.getElementById('globe').getBoundingClientRect(); return { left: r.left, top: r.top, width: r.width, height: r.height }; })()"
  );
  function projectForMeasure(lat, lon) {
    const la = lat * DEG;
    const dl = (lon - LON0) * DEG;
    const x = Math.cos(la) * Math.sin(dl);
    const y = Math.cos(LAT0) * Math.sin(la) - Math.sin(LAT0) * Math.cos(la) * Math.cos(dl);
    const radius = measureRect.width * 0.38;
    return {
      x: measureRect.left + measureRect.width / 2 + x * radius,
      y: measureRect.top + measureRect.height / 2 - y * radius,
    };
  }
  await evaluate("document.getElementById('globe-measure').click(); true");
  await waitFor(
    "document.getElementById('globe-measure').getAttribute('aria-pressed') === 'true' && document.getElementById('globe').classList.contains('measuring') && !document.getElementById('measure-readout').hidden",
    'measure mode',
    5000
  );
  check(
    'measure mode prompts for two points + highlights button',
    await evaluate(
      "document.getElementById('measure-readout').textContent.includes('start point') && getComputedStyle(document.getElementById('globe')).cursor === 'crosshair'"
    ),
    await evaluate("document.getElementById('measure-readout').textContent + ' · cursor ' + getComputedStyle(document.getElementById('globe')).cursor")
  );
  async function clickGlobeAt(point) {
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: point.x, y: point.y, button: 'none' });
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: point.x, y: point.y, button: 'left', buttons: 1, clickCount: 1 });
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: point.x, y: point.y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(120);
  }
  await clickGlobeAt(projectForMeasure(10, 15));
  await waitFor("document.getElementById('measure-readout').textContent.includes('click the end point')", 'measure first point', 5000);
  await clickGlobeAt(projectForMeasure(25, 45));
  await waitFor("document.getElementById('measure-readout').textContent.includes('km ·')", 'measure result', 5000);
  const measureText = await evaluate("document.getElementById('measure-readout').innerText.replace(/\\s+/g, ' ')");
  const measureMatch = measureText.match(/([\d.]+) km · ([\d.]+) nm · bearing ([\d.]+)°/);
  const expectedKm = (() => {
    const R0 = 6371.0088;
    const lat1 = 10 * DEG;
    const lat2 = 25 * DEG;
    const dLat = (25 - 10) * DEG;
    const dLon = (45 - 15) * DEG;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
    return 2 * R0 * Math.asin(Math.min(1, Math.sqrt(h)));
  })();
  const expectedBearing = (() => {
    const lat1 = 10 * DEG;
    const lat2 = 25 * DEG;
    const dLon = (45 - 15) * DEG;
    const y = Math.sin(dLon) * Math.cos(lat2);
    const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
    return ((Math.atan2(y, x) / DEG) + 360) % 360;
  })();
  check(
    'measure two points shows geodesic distance + bearing',
    Boolean(measureMatch) &&
      Math.abs(Number(measureMatch[1]) - expectedKm) < 5 &&
      Math.abs(Number(measureMatch[3]) - expectedBearing) < 1.5,
    `${measureText} (expected ${expectedKm.toFixed(1)} km, bearing ${expectedBearing.toFixed(1)}°)`
  );
  await shot('01e-measure-1440');
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); true");
  await waitFor(
    "document.getElementById('globe-measure').getAttribute('aria-pressed') === 'false' && !document.getElementById('globe').classList.contains('measuring') && document.getElementById('measure-readout').hidden",
    'measure cleared',
    5000
  );
  check('Escape exits measure mode and hides readout', true, 'cleared');
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'm', bubbles: true })); true");
  await waitFor(
    "document.getElementById('globe-measure').getAttribute('aria-pressed') === 'true' && !document.getElementById('measure-readout').hidden",
    'M measure mode',
    5000
  );
  check(
    'M shortcut enters measure mode',
    await evaluate("document.getElementById('measure-readout').textContent.includes('start point')"),
    await evaluate("document.getElementById('measure-readout').textContent")
  );
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); true");
  await waitFor("document.getElementById('globe-measure').getAttribute('aria-pressed') === 'false'", 'M measure cleared', 5000);

  await clickView('catalog');
  await waitFor("document.querySelectorAll('#catalog-rows tr').length === 16", 'catalog rows');
  await evaluate(
    "(() => { const el = document.getElementById('catalog-search'); el.value = 'gps'; el.dispatchEvent(new Event('input', { bubbles: true })); return true; })()"
  );
  await waitFor("document.querySelectorAll('#catalog-rows tr').length === 2", 'search filter');
  await evaluate("document.querySelector('.segmented [data-regime=\"GEO\"]').click(); true");
  await waitFor("document.querySelectorAll('#catalog-rows tr').length === 0", 'empty filter');
  check('catalog search + regime filter work', await evaluate("!document.getElementById('catalog-empty').hidden"));
  await evaluate(
    "document.querySelector('.segmented [data-regime=\"all\"]').click(); (() => { const el = document.getElementById('catalog-search'); el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); })(); true"
  );
  await waitFor("document.querySelectorAll('#catalog-rows tr').length === 16", 'catalog reset');
  await evaluate("document.querySelector('#catalog-rows button[data-act=\"globe\"]').click(); true");
  await waitFor("!document.getElementById('view-overview').hidden && !document.getElementById('inspector-detail').hidden", 'locate');
  const inspector = await evaluate("document.getElementById('inspector-detail').innerText.replace(/\\s+/g, ' ').slice(0, 100)");
  check('catalog "Globe" selects + focuses object', inspector.includes('ISS (ZARYA)'), inspector);
  await shot('02-overview-selected-1440');

  await clickView('conjunctions');
  check('conjunction event table populated', await evaluate("document.querySelectorAll('#events-rows tr').length >= 1"));
  await evaluate("document.querySelector('#events-rows button[data-act=\"analyze\"]').click(); true");
  await waitFor("document.getElementById('cdm-badge').textContent === 'CDM ready'", 'cdm');
  const kvn = await evaluate("document.getElementById('cdm-code').textContent.slice(0, 200)");
  check('CDM KVN rendered', kvn.includes('CCSDS_CDM_VERS') && kvn.includes('MISS_DISTANCE'), kvn.replace(/\n/g, ' | ').slice(0, 80));
  await shot('03-conjunctions-1440');

  await clickView('threat');
  await evaluate("document.querySelector('[data-threat-preset=\"approach\"]').click(); true");
  await waitFor("!document.getElementById('threat-detail').hidden", 'threat result');
  const high = await evaluate(
    "({level: document.getElementById('threat-level-badge').textContent, score: document.getElementById('gauge-score').textContent})"
  );
  check('threat preset "approach" scores HIGH+', ['HIGH', 'CRITICAL'].includes(high.level), JSON.stringify(high));
  await evaluate("document.querySelector('[data-threat-preset=\"loiter\"]').click(); true");
  await waitFor("document.getElementById('threat-level-badge').textContent !== 'HIGH'", 'threat loiter');
  const loiter = await evaluate("document.getElementById('threat-level-badge').textContent");
  check('threat preset "loiter" produces LOW/MEDIUM', ['LOW', 'MEDIUM'].includes(loiter), loiter);
  await shot('04-threat-1440');

  await clickView('passes');
  await waitFor("document.querySelectorAll('#pass-rows tr').length >= 1", 'pass windows', 30000);
  check(
    'passes view auto-predicts for Cairo',
    await evaluate("document.getElementById('pass-summary').textContent.includes('pass')"),
    await evaluate("document.getElementById('pass-summary').textContent")
  );
  const passStation = await evaluate("document.getElementById('pass-kv').innerText.replace(/\\s+/g, ' ')");
  check('pass station + window readback', passStation.includes('Cairo') && passStation.includes('24.0 h'), passStation.slice(0, 90));
  await shot('04-passes-1440');
  await evaluate(
    "(() => { const s = document.getElementById('pass-preset'); s.value = 'riyadh'; s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()"
  );
  check(
    'preset fills station coordinates',
    (await evaluate("document.getElementById('pass-lat').value + ',' + document.getElementById('pass-lon').value")) === '24.7136,46.6753'
  );
  await evaluate("document.querySelector('#pass-rows button[data-pass-tca]').click(); true");
  await waitFor(
    "!document.getElementById('view-overview').hidden && document.getElementById('inspector-detail').innerText.includes('ISS (ZARYA)') && document.getElementById('time-offset').value !== '0'",
    'pass to globe'
  );
  const passOffset = await evaluate("document.getElementById('time-offset-out').textContent");
  check('Show on globe jumps timeline to TCA', passOffset !== 'T+0 min' && passOffset.startsWith('T+'), passOffset);

  await clickView('live');
  await waitFor("document.querySelectorAll('#hazard-rows tr').length >= 1", 'live hazards', 45000);
  check(
    'live hazards load (USGS / EONET / GDACS / WHO)',
    await evaluate("document.getElementById('hazards-summary').textContent.includes('live item')"),
    await evaluate("document.getElementById('hazards-summary').textContent")
  );
  await waitFor(
    "!document.getElementById('events-detail').hidden && document.getElementById('live-events-empty').hidden",
    'live events',
    45000
  );
  check(
    'live conflict zones load (GeoConfirmed)',
    await evaluate("document.querySelectorAll('#conflict-list li').length >= 1"),
    await evaluate("document.querySelectorAll('#conflict-list li').length + ' conflicts'")
  );
  await waitFor(
    "!document.getElementById('aviation-detail').hidden && document.getElementById('aviation-summary').textContent.includes('aircraft')",
    'live aviation',
    60000
  );
  check(
    'live air traffic + nearby airports load (adsb.lol / OurAirports)',
    await evaluate("document.querySelectorAll('#aviation-rows tr').length >= 1 && document.getElementById('aviation-airports').textContent.includes('Nearest airports')"),
    await evaluate("document.getElementById('aviation-summary').textContent")
  );
  await shot('04b-live-1440');

  await clickView('entities');
  await evaluate("document.getElementById('entities-form').requestSubmit(); true");
  await waitFor("document.querySelectorAll('#entities-cards .entity-card').length >= 2", 'entities');
  check('entity resolution renders cards', (await evaluate("document.querySelectorAll('.entity-card').length")) === 3);
  await shot('05-entities-1440');

  await clickView('cot');
  await evaluate("document.getElementById('cot-form').requestSubmit(); true");
  await waitFor("document.getElementById('cot-code').textContent.includes('<event')", 'cot');
  check('CoT XML rendered', await evaluate("document.getElementById('cot-code').textContent.includes('<event')"));
  await shot('06-cot-1440');

  await clickView('api');
  await waitFor("document.querySelectorAll('#endpoint-list .endpoint').length >= 8", 'openapi list');
  check('API reference lists endpoints', true, await evaluate("document.getElementById('endpoints-count').textContent"));
  await evaluate("document.getElementById('api-form').requestSubmit(); true");
  await waitFor("!document.getElementById('api-result').hidden", 'api console');
  check('API console GET /health works', await evaluate("document.getElementById('api-result').textContent.includes('apex-isr') && document.getElementById('api-result').textContent.includes('status')"));
  await shot('07-api-1440');

  await clickView('buyers');
  await waitFor(
    "document.querySelectorAll('#icp-grid .icp-card').length === 4 && document.querySelectorAll('#growth-measures .measure-card').length === 2",
    'buyer profiles',
    10000
  );
  await waitFor("document.getElementById('growth-median').textContent.includes('106')", 'growth illustrative results', 10000);
  await waitFor("document.querySelectorAll('#growth-contract-list .rate-row').length === 2", 'contract-start growth results', 10000);
  check(
    'buyer profiles load with primary wedge first',
    await evaluate(
      "document.querySelector('#icp-grid .icp-card').dataset.icpId === 'ssa-cells' && document.getElementById('icp-count').textContent.includes('4 profiles') && document.querySelectorAll('#icp-grid .icp-card .icp-proof li').length >= 12"
    ),
    await evaluate("document.getElementById('icp-count').textContent + ' · ' + document.querySelector('#icp-grid .icp-card .icp-name').textContent")
  );
  check(
    'buyer profiles carry triggers, evaluation checks, playbook and exclusions',
    await evaluate(
      "document.querySelectorAll('#icp-grid .icp-triggers li').length >= 8 && document.querySelectorAll('#icp-grid .icp-eval li').length >= 12 && document.querySelectorAll('#icp-grid .icp-playbook li').length >= 8 && document.querySelectorAll('#icp-grid .icp-disqualifier').length === 4 && document.querySelectorAll('#icp-grid details.icp-more').length === 4"
    ),
    await evaluate("document.querySelectorAll('#icp-grid .icp-triggers li').length + ' triggers · ' + document.querySelectorAll('#icp-grid .icp-eval li').length + ' checks · ' + document.querySelectorAll('#icp-grid .icp-playbook li').length + ' playbook steps'")
  );
  check(
    'growth workbench computes illustrative measures',
    await evaluate(
      "document.getElementById('growth-median').textContent.includes('106') && document.getElementById('growth-reached').textContent.includes('75.0') && document.getElementById('growth-latest-rate').textContent.includes('57.1') && document.getElementById('growth-compound-rate').textContent.includes('54.2') && document.querySelectorAll('#growth-customer-rows tr').length === 4 && document.querySelectorAll('#growth-rate-list .rate-row').length === 3"
    ),
    await evaluate(
      "document.getElementById('growth-median').textContent + ' · ' + document.getElementById('growth-reached').textContent + ' · ' + document.getElementById('growth-latest-rate').textContent + ' · ' + document.getElementById('growth-compound-rate').textContent"
    )
  );
  check(
    'contract-start growth derived from spans',
    await evaluate(
      "document.getElementById('growth-contract-sub').textContent.includes('2 year periods') && document.getElementById('growth-contract-sub').textContent.includes('+200.0%') && document.querySelectorAll('#growth-contract-list .rate-row').length === 2 && document.getElementById('growth-contract-list').textContent.includes('2025') && document.getElementById('growth-contract-list').textContent.includes('2026') && document.getElementById('growth-contract-list').textContent.includes('6 starts')"
    ),
    await evaluate("document.getElementById('growth-contract-sub').textContent")
  );
  check(
    'parallel adoption curve shows milestone shares',
    await evaluate(
      "document.querySelectorAll('#growth-curve-list .curve-row').length === 5 && document.getElementById('growth-curve-list').textContent.includes('25.0% (1/4)') && document.getElementById('growth-curve-list').textContent.includes('75.0% (3/4)') && document.getElementById('growth-curve-sub').textContent.includes('4 customers')"
    ),
    await evaluate("document.getElementById('growth-curve-sub').textContent")
  );
  check(
    'time-to-parallel distribution shows bounded buckets and non-reached customers',
    await evaluate(
      "document.querySelectorAll('#growth-dist-list .dist-row').length === 6 && document.getElementById('growth-dist-sub').textContent.includes('4 customers · 1 not reached') && document.getElementById('growth-dist-list').textContent.includes('≤30 d') && document.getElementById('growth-dist-list').textContent.includes('>90–180 d') && document.getElementById('growth-dist-list').textContent.includes('50.0% (2/4)') && document.getElementById('growth-dist-list').textContent.includes('Not reached') && document.getElementById('growth-dist-list').textContent.includes('25.0% (1/4)')"
    ),
    await evaluate("document.getElementById('growth-dist-sub').textContent")
  );
  check(
    'start cohorts group customers by first-contract year',
    await evaluate(
      "document.querySelectorAll('#growth-cohort-rows tr').length === 2 && document.getElementById('growth-cohort-sub').textContent.includes('2 annual cohorts') && document.getElementById('growth-cohort-rows').textContent.includes('2025') && document.getElementById('growth-cohort-rows').textContent.includes('2 (100.0%)') && document.getElementById('growth-cohort-rows').textContent.includes('84.0') && document.getElementById('growth-cohort-rows').textContent.includes('1 (50.0%)') && document.getElementById('growth-cohort-rows').textContent.includes('153.0')"
    ),
    await evaluate("document.getElementById('growth-cohort-sub').textContent")
  );
  check(
    'cohort adoption milestones use each cohort as its denominator',
    await evaluate(
      "document.querySelectorAll('#growth-cohort-milestone-rows tr').length === 2 && document.querySelectorAll('#growth-cohort-milestone-rows td').length === 12 && document.getElementById('growth-cohort-milestones-sub').textContent.includes('2 annual cohorts · 30/60/90/180/365-day shares') && document.getElementById('growth-cohort-milestone-rows').textContent.includes('0/2 · 0.0%') && document.getElementById('growth-cohort-milestone-rows').textContent.includes('1/2 · 50.0%') && document.getElementById('growth-cohort-milestone-rows').textContent.includes('2/2 · 100.0%')"
    ),
    await evaluate("document.getElementById('growth-cohort-milestones-sub').textContent")
  );
  check(
    'contract-start composition separates new, parallel and re-engaged starts',
    await evaluate(
      "document.querySelectorAll('#growth-comp-rows tr').length === 2 && document.getElementById('growth-comp-sub').textContent.includes('2 annual periods · 3 parallel / 8 starts (37.5%)') && document.getElementById('growth-comp-rows').textContent.includes('2025') && document.getElementById('growth-comp-rows').textContent.includes('2026') && document.getElementById('growth-comp-rows').textContent.includes('50.0%')"
    ),
    await evaluate("document.getElementById('growth-comp-sub').textContent")
  );
  check(
    'start growth bridge decomposes annual change into new, parallel and re-engaged',
    await evaluate(
      "document.querySelectorAll('#growth-bridge-list .bridge-row').length === 3 && document.getElementById('growth-bridge-sub').textContent.includes('2025 → 2026 · +4 starts') && document.getElementById('growth-bridge-list').textContent.includes('New customers') && document.getElementById('growth-bridge-list').textContent.includes('Parallel expansion') && document.getElementById('growth-bridge-list').textContent.includes('+3') && document.getElementById('growth-bridge-list').textContent.includes('+1') && document.getElementById('growth-bridge-note').textContent.includes('Parallel share 0.0% → 50.0% (+50.0 pp)')"
    ),
    await evaluate("document.getElementById('growth-bridge-note').textContent")
  );
  check(
    'buyer signals render as chips before selection',
    await evaluate(
      "document.querySelectorAll('#buyer-signals .signal-chip').length === 6 && document.getElementById('fit-summary').textContent.includes('Select one or more buyer signals') && document.querySelectorAll('#icp-grid .icp-match-badge:not([hidden])').length === 0"
    ),
    await evaluate("document.querySelectorAll('#buyer-signals .signal-chip').length + ' signal chips'")
  );
  await waitFor(
    "document.querySelectorAll('#runbook-steps .runbook-step').length === 7 && document.getElementById('runbook-sub').textContent.includes('7 steps · core runbook')",
    'core evaluation runbook',
    10000
  );
  check(
    'evaluation runbook loads the core sequence',
    await evaluate(
      "document.querySelectorAll('#runbook-steps .runbook-step').length === 7 && document.querySelectorAll('#runbook-steps .runbook-step[data-runbook-scope=\"signal\"]').length === 0 && document.querySelector('#runbook-steps .runbook-step').dataset.runbookId === 'setup' && document.querySelector('#runbook-steps .runbook-step:last-child').dataset.runbookId === 'decision' && document.querySelector('#runbook-steps [data-runbook-id=\"setup\"]').textContent.includes('git clone https://github.com/AAH20/Apex_ISR.git') && document.querySelector('#runbook-steps [data-runbook-id=\"baseline\"]').textContent.includes('pytest -q') && document.querySelectorAll('#runbook-steps button[data-copy-command]').length >= 5 && document.getElementById('runbook-note').textContent.includes('not a support plan')"
    ),
    await evaluate("document.getElementById('runbook-sub').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#trust-list .trust-fact').length === 9 && document.querySelectorAll('#trust-flow .trust-node').length === 3",
    'trust and data boundaries panel',
    10000
  );
  check(
    'trust panel states data flow and nine explicit boundaries',
    await evaluate(
      "document.querySelectorAll('#trust-list .trust-fact').length === 9 && document.querySelectorAll('#trust-flow .trust-node').length === 3 && document.querySelector('#trust-flow .trust-node').dataset.flowId === 'console' && document.querySelector('#trust-flow [data-flow-id=\"api\"]').textContent.includes('Local FastAPI service') && document.querySelector('#trust-flow [data-flow-id=\"public-feeds\"]').textContent.includes('per-source failures') && document.getElementById('trust-sub').textContent.includes('9 facts · 3-step data flow') && document.querySelector('#trust-list .trust-fact').dataset.trustId === 'browser-boundary' && document.getElementById('trust-list').textContent.includes('no CDN') && document.querySelector('#trust-list [data-trust-id=\"auth-tenancy\"]').textContent.includes('No authentication') && document.querySelector('#trust-list [data-trust-id=\"licence\"]').textContent.includes('AGPL-3.0') && document.querySelector('#trust-list [data-trust-id=\"export-data\"]').textContent.includes('no export determination') && document.getElementById('trust-note').textContent.includes('not legal or compliance advice')"
    ),
    await evaluate("document.getElementById('trust-sub').textContent")
  );
  await evaluate("(() => { const el = document.getElementById('trust-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07j-trust-1440');
  await evaluate("window.scrollTo(0, 0); true");
  await waitFor(
    "document.querySelectorAll('#evidence-list .evidence-item').length === 9 && document.getElementById('evidence-sub').textContent.includes('9 claims · all signals')",
    'full evidence pack',
    10000
  );
  check(
    'evidence pack maps claims to artifacts, checks and boundaries',
    await evaluate(
      "document.querySelectorAll('#evidence-list .evidence-item').length === 9 && document.querySelector('#evidence-list .evidence-item').dataset.evidenceId === 'offline-console' && document.querySelector('#evidence-list [data-evidence-id=\"offline-console\"] .evidence-claim').textContent.includes('Self-contained browser console') && document.querySelector('#evidence-list [data-evidence-id=\"offline-console\"] .evidence-row dd').textContent.includes('src/apex_isr/static/') && document.querySelector('#evidence-list [data-evidence-id=\"offline-console\"]').textContent.includes('Boundary') && document.querySelector('#evidence-list [data-evidence-id=\"standards-cot\"] button[data-copy-command]').dataset.copyCommand.includes('apex-isr cot')"
    ),
    await evaluate("document.getElementById('evidence-sub').textContent")
  );
  await evaluate("document.querySelector('#buyer-signals [data-signal-id=\"live-feeds\"]').click(); true");
  await waitFor("document.getElementById('fit-summary').textContent.includes('Best fit: Site, route and aviation risk teams')", 'buyer live-feeds match', 10000);
  await waitFor(
    "document.querySelectorAll('#runbook-steps .runbook-step').length === 8 && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"]')",
    'signal-tailored evaluation runbook',
    10000
  );
  check(
    'selected signal adds a tailored runbook step',
    await evaluate(
      "document.querySelectorAll('#runbook-steps .runbook-step').length === 8 && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"]').dataset.runbookScope === 'signal' && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"]').textContent.includes('Selected: Live public feeds') && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"]').textContent.includes('/v1/live/hazards') && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"] button[data-copy-command]').dataset.copyCommand.includes('/v1/live/hazards') && document.getElementById('runbook-sub').textContent.includes('8 steps · tailored to 1 selected signal')"
    ),
    await evaluate("document.getElementById('runbook-sub').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#evidence-list .evidence-item').length === 1 && document.getElementById('evidence-sub').textContent.includes('1 claim · 1 selected signal')",
    'signal-filtered evidence pack',
    10000
  );
  check(
    'selected signal filters evidence to its shipped claims',
    await evaluate(
      "document.querySelectorAll('#evidence-list .evidence-item').length === 1 && document.querySelector('#evidence-list .evidence-item').dataset.evidenceId === 'live-aggregation' && document.querySelector('#evidence-list .evidence-item').textContent.includes('Server-side aggregation of public feeds') && document.querySelector('#evidence-list [data-evidence-id=\"live-aggregation\"]').textContent.includes('/v1/live/hazards') && document.querySelector('#evidence-list [data-evidence-id=\"live-aggregation\"] button[data-copy-command]').dataset.copyCommand.includes('/v1/live/hazards') && document.getElementById('evidence-sub').textContent.includes('1 claim · 1 selected signal')"
    ),
    await evaluate("document.getElementById('evidence-sub').textContent")
  );
  check(
    'contact draft includes best-fit profile and selected signal',
    await evaluate(
      "(() => { const u = new URL(document.getElementById('buyer-contact').href); const subject = u.searchParams.get('subject') || ''; const body = u.searchParams.get('body') || ''; return document.getElementById('buyer-contact').href.startsWith('mailto:aah@a2zsoc.com?subject=') && subject.includes('Site, route and aviation risk teams') && body.includes('Selected buyer signals: Live public feeds.') && body.includes('Repository version reviewed: v') && body.includes('Deployment context or constraints:') && document.getElementById('contact-sub').textContent.includes('1 selected signal included in the draft'); })()"
    ),
    await evaluate("document.getElementById('contact-sub').textContent")
  );
  check(
    'buyer signal ranks and marks the best profile',
    await evaluate(
      "document.querySelector('#buyer-signals [data-signal-id=\"live-feeds\"]').getAttribute('aria-pressed') === 'true' && document.querySelector('#icp-grid .icp-card').dataset.icpId === 'site-risk' && document.querySelector('#icp-grid [data-icp-id=\"site-risk\"]').classList.contains('is-best') && document.querySelector('#icp-grid [data-icp-id=\"site-risk\"] .icp-match-badge').textContent === '1/1 signals' && document.querySelector('#icp-grid [data-icp-id=\"site-risk\"] .icp-best-badge').hidden === false && document.querySelector('#icp-grid [data-icp-id=\"site-risk\"] .icp-best-badge').textContent === 'Best fit' && document.getElementById('fit-clear').hidden === false && document.getElementById('fit-summary').textContent.includes('1 of 4 profiles matches')"
    ),
    await evaluate("document.getElementById('fit-summary').textContent")
  );
  await evaluate("document.getElementById('fit-brief').click(); true");
  await waitFor(
    "document.getElementById('buyer-brief').open && document.getElementById('buyer-brief-title').textContent.includes('Site, route and aviation risk teams')",
    'best-fit buyer brief dialog',
    10000
  );
  await sleep(150);
  await shot('07e-buyer-brief-1440');
  check(
    'best-fit buyer brief opens with matched signal context',
    await evaluate(
      "document.getElementById('buyer-brief-text').textContent.startsWith('# Buyer evaluation brief — Site, route and aviation risk teams') && document.getElementById('buyer-brief-text').textContent.includes('Matched signals: Live public feeds') && document.getElementById('buyer-brief-text').textContent.includes('1 of 1 selected signals matched (100.0%)') && document.getElementById('buyer-brief-text').textContent.includes('AGPL-3.0') && document.getElementById('buyer-brief-meta').textContent.includes('1/1 selected signals matched') && document.getElementById('brief-download').href.startsWith('blob:') && document.getElementById('brief-download').download === 'apex-isr-buyer-brief-site-risk.md' && document.getElementById('fit-brief').hidden === false && document.getElementById('buyer-brief-hint').textContent.includes('Markdown source')"
    ),
    await evaluate("document.getElementById('buyer-brief-meta').textContent")
  );
  await evaluate("document.getElementById('buyer-brief-close').click(); true");
  await waitFor("!document.getElementById('buyer-brief').open", 'buyer brief close', 10000);
  await evaluate("document.querySelector('#buyer-signals [data-signal-id=\"offline\"]').click(); document.querySelector('#buyer-signals [data-signal-id=\"standards\"]').click(); true");
  await waitFor("document.getElementById('fit-summary').textContent.includes('Best fit: Allied space-domain awareness cells')", 'buyer multi-signal match', 10000);
  check(
    'buyer multi-signal ranking compares matched counts',
    await evaluate(
      "document.querySelector('#icp-grid .icp-card').dataset.icpId === 'ssa-cells' && document.querySelector('#icp-grid [data-icp-id=\"ssa-cells\"]').classList.contains('is-best') && document.querySelector('#icp-grid [data-icp-id=\"ssa-cells\"] .icp-match-badge').textContent === '2/3 signals' && document.querySelector('#icp-grid [data-icp-id=\"research-labs\"] .icp-match-badge').textContent === '1/3 signals' && document.getElementById('fit-summary').textContent.includes('4 of 4 profiles match')"
    ),
    await evaluate("document.getElementById('fit-summary').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#runbook-steps .runbook-step').length === 10 && document.querySelector('#runbook-steps [data-runbook-id=\"standards-outputs\"]')",
    'multi-signal evaluation runbook',
    10000
  );
  check(
    'multiple signals build an ordered signal-tailored runbook',
    await evaluate(
      "document.querySelectorAll('#runbook-steps .runbook-step').length === 10 && document.querySelector('#runbook-steps [data-runbook-id=\"offline-console\"]').textContent.includes('Disconnect networking') && document.querySelector('#runbook-steps [data-runbook-id=\"standards-outputs\"]').textContent.includes('apex-isr cot --uid TRK-1') && document.querySelector('#runbook-steps [data-runbook-id=\"standards-outputs\"] .runbook-num').textContent === '06' && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"] .runbook-num').textContent === '07' && document.getElementById('runbook-sub').textContent.includes('10 steps · tailored to 3 selected signals')"
    ),
    await evaluate("document.getElementById('runbook-sub').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#evidence-list .evidence-item').length === 5 && document.getElementById('evidence-sub').textContent.includes('5 claims · 3 selected signals')",
    'multi-signal evidence pack',
    10000
  );
  check(
    'multiple signals union evidence in registry order',
    await evaluate(
      "document.querySelectorAll('#evidence-list .evidence-item').length === 5 && document.querySelector('#evidence-list .evidence-item').dataset.evidenceId === 'offline-console' && document.querySelector('#evidence-list [data-evidence-id=\"offline-snapshot\"]') && document.querySelector('#evidence-list [data-evidence-id=\"standards-cot\"]') && document.querySelector('#evidence-list [data-evidence-id=\"standards-cdm\"]') && document.querySelector('#evidence-list [data-evidence-id=\"live-aggregation\"]') && !document.querySelector('#evidence-list [data-evidence-id=\"research-sgp4\"]') && document.querySelectorAll('#evidence-list button[data-copy-command]').length >= 3 && document.getElementById('evidence-sub').textContent.includes('5 claims · 3 selected signals')"
    ),
    await evaluate("document.getElementById('evidence-sub').textContent")
  );
  await evaluate("(() => { const el = document.getElementById('evidence-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07h-evidence-1440');
  await evaluate("window.scrollTo(0, 0); true");
  await evaluate("document.getElementById('fit-clear').click(); true");
  await waitFor("document.getElementById('fit-summary').textContent.includes('Select one or more buyer signals')", 'buyer signals clear', 10000);
  check(
    'clearing buyer signals resets match state',
    await evaluate(
      "document.querySelectorAll('#buyer-signals .signal-chip[aria-pressed=\"true\"]').length === 0 && document.querySelectorAll('#icp-grid .is-best').length === 0 && document.querySelectorAll('#icp-grid .icp-match-badge:not([hidden])').length === 0 && document.querySelectorAll('#icp-grid .icp-best-badge:not([hidden])').length === 0 && document.querySelector('#icp-grid .icp-card').dataset.icpId === 'ssa-cells' && document.getElementById('fit-clear').hidden === true && document.getElementById('fit-brief').hidden === true"
    ),
    await evaluate("document.getElementById('fit-summary').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#runbook-steps .runbook-step').length === 7 && document.getElementById('runbook-sub').textContent.includes('7 steps · core runbook')",
    'runbook reset after clearing signals',
    10000
  );
  check(
    'clearing signals restores the core runbook',
    await evaluate(
      "document.querySelectorAll('#runbook-steps .runbook-step').length === 7 && document.querySelectorAll('#runbook-steps .runbook-step[data-runbook-scope=\"signal\"]').length === 0 && !document.querySelector('#runbook-steps [data-runbook-id=\"offline-console\"]') && document.getElementById('runbook-sub').textContent.includes('7 steps · core runbook')"
    ),
    await evaluate("document.getElementById('runbook-sub').textContent")
  );
  await waitFor(
    "document.querySelectorAll('#evidence-list .evidence-item').length === 9 && document.getElementById('evidence-sub').textContent.includes('9 claims · all signals')",
    'evidence reset after clearing signals',
    10000
  );
  check(
    'clearing signals restores the full evidence pack and contact draft',
    await evaluate(
      "document.querySelectorAll('#evidence-list .evidence-item').length === 9 && document.getElementById('evidence-sub').textContent.includes('9 claims · all signals') && (() => { const u = new URL(document.getElementById('buyer-contact').href); const subject = u.searchParams.get('subject') || ''; const body = u.searchParams.get('body') || ''; return subject.includes('Allied space-domain awareness cells') && body.includes('Buyer signals: none selected yet.') && document.getElementById('contact-sub').textContent.includes('Draft opens in your email client') && document.getElementById('contact-copy-btn').textContent.includes('Copy evaluation summary'); })()"
    ),
    await evaluate("document.getElementById('evidence-sub').textContent")
  );
  await evaluate("(() => { const el = document.getElementById('buyer-contact-panel'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07i-contact-1440');
  await evaluate("window.scrollTo(0, 0); true");
  await evaluate("document.querySelector('#icp-grid [data-brief-id=\"ssa-cells\"]').click(); true");
  await waitFor(
    "document.getElementById('buyer-brief').open && document.getElementById('buyer-brief-title').textContent.includes('Allied space-domain awareness cells')",
    'profile card buyer brief',
    10000
  );
  check(
    'profile card brief opens unranked without selected signals',
    await evaluate(
      "document.getElementById('buyer-brief-text').textContent.startsWith('# Buyer evaluation brief — Allied space-domain awareness cells') && document.getElementById('buyer-brief-text').textContent.includes('Fit signals: none selected (profile unranked)') && document.getElementById('buyer-brief-meta').textContent.includes('no signals selected') && document.getElementById('brief-download').download === 'apex-isr-buyer-brief-ssa-cells.md'"
    ),
    await evaluate("document.getElementById('buyer-brief-meta').textContent")
  );
  await evaluate("document.getElementById('buyer-brief-close').click(); document.getElementById('buyer-procurement').open = true; true");
  await waitFor("!document.getElementById('buyer-brief').open", 'card buyer brief close', 10000);
  check(
    'procurement checklist lists seven buyer diligence checks',
    await evaluate(
      "document.querySelectorAll('#procurement-list .icp-row').length === 7 && document.getElementById('procurement-count').textContent.includes('7 checks') && document.getElementById('procurement-list').textContent.includes('AGPL-3.0') && document.getElementById('procurement-list').textContent.includes('Not included') && document.getElementById('procurement-list').textContent.includes('multi-tenancy')"
    ),
    await evaluate("document.getElementById('procurement-count').textContent")
  );
  await evaluate("document.getElementById('buyer-procurement').scrollIntoView({ block: 'center' }); true");
  await sleep(150);
  await shot('07f-procurement-1440');
  await evaluate("document.getElementById('buyer-procurement').open = false; window.scrollTo(0, 0); true");
  await shot('07b-buyers-1440');
  await evaluate("document.querySelector('#buyer-signals [data-signal-id=\"live-feeds\"]').click(); true");
  await waitFor("document.getElementById('fit-summary').textContent.includes('Best fit: Site, route and aviation risk teams')", 'buyer live-feeds match restored', 10000);
  await waitFor(
    "document.querySelectorAll('#runbook-steps .runbook-step').length === 8 && document.querySelector('#runbook-steps [data-runbook-id=\"live-public-feeds\"]')",
    'runbook restored with live-feeds',
    10000
  );
  await shot('07b2-buyers-fit-1440');
  await evaluate("(() => { const el = document.getElementById('runbook-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07g-evaluation-runbook-1440');
  await evaluate("window.scrollTo(0, 0); true");
  await evaluate("document.getElementById('fit-clear').click(); true");
  await evaluate(
    "(() => { const el = document.getElementById('growth-period'); el.value = 'quarter'; el.dispatchEvent(new Event('input', { bubbles: true })); document.getElementById('growth-form').requestSubmit(); return true; })()"
  );
  await waitFor("document.querySelectorAll('#growth-contract-list .rate-row').length === 5", 'contract-start quarterly results', 10000);
  check(
    'contract growth by quarter includes quiet periods',
    await evaluate(
      "document.getElementById('growth-contract-sub').textContent.includes('5 quarter periods') && document.getElementById('growth-contract-list').textContent.includes('2025 Q4') && document.getElementById('growth-contract-list').textContent.includes('0 starts') && document.getElementById('growth-contract-list').textContent.includes('-100.0%')"
    ),
    await evaluate("document.getElementById('growth-contract-sub').textContent")
  );
  await waitFor("document.querySelectorAll('#growth-cohort-rows tr').length === 3", 'quarterly cohort rows', 10000);
  await waitFor("document.querySelectorAll('#growth-cohort-milestone-rows tr').length === 3", 'quarterly cohort milestone rows', 10000);
  await waitFor("document.querySelectorAll('#growth-comp-rows tr').length === 5", 'quarterly composition rows', 10000);
  check(
    'quarterly cohort milestones keep unreached customers in the denominator',
    await evaluate(
      "document.querySelectorAll('#growth-cohort-milestone-rows tr').length === 3 && document.getElementById('growth-cohort-milestones-sub').textContent.includes('3 quarterly cohorts · 30/60/90/180/365-day shares') && document.getElementById('growth-cohort-milestone-rows').textContent.includes('0/1 · 0.0%') && document.getElementById('growth-cohort-milestone-rows').textContent.includes('1/1 · 100.0%')"
    ),
    await evaluate("document.getElementById('growth-cohort-milestones-sub').textContent")
  );
  check(
    'quarterly composition reports boundary gap as re-engaged',
    await evaluate(
      "document.querySelectorAll('#growth-comp-rows tr').length === 5 && document.getElementById('growth-comp-sub').textContent.includes('5 quarterly periods · 3 parallel / 8 starts (37.5%)') && document.getElementById('growth-comp-rows').textContent.includes('2026 Q2') && document.getElementById('growth-comp-rows').textContent.includes('2026 Q3') && document.getElementById('growth-comp-rows').textContent.includes('0.0%') && document.getElementById('growth-comp-rows').textContent.includes('50.0%')"
    ),
    await evaluate("document.getElementById('growth-comp-sub').textContent")
  );
  check(
    'quarterly bridge shows a negative start change and null share endpoint',
    await evaluate(
      "document.getElementById('growth-bridge-sub').textContent.includes('2025 Q4 → 2026 Q4 · -2 starts') && document.getElementById('growth-bridge-list').textContent.includes('-2') && document.getElementById('growth-bridge-note').textContent.includes('Parallel share 0.0% → –') && !document.getElementById('growth-bridge-note').textContent.includes('pp')"
    ),
    await evaluate("document.getElementById('growth-bridge-note').textContent")
  );
  check(
    'quarterly cohorts separate early and late first-contract groups',
    await evaluate(
      "document.querySelectorAll('#growth-cohort-rows tr').length === 3 && document.getElementById('growth-cohort-sub').textContent.includes('3 quarterly cohorts') && document.getElementById('growth-cohort-rows').textContent.includes('2025 Q4') && document.getElementById('growth-cohort-rows').textContent.includes('2026 Q1') && document.getElementById('growth-cohort-rows').textContent.includes('2026 Q3') && document.getElementById('growth-cohort-rows').textContent.includes('2 (100.0%)') && document.getElementById('growth-cohort-rows').textContent.includes('0 (0.0%)')"
    ),
    await evaluate("document.getElementById('growth-cohort-sub').textContent")
  );
  await evaluate(
    "(() => { const el = document.getElementById('growth-counts'); el.value = '10, 20'; el.dispatchEvent(new Event('input', { bubbles: true })); document.getElementById('growth-form').requestSubmit(); return true; })()"
  );
  await waitFor("document.getElementById('growth-latest-rate').textContent.includes('100.0')", 'growth custom results', 10000);
  check(
    'growth workbench recomputes custom series',
    await evaluate(
      "document.getElementById('growth-latest-rate').textContent.includes('+100.0') && document.getElementById('growth-compound-rate').textContent.includes('+100.0') && document.getElementById('growth-source').textContent.includes('Custom inputs') && document.querySelectorAll('#growth-rate-list .rate-row').length === 1"
    ),
    await evaluate("document.getElementById('growth-source').textContent + ' · ' + document.getElementById('growth-latest-rate').textContent")
  );
  await evaluate("document.getElementById('growth-reset').click(); true");
  await waitFor("document.getElementById('growth-latest-rate').textContent.includes('57.1')", 'growth reset illustrative', 10000);
  check(
    'growth reset restores illustrative scenario',
    await evaluate(
      "document.getElementById('growth-source').textContent === 'Illustrative scenario' && document.getElementById('growth-source').className.includes('badge-warn') && document.getElementById('growth-status').textContent.includes('illustrative scenario, not company results') && document.getElementById('growth-spans').value.includes('Customer A') && document.getElementById('growth-period').value === 'year'"
    ),
    await evaluate("document.getElementById('growth-status').textContent")
  );
  await evaluate("document.getElementById('growth-title').scrollIntoView({ block: 'start' }); true");
  await sleep(180);
  await shot('07c-growth-1440');
  await evaluate("document.getElementById('growth-curve-title').scrollIntoView({ block: 'center' }); true");
  await sleep(180);
  await shot('07d-growth-curve-1440');
  await evaluate("(() => { const el = document.getElementById('growth-dist-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07d2-growth-dist-1440');
  await evaluate("(() => { const el = document.getElementById('growth-comp-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07d4-growth-composition-1440');
  await evaluate("(() => { const el = document.getElementById('growth-bridge-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07d5-growth-bridge-1440');
  await evaluate("(() => { const el = document.getElementById('growth-cohort-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07d3-growth-cohorts-1440');
  await evaluate("(() => { const el = document.getElementById('growth-cohort-milestones-title'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 78); return true; })()");
  await sleep(180);
  await shot('07d6-cohort-milestones-1440');
  await evaluate("window.scrollTo(0, 0); true");


  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true })); true");
  await waitFor("document.getElementById('palette').open", 'palette open');
  await evaluate(
    "(() => { const i = document.getElementById('palette-input'); i.value = 'hst'; i.dispatchEvent(new Event('input', { bubbles: true })); return true; })()"
  );
  await waitFor("document.querySelectorAll('#palette-list .palette-item').length >= 1", 'palette filtered');
  const paletteText = await evaluate("document.querySelector('#palette-list .palette-item').innerText.replace(/\\s+/g, ' ')");
  check('palette finds HST', paletteText.includes('HST'), paletteText);
  await shot('08-palette-1440');
  await evaluate("document.getElementById('palette-input').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); true");
  await waitFor("!document.getElementById('view-overview').hidden && document.getElementById('inspector-detail').innerText.includes('HST')", 'palette run');
  check('palette Enter selects object + switches view', true);

  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true })); true");
  await waitFor("document.getElementById('palette').open", 'palette open live');
  await evaluate(
    "(() => { const i = document.getElementById('palette-input'); i.value = 'ukraine'; i.dispatchEvent(new Event('input', { bubbles: true })); return true; })()"
  );
  await waitFor("document.querySelectorAll('#palette-list .palette-item').length >= 1", 'palette filtered live');
  const paletteLive = await evaluate("document.querySelector('#palette-list .palette-item').innerText.replace(/\\s+/g, ' ')");
  check('palette finds live map features', paletteLive.includes('Ukraine') && paletteLive.toLowerCase().includes('live'), paletteLive);
  await evaluate("document.getElementById('palette-input').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); true");
  await waitFor("!document.getElementById('view-overview').hidden && !document.getElementById('overlay-detail').hidden", 'palette live run');
  check(
    'palette Enter selects live feature',
    await evaluate(
      "document.getElementById('inspector-badge').textContent === 'CONFLICT' && document.querySelector('#overlay-detail .inspector-title').textContent.includes('Ukraine')"
    ),
    await evaluate("document.querySelector('#overlay-detail .inspector-title').textContent")
  );

  await clickView('catalog');
  await evaluate("document.getElementById('catalog-refresh').click(); true");
  await waitFor("document.getElementById('prov-source').textContent.includes('CelesTrak GP (live)')", 'live catalog refresh', 60000);
  check(
    'catalog live refresh (CelesTrak GP + SATCAT)',
    await evaluate("document.querySelectorAll('#catalog-rows tr').length === 16"),
    await evaluate("document.getElementById('prov-source').textContent")
  );

  const widths = [320, 390, 768, 1024, 1440, 1920];
  const views = ['overview', 'catalog', 'conjunctions', 'passes', 'live', 'threat', 'entities', 'cot', 'api', 'buyers'];
  const layoutIssues = [];
  for (const width of widths) {
    await setViewport(width, 900);
    await sleep(150);
    for (const view of views) {
      await evaluate(`document.querySelector('.nav-btn[data-view="${view}"]').click(); true`);
      await sleep(120);
      const offenders = await evaluate(layoutProbe);
      if (offenders.length) layoutIssues.push({ width, view, offenders });
    }
  }
  check(
    'no horizontal overflow / hidden clipping at 320-1920 for all views',
    layoutIssues.length === 0,
    layoutIssues.length ? JSON.stringify(layoutIssues).slice(0, 600) : ''
  );

  await setViewport(390, 844);
  await evaluate("document.querySelector('.nav-btn[data-view=\"overview\"]').click(); true");
  await sleep(250);
  await shot('09-overview-390');
  await evaluate("document.querySelector('.nav-btn[data-view=\"passes\"]').click(); true");
  await sleep(250);
  await shot('10-passes-390');
  await setViewport(1440, 1080);

  check('no JS exceptions/console errors', errors.length === 0, errors.slice(0, 5).join(' || '));
  const failed = results.filter((r) => !r.ok);
  console.log(`\nTOTAL ${results.length}, FAILED ${failed.length}  (screenshots: ${SHOTS})`);
  writeFileSync(join(SHOTS, 'ui-results.json'), JSON.stringify({ results, errors, layoutIssues }, null, 2));
  process.exitCode = failed.length ? 1 : 0;
} catch (error) {
  console.error('HARNESS ERROR:', error.message);
  console.error('Collected errors:', errors.slice(0, 8));
  process.exitCode = 2;
} finally {
  try {
    ws?.close();
  } catch {
    /* closing a dead socket is fine */
  }
  chrome.kill('SIGTERM');
  await new Promise((resolve) => {
    if (chrome.exitCode !== null) {
      resolve();
      return;
    }
    chrome.once('exit', resolve);
    setTimeout(resolve, 2000);
  });
  try {
    rmSync(PROFILE, { recursive: true, force: true, maxRetries: 5, retryDelay: 120 });
  } catch {
    /* Chrome may still be flushing its profile; the temp dir is harmless */
  }
}