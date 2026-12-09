#!/usr/bin/env python3
"""4×~1s 段 r2v 测试：导出带音频的 MP4（CreateVideo + SaveVideo）。"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
import uuid

FRAMES_PER_SEG = 22  # ~1s / 段（17×1+5）
SEG_PROMPTS = [
    "<Picture 1> dances energetically, rhythmic body movement, full body visible.",
    "<Picture 1> smiles warmly, natural relaxed expression.",
    "<Picture 1> waves hello at the camera, friendly greeting gesture.",
    "<Picture 1> dances again with cheerful energy, different dance moves.",
]
W, H = 320, 576
REF = "001.jpg"
HOST = "127.0.0.1"
PORT = 6006


def main() -> int:
    segments = []
    for i, prompt in enumerate(SEG_PROMPTS, start=1):
        segments.append({
            "prompt": prompt,
            "frameCount": FRAMES_PER_SEG,
            "durationSec": round(FRAMES_PER_SEG / 24, 3),
            "continuityFromPrev": i > 1,
            "refs": [{"imageFile": REF, "index": 0}],
        })
    total = FRAMES_PER_SEG * len(SEG_PROMPTS)
    timeline = {
        "version": 5,
        "frameRate": 24,
        "totalFrames": total,
        "width": W,
        "height": H,
        "refMaxSize": 864,
        "output": {
            "width": W,
            "height": H,
            "longEdge": 864,
            "continuityEnabled": False,
        },
        "global": {
            "commonEnabled": True,
            "prompt": "Same person throughout. Stable identity. Indoor soft light.",
        },
        "segments": segments,
        "batchWorkspaces": {
            "r2v": {
                "segments": segments,
                "globalCommon": {
                    "commonEnabled": True,
                    "prompt": "Same person throughout. Stable identity.",
                    "refs": [],
                    "refVideos": [],
                    "refAudios": [],
                },
            },
        },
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
                "total_frames": total,
                "global_prompt": "",
                "timeline_data": json.dumps(timeline, ensure_ascii=False),
                "seed": 2026,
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
            "class_type": "CreateVideo",
            "inputs": {
                "images": ["1", 0],
                "fps": ["1", 2],
                "audio": ["1", 1],
            },
        },
        "3": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["2", 0],
                "filename_prefix": "tela_4seg_1s_each",
                "format": "auto",
            },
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
    print("prompt_id:", pid)
    if data.get("node_errors"):
        print("node_errors:", json.dumps(data["node_errors"], ensure_ascii=False), file=sys.stderr)
    if not pid:
        return 1
    for i in range(900):
        time.sleep(5)
        with urllib.request.urlopen(f"{base}/history/{pid}", timeout=60) as hr:
            hist = json.loads(hr.read().decode())
        if pid not in hist:
            if i % 12 == 0:
                print(f"waiting… {i * 5}s")
            continue
        entry = hist[pid]
        if entry.get("status", {}).get("completed"):
            vids = entry.get("outputs", {}).get("3", {}).get("images", [])
            if not vids:
                vids = entry.get("outputs", {}).get("3", {}).get("gifs", [])
            print("video_outputs:", json.dumps(vids, ensure_ascii=False))
            fc = entry.get("outputs", {}).get("1", {})
            print("director_outputs_keys:", list(fc.keys()) if isinstance(fc, dict) else fc)
            return 0
        if entry.get("status", {}).get("status_str") == "error":
            print(json.dumps(entry, ensure_ascii=False)[:12000], file=sys.stderr)
            return 2
    print("timeout", file=sys.stderr)
    return 3


if __name__ == "__main__":
    raise SystemExit(main())