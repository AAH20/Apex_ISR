# Buyer fit, contract timing and growth

This document accompanies the **Who it's for** console view (`GET /` → Market → Who it's for)
and its six API endpoints:

- `GET /v1/buyers` returns the ideal-customer-profile registry, buyer signals, procurement checklist, trust and data-boundary facts, and growth measure definitions.
- `POST /v1/buyers/match` ranks the profiles against selected buyer signals.
- `POST /v1/buyers/brief` builds a deterministic markdown buyer evaluation brief for one profile, optionally with selected signals.
- `POST /v1/buyers/runbook` builds a signal-tailored evaluation runbook from shipped commands.
- `POST /v1/buyers/evidence` returns inspectable claims tied to shipped artifacts and verification commands.
- `POST /v1/growth/analyze` computes contract timing and growth metrics for caller-supplied spans and counts.

The registry is the single source of truth. The console fetches it; it does not keep a second copy of the profiles, formulas or counts. No customer names, contracts, revenue or adoption results are stored in this repository. The workbench loads an explicitly labelled **illustrative scenario** with generic `Customer A`–`Customer D` labels.

---

## Ideal customer profiles

Profiles are ordered with the primary wedge first. Every proof point names a shipped surface or measured property in this repository.

| Priority | Profile | Buyer | Job to be done | First value | Parallel-contract fit |
|---|---|---|---|---|---|
| Primary | **Allied space-domain awareness cells** (`ssa-cells`) | Allied SSA desks, conjunction-screening teams and orbital-safety analysts | Screen a catalogue, predict ground-station passes and produce a CCSDS-shaped conjunction message without a black-box platform | Load the bundled 16-object CelesTrak snapshot and run screening, pass prediction or a CDM in one session | Yes: reusable across concurrent screening missions |
| Primary | **ISR fusion and TAK integration teams** (`fusion-integrators`) | Defense primes, system integrators and mission-software teams | Embed fusion, cross-INT entity resolution, threat scoring and CoT output into an existing operations stack | Call the HTTP/MCP surface or import the Python modules in a local proof-of-concept | Yes: library/API/MCP/container reuse across programmes |
| Secondary | **Site, route and aviation risk teams** (`site-risk`) | Critical-infrastructure, port, aviation and logistics risk teams | Pull hazards, conflict zones and nearby air traffic around coordinates into an API-driven workflow | Query the live endpoints with site coordinates and read per-source status | Yes: same deployment can serve multiple sites/workstreams |
| Community | **OSINT research and university labs** (`research-labs`) | University labs, OSINT analysts and independent researchers | Teach, reproduce and extend orbital mechanics and ISR analysis with inspectable code and data | Clone the repository and run the test suite and offline console | No direct parallel-contract motion; distribution and credibility surface |

### Why these profiles can attract the buyer

| Attraction | What is actually shipped |
|---|---|
| Local control and reproducibility | Offline console with no external requests; bundled real CelesTrak snapshot; Docker image and Python package |
| Numerical credibility | SGP4/SDP4 propagator validated against the Vallado AIAA 2006-6753 reference set; documented units and frames |
| Standards-shaped output | CDM data, CCSDS-style text and CCSDS 508.0-style KVN; CoT v2.0 XML for TAK-family clients |
| Integration without rip-and-replace | The same service functions back the HTTP API, CLI, MCP stdio server and Python library |
| Low-friction evaluation | Public AGPL-3.0 source; container image; bundled data; deterministic test suite; live public feeds fetched server-side |
| Honest perimeter | `GET /v1/info` lists capabilities and the explicit not-implemented list (no persistent storage, authentication or multi-tenancy yet) |

Named buyer archetypes are potential customers, not existing customers. There are no logos, testimonials, revenue figures or contract counts in the registry or console.

Each profile also carries four buyer-motion fields, all rendered in the console card:

| Field | Purpose |
|---|---|
| `triggers` | Buying signals that open a conversation (2–3 per profile) |
| `evaluation` | Three question → shipped-evidence rows for a technical evaluator |
| `expansion_playbook` | How to land the first contract and open a second concurrent workstream; measured with the two growth metrics |
| `disqualifier` | What the product is not for (unclassified-only, no operational targeting or surveillance); shown as the card's **Not a fit** section |

### Buyer-signal fit ranking

`BUYER_SIGNALS` declares six buyer needs once, and each profile lists the signals it satisfies:

