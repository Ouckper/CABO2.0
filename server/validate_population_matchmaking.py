"""Validate four-player rating matchmaking with a population of AI agents."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .auto_battle import run_ai_game
from .matchmaking import make_table_matches
from .models import AIDifficulty
from .rating import rate_stats_report
from .stats import AggregateStats, analyze_records_aggregate


DIFFICULTIES = ["easy", "medium", "hard", "expert"]


def validate_population(
    agents: int,
    iterations: int,
    games_per_table: int,
    rounds: int,
    output_dir: str,
    seed: int | None,
    random_iterations: int,
    max_actions: int,
    max_round_actions: int,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    population_mode: str = "random",
    easy_count: int = 0,
    medium_count: int = 0,
    hard_count: int = 0,
    expert_count: int = 0,
) -> Dict[str, Any]:
    counts = {
        "easy": easy_count,
        "medium": medium_count,
        "hard": hard_count,
        "expert": expert_count,
    }
    if population_mode not in ("random", "specified"):
        raise ValueError("population_mode must be 'random' or 'specified'")
    if population_mode == "specified":
        agents = sum(counts.values())
    if agents < 4 or agents % 4 != 0:
        raise ValueError("agents must be a positive multiple of 4")
    rng = random.Random(seed)
    if seed is not None:
        random.seed(seed)

    out = Path(output_dir)
    record_dir = out / "records"
    out.mkdir(parents=True, exist_ok=True)
    record_dir.mkdir(parents=True, exist_ok=True)

    population = _build_population(agents, rng) if population_mode == "random" else _build_population_from_counts(counts, rng)
    rating_report = _initial_rating_report(population)
    iteration_reports = []
    game_index = 1
    cumulative_stats = AggregateStats()

    for iteration in range(1, iterations + 1):
        mode = "random" if iteration <= random_iterations else "rating"
        table_report = make_table_matches(
            rating_report,
            group="players",
            table_size=4,
            mode=mode,
            seed=None if seed is None else seed + iteration,
        )
        tables = table_report.get("tables", [])
        new_records: List[Path] = []
        total_games_this_iteration = max(1, len(tables) * games_per_table)
        completed_games_this_iteration = 0
        _emit_progress(progress_callback, {
            "type": "iteration_start",
            "iteration": iteration,
            "iterations": iterations,
            "mode": mode,
            "tables": len(tables),
            "progress": 0,
        })

        for table_index, table in enumerate(tables, start=1):
            table_agents = [population[player["player_key"]] for player in table["players"]]
            difficulties = [AIDifficulty(agent["difficulty"]) for agent in table_agents]
            names = [agent["name"] for agent in table_agents]
            keys = [agent["player_key"] for agent in table_agents]
            for _ in range(games_per_table):
                result = run_ai_game(
                    difficulties=difficulties,
                    record_dir=str(record_dir),
                    game_index=game_index,
                    rounds=rounds,
                    until_game_over=False,
                    max_actions=max_actions,
                    max_round_actions=max_round_actions,
                    player_names=names,
                    player_keys=keys,
                )
                if result.record_path:
                    new_records.append(Path(result.record_path))
                game_index += 1
                completed_games_this_iteration += 1
                _emit_progress(progress_callback, {
                    "type": "progress",
                    "iteration": iteration,
                    "iterations": iterations,
                    "table": table_index,
                    "tables": len(tables),
                    "completed_games": completed_games_this_iteration,
                    "total_games": total_games_this_iteration,
                    "progress": completed_games_this_iteration / total_games_this_iteration,
                })

        cumulative_stats.merge(analyze_records_aggregate(new_records))
        stats_report = cumulative_stats.to_dict()
        rating_report = rate_stats_report(stats_report)
        iteration_report = _iteration_summary(iteration, mode, table_report, stats_report, rating_report)
        iteration_reports.append(iteration_report)
        _emit_progress(progress_callback, {
            "type": "iteration_complete",
            "iteration": iteration,
            "iterations": iterations,
            "report": iteration_report,
            "progress": 1,
        })

    final_report = {
        "schema_version": 1,
        "config": {
            "agents": agents,
            "iterations": iterations,
            "games_per_table": games_per_table,
            "rounds": rounds,
            "seed": seed,
            "random_iterations": random_iterations,
            "max_actions": max_actions,
            "max_round_actions": max_round_actions,
            "population_mode": population_mode,
            "difficulty_counts": _population_counts(population),
        },
        "population": list(population.values()),
        "iterations": iteration_reports,
        "final_rating": rating_report,
    }
    _write_json(out / "population_validation.json", final_report)
    _write_html(out / "population_validation.html", final_report)
    _emit_progress(progress_callback, {
        "type": "complete",
        "report": final_report,
        "output_dir": str(out),
    })
    return final_report


def _emit_progress(callback: Optional[Callable[[Dict[str, Any]], None]], event: Dict[str, Any]) -> None:
    if callback:
        callback(event)


def _build_population(agents: int, rng: random.Random) -> Dict[str, Dict[str, str]]:
    population = {}
    for index in range(1, agents + 1):
        difficulty = rng.choice(DIFFICULTIES)
        key = f"ai_{index:03d}_{difficulty}"
        population[key] = {
            "player_key": key,
            "name": key,
            "difficulty": difficulty,
        }
    return population


def _build_population_from_counts(counts: Dict[str, int], rng: random.Random) -> Dict[str, Dict[str, str]]:
    values: List[str] = []
    for difficulty in DIFFICULTIES:
        count = int(counts.get(difficulty, 0))
        if count < 0:
            raise ValueError("difficulty counts cannot be negative")
        values.extend([difficulty] * count)
    rng.shuffle(values)
    population = {}
    for index, difficulty in enumerate(values, start=1):
        key = f"ai_{index:03d}_{difficulty}"
        population[key] = {
            "player_key": key,
            "name": key,
            "difficulty": difficulty,
        }
    return population


def _population_counts(population: Dict[str, Dict[str, str]]) -> Dict[str, int]:
    counts = {difficulty: 0 for difficulty in DIFFICULTIES}
    for agent in population.values():
        difficulty = agent.get("difficulty", "")
        if difficulty in counts:
            counts[difficulty] += 1
    return counts


def _initial_rating_report(population: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
    players = [
        {
            "player_key": agent["player_key"],
            "name": agent["name"],
            "ai_difficulty": agent["difficulty"],
            "rating": 500.0,
            "confidence": 0.0,
            "games": 0,
        }
        for agent in population.values()
    ]
    return {
        "schema_version": 1,
        "source": {"records": 0, "completed_records": 0},
        "players": players,
        "by_ai_difficulty": [],
    }


def _iteration_summary(
    iteration: int,
    mode: str,
    table_report: Dict[str, Any],
    stats_report: Dict[str, Any],
    rating_report: Dict[str, Any],
) -> Dict[str, Any]:
    difficulty_stats = {
        entry["player_key"]: entry
        for entry in stats_report.get("by_ai_difficulty", [])
    }
    difficulty_ratings = _difficulty_rating_summary(rating_report)
    tables = table_report.get("tables", [])
    spreads = [float(table.get("rating_gap", 0)) for table in tables]
    return {
        "iteration": iteration,
        "mode": mode,
        "tables": len(tables),
        "average_table_rating_spread": round(sum(spreads) / len(spreads), 2) if spreads else 0,
        "max_table_rating_spread": round(max(spreads), 2) if spreads else 0,
        "win_rate_by_difficulty": {
            difficulty: round(float(entry.get("win_rate", 0)), 4)
            for difficulty, entry in difficulty_stats.items()
        },
        "average_score_by_difficulty": {
            difficulty: round(float(entry.get("average_total_score", 0)), 2)
            for difficulty, entry in difficulty_stats.items()
        },
        "average_rating_by_difficulty": difficulty_ratings,
        "win_rate_gap": _win_rate_gap(difficulty_stats),
    }


def _difficulty_rating_summary(rating_report: Dict[str, Any]) -> Dict[str, float]:
    grouped: Dict[str, List[float]] = {}
    for player in rating_report.get("players", []):
        difficulty = player.get("ai_difficulty")
        if not difficulty:
            continue
        grouped.setdefault(difficulty, []).append(float(player.get("rating", 0)))
    return {
        difficulty: round(sum(values) / len(values), 2)
        for difficulty, values in sorted(grouped.items())
        if values
    }


def _win_rate_gap(difficulty_stats: Dict[str, Dict[str, Any]]) -> float:
    rates = [float(entry.get("win_rate", 0)) for entry in difficulty_stats.values()]
    return round(max(rates) - min(rates), 4) if rates else 0.0


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_html(path: Path, report: Dict[str, Any]) -> None:
    data = json.dumps(report, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>CABO 四人匹配验证</title>
  <style>
    body {{ font-family: Arial, "Microsoft YaHei", sans-serif; margin: 24px; color: #20242a; }}
    table {{ border-collapse: collapse; margin-top: 16px; min-width: 860px; }}
    th, td {{ border: 1px solid #ccd2da; padding: 8px 10px; text-align: right; }}
    th:first-child, td:first-child {{ text-align: left; }}
    th {{ background: #eef2f6; }}
    .meta {{ color: #5c6570; }}
  </style>
</head>
<body>
  <h1>CABO 四人匹配验证</h1>
  <p class="meta">前期随机匹配，随后按评分组成四人桌。重点观察不同难度 AI 的胜率差距是否收敛，以及四人桌评分跨度是否下降。</p>
  <div id="app"></div>
  <script>
    const report = {data};
    const rows = report.iterations.map(item => `
      <tr>
        <td>${{item.iteration}}</td>
        <td>${{item.mode}}</td>
        <td>${{item.average_table_rating_spread}}</td>
        <td>${{item.win_rate_gap}}</td>
        <td>${{item.win_rate_by_difficulty.easy ?? ""}}</td>
        <td>${{item.win_rate_by_difficulty.medium ?? ""}}</td>
        <td>${{item.win_rate_by_difficulty.hard ?? ""}}</td>
        <td>${{item.win_rate_by_difficulty.expert ?? ""}}</td>
        <td>${{item.average_rating_by_difficulty.easy ?? ""}}</td>
        <td>${{item.average_rating_by_difficulty.medium ?? ""}}</td>
        <td>${{item.average_rating_by_difficulty.hard ?? ""}}</td>
        <td>${{item.average_rating_by_difficulty.expert ?? ""}}</td>
      </tr>
    `).join("");
    document.getElementById("app").innerHTML = `
      <p>AI 总数：${{report.config.agents}}；迭代次数：${{report.config.iterations}}；每桌每轮对局：${{report.config.games_per_table}}</p>
      <table>
        <thead>
          <tr>
            <th>迭代</th><th>匹配方式</th><th>平均桌内评分跨度</th><th>难度胜率差</th>
            <th>easy 胜率</th><th>medium 胜率</th><th>hard 胜率</th><th>expert 胜率</th>
            <th>easy 均分</th><th>medium 均分</th><th>hard 均分</th><th>expert 均分</th>
          </tr>
        </thead>
        <tbody>${{rows}}</tbody>
      </table>
    `;
  </script>
</body>
</html>
"""
    path.write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate four-player CABO matchmaking with an AI population")
    parser.add_argument("--agents", type=int, default=48, help="AI agent count; must be a multiple of 4")
    parser.add_argument("--iterations", type=int, default=8, help="Matching/evaluation iterations")
    parser.add_argument("--games-per-table", type=int, default=2, help="Games per table in each iteration")
    parser.add_argument("--rounds", type=int, default=5, help="Rounds per game")
    parser.add_argument("--output-dir", default="records/population_match_validation")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--random-iterations", type=int, default=1, help="Initial iterations using random matching")
    parser.add_argument("--max-actions", type=int, default=5000)
    parser.add_argument("--max-round-actions", type=int, default=120)
    parser.add_argument("--population-mode", default="random", choices=["random", "specified"])
    parser.add_argument("--easy-count", type=int, default=0)
    parser.add_argument("--medium-count", type=int, default=0)
    parser.add_argument("--hard-count", type=int, default=0)
    parser.add_argument("--expert-count", type=int, default=0)
    args = parser.parse_args()

    report = validate_population(
        agents=args.agents,
        iterations=args.iterations,
        games_per_table=args.games_per_table,
        rounds=args.rounds,
        output_dir=args.output_dir,
        seed=args.seed,
        random_iterations=args.random_iterations,
        max_actions=args.max_actions,
        max_round_actions=args.max_round_actions,
        population_mode=args.population_mode,
        easy_count=args.easy_count,
        medium_count=args.medium_count,
        hard_count=args.hard_count,
        expert_count=args.expert_count,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
