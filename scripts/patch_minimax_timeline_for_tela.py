#!/usr/bin/env python3
"""手动挂接 Tela ↔ MiniMax 导演台（通常不必运行：ComfyUI 启动时会自动执行）。

    python3 ComfyUI-Tela-Director/scripts/patch_minimax_timeline_for_tela.py /path/to/ComfyUI/custom_nodes
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from minimax_ui_patch import apply_minimax_ui_patch, default_custom_nodes_dir, locate_timeline, patch_text


def main() -> int:
    if len(sys.argv) > 1 and str(sys.argv[1]).endswith("minimax_timeline.js"):
        path = Path(sys.argv[1])
        original = path.read_text(encoding="utf-8")
        updated = patch_text(original)
        if updated == original:
            print(f"already fully patched: {path}")
            return 0
        path.write_text(updated, encoding="utf-8")
        print(f"patched: {path}")
        return 0

    custom_nodes = Path(sys.argv[1]) if len(sys.argv) > 1 else default_custom_nodes_dir()
    path = locate_timeline(custom_nodes)
    if path is None:
        print(f"minimax_timeline.js not found under {custom_nodes}", file=sys.stderr)
        return 1
    status = apply_minimax_ui_patch(custom_nodes)
    if status == "patched":
        print(f"patched: {path}")
        return 0
    if status == "already":
        print(f"already fully patched: {path}")
        return 0
    if status == "missing_minimax":
        print(f"minimax_timeline.js not found under {custom_nodes}", file=sys.stderr)
        return 1
    print(status, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())