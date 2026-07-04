"""Client-side mirror of the game state. Updated by incoming server messages."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ClientPlayer:
    player_id: str = ""
    name: str = ""
    seat: int = 0
    is_self: bool = False
    hand_size: int = 4
    hand_empty: set = field(default_factory=set)
    hand_visible: Dict[int, Optional[int]] = field(default_factory=dict)
    total_score: int = 0


@dataclass
class ClientGameState:
    my_player_id: str = ""
    my_seat: int = 0
    players: Dict[int, ClientPlayer] = field(default_factory=dict)
    player_count: int = 0
    phase: str = "waiting"
    round_number: int = 1
    deck_count: int = 52
    discard_top: Optional[int] = None
    current_player_seat: int = -1
    current_player_name: str = ""

    my_hand: List[Optional[int]] = field(default_factory=lambda: [None, None, None, None])
    my_hand_known: List[bool] = field(default_factory=lambda: [False, False, False, False])
    my_empty: set = field(default_factory=set)  # Positions emptied by match success
    # Timed reveal: {position: frames_remaining} — cards shown face-up temporarily
    revealed_positions: Dict[int, int] = field(default_factory=dict)

    # Center card display (when drawing)
    center_card_value: Optional[int] = None
    center_card_skill: Optional[str] = None
    center_card_timer: int = 0

    # Turn state
    my_turn: bool = False
    available_actions: List[str] = field(default_factory=list)
    pending_decision: bool = False
    decision_options: List[str] = field(default_factory=list)
    drawn_card_value: Optional[int] = None
    drawn_card_skill: Optional[str] = None
    drawn_from_discard: bool = False
    selected_positions: List[int] = field(default_factory=list)

    # UI feedback
    notification: str = ""
    error_message: str = ""
    round_scores: List[Dict] = field(default_factory=list)
    game_over: bool = False
    winner_name: str = ""
    final_scores: List[Dict] = field(default_factory=list)
    analysis_report: Dict[str, Any] = field(default_factory=dict)
    analysis_error: str = ""

    # Selection mode
    selecting_target: str = ""
    selecting_other_player_id: str = ""

    # Spy reveal tracking: (player_id, position, value, frames_remaining)
    spy_reveals: List[tuple] = field(default_factory=list)

    # Swap animation
    swap_animation: Optional[Dict] = None  # {my_pos, my_old_val, my_new_val, other_name}

    # Action log: list of (text, frames_remaining) — fades after ~8s
    action_log: List[tuple] = field(default_factory=list)

    # Card flash: {position: frames_remaining} — white flash when card is modified
    card_flashes: Dict[int, int] = field(default_factory=dict)
    # Per-player flash for other players: {player_id: {position: frames_remaining}}
    other_player_flashes: Dict[str, Dict[int, int]] = field(default_factory=dict)

    def tick(self) -> None:
        # Tick revealed positions
        expired = [p for p, t in self.revealed_positions.items() if t <= 0]
        for p in expired:
            del self.revealed_positions[p]
        for p in list(self.revealed_positions.keys()):
            self.revealed_positions[p] -= 1

        # Tick center card display
        if self.center_card_timer > 0:
            self.center_card_timer -= 1
            if self.center_card_timer <= 0:
                self.center_card_value = None
                self.center_card_skill = None

        # Tick spy reveals
        expired_spy = []
        for i, sr in enumerate(self.spy_reveals):
            pid, pos, val, frames = sr
            frames -= 1
            self.spy_reveals[i] = (pid, pos, val, frames)
            if frames <= 0:
                expired_spy.append(i)
                # Remove from hand_visible
                for seat, cp in self.players.items():
                    if cp.player_id == pid:
                        cp.hand_visible.pop(pos, None)
                        break
        for i in reversed(expired_spy):
            self.spy_reveals.pop(i)

        # Tick swap animation
        if self.swap_animation:
            self.swap_animation["timer"] = self.swap_animation.get("timer", 90) - 1
            if self.swap_animation["timer"] <= 0:
                self.swap_animation = None

        # Tick action log
        for i in range(len(self.action_log) - 1, -1, -1):
            text, frames = self.action_log[i]
            frames -= 1
            if frames <= 0:
                self.action_log.pop(i)
            else:
                self.action_log[i] = (text, frames)

        # Tick card flashes (own hand)
        expired = [p for p, t in self.card_flashes.items() if t <= 0]
        for p in expired:
            del self.card_flashes[p]
        for p in list(self.card_flashes.keys()):
            self.card_flashes[p] -= 1

        # Tick other players' card flashes
        for pid in list(self.other_player_flashes.keys()):
            flashes = self.other_player_flashes[pid]
            expired = [p for p, t in flashes.items() if t <= 0]
            for p in expired:
                del flashes[p]
            for p in list(flashes.keys()):
                flashes[p] -= 1
            if not flashes:
                del self.other_player_flashes[pid]

    def reveal_card(self, position: int, frames: int = 180) -> None:
        """Show a card face-up temporarily (default ~6 seconds at 30fps)."""
        self.revealed_positions[position] = frames

    def show_center_card(self, value: int, skill: Optional[str] = None, frames: int = 300) -> None:
        """Show a drawn card in the center of the screen."""
        self.center_card_value = value
        self.center_card_skill = skill
        self.center_card_timer = frames

    def flash_position(self, position: int, frames: int = 45) -> None:
        """Trigger a brief white flash on a card position (~1.5s at 30fps)."""
        self.card_flashes[position] = frames

    def is_position_revealed(self, position: int) -> bool:
        return position in self.revealed_positions and self.revealed_positions[position] > 0

    def apply_message(self, msg: Dict[str, Any]) -> None:
        mtype = msg.get("type", "")
        handler = getattr(self, f"_on_{mtype}", None)
        if handler:
            handler(msg)

    def _on_lobby_reset(self, msg: Dict) -> None:
        """Return to lobby after game over."""
        self.phase = "waiting"
        self.game_over = False
        self.winner_name = ""
        self.final_scores = []
        self.round_number = 1
        self.round_scores = []
        self.deck_count = 52
        self.discard_top = None
        self.my_hand = [None, None, None, None]
        self.my_hand_known = [False, False, False, False]
        self.my_empty = set()
        self.revealed_positions = {}
        self.center_card_value = None
        self.center_card_skill = None
        self.center_card_timer = 0
        self.my_turn = False
        self.available_actions = []
        self.pending_decision = False
        self.decision_options = []
        self.drawn_card_value = None
        self.drawn_card_skill = None
        self.drawn_from_discard = False
        self.selected_positions = []
        self.selecting_target = ""
        self.spy_reveals = []
        self.swap_animation = None
        self.action_log = []
        self.other_player_flashes = {}
        self.card_flashes = {}
        self.notification = "已返回大厅"
        self.error_message = ""
        self.player_count = msg.get("player_count", 0)

        self.players = {}
        for pdata in msg.get("players", []):
            cp = ClientPlayer(
                player_id=pdata["player_id"],
                name=pdata["name"],
                seat=pdata["seat"],
                is_self=(pdata["player_id"] == self.my_player_id),
                hand_size=4,
                hand_empty=set(),
                total_score=pdata.get("total_score", 0),
            )
            self.players[pdata["seat"]] = cp

    def _on_welcome(self, msg: Dict) -> None:
        self.my_player_id = msg["player_id"]
        self.my_seat = msg["seat"]

    def _on_player_joined(self, msg: Dict) -> None:
        self.player_count = msg["player_count"]
        self.notification = f"{msg['player_name']} 加入了房间 ({self.player_count}/4)"

    def _on_player_left(self, msg: Dict) -> None:
        self.player_count = msg["player_count"]
        self.notification = f"{msg['player_name']} 离开了房间"

    def _on_round_start(self, msg: Dict) -> None:
        self.round_number = msg["round_number"]
        self.deck_count = msg["deck_count"]
        self.discard_top = msg["discard_top"]
        self.phase = "playing"
        self.game_over = False
        self.my_hand = [None, None, None, None]
        self.my_hand_known = [False, False, False, False]
        self.my_empty = set()
        self.revealed_positions = {}
        self.center_card_value = None
        self.center_card_skill = None
        self.center_card_timer = 0
        self.pending_decision = False
        self.drawn_card_value = None
        self.drawn_card_skill = None
        self.drawn_from_discard = False
        self.selected_positions = []
        self.selecting_target = ""
        self.spy_reveals = []
        self.swap_animation = None
        self.action_log = []
        self.other_player_flashes = {}
        self.card_flashes = {}
        self.error_message = ""
        self.notification = f"第 {self.round_number} 局开始！记住外侧两张牌"

        self.players = {}
        for pdata in msg["players"]:
            cp = ClientPlayer(
                player_id=pdata["player_id"],
                name=pdata["name"],
                seat=pdata["seat"],
                is_self=(pdata["player_id"] == self.my_player_id),
                hand_size=4,
                hand_empty=set(),
                total_score=pdata.get("total_score", 0),
            )
            self.players[pdata["seat"]] = cp

    def _on_initial_peek(self, msg: Dict) -> None:
        positions = msg["positions"]
        values = msg["values"]
        for pos, val in zip(positions, values):
            self.my_hand[pos] = val
            self.reveal_card(pos, frames=240)
            self.flash_position(pos)

    def _on_turn_start(self, msg: Dict) -> None:
        self.current_player_seat = msg["player_seat"]
        self.current_player_name = msg["player_name"]
        self.my_turn = (msg["player_seat"] == self.my_seat)
        self.pending_decision = False
        self.drawn_card_value = None
        self.drawn_card_skill = None
        self.selected_positions = []
        self.selecting_target = ""
        if self.my_turn:
            self.notification = "轮到你了！"

    def _on_extra_turn(self, msg: Dict) -> None:
        self._on_turn_start(msg)
        self.notification = f"{msg['player_name']} 的额外回合（有人叫了 CABO）"

    def _on_available_actions(self, msg: Dict) -> None:
        self.available_actions = msg["actions"]
        self.pending_decision = False
        self.drawn_card_value = None

    def _on_card_drawn(self, msg: Dict) -> None:
        self.drawn_card_value = msg["value"]
        self.drawn_card_skill = msg.get("skill")
        self.drawn_from_discard = False
        self.show_center_card(msg["value"], msg.get("skill"))
        skill_names = {"peek": "偷看", "spy": "侦察", "swap": "交换"}
        sk = skill_names.get(msg.get("skill", ""), "")
        self.notification = f"摸到了 {msg['value']}" + (f"（{sk}技能）" if sk else "")

    def _on_card_taken(self, msg: Dict) -> None:
        self.drawn_card_value = msg["value"]
        self.drawn_card_skill = None
        self.drawn_from_discard = True
        self.show_center_card(msg["value"])
        self.notification = f"从弃牌堆拿了 {msg['value']}"

    def _on_decision_needed(self, msg: Dict) -> None:
        self.pending_decision = True
        self.decision_options = msg["options"]
        self.notification = "选择操作：换牌 / 配对 / 弃牌"

    def _on_swap_done(self, msg: Dict) -> None:
        old_val = msg["old_value"]
        new_val = msg["new_value"]
        pos = msg["position"]
        self.my_hand[pos] = new_val
        self.reveal_card(pos, frames=180)
        self.flash_position(pos)
        self.pending_decision = False
        self.drawn_card_value = None
        self.notification = f"位置 {pos+1} 换牌：{old_val} -> {new_val}"

    def _on_match_result(self, msg: Dict) -> None:
        self.pending_decision = False
        if msg["success"]:
            positions = msg["positions"]
            first_pos = msg.get("first_position", positions[0])
            kept_val = msg.get("kept_value")
            for p in positions:
                if p < len(self.my_hand):
                    if p == first_pos:
                        self.my_hand[p] = kept_val
                        self.my_empty.discard(p)
                    else:
                        self.my_hand[p] = None
                        self.my_hand_known[p] = False
                        self.my_empty.add(p)
                    self.revealed_positions.pop(p, None)
            if kept_val is not None:
                self.reveal_card(first_pos, frames=180)
            for p in positions:
                self.flash_position(p)
            self.notification = f"配对成功！牌已放入位置 {first_pos+1}"
        else:
            pv = msg.get("penalty_value")
            pp = msg.get("penalty_position")
            if pv is not None and pp is not None:
                while len(self.my_hand) <= pp:
                    self.my_hand.append(None)
                    self.my_hand_known.append(False)
                self.my_hand[pp] = pv
                self.my_hand_known[pp] = False
                self.my_empty.discard(pp)  # Position now has a card again
            self.notification = f"配对失败！盲摸了一张惩罚牌" if pv else "配对失败！牌堆已空，无惩罚牌"
        self.drawn_card_value = None

    def _on_peek_result(self, msg: Dict) -> None:
        pos = msg["position"]
        val = msg["value"]
        self.my_hand[pos] = val
        self.reveal_card(pos, frames=180)
        self.flash_position(pos)
        self.pending_decision = False
        self.drawn_card_value = None
        self.notification = f"偷看位置 {pos+1}：{val}"

    def _on_spy_result(self, msg: Dict) -> None:
        pid = msg.get("target_player_id", "")
        pos = msg["position"]
        val = msg["value"]
        # Temporarily show the spied card face-up in the spying player's view
        for seat, cp in self.players.items():
            if cp.player_id == pid:
                cp.hand_visible[pos] = val
                break
        self.spy_reveals.append((pid, pos, val, 180))  # ~6 seconds
        self.pending_decision = False
        self.drawn_card_value = None
        self.notification = f"侦察 {msg['target_player_name']} 的位置 {pos+1}：{val}"

    def _on_swap_skill_done(self, msg: Dict) -> None:
        my_pos = msg["my_position"]
        other_name = msg["swapped_with"]
        self.pending_decision = False
        self.drawn_card_value = None
        # Blind swap — both cards are now unknown
        self.revealed_positions.pop(my_pos, None)
        self.flash_position(my_pos)
        self.swap_animation = {
            "my_pos": my_pos,
            "other_name": other_name,
            "timer": 90,
        }
        self.notification = f"与 {other_name} 盲交换了位置 {my_pos+1} 的牌（双方都不知道换了什么）"

    def _on_swap_skill_notify(self, msg: Dict) -> None:
        pos = msg["your_position"]
        other_name = msg["swapped_with"]
        self.revealed_positions.pop(pos, None)
        self.flash_position(pos)
        if pos < len(self.my_hand):
            self.my_hand[pos] = None  # Card is now unknown after blind swap
        self.notification = f"{other_name} 与你盲交换了位置 {pos+1} 的牌"

    def _on_discard_update(self, msg: Dict) -> None:
        self.discard_top = msg["discard_top"]
        self.deck_count = msg["deck_count"]

    def _on_cabo_called(self, msg: Dict) -> None:
        self.notification = f"{msg['caller_name']} 叫了 CABO！其他人各有一回合"
        self.phase = "cabo_called"

    def _on_round_end(self, msg: Dict) -> None:
        self.round_scores = msg["scores"]
        self.phase = "scoring"
        self.round_number = msg["round_number"]
        # Reveal all hand cards for scoring display
        for s in msg["scores"]:
            pid = s["player_id"]
            hand_vals = s.get("hand_values", [])
            seat = None
            for sn, cp in self.players.items():
                if cp.player_id == pid:
                    seat = sn
                    break

            # Update my own hand
            if pid == self.my_player_id:
                for i, v in enumerate(hand_vals):
                    if v is not None and i < len(self.my_hand):
                        self.my_hand[i] = v
                        self.reveal_card(i, frames=9999)

            # Populate visible hands for ALL players
            if seat is not None and seat in self.players:
                cp = self.players[seat]
                cp.total_score = s["total_score"]
                for i, v in enumerate(hand_vals):
                    if v is not None:
                        cp.hand_visible[i] = v

        self.notification = "本局结束！点击或按回车继续"

    def _on_game_over(self, msg: Dict) -> None:
        self.game_over = True
        self.winner_name = msg["winner_name"]
        self.final_scores = msg["final_scores"]
        self.phase = "game_over"
        self.notification = f"游戏结束！胜者：{msg['winner_name']}"

    def _on_round_summary(self, msg: Dict) -> None:
        pass

    def _on_hand_size_changed(self, msg: Dict) -> None:
        pid = msg["player_id"]
        size = msg["hand_size"]
        empty_positions = msg.get("empty_positions", [])
        for seat, cp in self.players.items():
            if cp.player_id == pid:
                cp.hand_size = size
                cp.hand_empty = set(empty_positions)
                break

    def _on_deck_reshuffled(self, msg: Dict) -> None:
        self.deck_count = msg["deck_count"]
        self.discard_top = msg["new_discard_top"]
        self.notification = "牌堆已摸完！弃牌堆已重新洗牌组成新牌堆"

    def _on_error(self, msg: Dict) -> None:
        self.error_message = msg.get("message", "未知错误")
        self.notification = f"错误: {self.error_message}"
        self.selecting_target = ""
        self.selected_positions = []

    def _on_analysis_report(self, msg: Dict) -> None:
        if msg.get("ok"):
            self.analysis_report = msg.get("data", {})
            self.analysis_error = ""
            self.notification = "已刷新服务器分析报告"
        else:
            self.analysis_error = msg.get("error", "无法获取分析报告")
            self.notification = f"分析报告错误: {self.analysis_error}"

    def _on_card_flash(self, msg: Dict) -> None:
        pid = msg.get("player_id", "")
        positions = msg.get("positions", [])
        if pid == self.my_player_id:
            for pos in positions:
                self.flash_position(pos)
        else:
            if pid not in self.other_player_flashes:
                self.other_player_flashes[pid] = {}
            for pos in positions:
                self.other_player_flashes[pid][pos] = 45

    def _on_action_log(self, msg: Dict) -> None:
        text = msg.get("text", "")
        if text:
            self.action_log.append((text, 240))  # ~8 seconds at 30fps

    def _on_hand_state(self, msg: Dict) -> None:
        pass

    @property
    def is_connected(self) -> bool:
        return self.my_player_id != ""

    @property
    def is_waiting(self) -> bool:
        return self.phase == "waiting"

    @property
    def is_playing(self) -> bool:
        return self.phase in ("playing", "cabo_called")
