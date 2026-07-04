"""Replay state reconstructed from a server game record."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ReplayPlayer:
    player_id: str
    name: str
    seat: int
    ai_difficulty: Optional[str] = None
    hand: List[Optional[int]] = field(default_factory=list)
    total_score: int = 0


@dataclass
class ReplaySnapshot:
    event_index: int
    event_type: str
    round_number: int
    players: Dict[str, ReplayPlayer]
    current_player_id: str = ""
    current_player_name: str = ""
    deck_count: int = 0
    discard_top: Optional[int] = None
    drawn_card: Optional[int] = None
    status_text: str = ""
    action_log: List[str] = field(default_factory=list)
    round_scores: List[Dict[str, Any]] = field(default_factory=list)


class ReplayTimeline:
    def __init__(self, record_path: str):
        self.record_path = Path(record_path)
        with self.record_path.open("r", encoding="utf-8") as f:
            self.record = json.load(f)
        self.events = self.record.get("events", [])
        self.snapshots = self._build_snapshots()

    def _build_snapshots(self) -> List[ReplaySnapshot]:
        state = ReplayRuntimeState()
        snapshots: List[ReplaySnapshot] = []
        for event in self.events:
            etype = event.get("type", "")
            payload = event.get("payload", {})
            state.apply_event(etype, payload)
            snapshots.append(state.snapshot(event.get("index", len(snapshots)), etype))
        return snapshots


class ReplayRuntimeState:
    def __init__(self):
        self.players: Dict[str, ReplayPlayer] = {}
        self.round_number = 0
        self.current_player_id = ""
        self.current_player_name = ""
        self.deck_count = 0
        self.discard_top: Optional[int] = None
        self.drawn_card: Optional[int] = None
        self.status_text = ""
        self.action_log: List[str] = []
        self.round_scores: List[Dict[str, Any]] = []

    def apply_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        if event_type == "game_start":
            self.players = {}
            for item in payload.get("players", []):
                player = ReplayPlayer(
                    player_id=item.get("player_id", ""),
                    name=item.get("name", ""),
                    seat=int(item.get("seat", 0)),
                    ai_difficulty=item.get("ai_difficulty"),
                    hand=[],
                    total_score=0,
                )
                self.players[player.player_id] = player
            self.status_text = "Game started"
        elif event_type == "round_start":
            self.round_number = int(payload.get("round_number", self.round_number))
            self.current_player_id = payload.get("current_player_id", "")
            self.deck_count = max(0, len(payload.get("initial_deck", [])) - 4 * len(payload.get("players", [])))
            self.discard_top = None
            self.drawn_card = None
            self.round_scores = []
            for item in payload.get("players", []):
                player_id = item.get("player_id", "")
                player = self.players.get(player_id)
                if not player:
                    continue
                player.hand = [_card_value(card) for card in item.get("hand", [])]
                player.total_score = int(item.get("total_score", player.total_score))
                if player_id == self.current_player_id:
                    self.current_player_name = player.name
            self.status_text = f"Round {self.round_number} started"
        elif event_type == "player_action":
            self._apply_player_action(payload)
        elif event_type == "round_end":
            self._apply_round_end(payload)
        elif event_type == "game_over":
            self.status_text = f"Game over: {payload.get('winner_name', '')}"

    def _apply_player_action(self, payload: Dict[str, Any]) -> None:
        player_id = payload.get("player_id", "")
        player = self.players.get(player_id)
        action = payload.get("action", {})
        if player:
            self.status_text = _describe_action(player.name, action)

        for wrapped in payload.get("messages", []):
            msg = wrapped.get("message", {})
            self._apply_message(player_id, msg)

    def _apply_message(self, actor_id: str, msg: Dict[str, Any]) -> None:
        mtype = msg.get("type", "")
        if mtype == "action_log":
            text = msg.get("text", "")
            if text:
                self.action_log.append(text)
                self.action_log = self.action_log[-10:]
        elif mtype == "card_drawn":
            self.drawn_card = msg.get("value")
            self.deck_count = max(0, self.deck_count - 1)
        elif mtype == "card_taken":
            self.drawn_card = msg.get("value")
            self.discard_top = None
        elif mtype == "swap_done":
            player = self.players.get(actor_id)
            pos = int(msg.get("position", -1))
            if player and 0 <= pos < len(player.hand):
                player.hand[pos] = msg.get("new_value")
            self.discard_top = msg.get("old_value")
            self.drawn_card = None
        elif mtype == "match_result":
            self._apply_match_result(actor_id, msg)
            self.drawn_card = None
        elif mtype == "peek_result":
            player = self.players.get(actor_id)
            pos = int(msg.get("position", -1))
            if player and 0 <= pos < len(player.hand):
                player.hand[pos] = msg.get("value")
        elif mtype == "spy_result":
            target = self.players.get(msg.get("target_player_id", ""))
            pos = int(msg.get("position", -1))
            if target and 0 <= pos < len(target.hand):
                target.hand[pos] = msg.get("value")
        elif mtype == "swap_skill_done":
            pass
        elif mtype == "swap_skill_notify":
            pass
        elif mtype == "discard_update":
            self.discard_top = msg.get("discard_top")
            self.deck_count = int(msg.get("deck_count", self.deck_count))
        elif mtype in ("turn_start", "extra_turn"):
            seat = msg.get("player_seat")
            self.current_player_id = _player_id_by_seat(self.players, seat)
            self.current_player_name = msg.get("player_name", "")
        elif mtype == "round_end":
            self._apply_round_end(msg)

    def _apply_match_result(self, player_id: str, msg: Dict[str, Any]) -> None:
        player = self.players.get(player_id)
        if not player:
            return
        if msg.get("success"):
            positions = msg.get("positions", [])
            first = int(msg.get("first_position", positions[0] if positions else 0))
            for pos in positions:
                if 0 <= pos < len(player.hand):
                    player.hand[pos] = None
            if 0 <= first < len(player.hand):
                player.hand[first] = msg.get("kept_value")
        else:
            pos = msg.get("penalty_position")
            if isinstance(pos, int) and msg.get("penalty_value") is not None:
                while len(player.hand) <= pos:
                    player.hand.append(None)
                player.hand[pos] = msg.get("penalty_value")

    def _apply_round_end(self, payload: Dict[str, Any]) -> None:
        self.round_scores = payload.get("scores", [])
        for score in self.round_scores:
            player = self.players.get(score.get("player_id", ""))
            if not player:
                continue
            player.total_score = int(score.get("total_score", player.total_score))
            player.hand = list(score.get("hand_values", player.hand))
        self.status_text = f"Round {payload.get('round_number', self.round_number)} ended"

    def snapshot(self, event_index: int, event_type: str) -> ReplaySnapshot:
        players = {
            player_id: ReplayPlayer(
                player_id=player.player_id,
                name=player.name,
                seat=player.seat,
                ai_difficulty=player.ai_difficulty,
                hand=list(player.hand),
                total_score=player.total_score,
            )
            for player_id, player in self.players.items()
        }
        return ReplaySnapshot(
            event_index=event_index,
            event_type=event_type,
            round_number=self.round_number,
            players=players,
            current_player_id=self.current_player_id,
            current_player_name=self.current_player_name,
            deck_count=self.deck_count,
            discard_top=self.discard_top,
            drawn_card=self.drawn_card,
            status_text=self.status_text,
            action_log=list(self.action_log),
            round_scores=list(self.round_scores),
        )


def _card_value(card: Optional[Dict[str, Any]]) -> Optional[int]:
    if card is None:
        return None
    return card.get("value")


def _player_id_by_seat(players: Dict[str, ReplayPlayer], seat: Any) -> str:
    for player in players.values():
        if player.seat == seat:
            return player.player_id
    return ""


def _describe_action(player_name: str, action: Dict[str, Any]) -> str:
    action_type = action.get("type")
    if action_type == "action":
        return f"{player_name}: {action.get('action')}"
    if action_type == "swap":
        return f"{player_name}: swap position {int(action.get('position', 0)) + 1}"
    if action_type == "match":
        positions = ", ".join(str(pos + 1) for pos in action.get("positions", []))
        return f"{player_name}: match {positions}"
    if action_type == "discard_skill":
        return f"{player_name}: use {action.get('skill')}"
    if action_type == "discard":
        return f"{player_name}: discard drawn card"
    return f"{player_name}: {action_type}"
