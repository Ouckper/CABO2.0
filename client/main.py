"""CABO Game Client - entry point with online play and replay viewer."""

from __future__ import annotations

import os
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from client.game_state import ClientGameState
from client.input_handler import InputHandler
from client.network import GameClient
from client.renderer import Renderer
from client.replay import ReplayViewer
from client.ui_components import Button, TextBox, _init_scrap


SCREEN_W = 1280
SCREEN_H = 720

BG_COLOR = (39, 82, 55)
WHITE = (248, 248, 248)
GRAY = (160, 160, 170)
YELLOW = (255, 210, 60)
BLUE = (65, 130, 200)
RED = (220, 70, 80)
ORANGE = (240, 150, 50)
PURPLE = (140, 100, 210)

PHASE_LOBBY = "lobby"
PHASE_PLAYING = "playing"
PHASE_SCORING = "scoring"
PHASE_GAME_OVER = "game_over"


def get_fonts() -> dict:
    for name in ("microsoft yahei", "simhei", "msyh", "simsun", "arial unicode ms", "segoe ui", "arial"):
        try:
            return {
                "small": pygame.font.SysFont(name, 18),
                "normal": pygame.font.SysFont(name, 24),
                "large": pygame.font.SysFont(name, 32),
                "huge": pygame.font.SysFont(name, 48),
            }
        except Exception:
            continue
    return {
        "small": pygame.font.Font(None, 18),
        "normal": pygame.font.Font(None, 24),
        "large": pygame.font.Font(None, 32),
        "huge": pygame.font.Font(None, 48),
    }


