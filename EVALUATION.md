# Apex ISR — Evaluation Report

Generated: 2026-12-23T12:30:16Z · version 0.22.0 · parameters `evaluation/params.json`

**Overall score: 1.000 / 1.000 — grade A**

| Dimension | Weight | Score | Weighted | Evidence |
|---|---|---|---|---|
| tests | 0.15 | 1.000 | 0.150 | 866 passed, exit 0; target ≥ 550 |
| coverage | 0.10 | 1.000 | 0.100 | 92.21% line coverage; target ≥ 90% |
| lint | 0.05 | 1.000 | 0.050 | 0 ruff errors; target ≤ 0 |
| accuracy | 0.20 | 1.000 | 0.200 | max |Δr| = 5.00e-09 km, max |Δv| = 5.00e-10 km/s over 48 states |
| standards | 0.15 | 1.000 | 0.150 | 14/14 CDM/CoT structural checks |
| api_contract | 0.15 | 1.000 | 0.150 | 12/12 API/MCP checks |
| performance | 0.10 | 1.000 | 0.100 | 9/9 benchmark thresholds met |
| evolution | 0.10 | 1.000 | 0.100 | fitness -0.40 → 0.72 (+1.12) over 16 generations |

## Notes

- Test/coverage/lint probes run the repository's own commands with a cleaned `PYTHONPATH`.
- Accuracy uses the checked-in Vallado vector subset (see `tests/test_vallado.py`); the full
  588-state run via `scripts/validate_vallado.py` gives the same ~1e-7 km maximum error.
- Performance thresholds are deliberately conservative so that slower CI hosts pass; the
  measured numbers come from `benchmarks/bench.py`.
- The evolution dimension runs a 16-generation genetic search over `TrackConfig` on the
  deterministic crossing-target scenario in `evaluation/evolve.py`.

## Evolution best genome

```json
{
  "gating_threshold": 13.932938,
  "m_of_n": 4,
  "max_misses": 2,
  "min_quality_score": 0.027606,
  "quality_decay": 0.932671
}
```