| Signal | Label | Profiles that satisfy it |
|---|---|---|
| `offline` | Offline or air-gapped analysis | SSA cells, fusion integrators, research labs |
| `standards` | Standards-shaped output | SSA cells, fusion integrators |
| `embed` | Embed in an existing stack | Fusion integrators, site risk, research labs |
| `live-feeds` | Live public feeds | Site risk |
| `multi-site` | Multiple sites or concurrent missions | SSA cells, site risk |
| `research` | Research and reproducibility | Research labs |

`POST /v1/buyers/match` accepts `{ "signals": [...] }`, rejects unknown ids with HTTP 422, and returns `best_profile_id` plus every profile ranked by matched-signal count, then priority and declared order. Coverage is `matched_count / selected_count`. The console renders the signals as toggle chips; selecting any signal reorders the cards with the best fit first, adds a **Best fit** badge and `N/M signals` badge, and updates the summary line. Clearing signals restores the declared ordering.

### Buyer evaluation brief

`POST /v1/buyers/brief` accepts `{ "profile_id": "ssa-cells", "signals": ["offline"] }` and returns `profile_id`, `profile_name`, `title`, `priority`, `selected_signals`, `matched_signals`, `matched_count`, `coverage` and a complete `markdown` brief. Unknown profile ids or signal ids return HTTP 422.

The brief is built from the same registries, not from a second copy of the content. Its sections are:

- priority, fit count and coverage from the selected signals (or `none selected (profile unranked)`);
- who, job, pain, buying triggers, question → evidence evaluation rows, shipped proof points, first value, entry path and expansion playbook;
- **Not a fit** exclusions;
- both growth-measure definitions, formulas and edge cases;
- the procurement and deployment checks below;
- an explicit illustrative-only / no customer-claim line.

Each profile card has a **Buyer brief** button; when signals are selected, a matching **Open best-fit brief** button also appears. The dialog labels the preview as **Markdown source**, keeps the full brief in a scrollable pane, and offers **Copy markdown** and **Download .md** (`apex-isr-buyer-brief-<profile>.md`, generated as a browser Blob with no upload).

### Suggested evaluation runbook

`POST /v1/buyers/runbook` accepts `{ "signals": [...] }` (validated against the same signal registry; unknown ids return HTTP 422) and returns `version`, `selected_signals`, `step_count` and ordered `steps`, each with `order`, `id`, `title`, `scope`, `focus_signals`, `detail`, `commands` and `done_when`.

The core sequence has seven steps: install, offline tests, start the API, inspect the buyer-fit registry, exercise the growth workbench, generate a buyer brief and decide against explicit exit criteria. Each selected buyer signal adds its matching step ahead of the workbench step, in signal-registry order:

| Signal | Added step | Shipped surface exercised |
|---|---|---|
| `offline` | Verify the offline console and bundled data | Console + bundled assets with networking disabled |
| `standards` | Inspect standards-shaped outputs | `apex-isr cot`, `POST /v1/conjunction` (CDM/KVN) |
| `embed` | Exercise the integration surfaces | OpenAPI schema, `apex-isr mcp` |
| `live-feeds` | Query live public feeds and inspect source status | `/v1/live/hazards`, `/v1/live/aviation` |
| `multi-site` | Compare a second site or mission context | Coordinate-scoped `/v1/live/aviation` query |
| `research` | Inspect and reproduce numerical evidence | Focused tests, `scripts/validate_vallado.py` |

The console renders this as a **Suggested evaluation runbook** panel below the profiles. It loads the seven-step core sequence, updates when signals are selected or cleared, marks tailored steps with a **Selected: <signal>** badge and shows **Copy** buttons for every command. The brief includes the same runbook in its markdown and the panel states explicitly that it is not a support plan, SLA or production-readiness claim.

### Evidence behind selected signals

`POST /v1/buyers/evidence` accepts `{ "signals": [...] }` and returns a `version`, `selected_signals`, `item_count` and ordered `items`. With an empty selection it returns all nine registry items; with a selection it returns only items for those signals in buyer-signal registry order. Unknown signal ids return HTTP 422.

Each item has `id`, `signal_id`, `signal_label`, `claim`, `artifact`, `verify`, `commands` and `boundary`. The nine claims are:

