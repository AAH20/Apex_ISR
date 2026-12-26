/* Apex ISR console — client for the same HTTP API the service exposes.
   No framework, no external requests: ES module + fetch + Canvas 2D. */

import { createGlobe } from './globe.js';

const RAD = Math.PI / 180;

const VIEWS = {
  overview: 'Overview',
  catalog: 'Catalog',
  live: 'Live feeds',
  conjunctions: 'Conjunctions',
  passes: 'Passes',
  threat: 'Threat',
  entities: 'Entities',
  cot: 'CoT export',
  api: 'API reference',
  buyers: "Who it's for",
};

const SAMPLE_OBSERVATIONS = [
  {
    source: 'humint',
    entity_type: 'person',
    name: 'Alice Smith',
    aliases: ['A. Smith'],
    attributes: { role: 'courier' },
    location: [30.0444, 31.2357],
    reliability: 0.8,
  },
  {
    source: 'sigint',
    entity_type: 'person',
    name: 'Alicia Smith',
    attributes: { phone: '+20100' },
    location: [30.05, 31.24],
    reliability: 0.7,
  },
  { source: 'osint', entity_type: 'person', name: 'Alice Smith', aliases: ['A. Smith'] },
  {
    source: 'geoint',
    entity_type: 'vehicle',
    name: 'Truck 14',
    attributes: { plate: 'ABC-1234' },
    location: [30.06, 31.25],
  },
  { source: 'osint', entity_type: 'person', name: 'Bob Jones', attributes: { role: 'logistics' } },
];

const PASS_PRESETS = {
  cairo: { lat: 30.0444, lon: 31.2357, label: 'Cairo' },
  alexandria: { lat: 31.2001, lon: 29.9187, label: 'Alexandria' },
  suez: { lat: 29.9668, lon: 32.5498, label: 'Suez' },
  riyadh: { lat: 24.7136, lon: 46.6753, label: 'Riyadh' },
  dubai: { lat: 25.2048, lon: 55.2708, label: 'Dubai' },
  london: { lat: 51.5074, lon: -0.1278, label: 'London' },
  singapore: { lat: 1.3521, lon: 103.8198, label: 'Singapore' },
  newyork: { lat: 40.7128, lon: -74.006, label: 'New York' },
};

const THREAT_PRESETS = {
  approach: { speed: 760, bearing: 225, range: 0.35, altitude: 4000, hits: 8, size: 20, status: 'confirmed', maneuver: true },
  loiter: { speed: 6, bearing: 90, range: 0.12, altitude: 300, hits: 4, size: 2, status: 'tentative', maneuver: false },
  distant: { speed: 250, bearing: 10, range: 20, altitude: 9000, hits: 2, size: 1, status: 'unknown', maneuver: false },
};

// Illustrative only: generic customer labels, never presented as company data.
const ILLUSTRATIVE_CONTRACT_SCENARIO = {
  as_of: '2026-12-31T00:00:00',
  counts: [6, 9, 14, 22],
  periods_per_year: 1,
  period: 'year',
  spans: [
    { customer_id: 'Customer A', contract_id: 'A-1', started_at: '2025-10-01T00:00:00', ended_at: '2026-04-01T00:00:00' },
    { customer_id: 'Customer A', contract_id: 'A-2', started_at: '2026-01-15T00:00:00', ended_at: null },
    { customer_id: 'Customer B', contract_id: 'B-1', started_at: '2025-12-01T00:00:00', ended_at: '2026-05-01T00:00:00' },
    { customer_id: 'Customer B', contract_id: 'B-2', started_at: '2026-02-01T00:00:00', ended_at: null },
    { customer_id: 'Customer C', contract_id: 'C-1', started_at: '2026-03-01T00:00:00', ended_at: '2026-06-01T00:00:00' },
    { customer_id: 'Customer C', contract_id: 'C-2', started_at: '2026-06-01T00:00:00', ended_at: '2026-09-01T00:00:00' },
    { customer_id: 'Customer C', contract_id: 'C-3', started_at: '2026-08-01T00:00:00', ended_at: '2026-12-01T00:00:00' },
    { customer_id: 'Customer D', contract_id: 'D-1', started_at: '2026-09-01T00:00:00', ended_at: null },
  ],
};

const state = {
  version: '',
  view: 'overview',
  catalog: null,
  byId: new Map(),
  positions: new Map(),
  tracks: new Map(),
  selectedId: null,
  offsetMinutes: 0,
  timelineTimer: null,
  refEpochMs: 0,
  filter: { text: '', regime: 'all' },
  screen: null,
  screenBusy: false,
  screenToken: 0,
  passes: null,
  passesBusy: false,
  passesToken: 0,
  live: { hazards: null, events: null, aviation: null },
  liveBusy: false,
  liveLoaded: false,
  liveToken: 0,
  catalogRefreshBusy: false,
  globeLive: { hazards: null, events: null, aviation: null },
  globeLiveLoading: { hazards: false, events: false, aviation: false },
  globeLiveLoaded: { hazards: false, events: false, aviation: false },
  globeLayersPrimed: false,
  overlayFeatures: new Map(),
  selectedOverlayKey: null,
  activityFilter: 'all',
  globeReturnFocus: null,
  measureMode: false,
  events: [],
  kvn: '',
  posToken: 0,
  offsetTimer: 0,
  openapiLoaded: false,
  buyersLoaded: false,
  buyersBusy: false,
  buyers: null,
  buyerSignals: [],
  buyerMatchBusy: false,
  buyerMatchToken: 0,
  runbookToken: 0,
  runbookBusy: false,
  evidenceToken: 0,
  evidenceBusy: false,
  briefUrl: '',
  growthBusy: false,
  growthUsingIllustrative: true,
  growthInitialized: false,
  toastTimer: 0,
  paletteItems: [],
  paletteIndex: 0,
};

let globe = null;

/* ── Helpers ─────────────────────────────────────────────────────────── */

function q(id) {
  return document.getElementById(id);
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function fmt(value, digits = 1) {
  if (value === null || value === undefined || value === '') return '–';
  const number = Number(value);
  if (!Number.isFinite(number)) return '–';
  return number.toFixed(digits);
}

function pad2(value) {
  return String(value).padStart(2, '0');
}

function formatUtc(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso ?? '–');
  return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}-${pad2(date.getUTCDate())} ${pad2(date.getUTCHours())}:${pad2(date.getUTCMinutes())} UTC`;
}

function formatUtcPart(iso, withYear = false) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso ?? '–');
  const month = pad2(date.getUTCMonth() + 1);
  const day = pad2(date.getUTCDate());
  const time = `${pad2(date.getUTCHours())}:${pad2(date.getUTCMinutes())}`;
  return withYear ? `${date.getUTCFullYear()}-${month}-${day}` : `${month}-${day} ${time}`;
}

function offsetLabel(minutes = state.offsetMinutes) {
  if (minutes === 0) return 'T+0';
  return minutes > 0 ? `T+${minutes}` : `T-${Math.abs(minutes)}`;
}

function pictureEpochText() {
  if (!state.refEpochMs) return '';
  return formatUtc(new Date(state.refEpochMs + state.offsetMinutes * 60000).toISOString());
}

function updateTimeLabels() {
  const label = `${offsetLabel()} min`;
  const out = q('time-offset-out');
  if (out) out.textContent = label;
  const sub = q('globe-sub');
  if (sub) {
    const when = pictureEpochText();
    sub.textContent = `Sub-satellite points · ${label}${when ? ` · ${when}` : ''}`;
  }
}

function regimeClass(regime) {
  return `badge badge-${String(regime || 'muted').toLowerCase()}`;
}

function toast(message, isError = false) {
  const node = q('toast');
  if (!node) return;
  node.textContent = message;
  node.classList.toggle('error', isError);
  node.classList.add('show');
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => node.classList.remove('show'), 3200);
}

async function api(method, path, body) {
  const init = { method, headers: { Accept: 'application/json' }, cache: 'no-store' };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    throw new Error(`Network error: ${error.message}`);
  }
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) {
    let detail = text.slice(0, 300);
    if (data && data.detail !== undefined) {
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    }
    throw new Error(`HTTP ${response.status}: ${detail}`);
  }
  return data;
}

async function copyText(text, label) {
  if (!text) {
    toast('Nothing to copy', true);
    return;
  }
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      toast(`${label} copied`);
      return;
    }
  } catch {
    /* fall through to the legacy path */
  }
  const helper = document.createElement('textarea');
  helper.value = text;
  helper.setAttribute('readonly', '');
  helper.style.position = 'fixed';
  helper.style.opacity = '0';
  document.body.appendChild(helper);
  helper.select();
  const ok = document.execCommand && document.execCommand('copy');
  helper.remove();
  toast(ok ? `${label} copied` : 'Copy blocked by the browser', !ok);
}

/* ── Health, info, catalog ───────────────────────────────────────────── */

async function refreshHealth() {
  const dot = q('api-dot');
  const text = q('api-status-text');
  try {
    const health = await api('GET', '/health');
    const ok = Boolean(health && health.status === 'ok');
    dot.className = `dot ${ok ? 'ok' : 'down'}`;
    text.textContent = ok ? `API online · v${health.version}` : 'API degraded';
  } catch {
    dot.className = 'dot down';
    text.textContent = 'API unreachable';
  }
}

function countRegimes(objects) {
  const counts = { LEO: 0, MEO: 0, GEO: 0 };
  for (const obj of objects) {
    if (counts[obj.regime] !== undefined) counts[obj.regime] += 1;
  }
  return counts;
}

function applyCatalog(catalog) {
  state.catalog = catalog;
  state.byId = new Map(catalog.objects.map((obj) => [obj.id, obj]));
  state.refEpochMs = Date.parse(catalog.epoch_end_utc || catalog.fetched_utc) || Date.now();
  updateTimeLabels();
  populatePassObjects();
  const counts = countRegimes(catalog.objects);

  q('tile-objects').textContent = String(catalog.objects.length);
  q('tile-regimes').textContent = `${counts.LEO} LEO · ${counts.MEO} MEO · ${counts.GEO} GEO`;
  q('legend-leo').textContent = String(counts.LEO);
  q('legend-meo').textContent = String(counts.MEO);
  q('legend-geo').textContent = String(counts.GEO);
  q('count-catalog').textContent = String(catalog.objects.length);
  q('rail-epoch').textContent = `CelesTrak · ${counts.LEO} LEO / ${counts.MEO} MEO / ${counts.GEO} GEO`;

  const epochDate = new Date(catalog.epoch_end_utc);
  q('tile-epoch').textContent = formatUtcPart(catalog.epoch_end_utc, true);
  q('tile-epoch-sub').textContent = Number.isNaN(epochDate.getTime())
    ? ''
    : `latest elset ${pad2(epochDate.getUTCHours())}:${pad2(epochDate.getUTCMinutes())} UTC`;

  q('prov-source').textContent = catalog.source || 'CelesTrak';
  q('prov-fetched').textContent = formatUtc(catalog.fetched_utc);
  q('prov-epochs').textContent = `${formatUtcPart(catalog.epoch_start_utc)} → ${formatUtcPart(catalog.epoch_end_utc)} UTC`;
  q('prov-note').textContent = catalog.note || '';

  renderCatalog();
}

async function loadCatalog() {
  const catalog = await api('GET', '/v1/catalog');
  if (!catalog || !Array.isArray(catalog.objects)) throw new Error('Catalog response is malformed');
  applyCatalog(catalog);
}

async function refreshCatalogLive() {
  if (state.catalogRefreshBusy) return;
  if (state.screenBusy) {
    toast('Screening in progress; refresh the catalog again in a moment');
    return;
  }
  state.catalogRefreshBusy = true;
  const button = q('catalog-refresh');
  button.disabled = true;
  button.textContent = 'Refreshing…';
  try {
    const catalog = await api('GET', '/v1/catalog/live');
    if (!catalog || !Array.isArray(catalog.objects)) throw new Error('Live catalog response is malformed');
    applyCatalog(catalog);
    state.screen = null;
    state.events = [];
    state.kvn = '';
    state.passes = null;
    q('events-rows').innerHTML = '';
    q('events-table-wrap').hidden = true;
    q('events-empty').hidden = false;
    q('events-empty').textContent = 'Catalog refreshed — screening again…';
    q('cdm-empty').hidden = false;
    q('cdm-detail').hidden = true;
    q('cdm-badge').textContent = 'no event selected';
    q('cdm-badge').className = 'badge badge-muted';
    refreshPositions();
    runScreen();
    const fallback = Array.isArray(catalog.fallback_ids) && catalog.fallback_ids.length
      ? ` · ${catalog.fallback_ids.length} snapshot fallback`
      : '';
    toast(`Catalog refreshed from ${catalog.source} · ${catalog.objects.length} objects${fallback}`);
  } catch (error) {
    toast(`Live catalog refresh failed: ${error.message}`, true);
  } finally {
    state.catalogRefreshBusy = false;
    button.disabled = false;
    button.textContent = 'Refresh from CelesTrak';
  }
}

function filteredObjects() {
  if (!state.catalog) return [];
  const needle = state.filter.text.trim().toLowerCase();
  return state.catalog.objects.filter((obj) => {
    if (state.filter.regime !== 'all' && obj.regime !== state.filter.regime) return false;
    if (!needle) return true;
    return obj.name.toLowerCase().includes(needle) || String(obj.id).toLowerCase().includes(needle);
  });
}

function renderCatalog() {
  if (!state.catalog) return;
  const rows = filteredObjects();
  const total = state.catalog.objects.length;
  q('catalog-count').textContent = rows.length === total ? `${total} objects` : `${rows.length} of ${total} objects`;
  const body = q('catalog-rows');
  const empty = q('catalog-empty');
  if (!rows.length) {
    body.innerHTML = '';
    q('catalog-empty').textContent = 'No objects match this filter.';
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  body.innerHTML = rows
    .map((obj) => {
      const pos = state.positions.get(obj.id);
      const selectedClass = obj.id === state.selectedId ? ' aria-selected="true"' : '';
      return (
        `<tr data-id="${escapeHtml(obj.id)}"${selectedClass}>` +
        `<td><span class="obj-name">${escapeHtml(obj.name)}</span><span class="obj-id">NORAD ${escapeHtml(obj.id)} · ${escapeHtml(obj.category || 'object')}</span></td>` +
        `<td><span class="${regimeClass(obj.regime)}">${escapeHtml(obj.regime)}</span></td>` +
        `<td class="num">${fmt(obj.inclination_deg, 2)}</td>` +
        `<td class="num">${fmt(obj.period_minutes, 2)}</td>` +
        `<td class="num" data-alt="${escapeHtml(obj.id)}">${pos ? fmt(pos.alt, 1) : '–'}</td>` +
        `<td>${escapeHtml(formatUtc(obj.epoch_utc))}</td>` +
        `<td><div class="actions">` +
        `<button class="btn btn-sm" type="button" data-act="globe" data-id="${escapeHtml(obj.id)}">Globe</button>` +
        `<button class="btn btn-sm" type="button" data-act="cot" data-id="${escapeHtml(obj.id)}">CoT</button>` +
        `</div></td></tr>`
      );
    })
    .join('');
}

function refreshCatalogAltitudes() {
  for (const cell of document.querySelectorAll('#catalog-rows [data-alt]')) {
    const pos = state.positions.get(cell.dataset.alt);
    cell.textContent = pos ? fmt(pos.alt, 1) : '–';
  }
}

/* ── Positions and globe ─────────────────────────────────────────────── */

async function refreshPositions() {
  if (!state.catalog) return;
  const token = ++state.posToken;
  const offset = state.offsetMinutes;
  const refMs = state.refEpochMs;
  const leading = [0, 6, 12, 18, 24, 30, 36, 42, 48, 54, 60, 66, 72, 78, 84, 90, 96];

  const results = await Promise.all(
    state.catalog.objects.map(async (obj) => {
      const base = (refMs - Date.parse(obj.epoch_utc)) / 60000 + offset;
      try {
        const res = await api('POST', '/v1/propagate', {
          line1: obj.line1,
          line2: obj.line2,
          tsince_minutes: leading.map((delta) => base + delta),
          geodetic: true,
        });
        return { id: obj.id, states: res.states };
      } catch (error) {
        return { id: obj.id, error: error.message };
      }
    })
  );
  if (token !== state.posToken) return;

  const positions = new Map();
  const tracks = new Map();
  let failures = 0;
  for (const item of results) {
    if (!item.states || !item.states.length) {
      failures += 1;
      continue;
    }
    const first = item.states[0];
    const speed = Math.hypot(...first.velocity_km_s);
    positions.set(item.id, { lat: first.latitude_deg, lon: first.longitude_deg, alt: first.altitude_km, speed });
    tracks.set(item.id, item.states.map((s) => ({ lat: s.latitude_deg, lon: s.longitude_deg })));
  }
  state.positions = positions;
  state.tracks = tracks;
  if (globe) globe.setData(state.catalog.objects, positions, tracks, refMs + offset * 60000);
  refreshCatalogAltitudes();
  renderInspector();
  if (failures) toast(`${failures} object${failures > 1 ? 's' : ''} could not be propagated`, true);
}

function scheduleOffsetRefresh() {
  window.clearTimeout(state.offsetTimer);
  state.offsetTimer = window.setTimeout(refreshPositions, 160);
}

function selectObject(id) {
  state.selectedOverlayKey = null;
  state.selectedId = id || null;
  if (globe) {
    globe.clearOverlaySelection();
    globe.setSelected(state.selectedId);
  }
  renderInspector();
  renderCatalog();
  syncActivitySelection();
}

function renderInspector() {
  const overlayDetail = q('overlay-detail');
  const feature = state.selectedOverlayKey ? state.overlayFeatures.get(state.selectedOverlayKey) : null;
  const obj = !feature && state.selectedId ? state.byId.get(state.selectedId) : null;
  const empty = q('inspector-empty');
  const detail = q('inspector-detail');
  const badge = q('inspector-badge');
  if (feature) {
    empty.hidden = true;
    detail.hidden = true;
    overlayDetail.hidden = false;
    badge.hidden = false;
    badge.textContent = feature.badge;
    badge.className = feature.badgeClass;
    overlayDetail.innerHTML =
      `<div class="inspector-title"><span>${escapeHtml(feature.title)}</span></div>` +
      `<div class="inspector-id">${escapeHtml(feature.kindLabel)}</div>` +
      `<dl class="kv">` +
      feature.rows
        .map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd>`)
        .join('') +
      `</dl>` +
      `<div class="row mt">` +
      `<button class="btn btn-sm" type="button" data-overlay-locate="${escapeHtml(feature.key)}">Center</button>` +
      `<button class="btn btn-sm" type="button" data-overlay-nav="${escapeHtml(feature.view)}">${escapeHtml(feature.viewLabel)}</button>` +
      `</div>`;
    return;
  }
  overlayDetail.hidden = true;
  overlayDetail.innerHTML = '';
  if (!obj) {
    empty.hidden = false;
    detail.hidden = true;
    badge.hidden = true;
    return;
  }
  const pos = state.positions.get(obj.id);
  empty.hidden = true;
  detail.hidden = false;
  badge.hidden = false;
  badge.textContent = obj.regime;
  badge.className = regimeClass(obj.regime);
  detail.innerHTML =
    `<div class="inspector-title"><span>${escapeHtml(obj.name)}</span></div>` +
    `<div class="inspector-id">NORAD ${escapeHtml(obj.id)} · ${escapeHtml(obj.category || 'object')} · ${escapeHtml(offsetLabel())} min</div>` +
    `<dl class="kv">` +
    `<dt>Latitude</dt><dd>${pos ? `${fmt(pos.lat, 2)}°` : '–'}</dd>` +
    `<dt>Longitude</dt><dd>${pos ? `${fmt(pos.lon, 2)}°` : '–'}</dd>` +
    `<dt>Altitude</dt><dd>${pos ? `${fmt(pos.alt, 1)} km` : '–'}</dd>` +
    `<dt>Speed</dt><dd>${pos ? `${fmt(pos.speed, 3)} km/s` : '–'}</dd>` +
    `<dt>Inclination</dt><dd>${fmt(obj.inclination_deg, 2)}°</dd>` +
    `<dt>Period</dt><dd>${fmt(obj.period_minutes, 2)} min</dd>` +
    `<dt>Apogee × perigee</dt><dd>${fmt(obj.apogee_km, 0)} × ${fmt(obj.perigee_km, 0)} km</dd>` +
    `<dt>Epoch</dt><dd>${escapeHtml(formatUtc(obj.epoch_utc))}</dd>` +
    `</dl>` +
    `<div class="row mt">` +
    `<button class="btn btn-sm" type="button" data-inspector="globe">Center on globe</button>` +
    `<button class="btn btn-sm" type="button" data-inspector="cot">Use in CoT</button>` +
    `</div>`;
}

