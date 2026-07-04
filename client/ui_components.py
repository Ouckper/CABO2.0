"""Reusable UI widgets: Button, Panel, TextBox."""

from typing import Optional, Tuple

import pygame

WHITE = (255, 255, 255)
GRAY = (180, 180, 180)
DARK_GRAY = (60, 60, 70)
BLUE = (70, 130, 180)
BLUE_HOVER = (100, 160, 210)
BLUE_ACTIVE = (120, 180, 230)
DISABLED = (100, 100, 100)
BLACK = (0, 0, 0)
YELLOW = (255, 255, 0)
GREEN = (100, 200, 100)

_scrap_available = False


def _init_scrap() -> None:
    global _scrap_available
    try:
        pygame.scrap.init()
        _scrap_available = True
    except Exception:
        _scrap_available = False


def _get_clipboard_text() -> str:
    if not _scrap_available:
        return ""
    try:
        pasted = pygame.scrap.get(pygame.SCRAP_TEXT)
        if pasted:
            text = pasted if isinstance(pasted, str) else pasted.decode("utf-8", errors="replace")
            return text.replace("\x00", "").strip()
    except Exception:
        return ""
    return ""


class Button:
    def __init__(self, x: int, y: int, w: int, h: int, text: str, font, color=BLUE):
        self.rect = pygame.Rect(x, y, w, h)
        self.text = text
        self.font = font
        self.color = color
        self.disabled_color = DISABLED
        self.hover_color = BLUE_HOVER
        self.enabled = True
        self._hovered = False

    def draw(self, screen):
        if not self.enabled:
            c = self.disabled_color
        elif self._hovered:
            c = self.hover_color
        else:
            c = self.color

        pygame.draw.rect(screen, c, self.rect, border_radius=6)
        pygame.draw.rect(screen, WHITE, self.rect, width=2, border_radius=6)

        label = self.font.render(self.text, True, WHITE)
        screen.blit(label, (
            self.rect.centerx - label.get_width() // 2,
            self.rect.centery - label.get_height() // 2,
        ))

    def is_clicked(self, pos: Tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(pos)

    def update_hover(self, pos: Tuple[int, int]) -> None:
        self._hovered = self.enabled and self.rect.collidepoint(pos)


class Panel:
    def __init__(self, x: int, y: int, w: int, h: int, color=DARK_GRAY, border=True):
        self.rect = pygame.Rect(x, y, w, h)
        self.color = color
        self.border = border

    def draw(self, screen):
        pygame.draw.rect(screen, self.color, self.rect, border_radius=8)
        if self.border:
            pygame.draw.rect(screen, GRAY, self.rect, width=1, border_radius=8)


class TextBox:
    def __init__(self, x: int, y: int, w: int, h: int, font, placeholder: str = ""):
        self.rect = pygame.Rect(x, y, w, h)
        self.font = font
        self.placeholder = placeholder
        self.text = ""
        self.active = False
        self._cursor_visible = True
        self._cursor_timer = 0

    def handle_event(self, event) -> None:
        if not self.active:
            return

        if event.type == pygame.TEXTINPUT:
            self.text += event.text

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key == pygame.K_RETURN:
                self.active = False
            elif event.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
                pasted = _get_clipboard_text()
                if pasted:
                    self.text += pasted

    def check_click(self, pos: Tuple[int, int]) -> None:
        self.active = self.rect.collidepoint(pos)

    def draw(self, screen, dt_ms: int = 0):
        color = BLUE_ACTIVE if self.active else GRAY
        pygame.draw.rect(screen, DARK_GRAY, self.rect, border_radius=4)
        pygame.draw.rect(screen, color, self.rect, width=2, border_radius=4)

        display = self.text if self.text else self.placeholder
        txt_color = WHITE if self.text else (120, 120, 120)
        label = self.font.render(display, True, txt_color)
        screen.blit(label, (self.rect.x + 8, self.rect.centery - label.get_height() // 2))

        if self.active:
            self._cursor_timer += dt_ms
            if self._cursor_timer % 1000 < 500:
                cx = self.rect.x + 8 + (label.get_width() if self.text else 0)
                pygame.draw.line(screen, WHITE, (cx, self.rect.y + 8), (cx, self.rect.bottom - 8), 2)
