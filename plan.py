"""Timeline planning for Tela Director. Preserves full MiniMax director JSON."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

FPS = 24
MIN_FRAMES = 22
MAX_FRAMES = 17 * ((14400 - 5) // 17) + 5
MAX_SEGMENTS = 32
MAX_REF_IMAGES = 9
MAX_REF_VIDEOS = 3
MAX_REF_AUDIOS = 3


@dataclass(frozen=True)
class TimelineLayout:
    width: int
    height: int
    ref_max_size: int
    frame_rate: float
    continuity_enabled: bool
    continuity_overlap: int
    continuity_mode: str  # guide | last_frame


@dataclass(frozen=True)
class Shot:
    index: int
    prompt: str
    negative_prompt: str
    frames: int
    continuity: bool
    image_files: tuple[str, ...]
    video_files: tuple[str, ...]
    audio_files: tuple[str, ...]

    @property
    def seconds(self) -> float:
        return self.frames / FPS


def frames_for_seconds(seconds: float, fps: float = FPS) -> int:
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("片段时长必须是正数。")
    requested = int(round(seconds * fps))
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


def _snap_canvas(value: int, multiple: int = 32) -> int:
    value = int(value)
    return max(multiple, int(round(value / multiple)) * multiple)


def _media_name(ref) -> str:
    if isinstance(ref, str):
        return ref.strip()
    if isinstance(ref, dict):
        for key in ("imageFile", "videoFile", "audioFile", "fileName"):
            name = str(ref.get(key) or "").strip()
            if name:
                return name
    return ""


def _collect_names(refs, limit: int) -> tuple[str, ...]:
    names: list[str] = []
    for ref in refs or []:
        name = _media_name(ref)
        if name and name not in names:
            names.append(name)
        if len(names) >= limit:
            break
    return tuple(names)


def _frame_count(item: dict, fps: float) -> int:
    for key in ("frames", "frameCount", "length"):
        if item.get(key):
            return validate_frames(item[key])
    if item.get("seconds") is not None:
        return frames_for_seconds(item["seconds"], fps)
    if item.get("durationSec") is not None:
        return frames_for_seconds(item["durationSec"], fps)
    raise ValueError("每个片段都要写 frames / frameCount / length，或 durationSec。")


def _merge_prompt(common: str, segment: str, *, widget_global: str = "") -> str:
    parts = [p.strip() for p in (widget_global, common, segment) if p and str(p).strip()]
    out = []
    seen = set()
    for part in parts:
        if part not in seen:
            out.append(part)
            seen.add(part)
    if not out:
        raise ValueError(
            "素材组提示词是空的。请在导演台「素材」卡片的提示词框里填写描述；"
            "只上传参考图或参考视频不会自动生成提示词。"
        )
    return "\n\n".join(out)


def _segment_prompt(item: dict) -> str:
    for key in ("prompt", "positive", "text"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _timeline_segments(data: dict) -> list[dict]:
    items = data.get("segments")
    batch = data.get("batchWorkspaces") or {}
    workspace = batch.get("r2v") or {}
    workspace_items = workspace.get("segments")
    if isinstance(items, list) and items:
        if any(_segment_prompt(item) for item in items if isinstance(item, dict)):
            return items
        if isinstance(workspace_items, list) and any(
            isinstance(item, dict) and _segment_prompt(item) for item in workspace_items
        ):
            return workspace_items
        return items
    if isinstance(workspace_items, list) and workspace_items:
        return workspace_items
    raise ValueError("时间轴里没有素材组 / 片段。")


def _sync_totals(data: dict, fps: float) -> None:
    segments = _timeline_segments(data)
    total = sum(_frame_count(seg, fps) for seg in segments)
    data["totalFrames"] = total
    cursor = 0
    for seg in segments:
        frames = _frame_count(seg, fps)
        seg["frameCount"] = frames
        seg["length"] = frames
        seg["start"] = cursor
        seg.setdefault("durationSec", round(frames / fps, 3))
        cursor += frames
    workspace = (data.get("batchWorkspaces") or {}).setdefault("r2v", {})
    workspace["segments"] = segments


def parse_timeline(
    raw: str,
    *,
    global_prompt: str = "",
    width: int | None = None,
    height: int | None = None,
    ref_max_size: int | None = None,
    frame_rate: float | None = None,
) -> tuple[list[Shot], TimelineLayout]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("时间轴是空的。至少添加一个素材组。")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"时间轴 JSON 无法解析: {exc.msg}") from exc
    if isinstance(data, list):
        data = {"version": 5, "segments": data}
    if not isinstance(data, dict):
        raise ValueError("时间轴必须是 JSON 对象。")

    fps = float(frame_rate or data.get("frameRate") or FPS)
    output = data.get("output") if isinstance(data.get("output"), dict) else {}
    global_block = data.get("global") if isinstance(data.get("global"), dict) else {}
    workspace = (data.get("batchWorkspaces") or {}).get("r2v") or {}
    global_common = workspace.get("globalCommon") if isinstance(workspace.get("globalCommon"), dict) else {}
    common_enabled = bool(global_block.get("commonEnabled") or global_common.get("commonEnabled"))

    # 导演台 JSON 里的 output 为画布真相来源；节点 width/height 仅在时间轴未写明时作后备。
    tl_w = output.get("width") if output.get("width") is not None else data.get("width")
    tl_h = output.get("height") if output.get("height") is not None else data.get("height")

    def _canvas(primary, fallback, default: int) -> int:
        if primary is not None:
            return _snap_canvas(int(primary))
        if fallback is not None:
            return _snap_canvas(int(fallback))
        return _snap_canvas(default)

    layout = TimelineLayout(
        width=_canvas(tl_w, width, 480),
        height=_canvas(tl_h, height, 864),
        ref_max_size=int(ref_max_size or data.get("refMaxSize") or output.get("longEdge") or 864),
        frame_rate=fps,
        continuity_enabled=bool(output.get("continuityEnabled")),
        continuity_overlap=int(output.get("continuityOverlapFrames") or 22),
        continuity_mode=str(output.get("continuityMode") or "guide").lower(),
    )

    common_prompt = str(global_common.get("prompt") or global_block.get("prompt") or "").strip()
    common_images: list[str] = []
    common_videos: list[str] = []
    common_audios: list[str] = []
    if common_enabled:
        common_images = list(_collect_names(global_common.get("refs") or global_block.get("refs"), MAX_REF_IMAGES))
        common_videos = list(_collect_names(global_common.get("refVideos") or global_block.get("refVideos"), MAX_REF_VIDEOS))
        common_audios = list(_collect_names(global_common.get("refAudios") or global_block.get("refAudios"), MAX_REF_AUDIOS))

    items = _timeline_segments(data)
    if len(items) > MAX_SEGMENTS:
        raise ValueError(f"素材组不能超过 {MAX_SEGMENTS} 组。")

    shots: list[Shot] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 组不是 JSON 对象。")
        images = list(common_images)
        for name in _collect_names(item.get("refs"), MAX_REF_IMAGES):
            if name not in images:
                images.append(name)
        if str(item.get("imageFile") or "").strip():
            name = str(item["imageFile"]).strip()
            if name not in images:
                images.append(name)
        videos = list(common_videos)
        for name in _collect_names(item.get("refVideos"), MAX_REF_VIDEOS):
            if name not in videos:
                videos.append(name)
        ref_vid = item.get("referenceVideo") or {}
        if isinstance(ref_vid, dict):
            name = _media_name(ref_vid)
            if name and name not in videos:
                videos.append(name)
        audios = list(common_audios)
        for name in _collect_names(item.get("refAudios"), MAX_REF_AUDIOS):
            if name not in audios:
                audios.append(name)
        if len(images) > MAX_REF_IMAGES:
            raise ValueError(f"第 {index} 组参考图超过 {MAX_REF_IMAGES} 张。")
        prompt = _merge_prompt(common_prompt, _segment_prompt(item), widget_global=global_prompt)
        continuity = bool(item.get("continuityFromPrev", item.get("continuity", False)))
        shots.append(Shot(
            index=index,
            prompt=prompt,
            negative_prompt=str(item.get("negativePrompt") or "").strip(),
            frames=_frame_count(item, fps),
            continuity=continuity and index > 1,
            image_files=tuple(images),
            video_files=tuple(videos[:MAX_REF_VIDEOS]),
            audio_files=tuple(audios[:MAX_REF_AUDIOS]),
        ))
    return shots, layout


def normalize_timeline(raw: str) -> str:
    """Recompute starts / totalFrames without dropping unknown fields."""
    data = json.loads(raw)
    if isinstance(data, list):
        data = {"version": 5, "segments": data}
    fps = float(data.get("frameRate") or FPS)
    _sync_totals(data, fps)
    return json.dumps(data, ensure_ascii=False, indent=2)