/* ── Globe live layers ───────────────────────────────────────────────── */

const GLOBE_LAYER_DEFS = [
  { id: 'layer-hazards', data: 'hazards', path: '/v1/live/hazards?limit=25', label: 'Hazards', countId: 'count-globe-hazards' },
  { id: 'layer-conflicts', data: 'events', path: '/v1/live/events?limit=15', label: 'Conflicts', countId: 'count-globe-conflicts' },
  {
    id: 'layer-aircraft',
    data: 'aviation',
    path: '/v1/live/aviation?lat=30.0444&lon=31.2357&radius_nm=250',
    label: 'Aircraft',
    countId: 'count-globe-aircraft',
  },
];

const HAZARD_COLORS = {
  earthquake: '#ffb454',
  wildfires: '#ff7a45',
  severeStorms: '#5cc8ff',
  volcanoes: '#ff6b6b',
  floods: '#4fb6ff',
  drought: '#e3c16f',
  dustHaze: '#d0a35c',
  landslides: '#c792ea',
  snow: '#bfe8ff',
  seaLakeIce: '#9bd8ff',
  tempExtremes: '#ff9f6b',
  'tropical-cyclone': '#ffc857',
  outbreak: '#c792ea',
  disaster: '#ff6b6b',
};

function overlayCoord(value) {
  if (value === null || value === undefined || value === '') return Number.NaN;
  return Number(value);
}

function hazardPriority(magnitude, severity, kind) {
  if (Number.isFinite(magnitude)) return 40 + magnitude * 5;
  if (severity === 'Red') return 94;
  if (severity === 'Orange') return 82;
  if (severity === 'Green') return 58;
  if (kind === 'outbreak') return 76;
  return 60;
}

function addHazardOverlays(data, add) {
  let count = 0;
  const push = (item, section, index) => {
    if (count >= 60) return;
    const lat = overlayCoord(item.latitude);
    const lon = overlayCoord(item.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    const kind = String(item.kind || 'hazard');
    const color = HAZARD_COLORS[kind] || '#ffb454';
    const magnitude = Number(item.magnitude);
    const size = Number.isFinite(magnitude) ? Math.min(6.2, Math.max(2.8, 2.4 + magnitude * 0.55)) : 3.1;
    const title = String(item.title || kind.replaceAll('-', ' '));
    let label = title;
    if (Number.isFinite(magnitude) && kind === 'earthquake') label = `M${fmt(magnitude, 1)}`;
    else if (kind === 'outbreak') label = 'Outbreak';
    else if (label.length > 20) label = `${label.slice(0, 19)}…`;
    const rows = [
      ['Source', item.source || '–'],
      ['Category', kind.replaceAll('-', ' ')],
      ['Time', item.time_utc ? formatUtc(item.time_utc) : '–'],
      ['Coordinates', `${fmt(lat, 2)}°, ${fmt(lon, 2)}°`],
    ];
    if (item.severity) rows.splice(2, 0, ['Severity', String(item.severity)]);
    if (item.magnitude != null) rows.push(['Magnitude', `M${fmt(item.magnitude, 1)}`]);
    if (item.depth_km != null) rows.push(['Depth', `${fmt(item.depth_km, 1)} km`]);
    if (item.intensity_kt != null) rows.push(['Intensity', `${fmt(item.intensity_kt, 0)} kt`]);
    add(
      { key: `hazard:${section}:${index}`, kind: 'hazard', lat, lon, color, size, label },
      {
        title,
        kindLabel: `Live hazard · ${kind.replaceAll('-', ' ')}`,
        badge: 'HAZARD',
        badgeClass: 'badge badge-warn',
        rows,
        view: 'live',
        viewLabel: 'Open live hazards',
        priority: hazardPriority(magnitude, item.severity, kind),
        time_utc: item.time_utc || null,
      }
    );
    count += 1;
  };
  const quakes = Array.isArray(data.earthquakes) ? data.earthquakes : [];
  const strong = quakes.filter((item) => Number(item.magnitude) >= 2.5).slice(0, 12);
  const chosen = strong.length
    ? strong
    : [...quakes].sort((a, b) => Number(b.magnitude || 0) - Number(a.magnitude || 0)).slice(0, 5);
  chosen.forEach((item, index) => push(item, 'earthquakes', index));
  for (const section of ['natural_events', 'disasters', 'tropical_cyclones', 'outbreaks']) {
    const items = Array.isArray(data[section]) ? data[section] : [];
    items.slice(0, 20).forEach((item, index) => push(item, section, index));
  }
  return count;
}

function addConflictOverlays(data, add) {
  let count = 0;
  const conflicts = Array.isArray(data.conflicts) ? data.conflicts : [];
  conflicts.forEach((item, index) => {
    const lat = overlayCoord(item.latitude);
    const lon = overlayCoord(item.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    const title = String(item.name || item.short_name || 'Conflict');
    add(
      {
        key: `conflict:${index}`,
        kind: 'conflict',
        lat,
        lon,
        color: item.has_frontline ? '#ff7a90' : '#ff9f6b',
        ring: Boolean(item.has_frontline),
        label: title,
      },
      {
        title,
        kindLabel: 'Verified conflict zone',
        badge: 'CONFLICT',
        badgeClass: 'badge badge-danger',
        rows: [
          ['Source', item.source || 'GeoConfirmed'],
          ['Start', item.start_date ? formatUtc(item.start_date) : '–'],
          ['Coordinates', `${fmt(lat, 2)}°, ${fmt(lon, 2)}°`],
          ['Frontline', item.has_frontline ? 'yes' : 'no'],
        ],
        view: 'live',
        viewLabel: 'Open conflict feed',
        priority: item.has_frontline ? 96 : 70,
        time_utc: item.start_date || null,
      }
    );
    count += 1;
  });
  return count;
}

function addAircraftOverlays(data, add) {
  let count = 0;
  const items = Array.isArray(data.aircraft) ? data.aircraft : [];
  items.slice(0, 40).forEach((item, index) => {
    const lat = overlayCoord(item.latitude);
    const lon = overlayCoord(item.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    const title = String(item.callsign || item.hex || 'Aircraft');
    const rows = [
      ['Registration', item.registration || '–'],
      ['Type', item.type || '–'],
      ['Altitude', item.altitude_ft == null ? '–' : `${fmt(item.altitude_ft, 0)} ft`],
      ['Ground speed', item.ground_speed_kts == null ? '–' : `${fmt(item.ground_speed_kts, 0)} kt`],
      ['Track', item.track_deg == null ? '–' : `${fmt(item.track_deg, 0)}°`],
      ['Squawk', item.squawk || '–'],
      ['Source', 'adsb.lol'],
    ];
    if (item.emergency) rows.unshift(['Emergency', String(item.emergency)]);
    add(
      {
        key: `aircraft:${item.hex || index}:${index}`,
        kind: 'aircraft',
        lat,
        lon,
        color: item.military ? '#ffc857' : '#7fe0a3',
        label: title,
        track: Number(item.track_deg) || 0,
        title,
      },
      {
        title,
        kindLabel: `Live aircraft · ${item.type || 'unknown type'}${item.military ? ' · military' : ''}`,
        badge: 'AIRCRAFT',
        badgeClass: item.military ? 'badge badge-warn' : 'badge badge-ok',
        rows,
        view: 'live',
        viewLabel: 'Open air traffic',
        priority: item.emergency ? 100 : item.military ? 78 : 35,
        time_utc: null,
      }
    );
    count += 1;
  });
  return count;
}

function syncActivitySelection() {
  document.querySelectorAll('#live-activity-list .activity-item').forEach((button) => {
    button.setAttribute('aria-pressed', button.dataset.overlayKey === state.selectedOverlayKey ? 'true' : 'false');
  });
}

function renderLiveActivity() {
  const list = q('live-activity-list');
  const empty = q('live-activity-empty');
  const summary = q('live-activity-summary');
  if (!list || !empty || !summary) return;
  const features = [...state.overlayFeatures.values()];
  const loading = Object.values(state.globeLiveLoading).some(Boolean);
  const counts = { all: features.length, hazard: 0, conflict: 0, aircraft: 0 };
  for (const feature of features) {
    const kind = String(feature.badge || '').toLowerCase();
    if (counts[kind] !== undefined) counts[kind] += 1;
  }
  for (const [kind, count] of Object.entries(counts)) {
    const node = q(`activity-count-${kind}`);
    if (node) node.textContent = String(count);
  }
  const filter = Object.prototype.hasOwnProperty.call(counts, state.activityFilter) ? state.activityFilter : 'all';
  document.querySelectorAll('.activity-filter').forEach((button) => {
    button.setAttribute('aria-pressed', button.dataset.activityFilter === filter ? 'true' : 'false');
  });
  const labels = { all: 'live', hazard: 'hazards', conflict: 'conflicts', aircraft: 'aircraft' };
  const filtered = filter === 'all' ? features : features.filter((feature) => String(feature.badge || '').toLowerCase() === filter);
  if (!filtered.length) {
    list.innerHTML = '';
    empty.hidden = false;
    if (!features.length) {
      empty.textContent = loading ? 'Loading live layers…' : 'No live features for the active layers.';
      summary.textContent = loading ? 'loading…' : 'none';
    } else {
      empty.textContent = `No ${filter} features for the active layers.`;
      summary.textContent = `0 ${labels[filter]}`;
    }
    return;
  }
  const ranked = filtered.sort(
    (a, b) => (b.priority || 0) - (a.priority || 0) || String(b.time_utc || '').localeCompare(String(a.time_utc || ''))
  );
  const shown = ranked.slice(0, filter === 'all' ? 5 : 6);
  empty.hidden = true;
  summary.textContent = `${filtered.length} ${labels[filter]} · top ${shown.length} by priority`;
  summary.title = 'Sorted by priority (emergency, frontline, severity), then newest first';
  // All interpolated values pass through escapeHtml; no raw provider HTML is inserted.
  list.innerHTML = shown
    .map((feature) => {
      const active = feature.key === state.selectedOverlayKey;
      const meta = [feature.badge, feature.time_utc ? `${formatUtcPart(feature.time_utc)} UTC` : '']
        .filter(Boolean)
        .join(' · ');
      return (
        `<button class="activity-item" type="button" data-overlay-key="${escapeHtml(feature.key)}"` +
        ` data-kind="${escapeHtml(String(feature.badge || '').toLowerCase())}"` +
        ` aria-pressed="${active ? 'true' : 'false'}" title="${escapeHtml(`${feature.title} · ${feature.kindLabel}`)}">` +
        `<span class="activity-dot" aria-hidden="true"></span>` +
        `<span class="activity-body"><span class="activity-title">${escapeHtml(feature.title)}</span>` +
        `<span class="activity-meta">${escapeHtml(meta)}</span></span>` +
        `</button>`
      );
    })
    .join('');
}

function rebuildGlobeOverlays() {
  const features = new Map();
  const overlays = [];
  const errors = [];
  const stamps = [];
  let pending = 0;
  let active = 0;
  const add = (overlay, feature) => {
    features.set(overlay.key, { ...feature, key: overlay.key });
    overlays.push(overlay);
  };
  for (const def of GLOBE_LAYER_DEFS) {
    const checkbox = q(def.id);
    const countEl = q(def.countId);
    if (!checkbox || !countEl) continue;
    if (!checkbox.checked) {
      countEl.textContent = 'off';
      countEl.removeAttribute('title');
      continue;
    }
    active += 1;
    const data = state.globeLive[def.data];
    const loading = state.globeLiveLoading[def.data];
    if (!data) {
      countEl.textContent = loading ? '…' : '–';
      if (loading) pending += 1;
      continue;
    }
    if (data.error) {
      countEl.textContent = 'error';
      countEl.title = data.error;
      errors.push(`${def.label}: ${data.error}`);
      continue;
    }
    countEl.removeAttribute('title');
    if (data.fetched_utc) stamps.push(data.fetched_utc);
    let mapped = 0;
    if (def.data === 'hazards') mapped = addHazardOverlays(data, add);
    else if (def.data === 'events') mapped = addConflictOverlays(data, add);
    else mapped = addAircraftOverlays(data, add);
    countEl.textContent = String(mapped);
    countEl.title = `${mapped} plotted from ${def.label.toLowerCase()}`;
  }
  state.overlayFeatures = features;
  if (globe) globe.setOverlays(overlays);
  if (state.selectedOverlayKey && !features.has(state.selectedOverlayKey)) {
    state.selectedOverlayKey = null;
    if (globe) globe.clearOverlaySelection();
    renderInspector();
  }
  renderLiveActivity();
  const status = q('globe-layers-status');
  if (!status) return;
  if (errors.length) {
    status.textContent = `degraded · ${errors.length} layer${errors.length === 1 ? '' : 's'} unavailable`;
    status.title = errors.join(' | ');
    status.classList.add('is-warn');
  } else if (pending) {
    status.textContent = 'loading live layers…';
    status.title = '';
    status.classList.remove('is-warn');
  } else {
    status.classList.remove('is-warn');
    status.title = '';
    if (!active) status.textContent = 'live layers off';
    else if (stamps.length) status.textContent = `updated ${formatUtcPart(stamps.sort()[stamps.length - 1])} UTC`;
    else status.textContent = 'live layers ready';
  }
}

async function loadGlobeLayer(dataKey) {
  if (state.globeLiveLoading[dataKey]) return;
  const def = GLOBE_LAYER_DEFS.find((item) => item.data === dataKey);
  if (!def) return;
  const existing = state.globeLive[dataKey];
  if (existing && !existing.error) return;
  state.globeLiveLoading[dataKey] = true;
  state.globeLiveLoaded[dataKey] = true;
  rebuildGlobeOverlays();
  try {
    state.globeLive[dataKey] = await api('GET', def.path);
  } catch (error) {
    state.globeLive[dataKey] = { error: error.message || String(error) };
  } finally {
    state.globeLiveLoading[dataKey] = false;
    rebuildGlobeOverlays();
  }
}

function primeGlobeLayers() {
  for (const def of GLOBE_LAYER_DEFS) {
    const checkbox = q(def.id);
    if (checkbox && checkbox.checked) loadGlobeLayer(def.data);
  }
  rebuildGlobeOverlays();
}

function setupGlobeLayerInputs() {
  for (const def of GLOBE_LAYER_DEFS) {
    const checkbox = q(def.id);
    if (!checkbox) continue;
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) loadGlobeLayer(def.data);
      rebuildGlobeOverlays();
    });
  }
}

function selectOverlay(key) {
  if (!key || !state.overlayFeatures.has(key)) return;
  state.selectedOverlayKey = key;
  state.selectedId = null;
  if (globe) {
    globe.setSelected(null);
    globe.setOverlaySelected(key);
  }
  renderInspector();
  renderCatalog();
  syncActivitySelection();
}

/* ── Conjunction screening ───────────────────────────────────────────── */

function screenParams() {
  const windowMinutes = Number(q('scr-window').value);
  const stepMinutes = Number(q('scr-step').value);
  const thresholdKm = Number(q('scr-threshold').value);
  const hardBody = Number(q('scr-hbr').value);
  if (!(windowMinutes > 0) || !(stepMinutes > 0) || !(thresholdKm > 0) || !(hardBody >= 0)) {
    throw new Error('Screening parameters must be positive numbers.');
  }
  return { window_minutes: windowMinutes, step_minutes: stepMinutes, threshold_km: thresholdKm, hard_body_radius: hardBody };
}

function pairNames(event) {
  const first = state.byId.get(String(event.object1));
  const second = state.byId.get(String(event.object2));
  return [first ? first.name : `#${event.object1}`, second ? second.name : `#${event.object2}`];
}

