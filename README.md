# Apex ISR — Intelligence, Surveillance, Reconnaissance

Open sensor-fusion and orbital-analysis toolkit: TLE parsing, SGP4/SDP4 propagation,
conjunction analysis, Kalman filtering, track management, cross-INT entity resolution
and threat assessment — usable as a Python library, an HTTP API, a CLI and an MCP server.

**871 tests** · **Python 3.10–3.12** · **numpy + sgp4 + FastAPI** · **AGPL-3.0**

---

## Table of Contents

- [What is implemented](#what-is-implemented)
- [What is not implemented yet](#what-is-not-implemented-yet)
- [Install](#install)
- [HTTP API](#http-api)
- [Console UI](#console-ui)
- [CLI](#cli)
- [MCP server](#mcp-server)
- [Docker](#docker)
- [Architecture](#architecture)
- [Units and conventions](#units-and-conventions)
- [Test suite](#test-suite)
- [License](#license)

---

## What is implemented

| Package | Module | Contents |
|---|---|---|
| `fusion` | `sgp4.py` | SGP4/SDP4 propagator, TLE parser, TEME/ECI/ECEF/geodetic transforms, Julian-date helpers |
| `fusion` | `access.py` | Ground-station look angles (azimuth, elevation, slant range) and pass-window prediction above an elevation mask |
| `fusion` | `tle_parser.py` | Two-line and three-line TLE parsing, checksum validation, file loading |
| `fusion` | `conjunction.py` | Closest approach, 1D/2D collision probability, conjunction analysis, CDM generation, CCSDS-style text and CCSDS 508.0-style KVN |
| `fusion` | `orbital_graph.py` | Orbital proximity graph, clustering and orbital similarity |
| `fusion` | `ekf.py` | Extended Kalman Filter, Bearing-Only EKF, Range-Bearing EKF |
| `fusion` | `adaptive_kalman.py` | Adaptive KF (online Q/R adaptation), Robust KF (Huber outlier rejection), Unscented KF |
| `fusion` | `track.py` | Track lifecycle (tentative → confirmed → deleted), M-of-N confirmation, quality scoring, gated association |
| `isr` | `collection.py` | Sensor registry, collection tasks and plans, priority management, tasking |
| `isr` | `cross_int.py` | Cross-INT correlation, entity disambiguation, identity resolution |
| `isr` | `entity_resolution.py` | Entity resolution across HUMINT, SIGINT, GEOINT, OSINT, MASINT and CYBINT with confidence scoring |
| `isr` | `dissemination.py` | Product generation, formatting, priority routing, coalition sharing and classification handling |
| `isr` | `threat.py` | Weighted threat scoring, intent inference, behavior patterns, alert generation |
| `isr` | `cot.py` | Cursor-on-Target (CoT) v2.0 XML event encoding for TAK-family clients |
| `apex_isr` | `api.py`, `landing.py`, `static/`, `cli.py`, `mcp_server.py`, `service.py`, `schemas.py`, `live.py` | FastAPI service + self-contained console at `/` (static assets under `/assets`), `apex-isr` CLI, MCP stdio server, shared service functions and on-demand live-feed fetchers |
| `apex_isr` | `growth/icp.py`, `growth/measures.py`, `growth/metrics.py` | Ideal-customer-profile registry, growth measure definitions, and pure Decimal contract-timing and growth-rate metrics |

## What is not implemented yet

This is stated explicitly so nobody plans around capabilities that do not exist:

- Particle filter, IMM, JPDA / MHT / GNN data association
- STANAG 4607 formatting
- Persistent storage, authentication and multi-tenancy (the `/` console is an unauthenticated client of the same API)
- Persistent customer or contract records (growth metrics are computed from caller-supplied spans and are not stored)
- INT sources beyond the six listed (there is no FININT module)

`GET /v1/info` (and `apex-isr info`) returns this same capability inventory.

---

## Install

```bash
git clone https://github.com/AAH20/Apex_ISR.git
cd Apex_ISR
python -m venv .venv && source .venv/bin/activate
pip install -e ".[api,dev]"
pytest
```

Runtime dependencies are `numpy` and `sgp4` (the MIT-licensed reference SGP4 implementation,
used for propagation). The `api` extra adds FastAPI and uvicorn; the `dev` extra adds
pytest, pytest-cov, httpx, ruff, mypy and flake8.

Both import styles work: `from fusion.sgp4 import ...` (after install or with `src/` on the
path) and `from src.fusion.sgp4 import ...` (from the repository root).

---

## HTTP API

```bash
apex-isr serve --host 127.0.0.1 --port 8000
# or
uvicorn apex_isr.api:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs at `http://127.0.0.1:8000/docs`. `GET /` serves the console UI
(one self-contained page, assets under `/assets`, no external requests) — see
[Console UI](#console-ui).

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Console UI (orbital globe, catalog, screening, passes, threat, entities, CoT, API console) |
| `GET` | `/health` | Liveness probe |
| `GET` | `/v1/info` | Version, capabilities, explicit not-implemented list |
| `GET` | `/v1/buyers` | Ideal customer profiles (who, job, pain, triggers, proof, evaluation checklist, playbook, exclusions and fit signals), buyer signals, procurement checklist, trust and data-boundary facts and growth-measure definitions |
| `POST` | `/v1/buyers/match` | Rank ideal customer profiles against selected buyer signals; returns best fit, matched signals and coverage |
| `POST` | `/v1/buyers/brief` | Build a deterministic markdown buyer evaluation brief for one profile with optional matched-signal context |
| `POST` | `/v1/buyers/runbook` | Build a signal-tailored evaluation runbook from shipped commands, with per-step Done-when criteria |
| `POST` | `/v1/buyers/evidence` | Return signal-level claims tied to shipped artifacts, verification steps and explicit boundaries |
| `POST` | `/v1/growth/analyze` | Compute time-to-parallel-contracts (median, p25/p75, 30/60/90/180/365-day adoption milestones, six distribution buckets and first-contract cohorts) and period/compound growth rates; optional `period` (`month`/`quarter`/`year`) also derives contract-start growth, cohort rows with per-cohort adoption milestones, new/parallel/re-engaged start composition and an additive start-growth bridge from the spans |
| `GET` | `/v1/catalog` | Bundled CelesTrak demo catalog (16 real element sets, provenance metadata) |
| `GET` | `/v1/catalog/live` | Refresh the bundled catalog objects from live CelesTrak GP (7 groups) + SATCAT; snapshot objects kept as fallback |
| `GET` | `/v1/live/hazards` | Live hazards: USGS earthquakes, NASA EONET, GDACS, NOAA NHC, WHO outbreaks |
| `GET` | `/v1/live/events` | Live GeoConfirmed conflicts + GDELT headlines; optional UCDP events with `UCDP_ACCESS_TOKEN` |
| `GET` | `/v1/live/aviation` | Live ADS-B (adsb.lol), nearby airports (OurAirports) and FAA NAS status around `lat`/`lon`/`radius_nm` (≤ 250 nm) |
| `POST` | `/v1/tle/parse` | Parse a TLE pair into orbital elements |
| `POST` | `/v1/propagate` | SGP4/SDP4 propagation at requested times (minutes since epoch); `geodetic: true` adds sub-satellite `latitude_deg`, `longitude_deg`, `altitude_km` |
| `POST` | `/v1/passes` | Ground-station pass prediction for one TLE: look angles, AOS/TCA/LOS (UTC), max elevation; complete passes only |
| `POST` | `/v1/conjunction` | Conjunction analysis for two ECI state vectors (m, m/s); returns CDM dict, CCSDS-style text and `cdm_kvn` |
| `POST` | `/v1/screen` | Pairwise screening of a TLE catalog over a time window; every object is propagated to the latest element epoch (returned as `reference_epoch_utc`) before comparison |
| `POST` | `/v1/threat/assess` | Threat score, intent, behavior pattern and alert for a track |
| `POST` | `/v1/entities/resolve` | Resolve multi-INT observations into entities with confidence |
| `POST` | `/v1/format/cot` | Encode a track as a Cursor-on-Target (CoT) v2.0 XML event |

Example:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/propagate \
  -H 'Content-Type: application/json' \
  -d '{
    "line1": "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
    "line2": "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537",
    "tsince_minutes": [0, 10]
  }'
```

Invalid input (bad checksum, malformed TLE, unknown INT source) returns HTTP 422 with a
`detail` message.

Live-feed endpoints fetch public sources **server-side** on demand and return per-source
`status` records (`ok`, `count`, `error`, plus `skipped` for optional sources). Responses are
cached in-process for short TTLs (hazards 120 s, aviation 30 s, events and catalog 300 s); a
feed returns HTTP 502 only when every source for that feed fails. `UCDP_ACCESS_TOKEN` is
optional — without it UCDP is reported as skipped and the feed still works. No request leaves
the browser console; live data is always proxied through the API.

---

## Console UI

`GET /` serves a single-page console built from `src/apex_isr/static/` (vanilla ES
modules + Canvas 2D, no framework, no CDN, no external requests):

- **Overview** — orthographic globe (Natural Earth land, graticule, night terminator
  from the solar position, ground tracks, sub-satellite markers) with a **Live layers** bar:
  toggleable hazard dots, conflict diamonds and Cairo ADS-B aircraft triangles plot from the
  live API on demand, show per-layer counts and source health (`degraded` on upstream errors),
  and are clickable; the Inspector renders the selected feature with Center and Open-feed
  actions. Includes **theater presets** (Global / MENA / Europe / Indo-Pacific / Americas) and a
  **timeline transport** (−15 / Play / +15 min / Now) beside the time-offset slider, the target
  UTC timestamp in the globe subtitle, a cursor lat/lon readout in the globe header (inverse
  orthographic projection), object inspector, data provenance and a **Live activity** rail with
  All / Hazards / Conflicts / Aircraft filter chips and counts. It ranks loaded features by
  priority (emergency / frontline / severity, then newest) with keyboard-selectable rows that
  focus the globe and open the Inspector. The globe also expands to a full-viewport focus mode
  (Expand button, `F`, `Esc`) with an inert background and trapped focus, a **great-circle
  measure** mode (`M` or Measure) plots A/B points, a dashed arc and a readout with km, nm and
  initial bearing, and a **Keyboard shortcuts** sheet opens from `?` or the top-bar help
  button.
- **Catalog** — search and regime filter over the bundled CelesTrak snapshot, live
  altitude at the selected time offset, locate on globe and prefill CoT; **Refresh from
  CelesTrak** pulls live GP + SATCAT element sets (snapshot fallback for failed groups).
- **Conjunctions** — screening parameters → events table → **Analyze CDM** refines the
  closest approach from epoch-aligned propagated states and renders the CCSDS-style
  KVN message.
- **Passes** — station presets/custom coordinates, object picker, elevation mask and window →
  complete visibility windows (AOS/TCA/LOS UTC, max elevation, duration, azimuth) with a
  **Show** action that jumps the timeline to TCA on the globe.
- **Live feeds** — on-demand hazards table (USGS / EONET / GDACS / NHC / WHO), verified
  conflict zones with GDELT headlines, and local air traffic with nearest airports and FAA
  NAS advisories; sections render progressively with per-source status chips.
- **Threat** — range sliders and presets → gauge, alert and indicators.
- **Entities** — observations JSON → resolved entity cards with confidence meters.
- **CoT export** — form prefilled from the selected object's sub-satellite point.
- **API reference** — endpoint list from `/openapi.json` plus a live request console.
- **Who it's for** — four ideal-customer-profile cards grounded in shipped API, library, console
  and deployment surfaces. A **Find your fit** bar offers six buyer-signal chips; selecting any
  signal calls `POST /v1/buyers/match`, reorders the cards with the best fit first and adds
  **Best fit** and `N/M signals` badges (clearing restores the primary-wedge-first order).
  Each card has a **Buyer brief** button; when signals are selected, **Open best-fit brief**
  builds a deterministic markdown evaluation brief through `POST /v1/buyers/brief` in a
  scrollable dialog with Copy markdown and Download .md. A **Suggested evaluation runbook**
  panel loads a seven-step core sequence and adds signal-tailored steps with copyable commands
  and Done-when criteria as signals are selected. An **Evidence behind your signals** panel maps
  each claim to a shipped artifact, verification path, boundary and copyable command, filtered
  by selected signals. A collapsible **Procurement & deployment checklist** lists seven
  diligence facts (licence, runtime, deployment, data, interfaces, outputs, not included). A
  **Trust & data boundaries** panel renders a three-node data flow and nine explicit facts
  covering browser boundary, server egress, auth/tenancy, storage, credentials, supply chain,
  AGPL obligations, export-control boundary and vulnerability disclosure. A **Continue the
  evaluation** panel prepares an editable `mailto:` intro draft and copies the same summary
  without transmitting anything. Each card shows the buyer, job, pain, buying triggers,
  inspectable proof, first value and entry path, with an expandable **Evaluation checklist,
  expansion playbook & exclusions** section (question → evidence rows, parallel-contract steps
  and a not-a-fit boundary). A **Contract
  growth workbench** carries definitions for **time to parallel contracts** and **growth rate**
  and computes a scenario through `POST /v1/growth/analyze`, with a **Parallel adoption by day**
  bar panel (30/60/90/180/365-day milestone shares), a **Time-to-parallel distribution** panel
  with six bounded buckets including Not reached, a **Time to parallel by start cohort** table
  grouped by first-contract month, quarter or year, a **Cohort adoption milestones** heatmap
  table with cohort-denominator shares, a **Contract-start composition** table
  separating new, parallel expansion and re-engaged starts, a **Start growth bridge**
  panel decomposing the change between first and last period into those three
  components, a **Growth from contract starts** panel derived from the same spans,
  customer timing and period rates. It
  starts with a labelled illustrative scenario (generic `Customer A`–`Customer D`, not company
  results); editing inputs relabels it as custom inputs. See
  [`docs/ICP_GROWTH.md`](docs/ICP_GROWTH.md).

Keyboard and accessibility: `⌘K` / `Ctrl+K` opens the command palette (views, objects,
actions and loaded live map features — search `Ukraine` or an airport callsign to jump to
its marker); the globe is focusable (arrow keys rotate, `+`/`-` zoom, `R` or double-click
resets); skip link, focus rings, semantic landmarks and ARIA labels throughout; motion
tokens collapse to 1 ms under `prefers-reduced-motion`.

`scripts/ui_smoke.mjs` (Node ≥ 22 + local Chrome, no npm dependencies) drives the
console over the DevTools protocol: boot, screening + CDM, globe live layers (plot,
source status, layer toggle, overlay click inspector), cursor coordinate readout, prioritized
Live activity filters + selection, timeline transport + target UTC + theater presets, expanded
globe focus mode (button, `F`, `Esc`), great-circle measure mode (two-point distance + bearing,
`M`, `Esc`), keyboard shortcut sheet, buyer-fit cards (triggers, evaluation, playbook,
exclusions), buyer-signal chips that rank/reorder cards, contract growth workbench
(illustrative, custom, adoption milestones, yearly/quarterly span-derived contract-start
growth), buyer brief dialogs, dynamic evaluation runbook, evidence pack, trust and
data-boundary panel, buyer contact draft, procurement checklist, palette search over live
features, pass prediction + TCA-to-globe jump,
live feeds (hazards, conflict zones, air traffic), catalog live refresh, threat presets,
entities, CoT, API console, command palette, and a horizontal-overflow/clipping check at
320/390/768/1024/1440/1920 across all views (85 checks):

```bash
node scripts/ui_smoke.mjs http://127.0.0.1:8000 --shots ./ui-shots
```

---

## CLI

```bash
apex-isr info                                  # capability inventory as JSON
apex-isr parse catalog.tle                     # first TLE in the file
apex-isr propagate catalog.tle --minutes 0,10,20
apex-isr screen catalog.tle --window-minutes 1440 --step-minutes 10 --threshold-km 10
apex-isr cot --uid TRK-1 --lat 30 --lon 31 --callsign EAGLE
apex-isr serve --port 8000
apex-isr mcp                                   # MCP stdio server
```

`<tle>` arguments accept either a file path (two-line or three-line TLE sets, one or many)
or literal TLE lines separated by newlines. `python -m apex_isr ...` works the same way.

## MCP server

`apex-isr mcp` serves JSON-RPC 2.0 over stdio (protocol version `2024-11-05`), implementing
`initialize`, `tools/list`, `tools/call`, `ping`, `resources/list` and `prompts/list`.

| Tool | Input | Returns |
|---|---|---|
| `isr_parse_tle` | `line1`, `line2` | Parsed orbital elements |
| `isr_propagate` | `line1`, `line2`, `tsince_minutes[]` | TEME positions (km) and velocities (km/s) |
| `isr_conjunction` | `object1`, `object2`, `hard_body_radius` | TCA, miss distance, collision probability, CDM |
| `isr_screen_tles` | `tles[]`, window/step/threshold | Sorted conjunction events |
| `isr_assess_threat` | `track`, `context` | Threat score, intent, behavior, alert |
| `isr_resolve_entities` | `observations[]` | Resolved entities with confidence |
| `isr_to_cot` | `uid`, `lat`, `lon`, optional `hae`/`cot_type`/`time`/`callsign`/… | CoT v2.0 event XML |

---

## Docker

```bash
docker compose up --build
curl http://127.0.0.1:8000/health
```

The image is multi-stage, installs only the `api` extra, runs as a non-root user (uid 10001),
and declares a `HEALTHCHECK` against `/health`. Core endpoints make no external network
calls; the optional `/v1/catalog/live` and `/v1/live/*` endpoints fetch public sources
server-side only when called.

## Hosted deployment (Render free tier)

On each `v*` tag `.github/workflows/publish.yml` builds a multi-arch (`linux/amd64`,
`linux/arm64`) image and pushes it to `ghcr.io/aah20/apex-isr` (public; tags `0.23.0`, `0.23`,
`latest`). `render.yaml` is the Blueprint for a free Render web service (512 MB, spins down
after 15 minutes idle, `healthCheckPath: /health`, region `frankfurt`).

Deploy either from the Render Dashboard (New → Blueprint → `AAH20/Apex_ISR`), or with the API:

```bash
# Render Dashboard → Account Settings → API Keys → copy the key, then:
mkdir -p ~/.config/render && pbpaste > ~/.config/render/api_key && chmod 600 ~/.config/render/api_key
python scripts/deploy_render.py --dry-run   # prints the API request plan, no key needed
python scripts/deploy_render.py             # creates apex-isr from the GHCR image, waits for /health
```

The script reads `RENDER_API_KEY` or `~/.config/render/api_key` (never argv, never printed),
reuses an existing `apex-isr` service if present, and exits non-zero if `/health` does not
return `{"status": "ok"}` within `--timeout` seconds (default 600).

---

## Architecture

```mermaid
flowchart TD
    subgraph Inputs["Inputs"]
        TLE[TLE catalog]
        STATE[ECI state vectors]
        TRK[Track attributes]
        OBS[Multi-INT observations]
    end

    subgraph Fusion["fusion"]
        SGP4[sgp4 + tle_parser]
        CONJ[conjunction / CDM]
        ORBG[orbital_graph]
        EKF[ekf + adaptive_kalman]
        TRACK[track manager]
    end

    subgraph ISR["isr"]
        COLL[collection]
        ER[entity_resolution]
        XI[cross_int]
        THR[threat]
        DIS[dissemination]
    end

    subgraph Service["apex_isr service layer"]
        API[FastAPI]
        CLI[CLI]
        MCP[MCP stdio]
        SVC[service functions]
    end

    TLE --> SGP4 --> CONJ
    TLE --> SGP4 --> ORBG
    STATE --> CONJ
    TRK --> THR
    OBS --> ER --> XI
    SGP4 --> SVC
    CONJ --> SVC
    THR --> SVC
    ER --> SVC
    DIS --> SVC
    SVC --> API
    SVC --> CLI
    SVC --> MCP
    EKF --> TRACK
    COLL --> DIS
```

## Units and conventions

- SGP4 propagation and screening: position in **km**, velocity in **km/s**, time in
  **minutes since TLE epoch** (TEME frame).
- Conjunction state vectors (`/v1/conjunction`, `isr_conjunction`): position in **metres**,
  velocity in **m/s**, time in seconds.
- Report field names carry their units (`position_km`, `miss_distance_m`, …).
- `collision_probability` is `null` unless covariance is supplied for both objects.

---

## Validation, benchmarks and evaluation

### SGP4 accuracy — Vallado AIAA 2006-6753

Propagation delegates to the MIT-licensed [`sgp4`](https://pypi.org/project/sgp4/) reference
implementation. Against the full `tcppver.out` verification set (30 valid TLE cases, 588
states; three intentionally corrupt-checksum cases correctly rejected):

| Metric | Result |
|---|---|
| Max position error | 9.7e-8 km |
| Max velocity error | 5.0e-10 km/s |
| States compared | 588 |

Reproduce with `python scripts/validate_vallado.py SGP4-VER.TLE tcppver.out`. A 16-case /
48-state subset is checked in as `tests/data/vallado_vectors.json` and enforced by
`tests/test_vallado.py`.

### Benchmarks

`python benchmarks/bench.py --markdown BENCHMARKS.md` writes `BENCHMARKS.md` and
`benchmarks/results.json` (throughput for parsing, propagation, conjunction, screening,
tracking, threat and entity resolution; FastAPI latency p50/p95). Numbers are
machine-specific — rerun on your host.

### Evaluation scorecard

`evaluation/run_evaluation.py` scores eight weighted dimensions — tests, coverage, lint,
SGP4 accuracy, CoT/CDM standards conformance, API/MCP contract, benchmark thresholds and an
evolutionary tuning run — reading weights and thresholds from `evaluation/params.json`.
The latest run scored **1.000 / 1.000 (grade A)**; see `EVALUATION.md` and
`evaluation/report.json`.

The evolution dimension (`evaluation/evolve.py`) runs a 16-generation genetic search over
`TrackConfig` on a deterministic crossing-target scenario: fitness improved from −0.40
(default gate 100 m blends crossing targets) to 0.72 with gate ≈13.9 m, M-of-N 4.

---

## Test suite

**871 tests** collected across 28 active files (plus `tests/_unimplemented/`, which is
quarantined via `norecursedirs` and excluded from collection). Coverage is **92.22%** (line
coverage over `src/`, measured with pytest-cov).

| File | Tests |
|---|---|
| `tests/fusion/test_adaptive_kalman.py` | 37 |
| `tests/fusion/test_tle_parser.py` | 57 |
| `tests/integration/test_isr.py` | 62 |
| `tests/test_collection.py` | 48 |
| `tests/test_conjunction.py` | 32 |
| `tests/test_cross_int.py` | 29 |
| `tests/test_dissemination.py` | 21 |
| `tests/test_entity_resolution.py` | 33 |
| `tests/test_orbital_graph.py` | 41 |
| `tests/test_sgp4.py` | 77 |
| `tests/test_threat.py` | 48 |
| `tests/test_service_api.py` | 39 |
| `tests/test_vallado.py` | 17 |
| `tests/test_cot.py` | 25 |
| `tests/test_deploy_render.py` | 18 |
| `tests/test_landing.py` | 96 |
| `tests/test_catalog_and_geo.py` | 11 |
| `tests/test_passes.py` | 26 |
| `tests/test_live_feeds.py` | 40 |
| `tests/test_growth.py` | 55 |
| `tests/test_growth_cohorts.py` | 8 |
| `tests/test_growth_composition.py` | 6 |
| `tests/test_growth_bridge.py` | 6 |
| `tests/test_cohort_milestones.py` | 3 |
| `tests/test_buyer_brief.py` | 10 |
| `tests/test_buyer_runbook.py` | 11 |
| `tests/test_buyer_evidence.py` | 10 |
| `tests/test_buyer_trust.py` | 5 |
| **Total** | **871** |

```bash
pytest --cov=src --cov-report=term-missing --cov-fail-under=90
ruff check src/apex_isr tests/test_service_api.py tests/test_cot.py tests/test_vallado.py tests/test_deploy_render.py tests/test_landing.py tests/test_catalog_and_geo.py tests/test_passes.py tests/test_live_feeds.py tests/test_growth.py tests/test_growth_cohorts.py tests/test_growth_composition.py tests/test_growth_bridge.py tests/test_cohort_milestones.py tests/test_buyer_brief.py tests/test_buyer_runbook.py tests/test_buyer_evidence.py tests/test_buyer_trust.py evaluation benchmarks scripts
```

CI runs on Python 3.10, 3.11 and 3.12: editable install with `.[api,dev]`, ruff on the service
layer and evaluation/benchmark code, advisory flake8, and pytest with a 90% coverage floor.


---

## Free data sources (competitor research)

[`docs/FREE_DATA_SOURCES.md`](docs/FREE_DATA_SOURCES.md) maps the free APIs and public data sources behind ARGOS ATLAS, God's Eye View and OSIRIS — 104 sources with auth model, free limits, licence/commercial notes, competitor usage and a dated keyless reachability probe ([`docs/free-data-sources-probe.json`](docs/free-data-sources-probe.json): 44/47 endpoints HTTP 200 on 2026-12-19). Machine-readable catalog: [`docs/free-data-sources.json`](docs/free-data-sources.json); re-run the probe with `python scripts/probe_free_sources.py`. The four P0 rows are wired since v0.6.0 as `/v1/catalog/live`, `/v1/live/aviation`, `/v1/live/events` and `/v1/live/hazards` (keyless, server-side, per-source status with graceful degradation); v0.7.0 plots hazards, conflicts and Cairo ADS-B traffic as toggleable layers on the Overview globe with a click-through inspector and command-palette search; v0.8.0 adds timeline playback, ±15 min stepping, and theater presets; v0.9.0 adds a prioritized, keyboard-selectable Live activity rail beside the inspector; v0.10.0 adds Live activity category filters and a cursor lat/lon readout using inverse orthographic projection; v0.11.0 adds an expanded globe focus mode with keyboard controls, a keyboard shortcut sheet, and target UTC timestamps in the picture subtitle; v0.12.0 adds a great-circle measurement tool with distance, nautical miles and initial bearing; v0.13.0 adds ideal-customer-profile cards grounded in shipped surfaces and a contract growth workbench computing time to parallel contracts and period/compound growth rates from labelled scenarios; v0.14.0 adds buying triggers, question→evidence evaluation checklists, parallel-contract playbooks and explicit exclusions to every profile, and derives contract-start growth by month, quarter or year from the same contract spans; v0.15.0 adds buyer-signal fit ranking with best-fit cards, and 30/60/90/180/365-day parallel-adoption milestone shares; v0.16.0 adds deterministic buyer evaluation briefs (copy/download markdown) and a seven-row procurement and deployment checklist; v0.17.0 adds a dynamic, signal-tailored evaluation runbook with copyable commands and per-step Done-when criteria; v0.18.0 adds a signal-level evidence pack and a prepared buyer handoff draft; v0.19.0 adds a trust and data-boundary panel with a three-node data flow and nine explicit boundary facts; v0.20.0 adds a six-bucket time-to-parallel distribution and first-contract-start cohorts to the growth workbench; v0.21.0 adds contract-start composition (new, parallel expansion, re-engaged); v0.22.0 adds the additive start-growth bridge; v0.23.0 adds per-cohort adoption milestone heatmap rows.

---

## License

AGPL-3.0. See [LICENSE](LICENSE).

```
Apex ISR — Intelligence, Surveillance, Reconnaissance
Copyright (C) 2024 Ahmed Hassan

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published
by the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
```