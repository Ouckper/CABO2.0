"""Information-safe, scored AI strategies for CABO."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import AIDifficulty, Card, Player, SkillType


@dataclass(frozen=True)
class DifficultyProfile:
    difficulty: AIDifficulty
    unknown_value: float
    dynamic_unknown_value: bool
    use_opponent_memory: bool
    score_noise: float
    mistake_rate: float
    match_hand_bonus: float
    cabo_threshold: float
    cabo_known_ratio: float
    cabo_lead_margin: float
    peek_value: float
    spy_value: float
    disruption_value: float


@dataclass(frozen=True)
class Candidate:
    action: Dict[str, Any]
    score: float


PROFILES: Dict[AIDifficulty, DifficultyProfile] = {
    AIDifficulty.EASY: DifficultyProfile(
        difficulty=AIDifficulty.EASY,
        unknown_value=6.5,
        dynamic_unknown_value=False,
        use_opponent_memory=False,
        score_noise=1.8,
        mistake_rate=0.20,
        match_hand_bonus=1.0,
        cabo_threshold=11.0,
        cabo_known_ratio=0.50,
        cabo_lead_margin=-1.0,
        peek_value=1.0,
        spy_value=0.5,
        disruption_value=0.0,
    ),
    AIDifficulty.MEDIUM: DifficultyProfile(
        difficulty=AIDifficulty.MEDIUM,
        unknown_value=6.5,
        dynamic_unknown_value=False,
        use_opponent_memory=True,
        score_noise=0.8,
        mistake_rate=0.05,
        match_hand_bonus=1.8,
        cabo_threshold=9.0,
        cabo_known_ratio=0.50,
        cabo_lead_margin=0.0,
        peek_value=1.8,
        spy_value=1.3,
        disruption_value=0.3,
    ),
    AIDifficulty.HARD: DifficultyProfile(
        difficulty=AIDifficulty.HARD,
        unknown_value=6.5,
        dynamic_unknown_value=True,
        use_opponent_memory=True,
        score_noise=0.55,
        mistake_rate=0.0,
        match_hand_bonus=2.4,
        cabo_threshold=8.5,
        cabo_known_ratio=0.50,
        cabo_lead_margin=1.5,
        peek_value=2.2,
        spy_value=1.8,
        disruption_value=0.7,
    ),
    AIDifficulty.EXPERT: DifficultyProfile(
        difficulty=AIDifficulty.EXPERT,
        unknown_value=6.5,
        dynamic_unknown_value=True,
        use_opponent_memory=True,
        score_noise=0.0,
        mistake_rate=0.0,
        match_hand_bonus=3.0,
        cabo_threshold=8.0,
        cabo_known_ratio=0.75,
        cabo_lead_margin=2.0,
        peek_value=2.6,
        spy_value=2.2,
        disruption_value=1.0,
    ),
}


class ScoredAIStrategy:
    def __init__(self, profile: DifficultyProfile):
        self.profile = profile
        self.difficulty = profile.difficulty

    def decide(self, engine, player: Player) -> Dict[str, Any]:
        unknown_value = _unknown_card_value(engine, player, self.profile)
        if engine.pending_drawn_card is not None:
            candidates = _decision_candidates(
                engine,
                player,
                engine.pending_drawn_card,
                unknown_value,
                self.profile,
                allow_discard=not engine.pending_from_discard,
                allow_skill=not engine.pending_from_discard,
            )
        else:
            candidates = _turn_candidates(engine, player, unknown_value, self.profile)
        return _choose_candidate(candidates, self.profile)


STRATEGIES: Dict[AIDifficulty, ScoredAIStrategy] = {
    difficulty: ScoredAIStrategy(profile)
    for difficulty, profile in PROFILES.items()
}


def normalize_difficulty(value: Any) -> AIDifficulty:
    if isinstance(value, AIDifficulty):
        return value
    if isinstance(value, str):
        value = value.strip().lower()
        for difficulty in AIDifficulty:
            if difficulty.value == value:
                return difficulty
    return AIDifficulty.EASY


def ai_decide(engine, player: Player) -> Dict[str, Any]:
    difficulty = normalize_difficulty(getattr(player, "ai_difficulty", AIDifficulty.EASY))
    return STRATEGIES[difficulty].decide(engine, player)


def _turn_candidates(
    engine,
    player: Player,
    unknown_value: float,
    profile: DifficultyProfile,
) -> List[Candidate]:
    candidates = [Candidate({"type": "action", "action": "draw"}, 0.0)]

    if engine.discard_pile and _valid_hand_positions(player):
        card = engine.discard_pile[-1]
        best_gain = max(
            _own_position_value(player, position, unknown_value) - card.value
            for position in _valid_hand_positions(player)
        )
        candidates.append(Candidate(
            {"type": "action", "action": "take_discard"},
            best_gain - 0.4,
        ))

    if engine.phase.value != "cabo_called":
        candidates.append(Candidate(
            {"type": "action", "action": "call_cabo"},
            _cabo_score(engine, player, unknown_value, profile),
        ))
    return candidates


def _decision_candidates(
    engine,
    player: Player,
    card: Card,
    unknown_value: float,
    profile: DifficultyProfile,
    allow_discard: bool,
    allow_skill: bool,
) -> List[Candidate]:
    candidates: List[Candidate] = []
    if allow_discard:
        candidates.append(Candidate({"type": "discard"}, 0.0))

    for position in _valid_hand_positions(player):
        gain = _own_position_value(player, position, unknown_value) - card.value
        candidates.append(Candidate(
            {"type": "swap", "position": position},
            gain,
        ))

    for positions, value in _known_matching_groups(player):
        gain = value * len(positions) - card.value + profile.match_hand_bonus * (len(positions) - 1)
        candidates.append(Candidate(
            {"type": "match", "positions": positions},
            gain,
        ))

    if allow_skill and card.has_skill:
        skill_candidate = _skill_candidate(engine, player, card, unknown_value, profile)
        if skill_candidate is not None:
            candidates.append(skill_candidate)

    if not candidates:
        return [Candidate({"type": "match", "positions": []}, -100.0)]
    return candidates


def _skill_candidate(
    engine,
    player: Player,
    card: Card,
    unknown_value: float,
    profile: DifficultyProfile,
) -> Optional[Candidate]:
    if card.skill == SkillType.PEEK:
        unknown = _unknown_own_positions(player)
        position = random.choice(unknown) if unknown else None
        if position is None:
            return None
        uncertainty = abs(unknown_value - 6.5) + 1.0
        return Candidate(
            {"type": "discard_skill", "skill": "peek", "target_position": position},
            profile.peek_value + 0.25 * uncertainty,
        )

    if card.skill == SkillType.SPY:
        target = _threatening_opponent(engine, player, unknown_value, profile)
        if target is None:
            return None
        known = player.ai_known_opponents.get(target.player_id, {})
        positions = [position for position in _valid_hand_positions(target) if position not in known]
        if not positions:
            positions = _valid_hand_positions(target)
        if not positions:
            return None
        return Candidate(
            {
                "type": "discard_skill",
                "skill": "spy",
                "target_player_id": target.player_id,
                "target_position": random.choice(positions),
            },
            profile.spy_value,
        )

    if card.skill == SkillType.SWAP:
        my_position = max(
            _valid_hand_positions(player),
            key=lambda position: _own_position_value(player, position, unknown_value),
            default=None,
        )
        if my_position is None:
            return None
        my_value = _own_position_value(player, my_position, unknown_value)
        target_choice = _best_swap_target(engine, player, unknown_value, profile)
        if target_choice is None:
            return None
        target, target_position, target_value = target_choice
        return Candidate(
            {
                "type": "discard_skill",
                "skill": "swap",
                "target_player_id": target.player_id,
                "my_position": my_position,
                "target_position": target_position,
            },
            my_value - target_value + profile.disruption_value,
        )
    return None


def _choose_candidate(candidates: List[Candidate], profile: DifficultyProfile) -> Dict[str, Any]:
    scored = [
        (candidate, candidate.score + random.gauss(0.0, profile.score_noise))
        for candidate in candidates
    ]
    best_score = max(score for _, score in scored)

    if profile.mistake_rate and random.random() < profile.mistake_rate:
        reasonable = [
            candidate
            for candidate, score in scored
            if score >= best_score - 3.0 and candidate.score > -20.0
        ]
        if reasonable:
            return random.choice(reasonable).action

    return max(scored, key=lambda item: item[1])[0].action


def _unknown_card_value(engine, player: Player, profile: DifficultyProfile) -> float:
    if not profile.dynamic_unknown_value:
        return profile.unknown_value

    remaining = Counter({0: 2, 13: 2})
    remaining.update({value: 4 for value in range(1, 13)})

    for card in engine.discard_pile:
        remaining[card.value] -= 1
    if engine.pending_drawn_card is not None:
        remaining[engine.pending_drawn_card.value] -= 1
    for position in _known_positions(player):
        remaining[player.hand[position].value] -= 1
    if profile.use_opponent_memory:
        for known in player.ai_known_opponents.values():
            for value in known.values():
                remaining[value] -= 1

    total_cards = sum(max(0, count) for count in remaining.values())
    if not total_cards:
        return profile.unknown_value
    return sum(value * max(0, count) for value, count in remaining.items()) / total_cards


def _cabo_score(
    engine,
    player: Player,
    unknown_value: float,
    profile: DifficultyProfile,
) -> float:
    my_score = _estimate_own_score(player, unknown_value)
    known_ratio = _known_card_ratio(player)
    if known_ratio < profile.cabo_known_ratio or my_score > profile.cabo_threshold:
        return -100.0

    opponent_scores = [
        _estimate_opponent_score(player, other, unknown_value, profile)
        for other in engine.players
        if other.player_id != player.player_id and _valid_hand_positions(other)
    ]
    nearest_opponent = min(opponent_scores, default=99.0)
    lead = nearest_opponent - my_score
    if lead < profile.cabo_lead_margin:
        return -20.0 + lead
    return 8.0 + lead + (profile.cabo_threshold - my_score)


def _estimate_own_score(player: Player, unknown_value: float) -> float:
    return sum(
        _own_position_value(player, position, unknown_value)
        for position in _valid_hand_positions(player)
    )


def _estimate_opponent_score(
    observer: Player,
    target: Player,
    unknown_value: float,
    profile: DifficultyProfile,
) -> float:
    known = observer.ai_known_opponents.get(target.player_id, {}) if profile.use_opponent_memory else {}
    return sum(
        float(known[position]) if position in known else unknown_value
        for position in _valid_hand_positions(target)
    )


def _threatening_opponent(
    engine,
    player: Player,
    unknown_value: float,
    profile: DifficultyProfile,
) -> Optional[Player]:
    opponents = [
        other
        for other in engine.players
        if other.player_id != player.player_id and _valid_hand_positions(other)
    ]
    if not opponents:
        return None
    return min(
        opponents,
        key=lambda other: (
            _estimate_opponent_score(player, other, unknown_value, profile),
            other.total_score,
        ),
    )


def _best_swap_target(
    engine,
    player: Player,
    unknown_value: float,
    profile: DifficultyProfile,
) -> Optional[Tuple[Player, int, float]]:
    choices: List[Tuple[Player, int, float]] = []
    for target in engine.players:
        if target.player_id == player.player_id:
            continue
        known = player.ai_known_opponents.get(target.player_id, {}) if profile.use_opponent_memory else {}
        for position in _valid_hand_positions(target):
            value = float(known[position]) if position in known else unknown_value
            choices.append((target, position, value))
    if not choices:
        return None
    best_value = min(choice[2] for choice in choices)
    best = [choice for choice in choices if choice[2] == best_value]
    return random.choice(best)


def _valid_hand_positions(player: Player) -> List[int]:
    return [position for position, card in enumerate(player.hand) if card is not None]


def _known_positions(player: Player) -> List[int]:
    return [
        position
        for position in _valid_hand_positions(player)
        if position < len(player.hand_known) and player.hand_known[position]
    ]


def _unknown_own_positions(player: Player) -> List[int]:
    known = set(_known_positions(player))
    return [position for position in _valid_hand_positions(player) if position not in known]


def _own_position_value(player: Player, position: int, unknown_value: float) -> float:
    if position < len(player.hand_known) and player.hand_known[position]:
        return float(player.hand[position].value)
    return unknown_value


def _known_card_ratio(player: Player) -> float:
    positions = _valid_hand_positions(player)
    return len(_known_positions(player)) / len(positions) if positions else 1.0


def _known_matching_groups(player: Player) -> Iterable[Tuple[List[int], int]]:
    by_value: Dict[int, List[int]] = {}
    for position in _known_positions(player):
        value = player.hand[position].value
        by_value.setdefault(value, []).append(position)
    for value, positions in by_value.items():
        if len(positions) >= 2:
            yield sorted(positions), value