| Signal | Claims | Example artifact |
|---|---|---|
| `offline` | Self-contained console; bundled catalog snapshot and world data | `src/apex_isr/static/` |
| `standards` | CoT v2.0 XML formatter; CDM/CCSDS-style text/KVN output | `src/isr/cot.py`, `/v1/conjunction` |
| `embed` | HTTP API, CLI, Python package and MCP server share one service layer | `src/apex_isr/{api,cli,mcp_server,service}.py` |
| `live-feeds` | Server-side public-feed aggregation with per-source status | `/v1/live/{hazards,events,aviation}` |
| `multi-site` | Stateless coordinate-scoped endpoints reusable for multiple sites | `/v1/live/aviation`, `/v1/passes` |
| `research` | Vallado cross-checked SGP4; deterministic evaluation scripts | `scripts/validate_vallado.py`, `evaluation/` |

The console renders these in an **Evidence behind your signals** panel beneath the runbook. It shows every item when no signals are selected, filters and re-labels the count when signals are selected, and resets when signals are cleared. Each card shows the claim, signal badge, artifact, verification path, explicit boundary and copyable commands. The markdown brief includes the same evidence section.

### Trust and data boundaries

`GET /v1/buyers` also returns `trust`: three data-flow nodes and nine facts, each with `summary` and `boundary`.

The flow is **Browser console → Local FastAPI service → Public sources (optional)**. The nine facts cover: browser network boundary (self-contained console, no CDN/analytics/telemetry); server egress (only live endpoints call external sources); authentication and tenancy (none built in; use your gateway); storage and retention (in-memory, request-scoped; logs may contain client IPs); credentials (no bundled keys; optional `UCDP_ACCESS_TOKEN`); runtime and supply chain (numpy, MIT sgp4, FastAPI/uvicorn; no SBOM or independent audit shipped); licence obligations (AGPL-3.0); data class and export control (unclassified public-source only; no export determination); and vulnerability disclosure (`aah@a2zsoc.com`; no bug bounty or SLA).

The console renders these in a **Trust & data boundaries** panel below procurement, with a three-node data-flow row and a two-column fact grid. The markdown brief includes the flow and every fact with its boundary. These statements are factual boundaries authored with the code, not certifications or legal advice.

### Buyer handoff

Below the procurement checklist, a **Continue the evaluation** panel prepares a `mailto:aah@a2zsoc.com` draft from the current state: best-fit profile (or the primary wedge if none is selected), selected signal labels, repository version and editable placeholders for deployment constraints and preferred next step. A second button copies the same summary as text. The panel states that nothing is transmitted until the user sends the email from their own client; the UI never calls a mail or CRM API.

### Procurement and deployment checklist

The same seven checks are returned by `GET /v1/buyers` under `procurement` and shown in a collapsible panel below the profile cards:

| Label | Fact |
|---|---|
| Licence | AGPL-3.0; public, inspectable source |
| Runtime | Python 3.10–3.12; numpy + sgp4; FastAPI for HTTP |
| Deployment | Docker image or `apex-isr serve`; self-contained console with optional live feeds |
| Data | Bundled CelesTrak snapshot plus server-side public feeds with per-source status |
| Interfaces | HTTP API/OpenAPI schema, Python library, CLI and MCP stdio server |
| Outputs | CDM and CCSDS-style text/KVN, CoT v2.0 XML, JSON and the self-contained console |
| Not included | Authentication, persistent storage, multi-tenancy, classified network access, operational tasking or surveillance |

---

## Measures

Definitions live in `src/apex_isr/growth/measures.py`; pure calculations live in `src/apex_isr/growth/metrics.py`.

### Time to parallel contracts (`time_to_parallel_contracts`)

**Definition.** Days from a customer's first contract start to the first start of another contract while an earlier contract is still active. A contract with no end date is active through the `as_of` date.

**Formula.** `parallel_at - first_started_at`. Report the median and nearest-rank p25/p75 over customers that reached parallel contracts; `share_reached = reached / all customers`. Adoption milestones report the share of all customers reaching parallel within 30, 60, 90, 180 and 365 days. The distribution uses the same denominator across `≤30 d`, `>30–90 d`, `>90–180 d`, `>180–365 d`, `>365 d` and `Not reached`. First-contract-start cohorts group customers by the month, quarter or year of their first contract; cohort share is `reached / cohort customers` and the cohort median uses reached customers only. Cohorts without customers are omitted; unreached customers stay in the cohort denominator.

**Edge cases.**

- Contract windows are half-open `[started_at, ended_at)`. A new contract starting exactly when the previous one ends is not parallel.
- Customers that never overlap remain in the `share_reached` denominator but are excluded from timing quantiles.
- No customers yields null summary fields, never zero or a fabricated value.
- All internal arithmetic uses `Decimal`. Timestamps must be naive UTC inside the metrics; the API accepts `Z` or offset suffixes and converts them to naive UTC.
- Reversed windows, timezone-aware inputs passed directly to the metrics and contracts starting after `as_of` raise `ContractViolation`. The API maps validation errors to HTTP 422.