async function runScreen() {
  if (!state.catalog) {
    toast('Catalog is not loaded yet', true);
    return;
  }
  if (state.screenBusy) return;
  let params;
  try {
    params = screenParams();
  } catch (error) {
    toast(error.message, true);
    return;
  }
  state.screenBusy = true;
  const button = q('scr-submit');
  button.disabled = true;
  button.textContent = 'Screening…';
  q('screen-runtime').textContent = 'screening…';
  const token = ++state.screenToken;
  try {
    const started = performance.now();
    const result = await api('POST', '/v1/screen', {
      tles: state.catalog.objects.map((obj) => ({ line1: obj.line1, line2: obj.line2 })),
      ...params,
    });
    if (token !== state.screenToken) return;
    const elapsed = Math.round(performance.now() - started);
    state.screen = result;
    state.events = Array.isArray(result.conjunction_events) ? result.conjunction_events : [];
    renderScreen(result, elapsed);
    if (state.events.length) analyzeEvent(state.events[0]);
  } catch (error) {
    q('screen-runtime').textContent = 'failed';
    toast(`Screening failed: ${error.message}`, true);
  } finally {
    if (token === state.screenToken) {
      state.screenBusy = false;
      button.disabled = false;
      button.textContent = 'Screen catalog';
    }
  }
}

function renderScreen(result, elapsed) {
  const events = state.events;
  q('scr-pairs').textContent = String(result.pairs_screened);
  q('scr-objects').textContent = `${result.objects_screened} objects`;
  q('scr-samples').textContent = String(result.samples_per_object);
  q('scr-events').textContent = String(events.length);
  q('scr-events-sub').textContent = `≤ ${fmt(result.threshold_km, 1)} km over ${fmt(result.window_minutes, 0)} min`;

  const epoch = new Date(result.reference_epoch_utc);
  q('scr-epoch').textContent = Number.isNaN(epoch.getTime())
    ? '–'
    : `${epoch.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })}`;
  q('scr-epoch-sub').textContent = Number.isNaN(epoch.getTime())
    ? ''
    : `${pad2(epoch.getUTCHours())}:${pad2(epoch.getUTCMinutes())} UTC · latest elset`;
  q('screen-runtime').textContent = `computed in ${elapsed} ms · ${result.pairs_screened} pairs`;

  q('count-events').textContent = String(events.length);
  q('tile-events').textContent = String(events.length);
  q('tile-events-scope').textContent = `≤ ${fmt(result.threshold_km, 0)} km`;
  q('tile-events-sub').textContent = `over ${fmt(result.window_minutes, 0)} min from the reference epoch`;
  if (events.length) {
    const closest = events[0];
    const [nameA, nameB] = pairNames(closest);
    q('tile-closest').innerHTML = `${fmt(closest.miss_distance_km, 1)}<small>km</small>`;
    q('tile-closest-sub').textContent = `${nameA} × ${nameB} · T+${fmt(closest.tca_minutes, 1)} min`;
  } else {
    q('tile-closest').textContent = 'none';
    q('tile-closest-sub').textContent = 'no pair within threshold';
  }

  q('events-count').textContent = events.length ? `${events.length} event${events.length > 1 ? 's' : ''} · ≤ ${fmt(result.threshold_km, 1)} km` : '0 events';
  const empty = q('events-empty');
  const wrap = q('events-table-wrap');
  if (!events.length) {
    empty.textContent = `No pair came within ${fmt(result.threshold_km, 1)} km over ${fmt(result.window_minutes, 0)} minutes. Widen the threshold or the window and screen again.`;
    empty.hidden = false;
    wrap.hidden = true;
  } else {
    empty.hidden = true;
    wrap.hidden = false;
    q('events-rows').innerHTML = events
      .map((event, index) => {
        const [nameA, nameB] = pairNames(event);
        return (
          `<tr data-event="${index}">` +
          `<td class="wrap"><span class="obj-name">${escapeHtml(nameA)}</span> × ${escapeHtml(nameB)}</td>` +
          `<td class="num">${fmt(event.tca_minutes, 1)}</td>` +
          `<td class="num">${fmt(event.miss_distance_km, 1)}</td>` +
          `<td class="num">${fmt(event.hard_body_radius_m, 0)}</td>` +
          `<td><div class="actions"><button class="btn btn-sm" type="button" data-act="analyze" data-index="${index}">Analyze CDM</button></div></td>` +
          `</tr>`
        );
      })
      .join('');
  }

  state.kvn = '';
  q('cdm-empty').hidden = false;
  q('cdm-empty').textContent = 'Pick an event and choose “Analyze CDM” to refine the closest approach and render the KVN message.';
  q('cdm-detail').hidden = true;
  q('cdm-badge').textContent = 'no event selected';
  q('cdm-badge').className = 'badge badge-muted';
}

function markActiveEvent(index) {
  for (const row of document.querySelectorAll('#events-rows tr')) {
    row.setAttribute('aria-selected', row.dataset.event === String(index) ? 'true' : 'false');
  }
}

async function analyzeEvent(event, index = 0) {
  const first = state.byId.get(String(event.object1));
  const second = state.byId.get(String(event.object2));
  if (!first || !second) return;
  markActiveEvent(index);
  q('cdm-empty').hidden = false;
  q('cdm-empty').textContent = `Computing closest approach for ${first.name} × ${second.name}…`;
  q('cdm-detail').hidden = true;
  q('cdm-badge').textContent = 'computing…';
  q('cdm-badge').className = 'badge badge-muted';
  try {
    const tca = Number(event.tca_minutes);
    // Screening times are minutes after the reference (latest) element epoch;
    // each object must add its own epoch offset so both states are the same instant.
    const offsetFor = (obj) => (state.refEpochMs - Date.parse(obj.epoch_utc)) / 60000;
    const [propA, propB] = await Promise.all([
      api('POST', '/v1/propagate', { line1: first.line1, line2: first.line2, tsince_minutes: [tca + offsetFor(first)] }),
      api('POST', '/v1/propagate', { line1: second.line1, line2: second.line2, tsince_minutes: [tca + offsetFor(second)] }),
    ]);
    const stateA = propA.states[0];
    const stateB = propB.states[0];
    const result = await api('POST', '/v1/conjunction', {
      object1: {
        position: stateA.position_km.map((value) => value * 1000),
        velocity: stateA.velocity_km_s.map((value) => value * 1000),
        object_id: String(first.id),
      },
      object2: {
        position: stateB.position_km.map((value) => value * 1000),
        velocity: stateB.velocity_km_s.map((value) => value * 1000),
        object_id: String(second.id),
      },
      hard_body_radius: Number(event.hard_body_radius_m || 0),
    });
    state.kvn = result.cdm_kvn || '';
    const probability =
      result.collision_probability === null || result.collision_probability === undefined
        ? 'not computed (covariance required)'
        : fmt(result.collision_probability, 3);
    q('cdm-kv').innerHTML =
      `<dt>Pair</dt><dd>${escapeHtml(first.name)} × ${escapeHtml(second.name)}</dd>` +
      `<dt>Refined miss distance</dt><dd>${fmt(result.miss_distance_km, 2)} km</dd>` +
      `<dt>Screen sample miss</dt><dd>${fmt(event.miss_distance_km, 2)} km</dd>` +
      `<dt>Closest approach</dt><dd>T+${fmt(tca, 1)} min</dd>` +
      `<dt>Collision probability</dt><dd>${escapeHtml(probability)}</dd>` +
      `<dt>Hard-body radius</dt><dd>${fmt(result.hard_body_radius_m, 0)} m</dd>`;
    q('cdm-code').textContent = state.kvn;
    q('cdm-empty').hidden = true;
    q('cdm-detail').hidden = false;
    q('cdm-badge').textContent = 'CDM ready';
    q('cdm-badge').className = 'badge badge-ok';
  } catch (error) {
    q('cdm-empty').hidden = false;
    q('cdm-empty').textContent = `CDM analysis failed: ${error.message}`;
    q('cdm-badge').textContent = 'failed';
    q('cdm-badge').className = 'badge badge-danger';
  }
}

/* ── Ground-station passes ───────────────────────────────────────────── */

function populatePassObjects() {
  const select = q('pass-object');
  if (!select || !state.catalog) return;
  const previous = select.value;
  select.innerHTML = state.catalog.objects
    .map((obj) => `<option value="${escapeHtml(obj.id)}">${escapeHtml(obj.name)} · ${escapeHtml(obj.regime)}</option>`)
    .join('');
  const wanted = state.byId.has(previous)
    ? previous
    : state.byId.has('25544')
      ? '25544'
      : state.catalog.objects[0]?.id;
  if (wanted) select.value = wanted;
}

function applyPassPreset() {
  const preset = PASS_PRESETS[q('pass-preset').value];
  if (!preset) return;
  q('pass-lat').value = String(preset.lat);
  q('pass-lon').value = String(preset.lon);
}

function passesParams() {
  const objectId = q('pass-object').value;
  const obj = objectId ? state.byId.get(objectId) : null;
  if (!obj) throw new Error('Choose a catalog object.');
  const lat = Number(q('pass-lat').value);
  const lon = Number(q('pass-lon').value);
  const minElev = Number(q('pass-minelev').value);
  const windowMinutes = Number(q('pass-window').value);
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) throw new Error('Latitude must be within -90 to 90 degrees.');
  if (!Number.isFinite(lon) || lon < -180 || lon > 180) throw new Error('Longitude must be within -180 to 180 degrees.');
  if (!Number.isFinite(minElev) || minElev < 0 || minElev > 90) throw new Error('Minimum elevation must be within 0 to 90 degrees.');
  if (!(windowMinutes > 0)) throw new Error('Window must be positive.');
  return { objectId, obj, lat, lon, minElev, windowMinutes };
}

function stationLabel(presetKey, lat, lon) {
  const preset = PASS_PRESETS[presetKey];
  return `${preset ? preset.label : 'Custom'} · ${fmt(lat, 4)}°, ${fmt(lon, 4)}°`;
}

function formatDuration(seconds) {
  if (!(seconds > 0)) return '–';
  const total = Math.round(seconds);
  const minutes = Math.floor(total / 60);
  const rest = total - minutes * 60;
  return `${minutes}m ${pad2(rest)}s`;
}

async function predictPasses() {
  if (!state.catalog) {
    toast('Catalog is not loaded yet', true);
    return;
  }
  if (state.passesBusy) return;
  let params;
  try {
    params = passesParams();
  } catch (error) {
    toast(error.message, true);
    return;
  }
  const token = ++state.passesToken;
  state.passesBusy = true;
  const button = q('pass-submit');
  button.disabled = true;
  button.textContent = 'Predicting…';
  const started = performance.now();
  try {
    const startIso = new Date(state.refEpochMs + state.offsetMinutes * 60000).toISOString();
    q('pass-picture-time').textContent = `from ${formatUtc(startIso)}`;
    const result = await api('POST', '/v1/passes', {
      line1: params.obj.line1,
      line2: params.obj.line2,
      observer: { latitude_deg: params.lat, longitude_deg: params.lon, altitude_km: 0.0 },
      start_utc: startIso,
      window_minutes: params.windowMinutes,
      min_elevation_deg: params.minElev,
      step_seconds: 30,
    });
    if (token !== state.passesToken) return;
    state.passes = {
      ...result,
      objectId: params.objectId,
      lat: params.lat,
      lon: params.lon,
      presetKey: q('pass-preset').value,
      windowMinutes: params.windowMinutes,
      minElev: params.minElev,
      elapsedMs: performance.now() - started,
    };
    renderPasses();
  } catch (error) {
    if (token === state.passesToken) toast(`Pass prediction failed: ${error.message}`, true);
  } finally {
    if (token === state.passesToken) {
      state.passesBusy = false;
      button.disabled = false;
      button.textContent = 'Predict passes';
    }
  }
}

function renderPasses() {
  const passes = state.passes;
  if (!passes) return;
  const obj = state.byId.get(passes.objectId);
  const name = obj ? `${obj.name} · NORAD ${obj.id}` : `NORAD ${passes.satellite_number}`;
  const count = passes.passes.length;
  q('pass-empty').hidden = true;
  q('pass-detail').hidden = false;
  const badge = q('count-passes');
  if (badge) badge.textContent = String(count);
  if (count) {
    const next = passes.passes[0];
    q('pass-summary').textContent = `${count} pass${count === 1 ? '' : 'es'} · next ${formatUtcPart(next.aos_utc)} UTC`;
  } else {
    q('pass-summary').textContent = 'no complete passes';
  }
  const station = stationLabel(passes.presetKey, passes.lat, passes.lon);
  const windowText = `${fmt(passes.windowMinutes / 60, 1)} h from ${formatUtc(passes.start_utc)} · mask ${fmt(passes.minElev, 0)}°`;
  const next = passes.passes[0];
  q('pass-kv').innerHTML =
    `<dt>Object</dt><dd>${escapeHtml(name)}</dd>` +
    `<dt>Station</dt><dd>${escapeHtml(station)}</dd>` +
    `<dt>Window</dt><dd>${escapeHtml(windowText)}</dd>` +
    `<dt>Next pass</dt><dd>${next ? `${escapeHtml(formatUtc(next.aos_utc))} · max ${fmt(next.max_elevation_deg, 1)}° · ${formatDuration(next.duration_seconds)}` : '–'}</dd>`;
  const wrap = q('pass-table-wrap');
  const none = q('pass-none');
  const body = q('pass-rows');
  if (!count) {
    wrap.hidden = true;
    none.hidden = false;
    none.textContent = `No complete passes above ${fmt(passes.minElev, 0)}° in this ${fmt(passes.windowMinutes / 60, 1)} h window. Lower the mask, widen the window, or pick a LEO object - objects that stay above the mask for the whole window have no rise or set.`;
    body.innerHTML = '';
    return;
  }
  none.hidden = true;
  wrap.hidden = false;
  body.innerHTML = passes.passes
    .map(
      (item) =>
        `<tr>` +
        `<td title="${escapeHtml(item.aos_utc)}">${escapeHtml(formatUtcPart(item.aos_utc))}</td>` +
        `<td title="${escapeHtml(item.tca_utc)}">${escapeHtml(formatUtcPart(item.tca_utc))}</td>` +
        `<td title="${escapeHtml(item.los_utc)}">${escapeHtml(formatUtcPart(item.los_utc))}</td>` +
        `<td class="num">${fmt(item.max_elevation_deg, 1)}°</td>` +
        `<td class="num">${formatDuration(item.duration_seconds)}</td>` +
        `<td class="num">${Math.round(item.aos_azimuth_deg)}° → ${Math.round(item.los_azimuth_deg)}°</td>` +
        `<td><button class="btn btn-sm" type="button" data-pass-tca="${escapeHtml(item.tca_utc)}" data-pass-id="${escapeHtml(passes.objectId)}" title="Show TCA on the globe">Show</button></td>` +
        `</tr>`
    )
    .join('');
}

function showPassOnGlobe(tcaIso, objectId) {
  const tcaMs = Date.parse(tcaIso);
  if (Number.isNaN(tcaMs)) return;
  const slider = q('time-offset');
  const min = Number(slider.min);
  const max = Number(slider.max);
  const wanted = Math.round((tcaMs - state.refEpochMs) / 60000);
  const offset = Math.max(min, Math.min(max, wanted));
  state.offsetMinutes = offset;
  slider.value = String(offset);
  updateTimeLabels();
  selectObject(objectId);
  showView('overview');
  refreshPositions();
  if (offset !== wanted) {
    toast(`TCA is outside the ±${max} min timeline; showing ${offsetLabel()}`);
  }
}

function setupPasses() {
  const form = q('pass-form');
  if (!form) return;
  q('pass-preset').addEventListener('change', applyPassPreset);
  for (const id of ['pass-lat', 'pass-lon']) {
    q(id).addEventListener('input', () => {
      q('pass-preset').value = 'custom';
    });
  }
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    predictPasses();
  });
  q('pass-rows').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-pass-tca]');
    if (!button) return;
    showPassOnGlobe(button.dataset.passTca, button.dataset.passId);
  });
}

/* ── Live feeds ──────────────────────────────────────────────────────── */

function liveSourceBadges(targetId, sources) {
  const node = q(targetId);
  if (!node) return;
  const list = Array.isArray(sources) ? sources : [];
  node.innerHTML = list
    .map((item) => {
      const skipped = item.skipped === true;
      const cls = skipped ? 'skip' : item.ok ? 'ok' : 'fail';
      const label = `${item.id}${skipped ? ' · skipped' : item.ok ? '' : ' · error'}`;
      const tip = item.error ? ` title="${escapeHtml(item.error)}"` : '';
      return `<li class="${cls}"${tip}>${escapeHtml(label)}</li>`;
    })
    .join('');
}

function safeHttpUrl(value) {
  const text = String(value || '');
  return /^https?:\/\//i.test(text) ? text : '';
}

function hasCoords(item) {
  return (
    item &&
    item.latitude !== null &&
    item.latitude !== undefined &&
    item.longitude !== null &&
    item.longitude !== undefined &&
    Number.isFinite(Number(item.latitude)) &&
    Number.isFinite(Number(item.longitude))
  );
}

function renderLive() {
  renderHazards();
  renderEvents();
  renderAviation();
  const stamps = ['hazards', 'events', 'aviation']
    .map((key) => state.live[key] && state.live[key].fetched_utc)
    .filter(Boolean)
    .sort();
  q('live-updated').textContent = stamps.length ? `updated ${formatUtcPart(stamps[stamps.length - 1])} UTC` : 'unavailable';
  const hazards = state.live.hazards;
  if (hazards && !hazards.error) {
    const total =
      (hazards.earthquakes || []).length +
      (hazards.natural_events || []).length +
      (hazards.disasters || []).length +
      (hazards.tropical_cyclones || []).length +
      (hazards.outbreaks || []).length;
    q('count-live').textContent = String(total);
  } else {
    q('count-live').textContent = '–';
  }
}

