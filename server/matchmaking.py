"""Match players into rating-balanced CABO tables."""

from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional

from .rating import load_stats_or_records, rate_stats_report


def expected_score(rating_a: float, rating_b: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400.0))


def expected_multiplayer_scores(ratings: List[float]) -> List[float]:
    if not ratings:
        return []
    scores = []
    for i, rating in enumerate(ratings):
        pair_scores = [
            expected_score(rating, other)
            for j, other in enumerate(ratings)
            if i != j
        ]
        scores.append(sum(pair_scores) / len(pair_scores) if pair_scores else 1.0)
    total = sum(scores)
    return [score / total for score in scores] if total else [1.0 / len(ratings)] * len(ratings)


def make_matches(
    rating_report: Dict[str, Any],
    group: str = "by_ai_difficulty",
    table_size: int = 4,
    mode: str = "rating",
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    return make_table_matches(
        rating_report,
        group=group,
        table_size=table_size,
        mode=mode,
        seed=seed,
    )


def make_table_matches(
    rating_report: Dict[str, Any],
    group: str = "by_ai_difficulty",
    table_size: int = 4,
    mode: str = "rating",
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    if table_size < 2:
        raise ValueError("table_size must be at least 2")
    if mode not in ("rating", "random"):
        raise ValueError("mode must be 'rating' or 'random'")

    candidates = _candidates(rating_report, group)
    unmatched = list(candidates)
    if mode == "random":
        rng = random.Random(seed)
        rng.shuffle(unmatched)
    else:
        unmatched.sort(key=lambda item: item["rating"])

    tables = []
    while len(unmatched) >= table_size:
        if mode == "random":
            table_players = [unmatched.pop(0) for _ in range(table_size)]
        else:
            indexes = _closest_table_indexes(unmatched, table_size)
            table_players = [unmatched[i] for i in indexes]
            for i in sorted(indexes, reverse=True):
                unmatched.pop(i)
        tables.append(_table_entry(table_players))

    return {
        "schema_version": 2,
        "group": group,
        "mode": mode,
        "table_size": table_size,
        "matches": tables,
        "tables": tables,
        "unmatched": unmatched,
    }


def load_rating_or_inputs(inputs: List[str]) -> Dict[str, Any]:
    if len(inputs) == 1:
        path = Path(inputs[0])
        if path.is_file():
            with path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if "players" in loaded and "by_ai_difficulty" in loaded and "schema_version" in loaded:
                return loaded

    stats_report = load_stats_or_records(inputs)
    return rate_stats_report(stats_report)


def _candidates(rating_report: Dict[str, Any], group: str) -> List[Dict[str, Any]]:
    if group not in ("players", "by_ai_difficulty"):
        raise ValueError("group must be 'players' or 'by_ai_difficulty'")
    result = []
    for entry in rating_report.get(group, []):
        result.append({
            "player_key": entry.get("player_key", ""),
            "name": entry.get("name", ""),
            "ai_difficulty": entry.get("ai_difficulty"),
            "rating": float(entry.get("rating", 0)),
            "confidence": float(entry.get("confidence", 0)),
            "games": int(entry.get("games", 0)),
        })
    return result


def _closest_table_indexes(candidates: List[Dict[str, Any]], table_size: int) -> List[int]:
    if len(candidates) == table_size:
        return list(range(table_size))
    best_indexes = list(range(table_size))
    best_spread = _rating_spread([candidates[i] for i in best_indexes])
    best_variance = _rating_variance([candidates[i] for i in best_indexes])
    for indexes in itertools.combinations(range(len(candidates)), table_size):
        players = [candidates[i] for i in indexes]
        spread = _rating_spread(players)
        variance = _rating_variance(players)
        if (spread, variance) < (best_spread, best_variance):
            best_indexes = list(indexes)
            best_spread = spread
            best_variance = variance
    return best_indexes


def _table_entry(players: List[Dict[str, Any]]) -> Dict[str, Any]:
    ratings = [player["rating"] for player in players]
    expected = expected_multiplayer_scores(ratings)
    return {
        "players": players,
        "rating_gap": round(_rating_spread(players), 2),
        "rating_variance": round(_rating_variance(players), 2),
        "expected": {
            player["player_key"]: round(score, 4)
            for player, score in zip(players, expected)
        },
    }


def _rating_spread(players: List[Dict[str, Any]]) -> float:
    ratings = [player["rating"] for player in players]
    return max(ratings) - min(ratings) if ratings else 0.0


def _rating_variance(players: List[Dict[str, Any]]) -> float:
    ratings = [player["rating"] for player in players]
    if not ratings:
        return 0.0
    mean = sum(ratings) / len(ratings)
    return sum((rating - mean) ** 2 for rating in ratings) / len(ratings)


def main() -> None:
    parser = argparse.ArgumentParser(description="Match CABO players by rating")
    parser.add_argument("inputs", nargs="+", help="Rating JSON, stats JSON, records, or record directories")
    parser.add_argument("--group", default="by_ai_difficulty", choices=["players", "by_ai_difficulty"])
    parser.add_argument("--table-size", type=int, default=4, help="Players per table")
    parser.add_argument("--mode", default="rating", choices=["rating", "random"], help="Matching mode")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for random matching")
    parser.add_argument("--output", default="", help="Optional JSON output file")
    args = parser.parse_args()

    rating_report = load_rating_or_inputs(args.inputs)
    report = make_matches(
        rating_report,
        group=args.group,
        table_size=args.table_size,
        mode=args.mode,
        seed=args.seed,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
