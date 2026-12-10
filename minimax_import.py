"""Resolve ComfyUI_MiniMaxH3_Director on disk and import lib.* (video/audio IO)."""

from __future__ import annotations

import importlib
import sys
from functools import lru_cache
from pathlib import Path

_MINIMAX_DIR_NAMES = (
    "ComfyUI_MiniMaxH3_Director",
    "ComfyUI-MiniMaxH3-Director",
    "ComfyUI_MiniMaxH3_Director-main",
)


def custom_nodes_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def find_minimax_root() -> Path | None:
    cn = custom_nodes_dir()
    for name in _MINIMAX_DIR_NAMES:
        root = cn / name
        if (root / "lib" / "video_io.py").is_file():
            return root
    return None


@lru_cache(maxsize=8)
def import_minimax_attr(dotted: str, attr: str):
    """Import attribute from MiniMax plugin, e.g. ('lib.video_io', 'load_reference_video_clip')."""
    root = find_minimax_root()
    if root is None:
        cn = custom_nodes_dir()
        raise ImportError(
            "未在 custom_nodes 找到 ComfyUI_MiniMaxH3_Director。"
            f" 请 clone: https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director （目录期望在 {cn} 下）"
        )
    cn_s = str(custom_nodes_dir())
    root_s = str(root)
    for path in (cn_s, root_s):
        if path not in sys.path:
            sys.path.insert(0, path)
    candidates = [
        f"ComfyUI_MiniMaxH3_Director.{dotted}",
        dotted,
        f"{root.name.replace('-', '_')}.{dotted}",
    ]
    last_exc: ImportError | None = None
    seen = set()
    for mod_name in candidates:
        if mod_name in seen:
            continue
        seen.add(mod_name)
        try:
            mod = importlib.import_module(mod_name)
            return getattr(mod, attr)
        except ImportError as exc:
            last_exc = exc
    raise ImportError(
        f"无法导入 MiniMax {dotted}.{attr}（插件路径: {root}）。"
        f" 请执行: pip install -r {root}/requirements.txt（含 opencv-python-headless）"
    ) from last_exc