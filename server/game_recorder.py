"""Server-side authoritative game recording."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import Card, Player


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def card_to_dict(card: Optional[Card]) -> Optional[Dict[str, Any]]:
    if card is None:
        return None
    return {
        "card_id": card.card_id,
        "value": card.value,
        "skill": card.skill.value if card.skill else None,
    }


def player_public_state(player: Player) -> Dict[str, Any]:
    return {
        "player_id": player.player_id,
        "name": player.name,
        "seat": player.seat,
        "is_ai": player.is_ai,
        "ai_difficulty": player.ai_difficulty.value if player.is_ai else None,
        "connected": player.connected,
        "total_score": player.total_score,
        "hundred_reset_used": player.hundred_reset_used,
    }


def player_full_state(player: Player) -> Dict[str, Any]:
    data = player_public_state(player)
    data.update({
        "hand": [card_to_dict(card) for card in player.hand],
        "hand_known": list(player.hand_known),
    })
    return data


class GameRecorder:
    """Writes a complete authoritative game log as JSON.

    The record contains hidden information such as full hands and deck order.
    It must be treated as server-side data, not normal client-visible state.
    """

    def __init__(self, record_dir: str = "records", auto_flush: bool = True):
        self.record_id = uuid.uuid4().hex[:12]
        self.record_dir = Path(record_dir)
        self.auto_flush = auto_flush
        self.record_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.record_dir / f"game_{self.record_id}.json"
        self.document: Dict[str, Any] = {
            "schema_version": 1,
            "record_id": self.record_id,
            "created_at": utc_now(),
            "ended_at": None,
            "status": "running",
            "events": [],
        }
        if self.auto_flush:
            self.flush()

    def append_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        self.document["events"].append({
            "index": len(self.document["events"]),
            "timestamp": utc_now(),
            "type": event_type,
            "payload": payload,
        })
        if self.auto_flush:
            self.flush()

    def finish(self, status: str = "completed") -> None:
        self.document["status"] = status
        self.document["ended_at"] = utc_now()
        self.flush()

    def flush(self) -> None:
        tmp_path = self.path.with_name(f"{self.path.stem}.{uuid.uuid4().hex}.tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(self.document, f, ensure_ascii=False, separators=(",", ":"))
        last_error = None
        for _ in range(5):
            try:
                tmp_path.replace(self.path)
                return
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.1)
        try:
            tmp_path.unlink(missing_ok=True)
        finally:
            raise last_error


def deck_state(cards: List[Card]) -> List[Dict[str, Any]]:
    return [card_to_dict(card) for card in cards]
