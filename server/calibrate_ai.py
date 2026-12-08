"""Calibrate AI difficulty ratings with batch auto battles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .auto_battle import parse_players, run_batch
from .rating import rate_stats_report
from .stats import analyze_records, collect_record_paths


EXPECTED_ORDER = ["easy", "medium", "hard", "expert"]


def run_calibration(
    games: int,
    rounds: int,
    players: str,
    output_dir: str,
    seed: int | None,
    max_actions: int,
    max_round_actions: int,
) -> Dict[str, Any]:
    out = Path(output_dir)
    records_dir = out / "records"
    out.mkdir(parents=True, exist_ok=True)
    records_dir.mkdir(parents=True, exist_ok=True)

    difficulties = parse_players(players)
    battle_report = run_batch(
        games=games,
        difficulties=difficulties,
        record_dir=str(records_dir),
        seed=seed,
        rounds=rounds,
        until_game_over=False,
        max_actions=max_actions,
        max_round_actions=max_round_actions,
    )
    _write_json(out / "summary.json", battle_report)

    record_paths = collect_record_paths([str(records_dir)])
    stats_report = analyze_records(record_paths)
    _write_json(out / "stats.json", stats_report)

    rating_report = rate_stats_report(stats_report)
    _write_json(out / "rating.json", rating_report)

    calibration = build_calibration_report(battle_report, stats_report, rating_report)
    _write_json(out / "calibration.json", calibration)
    return calibration


def build_calibration_report(
    battle_report: Dict[str, Any],
    stats_report: Dict[str, Any],
    rating_report: Dict[str, Any],
) -> Dict[str, Any]:
    ratings = {
        entry["player_key"]: entry
        for entry in rating_report.get("by_ai_difficulty", [])
    }
    observed_order = sorted(ratings.keys(), key=lambda key: ratings[key]["rating"])
    expected_present = [name for name in EXPECTED_ORDER if name in ratings]
    expected_order_met = observed_order == expected_present if expected_present else False

    pairwise = []
    for weaker, stronger in zip(EXPECTED_ORDER, EXPECTED_ORDER[1:]):
        if weaker not in ratings or stronger not in ratings:
            continue
        pairwise.append({
            "weaker": weaker,
            "stronger": stronger,
            "weaker_rating": ratings[weaker]["rating"],
            "stronger_rating": ratings[stronger]["rating"],
            "rating_gap": ratings[stronger]["rating"] - ratings[weaker]["rating"],
            "ordered": ratings[stronger]["rating"] > ratings[weaker]["rating"],
        })

    return {
        "config": battle_report.get("config", {}),
        "records": stats_report.get("records", 0),
        "completed_records": stats_report.get("completed_records", 0),
        "expected_order": expected_present,
        "observed_order": observed_order,
        "expected_order_met": expected_order_met,
        "pairwise": pairwise,
        "ratings_by_difficulty": [
            ratings[key]
            for key in sorted(ratings.keys(), key=lambda item: ratings[item]["rating"], reverse=True)
        ],
        "battle_summary": battle_report.get("summary", {}),
        "notes": _calibration_notes(expected_order_met, pairwise),
    }


def _calibration_notes(expected_order_met: bool, pairwise: List[Dict[str, Any]]) -> List[str]:
    notes = []
    if expected_order_met:
        notes.append("Rating order matches expected AI difficulty order.")
    else:
        notes.append("Rating order does not fully match expected AI difficulty order; inspect pairwise gaps.")

    weak_gaps = [item for item in pairwise if item["ordered"] and item["rating_gap"] < 25]
    if weak_gaps:
        names = [f"{item['weaker']}->{item['stronger']}" for item in weak_gaps]
        notes.append("Some ordered gaps are small and may need more games or weight tuning: " + ", ".join(names))

    failures = [item for item in pairwise if not item["ordered"]]
    if failures:
        names = [f"{item['weaker']}->{item['stronger']}" for item in failures]
        notes.append("Unexpected pairwise ordering found: " + ", ".join(names))

    return notes


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AI calibration experiment")
    parser.add_argument("--games", type=int, default=30, help="Number of auto-battle games")
    parser.add_argument("--rounds", type=int, default=5, help="Rounds per game")
    parser.add_argument("--players", default="easy,medium,hard,expert", help="Comma-separated AI difficulties")
    parser.add_argument("--output-dir", default="records/calibration", help="Directory for reports and records")
    parser.add_argument("--seed", type=int, default=1, help="Random seed")
    parser.add_argument("--max-actions", type=int, default=5000, help="Maximum actions per game")
    parser.add_argument("--max-round-actions", type=int, default=120, help="Maximum actions before forced CABO")
    args = parser.parse_args()

    report = run_calibration(
        games=args.games,
        rounds=args.rounds,
        players=args.players,
        output_dir=args.output_dir,
        seed=args.seed,
        max_actions=args.max_actions,
        max_round_actions=args.max_round_actions,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
