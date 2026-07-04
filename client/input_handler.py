"""Input handler: maps mouse/keyboard events to game actions."""

from typing import Any, Dict, Optional

import pygame

from .game_state import ClientGameState
from .renderer import Renderer


class InputHandler:
    def __init__(self, renderer: Renderer, fonts: dict):
        self.renderer = renderer
        self.fonts = fonts

    def handle_event(self, event, state: ClientGameState) -> Optional[Dict[str, Any]]:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_click(event.pos, state)
        if event.type == pygame.KEYDOWN:
            return self._handle_key(event.key, state)
        return None

    def _handle_click(self, pos, state: ClientGameState) -> Optional[Dict[str, Any]]:
        # 0. Center card close button (always check first)
        if state.center_card_value is not None and state.center_card_timer > 0:
            close_rect = self.renderer.get_center_card_close_rect()
            if close_rect and close_rect.collidepoint(pos):
                state.center_card_value = None
                state.center_card_skill = None
                state.center_card_timer = 0
                return None

        # 1. If in selection mode for my cards
        if state.selecting_target in ("swap", "peek", "swap_skill_my", "match"):
            my_cards = self.renderer.get_my_card_rects(state)
            for position, rect in my_cards:
                if rect.collidepoint(pos):
                    return self._select_my_card(position, state)

        # 2. If in selection mode for other players' cards
        if state.selecting_target in ("spy", "swap_skill_target"):
            other_cards = self.renderer.get_other_player_card_rects(state)
            for pid, position, rect in other_cards:
                if rect.collidepoint(pos):
                    return self._select_other_card(pid, position, state)

        # 3. Otherwise, check action buttons
        if state.my_turn or state.pending_decision:
            btn_rects = self.renderer.get_action_button_rects(state)
            for action, rect in btn_rects:
                if rect.collidepoint(pos):
                    return self._handle_action_button(action, state)

        return None

    def _handle_key(self, key, state: ClientGameState) -> Optional[Dict[str, Any]]:
        if key == pygame.K_ESCAPE:
            state.selecting_target = ""
            state.selected_positions = []
            state.notification = "已取消选择"
            return None
        return None

    def _handle_action_button(self, action: str, state: ClientGameState) -> Optional[Dict[str, Any]]:
        if state.pending_decision:
            if action == "swap":
                state.selecting_target = "swap"
                state.notification = "点击手牌中要交换的位置"
                return None
            elif action == "match":
                state.selecting_target = "match"
                state.selected_positions = []
                state.notification = "点击你认为数字相同的牌（2张以上），再次点击确认"
                return None
            elif action == "discard_skill":
                skill = state.drawn_card_skill
                if skill == "peek":
                    state.selecting_target = "peek"
                    state.notification = "点击自己的手牌来偷看"
                elif skill == "spy":
                    state.selecting_target = "spy"
                    state.notification = "点击其他玩家的手牌来侦察"
                elif skill == "swap":
                    state.selecting_target = "swap_skill_my"
                    state.notification = "点击自己的一张手牌（将与目标玩家盲交换）"
                return None
            elif action == "discard":
                state.selecting_target = ""
                state.selected_positions = []
                state.pending_decision = False
                state.center_card_value = None
                state.center_card_timer = 0
                return {"type": "discard"}
        else:
            if action == "draw":
                return {"type": "action", "action": "draw"}
            elif action == "take_discard":
                return {"type": "action", "action": "take_discard"}
            elif action == "call_cabo":
                return {"type": "action", "action": "call_cabo"}

        return None

    def _select_my_card(self, position: int, state: ClientGameState) -> Optional[Dict[str, Any]]:
        target = state.selecting_target

        if target == "swap":
            state.selecting_target = ""
            state.center_card_value = None
            state.center_card_timer = 0
            return {"type": "swap", "position": position}

        elif target == "peek":
            state.selecting_target = ""
            state.center_card_value = None
            state.center_card_timer = 0
            return {"type": "discard_skill", "skill": "peek", "target_position": position}

        elif target == "swap_skill_my":
            state.selected_positions = [position]
            state.selecting_target = "swap_skill_target"
            state.notification = f"已选择自己位置 {position+1}，现在点击目标玩家的牌"
            return None

        elif target == "match":
            if position in state.selected_positions:
                state.selected_positions.remove(position)
            else:
                state.selected_positions.append(position)

            if len(state.selected_positions) >= 2:
                positions = sorted(state.selected_positions)
                state.selecting_target = ""
                state.selected_positions = []
                state.center_card_value = None
                state.center_card_timer = 0
                return {"type": "match", "positions": positions}
            else:
                state.notification = f"已选 {len(state.selected_positions)} 张牌，继续点击或点击不同的牌"
                return None

        return None

    def _select_other_card(self, player_id: str, position: int, state: ClientGameState) -> Optional[Dict[str, Any]]:
        target = state.selecting_target

        if target == "spy":
            state.selecting_target = ""
            state.center_card_value = None
            state.center_card_timer = 0
            return {"type": "discard_skill", "skill": "spy", "target_player_id": player_id, "target_position": position}

        elif target == "swap_skill_target":
            my_pos = state.selected_positions[0] if state.selected_positions else 0
            state.selecting_target = ""
            state.selected_positions = []
            state.center_card_value = None
            state.center_card_timer = 0
            return {
                "type": "discard_skill",
                "skill": "swap",
                "target_player_id": player_id,
                "my_position": my_pos,
                "target_position": position,
            }

        return None
