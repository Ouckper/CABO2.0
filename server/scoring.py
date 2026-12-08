from dataclasses import dataclass
from typing import Dict, Optional, List

from .models import Player


@dataclass
class RoundResult:
    round_scores: Dict[str, int]
    new_totals: Dict[str, int]
    cabo_caller_id: Optional[str]
    cabo_success: Optional[bool]
    kamikaze_player_id: Optional[str]
    hundred_reset_players: List[str]


def score_round(
    players: List[Player],
    cabo_called: bool,
    cabo_caller_id: Optional[str] = None,
) -> RoundResult:
    """Calculate scores for a round. Kamikaze takes priority over CABO."""
    hundred_reset_players: List[str] = []
    kamikaze_player_id: Optional[str] = None

    # 1. Check Kamikaze first
    for p in players:
        values = sorted([c.value for c in p.hand if c is not None])
        if len(values) == 4 and values == [12, 12, 13, 13]:
            kamikaze_player_id = p.player_id
            break

    cabo_success: Optional[bool] = None

    if kamikaze_player_id:
        cabo_success = None
        round_scores = {}
        for p in players:
            if p.player_id == kamikaze_player_id:
                round_scores[p.player_id] = 0
            else:
                round_scores[p.player_id] = 50
    elif cabo_called and cabo_caller_id:
        caller = next(p for p in players if p.player_id == cabo_caller_id)
        caller_sum = caller.sum_hand()
        all_sums = [p.sum_hand() for p in players]
        min_sum = min(all_sums)

        round_scores = {}
        if caller_sum <= min_sum:
            for p in players:
                round_scores[p.player_id] = p.sum_hand()
            round_scores[caller.player_id] = 0
            cabo_success = True
        else:
            for p in players:
                round_scores[p.player_id] = p.sum_hand()
            round_scores[caller.player_id] = caller_sum * 2
            cabo_success = False
    else:
        cabo_success = None
        round_scores = {p.player_id: p.sum_hand() for p in players}

    # 2. Apply scores to totals, check 100-reset
    new_totals = {}
    for p in players:
        new_total = p.total_score + round_scores[p.player_id]
        if new_total == 100 and not p.hundred_reset_used:
            new_total = 50
            p.hundred_reset_used = True
            hundred_reset_players.append(p.player_id)
        p.total_score = new_total
        new_totals[p.player_id] = new_total

    return RoundResult(
        round_scores=round_scores,
        new_totals=new_totals,
        cabo_caller_id=cabo_caller_id if cabo_called else None,
        cabo_success=cabo_success,
        kamikaze_player_id=kamikaze_player_id,
        hundred_reset_players=hundred_reset_players,
    )