function renderHazards() {
  const data = state.live.hazards;
  if (!data) return;
  const empty = q('hazards-empty');
  const detail = q('hazards-detail');
  if (data.error) {
    q('hazards-summary').textContent = 'error';
    empty.hidden = false;
    detail.hidden = true;
    empty.textContent = `Hazards unavailable: ${data.error}`;
    return;
  }
  liveSourceBadges('hazards-sources', data.sources);
  const all = [
    ...(data.earthquakes || []),
    ...(data.natural_events || []),
    ...(data.disasters || []),
    ...(data.tropical_cyclones || []),
    ...(data.outbreaks || []),
  ];
  all.sort((a, b) => String(b.time_utc || '').localeCompare(String(a.time_utc || '')));
  const shown = all.slice(0, 25);
  q('hazards-summary').textContent = `${all.length} live item${all.length === 1 ? '' : 's'}`;
  if (!shown.length) {
    empty.hidden = false;
    detail.hidden = true;
    empty.textContent = 'No live hazards returned by the current sources.';
    return;
  }
  empty.hidden = true;
  detail.hidden = false;
  q('hazard-rows').innerHTML = shown
    .map((item) => {
      const kind = String(item.kind || 'event').replaceAll('-', ' ');
      const coords = hasCoords(item) ? `${fmt(item.latitude, 2)}°, ${fmt(item.longitude, 2)}°` : '—';
      const when = item.time_utc ? `${formatUtcPart(item.time_utc)} UTC` : '—';
      const severity = item.severity ? ` <span class="badge badge-muted">${escapeHtml(item.severity)}</span>` : '';
      return (
        `<tr>` +
        `<td><span class="badge badge-muted">${escapeHtml(kind)}</span></td>` +
        `<td class="wrap">${escapeHtml(item.title || '')}${severity}</td>` +
        `<td class="num">${escapeHtml(coords)}</td>` +
        `<td>${escapeHtml(when)}</td>` +
        `<td>${escapeHtml(item.source || '')}</td>` +
        `</tr>`
      );
    })
    .join('');
}

function renderEvents() {
  const data = state.live.events;
  if (!data) return;
  const empty = q('live-events-empty');
  const detail = q('events-detail');
  if (data.error) {
    q('events-summary').textContent = 'error';
    empty.hidden = false;
    detail.hidden = true;
    empty.textContent = `Events unavailable: ${data.error}`;
    return;
  }
  const conflicts = data.conflicts || [];
  const news = data.news || [];
  empty.hidden = true;
  detail.hidden = false;
  q('events-summary').textContent = `${conflicts.length} conflict${conflicts.length === 1 ? '' : 's'} · ${news.length} headline${news.length === 1 ? '' : 's'}`;
  q('conflict-count').textContent = String(conflicts.length);
  q('headline-count').textContent = String(news.length);
  liveSourceBadges('events-sources', data.sources);
  q('conflict-list').innerHTML =
    conflicts
      .map(
        (conflict) =>
          `<li>${escapeHtml(conflict.name || 'Conflict')}${conflict.has_frontline ? '<span class="frontline">frontline</span>' : ''}</li>`
      )
      .join('') || '<li>No conflicts returned.</li>';
  q('headline-list').innerHTML = news.length
    ? news
        .map((item) => {
          const url = safeHttpUrl(item.url);
          const title = url
            ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title || 'Untitled')}</a>`
            : `<span>${escapeHtml(item.title || 'Untitled')}</span>`;
          const meta = [item.domain, item.time_utc ? formatUtcPart(item.time_utc) : null].filter(Boolean).join(' · ');
          return `<li>${title}<span class="headline-meta">${escapeHtml(meta)}</span></li>`;
        })
        .join('')
    : '<li class="headline-empty">No headlines returned (rate limit or empty window).</li>';
  const failed = (data.sources || []).filter((source) => !source.ok).map((source) => `${source.id}: ${source.error || 'error'}`);
  const skipped = (data.sources || []).filter((source) => source.skipped).map((source) => source.id);
  const notes = [];
  if (failed.length) notes.push(`Source errors — ${failed.join('; ')}`);
  if (skipped.length) notes.push(`${skipped.join(', ')} skipped (needs UCDP_ACCESS_TOKEN)`);
  q('events-note').textContent = notes.join(' · ');
  q('events-note').style.color = failed.length ? 'var(--warn)' : '';
}

function renderAviation() {
  const data = state.live.aviation;
  if (!data) return;
  const empty = q('aviation-empty');
  const detail = q('aviation-detail');
  if (data.error) {
    q('aviation-summary').textContent = 'error';
    empty.hidden = false;
    detail.hidden = true;
    empty.textContent = `Aviation unavailable: ${data.error}`;
    return;
  }
  const aircraft = data.aircraft || [];
  const airports = data.airports || [];
  const center = data.center || {};
  const radius = data.radius_nm == null ? '' : `${Math.round(Number(data.radius_nm))} nm`;
  q('aviation-summary').textContent = `${aircraft.length} aircraft · ${airports.length} airports`;
  liveSourceBadges('aviation-sources', data.sources);
  if (!aircraft.length) {
    q('aviation-table-wrap').hidden = true;
    q('aviation-none').hidden = false;
    q('aviation-none').textContent = `No aircraft reported within ${radius} of ${fmt(center.latitude_deg, 2)}°, ${fmt(center.longitude_deg, 2)}°. ADS-B coverage varies by region.`;
  } else {
    q('aviation-none').hidden = true;
    q('aviation-table-wrap').hidden = false;
    q('aviation-rows').innerHTML = aircraft
      .slice(0, 25)
      .map((item) => {
        const callsign = escapeHtml(item.callsign || item.hex || '—');
        const military = item.military ? ' <span class="badge badge-warn">mil</span>' : '';
        const emergency = item.emergency ? ` <span class="badge badge-danger">${escapeHtml(item.emergency)}</span>` : '';
        const altitude = item.altitude_ft == null ? '—' : fmt(item.altitude_ft, 0);
        const speed = item.ground_speed_kts == null ? '—' : fmt(item.ground_speed_kts, 0);
        const track = item.track_deg == null ? '—' : `${fmt(item.track_deg, 0)}°`;
        return (
          `<tr>` +
          `<td>${callsign}${military}${emergency}</td>` +
          `<td>${escapeHtml(item.type || '—')}</td>` +
          `<td class="num">${altitude}</td>` +
          `<td class="num">${speed}</td>` +
          `<td class="num">${track}</td>` +
          `<td>${escapeHtml(item.squawk || '—')}</td>` +
          `</tr>`
        );
      })
      .join('');
  }
  q('aviation-airports').textContent = airports.length
    ? `Nearest airports: ${airports
        .slice(0, 6)
        .map((airport) => `${airport.iata || airport.ident} ${airport.name} (${fmt(airport.distance_km, 1)} km)`)
        .join(' · ')}`
    : 'No airports found within the radius (OurAirports).';
  const faa = data.fa_nas || {};
  const advisories = faa.advisories || [];
  q('aviation-faa').textContent = advisories.length
    ? `US NAS (${faa.updated_utc || 'n/a'}): ${advisories.length} advisory${advisories.length === 1 ? '' : 'ies'} — ${advisories
        .slice(0, 4)
        .map((advisory) => `${advisory.subject || 'advisory'} (${advisory.category})`)
        .join(', ')}`
    : `US NAS: ${faa.updated_utc ? `no advisories reported (${faa.updated_utc})` : 'unavailable'}.`;
  detail.hidden = false;
  empty.hidden = true;
}

async function loadLiveFeeds() {
  if (state.liveBusy) return;
  state.liveBusy = true;
  state.liveLoaded = true;
  const token = ++state.liveToken;
  const button = q('live-refresh');
  button.disabled = true;
  q('live-updated').textContent = 'loading…';
  const preset = PASS_PRESETS[q('av-preset').value] || PASS_PRESETS.cairo;
  const radiusInput = Number(q('av-radius').value);
  const radius = Number.isFinite(radiusInput) ? Math.max(10, Math.min(250, radiusInput)) : 250;
  q('av-radius').value = String(radius);
  const paths = {
    hazards: '/v1/live/hazards?limit=25',
    events: '/v1/live/events?limit=15',
    aviation: `/v1/live/aviation?lat=${preset.lat}&lon=${preset.lon}&radius_nm=${radius}`,
  };
  const tasks = Object.entries(paths).map(([key, path]) =>
    api('GET', path)
      .then((data) => ({ key, data }))
      .catch((error) => ({ key, error: error.message || String(error) }))
      .then((result) => {
        if (token !== state.liveToken) return;
        state.live[result.key] = result.error ? { error: result.error } : result.data;
        renderLive();
      })
  );
  try {
    await Promise.all(tasks);
  } finally {
    if (token === state.liveToken) {
      state.liveBusy = false;
      button.disabled = false;
    }
  }
}

function setupLive() {
  q('live-refresh').addEventListener('click', loadLiveFeeds);
  q('aviation-form').addEventListener('submit', (event) => {
    event.preventDefault();
    loadLiveFeeds();
  });
}

/* ── Threat assessment ───────────────────────────────────────────────── */

const THREAT_OUTPUTS = [
  ['th-speed', 'th-speed-out', (value) => String(Math.round(value))],
  ['th-bearing', 'th-bearing-out', (value) => String(Math.round(value))],
  ['th-range', 'th-range-out', (value) => value.toFixed(2)],
  ['th-altitude', 'th-altitude-out', (value) => String(Math.round(value))],
  ['th-hits', 'th-hits-out', (value) => String(Math.round(value))],
  ['th-size', 'th-size-out', (value) => String(Math.round(value))],
];

function syncThreatOutputs() {
  for (const [inputId, outputId, format] of THREAT_OUTPUTS) {
    const input = q(inputId);
    if (input) q(outputId).textContent = format(Number(input.value));
  }
}

function buildThreatHistory(px, py, bearing, rangeM, speed) {
  const dirX = Math.sin(bearing);
  const dirY = Math.cos(bearing);
  const perpX = Math.cos(bearing);
  const perpY = -Math.sin(bearing);
  const amplitude = Math.max(80, rangeM * 0.12);
  const points = [];
  for (let i = 0; i < 6; i += 1) {
    const back = (5 - i) * Math.max(150, rangeM * 0.16);
    const offset = i === 5 ? 0 : (i % 2 === 0 ? 1 : -1) * amplitude;
    points.push({
      position: [px + dirX * back + perpX * offset, py + dirY * back + perpY * offset],
      velocity: [-speed * dirX, -speed * dirY],
    });
  }
  return points;
}

function buildThreatPayload() {
  const speed = Number(q('th-speed').value);
  const bearing = (Number(q('th-bearing').value) * Math.PI) / 180;
  const rangeM = Number(q('th-range').value) * 1000;
  const px = rangeM * Math.sin(bearing);
  const py = rangeM * Math.cos(bearing);
  const hits = Number(q('th-hits').value);
  const assetRadius = Math.max(1, Number(q('th-asset-radius').value) || 50);
  const track = {
    track_id: 'TRK-0001',
    position: [px, py],
    velocity: [-speed * Math.sin(bearing), -speed * Math.cos(bearing)],
    altitude: Number(q('th-altitude').value),
    status: q('th-status').value,
    hits,
    size: Number(q('th-size').value),
    total_updates: hits,
    history: [],
  };
  if (q('th-maneuver').checked) {
    track.history = buildThreatHistory(px, py, bearing, rangeM, speed);
  }
  return { track, context: { asset_position: [0, 0], asset_radius: assetRadius } };
}

async function assessThreat() {
  const button = q('threat-form').querySelector('button[type="submit"]');
  button.disabled = true;
  button.textContent = 'Assessing…';
  try {
    const payload = buildThreatPayload();
    const result = await api('POST', '/v1/threat/assess', payload);
    renderThreat(result);
  } catch (error) {
    toast(`Threat assessment failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
    button.textContent = 'Assess threat';
  }
}

function levelTone(level) {
  if (level === 'HIGH' || level === 'CRITICAL') return 'danger';
  if (level === 'MEDIUM') return 'warn';
  if (level === 'NONE' || level === 'LOW') return 'ok';
  return 'muted';
}

function renderThreat(result) {
  const score = Number(result.score) || 0;
  const level = String(result.level || 'NONE').toUpperCase();
  q('threat-empty').hidden = true;
  q('threat-detail').hidden = false;

  const badge = q('threat-level-badge');
  badge.textContent = level;
  badge.className = `badge badge-${levelTone(level)}`;

  const gauge = q('gauge-value');
  gauge.setAttribute('class', `gauge-value level-${level.toLowerCase()}`);
  gauge.setAttribute('stroke-dashoffset', String(100 - Math.max(0, Math.min(1, score)) * 100));
  gauge.style.strokeDashoffset = String(100 - Math.max(0, Math.min(1, score)) * 100);
  q('gauge-score').textContent = score.toFixed(2);

  q('threat-chips').innerHTML =
    `<span class="badge">Intent: ${escapeHtml(result.intent)}</span>` +
    `<span class="badge">Behavior: ${escapeHtml(result.behavior_pattern)}</span>` +
    `<span class="badge badge-muted">Confidence: ${fmt((Number(result.confidence) || 0) * 100, 0)}%</span>`;

  q('threat-kv').innerHTML =
    `<dt>Track</dt><dd>${escapeHtml(result.track_id)}</dd>` +
    `<dt>Threat level</dt><dd>${escapeHtml(level)}</dd>` +
    `<dt>Score</dt><dd>${fmt(score, 2)}</dd>` +
    `<dt>Intent</dt><dd>${escapeHtml(result.intent)}</dd>` +
    `<dt>Behavior pattern</dt><dd>${escapeHtml(result.behavior_pattern)}</dd>` +
    `<dt>Confidence</dt><dd>${fmt((Number(result.confidence) || 0) * 100, 0)}%</dd>` +
    `<dt>Alert ID</dt><dd>${escapeHtml(result.alert && result.alert.alert_id ? result.alert.alert_id : '–')}</dd>`;

  const alertBox = q('threat-alert');
  if (result.alert) {
    alertBox.className = `alert-box level-${level.toLowerCase()}`;
    alertBox.innerHTML =
      `<strong>Alert</strong>` +
      `<p>${escapeHtml(result.alert.message)}</p>` +
      `<p>Recommended action: ${escapeHtml(result.alert.recommended_action)}</p>`;
    alertBox.hidden = false;
  } else {
    alertBox.hidden = true;
  }

  const indicators = Array.isArray(result.indicators) ? result.indicators : [];
  const indicatorWrap = q('threat-indicators');
  if (indicators.length) {
    q('threat-indicators-list').innerHTML = indicators
      .map((item) => `<li>${escapeHtml(String(item).replaceAll('_', ' '))}</li>`)
      .join('');
    indicatorWrap.hidden = false;
  } else {
    indicatorWrap.hidden = true;
  }
}

function applyThreatPreset(name) {
  const preset = THREAT_PRESETS[name];
  if (!preset) return;
  q('th-speed').value = String(preset.speed);
  q('th-bearing').value = String(preset.bearing);
  q('th-range').value = String(preset.range);
  q('th-altitude').value = String(preset.altitude);
  q('th-hits').value = String(preset.hits);
  q('th-size').value = String(preset.size);
  q('th-status').value = preset.status;
  q('th-maneuver').checked = Boolean(preset.maneuver);
  syncThreatOutputs();
  assessThreat();
}

/* ── Entity resolution ───────────────────────────────────────────────── */

