#!/usr/bin/env python3
"""1 段 r2v + 参考视频引导，验证 video_io 与采样（22 帧，4 步）。"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

FRAMES = 22
W, H = 320, 576
HOST = "127.0.0.1"
PORT = 6006
REF_IMG = "001.jpg"
REF_VID = "001.mp4"


def main() -> int:
    timeline = {
        "version": 5,
        "frameRate": 24,
        "totalFrames": FRAMES,
        "width": W,
        "height": H,
        "refMaxSize": 864,
        "output": {"width": W, "height": H, "longEdge": 864, "continuityEnabled": False},
        "segments": [
            {
                "prompt": "<Picture 1> moves naturally, motion guided by reference video.",
                "frameCount": FRAMES,
                "continuityFromPrev": False,
                "refs": [{"imageFile": REF_IMG}],
                "refVideos": [{"videoFile": REF_VID}],
            },
        ],
    }
    workflow = {
        "1": {
            "class_type": "MieTelaDirectorReferenceToVideo",
            "inputs": {
                "checkpoint": "10Eros_Max_8stepTurbo_v1.0_ref2va-native_int8_mseclip_local_HQ_tela.safetensors",
                "text_encoder": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
                "video_vae": "minimax_h3_video_vae_int8_convrot.safetensors",
                "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
                "start_from": "empty latent",
                "task_type": "r2v — 参考主体生视频(Reference to Video)",
                "frame_rate": 24,
                "width": W,
                "height": H,
                "ref_max_size": 864,
                "total_frames": FRAMES,
                "global_prompt": "",
                "timeline_data": json.dumps(timeline, ensure_ascii=False),
                "seed": 202603,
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
            "inputs": {"images": ["1", 0], "audio": ["1", 1], "fps": ["1", 2]},
        },
        "3": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["2", 0],
                "filename_prefix": "tela_refvideo_smoke",
                "format": "auto",
            },
        },
    }
    payload = json.dumps({"prompt": workflow}).encode()
    req = urllib.request.Request(
        f"http://{HOST}:{PORT}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode())
    if "error" in body:
        print("queue error:", body, file=sys.stderr)
        return 1
    prompt_id = body["prompt_id"]
    print("prompt_id:", prompt_id)
    deadline = time.time() + 900
    while time.time() < deadline:
        time.sleep(5)
        with urllib.request.urlopen(f"http://{HOST}:{PORT}/history/{prompt_id}", timeout=30) as resp:
            hist = json.loads(resp.read().decode())
        if prompt_id not in hist:
            continue
        entry = hist[prompt_id]
        if entry.get("status", {}).get("status_str") == "error":
            msgs = entry.get("status", {}).get("messages", [])
            print("FAILED:", json.dumps(msgs, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        outs = entry.get("outputs", {})
        if outs:
            print("OK outputs:", json.dumps(outs, ensure_ascii=False)[:800])
            return 0
    print("timeout waiting for history", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())