### Growth rate (`growth_rate`)

**Definition.** Period-over-period growth of a non-negative count series such as contracts started per period, active contracts or customers, plus compound growth across the whole series. The workbench can derive contract starts per calendar month, quarter or year from the same contract spans, so a single contract ledger produces both measures. It also classifies each derived start as **new** (first contract), **parallel expansion** (strictly before the latest active end, the same overlap rule) or **re-engaged** (at or after that end), and reports the parallel share of starts.

**Formula.** `rate[t] = (count[t] - count[t-1]) / count[t-1]`; `compound = (last / first) ** (1 / (n - 1)) - 1`; `annualised = (1 + compound) ** periods_per_year - 1`.

**Edge cases.**

- A zero previous count makes that period's rate undefined (`null`), never 100% or infinity.
- Compound growth is undefined with fewer than two periods or a zero first count.
- Boolean, floating-point, negative and non-finite counts are rejected.
- Rates are reported per period. `periods_per_year` is optional and only affects the annualised field.
- Derived start series include every calendar period from the first contract start through the period containing `as_of`; quiet periods count as zero starts. The series is capped at 480 periods and raises a validation error beyond that.
- A serialized system field `period` (`month`, `quarter` or `year`) switches on derivation; omitted, `contract_growth` is `null`.

---

## Illustrative scenario

The console workbench and `tests/test_growth.py` use the same sample to demonstrate the mechanics. **These are generic synthetic inputs, not company results.** The sample uses an as-of date of `2026-12-31T00:00:00`, annual counts `6, 9, 14, 22`, and three of four customers reaching parallel contracts.

| Customer | Contracts | First start (UTC) | Parallel at (UTC) | Days to parallel |
|---|---:|---|---|---:|
| Customer A | 2 | 2025-10-01 00:00 | 2026-01-15 00:00 | 106.0 |
| Customer B | 2 | 2025-12-01 00:00 | 2026-02-01 00:00 | 62.0 |
| Customer C | 3 | 2026-03-01 00:00 | 2026-08-01 00:00 | 153.0 |
| Customer D | 1 | 2026-09-01 00:00 | – | – |

Resulting measures: **106.0 days** median time to parallel; **75.0%** reached parallel (3 of 4); p25 62.0 days; p75 153.0 days. The adoption milestones for all four customers (non-reaching customers remain in the denominator) are:

| Within | Customers | Share |
|---|---:|---:|
| 30 days | 0 | 0.0% |
| 60 days | 0 | 0.0% |
| 90 days | 1 | 25.0% |
| 180 days | 3 | 75.0% |
| 365 days | 3 | 75.0% |

Manual counts `6 → 9 → 14 → 22` give period rates of +50.0%, +55.6% and +57.1%, with a compound rate of **+54.2%** per period (annualised +54.2% for annual periods).

### Time-to-parallel distribution

The same four customers fall into bounded buckets (all values are percentages of the four-customer denominator):

| Bucket | Customers | Share |
|---|---:|---:|
| ≤30 d | 0 | 0.0% |
| >30–90 d | 1 | 25.0% |
| >90–180 d | 2 | 50.0% |
| >180–365 d | 0 | 0.0% |
| >365 d | 0 | 0.0% |
| Not reached | 1 | 25.0% |

The console shows this as horizontal bars, with **Not reached** visually distinct and retained in the denominator.

### First-contract-start cohorts

With `period: "year"` the illustrative spans form two annual cohorts:

| Cohort | Customers | Contracts | Reached | Median days |
|---|---:|---:|---:|---:|
| 2025 | 2 | 4 | 2 (100.0%) | 84.0 |
| 2026 | 2 | 4 | 1 (50.0%) | 153.0 |

With `period: "quarter"` they form three quarterly cohorts: `2025 Q4` (2 customers, 4 contracts, 100.0%, 84.0 days), `2026 Q1` (1, 3, 100.0%, 153.0 days) and `2026 Q3` (1, 1, 0.0%, no median). The `2026` annual cohort shows `1 (50.0%)` because Customer D has not yet reached a parallel contract and remains in that cohort's denominator.

### Contract-start composition

The same derived start series is classified against each customer's latest active end. For the annual illustrative series:

