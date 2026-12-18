"""Evolutionary tuning of TrackManager parameters on a deterministic scenario.

A compact real-coded genetic algorithm searches five ``TrackConfig``
parameters (association gate, M-of-N confirmation, miss tolerance, minimum
quality score and quality decay). Fitness is measured on a fixed simulated
scenario: four targets cross near a common point while detections carry
Gaussian noise and 10% dropouts.

Fitness = correct confirmed targets / N
          - 0.25 * false confirmed tracks / N
          - 0.15 * track fragmentation

where a confirmed track counts as "correct" when at least 70% of its
detections came from one target and no other track has claimed that target.

Usage::

    python evaluation/evolve.py [--json evaluation/evolution_report.json]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fusion.track import TrackConfig, TrackManager, TrackStatus

# ─── Scenario definition ────────────────────────────────────────────────────

TARGETS: tuple[tuple[tuple[float, float], tuple[float, float]], ...] = (
    ((-90.0, 4.0), (6.0, 0.0)),
    ((90.0, -4.0), (-6.0, 0.0)),
    ((4.0, -90.0), (0.0, 6.0)),
    ((-4.0, 90.0), (0.0, -6.0)),
)
STEPS = 30
NOISE_SIGMA_M = 3.0
DROPOUT_PROBABILITY = 0.10
SCENARIO_SEED = 17

# ─── Evolution parameters (overridable via params.json "evolution") ─────────

DEFAULT_EVOLUTION_PARAMS: dict[str, Any] = {
    "generations": 16,
    "population": 24,
    "elite": 4,
    "mutation_probability": 0.35,
    "mutation_sigma": 0.18,
    "crossover_probability": 0.7,
    "tournament_size": 3,
    "seed": 42,
}

BOUNDS: dict[str, tuple[float, float]] = {
    "gating_threshold": (5.0, 200.0),
    "m_of_n": (1, 6),
    "max_misses": (1, 8),
    "min_quality_score": (0.0, 0.9),
    "quality_decay": (0.7, 1.0),
}

INTEGER_GENES = {"m_of_n", "max_misses"}

_DEFAULTS = TrackConfig()
BASELINE_GENOME: dict[str, Any] = {
    "gating_threshold": float(_DEFAULTS.gating_threshold),
    "m_of_n": int(_DEFAULTS.m_of_n),
    "max_misses": int(_DEFAULTS.max_misses),
    "min_quality_score": float(_DEFAULTS.min_quality_score),
    "quality_decay": float(_DEFAULTS.quality_decay),
}


# ─── Evaluation ─────────────────────────────────────────────────────────────


def _clamp(genome: dict[str, Any]) -> dict[str, Any]:
    clamped: dict[str, Any] = {}
    for gene, (low, high) in BOUNDS.items():
        value = float(genome[gene])
        value = min(high, max(low, value))
        if gene in INTEGER_GENES:
            clamped[gene] = round(value)
        else:
            clamped[gene] = round(value, 6)
    return clamped


def evaluate(genome: dict[str, Any], seed: int = SCENARIO_SEED) -> dict[str, Any]:
    """Simulate the crossing-target scenario and return fitness and metrics."""
    genome = _clamp(genome)
    config = TrackConfig(
        gating_threshold=genome["gating_threshold"],
        m_of_n=genome["m_of_n"],
        max_misses=genome["max_misses"],
        min_quality_score=genome["min_quality_score"],
        quality_decay=genome["quality_decay"],
    )
    manager = TrackManager(config)
    rng = np.random.default_rng(seed)

    sources: dict[str, Counter] = defaultdict(Counter)
    last_track: dict[int, str] = {}

    for step in range(STEPS):
        t = float(step)
        for index, ((x0, y0), (vx, vy)) in enumerate(TARGETS):
            x = x0 + vx * t
            y = y0 + vy * t
            if rng.random() >= DROPOUT_PROBABILITY:
                measurement = (
                    float(x + rng.normal(0.0, NOISE_SIGMA_M)),
                    float(y + rng.normal(0.0, NOISE_SIGMA_M)),
                )
                track, _is_new = manager.process_detection(measurement, (vx, vy), t)
                sources[track.track_id][index] += 1
                last_track[index] = track.track_id
            else:
                track_id = last_track.get(index)
                if track_id is not None:
                    track = manager.get_track(track_id)
                    if track is not None and track.status != TrackStatus.DELETED:
                        manager.update_track(track_id, None, None, t)

    all_tracks = manager.get_all_tracks()
    confirmed = manager.get_confirmed_tracks()

    def purity(track_id: str) -> tuple[float, int, int]:
        counts = sources.get(track_id, Counter())
        total = sum(counts.values())
        if not total:
            return 0.0, -1, 0
        dominant, hits = counts.most_common(1)[0]
        return hits / total, dominant, hits

    ranked = sorted(confirmed, key=lambda track: purity(track.track_id)[0], reverse=True)
    correct = 0
    claimed: set[int] = set()
    for track in ranked:
        purity_value, dominant, _hits = purity(track.track_id)
        if purity_value >= 0.7 and dominant >= 0 and dominant not in claimed:
            claimed.add(dominant)
            correct += 1

    false_tracks = len(confirmed) - correct
    total_tracks = len(all_tracks)
    fragmentation = (total_tracks - correct) / total_tracks if total_tracks else 1.0
    fitness = (
        correct / len(TARGETS)
        - 0.25 * (false_tracks / len(TARGETS))
        - 0.15 * fragmentation
    )

    return {
        "fitness": round(float(fitness), 6),
        "metrics": {
            "correct_targets": correct,
            "false_confirmed": false_tracks,
            "confirmed_tracks": len(confirmed),
            "total_tracks": total_tracks,
            "fragmentation": round(float(fragmentation), 4),
        },
        "genome": genome,
    }


# ─── Genetic algorithm ──────────────────────────────────────────────────────


def _random_genome(rng: random.Random) -> dict[str, Any]:
    return _clamp(
        {gene: rng.uniform(low, high) for gene, (low, high) in BOUNDS.items()}
    )


def _crossover(
    a: dict[str, Any], b: dict[str, Any], rng: random.Random, probability: float
) -> dict[str, Any]:
    if rng.random() >= probability:
        return dict(a)
    return {gene: (a[gene] if rng.random() < 0.5 else b[gene]) for gene in BOUNDS}


def _mutate(
    genome: dict[str, Any],
    rng: random.Random,
    probability: float,
    sigma: float,
) -> dict[str, Any]:
    mutated = dict(genome)
    for gene, (low, high) in BOUNDS.items():
        if rng.random() < probability:
            mutated[gene] = float(mutated[gene]) + rng.gauss(0.0, sigma) * (high - low)
    return _clamp(mutated)


def _tournament(
    scored: list[tuple[float, dict[str, Any]]],
    rng: random.Random,
    size: int,
) -> dict[str, Any]:
    contenders = [rng.choice(scored) for _ in range(max(1, size))]
    return max(contenders, key=lambda item: item[0])[1]


def run_evolution(params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the genetic search and return a JSON-serialisable report."""
    options = dict(DEFAULT_EVOLUTION_PARAMS)
    if params:
        options.update({key: params[key] for key in DEFAULT_EVOLUTION_PARAMS if key in params})
    generations = int(options["generations"])
    population_size = int(options["population"])
    elite = max(1, min(int(options["elite"]), population_size))
    rng = random.Random(int(options["seed"]))

    baseline = evaluate(BASELINE_GENOME)

    population: list[dict[str, Any]] = [dict(BASELINE_GENOME)]
    while len(population) < population_size:
        population.append(_random_genome(rng))

    history: list[dict[str, Any]] = []
    best_result: dict[str, Any] | None = None

    for generation in range(generations):
        evaluated = [evaluate(genome) for genome in population]
        evaluated.sort(key=lambda item: item["fitness"], reverse=True)
        generation_best = evaluated[0]
        mean_fitness = sum(item["fitness"] for item in evaluated) / len(evaluated)

        if best_result is None or generation_best["fitness"] > best_result["fitness"]:
            best_result = generation_best

        history.append(
            {
                "generation": generation,
                "best_fitness": generation_best["fitness"],
                "mean_fitness": round(float(mean_fitness), 6),
                "worst_fitness": evaluated[-1]["fitness"],
                "best_genome": generation_best["genome"],
            }
        )

        if generation == generations - 1:
            break

        scored = [(item["fitness"], item["genome"]) for item in evaluated]
        next_population = [dict(item["genome"]) for item in evaluated[:elite]]
        while len(next_population) < population_size:
            parent_a = _tournament(scored, rng, int(options["tournament_size"]))
            parent_b = _tournament(scored, rng, int(options["tournament_size"]))
            child = _crossover(
                parent_a, parent_b, rng, float(options["crossover_probability"])
            )
            child = _mutate(
                child,
                rng,
                float(options["mutation_probability"]),
                float(options["mutation_sigma"]),
            )
            if child == parent_a:  # keep the search moving on convergence
                child = _random_genome(rng)
            next_population.append(child)
        population = next_population

    assert best_result is not None
    improvement = round(best_result["fitness"] - baseline["fitness"], 6)
    return {
        "objective": "fitness = correct/N - 0.25*false/N - 0.15*fragmentation",
        "parameters": options,
        "scenario": {
            "targets": len(TARGETS),
            "steps": STEPS,
            "noise_sigma_m": NOISE_SIGMA_M,
            "dropout_probability": DROPOUT_PROBABILITY,
            "seed": SCENARIO_SEED,
        },
        "baseline": baseline,
        "best": best_result,
        "improvement": improvement,
        "generations": history,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evolutionary TrackConfig tuning")
    parser.add_argument("--json", type=Path, default=None, help="Write JSON report")
    parser.add_argument("--params", type=Path, default=None, help="Read evolution params from params.json")
    args = parser.parse_args()

    params = None
    if args.params is not None:
        data = json.loads(args.params.read_text(encoding="utf-8"))
        params = data.get("evolution", data)

    report = run_evolution(params)
    text = json.dumps(report, indent=2)
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