async function resolveEntities() {
  const button = q('entities-form').querySelector('button[type="submit"]');
  let observations;
  try {
    observations = JSON.parse(q('obs-json').value);
    if (!Array.isArray(observations) || !observations.length) throw new Error('Provide a non-empty JSON array');
  } catch (error) {
    toast(`Invalid observations JSON: ${error.message}`, true);
    return;
  }
  button.disabled = true;
  button.textContent = 'Resolving…';
  try {
    const result = await api('POST', '/v1/entities/resolve', { observations });
    renderEntities(result, observations.length);
  } catch (error) {
    toast(`Entity resolution failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
    button.textContent = 'Resolve entities';
  }
}

function renderEntities(result, observationCount) {
  const entities = Array.isArray(result.entities) ? result.entities : [];
  q('entities-empty').hidden = entities.length > 0;
  q('entities-empty').textContent = 'No entities were produced from these observations.';
  q('entities-summary').textContent = `${entities.length} entit${entities.length === 1 ? 'y' : 'ies'} from ${observationCount} observations`;
  q('entities-cards').innerHTML = entities
    .map((entity) => {
      const confidence = Math.max(0, Math.min(1, Number(entity.confidence) || 0));
      const pct = Math.round(confidence * 100);
      const names = Array.isArray(entity.names) ? entity.names.join(' · ') : '';
      const sources = Array.isArray(entity.sources) ? entity.sources : [];
      const aliases = Array.isArray(entity.aliases) ? entity.aliases : [];
      const attributes = entity.attributes && typeof entity.attributes === 'object' ? entity.attributes : {};
      const chips = [
        `<li><span class="badge">${escapeHtml(entity.entity_type || 'unknown')}</span></li>`,
        ...sources.map((source) => `<li class="src-chip">${escapeHtml(source)}</li>`),
        ...aliases.map((alias) => `<li>alias: ${escapeHtml(alias)}</li>`),
        ...Object.entries(attributes).map(([key, value]) => {
          const display = Array.isArray(value) ? value.join(', ') : String(value);
          return `<li>${escapeHtml(key)}: ${escapeHtml(display)}</li>`;
        }),
      ].join('');
      return (
        `<article class="entity-card">` +
        `<h3>${escapeHtml(names || entity.entity_id || 'unnamed')}</h3>` +
        `<div class="meta"><span>${escapeHtml(entity.entity_id || '')}</span><span>${entity.observation_count ?? 0} observation${(entity.observation_count ?? 0) === 1 ? '' : 's'}</span><span>${pct}% confidence</span></div>` +
        `<div class="meter" role="img" aria-label="Confidence ${pct} percent"><span class="${pct < 40 ? 'low' : ''}" style="width: ${pct}%"></span></div>` +
        `<ul class="attr-list">${chips}</ul>` +
        `</article>`
      );
    })
    .join('');
}

/* ── CoT export ──────────────────────────────────────────────────────── */

function prefillCot() {
  const obj = state.selectedId ? state.byId.get(state.selectedId) : null;
  if (!obj) {
    toast('Select an object on the globe first', true);
    return;
  }
  const pos = state.positions.get(obj.id);
  if (!pos) {
    toast('No current position for this object yet', true);
    return;
  }
  q('cot-uid').value = `SAT-${obj.id}`;
  q('cot-callsign').value = obj.name.slice(0, 24);
  q('cot-lat').value = pos.lat.toFixed(4);
  q('cot-lon').value = pos.lon.toFixed(4);
  q('cot-hae').value = String(Math.round(pos.alt * 1000));
  q('cot-remarks').value = `Sub-satellite point at ${offsetLabel()}`;
  q('cot-source-sub').textContent = `from ${obj.name} at ${offsetLabel()}`;
  showView('cot');
  toast(`CoT prefilled from ${obj.name}`);
}

function prefillCotForObject(id) {
  state.selectedId = id;
  prefillCot();
}

async function encodeCot() {
  const button = q('cot-form').querySelector('button[type="submit"]');
  const lat = Number(q('cot-lat').value);
  const lon = Number(q('cot-lon').value);
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) {
    toast('Latitude must be between -90 and 90', true);
    return;
  }
  if (!Number.isFinite(lon) || lon < -180 || lon > 180) {
    toast('Longitude must be between -180 and 180', true);
    return;
  }
  const payload = {
    uid: q('cot-uid').value.trim(),
    lat,
    lon,
    hae: Number(q('cot-hae').value) || 0,
    cot_type: q('cot-type').value,
    stale_seconds: Number(q('cot-stale').value) || 120,
  };
  const callsign = q('cot-callsign').value.trim();
  if (callsign) payload.callsign = callsign;
  const remarks = q('cot-remarks').value.trim();
  if (remarks) payload.remarks = remarks;

  button.disabled = true;
  button.textContent = 'Encoding…';
  try {
    const result = await api('POST', '/v1/format/cot', payload);
    q('cot-empty').hidden = true;
    q('cot-code').hidden = false;
    q('cot-code').textContent = result.cot_xml || '';
  } catch (error) {
    toast(`CoT encoding failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
    button.textContent = 'Encode CoT';
  }
}

/* ── API reference + console ─────────────────────────────────────────── */

async function loadOpenApi() {
  try {
    const spec = await api('GET', '/openapi.json');
    state.openapiLoaded = true;
    const entries = [];
    for (const [path, methods] of Object.entries(spec.paths || {})) {
      for (const [method, operation] of Object.entries(methods)) {
        if (['get', 'post', 'put', 'patch', 'delete'].includes(method)) {
          entries.push({ method: method.toUpperCase(), path, summary: operation.summary || '' });
        }
      }
    }
    entries.sort((a, b) => a.path.localeCompare(b.path) || a.method.localeCompare(b.method));
    q('endpoint-list').innerHTML = entries
      .map(
        (entry) =>
          `<div class="endpoint"><span class="method ${entry.method.toLowerCase()}">${entry.method}</span>` +
          `<div><code>${escapeHtml(entry.path)}</code><div class="summary">${escapeHtml(entry.summary)}</div></div></div>`
      )
      .join('');
    q('endpoints-count').textContent = `${entries.length} operations`;
  } catch (error) {
    q('endpoints-count').textContent = 'failed to load';
    q('endpoint-list').innerHTML = `<p class="empty panel-body">${escapeHtml(error.message)}</p>`;
  }
}

async function sendConsole() {
  const method = q('api-method').value;
  const path = q('api-path').value.trim();
  if (!path.startsWith('/')) {
    toast('Path must start with /', true);
    return;
  }
  let body;
  if (method === 'POST') {
    const raw = q('api-body').value.trim();
    try {
      body = raw ? JSON.parse(raw) : {};
    } catch (error) {
      toast(`Invalid JSON body: ${error.message}`, true);
      return;
    }
  }
  const statusLine = q('api-status-line');
  const result = q('api-result');
  statusLine.textContent = 'sending…';
  const started = performance.now();
  try {
    const init = { method, headers: { Accept: 'application/json' }, cache: 'no-store' };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    const response = await fetch(path, init);
    const text = await response.text();
    const elapsed = Math.round(performance.now() - started);
    statusLine.textContent = `HTTP ${response.status} · ${elapsed} ms · ${text.length} bytes`;
    let display = text;
    try {
      display = JSON.stringify(JSON.parse(text), null, 2);
    } catch {
      /* keep raw text */
    }
    result.hidden = false;
    result.textContent = display;
  } catch (error) {
    statusLine.textContent = `failed: ${error.message}`;
  }
}

/* ── Command palette ─────────────────────────────────────────────────── */

function paletteItems(query) {
  const items = [];
  for (const [key, label] of Object.entries(VIEWS)) {
    items.push({ kind: 'View', label, run: () => showView(key) });
  }
  items.push({
    kind: 'Action',
    label: 'Run catalog screening',
    run: () => {
      showView('conjunctions');
      runScreen();
    },
  });
  items.push({
    kind: 'Action',
    label: 'Predict passes from the selected station',
    run: () => {
      showView('passes');
      predictPasses();
    },
  });
  items.push({ kind: 'Action', label: 'Keyboard shortcuts', run: () => openShortcuts() });
  items.push({
    kind: 'Action',
    label: 'Toggle expanded globe',
    run: () => {
      showView('overview');
      toggleGlobeExpanded();
    },
  });
  items.push({
    kind: 'Action',
    label: 'Measure distance on the globe',
    run: () => {
      showView('overview');
      setMeasureMode(true);
    },
  });
  if (state.catalog) {
    for (const obj of state.catalog.objects) {
      items.push({ kind: 'Object', label: `${obj.name} · NORAD ${obj.id}`, run: () => locateObject(obj.id) });
    }
  }
  const needle = query.trim().toLowerCase();
  if (needle) {
    const liveMatches = [];
    for (const feature of state.overlayFeatures.values()) {
      const haystack = `${feature.title} ${feature.kindLabel}`.toLowerCase();
      if (!haystack.includes(needle)) continue;
      const titleLower = feature.title.toLowerCase();
      const rank = titleLower.startsWith(needle) ? 2 : titleLower.includes(needle) ? 1 : 0;
      liveMatches.push({ feature, rank });
    }
    liveMatches.sort((a, b) => b.rank - a.rank);
    for (const { feature } of liveMatches) {
      const shown = feature.title.length > 60 ? `${feature.title.slice(0, 59)}…` : feature.title;
      items.push({
        kind: 'Live',
        label: `${shown} · ${feature.kindLabel}`,
        run: () => {
          showView('overview');
          if (globe) globe.focusOnOverlay(feature.key);
          selectOverlay(feature.key);
        },
      });
    }
  }
  return needle ? items.filter((item) => item.label.toLowerCase().includes(needle)) : items;
}

function renderPalette() {
  const list = q('palette-list');
  const query = q('palette-input').value;
  state.paletteItems = paletteItems(query);
  state.paletteIndex = Math.min(state.paletteIndex, Math.max(0, state.paletteItems.length - 1));
  if (!state.paletteItems.length) {
    list.innerHTML = `<li class="palette-empty" role="presentation">No matches for “${escapeHtml(query)}”.</li>`;
    return;
  }
  list.innerHTML = state.paletteItems
    .map(
      (item, index) =>
        `<li class="palette-item" role="option" id="palette-option-${index}" data-index="${index}" aria-selected="${index === state.paletteIndex ? 'true' : 'false'}">` +
        `<span>${escapeHtml(item.label)}</span><span class="kind">${escapeHtml(item.kind)}</span></li>`
    )
    .join('');
  const input = q('palette-input');
  if (state.paletteItems[state.paletteIndex]) {
    input.setAttribute('aria-activedescendant', `palette-option-${state.paletteIndex}`);
  }
}

function openPalette() {
  const dialog = q('palette');
  if (!dialog) return;
  state.paletteIndex = 0;
  q('palette-input').value = '';
  renderPalette();
  if (!dialog.open) dialog.showModal();
  q('palette-input').focus();
}

function runPaletteIndex(index) {
  const item = state.paletteItems[index];
  if (!item) return;
  q('palette').close();
  item.run();
}

function locateObject(id) {
  state.selectedOverlayKey = null;
  state.selectedId = id;
  if (globe) {
    globe.clearOverlaySelection();
    globe.focusOn(id);
  }
  renderInspector();
  showView('overview');
  if (state.view === 'overview') renderCatalog();
}

/* ── View switching ──────────────────────────────────────────────────── */

function showView(name, { replaceHash = false } = {}) {
  if (!VIEWS[name]) name = 'overview';
  if (name !== 'overview') {
    if (state.measureMode) setMeasureMode(false);
    const panel = q('globe-panel');
    if (panel && panel.classList.contains('globe-panel--expanded')) setGlobeExpanded(false);
  }
  state.view = name;
  for (const section of document.querySelectorAll('.view')) {
    section.hidden = section.dataset.view !== name;
  }
  for (const button of document.querySelectorAll('.nav-btn')) {
    if (button.dataset.view === name) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  q('status-view').textContent = VIEWS[name];
  document.title = `Apex ISR · ${VIEWS[name]} · v${state.version}`;
  const target = `#${name}`;
  if (location.hash !== target) {
    if (replaceHash) history.replaceState(null, '', target);
    else history.pushState(null, '', target);
  }
  if (name === 'api' && !state.openapiLoaded) loadOpenApi();
  if (name === 'conjunctions' && !state.screen && !state.screenBusy && state.catalog) runScreen();
  if (name === 'passes' && !state.passes && !state.passesBusy && state.catalog) predictPasses();
  if (name === 'live' && !state.liveLoaded && !state.liveBusy) loadLiveFeeds();
  if (name === 'buyers' && !state.buyersLoaded && !state.buyersBusy) loadBuyers();
  if (name !== 'overview') stopTimeline();
  if (name === 'overview' && !state.globeLayersPrimed) {
    state.globeLayersPrimed = true;
    primeGlobeLayers();
  }
}

function syncFromHash() {
  const name = (location.hash || '').replace('#', '');
  if (VIEWS[name] && name !== state.view) showView(name, { replaceHash: true });
}

/* ── Wiring ──────────────────────────────────────────────────────────── */

const TIMELINE_STEP = 15;
const TIMELINE_LIMIT = 1440;
const THEATER_PRESETS = {
  global: { lat: 16, lon: 20, zoom: 1 },
  mena: { lat: 28, lon: 35, zoom: 1.12 },
  europe: { lat: 50, lon: 15, zoom: 1.1 },
  indo: { lat: 15, lon: 110, zoom: 1.06 },
  americas: { lat: 15, lon: -80, zoom: 1.06 },
};

function setTimeOffset(minutes) {
  const raw = Number(minutes);
  if (!Number.isFinite(raw)) return;
  const clamped = Math.max(
    -TIMELINE_LIMIT,
    Math.min(TIMELINE_LIMIT, Math.round(raw / TIMELINE_STEP) * TIMELINE_STEP)
  );
  state.offsetMinutes = clamped;
  const slider = q('time-offset');
  if (slider) slider.value = String(clamped);
  updateTimeLabels();
  scheduleOffsetRefresh();
}

function stopTimeline() {
  if (state.timelineTimer) {
    window.clearInterval(state.timelineTimer);
    state.timelineTimer = null;
  }
  const button = q('time-play');
  if (button) {
    button.setAttribute('aria-pressed', 'false');
    button.textContent = '▶ Play';
  }
}

function startTimeline() {
  if (state.timelineTimer) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    toast('Timeline playback stays off with reduced-motion enabled');
    return;
  }
  if (state.offsetMinutes >= TIMELINE_LIMIT) setTimeOffset(-TIMELINE_LIMIT);
  const button = q('time-play');
  button.setAttribute('aria-pressed', 'true');
  button.textContent = '❚❚ Pause';
  state.timelineTimer = window.setInterval(() => {
    if (state.view !== 'overview' || document.hidden) return;
    const next = state.offsetMinutes + TIMELINE_STEP;
    setTimeOffset(next > TIMELINE_LIMIT ? -TIMELINE_LIMIT : next);
  }, 700);
}

function setActiveTheater(key) {
  document.querySelectorAll('.theater-btn').forEach((button) => {
    button.setAttribute('aria-pressed', button.dataset.theater === key ? 'true' : 'false');
  });
}

function setupClock() {
  const node = q('utc-clock');
  if (!node) return;
  const update = () => {
    const now = new Date();
    node.textContent = `UTC ${pad2(now.getUTCHours())}:${pad2(now.getUTCMinutes())}:${pad2(now.getUTCSeconds())}`;
  };
  update();
  window.setInterval(update, 1000);
}

function setupGlobe() {
  const canvas = q('globe');
  if (!canvas || !canvas.getContext) {
    toast('This browser cannot render the globe (canvas unavailable)', true);
    return;
  }
  globe = createGlobe(canvas, {
    onSelect: (id) => selectObject(id),
    onOverlay: (key) => selectOverlay(key),
    onMeasure: (points) => updateMeasureReadout(points),
    onCursor: (coords) => {
      const node = q('globe-coords');
      if (!node) return;
      if (!coords) {
        node.textContent = 'cursor –';
        node.title = 'Cursor coordinates on the globe';
        return;
      }
      const latValue = Math.abs(coords.lat) < 0.005 ? 0 : coords.lat;
      const lonValue = Math.abs(coords.lon) < 0.005 ? 0 : coords.lon;
      const lat = `${fmt(Math.abs(latValue), 2)}°${latValue >= 0 ? 'N' : 'S'}`;
      const lon = `${fmt(Math.abs(lonValue), 2)}°${lonValue >= 0 ? 'E' : 'W'}`;
      const text = `${lat} · ${lon}`;
      if (node.textContent !== text) node.textContent = text;
      node.title = `Cursor ${text}`;
    },
  });
  const expandButton = q('globe-expand');
  if (expandButton) expandButton.addEventListener('click', toggleGlobeExpanded);
  const measureButton = q('globe-measure');
  if (measureButton) measureButton.addEventListener('click', () => setMeasureMode(!state.measureMode));
  setupGlobeLayerInputs();
  q('layer-tracks').addEventListener('change', (event) => globe.setOptions({ tracks: event.target.checked }));
  q('layer-night').addEventListener('change', (event) => globe.setOptions({ night: event.target.checked }));
  q('layer-labels').addEventListener('change', (event) => globe.setOptions({ labels: event.target.checked }));
  q('layer-rotate').addEventListener('change', (event) => {
    if (event.target.checked && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      event.target.checked = false;
      toast('Auto-rotate stays off with reduced-motion enabled');
      return;
    }
    globe.setOptions({ rotate: event.target.checked });
  });
  q('globe-zoom-in').addEventListener('click', () => globe.zoomBy(1.12));
  q('globe-zoom-out').addEventListener('click', () => globe.zoomBy(0.89));
  q('globe-reset').addEventListener('click', () => {
    globe.reset();
    setActiveTheater('global');
  });
  document.querySelectorAll('.theater-btn').forEach((button) => {
    button.addEventListener('click', () => {
      const preset = THEATER_PRESETS[button.dataset.theater];
      if (!preset) return;
      setActiveTheater(button.dataset.theater);
      globe.focusRegion(preset.lat, preset.lon, preset.zoom);
    });
  });
  canvas.addEventListener('pointerdown', () => setActiveTheater(null));
  q('time-back').addEventListener('click', () => setTimeOffset(state.offsetMinutes - TIMELINE_STEP));
  q('time-play').addEventListener('click', () => {
    if (state.timelineTimer) stopTimeline();
    else startTimeline();
  });
  q('time-forward').addEventListener('click', () => setTimeOffset(state.offsetMinutes + TIMELINE_STEP));
  q('time-now').addEventListener('click', () => setTimeOffset(0));
  q('time-offset').addEventListener('input', (event) => setTimeOffset(Number(event.target.value)));
}

function setupNav() {
  document.querySelectorAll('.nav-btn').forEach((button) => {
    button.addEventListener('click', () => showView(button.dataset.view));
  });
  q('btn-open-catalog').addEventListener('click', () => showView('catalog'));
  q('btn-open-screen').addEventListener('click', () => {
    showView('conjunctions');
    if (!state.screen && !state.screenBusy && state.catalog) runScreen();
  });
  window.addEventListener('hashchange', syncFromHash);
  window.addEventListener('popstate', syncFromHash);
  q('inspector-detail').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-inspector]');
    if (!button || !state.selectedId) return;
    if (button.dataset.inspector === 'globe') globe.focusOn(state.selectedId);
    if (button.dataset.inspector === 'cot') prefillCot();
  });
  q('overlay-detail').addEventListener('click', (event) => {
    const locate = event.target.closest('button[data-overlay-locate]');
    if (locate && globe) {
      globe.focusOnOverlay(locate.dataset.overlayLocate);
      return;
    }
    const nav = event.target.closest('button[data-overlay-nav]');
    if (nav) showView(nav.dataset.overlayNav);
  });
  q('live-activity-list').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-overlay-key]');
    if (!button) return;
    const key = button.dataset.overlayKey;
    if (!state.overlayFeatures.has(key)) return;
    if (globe) globe.focusOnOverlay(key);
    selectOverlay(key);
  });
  document.querySelectorAll('.activity-filter').forEach((button) => {
    button.addEventListener('click', () => {
      state.activityFilter = button.dataset.activityFilter || 'all';
      renderLiveActivity();
    });
  });
}

function setupCatalog() {
  q('catalog-search').addEventListener('input', (event) => {
    state.filter.text = event.target.value;
    renderCatalog();
  });
  document.querySelectorAll('.segmented [data-regime]').forEach((button) => {
    button.addEventListener('click', () => {
      state.filter.regime = button.dataset.regime;
      document.querySelectorAll('.segmented [data-regime]').forEach((other) => {
        other.setAttribute('aria-pressed', other === button ? 'true' : 'false');
      });
      renderCatalog();
    });
  });
  q('catalog-rows').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-act]');
    if (!button) return;
    const id = button.dataset.id;
    if (button.dataset.act === 'globe') locateObject(id);
    if (button.dataset.act === 'cot') prefillCotForObject(id);
  });
  q('catalog-refresh').addEventListener('click', refreshCatalogLive);
}

function setupScreen() {
  q('screen-form').addEventListener('submit', (event) => {
    event.preventDefault();
    runScreen();
  });
  q('events-rows').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-act="analyze"]');
    if (!button) return;
    const index = Number(button.dataset.index);
    const item = state.events[index];
    if (item) analyzeEvent(item, index);
  });
  q('btn-copy-kvn').addEventListener('click', () => copyText(state.kvn, 'CDM KVN'));
  q('btn-export-cot').addEventListener('click', () => showView('cot'));
}

function setupThreat() {
  for (const [inputId] of THREAT_OUTPUTS) {
    q(inputId).addEventListener('input', syncThreatOutputs);
  }
  q('threat-form').addEventListener('submit', (event) => {
    event.preventDefault();
    assessThreat();
  });
  document.querySelectorAll('[data-threat-preset]').forEach((button) => {
    button.addEventListener('click', () => applyThreatPreset(button.dataset.threatPreset));
  });
  syncThreatOutputs();
}