| Period | New | Parallel expansion | Re-engaged | Total | Parallel share |
|---|---:|---:|---:|---:|---:|
| 2025 | 2 | 0 | 0 | 2 | 0.0% |
| 2026 | 2 | 3 | 1 | 6 | 50.0% |
| **All periods** | **4** | **3** | **1** | **8** | **37.5%** |

Customer C's `C-2` starts exactly when `C-1` ends, so the half-open rule classifies it as **re-engaged**, not parallel; `C-3` starts while `C-2` is active and counts as parallel expansion. In the quarterly series, `2026 Q2` therefore shows one re-engaged start, `2026 Q3` shows one new and one parallel start, and the quiet `2026 Q4` shows zero starts with a null share. Composition counts always reconcile to the total start series.

### Cohort adoption milestones

Each start cohort also carries the same five cumulative day thresholds with the cohort as the denominator. In the annual illustrative series, the 2025 cohort is at `0.0%` at 30 and 60 days, `50.0%` at 90 days and `100.0%` at 180 and 365 days; the 2026 cohort is `0.0%` at 30, 60 and 90 days, then `50.0%` at 180 and 365 days because Customer D remains unreached. In the quarterly series, `2026 Q1` reaches `1/1 · 100.0%` by 180 days, while `2026 Q3` stays `0/1 · 0.0%` across all thresholds. Cells display `reached/customers · share`, and the console adds a sequential tint for scanability without relying on color alone.

### Start growth bridge

The bridge decomposes the change between the first and last period in the derived start series into additive components: `delta_starts = new_delta + parallel_delta + reengaged_delta`. For the annual illustrative series, `2025 → 2026` is `+4 starts = 0 new + 3 parallel + 1 re-engaged`, and the parallel share moves from `0.0%` to `50.0%` (`+50.0 pp`). For the quarterly series, `2025 Q4 → 2026 Q4` is `-2 starts = -2 new + 0 parallel + 0 re-engaged`; the final period has no starts, so `parallel_share_change` is null and the console shows `0.0% → –` without a point change. A series with fewer than two periods has a null bridge.

### Same spans, derived contract-start growth

Passing `"period": "year"` derives contract starts from the eight illustrative spans. The workbench shows this in the separate **Growth from contract starts** panel:

| Period | Contract starts | Growth |
|---|---:|---:|
| 2025 | 2 | first period |
| 2026 | 6 | +200.0% |

Compound and annualised growth are **+200.0%** for that two-year series. Switching the selector to `quarter` gives five periods (`2025 Q4` through `2026 Q4`): 2, 3, 1, 2, 0 starts. The quiet final quarter counts as zero starts and shows -100.0%; quiet periods are never dropped. This series is independent of the manual period-count inputs behind the four KPI tiles, and the UI labels both sources explicitly.

Editing any input changes the source badge to **Custom inputs · not company data**. Nothing is sent anywhere except this service's stateless `/v1/growth/analyze` endpoint, and nothing is persisted.

### API example

```bash
curl -s -X POST http://127.0.0.1:8000/v1/growth/analyze \
  -H 'Content-Type: application/json' \
  -d '{
    "as_of": "2026-12-31T00:00:00",
    "spans": [
      {"customer_id": "Customer A", "contract_id": "A-1", "started_at": "2025-10-01T00:00:00", "ended_at": "2026-04-01T00:00:00"},
      {"customer_id": "Customer A", "contract_id": "A-2", "started_at": "2026-01-15T00:00:00"}
    ],
    "counts": [6, 9, 14, 22],
    "periods_per_year": 1,
    "period": "year"
  }'
```

The response contains `parallel_contracts` (including the five `milestones` and six `distribution` buckets), `growth` (from the supplied `counts`) and, when `period` is set, `contract_growth` (from spans: `period`, `periods_per_year`, `points` with `period_start` and `contracts_started`, `counts`, `rates`, `latest_rate`, `compound_rate`, `annualised_rate`), `cohorts` (`period` plus `cohorts` rows with `period_start`, `customers`, `contracts`, `reached`, `share_reached`, `median_days` and `milestones` with `days`, `customers`, `share`) and `start_composition` (`period`, totals, `parallel_share`, `points` with `period_start`, `new_starts`, `parallel_starts`, `reengaged_starts`, `total_starts`, `parallel_share`, and `bridge` with `first_period_start`, `last_period_start`, `first_total_starts`, `last_total_starts`, `delta_starts`, `new_delta`, `parallel_delta`, `reengaged_delta`, `parallel_share_change`). Without `period`, `contract_growth`, `cohorts` and `start_composition` are null.

