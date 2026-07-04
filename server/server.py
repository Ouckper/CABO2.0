import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import websockets
from websockets.server import WebSocketServerProtocol

from .ai_player import ai_decide, normalize_difficulty
from .game_engine import GameEngine
from .matchmaking import make_matches
from .models import GamePhase
from .protocol import decode, encode
from .rating import rate_stats_report
from .stats import analyze_records

logger = logging.getLogger("cabo.server")


class CaboServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8765, record_dir: str = "records"):
        self.host = host
        self.port = port
        self.record_dir = record_dir
        self.engine = GameEngine(record_dir=record_dir)
        self._connections: Dict[str, WebSocketServerProtocol] = {}
        self._ws_to_player: Dict[WebSocketServerProtocol, str] = {}

    async def handler(self, websocket: WebSocketServerProtocol) -> None:
        player_id: Optional[str] = None

        try:
            async for raw in websocket:
                try:
                    msg = decode(raw)
                except json.JSONDecodeError:
                    await self._send(websocket, {"type": "error", "message": "Invalid JSON"})
                    continue

                msg_type = msg.get("type", "")

                if msg_type == "join":
                    player_id = await self._handle_join(websocket, msg)

                elif msg_type == "add_ai":
                    player_id = await self._handle_add_ai(websocket, player_id, msg)

                elif msg_type == "remove_ai":
                    await self._handle_remove_ai(websocket, player_id)

                elif msg_type == "analysis_request":
                    await self._handle_analysis_request(websocket, msg)

                elif msg_type == "start_game":
                    if player_id is None:
                        await self._send(websocket, {"type": "error", "message": "Join first"})
                        continue
                    if not self.engine.is_lobby_host(player_id):
                        await self._send(websocket, {"type": "error", "message": "Only the host can start the game"})
                        continue
                    results = self.engine.start_game()
                    await self._dispatch(results)
                    await self._schedule_ai_turns(results)

                elif msg_type == "back_to_lobby":
                    if player_id is None:
                        await self._send(websocket, {"type": "error", "message": "Join first"})
                        continue
                    if not self.engine.is_lobby_host(player_id):
                        await self._send(websocket, {"type": "error", "message": "Only the host can reset the lobby"})
                        continue
                    results = self.engine.reset_to_lobby()
                    await self._dispatch(results)

                elif msg_type == "ready":
                    if player_id is None:
                        continue
                    results = self.engine.confirm_round(player_id)
                    await self._dispatch(results)
                    await self._schedule_ai_turns(results)

                elif msg_type in ("action", "swap", "match", "discard_skill", "discard"):
                    if player_id is None:
                        await self._send(websocket, {"type": "error", "message": "Join first"})
                        continue
                    results = self.engine.process_action(player_id, msg)
                    await self._dispatch(results)
                    await self._schedule_ai_turns(results)

                else:
                    await self._send(websocket, {"type": "error", "message": f"Unknown message type: {msg_type}"})

        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Connection closed: {player_id}")
        finally:
            if player_id:
                self._handle_disconnect(player_id, websocket)

    async def _handle_join(self, websocket: WebSocketServerProtocol, msg: Dict) -> Optional[str]:
        name = msg.get("name", "Player").strip() or "Player"
        player = self.engine.add_player(name)

        if player is None:
            await self._send(websocket, {"type": "error", "message": "Game is full or already started"})
            return None

        self._connections[player.player_id] = websocket
        self._ws_to_player[websocket] = player.player_id

        await self._send(websocket, {
            "type": "welcome",
            "player_id": player.player_id,
            "name": player.name,
            "seat": player.seat,
        })

        await self._broadcast({
            "type": "player_joined",
            "player_name": player.name,
            "player_count": len(self.engine.players),
        })

        logger.info(f"Player joined: {player.name} (seat {player.seat}, {len(self.engine.players)}/4)")
        return player.player_id

    async def _handle_add_ai(self, websocket: WebSocketServerProtocol, player_id: str, msg: Dict) -> Optional[str]:
        if player_id is None:
            await self._send(websocket, {"type": "error", "message": "Join first"})
            return player_id
        if not self.engine.is_lobby_host(player_id):
            await self._send(websocket, {"type": "error", "message": "Only the host can add AI players"})
            return player_id

        ai_number = sum(1 for player in self.engine.players if player.is_ai) + 1
        default_order = ["easy", "medium", "hard", "expert"]
        difficulty = normalize_difficulty(msg.get("difficulty", default_order[(ai_number - 1) % len(default_order)]))
        name = f"AI_{ai_number}_{difficulty.value}"
        player = self.engine.add_ai_player(name, difficulty)
        if player is None:
            await self._send(websocket, {"type": "error", "message": "Cannot add AI (game full or already started)"})
            return player_id

        await self._broadcast({
            "type": "player_joined",
            "player_name": player.name,
            "ai_difficulty": player.ai_difficulty.value,
            "player_count": len(self.engine.players),
        })
        logger.info(f"AI player added: {player.name} (seat {player.seat}, {len(self.engine.players)}/4)")
        return player_id

    async def _handle_remove_ai(self, websocket: WebSocketServerProtocol, player_id: Optional[str]) -> None:
        if player_id is None:
            await self._send(websocket, {"type": "error", "message": "Join first"})
            return
        if not self.engine.is_lobby_host(player_id):
            await self._send(websocket, {"type": "error", "message": "Only the host can remove AI players"})
            return

        target = self.engine.remove_latest_ai()
        if target is None:
            await self._send(websocket, {"type": "error", "message": "Cannot remove AI (none available or game already started)"})
            return

        name = target.name
        await self._broadcast({
            "type": "player_left",
            "player_name": name,
            "player_count": len(self.engine.players),
        })
        logger.info(f"AI player removed: {name} ({len(self.engine.players)}/4)")

    async def _handle_analysis_request(self, websocket: WebSocketServerProtocol, msg: Dict) -> None:
        report_name = msg.get("report", "summary")
        try:
            data = self._build_analysis_report(report_name)
        except Exception as exc:
            await self._send(websocket, {
                "type": "analysis_report",
                "report": report_name,
                "ok": False,
                "error": str(exc),
            })
            return

        await self._send(websocket, {
            "type": "analysis_report",
            "report": report_name,
            "ok": True,
            "data": data,
        })

    def _build_analysis_report(self, report_name: str) -> Dict[str, Any]:
        root = Path(self.record_dir)
        calibration_dir = root / "calibration"

        if report_name == "calibration":
            return self._load_json_if_exists(calibration_dir / "calibration.json")
        if report_name == "rating":
            return self._load_json_if_exists(calibration_dir / "rating.json")
        if report_name == "matches":
            rating = self._load_or_build_rating(root, calibration_dir)
            return self._build_match_report(rating)
        if report_name == "summary":
            rating = self._load_or_build_rating(root, calibration_dir)
            matches = self._build_match_report(rating)
            calibration = self._load_json_if_exists(calibration_dir / "calibration.json", default={})
            return {
                "ratings": rating.get("by_ai_difficulty", []),
                "matches": matches.get("matches", []),
                "calibration": {
                    "expected_order_met": calibration.get("expected_order_met"),
                    "observed_order": calibration.get("observed_order", []),
                    "notes": calibration.get("notes", []),
                },
            }
        raise ValueError(f"Unknown analysis report: {report_name}")

    def _build_match_report(self, rating: Dict[str, Any]) -> Dict[str, Any]:
        table_size = min(4, len(rating.get("by_ai_difficulty", [])))
        if table_size >= 2:
            return make_matches(rating, group="by_ai_difficulty", table_size=table_size)
        return {"schema_version": 2, "group": "by_ai_difficulty", "mode": "rating", "table_size": 4, "matches": [], "tables": [], "unmatched": []}

    def _load_or_build_rating(self, root: Path, calibration_dir: Path) -> Dict[str, Any]:
        rating_path = calibration_dir / "rating.json"
        if rating_path.exists():
            return self._load_json_if_exists(rating_path)

        record_inputs = []
        if (calibration_dir / "records").exists():
            record_inputs.append(str(calibration_dir / "records"))
        if root.exists():
            record_inputs.append(str(root))
        paths = self._collect_record_paths_recursive(record_inputs)
        stats = analyze_records(paths)
        return rate_stats_report(stats)

    def _collect_record_paths_recursive(self, inputs: List[str]) -> List[Path]:
        paths: List[Path] = []
        for raw in inputs:
            path = Path(raw)
            if path.is_dir():
                paths.extend(sorted(path.rglob("game_*.json")))
            elif path.is_file():
                paths.append(path)
        return paths

    def _load_json_if_exists(self, path: Path, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not path.exists():
            if default is not None:
                return default
            raise FileNotFoundError(f"Report not found: {path}")
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _handle_disconnect(self, player_id: str, websocket: WebSocketServerProtocol) -> None:
        removed = self.engine.remove_player(player_id)
        self._connections.pop(player_id, None)
        self._ws_to_player.pop(websocket, None)

        if removed:
            name = removed.name
            # If only AI players remain in lobby, clear them all
            ai_names = self.engine.clear_ai_players_if_no_humans_in_lobby()
            if ai_names:
                logger.info(f"Player disconnected: {name}, cleared AI players: {ai_names}")
                async def notify_clear():
                    await self._broadcast({
                        "type": "player_left",
                        "player_id": player_id,
                        "player_name": name,
                        "player_count": 0,
                    })
                asyncio.create_task(notify_clear())
            else:
                async def notify():
                    await self._broadcast({
                        "type": "player_left",
                        "player_id": player_id,
                        "player_name": name,
                        "player_count": len(self.engine.players),
                    })
                asyncio.create_task(notify())
                logger.info(f"Player disconnected: {name}")

    async def _dispatch(self, messages) -> None:
        for target_id, msg in messages:
            if target_id is None:
                await self._broadcast(msg)
            else:
                await self._send_to(target_id, msg)

    async def _send(self, ws: WebSocketServerProtocol, msg: Dict[str, Any]) -> None:
        try:
            await ws.send(encode(msg))
        except websockets.exceptions.ConnectionClosed:
            pass

    async def _send_to(self, player_id: str, msg: Dict[str, Any]) -> None:
        ws = self._connections.get(player_id)
        if ws:
            await self._send(ws, msg)

    async def _broadcast(self, msg: Dict[str, Any]) -> None:
        if not self._connections:
            return
        raw = encode(msg)
        tasks = []
        for ws in self._connections.values():
            try:
                tasks.append(ws.send(raw))
            except websockets.exceptions.ConnectionClosed:
                pass
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for r in results:
                if isinstance(r, Exception):
                    logger.warning(f"Broadcast error: {r}")

    async def _schedule_ai_turns(self, messages: List) -> None:
        """Check dispatched messages for AI triggers and schedule AI responses."""
        for target_id, msg in messages:
            if target_id is not None and msg.get("type") in ("available_actions", "decision_needed"):
                player = self.engine._find_player(target_id)
                if player and player.is_ai:
                    asyncio.create_task(self._run_ai_turn(target_id))

    async def _run_ai_turn(self, player_id: str) -> None:
        """Wait briefly, then make an AI decision and process it."""
        await asyncio.sleep(1.5)

        player = self.engine._find_player(player_id)
        if not player or not player.is_ai:
            return

        action = ai_decide(self.engine, player)
        logger.info(f"AI {player.name} action: {action}")

        results = self.engine.process_action(player_id, action)
        await self._dispatch(results)
        await self._schedule_ai_turns(results)

    async def start(self) -> None:
        logger.info(f"CABO Server starting on {self.host}:{self.port}")
        async with websockets.serve(self.handler, self.host, self.port):
            logger.info("Server ready, waiting for connections...")
            await asyncio.Future()

    def run(self) -> None:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
        asyncio.run(self.start())
