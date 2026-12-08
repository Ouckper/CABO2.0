"""Renderer: draws all game visuals using Pygame."""

import os
from typing import Dict, List, Optional, Tuple

import pygame

from .game_state import ClientGameState, ClientPlayer

# Colors - warm casino felt theme
BG_COLOR = (39, 82, 55)
DARK_GREEN = (30, 62, 40)
PANEL_BG = (28, 30, 42)
PANEL_BORDER = (60, 62, 80)
WHITE = (248, 248, 248)
GRAY = (160, 160, 170)
LIGHT_GRAY = (200, 200, 210)
YELLOW = (255, 210, 60)
GOLD = (255, 180, 40)
GREEN = (80, 200, 120)
BLUE = (65, 130, 200)
BLUE_HOVER = (95, 160, 225)
RED = (220, 70, 80)
BLACK = (10, 10, 14)
ORANGE = (240, 150, 50)
PURPLE = (140, 100, 210)
CYAN = (50, 165, 180)
DIM_OVERLAY = (0, 0, 0, 180)

SCREEN_W = 1280
SCREEN_H = 720
CARD_W = 106
CARD_H = 150
CARD_BIG_W = 160
CARD_BIG_H = 226
CARD_SPACING = 12
OPP_CARD_W = 72
OPP_CARD_H = 102
OPP_CARD_SPACING = 8
TOP_BAR_H = 40
LOG_BAR_H = 36