A profile match request looks like this:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/buyers/match \
  -H 'Content-Type: application/json' \
  -d '{"signals": ["offline", "standards"]}'
```

A buyer brief request looks like this:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/buyers/brief \
  -H 'Content-Type: application/json' \
  -d '{"profile_id": "ssa-cells", "signals": ["offline", "standards"]}'
```

A runbook request looks like this:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/buyers/runbook \
  -H 'Content-Type: application/json' \
  -d '{"signals": ["live-feeds"]}'
```

An evidence request looks like this:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/buyers/evidence \
  -H 'Content-Type: application/json' \
  -d '{"signals": ["standards"]}'
```

---

## How sales conversations should use this

1. Open **Who it's for** and start from the buyer's profile. Each card separates the job, the pain, the buying triggers, the inspectable proof and the first value so a technical evaluator can check claims in the repository. Expand **Evaluation checklist, expansion playbook & exclusions** for the question→evidence rows, the parallel-contract playbook and the not-a-fit boundary.
2. Use the **Contract growth workbench** only as a measurement model: load a buyer's real or anonymised portfolio into the JSON field, or leave the illustrative scenario visible and say so. It computes contract-timing and growth definitions transparently; it does not prove demand.
3. Treat **time to parallel contracts** as an expansion metric: how long after the first award a customer adds a second concurrent contract. Treat **growth rate** as a period-over-period adoption metric on a count series the customer or company supplies; the manual count series and the span-derived contract-start series are shown separately and labelled.
4. Pair the product surface with the delivery path: container image or `apex-isr serve`, API docs at `/docs`, MCP stdio server, and the offline console.

### Claim boundaries

| Can say | Do not say |
|---|---|
| Public AGPL-3.0 repository with 871 tests and a measured 92.22% coverage result at v0.23.0 | Any named customer, contract, revenue or adoption figure |
| Illustrative scenario shows how time-to-parallel-contracts and growth rates are computed | That the scenario is traction or forecast |
| Offline, self-contained console and server-side live-feed fetches | That the product is production multi-tenant, authenticated or persistent |
| Proof points map to shipped endpoints/modules in this repository | Standards compliance beyond what `GET /v1/info` and the README list |

### Strategic-investor sequencing notes

An intelligence-community strategic investor such as In-Q-Tel weights mission adoption and commercial pull, not open-source stars. Product fit is necessary but not sufficient. Before a strategic submission, close the gates that this repository does not close by itself:

- a commercial pilot or paid evaluation outside government;
- a US operating structure and export-control review where foreign ownership is present;
- a named government design partner or pilot;
- venture backing where the investor's model requires co-investment rather than leading.

Those are eligibility and sequencing gates, not missing UI features. This repository's contribution is a testable product surface, a specific category map (space-domain awareness / orbital safety; ISR fusion and TAK integration; site and route risk; research) and a transparent way to measure expansion via parallel contracts and period growth.

---

## Verification

```bash
cd ~/Downloads/Apex_ISR
env -u PYTHONPATH .venv/bin/python -m pytest tests/test_growth.py tests/test_landing.py -q
env -u PYTHONPATH .venv/bin/python -m pytest -q
env -u PYTHONPATH .venv/bin/ruff check src/apex_isr tests/test_growth.py tests/test_landing.py
```

Browser coverage is in `scripts/ui_smoke.mjs`: profile cards load with triggers, evaluation, playbook and exclusions; buyer signal chips rank and reorder profiles with **Best fit** badges and clear correctly; the evaluation runbook loads its seven-step core, adds tailored steps in signal order and resets when signals clear; the evidence pack shows all nine claims, filters to one or five claims by selected signals, exposes copyable verification commands and resets; the trust panel renders three data-flow nodes and nine boundary facts; the contact draft carries the best-fit profile, selected labels and version; the best-fit and per-card buyer brief dialogs render matched or unranked markdown with a Blob download; the procurement checklist expands all seven checks; the illustrative measures and adoption milestones compute; the six-bucket time-to-parallel distribution and annual/quarterly start-cohort rows render; the contract-start composition separates new, parallel and re-engaged starts and flags the boundary gap quarterly; the start growth bridge reconciles the annual +4 change and the quarterly -2 change to its components; cohort adoption milestones keep each cohort's customers as the denominator; span-derived contract-start growth works yearly and quarterly; a custom series recomputes; reset restores the scenario; and the view is included in the 320–1920 px overflow gate.
