#!/usr/bin/env python3
"""在 ComfyUI 环境 smoke：MiniMax video_io 导入 + 可选解码 input 里的 mp4。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMFY_ROOT = Path(__file__).resolve().parents[2].parent  # .../ComfyUI
sys.path.insert(0, str(ROOT))
if COMFY_ROOT.is_dir():
    sys.path.insert(0, str(COMFY_ROOT))
    import os

    os.chdir(COMFY_ROOT)

from minimax_import import find_minimax_root, import_minimax_attr


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--video", default="", help="input 目录下的文件名，如 guide.mp4")
    p.add_argument("--frames", type=int, default=22)
    args = p.parse_args()

    root = find_minimax_root()
    print(f"minimax_root={root}")
    load_clip = import_minimax_attr("lib.video_io", "load_reference_video_clip")
    print("import load_reference_video_clip: OK")

    if not args.video:
        print("skip decode (--video 未指定)")
        return 0

    import folder_paths

    name = Path(args.video).name
    timeline = {
        "frameRate": 24,
        "refMaxSize": 864,
        "output": {"longEdge": 864, "width": 480, "height": 864},
    }
    tensor = load_clip(
        {"videoFile": name, "type": "input", "subfolder": ""},
        timeline,
        args.frames,
    )
    if tensor is None:
        print(f"FAIL: decode returned None for {name}")
        return 1
    print(f"decode OK: shape={tuple(tensor.shape)} dtype={tensor.dtype}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())