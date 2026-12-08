"""Validate rating-based matchmaking with AI battles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .auto_battle import run_batch
from .matchmaking import expected_score, load_rating_or_inputs
from .models import AIDifficulty


def validate_matches(
    rating_report: Dict[str, Any],
    pairs: List[tuple[str, str]],
    games: int,
    rounds: int,
    output_dir: str,
    seed: int | None,
    max_actions: int,
    max_round_actions: int,
) -> Dict[str, Any]:
    ratings = {
        entry["player_key"]: entry
        for entry in rating_report.get("by_ai_difficulty", [])
    }
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    validations = []
    for index, (left, right) in enumerate(pairs, start=1):
        if left not in ratings or right not in ratings:
            raise ValueError(f"Unknown AI difficulty in pair: {left},{right}")
        pair_dir = out / f"{left}_vs_{right}"
        battle_report = run_batch(
            games=games,
            difficulties=[AIDifficulty(left), AIDifficulty(right)],
            record_dir=str(pair_dir / "records"),
            seed=None if seed is None else seed + index,
            rounds=rounds,
            until_game_over=False,
            max_actions=max_actions,
            max_round_actions=max_round_actions,
        )
        _write_json(pair_dir / "summary.json", battle_report)
        validations.append(_validation_entry(left, right, ratings, battle_report))

    report = {
        "schema_version": 1,
        "config": {
            "games": games,
            "rounds": rounds,
            "seed": seed,
            "max_actions": max_actions,
            "max_round_actions": max_round_actions,
            "pairs": [{"left": left, "right": right} for left, right in pairs],
        },
        "validations": validations,
    }
    _write_json(out / "validation.json", report)
    return report


def parse_pairs(raw: str) -> List[tuple[str, str]]:
    pairs = []
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        left, right = [item.strip() for item in part.split(",", 1)]
        pairs.append((left, right))
    if not pairs:
        raise ValueError("At least one pair is required")
    return pairs


def _validation_entry(
    left: str,
    right: str,
    ratings: Dict[str, Dict[str, Any]],
    battle_report: Dict[str, Any],
) -> Dict[str, Any]:
    left_rating = float(ratings[left]["rating"])
    right_rating = float(ratings[right]["rating"])
    predicted_left = expected_score(left_rating, right_rating)
    wins = battle_report.get("summary", {}).get("wins_by_difficulty", {})
    games = int(battle_report.get("summary", {}).get("games", 0))
    actual_left = wins.get(left, 0) / games if games else 0
    return {
        "left": left,
        "right": right,
        "left_rating": left_rating,
        "right_rating": right_rating,
        "predicted_left_win_rate": round(predicted_left, 4),
        "actual_left_win_rate": round(actual_left, 4),
        "absolute_error": round(abs(actual_left - predicted_left), 4),
        "wins_by_difficulty": wins,
        "average_score_by_difficulty": battle_report.get("summary", {}).get("average_score_by_difficulty", {}),
        "rating_gap": round(abs(left_rating - right_rating), 2),
    }


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate CABO matchmaking predictions")
    parser.add_argument("rating_input", nargs="+", help="Rating JSON, stats JSON, records, or record directories")
    parser.add_argument("--pairs", default="easy,medium;medium,hard;hard,expert",
                        help="Semicolon-separated AI pairs, e.g. easy,medium;hard,expert")
    parser.add_argument("--games", type=int, default=30)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output-dir", default="records/match_validation")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--max-actions", type=int, default=5000)
    parser.add_argument("--max-round-actions", type=int, default=120)
    args = parser.parse_args()

    rating_report = load_rating_or_inputs(args.rating_input)
    report = validate_matches(
        rating_report=rating_report,
        pairs=parse_pairs(args.pairs),
        games=args.games,
        rounds=args.rounds,
        output_dir=args.output_dir,
        seed=args.seed,
        max_actions=args.max_actions,
        max_round_actions=args.max_round_actions,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
