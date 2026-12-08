"""Font loading with CJK support.

pygame's SysFont/match_font can fail on Windows when the font registry
contains non-string values (e.g. the REG_DWORD ``sdk_init_timestamp``).
In pygame 2.6.1 that raises ``TypeError: expected str, bytes or os.PathLike
object, not int`` and the client silently falls back to the built-in font,
which has no Chinese glyphs (all Chinese text shows up as boxes).

To stay independent of the system font registry we load a known CJK font
file directly, and only fall back to registry lookup afterwards.
"""

from __future__ import annotations

import os
import sys
from typing import Dict, Iterator, Optional

import pygame

DEFAULT_SIZES: Dict[str, int] = {
    "small": 18,
    "normal": 24,
    "large": 32,
    "huge": 48,
}


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _candidate_font_files() -> Iterator[str]:
    """Yield font file paths, most preferred first."""
    env_font = os.environ.get("CABO_FONT_FILE")
    if env_font:
        yield env_font

    # Fonts bundled with the project take priority over system fonts.
    resources_dir = os.environ.get("CABO_RESOURCES_DIR") or os.path.join(_project_root(), "resources")
    bundled_dir = os.path.join(resources_dir, "fonts")
    if os.path.isdir(bundled_dir):
        for name in sorted(os.listdir(bundled_dir)):
            if name.lower().endswith((".ttf", ".ttc", ".otf")):
                yield os.path.join(bundled_dir, name)

    # Windows
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in (
        "msyh.ttc",       # Microsoft YaHei
        "msyhbd.ttc",
        "simhei.ttf",     # SimHei
        "simsun.ttc",     # SimSun
        "Deng.ttf",       # DengXian
        "msjh.ttc",       # Microsoft JhengHei
    ):
        yield os.path.join(win_fonts, name)

    # macOS
    for path in (
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ):
        yield path

    # Linux
    for path in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
    ):
        yield path


def _load_family(path: str, sizes: Dict[str, int]) -> Dict[str, pygame.font.Font]:
    return {key: pygame.font.Font(path, size) for key, size in sizes.items()}


def get_fonts(sizes: Optional[Dict[str, int]] = None) -> Dict[str, pygame.font.Font]:
    """Return a dict of pygame fonts that can render Chinese text."""
    sizes = dict(DEFAULT_SIZES if sizes is None else sizes)

    for path in _candidate_font_files():
        if not os.path.isfile(path):
            continue
        try:
            return _load_family(path, sizes)
        except (pygame.error, OSError):
            continue

    # Registry-based lookup: works on healthy systems, but is wrapped because
    # pygame 2.6.1 can raise on malformed font registry entries. match_font
    # returns None for unknown names, unlike SysFont which silently falls back
    # to the built-in (non-CJK) font.
    for name in ("microsoft yahei", "simhei", "msyh", "simsun", "arial unicode ms", "segoe ui", "arial"):
        try:
            path = pygame.font.match_font(name)
        except Exception:
            continue
        if not path:
            continue
        try:
            return _load_family(path, sizes)
        except (pygame.error, OSError):
            continue

    print(
        "[fonts] WARNING: no CJK-capable font found; Chinese text may render as boxes.",
        file=sys.stderr,
    )
    return {key: pygame.font.Font(None, size) for key, size in sizes.items()}
