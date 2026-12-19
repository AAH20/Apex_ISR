# Apex ISR Benchmarks

Generated: 2026-12-19T10:04:50Z · version 0.5.0

## Environment

- Python 3.12.10 on macOS-27.0.1-arm64-arm-64bit
- numpy 2.5.3 · sgp4 2.27

## Results

| Benchmark | Kind | Operations / requests | Median time | Throughput / latency |
|---|---|---|---|---|
| `tle_parse` | throughput | 2,000 | 22.3 ms | 89,881 ops/s |
| `sgp4_propagate_near` | throughput | 20,000 | 16.9 ms | 1,184,130 ops/s |
| `sgp4_propagate_deep` | throughput | 10,000 | 9.6 ms | 1,039,762 ops/s |
| `conjunction_from_states` | throughput | 1,000 | 20.7 ms | 48,343 ops/s |
| `screen_8sat_24h` | throughput | 3 | 25.8 ms | 116 ops/s |
| `threat_assess` | throughput | 2,000 | 16.5 ms | 121,135 ops/s |
| `resolve_entities_100` | throughput | 50 | 272.1 ms | 184 ops/s |
| `track_process_detection` | throughput | 5,000 | 6.9 ms | 719,791 ops/s |
| `api_health` | latency | 200 | 1.02 ms p50 | p50 1.02 ms · p95 1.35 ms |
| `api_propagate` | latency | 50 | 1.04 ms p50 | p50 1.04 ms · p95 1.15 ms |

## Method

- Each throughput benchmark runs five repetitions (three for expensive cases) and reports the median.
- Latency is measured in-process over the FastAPI `TestClient` (no network stack) at the stated request count.
- `screen_8sat_24h` screens 8 catalogs of 8 satellites over 24 h at 10-minute steps (1,160 propagation samples/run).

Reproduce with `python benchmarks/bench.py --markdown BENCHMARKS.md`.
