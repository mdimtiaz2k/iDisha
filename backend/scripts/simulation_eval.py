#!/usr/bin/env python
"""
Simulation Evaluation Script — A15 (iDisha Research AIM3)

Generates 500 synthetic student profiles spanning the SES × stream × location
space, runs them through the Career Ranker and Rules Engine, then computes:
  - nDCG@3 (Normalised Discounted Cumulative Gain at rank 3)
  - ECE   (Expected Calibration Error of confidence_band)
  - Fairness gap (mean score difference across SES and gender groups)

Usage:
    cd backend
    python scripts/simulation_eval.py [--n 500] [--out results/sim_eval.json]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

# ─── Config ──────────────────────────────────────────────────────────────────
RANDOM_SEED = 42
N_PROFILES = 500
TOP_K = 3

STREAMS = ["science_pcm", "science_pcb", "commerce", "arts", "undecided"]
SES_LEVELS = ["very_low", "low", "medium", "high"]
LOCATION_TYPES = ["rural", "semi_urban", "urban", "metro"]
GENDERS = ["male", "female", "other"]
BOARDS = ["CBSE", "ICSE", "State", "OTHER"]
GRADES = ["9", "10", "11", "12"]

# Ground-truth relevance mapping: stream → likely relevant clusters (score 2=highly relevant, 1=relevant, 0=not)
STREAM_RELEVANCE: dict[str, dict[str, int]] = {
    "science_pcm": {
        "Computer Science · Systems": 2,
        "Electrical / Energy Engineering": 2,
        "Mechatronics & Embedded Systems": 2,
        "Commerce & Finance": 0,
        "Medical · NEET pathway": 0,
        "Biomedical & Life Sciences": 0,
        "Design & Creative Arts": 1,
        "Agriculture & Environment": 0,
        "Law & Governance": 0,
        "Teaching & Education": 1,
        "Media & Communication": 1,
        "Public Policy · Energy & Infra": 1,
    },
    "science_pcb": {
        "Medical · NEET pathway": 2,
        "Biomedical & Life Sciences": 2,
        "Agriculture & Environment": 2,
        "Computer Science · Systems": 1,
        "Design & Creative Arts": 1,
        "Commerce & Finance": 0,
        "Electrical / Energy Engineering": 0,
        "Mechatronics & Embedded Systems": 0,
        "Law & Governance": 1,
        "Teaching & Education": 1,
        "Media & Communication": 1,
        "Public Policy · Energy & Infra": 1,
    },
    "commerce": {
        "Commerce & Finance": 2,
        "Law & Governance": 2,
        "Public Policy · Energy & Infra": 1,
        "Media & Communication": 1,
        "Teaching & Education": 1,
        "Computer Science · Systems": 1,
        "Design & Creative Arts": 1,
        "Electrical / Energy Engineering": 0,
        "Mechatronics & Embedded Systems": 0,
        "Medical · NEET pathway": 0,
        "Biomedical & Life Sciences": 0,
        "Agriculture & Environment": 0,
    },
    "arts": {
        "Media & Communication": 2,
        "Law & Governance": 2,
        "Public Policy · Energy & Infra": 2,
        "Teaching & Education": 2,
        "Design & Creative Arts": 2,
        "Commerce & Finance": 1,
        "Computer Science · Systems": 1,
        "Electrical / Energy Engineering": 0,
        "Mechatronics & Embedded Systems": 0,
        "Medical · NEET pathway": 0,
        "Biomedical & Life Sciences": 0,
        "Agriculture & Environment": 1,
    },
    "undecided": {
        k: 1 for k in [
            "Computer Science · Systems", "Commerce & Finance", "Media & Communication",
            "Teaching & Education", "Design & Creative Arts", "Law & Governance",
            "Public Policy · Energy & Infra", "Agriculture & Environment",
            "Electrical / Energy Engineering", "Mechatronics & Embedded Systems",
            "Medical · NEET pathway", "Biomedical & Life Sciences",
        ]
    },
}


def _generate_profile(seed_offset: int) -> dict:
    rng = random.Random(RANDOM_SEED + seed_offset)
    stream = rng.choice(STREAMS)
    ses = rng.choice(SES_LEVELS)
    location = rng.choice(LOCATION_TYPES)
    gender = rng.choice(GENDERS)
    board = rng.choice(BOARDS)
    grade = rng.choice(GRADES)

    math_base = {"very_low": 45, "low": 55, "medium": 65, "high": 78}[ses]
    bio_base = {"very_low": 42, "low": 52, "medium": 63, "high": 75}[ses]

    profile = {
        "stream": stream,
        "ses_level": ses,
        "location_type": location,
        "gender": gender,
        "board": board,
        "class_grade": grade,
        "academic_scores": {
            "math": min(100, math_base + rng.gauss(0, 10)),
            "science": min(100, math_base + rng.gauss(0, 8)),
            "biology": min(100, bio_base + rng.gauss(0, 9)),
            "english": min(100, 60 + rng.gauss(0, 12)),
        },
        "interests": rng.sample(
            ["coding", "biology", "art", "business", "teaching", "law", "farming", "writing"],
            k=rng.randint(1, 3),
        ),
        "aspirations": rng.choice([
            "help people", "build technology", "create art", "run a business",
            "serve the country", "do research", "teach students", "protect the environment",
        ]),
        "riasec_scores": {
            "R": rng.uniform(0.2, 0.9),
            "I": rng.uniform(0.2, 0.9),
            "A": rng.uniform(0.2, 0.9),
            "S": rng.uniform(0.2, 0.9),
            "E": rng.uniform(0.2, 0.9),
            "C": rng.uniform(0.2, 0.9),
        },
    }
    return profile


# Singletons — instantiate once, reuse across all 500 profiles
_ranker = None
_engine = None


def _get_singletons():
    global _ranker, _engine
    if _ranker is None:
        from app.ml.career_ranker import CareerRanker
        from app.ontology.rules_engine import RulesEngine
        _ranker = CareerRanker()
        _engine = RulesEngine()
    return _ranker, _engine


def _run_pipeline(profile: dict) -> list[dict]:
    """Run Career Ranker + Rules Engine on a synthetic profile."""
    from app.ml.career_ranker import StudentProfileInput

    ranker, engine = _get_singletons()

    profile_input = StudentProfileInput(
        riasec_scores=profile.get("riasec_scores", {}),
        big5_scores={},
        academic_scores=profile.get("academic_scores", {}),
        stream=profile.get("stream"),
        ses_level=profile.get("ses_level"),
        location_type=profile.get("location_type"),
        interests=profile.get("interests", []),
        aspirations=profile.get("aspirations", ""),
    )

    results = ranker.rank(profile_input)
    ranked = []
    for r in results:
        rule_result = engine.fire_rules(r.cluster, profile)
        if rule_result.is_eligible:
            score = min(1.0, r.path_score + rule_result.score_modifier)
            ranked.append({
                "cluster": r.cluster,
                "path_score": float(score),
                "confidence_band": r.confidence_band,
                "rank": r.rank,
            })
    ranked.sort(key=lambda x: x["path_score"], reverse=True)
    return ranked


def _ndcg_at_k(ranked: list[dict], stream: str, k: int = 3) -> float:
    relevance_map = STREAM_RELEVANCE.get(stream, {})
    dcg = sum(
        relevance_map.get(ranked[i]["cluster"], 0) / math.log2(i + 2)
        for i in range(min(k, len(ranked)))
    )
    ideal = sorted(relevance_map.values(), reverse=True)[:k]
    idcg = sum(ideal[i] / math.log2(i + 2) for i in range(len(ideal)))
    return dcg / idcg if idcg > 0 else 0.0


BAND_EXPECTED_PROB = {"high": 0.85, "medium": 0.65, "watch": 0.45, "low": 0.25}


def _ece(all_ranked: list[list[dict]], bin_count: int = 5) -> float:
    bins: dict[int, list[float]] = {i: [] for i in range(bin_count)}
    for ranked in all_ranked:
        for rec in ranked[:TOP_K]:
            band = rec.get("confidence_band", "medium")
            expected_prob = BAND_EXPECTED_PROB.get(band, 0.5)
            bin_idx = min(int(expected_prob * bin_count), bin_count - 1)
            score = rec.get("path_score", 0.5)
            bins[bin_idx].append(abs(expected_prob - score))

    total = sum(len(v) for v in bins.values())
    ece = sum(
        (len(v) / total) * (sum(v) / len(v))
        for v in bins.values() if v
    ) if total > 0 else 0.0
    return round(ece, 4)


def main(n: int = N_PROFILES, out_path: str | None = None) -> dict:
    print(f"Generating {n} synthetic profiles…")
    profiles = [_generate_profile(i) for i in range(n)]

    print("Running Career Ranker + Rules Engine…")
    all_ranked: list[list[dict]] = []
    failed = 0
    for i, profile in enumerate(profiles):
        try:
            ranked = _run_pipeline(profile)
            all_ranked.append(ranked)
        except Exception as e:
            failed += 1
            all_ranked.append([])
        if (i + 1) % 50 == 0:
            print(f"  Processed {i + 1}/{n}…")

    print("Computing metrics…")
    ndcg_scores = [
        _ndcg_at_k(ranked, profiles[i]["stream"], TOP_K)
        for i, ranked in enumerate(all_ranked)
        if ranked
    ]
    mean_ndcg = round(sum(ndcg_scores) / len(ndcg_scores), 4) if ndcg_scores else 0.0

    ece_score = _ece(all_ranked)

    # Fairness gaps
    ses_scores: dict[str, list[float]] = {s: [] for s in SES_LEVELS}
    gender_scores: dict[str, list[float]] = {g: [] for g in GENDERS}
    for i, ranked in enumerate(all_ranked):
        if ranked:
            top_score = ranked[0]["path_score"]
            ses = profiles[i]["ses_level"]
            gender = profiles[i]["gender"]
            ses_scores[ses].append(top_score)
            gender_scores[gender].append(top_score)

    ses_means = {k: round(sum(v) / len(v) * 100, 1) for k, v in ses_scores.items() if v}
    gender_means = {k: round(sum(v) / len(v) * 100, 1) for k, v in gender_scores.items() if v}
    ses_gap = round(max(ses_means.values()) - min(ses_means.values()), 1) if len(ses_means) >= 2 else 0.0
    gender_gap = round(max(gender_means.values()) - min(gender_means.values()), 1) if len(gender_means) >= 2 else 0.0

    results = {
        "n_profiles": n,
        "n_failed": failed,
        "metrics": {
            "mean_ndcg_at_3": mean_ndcg,
            "ece": ece_score,
            "ses_score_gap_pct": ses_gap,
            "gender_score_gap_pct": gender_gap,
        },
        "fairness": {
            "ses_scores": ses_means,
            "gender_scores": gender_means,
        },
        "interpretation": {
            "ndcg": f"{'Good' if mean_ndcg >= 0.7 else 'Needs improvement'} (target >=0.70)",
            "ece": f"{'Well calibrated' if ece_score <= 0.10 else 'Calibration needs work'} (target <=0.10)",
            "ses_fairness": f"{'Acceptable' if ses_gap <= 8 else 'Gap exceeds 8pt - investigate'} ({ses_gap}pt)",
            "gender_fairness": f"{'Acceptable' if gender_gap <= 8 else 'Gap exceeds 8pt - investigate'} ({gender_gap}pt)",
        },
    }

    # Save before printing (so file always written even if print fails)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(results, indent=2, ensure_ascii=True))

    print("\n=== Simulation Evaluation Results ===")
    print(f"  nDCG@3:     {mean_ndcg:.4f}  {results['interpretation']['ndcg']}")
    print(f"  ECE:        {ece_score:.4f}  {results['interpretation']['ece']}")
    print(f"  SES gap:    {ses_gap}pt     {results['interpretation']['ses_fairness']}")
    print(f"  Gender gap: {gender_gap}pt     {results['interpretation']['gender_fairness']}")

    if out_path:
        print(f"\n  Results saved to {out_path}")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="iDisha Simulation Evaluation (A15)")
    parser.add_argument("--n", type=int, default=N_PROFILES, help="Number of synthetic profiles")
    parser.add_argument("--out", type=str, default=None, help="Output JSON file path")
    args = parser.parse_args()
    main(n=args.n, out_path=args.out)