class ConnectionScreen:
    def __init__(self, fonts: dict):
        self.fonts = fonts
        self.ip_box = TextBox(500, 240, 280, 40, fonts["normal"], "服务器IP地址")
        self.port_box = TextBox(500, 300, 280, 40, fonts["normal"], "8765")
        self.name_box = TextBox(500, 360, 280, 40, fonts["normal"], "你的名字")
        self.connect_btn = Button(530, 420, 220, 44, "连接", fonts["normal"], BLUE)
        self.replay_box = TextBox(360, 545, 520, 36, fonts["small"], "records/auto/game_xxxxxxxxxxxx.json")
        self.replay_btn = Button(900, 545, 160, 36, "重放记录", fonts["small"], PURPLE)
        self.ip_box.active = True
        self.status = ""

    def handle_event(self, event) -> Optional[dict]:
        self.ip_box.handle_event(event)
        self.port_box.handle_event(event)
        self.name_box.handle_event(event)
        self.replay_box.handle_event(event)

        if event.type == pygame.MOUSEBUTTONDOWN:
            if self.connect_btn.is_clicked(event.pos):
                return {
                    "mode": "connect",
                    "host": self.ip_box.text.strip(),
                    "port": self.port_box.text.strip(),
                    "name": self.name_box.text.strip(),
                }
            if self.replay_btn.is_clicked(event.pos):
                return {
                    "mode": "replay",
                    "record": self.replay_box.text.strip(),
                }
            self.ip_box.check_click(event.pos)
            self.port_box.check_click(event.pos)
            self.name_box.check_click(event.pos)
            self.replay_box.check_click(event.pos)

        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            if self.ip_box.active:
                self.ip_box.active = False
                self.port_box.active = True
            elif self.port_box.active:
                self.port_box.active = False
                self.name_box.active = True
            elif self.name_box.active:
                self.name_box.active = False
                self.replay_box.active = True
            elif self.replay_box.active:
                self.replay_box.active = False
                self.ip_box.active = True

        return None

    def draw(self, screen, dt_ms: int = 0) -> None:
        screen.fill(BG_COLOR)

        title = self.fonts["huge"].render("CABO", True, WHITE)
        screen.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 90))
        subtitle = self.fonts["normal"].render("卡牌记忆游戏", True, GRAY)
        screen.blit(subtitle, (SCREEN_W // 2 - subtitle.get_width() // 2, 150))

        for y, label in [(240, "服务器地址:"), (300, "端口:"), (360, "名字:")]:
            rendered = self.fonts["normal"].render(label, True, GRAY)
            screen.blit(rendered, (440 - rendered.get_width(), y + 8))

        self.ip_box.draw(screen, dt_ms)
        self.port_box.draw(screen, dt_ms)
        self.name_box.draw(screen, dt_ms)
        self.connect_btn.draw(screen)

        section = self.fonts["normal"].render("对局记录重放", True, YELLOW)
        screen.blit(section, (360, 505))
        self.replay_box.draw(screen, dt_ms)
        self.replay_btn.draw(screen)

        if self.status:
            rendered = self.fonts["normal"].render(self.status, True, RED)
            screen.blit(rendered, (SCREEN_W // 2 - rendered.get_width() // 2, 635))


def run_connection(screen, clock, fonts) -> Optional[dict]:
    conn = ConnectionScreen(fonts)
    while True:
        dt = clock.tick(30)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            result = conn.handle_event(event)
            if not result:
                continue
            if result.get("mode") == "replay":
                record = result.get("record", "")
                if not record:
                    conn.status = "请输入对局记录文件路径"
                    continue
                if not os.path.exists(record):
                    conn.status = "对局记录文件不存在"
                    continue
                return result
            try:
                port = int(result["port"])
            except ValueError:
                conn.status = "端口必须是数字"
                continue
            if not result["host"] or not result["name"]:
                conn.status = "请填写所有连接字段"
                continue
            result["port"] = port
            return result

        conn.draw(screen, dt)
        pygame.display.flip()


def run_replay_screen(screen, clock, record_path: str, resources_dir: str, fonts: dict) -> None:
    try:
        viewer = ReplayViewer(screen, record_path, resources_dir)
    except Exception as exc:
        _show_error_until_input(screen, clock, fonts, f"无法打开重放文件: {exc}")
        return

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


def _show_error_until_input(screen, clock, fonts: dict, message: str) -> None:
    waiting = True
    while waiting:
        clock.tick(30)
        for event in pygame.event.get():
            if event.type in (pygame.QUIT, pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                waiting = False
        screen.fill(BG_COLOR)
        rendered = fonts["normal"].render(message, True, RED)
        screen.blit(rendered, (SCREEN_W // 2 - rendered.get_width() // 2, SCREEN_H // 2))
        pygame.display.flip()


def main() -> None:
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    _init_scrap()
    pygame.key.start_text_input()
    pygame.display.set_caption("CABO Card Game")
    clock = pygame.time.Clock()
    fonts = get_fonts()
    resources_dir = os.environ.get(
        "CABO_RESOURCES_DIR",
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources"),
    )

    while True:
        result = run_connection(screen, clock, fonts)
        if result is None:
            break
        if result.get("mode") == "replay":
            run_replay_screen(screen, clock, result["record"], resources_dir, fonts)
            continue

        if not run_online_game(screen, clock, fonts, resources_dir, result):
            break

    pygame.quit()


def run_online_game(screen, clock, fonts: dict, resources_dir: str, connection: dict) -> bool:
    host = connection["host"]
    port = connection["port"]
    name = connection["name"]

    state = ClientGameState()
    client = GameClient()
    client.start(host, port)

    connected = False
    join_sent = False
    connect_timeout = 0
    while not connected and connect_timeout < 600:
        dt = clock.tick(30)
        connect_timeout += 1

        if client.is_connected and not join_sent:
            client.send({"type": "join", "name": name})
            join_sent = True

        for msg in client.poll_messages():
            if msg.get("type") == "connection_failed":
                connected = False
                break
            if msg.get("type") == "welcome":
                connected = True
                state.apply_message(msg)
                break

        if not connected and (client.error or connect_timeout >= 600):
            break

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                client.stop()
                return False

        screen.fill(BG_COLOR)
        status = fonts["large"].render(f"正在连接 {host}:{port}...", True, WHITE)
        screen.blit(status, (SCREEN_W // 2 - status.get_width() // 2, SCREEN_H // 2))
        pygame.display.flip()

    if not connected:
        client.stop()
        return True

    renderer = Renderer(screen, resources_dir, fonts)
    input_handler = InputHandler(renderer, fonts)
    running = True
    client_phase = PHASE_LOBBY
    return_to_connect = False

    while running:
        dt = clock.tick(30)
        state.tick()

        for msg in client.poll_messages():
            if msg.get("type") == "disconnected":
                running = False
                break
            state.apply_message(msg)

        if state.game_over:
            client_phase = PHASE_GAME_OVER
        elif state.phase == "scoring":
            client_phase = PHASE_SCORING
        elif state.is_playing:
            client_phase = PHASE_PLAYING
        elif state.is_connected:
            client_phase = PHASE_LOBBY

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                return_to_connect = False
            elif client_phase == PHASE_LOBBY:
                _handle_lobby_event(event, client, state)
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    mx, my = event.pos
                    if 540 <= mx <= 740 and 570 <= my <= 614:
                        running = False
                        return_to_connect = True
            elif client_phase == PHASE_PLAYING:
                action = input_handler.handle_event(event, state)
                if action:
                    client.send(action)
            elif client_phase == PHASE_SCORING:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                    client.send({"type": "ready"})
                if event.type == pygame.MOUSEBUTTONDOWN:
                    client.send({"type": "ready"})
            elif client_phase == PHASE_GAME_OVER:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                    client.send({"type": "back_to_lobby"})
                if event.type == pygame.MOUSEBUTTONDOWN:
                    client.send({"type": "back_to_lobby"})

        renderer.draw(state, client_phase)
        pygame.display.flip()

    client.stop()
    return return_to_connect


def _handle_lobby_event(event, client: GameClient, state: ClientGameState) -> None:
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
        return
    mx, my = event.pos
    if 1040 <= mx <= 1220 and 620 <= my <= 660:
        client.send({"type": "analysis_request", "report": "summary"})
        state.notification = "正在刷新服务器分析报告..."
    elif state.my_seat == 0:
        if 540 <= mx <= 740 and 490 <= my <= 540:
            client.send({"type": "start_game"})
            state.notification = "正在开始游戏..."
        elif 400 <= mx <= 488 and 440 <= my <= 472:
            client.send({"type": "add_ai", "difficulty": "easy"})
            state.notification = "正在添加简单AI..."
        elif 494 <= mx <= 582 and 440 <= my <= 472:
            client.send({"type": "add_ai", "difficulty": "medium"})
            state.notification = "正在添加中等AI..."
        elif 588 <= mx <= 676 and 440 <= my <= 472:
            client.send({"type": "add_ai", "difficulty": "hard"})
            state.notification = "正在添加困难AI..."
        elif 682 <= mx <= 770 and 440 <= my <= 472:
            client.send({"type": "add_ai", "difficulty": "expert"})
            state.notification = "正在添加专家AI..."
        elif 776 <= mx <= 864 and 440 <= my <= 472:
            client.send({"type": "remove_ai"})
            state.notification = "正在删除AI..."


if __name__ == "__main__":
    main()
