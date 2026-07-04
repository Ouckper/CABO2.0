import enum
import random
from dataclasses import dataclass, field
from typing import Dict, Optional, List


class GamePhase(enum.Enum):
    WAITING = "waiting"
    ROUND_START = "round_start"
    PLAYER_TURN = "player_turn"
    CABO_CALLED = "cabo_called"
    ROUND_SCORING = "round_scoring"
    GAME_OVER = "game_over"


class SkillType(enum.Enum):
    PEEK = "peek"
    SPY = "spy"
    SWAP = "swap"


class AIDifficulty(enum.Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXPERT = "expert"


@dataclass
class Card:
    card_id: int
    value: int

    @property
    def skill(self) -> Optional[SkillType]:
        if self.value in (7, 8):
            return SkillType.PEEK
        elif self.value in (9, 10):
            return SkillType.SPY
        elif self.value in (11, 12):
            return SkillType.SWAP
        return None

    @property
    def has_skill(self) -> bool:
        return self.value in (7, 8, 9, 10, 11, 12)


class Deck:
    def __init__(self):
        cards = []
        cid = 0
        for _ in range(2):
            cards.append(Card(card_id=cid, value=0)); cid += 1
        for _ in range(2):
            cards.append(Card(card_id=cid, value=13)); cid += 1
        for val in range(1, 13):
            for _ in range(4):
                cards.append(Card(card_id=cid, value=val)); cid += 1
        self.cards: List[Card] = cards

    def shuffle(self) -> None:
        random.shuffle(self.cards)

    def draw(self) -> Card:
        if not self.cards:
            raise ValueError("Deck is empty")
        return self.cards.pop()

    @property
    def count(self) -> int:
        return len(self.cards)

    @property
    def is_empty(self) -> bool:
        return len(self.cards) == 0


@dataclass
class Player:
    player_id: str
    name: str
    seat: int
    player_key: str = ""
    hand: List[Optional[Card]] = field(default_factory=lambda: [None, None, None, None])
    hand_known: List[bool] = field(default_factory=lambda: [False, False, False, False])
    total_score: int = 0
    hundred_reset_used: bool = False
    connected: bool = True
    is_ai: bool = False
    ai_difficulty: AIDifficulty = AIDifficulty.EASY
    ai_known_opponents: Dict[str, Dict[int, int]] = field(default_factory=dict)

    def sum_hand(self) -> int:
        return sum(c.value for c in self.hand if c is not None)

    def hand_values(self) -> List[Optional[int]]:
        return [c.value if c else None for c in self.hand]

    def hand_empty_slots(self) -> int:
        return sum(1 for c in self.hand if c is None)

    def first_empty_slot(self) -> Optional[int]:
        for i, c in enumerate(self.hand):
            if c is None:
                return i
        return None

    def add_card(self, card: Card) -> int:
        """Add card to first empty slot, or append. Returns the position."""
        idx = self.first_empty_slot()
        if idx is not None:
            self.hand[idx] = card
            return idx
        self.hand.append(card)
        self.hand_known.append(False)
        return len(self.hand) - 1

    def remove_card(self, position: int) -> Card:
        card = self.hand[position]
        self.hand[position] = None
        self.hand_known[position] = False
        return card


def create_deck() -> Deck:
    deck = Deck()
    deck.shuffle()
    return deck
