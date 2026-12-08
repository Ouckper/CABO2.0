"""Analyze CABO game records and produce player/AI statistics."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


@dataclass
class PlayerStats:
    player_key: str
    name: str = ""
    ai_difficulty: Optional[str] = None
    games: int = 0
    wins: int = 0
    rounds: int = 0
    total_score_sum: int = 0
    round_score_sum: int = 0
    cabo_calls: int = 0
    cabo_success: int = 0
    cabo_failures: int = 0
    match_attempts: int = 0
    match_successes: int = 0
    match_failures: int = 0
    skill_uses: int = 0
    peek_uses: int = 0
    spy_uses: int = 0
    swap_skill_uses: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "player_key": self.player_key,
            "name": self.name,
            "ai_difficulty": self.ai_difficulty,
            "games": self.games,
            "wins": self.wins,
            "win_rate": self.wins / self.games if self.games else 0,
            "rounds": self.rounds,
            "average_total_score": self.total_score_sum / self.games if self.games else 0,
            "average_round_score": self.round_score_sum / self.rounds if self.rounds else 0,
            "cabo_calls": self.cabo_calls,
            "cabo_success": self.cabo_success,
            "cabo_failures": self.cabo_failures,
            "cabo_success_rate": self.cabo_success / self.cabo_calls if self.cabo_calls else 0,
            "match_attempts": self.match_attempts,
            "match_successes": self.match_successes,
            "match_failures": self.match_failures,
            "match_success_rate": self.match_successes / self.match_attempts if self.match_attempts else 0,
            "skill_uses": self.skill_uses,
            "peek_uses": self.peek_uses,
            "spy_uses": self.spy_uses,
            "swap_skill_uses": self.swap_skill_uses,
        }


@dataclass
class AggregateStats:
    records: int = 0
    completed_records: int = 0
    players: Dict[str, PlayerStats] = field(default_factory=dict)
    by_difficulty: Dict[str, PlayerStats] = field(default_factory=dict)

    def get_player(self, player_key: str, name: str = "", ai_difficulty: Optional[str] = None) -> PlayerStats:
        if player_key not in self.players:
            self.players[player_key] = PlayerStats(player_key=player_key)
        stats = self.players[player_key]
        if name:
            stats.name = name
        if ai_difficulty:
            stats.ai_difficulty = ai_difficulty
        return stats

    def get_difficulty(self, difficulty: str) -> PlayerStats:
        if difficulty not in self.by_difficulty:
            self.by_difficulty[difficulty] = PlayerStats(player_key=difficulty, name=difficulty, ai_difficulty=difficulty)
        return self.by_difficulty[difficulty]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "records": self.records,
            "completed_records": self.completed_records,
            "players": [stats.to_dict() for stats in sorted(self.players.values(), key=lambda item: item.player_key)],
            "by_ai_difficulty": [
                stats.to_dict()
                for stats in sorted(self.by_difficulty.values(), key=lambda item: item.player_key)
            ],
        }

    def merge(self, other: "AggregateStats") -> None:
        self.records += other.records
        self.completed_records += other.completed_records
        for key, stats in other.players.items():
            _merge_player_stats(self.get_player(key, stats.name, stats.ai_difficulty), stats)
        for key, stats in other.by_difficulty.items():
            _merge_player_stats(self.get_difficulty(key), stats)


def analyze_records(paths: Iterable[Path]) -> Dict[str, Any]:
    aggregate = AggregateStats()
    for path in paths:
        if path.is_file():
            _analyze_record(path, aggregate)
    return aggregate.to_dict()


def analyze_records_aggregate(paths: Iterable[Path]) -> AggregateStats:
    aggregate = AggregateStats()
    for path in paths:
        if path.is_file():
            _analyze_record(path, aggregate)
    return aggregate


def _merge_player_stats(target: PlayerStats, source: PlayerStats) -> None:
    target.name = source.name or target.name
    target.ai_difficulty = source.ai_difficulty or target.ai_difficulty
    target.games += source.games
    target.wins += source.wins
    target.rounds += source.rounds
    target.total_score_sum += source.total_score_sum
    target.round_score_sum += source.round_score_sum
    target.cabo_calls += source.cabo_calls
    target.cabo_success += source.cabo_success
    target.cabo_failures += source.cabo_failures
    target.match_attempts += source.match_attempts
    target.match_successes += source.match_successes
    target.match_failures += source.match_failures
    target.skill_uses += source.skill_uses
    target.peek_uses += source.peek_uses
    target.spy_uses += source.spy_uses
    target.swap_skill_uses += source.swap_skill_uses


def collect_record_paths(inputs: List[str]) -> List[Path]:
    paths: List[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_dir():
            paths.extend(sorted(path.glob("game_*.json")))
        elif path.is_file():
            paths.append(path)
    return paths


def _analyze_record(path: Path, aggregate: AggregateStats) -> None:
    with path.open("r", encoding="utf-8") as f:
        record = json.load(f)

    events = record.get("events", [])
    if not events:
        return

    aggregate.records += 1
    if record.get("status") in ("completed", "completed_fixed_rounds", "reset_to_lobby"):
        aggregate.completed_records += 1

    player_meta = _extract_player_meta(events)
    for player_id, meta in player_meta.items():
        _ensure_player_and_difficulty(aggregate, player_id, meta)

    _analyze_actions(events, aggregate, player_meta)
    _analyze_rounds(events, aggregate, player_meta)
    _analyze_winner(events, aggregate, player_meta)


def _extract_player_meta(events: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    meta: Dict[str, Dict[str, Any]] = {}
    for event in events:
        if event.get("type") == "game_start":
            for player in event.get("payload", {}).get("players", []):
                meta[player["player_id"]] = {
                    "player_key": player.get("player_key") or player["player_id"],
                    "name": player.get("name", ""),
                    "ai_difficulty": player.get("ai_difficulty"),
                }
            break
    return meta


def _ensure_player_and_difficulty(aggregate: AggregateStats, player_id: str, meta: Dict[str, Any]) -> None:
    aggregate.get_player(meta.get("player_key", player_id), meta.get("name", ""), meta.get("ai_difficulty"))
    if meta.get("ai_difficulty"):
        aggregate.get_difficulty(meta["ai_difficulty"])


def _analyze_actions(events: List[Dict[str, Any]], aggregate: AggregateStats, meta: Dict[str, Dict[str, Any]]) -> None:
    for event in events:
        if event.get("type") != "player_action":
            continue
        payload = event.get("payload", {})
        player_id = payload.get("player_id", "")
        if player_id not in meta:
            continue
        player_stats = aggregate.get_player(meta[player_id].get("player_key", player_id))
        difficulty_stats = _difficulty_stats_for_player(aggregate, meta[player_id])
        action = payload.get("action", {})
        _count_action(player_stats, action)
        if difficulty_stats:
            _count_action(difficulty_stats, action)

        for message in payload.get("messages", []):
            msg = message.get("message", {})
            _count_action_message(player_stats, msg)
            if difficulty_stats:
                _count_action_message(difficulty_stats, msg)


def _count_action(stats: PlayerStats, action: Dict[str, Any]) -> None:
    action_type = action.get("type")
    if action_type == "action" and action.get("action") == "call_cabo":
        stats.cabo_calls += 1
    elif action_type == "match":
        stats.match_attempts += 1
    elif action_type == "discard_skill":
        stats.skill_uses += 1
        skill = action.get("skill")
        if skill == "peek":
            stats.peek_uses += 1
        elif skill == "spy":
            stats.spy_uses += 1
        elif skill == "swap":
            stats.swap_skill_uses += 1


def _count_action_message(stats: PlayerStats, msg: Dict[str, Any]) -> None:
    if msg.get("type") == "match_result":
        if msg.get("success"):
            stats.match_successes += 1
        else:
            stats.match_failures += 1


def _analyze_rounds(events: List[Dict[str, Any]], aggregate: AggregateStats, meta: Dict[str, Dict[str, Any]]) -> None:
    for event in events:
        if event.get("type") != "round_end":
            continue
        payload = event.get("payload", {})
        cabo_caller_id = payload.get("cabo_caller_id")
        cabo_success = payload.get("cabo_success")
        if cabo_caller_id in meta:
            player_stats = aggregate.get_player(meta[cabo_caller_id].get("player_key", cabo_caller_id))
            difficulty_stats = _difficulty_stats_for_player(aggregate, meta[cabo_caller_id])
            if cabo_success is True:
                player_stats.cabo_success += 1
                if difficulty_stats:
                    difficulty_stats.cabo_success += 1
            elif cabo_success is False:
                player_stats.cabo_failures += 1
                if difficulty_stats:
                    difficulty_stats.cabo_failures += 1

        for score in payload.get("scores", []):
            player_id = score.get("player_id", "")
            if player_id not in meta:
                continue
            player_stats = aggregate.get_player(meta[player_id].get("player_key", player_id))
            difficulty_stats = _difficulty_stats_for_player(aggregate, meta[player_id])
            round_score = score.get("round_score", 0)
            player_stats.rounds += 1
            player_stats.round_score_sum += round_score
            if difficulty_stats:
                difficulty_stats.rounds += 1
                difficulty_stats.round_score_sum += round_score


def _analyze_winner(events: List[Dict[str, Any]], aggregate: AggregateStats, meta: Dict[str, Dict[str, Any]]) -> None:
    final_scores = None
    winner_id = None
    for event in reversed(events):
        if event.get("type") == "game_over":
            payload = event.get("payload", {})
            final_scores = payload.get("final_scores", [])
            winner_id = payload.get("winner_id")
            break
        if event.get("type") == "round_end" and final_scores is None:
            scores = event.get("payload", {}).get("scores", [])
            if scores:
                final_scores = [
                    {
                        "player_id": score.get("player_id"),
                        "total_score": score.get("total_score", 0),
                    }
                    for score in scores
                ]
                winner_id = min(final_scores, key=lambda score: score["total_score"]).get("player_id")

    if not final_scores:
        return

    for score in final_scores:
        player_id = score.get("player_id", "")
        if player_id not in meta:
            continue
        player_stats = aggregate.get_player(meta[player_id].get("player_key", player_id))
        difficulty_stats = _difficulty_stats_for_player(aggregate, meta[player_id])
        player_stats.games += 1
        player_stats.total_score_sum += score.get("total_score", 0)
        if difficulty_stats:
            difficulty_stats.games += 1
            difficulty_stats.total_score_sum += score.get("total_score", 0)
        if player_id == winner_id:
            player_stats.wins += 1
            if difficulty_stats:
                difficulty_stats.wins += 1


def _difficulty_stats_for_player(aggregate: AggregateStats, meta: Dict[str, Any]) -> Optional[PlayerStats]:
    difficulty = meta.get("ai_difficulty")
    if not difficulty:
        return None
    return aggregate.get_difficulty(difficulty)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze CABO game records")
    parser.add_argument("inputs", nargs="+", help="Record files or directories containing game_*.json")
    parser.add_argument("--output", default="", help="Optional JSON output file")
    args = parser.parse_args()

    paths = collect_record_paths(args.inputs)
    report = analyze_records(paths)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
