"""Message type constants and JSON helpers for the CABO protocol."""

import json
from typing import Any, Dict

# Client-to-Server message types
C2S_JOIN = "join"
C2S_ADD_AI = "add_ai"
C2S_REMOVE_AI = "remove_ai"
C2S_START_GAME = "start_game"
C2S_READY = "ready"
C2S_BACK_TO_LOBBY = "back_to_lobby"
C2S_ANALYSIS_REQUEST = "analysis_request"
C2S_ACTION = "action"
C2S_SWAP = "swap"
C2S_MATCH = "match"
C2S_DISCARD_SKILL = "discard_skill"
C2S_DISCARD = "discard"

# Server-to-Client message types
S2C_WELCOME = "welcome"
S2C_ERROR = "error"
S2C_PLAYER_JOINED = "player_joined"
S2C_PLAYER_LEFT = "player_left"
S2C_LOBBY_RESET = "lobby_reset"
S2C_ROUND_START = "round_start"
S2C_ROUND_SUMMARY = "round_summary"
S2C_INITIAL_PEEK = "initial_peek"
S2C_TURN_START = "turn_start"
S2C_EXTRA_TURN = "extra_turn"
S2C_AVAILABLE_ACTIONS = "available_actions"
S2C_CARD_DRAWN = "card_drawn"
S2C_CARD_TAKEN = "card_taken"
S2C_DECISION_NEEDED = "decision_needed"
S2C_SWAP_DONE = "swap_done"
S2C_MATCH_RESULT = "match_result"
S2C_PEEK_RESULT = "peek_result"
S2C_SPY_RESULT = "spy_result"
S2C_SWAP_SKILL_DONE = "swap_skill_done"
S2C_SWAP_SKILL_NOTIFY = "swap_skill_notify"
S2C_DISCARD_UPDATE = "discard_update"
S2C_CABO_CALLED = "cabo_called"
S2C_ROUND_END = "round_end"
S2C_GAME_OVER = "game_over"
S2C_HAND_STATE = "hand_state"
S2C_CHAT = "chat"
S2C_ANALYSIS_REPORT = "analysis_report"


def encode(msg: Dict[str, Any]) -> str:
    return json.dumps(msg, ensure_ascii=False)


def decode(raw: str) -> Dict[str, Any]:
    return json.loads(raw)
