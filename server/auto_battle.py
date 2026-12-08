"""Headless AI-vs-AI battle runner."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .ai_player import ai_decide, normalize_difficulty
from .game_engine import GameEngine
from .models import AIDifficulty, GamePhase


DEFAULT_PLAYERS = ["easy", "medium", "hard", "expert"]


@dataclass
class AutoBattleResult:
    game_index: int
    winner_name: str
    winner_difficulty: str
    rounds: int
    final_scores: List[Dict[str, Any]]
    record_path: str
    actions: int


@dataclass
class AutoBattleStats:
    games: int = 0
    wins_by_difficulty: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    score_sum_by_difficulty: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    player_count_by_difficulty: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    total_rounds: int = 0
    total_actions: int = 0

    def add_result(self, result: AutoBattleResult) -> None:
        self.games += 1
        self.wins_by_difficulty[result.winner_difficulty] += 1
        self.total_rounds += result.rounds
        self.total_actions += result.actions
        for score in result.final_scores:
            difficulty = score["ai_difficulty"]
            self.score_sum_by_difficulty[difficulty] += score["total_score"]
            self.player_count_by_difficulty[difficulty] += 1

    def to_dict(self) -> Dict[str, Any]:
        difficulties = sorted(self.player_count_by_difficulty.keys())
        return {
            "games": self.games,
            "wins_by_difficulty": dict(self.wins_by_difficulty),
            "average_score_by_difficulty": {
                difficulty: self.score_sum_by_difficulty[difficulty] / self.player_count_by_difficulty[difficulty]
                for difficulty in difficulties
            },
            "average_rounds": self.total_rounds / self.games if self.games else 0,
            "average_actions": self.total_actions / self.games if self.games else 0,
        }


def parse_players(raw: str) -> List[AIDifficulty]:
    values = [part.strip() for part in raw.split(",") if part.strip()]
    if not values:
        values = DEFAULT_PLAYERS
    difficulties = [normalize_difficulty(value) for value in values]
    if not 2 <= len(difficulties) <= 4:
        raise ValueError("AI player count must be between 2 and 4")
    return difficulties


def run_ai_game(
    difficulties: List[AIDifficulty],
    record_dir: str,
    game_index: int,
    rounds: int,
    until_game_over: bool,
    max_actions: int = 5000,
    max_round_actions: int = 200,
    player_names: List[str] | None = None,
    player_keys: List[str] | None = None,
    save_record: bool = True,
) -> AutoBattleResult:
    engine = GameEngine(record_dir=record_dir, recorder_auto_flush=False)
    for idx, difficulty in enumerate(difficulties, start=1):
        name = player_names[idx - 1] if player_names and idx - 1 < len(player_names) else f"AI{idx}_{difficulty.value}"
        key = player_keys[idx - 1] if player_keys and idx - 1 < len(player_keys) else ""
        engine.add_ai_player(name, difficulty, player_key=key)

    messages = engine.start_game()
    actions = 0
    current_round = engine.round_number
    round_actions = 0

    while True:
        if actions > max_actions:
            raise RuntimeError(f"Game {game_index} exceeded max action count {max_actions}")

        if engine.phase == GamePhase.GAME_OVER:
            break

        if engine.phase == GamePhase.ROUND_SCORING:
            if not until_game_over and engine.round_number >= rounds:
                if save_record:
                    engine.finish_recording("completed_fixed_rounds")
                else:
                    engine.last_record_path = ""
                    engine.recorder = None
                break
            # All players are AI, so one confirmation is enough to advance.
            messages = engine.confirm_round(engine.players[0].player_id)
            current_round = engine.round_number
            round_actions = 0
            continue

        if engine.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED):
            raise RuntimeError(f"Unexpected phase during auto battle: {engine.phase.value}")

        player = engine.players[engine.current_player_idx]
        if engine.round_number != current_round:
            current_round = engine.round_number
            round_actions = 0

        if (
            round_actions >= max_round_actions
            and engine.phase == GamePhase.PLAYER_TURN
            and engine.pending_drawn_card is None
        ):
            action = {"type": "action", "action": "call_cabo"}
        else:
            action = ai_decide(engine, player)
        messages = engine.process_action(player.player_id, action)
        actions += 1
        round_actions += 1

        errors = [message for _, message in messages if message.get("type") == "error"]
        if errors:
            raise RuntimeError(f"AI produced invalid action {action}: {errors}")

    final_scores = _final_scores(engine)
    if not save_record:
        engine.last_record_path = ""
    winner = min(engine.players, key=lambda p: p.total_score)
    return AutoBattleResult(
        game_index=game_index,
        winner_name=winner.name,
        winner_difficulty=winner.ai_difficulty.value,
        rounds=engine.round_number,
        final_scores=final_scores,
        record_path=engine.last_record_path or "",
        actions=actions,
    )


def run_batch(
    games: int,
    difficulties: List[AIDifficulty],
    record_dir: str,
    seed: int | None,
    rounds: int,
    until_game_over: bool,
    max_actions: int,
    max_round_actions: int,
) -> Dict[str, Any]:
    if seed is not None:
        random.seed(seed)

    Path(record_dir).mkdir(parents=True, exist_ok=True)
    stats = AutoBattleStats()
    results = []
    for game_index in range(1, games + 1):
        result = run_ai_game(
            difficulties,
            record_dir,
            game_index,
            rounds=rounds,
            until_game_over=until_game_over,
            max_actions=max_actions,
            max_round_actions=max_round_actions,
        )
        stats.add_result(result)
        results.append(_result_to_dict(result))

    return {
        "config": {
            "games": games,
            "players": [difficulty.value for difficulty in difficulties],
            "record_dir": record_dir,
            "seed": seed,
            "rounds": rounds,
            "until_game_over": until_game_over,
            "max_actions": max_actions,
            "max_round_actions": max_round_actions,
        },
        "summary": stats.to_dict(),
        "games": results,
    }


def _final_scores(engine: GameEngine) -> List[Dict[str, Any]]:
    return [
        {
            "player_id": player.player_id,
            "name": player.name,
            "ai_difficulty": player.ai_difficulty.value,
            "total_score": player.total_score,
        }
        for player in engine.players
    ]


def _result_to_dict(result: AutoBattleResult) -> Dict[str, Any]:
    return {
        "game_index": result.game_index,
        "winner_name": result.winner_name,
        "winner_difficulty": result.winner_difficulty,
        "rounds": result.rounds,
        "final_scores": result.final_scores,
        "record_path": result.record_path,
        "actions": result.actions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run headless CABO AI battles")
    parser.add_argument("--games", type=int, default=10, help="Number of games to run")
    parser.add_argument("--players", default=",".join(DEFAULT_PLAYERS),
                        help="Comma-separated AI difficulties, 2-4 values: easy,medium,hard,expert")
    parser.add_argument("--record-dir", default="records/auto", help="Directory for generated game records")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducible runs")
    parser.add_argument("--rounds", type=int, default=5, help="Rounds per game when not using --until-game-over")
    parser.add_argument("--until-game-over", action="store_true", help="Run each game until normal game-over")
    parser.add_argument("--max-actions", type=int, default=5000, help="Maximum actions per game")
    parser.add_argument("--max-round-actions", type=int, default=200,
                        help="Force current AI to call CABO after this many actions in one round")
    parser.add_argument("--summary-file", default="", help="Optional JSON file for batch summary")
    args = parser.parse_args()

    try:
        difficulties = parse_players(args.players)
        report = run_batch(
            args.games,
            difficulties,
            args.record_dir,
            args.seed,
            args.rounds,
            args.until_game_over,
            args.max_actions,
            args.max_round_actions,
        )
    except Exception as exc:
        print(f"auto battle failed: {exc}", file=sys.stderr)
        raise

    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.summary_file:
        summary_path = Path(args.summary_file)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
