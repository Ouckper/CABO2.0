"""Initial explainable player rating model for CABO."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .stats import analyze_records, collect_record_paths


BASE_RATING = 500.0
MAX_RATING = 1000.0
MIN_RATING = 0.0
CONFIDENCE_GAMES = 20


def rate_stats_report(stats_report: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema_version": 1,
        "source": {
            "records": stats_report.get("records", 0),
            "completed_records": stats_report.get("completed_records", 0),
        },
        "players": [_rate_entry(entry) for entry in stats_report.get("players", [])],
        "by_ai_difficulty": [_rate_entry(entry) for entry in stats_report.get("by_ai_difficulty", [])],
    }


def load_stats_or_records(inputs: List[str]) -> Dict[str, Any]:
    if len(inputs) == 1:
        path = Path(inputs[0])
        if path.is_file() and path.name.endswith(".json") and not path.name.startswith("game_"):
            with path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if "players" in loaded and "by_ai_difficulty" in loaded:
                return loaded

    paths = collect_record_paths(inputs)
    return analyze_records(paths)


def _rate_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    components = _rating_components(entry)
    raw_rating = sum(components.values())
    confidence = _confidence(entry.get("games", 0))
    rating = raw_rating * confidence + BASE_RATING * (1.0 - confidence)
    rating = _clamp(rating, MIN_RATING, MAX_RATING)

    return {
        "player_key": entry.get("player_key", ""),
        "name": entry.get("name", ""),
        "ai_difficulty": entry.get("ai_difficulty"),
        "rating": round(rating, 2),
        "raw_rating": round(_clamp(raw_rating, MIN_RATING, MAX_RATING), 2),
        "confidence": round(confidence, 3),
        "games": entry.get("games", 0),
        "rounds": entry.get("rounds", 0),
        "components": {key: round(value, 2) for key, value in components.items()},
        "input_stats": entry,
    }


def _rating_components(entry: Dict[str, Any]) -> Dict[str, float]:
    win_rate = float(entry.get("win_rate", 0))
    average_round_score = float(entry.get("average_round_score", 0))
    cabo_success_rate = float(entry.get("cabo_success_rate", 0))
    cabo_calls = int(entry.get("cabo_calls", 0))
    cabo_failures = int(entry.get("cabo_failures", 0))
    match_success_rate = float(entry.get("match_success_rate", 0))
    match_attempts = int(entry.get("match_attempts", 0))
    match_failures = int(entry.get("match_failures", 0))
    skill_uses = int(entry.get("skill_uses", 0))
    rounds = int(entry.get("rounds", 0))

    score_component = max(0.0, 200.0 - average_round_score * 8.0)
    cabo_component = 0.0
    if cabo_calls:
        cabo_component = cabo_success_rate * 50.0 - cabo_failures * 10.0
    match_component = 0.0
    if match_attempts:
        match_component = match_success_rate * 30.0 - match_failures * 5.0
    skill_component = 0.0
    if rounds:
        skill_component = min(skill_uses, rounds) / rounds * 20.0

    return {
        "base": BASE_RATING,
        "win_score": win_rate * 250.0,
        "score_score": score_component,
        "cabo_score": cabo_component,
        "match_score": match_component,
        "skill_score": skill_component,
        "sample_penalty": _sample_penalty(entry),
    }


def _sample_penalty(entry: Dict[str, Any]) -> float:
    games = int(entry.get("games", 0))
    if games >= 3:
        return 0.0
    if games == 2:
        return -10.0
    if games == 1:
        return -25.0
    return -50.0


def _confidence(games: int) -> float:
    return _clamp(games / CONFIDENCE_GAMES, 0.0, 1.0)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def main() -> None:
    parser = argparse.ArgumentParser(description="Rate CABO players from stats or game records")
    parser.add_argument("inputs", nargs="+", help="Stats JSON, game record files, or record directories")
    parser.add_argument("--output", default="", help="Optional JSON output file")
    args = parser.parse_args()

    stats_report = load_stats_or_records(args.inputs)
    rating_report = rate_stats_report(stats_report)
    text = json.dumps(rating_report, ensure_ascii=False, indent=2)
    print(text)

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