function setupEntities() {
  q('obs-json').value = JSON.stringify(SAMPLE_OBSERVATIONS, null, 2);
  q('entities-form').addEventListener('submit', (event) => {
    event.preventDefault();
    resolveEntities();
  });
  q('btn-obs-reset').addEventListener('click', () => {
    q('obs-json').value = JSON.stringify(SAMPLE_OBSERVATIONS, null, 2);
    q('entities-cards').innerHTML = '';
    q('entities-summary').textContent = '–';
    q('entities-empty').hidden = false;
    q('entities-empty').textContent = 'Submit the observations to resolve entities.';
  });
}

function setupCot() {
  q('cot-form').addEventListener('submit', (event) => {
    event.preventDefault();
    encodeCot();
  });
  q('btn-copy-cot').addEventListener('click', () => {
    const code = q('cot-code');
    copyText(code.hidden ? '' : code.textContent, 'CoT XML');
  });
}

function setupApi() {
  q('api-method').addEventListener('change', () => {
    q('api-body-field').hidden = q('api-method').value !== 'POST';
  });
  q('api-form').addEventListener('submit', (event) => {
    event.preventDefault();
    sendConsole();
  });
}

function isTypingTarget(target) {
  if (!(target instanceof Element)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  if (tag === 'TEXTAREA' || tag === 'SELECT') return true;
  if (tag !== 'INPUT') return false;
  const type = (target.getAttribute('type') || 'text').toLowerCase();
  return !['button', 'checkbox', 'radio', 'range', 'submit', 'reset'].includes(type);
}

function measureDistanceKm(a, b) {
  const earthKm = 6371.0088;
  const lat1 = a.lat * RAD;
  const lat2 = b.lat * RAD;
  const dLat = (b.lat - a.lat) * RAD;
  const dLon = (b.lon - a.lon) * RAD;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * earthKm * Math.asin(Math.min(1, Math.sqrt(h)));
}

function measureBearingDeg(a, b) {
  const lat1 = a.lat * RAD;
  const lat2 = b.lat * RAD;
  const dLon = (b.lon - a.lon) * RAD;
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  return ((Math.atan2(y, x) / RAD) + 360) % 360;
}

function formatMeasurePoint(point) {
  const latValue = Math.abs(point.lat) < 0.005 ? 0 : point.lat;
  const lonValue = Math.abs(point.lon) < 0.005 ? 0 : point.lon;
  return `${fmt(Math.abs(latValue), 2)}°${latValue >= 0 ? 'N' : 'S'} ${fmt(Math.abs(lonValue), 2)}°${lonValue >= 0 ? 'E' : 'W'}`;
}

function updateMeasureReadout(points) {
  const node = q('measure-readout');
  if (!node) return;
  if (!state.measureMode) {
    node.hidden = true;
    node.replaceChildren();
    return;
  }
  node.hidden = false;
  node.replaceChildren();
  const line = (text) => {
    const span = document.createElement('span');
    span.className = 'measure-line';
    span.textContent = text;
    return span;
  };
  if (!points || !points.length) {
    node.append(line('Measuring · click the start point'));
    return;
  }
  const a = points[0];
  if (points.length === 1) {
    node.append(line(`A ${formatMeasurePoint(a)} · click the end point`));
    return;
  }
  const b = points[1];
  const km = measureDistanceKm(a, b);
  const nm = km * 0.5399568;
  const bearing = measureBearingDeg(a, b);
  node.append(line(`A ${formatMeasurePoint(a)} → B ${formatMeasurePoint(b)}`));
  node.append(line(`${fmt(km, 1)} km · ${fmt(nm, 1)} nm · bearing ${fmt(bearing, 1)}°`));
}

function setMeasureMode(enabled) {
  const active = Boolean(enabled);
  state.measureMode = active;
  const button = q('globe-measure');
  if (button) {
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
    button.textContent = active ? 'Measuring' : 'Measure';
    button.title = active ? 'Exit measure mode (M or Esc)' : 'Measure great-circle distance (M)';
  }
  if (globe) globe.setMeasureMode(active);
  else if (!active) updateMeasureReadout([]);
}

function setGlobeExpanded(expanded) {
  const panel = q('globe-panel');
  const button = q('globe-expand');
  if (!panel) return;
  const on = Boolean(expanded);
  if (panel.classList.contains('globe-panel--expanded') === on) return;
  panel.classList.toggle('globe-panel--expanded', on);
  document.body.classList.toggle('globe-expanded', on);
  if (button) {
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
    button.textContent = on ? 'Collapse' : 'Expand';
    button.title = on ? 'Collapse globe (F or Esc)' : 'Expand globe (F)';
  }
  const inertTargets = [
    '.topbar',
    '.rail',
    '.statusbar',
    '#view-overview > .view-head',
    '#view-overview > .tiles',
    '.overview-grid > aside',
  ];
  inertTargets.forEach((selector) => {
    document.querySelectorAll(selector).forEach((node) => {
      if (on) node.setAttribute('inert', '');
      else node.removeAttribute('inert');
    });
  });
  if (on) {
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    state.globeReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (button) button.focus();
  } else {
    panel.removeAttribute('role');
    panel.removeAttribute('aria-modal');
    const target = state.globeReturnFocus;
    state.globeReturnFocus = null;
    if (target && target.isConnected) target.focus();
  }
}

function toggleGlobeExpanded() {
  const panel = q('globe-panel');
  if (!panel) return;
  setGlobeExpanded(!panel.classList.contains('globe-panel--expanded'));
}

function openShortcuts() {
  const dialog = q('shortcuts');
  if (!dialog) return;
  if (!dialog.open) dialog.showModal();
  q('shortcuts-close').focus();
}

function setupShortcuts() {
  const dialog = q('shortcuts');
  q('shortcuts-open').addEventListener('click', openShortcuts);
  q('shortcuts-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });
  document.addEventListener('keydown', (event) => {
    const panel = q('globe-panel');
    const expanded = Boolean(panel && panel.classList.contains('globe-panel--expanded'));
    if (expanded) {
      if (document.querySelector('dialog[open]')) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        if (state.measureMode) setMeasureMode(false);
        else setGlobeExpanded(false);
        return;
      }
      if (event.key === 'Tab') {
        const focusable = [...panel.querySelectorAll('button, [href], input, select, textarea, [tabindex]')].filter(
          (node) => !node.disabled && node.tabIndex >= 0 && node.getClientRects().length > 0
        );
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && (document.activeElement === first || !panel.contains(document.activeElement))) {
          event.preventDefault();
          last.focus();
          return;
        }
        if (!event.shiftKey && (document.activeElement === last || !panel.contains(document.activeElement))) {
          event.preventDefault();
          first.focus();
          return;
        }
      }
    }
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    if (isTypingTarget(event.target)) return;
    if (document.querySelector('dialog[open]')) return;
    if (event.key === 'Escape' && state.measureMode) {
      event.preventDefault();
      setMeasureMode(false);
      return;
    }
    if (event.key === '?') {
      event.preventDefault();
      openShortcuts();
      return;
    }
    if ((event.key === 'f' || event.key === 'F') && state.view === 'overview') {
      event.preventDefault();
      toggleGlobeExpanded();
      return;
    }
    if ((event.key === 'm' || event.key === 'M') && state.view === 'overview') {
      event.preventDefault();
      setMeasureMode(!state.measureMode);
    }
  });
}

/* ── Buyer-fit and growth workbench ─────────────────────────────────── */

function formatUtcInput(iso) {
  if (!iso) return '–';
  return String(iso).replace('T', ' ').slice(0, 16);
}

function formatScenarioSpans(spans) {
  return `[\n${spans.map((span) => `  ${JSON.stringify(span)}`).join(',\n')}\n]`;
}

function formatSignedPercent(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return 'undefined';
  const percent = Number(value) * 100;
  return `${percent > 0 ? '+' : ''}${percent.toFixed(1)}%`;
}

function lockOrDefaults(value, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '–';
  return `${Number(value).toFixed(digits)} days`;
}

