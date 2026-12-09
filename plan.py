"""Pure planning for the Tela director. No ComfyUI or GPU imports."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

FPS = 24
MIN_FRAMES = 22  # 17 * 1 + 5
MAX_FRAMES = 17 * ((14400 - 5) // 17) + 5
MAX_SEGMENTS = 32


@dataclass(frozen=True)
class Shot:
    index: int
    prompt: str
    frames: int
    continuity: bool
    image_files: tuple[str, ...]

    @property
    def seconds(self) -> float:
        return self.frames / FPS


def frames_for_seconds(seconds: float) -> int:
    """Snap a duration to the H3 grid, 17 * n + 5.

    Five seconds becomes 124 frames. Fifteen seconds becomes 362 frames,
    the same count the MiniMax director uses for a 15 second shot.
    """
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("片段时长必须是正数。")
    requested = int(round(seconds * FPS))
    n = max(0, int(round((requested - 5) / 17)))
    frames = 17 * n + 5
    if frames < MIN_FRAMES:
        frames = MIN_FRAMES
    if frames > MAX_FRAMES:
        frames = MAX_FRAMES
    return frames


def validate_frames(frames: int) -> int:
    frames = int(frames)
    if frames < MIN_FRAMES or frames > MAX_FRAMES or (frames - 5) % 17:
        raise ValueError(
            f"帧数必须是 17×n+5，且在 {MIN_FRAMES} 到 {MAX_FRAMES} 之间，例如 22、124、362。"
        )
    return frames


def _frame_count(item: dict) -> int:
    for key in ("frames", "frameCount", "length"):
        if item.get(key):
            return validate_frames(item[key])
    if item.get("seconds") is not None:
        return frames_for_seconds(item["seconds"])
    if item.get("durationSec") is not None:
        return frames_for_seconds(item["durationSec"])
    raise ValueError("每个片段都要写 frames，或写 seconds / durationSec。")


def _names(refs) -> list[str]:
    names: list[str] = []
    for ref in refs or []:
        if isinstance(ref, str):
            name = ref
        elif isinstance(ref, dict):
            name = ref.get("imageFile") or ref.get("fileName") or ""
        else:
            continue
        name = str(name).strip()
        if name and name not in names:
            names.append(name)
    return names


def _reject_unsupported_media(item: dict, index: int) -> None:
    """File-based guide video and audio stay on the node sockets for this version."""
    videos = []
    for ref in item.get("refVideos") or []:
        if isinstance(ref, dict):
            videos.append(ref.get("videoFile") or ref.get("fileName") or "")
        elif isinstance(ref, str):
            videos.append(ref)
    reference_video = item.get("referenceVideo") or {}
    if isinstance(reference_video, dict):
        videos.append(reference_video.get("videoFile") or "")
    audios = []
    for ref in item.get("refAudios") or []:
        if isinstance(ref, dict):
            audios.append(ref.get("audioFile") or ref.get("fileName") or "")
        elif isinstance(ref, str):
            audios.append(ref)
    if any(str(name).strip() for name in videos):
        raise ValueError(
            f"第 {index} 段时间轴里写了参考视频。这一版请把视频接到节点的 reference_video 口。"
        )
    if any(str(name).strip() for name in audios):
        raise ValueError(
            f"第 {index} 段时间轴里写了参考音频。这一版请把音频接到节点的 reference_audio 口。"
        )


def _shared_names(text: str) -> list[str]:
    names: list[str] = []
    for part in str(text or "").replace("\n", ",").split(","):
        name = part.strip()
        if name and name not in names:
            names.append(name)
    return names


def parse_timeline(raw: str, *, global_prompt: str = "", reference_files: str = "") -> list[Shot]:
    """Accept this node's version-1 JSON, a bare list, or a MiniMax director timeline."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("时间轴是空的。至少添加一个片段。")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"时间轴 JSON 无法解析: {exc.msg}") from exc

    if isinstance(data, list):
        data = {"segments": data}
    if not isinstance(data, dict):
        raise ValueError("时间轴必须是 JSON 对象或片段数组。")

    embedded = data.get("global") if isinstance(data.get("global"), dict) else {}
    header = (global_prompt or "").strip() or str((embedded or {}).get("prompt") or "").strip()
    shared = _shared_names(reference_files)
    items = data.get("segments")
    if not isinstance(items, list) or not items:
        raise ValueError("时间轴里没有片段。")
    if len(items) > MAX_SEGMENTS:
        raise ValueError(f"片段不能超过 {MAX_SEGMENTS} 段。")

    shots: list[Shot] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 段不是 JSON 对象。")
        _reject_unsupported_media(item, index)
        prompt = str(item.get("prompt") or "").strip()
        if header and prompt:
            prompt = header + "\n" + prompt
        elif header:
            prompt = header
        if not prompt:
            raise ValueError(f"第 {index} 段提示词是空的。")
        files = shared + [name for name in _names(item.get("refs")) if name not in shared]
        image_file = str(item.get("imageFile") or "").strip()
        if image_file and image_file not in files:
            files.append(image_file)
        if len(files) > 9:
            raise ValueError(f"第 {index} 段参考图超过 9 张。")
        continuity = bool(item.get("continuityFromPrev", item.get("continuity", False)))
        shots.append(Shot(
            index=index,
            prompt=prompt,
            frames=_frame_count(item),
            continuity=continuity and index > 1,
            image_files=tuple(files),
        ))
    return shots
