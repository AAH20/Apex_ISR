# Apex ISR Benchmarks

Generated: 2026-12-19T07:39:17Z · version 0.3.1

## Environment

- Python 3.12.10 on macOS-27.0.1-arm64-arm-64bit
- numpy 2.5.3 · sgp4 2.27

## Results

| Benchmark | Kind | Operations / requests | Median time | Throughput / latency |
|---|---|---|---|---|
| `tle_parse` | throughput | 2,000 | 22.3 ms | 89,705 ops/s |
| `sgp4_propagate_near` | throughput | 20,000 | 15.8 ms | 1,262,430 ops/s |
| `sgp4_propagate_deep` | throughput | 10,000 | 9.4 ms | 1,059,186 ops/s |
| `conjunction_from_states` | throughput | 1,000 | 20.5 ms | 48,766 ops/s |
| `screen_8sat_24h` | throughput | 3 | 27.4 ms | 109 ops/s |
| `threat_assess` | throughput | 2,000 | 16.4 ms | 122,262 ops/s |
| `resolve_entities_100` | throughput | 50 | 262.6 ms | 190 ops/s |
| `track_process_detection` | throughput | 5,000 | 7.3 ms | 687,797 ops/s |
| `api_health` | latency | 200 | 0.92 ms p50 | p50 0.92 ms · p95 1.05 ms |
| `api_propagate` | latency | 50 | 0.99 ms p50 | p50 0.99 ms · p95 1.26 ms |

## Method

- Each throughput benchmark runs five repetitions (three for expensive cases) and reports the median.
- Latency is measured in-process over the FastAPI `TestClient` (no network stack) at the stated request count.
- `screen_8sat_24h` screens 8 catalogs of 8 satellites over 24 h at 10-minute steps (1,160 propagation samples/run).

Reproduce with `python benchmarks/bench.py --markdown BENCHMARKS.md`.
