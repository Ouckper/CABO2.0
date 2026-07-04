"""Pygame replay viewer for CABO game records."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from client.replay_state import ReplaySnapshot, ReplayTimeline
from client.ui_components import _init_scrap


SCREEN_W = 1280
SCREEN_H = 720
BG = (39, 82, 55)
PANEL = (28, 30, 42)
WHITE = (248, 248, 248)
GRAY = (170, 176, 186)
LIGHT = (218, 224, 232)
YELLOW = (255, 210, 60)
GREEN = (80, 200, 120)
BLUE = (65, 130, 200)
RED = (220, 70, 80)
CARD_W = 72
CARD_H = 102
CARD_GAP = 8


def get_fonts() -> dict:
    for name in ("microsoft yahei", "simhei", "msyh", "arial unicode ms", "segoe ui", "arial"):
        try:
            return {
                "small": pygame.font.SysFont(name, 18),
                "normal": pygame.font.SysFont(name, 24),
                "large": pygame.font.SysFont(name, 32),
                "huge": pygame.font.SysFont(name, 44),
            }
        except Exception:
            continue
    return {
        "small": pygame.font.Font(None, 18),
        "normal": pygame.font.Font(None, 24),
        "large": pygame.font.Font(None, 32),
        "huge": pygame.font.Font(None, 44),
    }


class ReplayViewer:
    def __init__(self, screen: pygame.Surface, record_path: str, resources_dir: str):
        self.screen = screen
        self.timeline = ReplayTimeline(record_path)
        if not self.timeline.snapshots:
            raise ValueError("Record has no replayable events")
        self.record_path = record_path
        self.resources_dir = resources_dir
        self.fonts = get_fonts()
        self.index = 0
        self.paused = True
        self.speed = 1.0
        self._accum_ms = 0
        self.card_images = {}
        self.card_back: Optional[pygame.Surface] = None
        self._load_cards()

    def _load_cards(self) -> None:
        for value in range(14):
            path = os.path.join(self.resources_dir, f"card_{value}.png")
            if os.path.exists(path):
                image = pygame.image.load(path)
                self.card_images[value] = pygame.transform.smoothscale(image, (CARD_W, CARD_H))
        back_path = os.path.join(self.resources_dir, "card_back.png")
        if os.path.exists(back_path):
            self.card_back = pygame.transform.smoothscale(pygame.image.load(back_path), (CARD_W, CARD_H))

    def handle_event(self, event) -> bool:
        if event.type == pygame.QUIT:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return False
            if event.key == pygame.K_SPACE:
                self.paused = not self.paused
            elif event.key == pygame.K_RIGHT:
                self.step(1)
                self.paused = True
            elif event.key == pygame.K_LEFT:
                self.step(-1)
                self.paused = True
            elif event.key in (pygame.K_EQUALS, pygame.K_PLUS):
                self.speed = min(8.0, self.speed * 2)
            elif event.key in (pygame.K_MINUS, pygame.K_UNDERSCORE):
                self.speed = max(0.25, self.speed / 2)
            elif event.key == pygame.K_HOME:
                self.index = 0
                self.paused = True
            elif event.key == pygame.K_END:
                self.index = len(self.timeline.snapshots) - 1
                self.paused = True
        return True

    def step(self, delta: int) -> None:
        self.index = max(0, min(len(self.timeline.snapshots) - 1, self.index + delta))

    def tick(self, dt_ms: int) -> None:
        if self.paused:
            return
        self._accum_ms += dt_ms
        interval = max(80, int(900 / self.speed))
        while self._accum_ms >= interval:
            self._accum_ms -= interval
            if self.index >= len(self.timeline.snapshots) - 1:
                self.paused = True
                break
            self.index += 1

    def draw(self) -> None:
        snap = self.timeline.snapshots[self.index]
        self.screen.fill(BG)
        self._draw_header(snap)
        self._draw_table(snap)
        self._draw_side_panel(snap)
        self._draw_footer()

    def _draw_header(self, snap: ReplaySnapshot) -> None:
        pygame.draw.rect(self.screen, (30, 62, 40), (0, 0, SCREEN_W, 44))
        title = f"Replay  {Path(self.record_path).name}"
        self._text(title, self.fonts["normal"], WHITE, 14, 10)
        state = "PAUSED" if self.paused else "PLAYING"
        info = f"{state}  event {self.index + 1}/{len(self.timeline.snapshots)}  speed x{self.speed:g}"
        self._text(info, self.fonts["small"], YELLOW, 840, 13)

    def _draw_table(self, snap: ReplaySnapshot) -> None:
        self._draw_piles(snap)
        players = sorted(snap.players.values(), key=lambda player: player.seat)
        positions = {
            0: (330, 500, "horizontal"),
            1: (160, 210, "vertical"),
            2: (410, 74, "horizontal"),
            3: (900, 210, "vertical"),
        }
        for player in players:
            x, y, orientation = positions.get(player.seat, (330, 500, "horizontal"))
            self._draw_player(snap, player, x, y, orientation)

    def _draw_piles(self, snap: ReplaySnapshot) -> None:
        self._text(f"Deck: {snap.deck_count}", self.fonts["normal"], LIGHT, 40, 90)
        self._draw_card(50, 125, None)
        self._text("Discard", self.fonts["normal"], LIGHT, 40, 280)
        self._draw_card(50, 315, snap.discard_top)
        if snap.drawn_card is not None:
            self._text("Drawn", self.fonts["normal"], YELLOW, 585, 265)
            self._draw_card(600, 300, snap.drawn_card)

    def _draw_player(self, snap: ReplaySnapshot, player, x: int, y: int, orientation: str) -> None:
        is_current = player.player_id == snap.current_player_id
        color = YELLOW if is_current else WHITE
        label = f"{player.name}  score:{player.total_score}"
        if is_current:
            label += "  <<<"
        self._text(label, self.fonts["small"], color, x, y)
        for pos, value in enumerate(player.hand):
            if orientation == "vertical":
                cx = x
                cy = y + 28 + pos * 58
            else:
                cx = x + pos * (CARD_W + CARD_GAP)
                cy = y + 28
            self._draw_card(cx, cy, value)
            self._text(str(pos + 1), self.fonts["small"], GRAY, cx + 32, cy + CARD_H + 2)

    def _draw_side_panel(self, snap: ReplaySnapshot) -> None:
        panel = pygame.Rect(930, 60, 330, 470)
        pygame.draw.rect(self.screen, PANEL, panel, border_radius=8)
        pygame.draw.rect(self.screen, GRAY, panel, 1, border_radius=8)
        self._text("Event", self.fonts["normal"], YELLOW, panel.x + 16, panel.y + 16)
        self._text(f"#{snap.event_index}  {snap.event_type}", self.fonts["small"], WHITE, panel.x + 16, panel.y + 50)
        self._text(f"Round: {snap.round_number}", self.fonts["small"], LIGHT, panel.x + 16, panel.y + 78)
        self._text(snap.status_text[:32], self.fonts["small"], GREEN, panel.x + 16, panel.y + 106)

        y = panel.y + 150
        self._text("Action Log", self.fonts["normal"], YELLOW, panel.x + 16, y)
        y += 34
        for line in snap.action_log[-10:]:
            self._text(line[:32], self.fonts["small"], WHITE, panel.x + 16, y)
            y += 24

        if snap.round_scores:
            y += 8
            self._text("Round Score", self.fonts["normal"], YELLOW, panel.x + 16, y)
            y += 30
            for score in snap.round_scores[:4]:
                text = f"{score.get('name')}: +{score.get('round_score')} -> {score.get('total_score')}"
                self._text(text[:32], self.fonts["small"], WHITE, panel.x + 16, y)
                y += 24

    def _draw_footer(self) -> None:
        pygame.draw.rect(self.screen, (30, 30, 40), (0, SCREEN_H - 42, SCREEN_W, 42))
        help_text = "Space pause/play    Left/Right step    +/- speed    Home/End jump    Esc exit"
        self._text(help_text, self.fonts["small"], LIGHT, 20, SCREEN_H - 28)

    def _draw_card(self, x: int, y: int, value: Optional[int]) -> None:
        if value is None:
            pygame.draw.rect(self.screen, (58, 64, 76), (x, y, CARD_W, CARD_H), 1, border_radius=5)
            return
        image = self.card_images.get(value)
        if image:
            self.screen.blit(image, (x, y))
        else:
            pygame.draw.rect(self.screen, WHITE, (x, y, CARD_W, CARD_H), border_radius=5)
            self._text(str(value), self.fonts["large"], (20, 20, 24), x + 26, y + 36)
        pygame.draw.rect(self.screen, WHITE, (x, y, CARD_W, CARD_H), 1, border_radius=5)

    def _text(self, text: str, font, color, x: int, y: int) -> None:
        if not text:
            return
        label = font.render(text, True, color)
        self.screen.blit(label, (x, y))


def run(record_path: str) -> None:
    pygame.init()
    _init_scrap()
    pygame.display.set_caption("CABO Replay")
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    clock = pygame.time.Clock()
    resources_dir = os.environ.get(
        "CABO_RESOURCES_DIR",
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources"),
    )
    viewer = ReplayViewer(screen, record_path, resources_dir)

    running = True
    while running:
        dt = clock.tick(30)
        for event in pygame.event.get():
            running = viewer.handle_event(event)
            if not running:
                break
        viewer.tick(dt)
        viewer.draw()
        pygame.display.flip()
    pygame.quit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a CABO game record")
    parser.add_argument("record", help="Path to game_*.json record file")
    args = parser.parse_args()
    run(args.record)


if __name__ == "__main__":
    main()
