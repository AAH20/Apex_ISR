# Apex ISR Benchmarks

Generated: 2026-12-18T17:15:57Z · version 0.3.0

## Environment

- Python 3.12.10 on macOS-27.0.1-arm64-arm-64bit
- numpy 2.5.3 · sgp4 2.27

## Results

| Benchmark | Kind | Operations / requests | Median time | Throughput / latency |
|---|---|---|---|---|
| `tle_parse` | throughput | 2,000 | 35.5 ms | 56,265 ops/s |
| `sgp4_propagate_near` | throughput | 20,000 | 17.5 ms | 1,145,555 ops/s |
| `sgp4_propagate_deep` | throughput | 10,000 | 10.2 ms | 979,212 ops/s |
| `conjunction_from_states` | throughput | 1,000 | 22.6 ms | 44,332 ops/s |
| `screen_8sat_24h` | throughput | 3 | 32.6 ms | 92 ops/s |
| `threat_assess` | throughput | 2,000 | 31.4 ms | 63,788 ops/s |
| `resolve_entities_100` | throughput | 50 | 341.0 ms | 147 ops/s |
| `track_process_detection` | throughput | 5,000 | 59.6 ms | 83,867 ops/s |
| `api_health` | latency | 200 | 1.26 ms p50 | p50 1.26 ms · p95 3.50 ms |
| `api_propagate` | latency | 50 | 1.20 ms p50 | p50 1.20 ms · p95 2.37 ms |

## Method

- Each throughput benchmark runs five repetitions (three for expensive cases) and reports the median.
- Latency is measured in-process over the FastAPI `TestClient` (no network stack) at the stated request count.
- `screen_8sat_24h` screens 8 catalogs of 8 satellites over 24 h at 10-minute steps (1,160 propagation samples/run).

Reproduce with `python benchmarks/bench.py --markdown BENCHMARKS.md`.