function renderICPProfiles(data) {
  const grid = q('icp-grid');
  if (!grid) return;
  const priorityLabels = { primary: 'Primary wedge', secondary: 'Secondary wedge', community: 'Community' };
  // Every interpolated value passes through escapeHtml; no raw registry HTML is inserted.
  grid.innerHTML = data.icps
    .map((icp) => {
      const priority = escapeHtml(icp.priority);
      const priorityClass = icp.priority === 'primary' ? 'badge badge-ok' : 'badge badge-muted';
      const parallelBadge = icp.parallel_contracts
        ? '<span class="badge badge-warn">Parallel-contract fit</span>'
        : '';
      const proofs = (icp.proof || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
      const triggers = (icp.triggers || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
      const evaluation = (icp.evaluation || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
      const playbook = (icp.expansion_playbook || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('');
      return (
        `<article class="icp-card${icp.priority === 'primary' ? ' is-primary' : ''}" data-icp-id="${escapeHtml(icp.id)}">` +
        `<div class="icp-head"><h3 class="icp-name">${escapeHtml(icp.name)}</h3>` +
        `<div class="icp-badges"><span class="badge icp-best-badge" hidden>Best fit</span><span class="${priorityClass}">${escapeHtml(priorityLabels[icp.priority] || priority)}</span>${parallelBadge}<span class="badge icp-match-badge" hidden></span></div></div>` +
        `<p class="icp-who">${escapeHtml(icp.who)}</p>` +
        `<dl class="icp-facts">` +
        `<div class="icp-row"><dt>Job</dt><dd>${escapeHtml(icp.job)}</dd></div>` +
        `<div class="icp-row"><dt>Pain</dt><dd>${escapeHtml(icp.pain)}</dd></div>` +
        `<div class="icp-row"><dt>Triggers</dt><dd><ul class="icp-list icp-triggers">${triggers}</ul></dd></div>` +
        `<div class="icp-row"><dt>Proof</dt><dd><ul class="icp-proof">${proofs}</ul></dd></div>` +
        `<div class="icp-row"><dt>First value</dt><dd>${escapeHtml(icp.first_value)}</dd></div>` +
        `<div class="icp-row"><dt>Entry</dt><dd>${escapeHtml(icp.entry)}</dd></div>` +
        `<div class="icp-row"><dt>More</dt><dd><details class="icp-more">` +
        `<summary>Evaluation checklist, expansion playbook &amp; exclusions</summary>` +
        `<dl class="icp-facts">` +
        `<div class="icp-row"><dt>Evaluate</dt><dd><ul class="icp-list icp-eval">${evaluation}</ul></dd></div>` +
        `<div class="icp-row"><dt>Playbook</dt><dd><ul class="icp-list icp-playbook">${playbook}</ul></dd></div>` +
        `<div class="icp-row"><dt>Not a fit</dt><dd><p class="icp-disqualifier">${escapeHtml(icp.disqualifier)}</p></dd></div>` +
        `</dl></details></dd></div>` +
        `<div class="icp-actions"><button class="btn btn-sm" type="button" data-brief-id="${escapeHtml(icp.id)}">Buyer brief</button></div>` +
        `</dl></article>`
      );
    })
    .join('');
  const count = q('icp-count');
  if (count) count.textContent = `${data.icps.length} profiles · primary wedge first`;
}

function renderBuyerSignals(signals) {
  const node = q('buyer-signals');
  if (!node) return;
  // Signal ids and labels come from the API registry; every value is escaped.
  node.innerHTML = (signals || [])
    .map(
      (signal) =>
        `<button class="signal-chip" type="button" data-signal-id="${escapeHtml(signal.id)}" aria-pressed="false" title="${escapeHtml(signal.detail || '')}">${escapeHtml(signal.label)}</button>`
    )
    .join('');
}

function applyBuyerMatch(result) {
  const grid = q('icp-grid');
  const cards = grid ? Array.from(grid.querySelectorAll('.icp-card')) : [];
  const matches = (result && result.matches) || [];
  const byId = new Map(matches.map((match) => [match.profile_id, match]));
  const selectedCount = (result && result.selected_signals ? result.selected_signals.length : 0);
  const bestId = result ? result.best_profile_id : null;
  const signalLabels = new Map(
    ((state.buyers && state.buyers.signals) || []).map((signal) => [signal.id, signal.label])
  );
  let matchedProfiles = 0;
  let best = null;
  for (const card of cards) {
    const id = card.dataset.icpId;
    const match = byId.get(id);
    const badge = card.querySelector('.icp-match-badge');
    const bestBadge = card.querySelector('.icp-best-badge');
    const count = match ? Number(match.matched_count) : 0;
    if (count > 0) matchedProfiles += 1;
    card.classList.toggle('is-best', id === bestId);
    if (bestBadge) bestBadge.hidden = id !== bestId;
    if (badge) {
      badge.hidden = count === 0;
      badge.textContent = count > 0 ? `${count}/${selectedCount} signals` : '';
      badge.title =
        count > 0 && match && Array.isArray(match.matched)
          ? `Matched: ${match.matched.map((signalId) => signalLabels.get(signalId) || signalId).join(', ')}`
          : '';
    }
    if (id === bestId && state.buyers) best = (state.buyers.icps || []).find((icp) => icp.id === id);
  }
  if (grid) {
    const orderedIds = selectedCount
      ? matches.map((match) => match.profile_id)
      : ((state.buyers && state.buyers.icps) || []).map((icp) => icp.id);
    const byCard = new Map(cards.map((card) => [card.dataset.icpId, card]));
    for (const id of orderedIds) {
      const card = byCard.get(id);
      if (card) grid.appendChild(card);
    }
  }
  const summary = q('fit-summary');
  const count = q('icp-count');
  const fitBrief = q('fit-brief');
  if (fitBrief) {
    fitBrief.hidden = !bestId;
    if (bestId) fitBrief.dataset.briefId = bestId;
    else delete fitBrief.dataset.briefId;
  }
  if (count && state.buyers) {
    count.textContent = selectedCount
      ? `${state.buyers.icps.length} profiles · ranked by buyer fit`
      : `${state.buyers.icps.length} profiles · primary wedge first`;
  }
  updateContactDraft();
  if (!summary) return;
  if (!selectedCount) {
    summary.textContent = 'Select one or more buyer signals to rank the profiles.';
  } else if (best) {
    const verb = matchedProfiles === 1 ? 'matches' : 'match';
    summary.textContent = `Best fit: ${best.name} · ${matchedProfiles} of ${cards.length} profiles ${verb} at least one signal`;
  } else {
    summary.textContent = 'No profile matches the selected signals.';
  }
}

async function runBuyerMatch() {
  const summary = q('fit-summary');
  const token = ++state.buyerMatchToken;
  const selected = state.buyerSignals.slice();
  if (!selected.length) {
    applyBuyerMatch({ matches: [], selected_signals: [], best_profile_id: null });
    const clear = q('fit-clear');
    if (clear) clear.hidden = true;
    return;
  }
  state.buyerMatchBusy = true;
  if (summary) summary.textContent = 'Ranking profiles…';
  try {
    const result = await api('POST', '/v1/buyers/match', { signals: selected });
    if (token !== state.buyerMatchToken) return;
    applyBuyerMatch(result);
  } catch (error) {
    if (token !== state.buyerMatchToken) return;
    if (summary) summary.textContent = `Could not rank profiles: ${error.message}`;
    toast(`Buyer match failed: ${error.message}`, true);
  } finally {
    if (token === state.buyerMatchToken) state.buyerMatchBusy = false;
  }
}

function toggleBuyerSignal(signalId) {
  const index = state.buyerSignals.indexOf(signalId);
  if (index >= 0) state.buyerSignals.splice(index, 1);
  else state.buyerSignals.push(signalId);
  document.querySelectorAll('#buyer-signals .signal-chip').forEach((chip) => {
    chip.setAttribute('aria-pressed', state.buyerSignals.includes(chip.dataset.signalId) ? 'true' : 'false');
  });
  const clear = q('fit-clear');
  if (clear) clear.hidden = state.buyerSignals.length === 0;
  runBuyerMatch();
  loadRunbook();
  loadEvidence();
}

const CONTACT_EMAIL = 'aah@a2zsoc.com';

function buildContactDraft() {
  const profiles = (state.buyers && state.buyers.icps) || [];
  const bestCard = document.querySelector('#icp-grid .icp-card.is-best');
  const bestId = bestCard ? bestCard.dataset.icpId : null;
  const profile = profiles.find((icp) => icp.id === bestId) || profiles[0] || null;
  const labels = new Map(
    ((state.buyers && state.buyers.signals) || []).map((signal) => [signal.id, signal.label])
  );
  const selected = state.buyerSignals.map((id) => labels.get(id) || id);
  const subject = `Apex ISR evaluation${profile ? ` — ${profile.name}` : ''}`;
  const lines = [
    'Hello,',
    '',
    profile
      ? `I am evaluating Apex ISR against the "${profile.name}" profile.`
      : 'I am evaluating Apex ISR.',
    selected.length
      ? `Selected buyer signals: ${selected.join(', ')}.`
      : 'Buyer signals: none selected yet.',
    state.version ? `Repository version reviewed: v${state.version}.` : '',
    '',
    'Deployment context or constraints:',
    '- ',
    '',
    'Preferred next step:',
    '- ',
  ];
  return { subject, body: lines.join('\n') };
}

function updateContactDraft() {
  const anchor = q('buyer-contact');
  if (!anchor) return;
  const { subject, body } = buildContactDraft();
  anchor.href = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  const sub = q('contact-sub');
  if (sub) {
    const count = state.buyerSignals.length;
    sub.textContent = count
      ? `${count} selected signal${count === 1 ? '' : 's'} included in the draft`
      : 'Draft opens in your email client';
  }
}

async function copyEvaluationSummary() {
  const status = q('contact-status');
  const { subject, body } = buildContactDraft();
  const text = `Subject: ${subject}\n\n${body}`;
  try {
    await navigator.clipboard.writeText(text);
    if (status) status.textContent = 'Evaluation summary copied.';
    toast('Evaluation summary copied');
  } catch {
    if (status) status.textContent = 'Clipboard unavailable — select the summary text manually.';
    toast('Clipboard unavailable', true);
  }
}

function renderTrust(trust) {
  const flow = q('trust-flow');
  const list = q('trust-list');
  const sub = q('trust-sub');
  const flows = (trust && trust.flows) || [];
  const facts = (trust && trust.facts) || [];
  if (sub) sub.textContent = `${facts.length} facts · ${flows.length}-step data flow`;
  if (flow) {
    // Flow labels and details come from the API registry and pass through escapeHtml.
    flow.innerHTML = flows
      .map(
        (step, index) =>
          `<div class="trust-node" role="listitem" data-flow-id="${escapeHtml(step.id)}">` +
          `<span class="trust-node-label">${escapeHtml(step.label)}</span>` +
          `<p class="trust-node-detail">${escapeHtml(step.detail)}</p></div>` +
          (index < flows.length - 1
            ? '<div class="trust-arrow" aria-hidden="true">→</div>'
            : '')
      )
      .join('');
  }
  if (list) {
    list.innerHTML = facts
      .map(
        (fact) =>
          `<article class="trust-fact" data-trust-id="${escapeHtml(fact.id)}">` +
          `<h4 class="trust-topic">${escapeHtml(fact.topic)}</h4>` +
          `<p class="trust-summary">${escapeHtml(fact.summary)}</p>` +
          `<p class="trust-boundary"><strong>Boundary:</strong> ${escapeHtml(fact.boundary)}</p>` +
          `</article>`
      )
      .join('');
  }
}

function renderEvidence(data) {
  const list = q('evidence-list');
  const sub = q('evidence-sub');
  if (!list) return;
  const items = (data && data.items) || [];
  const selected = (data && data.selected_signals) || [];
  if (sub) {
    const claimWord = items.length === 1 ? 'claim' : 'claims';
    sub.textContent = selected.length
      ? `${items.length} ${claimWord} · ${selected.length} selected signal${selected.length === 1 ? '' : 's'}`
      : `${items.length} ${claimWord} · all signals`;
  }
  // Every field and command is escaped; commands remain plain text in data attributes.
  list.innerHTML = items
    .map((item) => {
      const commands = (item.commands || [])
        .map(
          (command) =>
            `<div class="runbook-command"><pre><code>${escapeHtml(command)}</code></pre><button class="btn btn-sm" type="button" data-copy-command="${escapeHtml(command)}">Copy</button></div>`
        )
        .join('');
      return (
        `<article class="evidence-item" data-evidence-id="${escapeHtml(item.id)}" data-evidence-signal="${escapeHtml(item.signal_id)}">` +
        `<div class="evidence-head"><span class="badge evidence-signal">${escapeHtml(item.signal_label)}</span>` +
        `<span class="evidence-order">Evidence ${String(item.order).padStart(2, '0')}</span></div>` +
        `<p class="evidence-claim">${escapeHtml(item.claim)}</p>` +
        `<dl class="evidence-facts">` +
        `<div class="evidence-row"><dt>Artifact</dt><dd><code>${escapeHtml(item.artifact)}</code></dd></div>` +
        `<div class="evidence-row"><dt>Verify</dt><dd>${escapeHtml(item.verify)}</dd></div>` +
        `<div class="evidence-row"><dt>Boundary</dt><dd>${escapeHtml(item.boundary)}</dd></div>` +
        `</dl>` +
        (commands ? `<div class="evidence-cmds">${commands}</div>` : '') +
        `</article>`
      );
    })
    .join('');
}

async function loadEvidence() {
  const token = ++state.evidenceToken;
  const selected = state.buyerSignals.slice();
  state.evidenceBusy = true;
  try {
    const result = await api('POST', '/v1/buyers/evidence', { signals: selected });
    if (token !== state.evidenceToken) return;
    renderEvidence(result);
  } catch (error) {
    if (token !== state.evidenceToken) return;
    const sub = q('evidence-sub');
    if (sub) sub.textContent = `evidence unavailable: ${error.message}`;
    toast(`Evidence pack failed: ${error.message}`, true);
  } finally {
    if (token === state.evidenceToken) state.evidenceBusy = false;
  }
}

function renderRunbook(data) {
  const list = q('runbook-steps');
  const sub = q('runbook-sub');
  if (!list) return;
  const steps = (data && data.steps) || [];
  const selected = (data && data.selected_signals) || [];
  if (sub) {
    sub.textContent = selected.length
      ? `${steps.length} steps · tailored to ${selected.length} selected signal${selected.length === 1 ? '' : 's'}`
      : `${steps.length} steps · core runbook`;
  }
  const signalLabels = new Map(
    ((state.buyers && state.buyers.signals) || []).map((signal) => [signal.id, signal.label])
  );
  // Every field and command is escaped; commands remain plain text in data attributes.
  list.innerHTML = steps
    .map((step) => {
      const focus = (step.focus_signals || []).map((id) => signalLabels.get(id) || id).join(', ');
      const scopeLabel = step.scope === 'signal' ? `Selected: ${focus}` : 'Core';
      const scopeClass = step.scope === 'signal' ? ' runbook-scope--signal' : '';
      const commands = (step.commands || [])
        .map(
          (command) =>
            `<div class="runbook-command"><pre><code>${escapeHtml(command)}</code></pre><button class="btn btn-sm" type="button" data-copy-command="${escapeHtml(command)}">Copy</button></div>`
        )
        .join('');
      return (
        `<li class="runbook-step" data-runbook-id="${escapeHtml(step.id)}" data-runbook-scope="${escapeHtml(step.scope)}">` +
        `<div class="runbook-head"><span class="runbook-num">${String(step.order).padStart(2, '0')}</span>` +
        `<h4 class="runbook-title">${escapeHtml(step.title)}</h4>` +
        `<span class="badge runbook-scope${scopeClass}">${escapeHtml(scopeLabel)}</span></div>` +
        `<p class="runbook-detail">${escapeHtml(step.detail)}</p>` +
        (commands ? `<div class="runbook-cmds">${commands}</div>` : '') +
        `<p class="runbook-done"><strong>Done when:</strong> ${escapeHtml(step.done_when)}</p>` +
        `</li>`
      );
    })
    .join('');
}

async function loadRunbook() {
  const token = ++state.runbookToken;
  const selected = state.buyerSignals.slice();
  state.runbookBusy = true;
  try {
    const result = await api('POST', '/v1/buyers/runbook', { signals: selected });
    if (token !== state.runbookToken) return;
    renderRunbook(result);
  } catch (error) {
    if (token !== state.runbookToken) return;
    const sub = q('runbook-sub');
    if (sub) sub.textContent = `runbook unavailable: ${error.message}`;
    toast(`Evaluation runbook failed: ${error.message}`, true);
  } finally {
    if (token === state.runbookToken) state.runbookBusy = false;
  }
}

async function copyCommand(button) {
  const command = button.dataset.copyCommand || '';
  if (!command) return;
  try {
    await navigator.clipboard.writeText(command);
    toast('Command copied');
  } catch {
    toast('Clipboard unavailable — select the command text manually.', true);
  }
}

function renderProcurement(checks) {
  const list = q('procurement-list');
  const count = q('procurement-count');
  if (!list) return;
  if (count) count.textContent = `${checks.length} checks · unclassified-only`;
  // Every check label and detail comes from the API registry and is escaped.
  list.innerHTML = (checks || [])
    .map(
      (check) =>
        `<div class="icp-row"><dt>${escapeHtml(check.label)}</dt><dd>${escapeHtml(check.detail)}</dd></div>`
    )
    .join('');
}

async function openBuyerBrief(profileId) {
  const dialog = q('buyer-brief');
  const status = q('brief-status');
  if (!dialog || !profileId) return;
  if (status) status.textContent = 'Building brief from the public registry…';
  try {
    const result = await api('POST', '/v1/buyers/brief', {
      profile_id: profileId,
      signals: state.buyerSignals.slice(),
    });
    q('buyer-brief-title').textContent = result.title;
    const selectedCount = (result.selected_signals || []).length;
    const meta = q('buyer-brief-meta');
    if (meta) {
      meta.textContent = selectedCount
        ? `${result.profile_name} · ${result.matched_count}/${selectedCount} selected signals matched`
        : `${result.profile_name} · no signals selected`;
    }
    const text = q('buyer-brief-text');
    text.textContent = result.markdown;
    text.scrollTop = 0;
    if (state.briefUrl) URL.revokeObjectURL(state.briefUrl);
    const blob = new Blob([`${result.markdown}\n`], { type: 'text/markdown;charset=utf-8' });
    state.briefUrl = URL.createObjectURL(blob);
    const download = q('brief-download');
    if (download) {
      download.href = state.briefUrl;
      download.download = `apex-isr-buyer-brief-${result.profile_id}.md`;
    }
    if (status) status.textContent = 'No customer, contract or revenue claim is included.';
    if (!dialog.open) dialog.showModal();
    q('buyer-brief-close').focus();
  } catch (error) {
    if (status) status.textContent = `Could not build brief: ${error.message}`;
    toast(`Buyer brief failed: ${error.message}`, true);
  }
}

async function copyBuyerBrief() {
  const node = q('buyer-brief-text');
  const status = q('brief-status');
  if (!node) return;
  const text = node.textContent || '';
  try {
    await navigator.clipboard.writeText(text);
    if (status) status.textContent = 'Copied markdown to clipboard.';
    toast('Buyer brief copied');
  } catch {
    const selection = window.getSelection();
    if (selection) {
      const range = document.createRange();
      range.selectNodeContents(node);
      selection.removeAllRanges();
      selection.addRange(range);
    }
    if (status) status.textContent = 'Clipboard unavailable — brief text selected for manual copy.';
  }
}

function clearBuyerSignals() {
  state.buyerSignals = [];
  document.querySelectorAll('#buyer-signals .signal-chip').forEach((chip) => {
    chip.setAttribute('aria-pressed', 'false');
  });
  const clear = q('fit-clear');
  if (clear) clear.hidden = true;
  state.buyerMatchToken += 1;
  applyBuyerMatch({ matches: [], selected_signals: [], best_profile_id: null });
  loadRunbook();
  loadEvidence();
}

function renderGrowthMeasures(measures) {
  const node = q('growth-measures');
  if (!node) return;
  // Every interpolated value passes through escapeHtml; no raw registry HTML is inserted.
  node.innerHTML = measures
    .map(
      (measure) =>
        `<article class="measure-card" data-measure-id="${escapeHtml(measure.id)}">` +
        `<div class="measure-head"><h3 class="measure-name">${escapeHtml(measure.name)}</h3>` +
        `<span class="measure-unit">${escapeHtml(measure.unit)}</span></div>` +
        `<p>${escapeHtml(measure.definition)}</p>` +
        `<dl><dt>Formula</dt><dd>${escapeHtml(measure.formula)}</dd>` +
        `<dt>Edge cases</dt><dd>${escapeHtml(measure.edge_case)}</dd></dl></article>`
    )
    .join('');
}

function formatPeriodLabel(iso, period) {
  const text = String(iso || '');
  if (period === 'year') return text.slice(0, 4);
  if (period === 'quarter') {
    const month = Number(text.slice(5, 7));
    return `${text.slice(0, 4)} Q${Math.floor((month - 1) / 3) + 1}`;
  }
  return text.slice(0, 7);
}

function renderContractGrowth(contract) {
  const list = q('growth-contract-list');
  const sub = q('growth-contract-sub');
  if (!list || !sub) return;
  if (!contract || !Array.isArray(contract.points) || contract.points.length === 0) {
    list.innerHTML = '<p class="empty">Add at least one contract span to derive growth from contract starts.</p>';
    sub.textContent = 'no spans';
    return;
  }
  const points = contract.points;
  const rates = contract.rates || [];
  sub.textContent = `${points.length} ${contract.period} period${points.length === 1 ? '' : 's'} · compound ${formatSignedPercent(contract.compound_rate)}`;
  // Period labels come from the API ISO dates; every value passes through escapeHtml.
  list.innerHTML = points
    .map((point, index) => {
      const rate = index === 0 ? null : rates[index - 1];
      const value = Number(rate);
      const cls = index === 0 || rate === null || rate === undefined ? 'rate-undefined' : value > 0 ? 'rate-positive' : value < 0 ? 'rate-negative' : '';
      const label = index === 0 ? 'first period' : formatSignedPercent(rate);
      return (
        `<div class="rate-row"><span class="rate-period">${escapeHtml(formatPeriodLabel(point.period_start, contract.period))}</span>` +
        `<span class="rate-count">${escapeHtml(point.contracts_started)} starts</span>` +
        `<span class="rate-value ${cls}">${escapeHtml(label)}</span></div>`
      );
    })
    .join('');
}

function renderParallelCurve(parallel) {
  const list = q('growth-curve-list');
  const sub = q('growth-curve-sub');
  if (!list || !sub) return;
  const milestones = parallel.milestones || [];
  const customers = Number(parallel.customers) || 0;
  sub.textContent = customers ? `${customers} customer${customers === 1 ? '' : 's'} in the denominator` : 'no customers';
  if (!milestones.length) {
    list.innerHTML = '<p class="empty">Add at least one contract span to see adoption milestones.</p>';
    return;
  }
  list.innerHTML = milestones
    .map((milestone) => {
      const share = milestone.share === null || milestone.share === undefined ? null : Number(milestone.share);
      const width = share === null ? 0 : Math.max(0, Math.min(100, share * 100));
      const value = share === null ? '–' : `${(share * 100).toFixed(1)}% (${milestone.customers}/${customers})`;
      return (
        `<div class="curve-row"><span class="curve-label">≤ ${escapeHtml(milestone.days)} d</span>` +
        `<span class="curve-track" aria-hidden="true"><span class="curve-fill" style="width: ${width}%"></span></span>` +
        `<span class="curve-value">${escapeHtml(value)}</span></div>`
      );
    })
    .join('');
}

function renderParallelDistribution(parallel) {
  const list = q('growth-dist-list');
  const sub = q('growth-dist-sub');
  if (!list || !sub) return;
  const buckets = parallel.distribution || [];
  const customers = Number(parallel.customers) || 0;
  const notReached = buckets.find((bucket) => bucket.label === 'Not reached');
  if (!buckets.length) {
    list.innerHTML = '<p class="empty">Add at least one contract span to see the distribution.</p>';
    sub.textContent = 'no customers';
    return;
  }
  sub.textContent = customers
    ? `${customers} customer${customers === 1 ? '' : 's'} · ${notReached ? notReached.customers : 0} not reached`
    : 'no customers';
  // Bucket labels and shares come from the API; every value is escaped.
  list.innerHTML = buckets
    .map((bucket) => {
      const share = bucket.share === null || bucket.share === undefined ? null : Number(bucket.share);
      const width = share === null ? 0 : Math.max(0, Math.min(100, share * 100));
      const value = share === null ? '–' : `${(share * 100).toFixed(1)}% (${bucket.customers}/${customers})`;
      const cls = bucket.label === 'Not reached' ? ' is-unreached' : '';
      return (
        `<div class="dist-row${cls}"><span class="dist-label">${escapeHtml(bucket.label)}</span>` +
        `<span class="curve-track" aria-hidden="true"><span class="curve-fill" style="width: ${width}%"></span></span>` +
        `<span class="curve-value">${escapeHtml(value)}</span></div>`
      );
    })
    .join('');
}

function renderStartComposition(composition) {
  const rows = q('growth-comp-rows');
  const empty = q('growth-composition-empty');
  const sub = q('growth-comp-sub');
  if (!rows || !empty || !sub) return;
  if (!composition || !Array.isArray(composition.points) || composition.points.length === 0) {
    rows.innerHTML = '';
    empty.hidden = false;
    empty.textContent = 'No contract-start composition yet. Add at least one contract span with a derivation period.';
    sub.textContent = 'no periods';
    return;
  }
  empty.hidden = true;
  const period = composition.period;
  const points = composition.points;
  const periodWord = period === 'year' ? 'annual' : period === 'quarter' ? 'quarterly' : 'monthly';
  const share =
    composition.parallel_share === null || composition.parallel_share === undefined
      ? '–'
      : `${(Number(composition.parallel_share) * 100).toFixed(1)}%`;
  sub.textContent = `${points.length} ${periodWord} period${points.length === 1 ? '' : 's'} · ${composition.parallel_starts} parallel / ${composition.total_starts} starts (${share})`;
  // Period labels and counts come from analyst-supplied spans; every value is escaped.
  rows.innerHTML = points
    .map((point) => {
      const pointShare =
        point.parallel_share === null || point.parallel_share === undefined
          ? '–'
          : `${(Number(point.parallel_share) * 100).toFixed(1)}%`;
      return (
        `<tr><td>${escapeHtml(formatPeriodLabel(point.period_start, period))}</td>` +
        `<td class="num">${escapeHtml(point.new_starts)}</td>` +
        `<td class="num">${escapeHtml(point.parallel_starts)}</td>` +
        `<td class="num">${escapeHtml(point.reengaged_starts)}</td>` +
        `<td class="num">${escapeHtml(point.total_starts)}</td>` +
        `<td class="num">${escapeHtml(pointShare)}</td></tr>`
      );
    })
    .join('');
}

function renderStartBridge(composition) {
  const list = q('growth-bridge-list');
  const empty = q('growth-bridge-empty');
  const sub = q('growth-bridge-sub');
  const note = q('growth-bridge-note');
  if (!list || !empty || !sub || !note) return;
  const bridge = composition && composition.bridge;
  if (!bridge || !Array.isArray(composition.points) || composition.points.length < 2) {
    list.innerHTML = '';
    empty.hidden = false;
    empty.textContent = 'The bridge needs at least two periods in the derived start series.';
    sub.textContent = 'single period';
    note.textContent = '';
    return;
  }
  empty.hidden = true;
  const period = composition.period;
  const signed = (value) => (value === 0 ? '0' : value > 0 ? `+${value}` : `${value}`);
  const firstLabel = formatPeriodLabel(bridge.first_period_start, period);
  const lastLabel = formatPeriodLabel(bridge.last_period_start, period);
  sub.textContent = `${firstLabel} → ${lastLabel} · ${signed(bridge.delta_starts)} starts`;
  const rows = [
    { label: 'Δ New customers', value: bridge.new_delta },
    { label: 'Δ Parallel expansion', value: bridge.parallel_delta },
    { label: 'Δ Re-engaged', value: bridge.reengaged_delta },
  ];
  const maxAbs = Math.max(1, Math.abs(bridge.delta_starts), ...rows.map((row) => Math.abs(row.value)));
  // Bridge values are integer deltas derived from the composition series; every label is escaped.
  list.innerHTML = rows
    .map((row) => {
      const cls = row.value === 0 ? 'is-zero' : row.value > 0 ? 'is-positive' : 'is-negative';
      const width = (Math.abs(row.value) / maxAbs) * 100;
      return (
        `<div class="bridge-row ${cls}"><span class="bridge-label">${escapeHtml(row.label)}</span>` +
        `<span class="bridge-track" aria-hidden="true"><span class="bridge-fill" style="width: ${width}%"></span></span>` +
        `<span class="bridge-value">${escapeHtml(signed(row.value))}</span></div>`
      );
    })
    .join('');
  const firstShare =
    composition.points[0].parallel_share === null || composition.points[0].parallel_share === undefined
      ? '–'
      : `${(Number(composition.points[0].parallel_share) * 100).toFixed(1)}%`;
  const lastShare =
    composition.points[composition.points.length - 1].parallel_share === null ||
    composition.points[composition.points.length - 1].parallel_share === undefined
      ? '–'
      : `${(Number(composition.points[composition.points.length - 1].parallel_share) * 100).toFixed(1)}%`;
  let shareChange = '';
  if (
    bridge.parallel_share_change !== null &&
    bridge.parallel_share_change !== undefined
  ) {
    const points = Number(bridge.parallel_share_change) * 100;
    const prefix = points > 0 ? '+' : '';
    shareChange = ` (${prefix}${points.toFixed(1)} pp)`;
  }
  note.textContent = `Parallel share ${firstShare} → ${lastShare}${shareChange}`;
}

function renderParallelCohorts(cohorts) {
  const rows = q('growth-cohort-rows');
  const empty = q('growth-cohorts-empty');
  const sub = q('growth-cohort-sub');
  if (!rows || !empty || !sub) return;
  if (!cohorts || !Array.isArray(cohorts.cohorts) || cohorts.cohorts.length === 0) {
    rows.innerHTML = '';
    empty.hidden = false;
    empty.textContent = 'No first-contract cohorts yet. Add at least one contract span with a derivation period.';
    sub.textContent = 'no cohorts';
    return;
  }
  empty.hidden = true;
  const period = cohorts.period;
  const list = cohorts.cohorts;
  const periodWord = period === 'year' ? 'annual' : period === 'quarter' ? 'quarterly' : 'monthly';
  sub.textContent = `${list.length} ${periodWord} cohort${list.length === 1 ? '' : 's'} · by first contract start`;
  // Cohort rows are derived from analyst-supplied spans; every value is escaped.
  rows.innerHTML = list
    .map((cohort) => {
      const share =
        cohort.share_reached === null || cohort.share_reached === undefined
          ? '–'
          : `${(Number(cohort.share_reached) * 100).toFixed(1)}%`;
      const median =
        cohort.median_days === null || cohort.median_days === undefined
          ? '–'
          : fmt(cohort.median_days, 1);
      return (
        `<tr><td>${escapeHtml(formatPeriodLabel(cohort.period_start, period))}</td>` +
        `<td class="num">${escapeHtml(cohort.customers)}</td>` +
        `<td class="num">${escapeHtml(cohort.contracts)}</td>` +
        `<td class="num">${escapeHtml(cohort.reached)} (${escapeHtml(share)})</td>` +
        `<td class="num">${escapeHtml(median)}</td></tr>`
      );
    })
    .join('');
}

function renderCohortMilestones(cohorts) {
  const rows = q('growth-cohort-milestone-rows');
  const empty = q('growth-cohort-milestones-empty');
  const sub = q('growth-cohort-milestones-sub');
  if (!rows || !empty || !sub) return;
  if (!cohorts || !Array.isArray(cohorts.cohorts) || cohorts.cohorts.length === 0) {
    rows.innerHTML = '';
    empty.hidden = false;
    empty.textContent = 'No first-contract cohorts yet. Add at least one contract span with a derivation period.';
    sub.textContent = 'no cohorts';
    return;
  }
  empty.hidden = true;
  const period = cohorts.period;
  const list = cohorts.cohorts;
  const periodWord = period === 'year' ? 'annual' : period === 'quarter' ? 'quarterly' : 'monthly';
  sub.textContent = `${list.length} ${periodWord} cohort${list.length === 1 ? '' : 's'} · 30/60/90/180/365-day shares`;
  // Cohort milestone cells are derived from analyst-supplied spans; every value is escaped.
  rows.innerHTML = list
    .map((cohort) => {
      const cells = (cohort.milestones || [])
        .map((milestone) => {
          const share =
            milestone.share === null || milestone.share === undefined ? null : Number(milestone.share);
          let cls = 'is-zero';
          if (share !== null && share > 0) {
            if (share >= 0.999) cls = 'is-high';
            else if (share <= 0.5) cls = 'is-low';
            else cls = 'is-mid';
          }
          const label =
            share === null ? '–' : `${milestone.customers}/${cohort.customers} · ${(share * 100).toFixed(1)}%`;
          return `<td class="num milestone-cell ${cls}">${escapeHtml(label)}</td>`;
        })
        .join('');
      return `<tr><td>${escapeHtml(formatPeriodLabel(cohort.period_start, period))}</td>${cells}</tr>`;
    })
    .join('');
}

function renderGrowthResult(result) {
  const parallel = result.parallel_contracts || {};
  const growth = result.growth || {};
  const median = q('growth-median');
  const medianSub = q('growth-median-sub');
  if (median) median.textContent = lockOrDefaults(parallel.median_days);
  if (medianSub) {
    medianSub.textContent =
      parallel.median_days === null || parallel.median_days === undefined
        ? 'no customer reached parallel yet'
        : `p25 ${fmt(parallel.p25_days, 1)} · p75 ${fmt(parallel.p75_days, 1)} days`;
  }
  const reached = q('growth-reached');
  const reachedSub = q('growth-reached-sub');
  if (reached) {
    reached.textContent =
      parallel.share_reached === null || parallel.share_reached === undefined
        ? '–'
        : `${fmt(Number(parallel.share_reached) * 100, 1)}%`;
  }
  if (reachedSub) reachedSub.textContent = `${parallel.reached ?? 0} of ${parallel.customers ?? 0} customers reached parallel`;
  const latest = q('growth-latest-rate');
  const latestSub = q('growth-latest-sub');
  if (latest) latest.textContent = formatSignedPercent(growth.latest_rate);
  if (latestSub) {
    latestSub.textContent =
      (growth.rates || []).length === 0
        ? 'from period counts · needs at least two periods'
        : `from period counts · ${(growth.counts || []).length} periods in the series`;
  }
  const compound = q('growth-compound-rate');
  const compoundSub = q('growth-compound-sub');
  if (compound) compound.textContent = formatSignedPercent(growth.compound_rate);
  if (compoundSub) {
    compoundSub.textContent =
      growth.annualised_rate === null || growth.annualised_rate === undefined
        ? 'from period counts · per period'
        : `from period counts · annualised ${formatSignedPercent(growth.annualised_rate)}`;
  }
  const asOf = q('growth-asof-label');
  if (asOf) asOf.textContent = `as of ${formatUtcInput(result.as_of)} UTC`;
  const seriesSub = q('growth-series-sub');
  if (seriesSub) {
    const count = (growth.counts || []).length;
    seriesSub.textContent = `${count} period${count === 1 ? '' : 's'} · ${growth.periods_per_year ? `${growth.periods_per_year}/yr` : 'not annualised'}`;
  }
  const rows = q('growth-customer-rows');
  const empty = q('growth-customers-empty');
  const entries = parallel.entries || [];
  if (rows) {
    // Customer ids come from analyst-supplied input; every value is escaped.
    rows.innerHTML = entries
      .map(
        (entry) =>
          `<tr><td>${escapeHtml(entry.customer_id)}</td>` +
          `<td class="num">${escapeHtml(entry.contracts)}</td>` +
          `<td>${escapeHtml(formatUtcInput(entry.first_started_at))}</td>` +
          `<td>${entry.parallel_at ? escapeHtml(formatUtcInput(entry.parallel_at)) : '–'}</td>` +
          `<td class="num">${entry.time_to_parallel_days === null || entry.time_to_parallel_days === undefined ? '–' : escapeHtml(fmt(entry.time_to_parallel_days, 1))}</td></tr>`
      )
      .join('');
  }
  if (empty) {
    empty.hidden = entries.length > 0;
    empty.textContent = entries.length ? '' : 'Add at least one contract span to compute customer timing.';
  }
  const rateList = q('growth-rate-list');
  if (rateList) {
    const rates = growth.rates || [];
    if (!rates.length) {
      rateList.innerHTML = '<p class="empty">Add at least two period counts to compute growth rates.</p>';
    } else {
      rateList.innerHTML = rates
        .map((rate, index) => {
          const value = Number(rate);
          const cls = rate === null || rate === undefined ? 'rate-undefined' : value > 0 ? 'rate-positive' : value < 0 ? 'rate-negative' : '';
          return (
            `<div class="rate-row"><span class="rate-period">Period ${index + 2}</span>` +
            `<span class="rate-count">${escapeHtml((growth.counts || [])[index + 1] ?? '–')}</span>` +
            `<span class="rate-value ${cls}">${escapeHtml(formatSignedPercent(rate))}</span></div>`
          );
        })
        .join('');
    }
  }
  renderContractGrowth(result.contract_growth);
  renderParallelCurve(parallel);
  renderParallelDistribution(parallel);
  renderStartComposition(result.start_composition);
  renderStartBridge(result.start_composition);
  renderParallelCohorts(result.cohorts);
  renderCohortMilestones(result.cohorts);
}

function resetGrowthForm(run = true) {
  const scenario = ILLUSTRATIVE_CONTRACT_SCENARIO;
  q('growth-as-of').value = scenario.as_of;
  q('growth-counts').value = scenario.counts.join(', ');
  q('growth-periods').value = String(scenario.periods_per_year);
  if (q('growth-period')) q('growth-period').value = scenario.period;
  q('growth-spans').value = formatScenarioSpans(scenario.spans);
  state.growthUsingIllustrative = true;
  const source = q('growth-source');
  if (source) {
    source.textContent = 'Illustrative scenario';
    source.className = 'badge badge-warn';
  }
  const status = q('growth-status');
  if (status) {
    status.textContent = 'Illustrative scenario loaded.';
    status.className = 'growth-status is-illustrative';
  }
  if (run) runGrowthScenario();
}

async function runGrowthScenario() {
  if (state.growthBusy) return;
  const status = q('growth-status');
  const setStatus = (message) => {
    if (status) status.textContent = message;
  };
  let spans;
  try {
    spans = JSON.parse(q('growth-spans').value);
    if (!Array.isArray(spans)) throw new Error('spans must be a JSON array');
  } catch (error) {
    setStatus(`Invalid spans JSON: ${error.message}`);
    toast(`Spans JSON is invalid: ${error.message}`, true);
    return;
  }
  const countsRaw = q('growth-counts').value.trim();
  const counts = countsRaw ? countsRaw.split(',').map((part) => Number(part.trim())) : [];
  if (counts.some((value) => !Number.isInteger(value) || value < 0)) {
    setStatus('Counts must be non-negative integers separated by commas.');
    toast('Counts must be non-negative integers separated by commas.', true);
    return;
  }
  const periodsValue = q('growth-periods').value;
  const periods = periodsValue ? Number(periodsValue) : null;
  state.growthBusy = true;
  const button = q('growth-run');
  if (button) button.disabled = true;
  setStatus('Computing…');
  try {
    const result = await api('POST', '/v1/growth/analyze', {
      as_of: q('growth-as-of').value.trim(),
      spans,
      counts,
      periods_per_year: periods,
      period: q('growth-period') ? q('growth-period').value : null,
    });
    renderGrowthResult(result);
    const source = q('growth-source');
    if (source) {
      source.textContent = state.growthUsingIllustrative ? 'Illustrative scenario' : 'Custom inputs · not company data';
      source.className = state.growthUsingIllustrative ? 'badge badge-warn' : 'badge badge-ok';
    }
    if (status) status.className = state.growthUsingIllustrative ? 'growth-status is-illustrative' : 'growth-status';
    setStatus(
      state.growthUsingIllustrative
        ? 'Computed from the illustrative scenario, not company results.'
        : 'Computed from the inputs above.'
    );
  } catch (error) {
    setStatus(`Could not compute: ${error.message}`);
    toast(`Growth analysis failed: ${error.message}`, true);
  } finally {
    state.growthBusy = false;
    if (button) button.disabled = false;
  }
}

async function loadBuyers() {
  if (state.buyersBusy || state.buyersLoaded) return;
  state.buyersBusy = true;
  const count = q('icp-count');
  if (count) count.textContent = 'loading';
  try {
    const data = await api('GET', '/v1/buyers');
    if (!data || !Array.isArray(data.icps) || !Array.isArray(data.measures)) {
      throw new Error('Buyer profile response is malformed');
    }
    state.buyers = data;
    state.buyersLoaded = true;
    renderICPProfiles(data);
    renderBuyerSignals(data.signals || []);
    renderProcurement(data.procurement || []);
    renderTrust(data.trust || { flows: [], facts: [] });
    loadRunbook();
    loadEvidence();
    updateContactDraft();
    renderGrowthMeasures(data.measures);
    if (!state.growthInitialized) {
      state.growthInitialized = true;
      resetGrowthForm(false);
    }
    await runGrowthScenario();
  } catch (error) {
    if (count) count.textContent = 'unavailable';
    const grid = q('icp-grid');
    if (grid) grid.innerHTML = `<p class="empty">Could not load buyer profiles: ${escapeHtml(error.message)}</p>`;
    const status = q('growth-status');
    if (status) status.textContent = `Could not load growth definitions: ${error.message}`;
    toast(`Buyer profiles failed to load: ${error.message}`, true);
  } finally {
    state.buyersBusy = false;
  }
}

function setupBuyers() {
  const form = q('growth-form');
  if (!form) return;
  const signalBox = q('buyer-signals');
  if (signalBox) {
    signalBox.addEventListener('click', (event) => {
      const chip = event.target.closest('button[data-signal-id]');
      if (chip) toggleBuyerSignal(chip.dataset.signalId);
    });
  }
  const clear = q('fit-clear');
  if (clear) clear.addEventListener('click', clearBuyerSignals);
  const grid = q('icp-grid');
  if (grid) {
    grid.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-brief-id]');
      if (button) openBuyerBrief(button.dataset.briefId);
    });
  }
  const runbookSteps = q('runbook-steps');
  if (runbookSteps) {
    runbookSteps.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-copy-command]');
      if (button) copyCommand(button);
    });
  }
  const evidenceList = q('evidence-list');
  if (evidenceList) {
    evidenceList.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-copy-command]');
      if (button) copyCommand(button);
    });
  }
  const contactCopy = q('contact-copy-btn');
  if (contactCopy) contactCopy.addEventListener('click', copyEvaluationSummary);
  const buyerContact = q('buyer-contact');
  if (buyerContact) buyerContact.addEventListener('click', updateContactDraft);
  const fitBrief = q('fit-brief');
  if (fitBrief) {
    fitBrief.addEventListener('click', () => openBuyerBrief(fitBrief.dataset.briefId));
  }
  const briefDialog = q('buyer-brief');
  if (briefDialog) {
    const close = q('buyer-brief-close');
    if (close) close.addEventListener('click', () => briefDialog.close());
    briefDialog.addEventListener('click', (event) => {
      if (event.target === briefDialog) briefDialog.close();
    });
    const copy = q('brief-copy');
    if (copy) copy.addEventListener('click', copyBuyerBrief);
  }
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    runGrowthScenario();
  });
  q('growth-reset').addEventListener('click', () => resetGrowthForm(true));
  form.addEventListener('input', () => {
    state.growthUsingIllustrative = false;
    const source = q('growth-source');
    if (source) {
      source.textContent = 'Custom inputs · not company data';
      source.className = 'badge badge-ok';
    }
    const status = q('growth-status');
    if (status) {
      status.textContent = 'Inputs changed. Compute to refresh the measures.';
      status.className = 'growth-status';
    }
  });
}

