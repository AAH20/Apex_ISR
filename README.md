# Apex ISR — Intelligence, Surveillance, Reconnaissance

Open sensor-fusion and orbital-analysis toolkit: TLE parsing, SGP4/SDP4 propagation,
conjunction analysis, Kalman filtering, track management, cross-INT entity resolution
and threat assessment — usable as a Python library, an HTTP API, a CLI and an MCP server.

**524 tests** · **Python 3.10–3.12** · **numpy + FastAPI** · **AGPL-3.0**

---

## Table of Contents

- [What is implemented](#what-is-implemented)
- [What is not implemented yet](#what-is-not-implemented-yet)
- [Install](#install)
- [HTTP API](#http-api)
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
| `fusion` | `tle_parser.py` | Two-line and three-line TLE parsing, checksum validation, file loading |
| `fusion` | `conjunction.py` | Closest approach, 1D/2D collision probability, conjunction analysis, CDM generation and CCSDS-style formatting |
| `fusion` | `orbital_graph.py` | Orbital proximity graph, clustering and orbital similarity |
| `fusion` | `ekf.py` | Extended Kalman Filter, Bearing-Only EKF, Range-Bearing EKF |
| `fusion` | `adaptive_kalman.py` | Adaptive KF (online Q/R adaptation), Robust KF (Huber outlier rejection), Unscented KF |
| `fusion` | `track.py` | Track lifecycle (tentative → confirmed → deleted), M-of-N confirmation, quality scoring, gated association |
| `isr` | `collection.py` | Sensor registry, collection tasks and plans, priority management, tasking |
| `isr` | `cross_int.py` | Cross-INT correlation, entity disambiguation, identity resolution |
| `isr` | `entity_resolution.py` | Entity resolution across HUMINT, SIGINT, GEOINT, OSINT, MASINT and CYBINT with confidence scoring |
| `isr` | `dissemination.py` | Product generation, formatting, priority routing, coalition sharing and classification handling |
| `isr` | `threat.py` | Weighted threat scoring, intent inference, behavior patterns, alert generation |
| `apex_isr` | `api.py`, `cli.py`, `mcp_server.py`, `service.py`, `schemas.py` | FastAPI service, `apex-isr` CLI, MCP stdio server and shared service functions |

## What is not implemented yet

This is stated explicitly so nobody plans around capabilities that do not exist:

- Particle filter, IMM, JPDA / MHT / GNN data association
- STANAG 4607 and Cursor-on-Target (CoT) formatting
- Persistent storage, authentication, multi-tenancy and a graphical user interface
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

Runtime dependency is `numpy`. The `api` extra adds FastAPI and uvicorn; the `dev` extra
adds pytest, pytest-cov, httpx, ruff, mypy and flake8.

Both import styles work: `from fusion.sgp4 import ...` (after install or with `src/` on the
path) and `from src.fusion.sgp4 import ...` (from the repository root).

---

## HTTP API

```bash
apex-isr serve --host 127.0.0.1 --port 8000
# or
uvicorn apex_isr.api:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs at `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness probe |
| `GET` | `/v1/info` | Version, capabilities, explicit not-implemented list |
| `POST` | `/v1/tle/parse` | Parse a TLE pair into orbital elements |
| `POST` | `/v1/propagate` | SGP4/SDP4 propagation at requested times (minutes since epoch) |
| `POST` | `/v1/conjunction` | Conjunction analysis for two ECI state vectors (m, m/s); returns CDM dict and CCSDS-style text |
| `POST` | `/v1/screen` | Pairwise screening of a TLE catalog over a time window |
| `POST` | `/v1/threat/assess` | Threat score, intent, behavior pattern and alert for a track |
| `POST` | `/v1/entities/resolve` | Resolve multi-INT observations into entities with confidence |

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

---

## CLI

```bash
apex-isr info                                  # capability inventory as JSON
apex-isr parse catalog.tle                     # first TLE in the file
apex-isr propagate catalog.tle --minutes 0,10,20
apex-isr screen catalog.tle --window-minutes 1440 --step-minutes 10 --threshold-km 10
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

---

## Docker

```bash
docker compose up --build
curl http://127.0.0.1:8000/health
```

The image is multi-stage, installs only the `api` extra, runs as a non-root user (uid 10001),
and declares a `HEALTHCHECK` against `/health`. No external network calls are made by the
service.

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

## Test suite

**524 tests** collected across 12 active files (plus `tests/_unimplemented/`, which is
quarantined via `norecursedirs` and excluded from collection). Coverage is **92%** (line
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
| **Total** | **524** |

```bash
pytest --cov=src --cov-report=term-missing --cov-fail-under=90
ruff check src/apex_isr tests/test_service_api.py
```

CI runs on Python 3.10, 3.11 and 3.12: editable install with `.[api,dev]`, ruff on the service
layer, advisory flake8, and pytest with a 90% coverage floor.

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