class Renderer:
    def __init__(self, screen: pygame.Surface, resources_dir: str, fonts: dict):
        self.screen = screen
        self.resources_dir = resources_dir
        self.fonts = fonts
        self.card_images: Dict[int, pygame.Surface] = {}
        self.card_big_images: Dict[int, pygame.Surface] = {}
        self.card_back: Optional[pygame.Surface] = None
        self.card_back_big: Optional[pygame.Surface] = None
        self._load_images()

    def _load_images(self):
        for v in range(14):
            path = os.path.join(self.resources_dir, f"card_{v}.png")
            if os.path.exists(path):
                img = pygame.image.load(path)
                self.card_images[v] = pygame.transform.smoothscale(img, (CARD_W, CARD_H))
                self.card_big_images[v] = pygame.transform.smoothscale(img, (CARD_BIG_W, CARD_BIG_H))

        back_path = os.path.join(self.resources_dir, "card_back.png")
        if os.path.exists(back_path):
            back_img = pygame.image.load(back_path)
            self.card_back = pygame.transform.smoothscale(back_img, (CARD_W, CARD_H))
            self.card_back_big = pygame.transform.smoothscale(back_img, (CARD_BIG_W, CARD_BIG_H))
        else:
            self.card_back = self._generate_card_back(CARD_W, CARD_H)
            self.card_back_big = self._generate_card_back(CARD_BIG_W, CARD_BIG_H)

    def _generate_card_back(self, w, h):
        surf = pygame.Surface((w, h))
        surf.fill((25, 30, 65))
        for row in range(0, h, 10):
            for col in range(0, w, 10):
                c = (40, 48, 95) if (row // 10 + col // 10) % 2 == 0 else (30, 36, 75)
                pygame.draw.rect(surf, c, (col, row, 10, 10))
        pygame.draw.rect(surf, (200, 180, 100), (3, 3, w - 6, h - 6), 2)
        return surf

    def draw(self, state: ClientGameState, client_phase: str):
        self.screen.fill(BG_COLOR)

        if client_phase == "lobby":
            self._draw_lobby(state)
        elif client_phase == "playing":
            self._draw_game(state)
            self._draw_center_card(state)
            self._draw_swap_animation(state)
        elif client_phase == "scoring":
            self._draw_game(state)
            self._draw_scoring_overlay(state)
        elif client_phase == "game_over":
            self._draw_game(state)
            self._draw_game_over(state)

    # ── Lobby ─────────────────────────────────────────────────

    def _draw_lobby(self, state: ClientGameState):
        self._draw_centered_text("CABO 游戏大厅", self.fonts["huge"], YELLOW, 120)
        self._draw_centered_text(f"等待玩家加入... ({state.player_count}/4)", self.fonts["large"], WHITE, 220)
        self._draw_centered_text(f"你的位置：{state.my_seat + 1} 号位", self.fonts["normal"], GRAY, 280)

        if state.notification:
            self._draw_centered_text(state.notification, self.fonts["small"], GREEN, 650)

        if state.my_seat == 0:
            ai_buttons = [
                (pygame.Rect(400, 440, 88, 32), "简单AI", (100, 160, 100)),
                (pygame.Rect(494, 440, 88, 32), "中等AI", ORANGE),
                (pygame.Rect(588, 440, 88, 32), "困难AI", PURPLE),
                (pygame.Rect(682, 440, 88, 32), "专家AI", CYAN),
                (pygame.Rect(776, 440, 88, 32), "删除AI", (180, 100, 100)),
            ]
            for rect, text, color in ai_buttons:
                pygame.draw.rect(self.screen, color, rect, border_radius=6)
                label = self.fonts["small"].render(text, True, WHITE)
                self.screen.blit(label, (rect.centerx - label.get_width() // 2, rect.centery - label.get_height() // 2))

            # Start game button
            btn = pygame.Rect(540, 490, 200, 50)
            pygame.draw.rect(self.screen, BLUE, btn, border_radius=6)
            pygame.draw.rect(self.screen, WHITE, btn, 2, border_radius=6)
            label = self.fonts["large"].render("开始游戏", True, WHITE)
            self.screen.blit(label, (btn.centerx - label.get_width() // 2, btn.centery - label.get_height() // 2))

        self._draw_lobby_analysis(state)

        # Back button (visible to all players)
        back_btn = pygame.Rect(540, 570, 200, 44)
        pygame.draw.rect(self.screen, (120, 120, 140), back_btn, border_radius=6)
        pygame.draw.rect(self.screen, GRAY, back_btn, 1, border_radius=6)
        back_lbl = self.fonts["normal"].render("返回", True, WHITE)
        self.screen.blit(back_lbl, (back_btn.centerx - back_lbl.get_width() // 2, back_btn.centery - back_lbl.get_height() // 2))

        refresh_btn = pygame.Rect(1040, 620, 180, 40)
        pygame.draw.rect(self.screen, BLUE, refresh_btn, border_radius=6)
        pygame.draw.rect(self.screen, WHITE, refresh_btn, 1, border_radius=6)
        refresh_lbl = self.fonts["small"].render("刷新服务器分析", True, WHITE)
        self.screen.blit(refresh_lbl, (refresh_btn.centerx - refresh_lbl.get_width() // 2,
                                       refresh_btn.centery - refresh_lbl.get_height() // 2))

    def _draw_lobby_analysis(self, state: ClientGameState):
        panel = pygame.Rect(900, 70, 330, 520)
        pygame.draw.rect(self.screen, PANEL_BG, panel, border_radius=8)
        pygame.draw.rect(self.screen, GRAY, panel, 1, border_radius=8)

        x = panel.x + 16
        y = panel.y + 14
        self._draw_text("服务器分析", self.fonts["normal"], YELLOW, x, y)
        y += 34

        if state.analysis_error:
            self._draw_text(state.analysis_error[:24], self.fonts["small"], RED, x, y)
            return

        report = state.analysis_report
        if not report:
            self._draw_text("暂无数据，点击刷新", self.fonts["small"], GRAY, x, y)
            return

        calibration = report.get("calibration", {})
        order = calibration.get("observed_order", [])
        if order:
            self._draw_text("标定排序: " + " < ".join(order), self.fonts["small"], LIGHT_GRAY, x, y)
            y += 24
        status = calibration.get("expected_order_met")
        if status is not None:
            color = GREEN if status else ORANGE
            text = "排序符合预期" if status else "排序需继续校准"
            self._draw_text(text, self.fonts["small"], color, x, y)
            y += 28

        self._draw_text("AI 评分", self.fonts["small"], YELLOW, x, y)
        y += 22
        ratings = sorted(report.get("ratings", []), key=lambda item: item.get("rating", 0), reverse=True)
        for item in ratings[:5]:
            line = f"{item.get('name', item.get('player_key'))}: {item.get('rating', 0):.1f}"
            self._draw_text(line, self.fonts["small"], WHITE, x, y)
            y += 22

        y += 8
        self._draw_text("推荐匹配", self.fonts["small"], YELLOW, x, y)
        y += 22
        matches = report.get("matches", [])
        if not matches:
            self._draw_text("暂无匹配结果", self.fonts["small"], GRAY, x, y)
            return
        for match in matches[:4]:
            players = match.get("players", [])
            if len(players) < 2:
                continue
            names = [
                player.get("name") or player.get("player_key")
                for player in players[:4]
            ]
            left = " / ".join(names)
            right = ""
            gap = match.get("rating_gap", 0)
            self._draw_text(f"{left} vs {right}  差值{gap}", self.fonts["small"], WHITE, x, y)
            y += 22

    # ── Center Card Display ───────────────────────────────────

    def _draw_center_card(self, state: ClientGameState):
        if state.center_card_value is None or state.center_card_timer <= 0:
            return

        # Semi-transparent backdrop
        alpha = min(180, state.center_card_timer * 2)
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, alpha))
        self.screen.blit(overlay, (0, 0))

        cx = SCREEN_W // 2 - CARD_BIG_W // 2
        cy = SCREEN_H // 2 - CARD_BIG_H // 2

        val = state.center_card_value
        if val is not None and val in self.card_big_images:
            self.screen.blit(self.card_big_images[val], (cx, cy))
        pygame.draw.rect(self.screen, WHITE, (cx, cy, CARD_BIG_W, CARD_BIG_H), 2, border_radius=6)

        # Skill label
        skill_names = {"peek": "偷看", "spy": "侦察", "swap": "交换"}
        if state.center_card_skill:
            sk = skill_names.get(state.center_card_skill, state.center_card_skill)
            sk_lbl = self.fonts["large"].render(f"[{sk}技能]", True, GOLD)
            self.screen.blit(sk_lbl, (SCREEN_W // 2 - sk_lbl.get_width() // 2, cy + CARD_BIG_H + 8))

        # Close button
        btn_w, btn_h = 80, 32
        close_btn = pygame.Rect(SCREEN_W // 2 - btn_w // 2, cy + CARD_BIG_H + 44, btn_w, btn_h)
        pygame.draw.rect(self.screen, RED, close_btn, border_radius=6)
        close_lbl = self.fonts["small"].render("关闭", True, WHITE)
        self.screen.blit(close_lbl, (close_btn.centerx - close_lbl.get_width() // 2,
                                     close_btn.centery - close_lbl.get_height() // 2))

        countdown = self.fonts["small"].render(f"({state.center_card_timer // 30 + 1}秒后隐藏)", True, GRAY)
        self.screen.blit(countdown, (SCREEN_W // 2 - countdown.get_width() // 2, cy + CARD_BIG_H + 82))

    # ── Swap Animation ────────────────────────────────────────

    def _draw_swap_animation(self, state: ClientGameState):
        anim = state.swap_animation
        if not anim:
            return
        timer = anim.get("timer", 0)
        alpha = min(200, timer * 3)
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, min(100, alpha)))
        self.screen.blit(overlay, (0, 0))

        text = f"与 {anim['other_name']} 交换了位置 {anim['my_pos']+1} 的牌！"
        lbl = self.fonts["large"].render(text, True, GOLD)
        self.screen.blit(lbl, (SCREEN_W // 2 - lbl.get_width() // 2, SCREEN_H // 2 + 140))

        arrow = self.fonts["huge"].render("<=>", True, GOLD)
        self.screen.blit(arrow, (SCREEN_W // 2 - arrow.get_width() // 2, SCREEN_H // 2 - 50))

    # ── Game Board ────────────────────────────────────────────

    def _draw_game(self, state: ClientGameState):
        self._draw_top_bar(state)
        self._draw_piles(state)
        self._draw_other_players(state)
        self._draw_my_hand(state)
        self._draw_action_panel(state)
        self._draw_action_log(state)
        self._draw_log_bar(state)

    def _draw_top_bar(self, state: ClientGameState):
        bar_rect = pygame.Rect(0, 0, SCREEN_W, TOP_BAR_H)
        pygame.draw.rect(self.screen, DARK_GREEN, bar_rect)
        pygame.draw.line(self.screen, GRAY, (0, TOP_BAR_H), (SCREEN_W, TOP_BAR_H), 1)

        info_left = f"第 {state.round_number} 局"
        phase_names = {"playing": "进行中", "cabo_called": "CABO已叫", "scoring": "计分中"}
        info_mid = phase_names.get(state.phase, state.phase)
        info_right = f"当前: {state.current_player_name}" if not state.game_over else ""

        self._draw_text(info_left, self.fonts["small"], LIGHT_GRAY, 12, 10)
        self._draw_text(info_mid, self.fonts["small"], LIGHT_GRAY, SCREEN_W // 2 - 30, 10)
        self._draw_text(info_right, self.fonts["small"], YELLOW, SCREEN_W - 220, 10)
        self._draw_text(f"牌堆: {state.deck_count}", self.fonts["small"], LIGHT_GRAY, SCREEN_W // 2 + 80, 10)

    def _draw_piles(self, state: ClientGameState):
        pile_x = 30
        deck_y = 60

        if state.deck_count > 0:
            for i in range(min(3, state.deck_count)):
                self._draw_card_at(pile_x + i * 2, deck_y - i * 2, None, face_up=False)
            lbl = self.fonts["small"].render(f"摸牌堆({state.deck_count})", True, LIGHT_GRAY)
            self.screen.blit(lbl, (pile_x + CARD_W // 2 - lbl.get_width() // 2, deck_y + CARD_H + 4))

        disc_y = deck_y + CARD_H + 50
        if state.discard_top is not None:
            self._draw_card_at(pile_x, disc_y, state.discard_top, face_up=True)
            lbl = self.fonts["small"].render("弃牌堆", True, GRAY)
            self.screen.blit(lbl, (pile_x + CARD_W // 2 - lbl.get_width() // 2, disc_y - 18))
        else:
            empty_rect = pygame.Rect(pile_x, disc_y, CARD_W, CARD_H)
            pygame.draw.rect(self.screen, GRAY, empty_rect, 1, border_radius=6)
            lbl = self.fonts["small"].render("弃牌堆(空)", True, GRAY)
            self.screen.blit(lbl, (pile_x + CARD_W // 2 - lbl.get_width() // 2, disc_y - 18))

    def _draw_other_players(self, state: ClientGameState):
        for seat, layout in self._other_player_layouts(state).items():
            self._draw_player_row(state, state.players[seat], layout["x"], layout["y"], is_self=False,
                                  orientation=layout["orientation"])

    def _draw_player_row(
        self,
        state: ClientGameState,
        player: ClientPlayer,
        x: int,
        y: int,
        is_self: bool,
        orientation: str = "horizontal",
    ):
        name_color = YELLOW if (not is_self and state.current_player_seat == player.seat) else WHITE
        name_str = player.name
        if not is_self and state.current_player_seat == player.seat:
            name_str += " <<<"
        name_lbl = self.fonts["normal"].render(name_str, True, name_color)
        self.screen.blit(name_lbl, (x, y))

        score_lbl = self.fonts["small"].render(f"总分: {player.total_score}", True, GRAY)
        self.screen.blit(score_lbl, (x + 200, y + 2))

        card_y = y + 28
        card_w = CARD_W if is_self or orientation == "horizontal" else OPP_CARD_W
        card_h = CARD_H if is_self or orientation == "horizontal" else OPP_CARD_H
        spacing = CARD_SPACING if is_self or orientation == "horizontal" else OPP_CARD_SPACING
        if is_self:
            max_positions = max(4, len(state.my_hand))
        else:
            max_positions = max(4, player.hand_size + len(player.hand_empty))
        for pos in range(max_positions):
            if orientation == "vertical":
                cx = x
                cy = card_y + pos * (card_h // 2 + spacing)
            else:
                cx = x + pos * (card_w + spacing)
                cy = card_y
            if is_self:
                val = state.my_hand[pos] if pos < len(state.my_hand) else None
                face_up = state.is_position_revealed(pos)
                empty = pos in state.my_empty
            else:
                val = player.hand_visible.get(pos)
                face_up = val is not None
                empty = pos in player.hand_empty

            if empty and not face_up:
                pygame.draw.rect(self.screen, (60, 65, 80), (cx, cy, card_w, card_h), 1, border_radius=4)
            else:
                is_selected = state.selecting_target and pos in state.selected_positions
                selectable = self._is_card_selectable(state, player, pos, is_self)
                if card_w == CARD_W and card_h == CARD_H:
                    self._draw_card_at(cx, cy, val, face_up=face_up, selected=is_selected, selectable=selectable)
                else:
                    self._draw_card_scaled_at(cx, cy, card_w, card_h, val, face_up=face_up,
                                              selected=is_selected, selectable=selectable)

            # Flash overlay for other players
            if not is_self:
                flash_frames = state.other_player_flashes.get(player.player_id, {}).get(pos, 0)
                if flash_frames > 0:
                    alpha = int(flash_frames / 45 * 180)
                    flash = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
                    flash.fill((255, 255, 200, alpha))
                    self.screen.blit(flash, (cx, cy))

    def _is_card_selectable(self, state, player, pos, is_self):
        target = state.selecting_target
        if not target:
            return False
        if target in ("swap", "peek", "swap_skill_my", "match") and is_self:
            return pos < len(state.my_hand) and pos not in state.my_empty
        if target in ("spy", "swap_skill_target") and not is_self:
            return pos not in player.hand_empty
        return False

    def _draw_my_hand(self, state: ClientGameState):
        y = 480
        x = 200

        me = state.players.get(state.my_seat)
        name_str = "你" + (" <<<" if state.my_turn else "")
        name_color = YELLOW if state.my_turn else WHITE
        name_lbl = self.fonts["normal"].render(name_str, True, name_color)
        self.screen.blit(name_lbl, (x, y))

        sc = me.total_score if me else 0
        score_lbl = self.fonts["small"].render(f"总分: {sc}", True, GRAY)
        self.screen.blit(score_lbl, (x + 200, y + 2))

        card_y = y + 28
        hand_len = max(4, len(state.my_hand))
        for pos in range(hand_len):
            cx = x + pos * (CARD_W + CARD_SPACING)
            val = state.my_hand[pos] if pos < len(state.my_hand) else None
            face_up = state.is_position_revealed(pos)

            # Show empty slot outline only for explicitly emptied positions
            if pos in state.my_empty and not face_up:
                pygame.draw.rect(self.screen, (60, 65, 80), (cx, card_y, CARD_W, CARD_H), 1, border_radius=4)
            else:
                is_selected = state.selecting_target and pos in state.selected_positions
                selectable = self._is_card_selectable(state, None, pos, is_self=True)
                self._draw_card_at(cx, card_y, val, face_up=face_up, selected=is_selected, selectable=selectable)

            # Flash overlay
            flash_frames = state.card_flashes.get(pos, 0)
            if flash_frames > 0:
                alpha = int(flash_frames / 45 * 180)
                flash = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
                flash.fill((255, 255, 200, alpha))
                self.screen.blit(flash, (cx, card_y))

            pos_lbl = self.fonts["small"].render(str(pos + 1), True, GRAY)
            self.screen.blit(pos_lbl, (cx + CARD_W // 2 - pos_lbl.get_width() // 2, card_y + CARD_H + 4))

    def _draw_action_panel(self, state: ClientGameState):
        px = SCREEN_W - 210
        py = 60

        panel_rect = pygame.Rect(px, py, 190, 400)
        pygame.draw.rect(self.screen, PANEL_BG, panel_rect, border_radius=8)
        pygame.draw.rect(self.screen, GRAY, panel_rect, 1, border_radius=8)

        if not state.my_turn and not state.pending_decision:
            self._draw_text("等待中...", self.fonts["normal"], GRAY, px + 30, py + 20)
            return

        if state.drawn_card_value is not None:
            self._draw_text(f"摸到: {state.drawn_card_value}", self.fonts["normal"], YELLOW, px + 20, py + 10)
            skill_names = {"peek": "偷看", "spy": "侦察", "swap": "交换"}
            if state.drawn_card_skill:
                sk = skill_names.get(state.drawn_card_skill, state.drawn_card_skill)
                self._draw_text(f"技能: {sk}", self.fonts["small"], ORANGE, px + 20, py + 36)
            btn_y_start = py + 70
        else:
            btn_y_start = py + 20

        if state.pending_decision:
            actions = state.decision_options
        else:
            actions = state.available_actions

        btn_labels = {
            "draw": ("从牌堆摸牌", BLUE),
            "take_discard": ("拿弃牌堆的牌", BLUE),
            "call_cabo": ("叫 CABO！", RED),
            "swap": ("换入手中", GREEN),
            "match": ("配对同数牌", ORANGE),
            "discard_skill": ("使用技能", PURPLE),
            "discard": ("弃掉", GRAY),
        }

        for i, action in enumerate(actions):
            if action not in btn_labels:
                continue
            label, color = btn_labels[action]
            bx = px + 15
            by = btn_y_start + i * 44
            bw = 160
            bh = 36

            btn_rect = pygame.Rect(bx, by, bw, bh)
            pygame.draw.rect(self.screen, color, btn_rect, border_radius=6)
            pygame.draw.rect(self.screen, WHITE, btn_rect, 1, border_radius=6)
            lbl = self.fonts["small"].render(label, True, WHITE)
            self.screen.blit(lbl, (bx + bw // 2 - lbl.get_width() // 2, by + bh // 2 - lbl.get_height() // 2))

    def _draw_action_log(self, state: ClientGameState):
        """Semi-transparent message box in bottom-right showing recent player actions."""
        entries = state.action_log
        if not entries:
            return

        font = self.fonts["small"]
        line_h = 22
        padding = 10
        max_visible = 6
        visible = entries[-max_visible:]

        box_w = 420
        box_h = len(visible) * line_h + padding * 2
        box_x = SCREEN_W - box_w - 20
        box_y = SCREEN_H - LOG_BAR_H - 10 - box_h

        # Semi-transparent background
        bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        bg.fill((10, 10, 18, 180))
        self.screen.blit(bg, (box_x, box_y))
        pygame.draw.rect(self.screen, (60, 62, 80), (box_x, box_y, box_w, box_h), 1, border_radius=6)

        # Draw header
        header = font.render("行动记录", True, (180, 180, 200))
        self.screen.blit(header, (box_x + padding, box_y + padding))

        # Draw messages (newest at bottom)
        text_y = box_y + padding + line_h
        for text, frames in visible:
            # Fade out in last 2 seconds
            alpha = min(255, int(frames / 60 * 255)) if frames < 60 else 255
            color = (220, 220, 240) if alpha >= 200 else (160, 160, 180)
            lbl = font.render(text, True, color)
            self.screen.blit(lbl, (box_x + padding, text_y))
            text_y += line_h

    def _draw_log_bar(self, state: ClientGameState):
        bar_y = SCREEN_H - LOG_BAR_H
        pygame.draw.rect(self.screen, (30, 30, 40), (0, bar_y, SCREEN_W, LOG_BAR_H))
        pygame.draw.line(self.screen, GRAY, (0, bar_y), (SCREEN_W, bar_y), 1)

        txt = state.notification or ""
        if txt:
            lbl = self.fonts["small"].render(txt, True, WHITE)
            self.screen.blit(lbl, (12, bar_y + LOG_BAR_H // 2 - lbl.get_height() // 2))

    # ── Overlays ──────────────────────────────────────────────

    def _draw_scoring_overlay(self, state: ClientGameState):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        self._draw_centered_text(f"第 {state.round_number} 局 结果", self.fonts["huge"], YELLOW, 60)

        scores = state.round_scores
        y = 140
        for s in scores:
            name = s.get("name", "?")
            hand_vals = s.get("hand_values", [])
            round_sc = s.get("round_score", 0)
            total_sc = s.get("total_score", 0)

            shown = [v for v in hand_vals if v is not None]
            hand_str = " ".join(str(v) for v in shown)
            line = f"{name}: [{hand_str}]  +{round_sc}  ->  总分 {total_sc}"
            is_me = s.get("player_id") == state.my_player_id
            color = GREEN if is_me else WHITE
            self._draw_centered_text(line, self.fonts["normal"], color, y)
            y += 34

        self._draw_centered_text("点击屏幕或按回车继续...", self.fonts["small"], GRAY, y + 30)

    def _draw_game_over(self, state: ClientGameState):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        self.screen.blit(overlay, (0, 0))

        self._draw_centered_text("游戏结束", self.fonts["huge"], YELLOW, 150)
        self._draw_centered_text(f"胜者: {state.winner_name}", self.fonts["large"], GREEN, 240)

        y = 320
        for s in state.final_scores:
            line = f"{s['name']}: {s['total_score']} 分"
            color = GREEN if s['player_id'] == state.my_player_id else WHITE
            self._draw_centered_text(line, self.fonts["normal"], color, y)
            y += 36

        self._draw_centered_text("按回车或关闭窗口退出", self.fonts["small"], GRAY, y + 30)

    # ── Helpers ───────────────────────────────────────────────

    def _draw_card_at(self, x: int, y: int, value: Optional[int], face_up: bool = False,
                       selected: bool = False, selectable: bool = False):
        if face_up and value is not None and value in self.card_images:
            img = self.card_images[value]
        else:
            img = self.card_back

        if img:
            self.screen.blit(img, (x, y))

        if selected:
            pygame.draw.rect(self.screen, RED, (x, y, CARD_W, CARD_H), 3, border_radius=4)
        elif selectable:
            pygame.draw.rect(self.screen, RED, (x, y, CARD_W, CARD_H), 2, border_radius=4)

    def _draw_card_scaled_at(self, x: int, y: int, w: int, h: int, value: Optional[int],
                             face_up: bool = False, selected: bool = False, selectable: bool = False):
        if face_up and value is not None and value in self.card_images:
            img = self.card_images[value]
        else:
            img = self.card_back

        if img:
            self.screen.blit(pygame.transform.smoothscale(img, (w, h)), (x, y))

        if selected:
            pygame.draw.rect(self.screen, RED, (x, y, w, h), 3, border_radius=4)
        elif selectable:
            pygame.draw.rect(self.screen, RED, (x, y, w, h), 2, border_radius=4)

    def _draw_text(self, text: str, font, color, x: int, y: int):
        if text:
            lbl = font.render(text, True, color)
            self.screen.blit(lbl, (x, y))

    def _draw_centered_text(self, text: str, font, color, y: int):
        lbl = font.render(text, True, color)
        self.screen.blit(lbl, (SCREEN_W // 2 - lbl.get_width() // 2, y))

    # ── Click detection helpers ──────────────────────────────

    def get_action_button_rects(self, state: ClientGameState) -> List[Tuple[str, pygame.Rect]]:
        if not state.my_turn and not state.pending_decision:
            return []

        px = SCREEN_W - 210
        py = 60

        if state.drawn_card_value is not None:
            btn_y_start = py + 70
        else:
            btn_y_start = py + 20

        if state.pending_decision:
            actions = state.decision_options
        else:
            actions = state.available_actions

        result = []
        for i, action in enumerate(actions):
            bx = px + 15
            by = btn_y_start + i * 44
            result.append((action, pygame.Rect(bx, by, 160, 36)))
        return result

    def get_my_card_rects(self, state: ClientGameState) -> List[Tuple[int, pygame.Rect]]:
        x = 200
        y = 480 + 28
        hand_len = max(4, len(state.my_hand))
        result = []
        for pos in range(hand_len):
            if pos in state.my_empty:
                continue  # Skip explicitly empty slots for click targets
            cx = x + pos * (CARD_W + CARD_SPACING)
            result.append((pos, pygame.Rect(cx, y, CARD_W, CARD_H)))
        return result

    def get_other_player_card_rects(self, state: ClientGameState) -> List[Tuple[str, int, pygame.Rect]]:
        result = []
        for seat, layout in self._other_player_layouts(state).items():
            player = state.players[seat]
            card_y = layout["y"] + 28
            card_w = CARD_W if layout["orientation"] == "horizontal" else OPP_CARD_W
            card_h = CARD_H if layout["orientation"] == "horizontal" else OPP_CARD_H
            spacing = CARD_SPACING if layout["orientation"] == "horizontal" else OPP_CARD_SPACING
            max_pos = max(4, player.hand_size + len(player.hand_empty))
            for pos in range(max_pos):
                if pos in player.hand_empty:
                    continue  # Skip empty slots for click targets
                if layout["orientation"] == "vertical":
                    cx = layout["x"]
                    cy = card_y + pos * (card_h // 2 + spacing)
                else:
                    cx = layout["x"] + pos * (card_w + spacing)
                    cy = card_y
                result.append((player.player_id, pos, pygame.Rect(cx, cy, card_w, card_h)))
        return result

    def _other_player_layouts(self, state: ClientGameState) -> Dict[int, Dict[str, int | str]]:
        layouts = {}
        for seat in sorted(s for s in state.players if s != state.my_seat):
            relative = (seat - state.my_seat) % 4
            if relative == 2:
                layouts[seat] = {"x": 410, "y": 58, "orientation": "horizontal"}
            elif relative == 1:
                layouts[seat] = {"x": 850, "y": 190, "orientation": "vertical"}
            else:
                layouts[seat] = {"x": 200, "y": 190, "orientation": "vertical"}
        return layouts

    def get_lobby_start_rect(self) -> Optional[pygame.Rect]:
        return pygame.Rect(540, 490, 200, 50)

    def get_center_card_close_rect(self) -> Optional[pygame.Rect]:
        btn_w, btn_h = 80, 32
        cx = SCREEN_W // 2 - CARD_BIG_W // 2
        cy = SCREEN_H // 2 - CARD_BIG_H // 2
        return pygame.Rect(SCREEN_W // 2 - btn_w // 2, cy + CARD_BIG_H + 44, btn_w, btn_h)