function setupPalette() {
  q('cmd-open').addEventListener('click', openPalette);
  q('palette-input').addEventListener('input', () => {
    state.paletteIndex = 0;
    renderPalette();
  });
  q('palette-input').addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      state.paletteIndex = Math.min(state.paletteIndex + 1, state.paletteItems.length - 1);
      renderPalette();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      state.paletteIndex = Math.max(state.paletteIndex - 1, 0);
      renderPalette();
    } else if (event.key === 'Enter') {
      event.preventDefault();
      runPaletteIndex(state.paletteIndex);
    }
  });
  q('palette-list').addEventListener('click', (event) => {
    const item = event.target.closest('[data-index]');
    if (item) runPaletteIndex(Number(item.dataset.index));
  });
  q('palette').addEventListener('click', (event) => {
    if (event.target === q('palette')) q('palette').close();
  });
  document.addEventListener('keydown', (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      openPalette();
    }
  });
}

/* ── Boot ────────────────────────────────────────────────────────────── */

function catalogFailed(error) {
  q('tile-objects').textContent = 'error';
  q('tile-regimes').textContent = 'catalog unavailable';
  q('catalog-count').textContent = 'unavailable';
  q('catalog-empty').textContent = `Catalog could not be loaded: ${error.message}`;
  q('catalog-empty').hidden = false;
  toast(`Catalog failed to load: ${error.message}`, true);
}

async function boot() {
  const meta = document.querySelector('meta[name="apex-version"]');
  state.version = meta ? meta.content : '';
  setupClock();
  setupNav();
  setupCatalog();
  setupScreen();
  setupThreat();
  setupEntities();
  setupPasses();
  setupLive();
  setupCot();
  setupApi();
  setupBuyers();
  setupPalette();
  setupShortcuts();
  setupGlobe();

  const initial = (location.hash || '').replace('#', '');
  showView(VIEWS[initial] ? initial : 'overview', { replaceHash: true });
  refreshHealth();

  try {
    await loadCatalog();
  } catch (error) {
    catalogFailed(error);
  }
  if (state.catalog) {
    refreshPositions();
    runScreen();
    if (state.view === 'passes' && !state.passes && !state.passesBusy) predictPasses();
  }
  window.setInterval(refreshHealth, 30000);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}