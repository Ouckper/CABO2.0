import uuid
from typing import Any, Dict, List, Optional, Tuple

from .game_recorder import GameRecorder, card_to_dict, deck_state, player_full_state
from .models import Card, Deck, GamePhase, Player, SkillType, create_deck
from .scoring import RoundResult, score_round


Message = Tuple[Optional[str], Dict[str, Any]]
"""A message is (target_player_id_or_None_for_broadcast, data_dict)."""


class GameEngine:
    def __init__(self, record_dir: str = "records", recorder_auto_flush: bool = True):
        self.record_dir = record_dir
        self.recorder_auto_flush = recorder_auto_flush
        self.players: List[Player] = []
        self.deck: Optional[Deck] = None
        self.discard_pile: List[Card] = []
        self.phase: GamePhase = GamePhase.WAITING
        self.current_player_idx: int = 0
        self.round_number: int = 1
        self.turn_number: int = 0
        self.cabo_caller_idx: Optional[int] = None
        self.extra_turn_queue: List[int] = []
        self.pending_drawn_card: Optional[Card] = None
        self.pending_from_discard: bool = False
        self._round_start_player_idx: int = 0
        self._ready_players: set = set()
        self.recorder: Optional[GameRecorder] = None
        self.last_record_path: Optional[str] = None

    # ── player management ──────────────────────────────────────

    def add_player(self, name: str, player_key: str = "") -> Optional[Player]:
        if self.phase != GamePhase.WAITING:
            return None
        if len(self.players) >= 4:
            return None
        player_id = str(uuid.uuid4())[:8]
        player = Player(
            player_id=player_id,
            name=name,
            seat=len(self.players),
            player_key=player_key or player_id,
        )
        self.players.append(player)
        return player

    def add_ai_player(self, name: str, difficulty=None, player_key: str = "") -> Optional[Player]:
        player = self.add_player(name, player_key=player_key)
        if player is not None:
            player.is_ai = True
            if difficulty is not None:
                player.ai_difficulty = difficulty
        return player

    def remove_latest_ai(self) -> Optional[Player]:
        if self.phase != GamePhase.WAITING:
            return None
        ai_players = [p for p in self.players if p.is_ai]
        if not ai_players:
            return None

        target = max(ai_players, key=lambda p: p.seat)
        self.players.remove(target)
        self._reassign_seats()
        return target

    def clear_ai_players_if_no_humans_in_lobby(self) -> List[str]:
        if self.phase != GamePhase.WAITING:
            return []
        if any(not p.is_ai for p in self.players):
            return []

        ai_names = [p.name for p in self.players if p.is_ai]
        self.players = [p for p in self.players if not p.is_ai]
        self._reassign_seats()
        return ai_names

    def is_lobby_host(self, player_id: Optional[str]) -> bool:
        if not player_id:
            return False
        player = self._find_player(player_id)
        return bool(player and player.seat == 0 and not player.is_ai)

    def reset_to_lobby(self) -> List[Message]:
        """Reset game to lobby, keeping connected players."""
        if self.recorder:
            self.recorder.finish("reset_to_lobby")
            self.recorder = None

        self.phase = GamePhase.WAITING
        self.deck = None
        self.discard_pile = []
        self.current_player_idx = 0
        self.round_number = 1
        self.turn_number = 0
        self.cabo_caller_idx = None
        self.extra_turn_queue = []
        self.pending_drawn_card = None
        self.pending_from_discard = False
        self._round_start_player_idx = 0
        self._ready_players = set()

        for p in self.players:
            p.hand = []
            p.hand_known = []
            p.ai_known_opponents = {}
            p.total_score = 0
            p.hundred_reset_used = False
            p.hand_visible = {}

        players_info = [
            {"player_id": p.player_id, "name": p.name, "seat": p.seat,
             "total_score": 0}
            for p in self.players
        ]
        return [(None, {"type": "lobby_reset", "players": players_info,
                        "player_count": len(self.players)})]

    def remove_player(self, player_id: str) -> Optional[Player]:
        if self.phase == GamePhase.WAITING:
            for p in self.players:
                if p.player_id == player_id:
                    self.players.remove(p)
                    self._reassign_seats()
                    return p
        else:
            # In game: mark disconnected
            for p in self.players:
                if p.player_id == player_id:
                    p.connected = False
                    return p
        return None

    def can_start(self) -> bool:
        return 2 <= len(self.players) <= 4 and self.phase == GamePhase.WAITING

    # ── game lifecycle ─────────────────────────────────────────

    def start_game(self) -> List[Message]:
        if not self.can_start():
            return [(None, {"type": "error", "message": "Need 2-4 players to start"})]
        self.recorder = GameRecorder(self.record_dir, auto_flush=self.recorder_auto_flush)
        self.last_record_path = str(self.recorder.path)
        self._record_event("game_start", {
            "players": [self._player_record_identity(p) for p in self.players],
            "player_count": len(self.players),
        })
        self.phase = GamePhase.ROUND_START
        return self.start_round()

    def start_round(self) -> List[Message]:
        self.deck = create_deck()
        initial_deck = deck_state(self.deck.cards)
        self.discard_pile = []
        self.cabo_caller_idx = None
        self.extra_turn_queue = []
        self.pending_drawn_card = None
        self.pending_from_discard = False

        # Reset round state
        for p in self.players:
            p.hand = [None, None, None, None]
            p.hand_known = [False, False, False, False]
            p.ai_known_opponents = {}

        # Deal 4 cards to each player
        for p in self.players:
            for i in range(4):
                p.hand[i] = self.deck.draw()

        # No initial discard flip - discard pile starts empty

        # Rotate starting player each round
        self.current_player_idx = self._round_start_player_idx % len(self.players)
        self._round_start_player_idx += 1

        self.phase = GamePhase.PLAYER_TURN
        self._record_event("round_start", {
            "round_number": self.round_number,
            "initial_deck": initial_deck,
            "current_player_id": self.players[self.current_player_idx].player_id,
            "current_player_seat": self.players[self.current_player_idx].seat,
            "players": [player_full_state(p) for p in self.players],
        })

        messages: List[Message] = []

        # Send game_start or round_start
        players_info = [
            {"player_id": p.player_id, "name": p.name, "seat": p.seat,
             "total_score": p.total_score}
            for p in self.players
        ]
        messages.append((None, {
            "type": "round_start",
            "round_number": self.round_number,
            "players": players_info,
            "deck_count": self.deck.count,
            "discard_top": self.discard_pile[-1].value if self.discard_pile else None,
        }))

        # Send initial peeks (outer two cards) - client shows briefly then hides
        for p in self.players:
            p.hand_known[0] = True
            p.hand_known[3] = True
            messages.append((p.player_id, {
                "type": "initial_peek",
                "positions": [0, 3],
                "values": [p.hand[0].value, p.hand[3].value],
            }))

        # Send turn start
        messages.append((None, {
            "type": "turn_start",
            "player_seat": self.players[self.current_player_idx].seat,
            "player_name": self.players[self.current_player_idx].name,
        }))

        # Send available actions to current player
        cp = self.players[self.current_player_idx]
        messages.append((cp.player_id, self._available_actions(cp)))

        return messages

    # ── action dispatching ─────────────────────────────────────

    def process_action(self, player_id: str, action: Dict[str, Any]) -> List[Message]:
        """Main entry: receive an action dict from a client, return messages to send."""
        atype = action.get("type")

        # Find player
        try:
            player = next(p for p in self.players if p.player_id == player_id)
        except StopIteration:
            return [(player_id, {"type": "error", "message": "Unknown player"})]

        action_event = {
            "player_id": player_id,
            "player_name": player.name,
            "player_seat": player.seat,
            "action": dict(action),
        }

        if atype == "action":
            messages = self._handle_turn_action(player, action)
        elif atype == "swap":
            messages = self._handle_swap(player, action)
        elif atype == "match":
            messages = self._handle_match(player, action)
        elif atype == "discard_skill":
            messages = self._handle_discard_skill(player, action)
        elif atype == "discard":
            messages = self._handle_discard(player, action)
        else:
            messages = [(player_id, {"type": "error", "message": f"Unknown action: {atype}"})]

        action_event["messages"] = self._serialize_messages(messages)
        self._record_event("player_action", action_event)
        return messages

    # ── turn actions ───────────────────────────────────────────

    def _handle_turn_action(self, player: Player, action: Dict) -> List[Message]:
        if not self._is_current_player(player):
            return [(player.player_id, {"type": "error", "message": "Not your turn"})]

        choice = action.get("action")
        if choice == "draw":
            return self._handle_draw(player)
        elif choice == "take_discard":
            return self._handle_take_discard(player)
        elif choice == "call_cabo":
            return self._handle_call_cabo(player)
        else:
            return [(player.player_id, {"type": "error", "message": f"Invalid action: {choice}"})]

    def _try_reshuffle(self) -> Optional[List[Message]]:
        """If deck is empty, reshuffle discard pile into new deck. Returns None if deck OK, messages if reshuffled, or _end_round messages if not enough cards."""
        if not self.deck.is_empty:
            return None
        if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED):
            return None  # Round already ended via another path
        if len(self.discard_pile) < 2:
            return self._end_round()

        keep = [self.discard_pile.pop()]
        cards_to_shuffle = list(self.discard_pile)
        self.discard_pile = keep
        import random
        random.shuffle(cards_to_shuffle)
        self.deck.cards = cards_to_shuffle
        self._record_event("deck_reshuffled", {
            "kept_discard_top": card_to_dict(keep[0]),
            "new_deck": deck_state(self.deck.cards),
        })

        return [(None, {
            "type": "deck_reshuffled",
            "new_discard_top": keep[0].value,
            "deck_count": self.deck.count,
        })]

    def _handle_draw(self, player: Player) -> List[Message]:
        reshuffle = self._try_reshuffle()
        if reshuffle is not None:
            if self.deck.is_empty:
                return reshuffle
            messages = list(reshuffle)
        else:
            messages = []

        card = self.deck.draw()
        self.pending_drawn_card = card
        self.pending_from_discard = False

        msg = {"type": "card_drawn", "value": card.value}
        if card.has_skill:
            msg["skill"] = card.skill.value
        messages.append((player.player_id, msg))

        messages.append((None, {"type": "action_log", "text": f"{player.name} 摸了一张牌"}))

        options = ["swap", "match", "discard"]
        if card.has_skill:
            options.insert(2, "discard_skill")
        messages.append((player.player_id, {
            "type": "decision_needed",
            "options": options,
        }))
        return messages

    def _handle_take_discard(self, player: Player) -> List[Message]:
        if not self.discard_pile:
            return [(player.player_id, {"type": "error", "message": "Discard pile is empty"})]

        card = self.discard_pile.pop()
        self.pending_drawn_card = card
        self.pending_from_discard = True

        return [(None, {"type": "action_log", "text": f"{player.name} 从弃牌堆拿了点数{card.value}"}),
                (player.player_id, {
            "type": "card_taken",
            "value": card.value,
        }), (player.player_id, {
            "type": "decision_needed",
            "options": ["swap", "match"],
        })]

    def _handle_call_cabo(self, player: Player) -> List[Message]:
        self.phase = GamePhase.CABO_CALLED
        self.cabo_caller_idx = self.current_player_idx

        messages: List[Message] = []
        messages.append((None, {"type": "action_log", "text": f"{player.name} 叫了 CABO！"}))
        messages.append((None, {
            "type": "cabo_called",
            "caller_name": player.name,
            "caller_seat": player.seat,
        }))

        # Build extra turn queue: all other players in seat order after caller
        n = len(self.players)
        self.extra_turn_queue = [
            (self.current_player_idx + 1 + i) % n
            for i in range(n - 1)
        ]

        # Give first extra turn
        messages.extend(self._start_extra_turn())
        return messages

    # ── decision actions (after drawing a card) ────────────────

    def _handle_swap(self, player: Player, action: Dict) -> List[Message]:
        if not self._is_current_player(player):
            return [(player.player_id, {"type": "error", "message": "Not your turn"})]
        if self.pending_drawn_card is None:
            return [(player.player_id, {"type": "error", "message": "No card drawn to swap"})]

        position = action.get("position")
        if position is None or position < 0 or position >= len(player.hand):
            return [(player.player_id, {"type": "error", "message": f"Invalid position: {position}"})]
        if player.hand[position] is None:
            return [(player.player_id, {"type": "error", "message": "No card at that position"})]

        old_card = player.hand[position]
        new_card = self.pending_drawn_card

        self._invalidate_ai_knowledge(player.player_id, [position])
        player.hand[position] = new_card
        player.hand_known[position] = True  # Player saw the drawn card
        self.discard_pile.append(old_card)
        self.pending_drawn_card = None
        self.pending_from_discard = False

        messages: List[Message] = []
        messages.append((None, {
            "type": "action_log",
            "text": f"{player.name} 将摸到的{new_card.value}换入位置{position+1}，原牌{old_card.value}进入弃牌堆",
        }))
        messages.append((None, {"type": "card_flash", "player_id": player.player_id, "positions": [position]}))
        messages.append((player.player_id, {
            "type": "swap_done",
            "position": position,
            "old_value": old_card.value,
            "new_value": new_card.value,
        }))
        # Update discard top for all
        messages.append((None, {
            "type": "discard_update",
            "discard_top": old_card.value,
            "deck_count": self.deck.count,
        }))
        messages.extend(self._advance_turn())
        return messages

    def _handle_match(self, player: Player, action: Dict) -> List[Message]:
        if not self._is_current_player(player):
            return [(player.player_id, {"type": "error", "message": "Not your turn"})]
        if self.pending_drawn_card is None:
            return [(player.player_id, {"type": "error", "message": "No card drawn to match"})]

        positions: List[int] = action.get("positions", [])
        if len(positions) < 2:
            return [(player.player_id, {"type": "error", "message": "Need at least 2 positions to match"})]
        if len(set(positions)) != len(positions):
            return [(player.player_id, {"type": "error", "message": "Duplicate positions are not allowed"})]
        if not all(self._is_valid_hand_position(player, p) for p in positions):
            return [(player.player_id, {"type": "error", "message": "Invalid positions"})]

        # Verify all positions have valid cards
        if any(player.hand[p] is None for p in positions):
            return [(player.player_id, {"type": "error", "message": "Invalid positions"})]
        values = [player.hand[p].value for p in positions]

        messages: List[Message] = []
        all_same = len(set(values)) == 1

        if all_same:
            # SUCCESS: selected cards are the same value
            # Discard matched cards, place drawn card in first matched slot
            match_value = values[0]
            drawn_card = self.pending_drawn_card
            self._invalidate_ai_knowledge(player.player_id, positions)
            for p in positions:
                discarded = player.remove_card(p)
                self.discard_pile.append(discarded)
            first_pos = positions[0]
            player.hand[first_pos] = drawn_card
            player.hand_known[first_pos] = True  # Player saw the drawn card

            self.pending_drawn_card = None
            self.pending_from_discard = False

            pos_str = ",".join(str(p+1) for p in positions)
            messages.append((None, {"type": "action_log", "text": f"{player.name} 配对成功（位置{pos_str}）"}))
            messages.append((None, {"type": "card_flash", "player_id": player.player_id, "positions": positions}))
            messages.append((player.player_id, {
                "type": "match_result",
                "success": True,
                "positions": positions,
                "first_position": first_pos,
                "kept_value": drawn_card.value,
                "hand_size": sum(1 for c in player.hand if c is not None),
            }))
            messages.append((None, {
                "type": "discard_update",
                "discard_top": self.discard_pile[-1].value if self.discard_pile else None,
                "deck_count": self.deck.count,
            }))
            messages.append((None, {
                "type": "hand_size_changed",
                "player_id": player.player_id,
                "hand_size": sum(1 for c in player.hand if c is not None),
                "empty_positions": [i for i, c in enumerate(player.hand) if c is None],
            }))
        else:
            # FAILURE: selected cards have different values
            # Draw penalty card BLIND, discard the originally drawn card
            self.discard_pile.append(self.pending_drawn_card)
            self.pending_drawn_card = None
            self.pending_from_discard = False

            penalty_value: Optional[int] = None
            penalty_position: Optional[int] = None
            round_ended = False
            if self.deck.is_empty:
                reshuffle = self._try_reshuffle()
                if reshuffle is not None:
                    messages.extend(reshuffle)
                    if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED):
                        round_ended = True
            if not round_ended and not self.deck.is_empty:
                penalty = self.deck.draw()
                penalty_position = player.add_card(penalty)
                player.hand_known[penalty_position] = False  # Blind draw
                self._invalidate_ai_knowledge(player.player_id, [penalty_position])
                penalty_value = penalty.value
            else:
                penalty_position = None

            if not round_ended:
                messages.append((None, {"type": "action_log", "text": f"{player.name} 配对失败，获得惩罚牌"}))
                if penalty_position is not None:
                    messages.append((None, {"type": "card_flash", "player_id": player.player_id, "positions": [penalty_position]}))
                messages.append((player.player_id, {
                    "type": "match_result",
                    "success": False,
                    "positions": positions,
                    "penalty_value": penalty_value,
                    "penalty_position": penalty_position,
                    "hand_size": sum(1 for c in player.hand if c is not None),
                }))
                messages.append((None, {
                    "type": "discard_update",
                    "discard_top": self.discard_pile[-1].value if self.discard_pile else None,
                    "deck_count": self.deck.count,
                }))
                messages.append((None, {
                    "type": "hand_size_changed",
                    "player_id": player.player_id,
                    "hand_size": sum(1 for c in player.hand if c is not None),
                    "empty_positions": [i for i, c in enumerate(player.hand) if c is None],
                }))

        # Check if deck empty after match (skip if round already ended)
        if self.phase in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) and self.deck.is_empty:
            reshuffle = self._try_reshuffle()
            if reshuffle is not None:
                messages.extend(reshuffle)
        if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) or self.deck.is_empty:
            return messages
        messages.extend(self._advance_turn())
        return messages

    def _handle_discard_skill(self, player: Player, action: Dict) -> List[Message]:
        if not self._is_current_player(player):
            return [(player.player_id, {"type": "error", "message": "Not your turn"})]
        if self.pending_drawn_card is None:
            return [(player.player_id, {"type": "error", "message": "No card drawn"})]
        if self.pending_from_discard:
            return [(player.player_id, {"type": "error", "message": "Skills only work from draw pile"})]
        if not self.pending_drawn_card.has_skill:
            return [(player.player_id, {"type": "error", "message": "Drawn card has no skill"})]

        skill = self.pending_drawn_card.skill

        # Validate BEFORE consuming the card
        if skill == SkillType.PEEK:
            pos = action.get("target_position")
            if not self._is_valid_hand_position(player, pos):
                return [(player.player_id, {"type": "error", "message": "Invalid position for peek"})]
            if player.hand[pos] is None:
                return [(player.player_id, {"type": "error", "message": "No card at that position"})]

        elif skill == SkillType.SPY:
            target_id = action.get("target_player_id")
            pos = action.get("target_position")
            target = self._find_player(target_id)
            if not target:
                return [(player.player_id, {"type": "error", "message": "Target player not found"})]
            if not self._is_valid_hand_position(target, pos) or target.hand[pos] is None:
                return [(player.player_id, {"type": "error", "message": "Invalid target position"})]
            if player.is_ai:
                player.ai_known_opponents.setdefault(target_id, {})[pos] = target.hand[pos].value

        elif skill == SkillType.SWAP:
            target_id = action.get("target_player_id")
            my_pos = action.get("my_position")
            target_pos = action.get("target_position")
            target = self._find_player(target_id)
            if not target:
                return [(player.player_id, {"type": "error", "message": "Target player not found"})]
            if not self._is_valid_hand_position(player, my_pos) or player.hand[my_pos] is None:
                return [(player.player_id, {"type": "error", "message": "Invalid my position"})]
            if not self._is_valid_hand_position(target, target_pos) or target.hand[target_pos] is None:
                return [(player.player_id, {"type": "error", "message": "Invalid target position"})]

        # All validation passed — now consume the card and execute skill
        self.discard_pile.append(self.pending_drawn_card)
        self.pending_drawn_card = None
        self.pending_from_discard = False

        messages: List[Message] = []

        if skill == SkillType.PEEK:
            pos = action.get("target_position")
            player.hand_known[pos] = True
            messages.append((None, {"type": "action_log", "text": f"{player.name} 偷看了自己的位置{pos+1}"}))
            messages.append((player.player_id, {
                "type": "peek_result",
                "position": pos,
                "value": player.hand[pos].value,
            }))

        elif skill == SkillType.SPY:
            target_id = action.get("target_player_id")
            pos = action.get("target_position")
            target = self._find_player(target_id)
            messages.append((None, {"type": "action_log", "text": f"{player.name} 侦察了{target.name}的一张牌"}))
            messages.append((player.player_id, {
                "type": "spy_result",
                "target_player_id": target_id,
                "target_player_name": target.name,
                "position": pos,
                "value": target.hand[pos].value,
            }))

        elif skill == SkillType.SWAP:
            target_id = action.get("target_player_id")
            my_pos = action.get("my_position")
            target_pos = action.get("target_position")
            target = self._find_player(target_id)

            my_card = player.hand[my_pos]
            target_card = target.hand[target_pos]
            self._invalidate_ai_knowledge(player.player_id, [my_pos])
            self._invalidate_ai_knowledge(target.player_id, [target_pos])
            player.hand[my_pos] = target_card
            target.hand[target_pos] = my_card
            player.hand_known[my_pos] = False
            target.hand_known[target_pos] = False

            messages.append((None, {
                "type": "action_log",
                "text": (
                    f"{player.name} 与{target.name}盲交换："
                    f"{player.name}位置{my_pos+1} <-> {target.name}位置{target_pos+1}"
                ),
            }))
            messages.append((None, {"type": "card_flash", "player_id": player.player_id, "positions": [my_pos]}))
            messages.append((None, {"type": "card_flash", "player_id": target.player_id, "positions": [target_pos]}))
            messages.append((player.player_id, {
                "type": "swap_skill_done",
                "my_position": my_pos,
                "swapped_with": target.name,
            }))
            messages.append((target.player_id, {
                "type": "swap_skill_notify",
                "your_position": target_pos,
                "swapped_with": player.name,
            }))

        messages.append((None, {
            "type": "discard_update",
            "discard_top": self.discard_pile[-1].value if self.discard_pile else None,
            "deck_count": self.deck.count,
        }))

        if self.phase in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) and self.deck.is_empty:
            reshuffle = self._try_reshuffle()
            if reshuffle is not None:
                messages.extend(reshuffle)
        if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) or self.deck.is_empty:
            return messages
        messages.extend(self._advance_turn())
        return messages

    def _handle_discard(self, player: Player, action: Dict) -> List[Message]:
        if not self._is_current_player(player):
            return [(player.player_id, {"type": "error", "message": "Not your turn"})]
        if self.pending_drawn_card is None:
            return [(player.player_id, {"type": "error", "message": "No card drawn to discard"})]

        self.discard_pile.append(self.pending_drawn_card)
        discarded_value = self.pending_drawn_card.value
        self.pending_drawn_card = None
        self.pending_from_discard = False

        messages: List[Message] = [(None, {"type": "action_log", "text": f"{player.name} 弃掉了摸到的牌（点数{discarded_value}）"}), (None, {
            "type": "discard_update",
            "discard_top": self.discard_pile[-1].value if self.discard_pile else None,
            "deck_count": self.deck.count,
        })]

        if self.phase in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) and self.deck.is_empty:
            reshuffle = self._try_reshuffle()
            if reshuffle is not None:
                messages.extend(reshuffle)
        if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED) or self.deck.is_empty:
            return messages
        messages.extend(self._advance_turn())
        return messages

    # ── turn management ────────────────────────────────────────

    def _advance_turn(self) -> List[Message]:
        if self.phase == GamePhase.CABO_CALLED:
            return self._advance_extra_turn()
        return self._advance_normal_turn()

    def _advance_normal_turn(self) -> List[Message]:
        self.current_player_idx = (self.current_player_idx + 1) % len(self.players)
        self.turn_number += 1
        cp = self.players[self.current_player_idx]
        return [
            (None, {
                "type": "turn_start",
                "player_seat": cp.seat,
                "player_name": cp.name,
            }),
            (cp.player_id, self._available_actions(cp)),
        ]

    def _advance_extra_turn(self) -> List[Message]:
        if not self.extra_turn_queue:
            return self._end_round()

        next_idx = self.extra_turn_queue.pop(0)
        self.current_player_idx = next_idx
        cp = self.players[next_idx]
        return [
            (None, {
                "type": "extra_turn",
                "player_seat": cp.seat,
                "player_name": cp.name,
            }),
            (cp.player_id, self._available_actions(cp)),
        ]

    def _start_extra_turn(self) -> List[Message]:
        if not self.extra_turn_queue:
            return self._end_round()
        next_idx = self.extra_turn_queue.pop(0)
        self.current_player_idx = next_idx
        cp = self.players[next_idx]
        return [
            (None, {
                "type": "extra_turn",
                "player_seat": cp.seat,
                "player_name": cp.name,
            }),
            (cp.player_id, self._available_actions(cp)),
        ]

    def _end_round(self) -> List[Message]:
        self.phase = GamePhase.ROUND_SCORING
        self._ready_players: set = set()
        cabo_called = self.cabo_caller_idx is not None
        cabo_caller_id = self.players[self.cabo_caller_idx].player_id if cabo_called else None

        result: RoundResult = score_round(self.players, cabo_called, cabo_caller_id)

        # Check if game ends
        if any(nt > 100 for nt in result.new_totals.values()):
            self.phase = GamePhase.GAME_OVER

        messages: List[Message] = []

        # Send round_end with full details
        scores_detail = []
        for p in self.players:
            scores_detail.append({
                "player_id": p.player_id,
                "name": p.name,
                "hand_values": p.hand_values(),
                "round_score": result.round_scores[p.player_id],
                "total_score": result.new_totals[p.player_id],
            })

        messages.append((None, {
            "type": "round_end",
            "round_number": self.round_number,
            "scores": scores_detail,
            "cabo_caller_id": result.cabo_caller_id,
            "cabo_success": result.cabo_success,
            "kamikaze_player_id": result.kamikaze_player_id,
            "hundred_reset_players": result.hundred_reset_players,
        }))
        self._record_event("round_end", {
            "round_number": self.round_number,
            "scores": scores_detail,
            "cabo_caller_id": result.cabo_caller_id,
            "cabo_success": result.cabo_success,
            "kamikaze_player_id": result.kamikaze_player_id,
            "hundred_reset_players": result.hundred_reset_players,
        })

        if self.phase == GamePhase.GAME_OVER:
            winner = min(self.players, key=lambda p: p.total_score)
            game_over_message = {
                "type": "game_over",
                "final_scores": [
                    {"player_id": p.player_id, "name": p.name, "total_score": p.total_score}
                    for p in self.players
                ],
                "winner_id": winner.player_id,
                "winner_name": winner.name,
            }
            messages.append((None, game_over_message))
            self._record_event("game_over", game_over_message)
            if self.recorder:
                self.recorder.finish("completed")
                self.last_record_path = str(self.recorder.path)
                self.recorder = None

        return messages

    def confirm_round(self, player_id: str) -> List[Message]:
        if self.phase != GamePhase.ROUND_SCORING:
            return [(player_id, {"type": "error", "message": "Not in scoring phase"})]

        self._ready_players.add(player_id)
        human_players = [p for p in self.players if p.connected and not p.is_ai]
        all_ready = all(p.player_id in self._ready_players for p in human_players)

        if all_ready:
            self.round_number += 1
            return self.start_round()
        return []

    def finish_recording(self, status: str) -> None:
        if self.recorder:
            self.recorder.finish(status)
            self.last_record_path = str(self.recorder.path)
            self.recorder = None

    # ── helpers ────────────────────────────────────────────────

    def _is_current_player(self, player: Player) -> bool:
        if self.phase not in (GamePhase.PLAYER_TURN, GamePhase.CABO_CALLED):
            return False
        cp = self.players[self.current_player_idx]
        return cp.player_id == player.player_id

    def _find_player(self, player_id: str) -> Optional[Player]:
        for p in self.players:
            if p.player_id == player_id:
                return p
        return None

    def _reassign_seats(self) -> None:
        for i, player in enumerate(self.players):
            player.seat = i

    def _is_valid_hand_position(self, player: Player, position: Any) -> bool:
        return isinstance(position, int) and 0 <= position < len(player.hand)

    def _invalidate_ai_knowledge(self, target_player_id: str, positions: List[int]) -> None:
        for observer in self.players:
            known = observer.ai_known_opponents.get(target_player_id)
            if not known:
                continue
            for position in positions:
                known.pop(position, None)
            if not known:
                observer.ai_known_opponents.pop(target_player_id, None)

    def _available_actions(self, player: Player) -> Dict[str, Any]:
        actions = []
        if self.phase == GamePhase.CABO_CALLED:
            # Extra turn: can't call CABO
            actions = ["draw"]
            if self.discard_pile:
                actions.append("take_discard")
        else:
            actions = ["draw"]
            if self.discard_pile:
                actions.append("take_discard")
            actions.append("call_cabo")

        return {
            "type": "available_actions",
            "actions": actions,
        }

    def _snapshot_state(self, include_deck_order: bool = False) -> Dict[str, Any]:
        state = {
            "phase": self.phase.value,
            "round_number": self.round_number,
            "turn_number": self.turn_number,
            "current_player_idx": self.current_player_idx,
            "current_player_id": (
                self.players[self.current_player_idx].player_id
                if self.players and 0 <= self.current_player_idx < len(self.players)
                else None
            ),
            "cabo_caller_idx": self.cabo_caller_idx,
            "cabo_caller_id": (
                self.players[self.cabo_caller_idx].player_id
                if self.cabo_caller_idx is not None and 0 <= self.cabo_caller_idx < len(self.players)
                else None
            ),
            "extra_turn_queue": list(self.extra_turn_queue),
            "pending_drawn_card": card_to_dict(self.pending_drawn_card),
            "pending_from_discard": self.pending_from_discard,
            "deck_count": self.deck.count if self.deck else 0,
            "discard_pile": deck_state(self.discard_pile),
            "players": [player_full_state(p) for p in self.players],
        }
        if include_deck_order:
            state["deck"] = deck_state(self.deck.cards) if self.deck else []
        return state

    def _serialize_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        return [
            {
                "target_player_id": target_id,
                "message": dict(message),
            }
            for target_id, message in messages
        ]

    def _record_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        if self.recorder:
            self.recorder.append_event(event_type, payload)

    def _player_record_identity(self, player: Player) -> Dict[str, Any]:
        return {
            "player_id": player.player_id,
            "player_key": player.player_key or player.player_id,
            "name": player.name,
            "seat": player.seat,
            "is_ai": player.is_ai,
            "ai_difficulty": player.ai_difficulty.value if player.is_ai else None,
        }
