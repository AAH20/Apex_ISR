# Apex ISR Benchmarks

Generated: 2026-12-19T09:28:25Z · version 0.4.0

## Environment

- Python 3.12.10 on macOS-27.0.1-arm64-arm-64bit
- numpy 2.5.3 · sgp4 2.27

## Results

| Benchmark | Kind | Operations / requests | Median time | Throughput / latency |
|---|---|---|---|---|
| `tle_parse` | throughput | 2,000 | 24.1 ms | 83,029 ops/s |
| `sgp4_propagate_near` | throughput | 20,000 | 16.4 ms | 1,219,574 ops/s |
| `sgp4_propagate_deep` | throughput | 10,000 | 9.6 ms | 1,041,418 ops/s |
| `conjunction_from_states` | throughput | 1,000 | 20.3 ms | 49,243 ops/s |
| `screen_8sat_24h` | throughput | 3 | 24.9 ms | 120 ops/s |
| `threat_assess` | throughput | 2,000 | 16.5 ms | 121,290 ops/s |
| `resolve_entities_100` | throughput | 50 | 265.1 ms | 189 ops/s |
| `track_process_detection` | throughput | 5,000 | 6.9 ms | 721,241 ops/s |
| `api_health` | latency | 200 | 0.97 ms p50 | p50 0.97 ms · p95 1.07 ms |
| `api_propagate` | latency | 50 | 1.03 ms p50 | p50 1.03 ms · p95 1.13 ms |

## Method

- Each throughput benchmark runs five repetitions (three for expensive cases) and reports the median.
- Latency is measured in-process over the FastAPI `TestClient` (no network stack) at the stated request count.
- `screen_8sat_24h` screens 8 catalogs of 8 satellites over 24 h at 10-minute steps (1,160 propagation samples/run).

Reproduce with `python benchmarks/bench.py --markdown BENCHMARKS.md`.
