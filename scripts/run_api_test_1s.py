#!/usr/bin/env python3
"""Queue a short 2×~1s segment Tela Director smoke test via ComfyUI /prompt."""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
import uuid

FRAMES_PER_SEG = 22  # 17×1+5; ~0.92s @ 24fps (MiniMax 网格下最接近 1s)
W, H = 320, 576
REF = "001.jpg"
HOST = "127.0.0.1"
PORT = 6006


def main() -> int:
    timeline = {
        "version": 5,
        "frameRate": 24,
        "totalFrames": FRAMES_PER_SEG * 2,
        "width": W,
        "height": H,
        "refMaxSize": 864,
        "output": {
            "width": W,
            "height": H,
            "longEdge": 864,
            "continuityEnabled": False,
        },
        "global": {"commonEnabled": False, "prompt": "Natural light."},
        "segments": [
            {
                "prompt": "<Picture 1> turns head slightly left.",
                "frameCount": FRAMES_PER_SEG,
                "durationSec": round(FRAMES_PER_SEG / 24, 3),
                "continuityFromPrev": False,
                "refs": [{"imageFile": REF}],
            },
            {
                "prompt": "<Picture 1> looks toward camera.",
                "frameCount": FRAMES_PER_SEG,
                "durationSec": round(FRAMES_PER_SEG / 24, 3),
                "continuityFromPrev": False,
                "refs": [{"imageFile": REF}],
            },
        ],
        "batchWorkspaces": {"r2v": {"segments": [], "globalCommon": {}}},
    }
    workflow = {
        "1": {
            "class_type": "MieTelaDirectorReferenceToVideo",
            "inputs": {
                "checkpoint": "10Eros_Max_8stepTurbo_v1.0_ref2va-native_int8_mseclip_local_HQ_tela.safetensors",
                "text_encoder": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
                "video_vae": "minimax_h3_video_vae_int8_convrot.safetensors",
                "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
                "task_type": "r2v — 参考主体生视频(Reference to Video)",
                "frame_rate": 24,
                "width": W,
                "height": H,
                "ref_max_size": 864,
                "total_frames": FRAMES_PER_SEG * 2,
                "global_prompt": "",
                "timeline_data": json.dumps(timeline, ensure_ascii=False),
                "seed": 42,
                "sampler": "euler",
                "steps": 4,
                "scheduler": "default",
                "denoise": 1.0,
                "video_shift": 6.0,
                "audio_shift": 3.0,
                "attention": "spark",
                "vram_budget": "auto",
                "custom_vram_budget": "",
                "continuity": "关闭",
                "continuity_frames": 22,
                "force_single_pass": True,
                "clear_vram_between_segments": True,
            },
        },
        "2": {
            "class_type": "SaveImage",
            "inputs": {"images": ["1", 0], "filename_prefix": "tela_1s_seg_test"},
        },
    }
    payload = {"prompt": workflow, "client_id": str(uuid.uuid4())}
    base = f"http://{HOST}:{PORT}"
    req = urllib.request.Request(
        f"{base}/prompt",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        print(exc.read().decode()[:4000], file=sys.stderr)
        return 1
    pid = data.get("prompt_id")
    if data.get("node_errors"):
        print("node_errors:", json.dumps(data["node_errors"], ensure_ascii=False), file=sys.stderr)
    print("prompt_id:", pid)
    if not pid:
        return 1
    for i in range(720):
        time.sleep(5)
        with urllib.request.urlopen(f"{base}/history/{pid}", timeout=60) as hr:
            hist = json.loads(hr.read().decode())
        if pid not in hist:
            if i % 12 == 0:
                print(f"waiting… {i * 5}s")
            continue
        entry = hist[pid]
        if entry.get("status", {}).get("completed"):
            out = entry.get("outputs", {})
            imgs = out.get("2", {}).get("images", [])
            print(f"done saved_frames={len(imgs)} prefix=tela_1s_seg_test")
            for v in out.get("1", {}).values():
                if isinstance(v, list) and v and isinstance(v[0], str) and "Tela" in v[0]:
                    print("--- report ---")
                    print("\n".join(v[:40]))
            return 0
        if entry.get("status", {}).get("status_str") == "error":
            print(json.dumps(entry, ensure_ascii=False)[:8000], file=sys.stderr)
            return 2
    print("timeout", file=sys.stderr)
    return 3


if __name__ == "__main__":
    raise SystemExit(main())