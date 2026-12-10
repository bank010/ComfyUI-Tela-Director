"""Tela Director: MiniMax-style timeline, Tela accelerated sampling per segment."""

from __future__ import annotations

import logging
import sys
from fractions import Fraction
from pathlib import Path

from .minimax_import import find_minimax_root, import_minimax_attr
from .plan import FPS, Shot, TimelineLayout, parse_timeline

log = logging.getLogger("ComfyUI-Tela-Director")

CONTINUITY_CHOICES = ["关闭", "上一段末帧", "上一段尾部引导"]
CONTINUITY_KEYS = {
    "关闭": "off",
    "off": "off",
    "上一段末帧": "last_frame",
    "last_frame": "last_frame",
    "上一段尾部引导": "tail_guide",
    "tail_guide": "tail_guide",
}
ATTENTION_CHOICES = ["spark", "default", "dense"]
SAMPLER_CHOICES = ["euler", "lcm", "pika_6", "res_multistep"]
SCHEDULER_CHOICES = ["default", "simple", "normal", "karras", "exponential", "sgm_uniform"]
VRAM_CHOICES = ["auto", "6gb", "8gb", "12gb", "16gb", "24gb", "32gb"]
MISSING = "(没有找到模型)"


def _listed(kind: str) -> list[str]:
    try:
        import folder_paths
        return list(folder_paths.get_filename_list(kind) or [])
    except Exception:
        return []


def _combo(kind: str, preferred: tuple[str, ...], **options):
    names = _listed(kind) or [MISSING]
    default = names[0]
    for needle in preferred:
        for name in names:
            if needle in name.lower():
                return (names, {"default": name, **options})
    return (names, {"default": default, **options})


def _find_sample_h3():
    for module in sys.modules.values():
        file = getattr(module, "__file__", None) or ""
        if file.endswith("ComfyUI-Mie-Tela/sampler_node.py") or file.endswith(
            "ComfyUI-Mie-Tela\\sampler_node.py"
        ):
            sample = getattr(module, "sample_h3", None)
            if sample is not None:
                return sample
    raise RuntimeError(
        "没有加载 ComfyUI-Mie-Tela。把 MieMieeeee/ComfyUI-Mie-Tela 装进 custom_nodes 后重启 ComfyUI。"
    )


def _unwrap(result):
    args = getattr(result, "args", None)
    if args is None and isinstance(result, (tuple, list)):
        args = tuple(result)
    if not args or len(args) < 3 or args[2] is None:
        raise RuntimeError("Tela 采样没有返回图像。确认采样节点是从 empty latent 开始的。")
    return args[0], args[1], args[2]


def _empty_latent(width: int, height: int, frames: int):
    import torch

    temporal = (frames - 5) // 17 * 5 + 2
    return {"samples": torch.zeros((1, 24, temporal, height // 16, width // 16))}


def _single_images(tensor):
    if tensor is None:
        return []
    if getattr(tensor, "ndim", None) != 4 or tensor.shape[0] < 1:
        raise ValueError("参考图应为至少一张的 IMAGE。")
    return [tensor[index:index + 1].contiguous() for index in range(tensor.shape[0])]


def _resolve_input_file(name: str) -> Path:
    import folder_paths

    raw = str(name).replace("\\", "/").strip()
    if not raw or raw.startswith("/") or ".." in raw.split("/"):
        raise ValueError(f"非法媒体路径: {name}")
    base = Path(folder_paths.get_input_directory())
    for candidate in (base / raw, base / Path(raw).name):
        if candidate.is_file():
            return candidate
    try:
        annotated = folder_paths.get_annotated_filepath(Path(raw).name)
    except Exception:
        annotated = None
    if annotated and Path(annotated).is_file():
        return Path(annotated)
    raise FileNotFoundError(f"找不到 {Path(raw).name}，请放到 ComfyUI 的 input 目录。")


def _load_image(name: str):
    import numpy as np
    import torch
    from PIL import Image

    with Image.open(_resolve_input_file(name)) as image:
        array = np.asarray(image.convert("RGB"), dtype="float32") / 255.0
    return torch.from_numpy(array).unsqueeze(0)


def _load_audio_file(name: str):
    try:
        load_reference_audio = import_minimax_attr("lib.audio_io", "load_reference_audio")
    except ImportError as exc:
        raise ValueError(_media_import_help(name, exc)) from exc
    audio = load_reference_audio(str(_resolve_input_file(name)))
    if audio is None:
        raise ValueError(f"无法读取参考音频 {name}。")
    return audio


def _media_import_help(media_name: str, exc: ImportError) -> str:
    root = find_minimax_root()
    base = (
        f"加载参考媒体「{media_name}」需要 MiniMax 插件的 video_io/audio_io。"
    )
    if root is None:
        return (
            f"{base}\n"
            "未安装 ComfyUI_MiniMaxH3_Director：在 custom_nodes 执行\n"
            "  git clone https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director.git\n"
            "然后 pip install -r ComfyUI_MiniMaxH3_Director/requirements.txt 并重启 ComfyUI。"
        )
    return (
        f"{base}\n"
        f"已找到插件目录 {root}，但导入失败: {exc}\n"
        f"请执行: pip install -r {root}/requirements.txt（opencv-python-headless、imageio-ffmpeg）并重启。"
    )


def _load_video_tensor(name: str, frames: int, layout: TimelineLayout):
    try:
        load_reference_video_clip = import_minimax_attr("lib.video_io", "load_reference_video_clip")
    except ImportError as exc:
        raise ValueError(_media_import_help(name, exc)) from exc
    timeline = {
        "frameRate": layout.frame_rate,
        "refMaxSize": layout.ref_max_size,
        "output": {"longEdge": layout.ref_max_size, "width": layout.width, "height": layout.height},
    }
    tensor = load_reference_video_clip(
        {"videoFile": Path(name).name, "type": "input", "subfolder": ""},
        timeline,
        frames,
    )
    if tensor is None:
        raise ValueError(f"无法读取参考视频 {name}。")
    return tensor


def _tensor_to_video(tensor, fps: float):
    from comfy_api.latest import InputImpl, Types

    clip = tensor if tensor.ndim == 4 else tensor.unsqueeze(0)
    return InputImpl.VideoFromComponents(Types.VideoComponents(
        images=clip.contiguous(), frame_rate=Fraction(int(fps), 1),
    ))


def _tail_video(images, frames: int, fps: float):
    count = images.shape[0]
    n = (min(frames, count) - 5) // 17
    valid = 17 * n + 5
    if valid < MIN_TAIL_FRAMES:
        raise ValueError("上一段不足 22 帧，不能作为尾部引导。")
    return _tensor_to_video(images[-valid:].contiguous(), fps)


MIN_TAIL_FRAMES = 22


def _join_audio(audios: list):
    import torch

    waveform = audios[0]["waveform"]
    rate = int(audios[0]["sample_rate"])
    parts = [waveform]
    for audio in audios[1:]:
        if int(audio["sample_rate"]) != rate:
            raise RuntimeError("各段音频采样率不一致。")
        parts.append(audio["waveform"])
    return {"waveform": torch.cat(parts, dim=-1), "sample_rate": rate}


def _release_vram():
    try:
        import comfy.model_management as model_management
        model_management.soft_empty_cache()
    except Exception:
        log.debug("跳过 ComfyUI 显存清理", exc_info=True)
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        log.debug("跳过 CUDA 缓存清理", exc_info=True)


def _check_interrupt():
    import comfy.model_management as model_management
    model_management.throw_exception_if_processing_interrupted()


def _effective_continuity(layout: TimelineLayout, node_mode: str) -> str:
    if node_mode != "off":
        return node_mode
    if not layout.continuity_enabled:
        return "off"
    if layout.continuity_mode in {"last_frame", "lastframe", "frame"}:
        return "last_frame"
    return "tail_guide"


def _prompt_with_negative(prompt: str, negative: str) -> str:
    negative = (negative or "").strip()
    if not negative:
        return prompt
    return f"{prompt}\n\n(avoid: {negative})"


class TelaDirector:
    """参考素材多段导演台。时间轴 JSON 与 MiniMax 导演台兼容，采样走 Tela。"""

    DESCRIPTION = (
        "r2v 多段导演台：参考图/视频/音频在节点下方导演台素材组里上传（无需接 picture_1…）；"
        "每段在节点内部走 Tela 加速推理。可选 lora_stack / sigmas。"
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "checkpoint": _combo("diffusion_models", ("_tela", "ref2va")),
                "text_encoder": _combo("text_encoders", (
                    "qwen3vl_32b_minimax_h3_int8_convrot", "minimax_h3",
                )),
                "video_vae": _combo("vae", (
                    "minimax_h3_video_vae_int8_convrot", "minimax_h3_video_vae_fp16",
                )),
                "audio_vae": _combo(
                    "vae",
                    ("minimax_h3_audio_vae_fp32", "audio_vae"),
                    tooltip="H3 音频 VAE；r2v 参考编码与成片音频都需要（同 Tela Ref2VA Sampler）。",
                ),
                "start_from": (
                    (["empty latent", "input latent"],),
                    {
                        "default": "empty latent",
                        "tooltip": (
                            "多段一采请保持 empty latent。"
                            "input latent 为单段 latent 精修；导演台多段请用 Tela Ref2VA Sampler 或 Director Refine。"
                        ),
                    },
                ),
                "task_type": (
                    ("r2v — 参考主体生视频(Reference to Video)",),
                    {"default": "r2v — 参考主体生视频(Reference to Video)"},
                ),
                "global_prompt": ("STRING", {"default": "", "multiline": True}),
                # 与 MiniMax 导演节点同序，避免挂接导演台 UI 后采样控件错位 / NaN
                "bd_grp_sample": ("BDGROUP", {"default": "采样设置"}),
                "cfg": (
                    "FLOAT",
                    {
                        "default": 1.0,
                        "min": 0.0,
                        "max": 30.0,
                        "step": 0.01,
                        "tooltip": "与 MiniMax 导演台布局对齐；Tela sample_h3 不使用 CFG。",
                    },
                ),
                "seed": ("INT", {
                    "default": 7,
                    "min": 0,
                    "max": 0xFFFFFFFFFFFFFFFF,
                    "control_after_generate": True,
                    "tooltip": "每段 Tela 采样共用；右侧可选择 randomize / increment 等。",
                }),
                "frame_rate": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 120.0, "step": 0.01}),
                "width": ("INT", {"default": 480, "min": 32, "max": 4096, "step": 32}),
                "height": ("INT", {"default": 864, "min": 32, "max": 4096, "step": 32}),
                "ref_max_size": ("INT", {"default": 864, "min": 32, "max": 8192, "step": 32}),
                "total_frames": ("INT", {"default": 124, "min": MIN_TAIL_FRAMES, "max": 100000}),
                "timeline_data": ("STRING", {"default": "", "multiline": True}),
                "continuity": (CONTINUITY_CHOICES, {"default": "上一段末帧"}),
                "continuity_frames": ("INT", {"default": 22, "min": 22, "max": 362, "step": 17}),
                "force_single_pass": ("BOOLEAN", {"default": False}),
            },
            "optional": {
                "bd_grp_advanced": ("BDGROUP", {"default": "高级采样"}),
                "sampler": (SAMPLER_CHOICES, {"default": "euler"}),
                "steps": ("INT", {"default": 8, "min": 1, "max": 100}),
                "scheduler": (SCHEDULER_CHOICES, {"default": "default"}),
                "denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "video_shift": ("FLOAT", {"default": 6.0, "min": 1.0, "max": 24.0, "step": 0.1}),
                "audio_shift": ("FLOAT", {"default": 3.0, "min": 0.1, "max": 24.0, "step": 0.1}),
                "attention": (ATTENTION_CHOICES, {"default": "spark"}),
                "vram_budget": (VRAM_CHOICES, {"default": "auto"}),
                "custom_vram_budget": ("STRING", {"default": ""}),
                "bd_grp_perf": ("BDGROUP", {"default": "性能"}),
                "clear_vram_between_segments": ("BOOLEAN", {"default": True}),
                "export_source_images": (
                    "BOOLEAN",
                    {
                        "default": False,
                        "tooltip": "与 MiniMax 导演台布局对齐；Tela Director 不输出 source_images。",
                    },
                ),
                "lora_stack": ("MIE_TELA_LORA_STACK",),
                "sigmas": ("SIGMAS",),
                "segments": ("STRING", {"default": "", "multiline": True}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "INT", "STRING")
    RETURN_NAMES = ("images", "audio", "fps", "frame_count", "report")
    FUNCTION = "run"
    CATEGORY = "Mie/Tela"

    def run(self, **kwargs):
        import torch

        if kwargs["checkpoint"] == MISSING:
            raise ValueError("请选择 Tela checkpoint。")
        if kwargs.get("start_from") != "empty latent":
            raise ValueError(
                "Tela Director 多段 r2v 仅支持 start_from = empty latent。"
                "若要从 input latent 精修，请使用 Tela Ref2VA Sampler 或 MiniMax Director Refine。"
            )
        if kwargs.get("audio_vae") in (None, "", MISSING):
            raise ValueError(
                "请选择 audio_vae（例如 minimax_h3_audio_vae_fp32.safetensors），放到 ComfyUI/models/vae/。"
            )
        raw = (kwargs.get("timeline_data") or kwargs.get("segments") or "").strip()
        shots, layout = parse_timeline(
            raw,
            global_prompt=kwargs.get("global_prompt") or "",
            width=int(kwargs["width"]),
            height=int(kwargs["height"]),
            ref_max_size=int(kwargs["ref_max_size"]),
            frame_rate=float(kwargs["frame_rate"]),
        )
        width, height = layout.width, layout.height
        continuity = _effective_continuity(layout, CONTINUITY_KEYS.get(kwargs["continuity"], "off"))
        overlap = max(MIN_TAIL_FRAMES, validate_overlap(int(kwargs["continuity_frames"]), layout))

        sample_h3 = _find_sample_h3()
        sampler = kwargs.get("sampler") or "euler"
        steps = int(kwargs.get("steps") or 8)
        scheduler = kwargs.get("scheduler") or "default"
        denoise = float(kwargs.get("denoise") or 1.0)
        if sampler == "pika_6":
            scheduler = "default"
            denoise = 1.0

        images_out, audios, lines, previous = [], [], [
            "Tela Director (r2v)",
            f"canvas={width}×{height} ref_max={layout.ref_max_size} fps={layout.frame_rate:g}",
            f"continuity={continuity} overlap={overlap}",
        ], None
        cursor = 0
        for shot in shots:
            _check_interrupt()
            pictures = [_load_image(name) for name in shot.image_files]
            prompt = _prompt_with_negative(shot.prompt, shot.negative_prompt)
            guide = None
            ref_audio = None
            if shot.video_files:
                tensor = _load_video_tensor(shot.video_files[0], shot.frames, layout)
                guide = _tensor_to_video(tensor, layout.frame_rate)
            if shot.audio_files:
                ref_audio = _load_audio_file(shot.audio_files[0])
            used = "独立"
            if continuity != "off" and shot.continuity and previous is not None:
                if continuity == "last_frame":
                    if len(pictures) >= 9:
                        raise ValueError(f"第 {shot.index} 组参考图已满 9 张，无法追加衔接帧。")
                    pictures.append(previous[-1:].contiguous())
                    used = "上一段末帧"
                elif guide is None:
                    guide = _tail_video(previous, overlap, layout.frame_rate)
                    used = "上一段尾部引导"
            single_pass = bool(kwargs["force_single_pass"])
            if sampler == "res_multistep" and guide is not None and not single_pass:
                single_pass = True
            reference_images = None
            if len(pictures) > 1:
                reference_images = {
                    f"ref_image_{index}": image for index, image in enumerate(pictures[1:], start=1)
                }
            result = sample_h3(
                samples=_empty_latent(width, height, shot.frames),
                start_from=kwargs["start_from"],
                model_type="Ref2VA",
                checkpoint=kwargs["checkpoint"],
                prompt=prompt,
                sampler=sampler,
                steps=steps,
                denoise=denoise,
                seed=int(kwargs["seed"]),
                vram_budget=kwargs.get("vram_budget") or "auto",
                custom_vram_budget=kwargs.get("custom_vram_budget") or "",
                lora_stack=kwargs.get("lora_stack"),
                reference_image=pictures[0] if pictures else None,
                reference_images=reference_images,
                reference_video=guide,
                reference_audio=ref_audio,
                video_shift=float(kwargs.get("video_shift") or 6.0),
                text_encoder=kwargs["text_encoder"],
                video_vae=kwargs["video_vae"],
                audio_vae=kwargs["audio_vae"],
                attention_mode=kwargs.get("attention") or "spark",
                scheduler=scheduler,
                audio_shift=float(kwargs.get("audio_shift") or 3.0),
                force_single_pass=single_pass,
                sigmas=kwargs.get("sigmas"),
                live_preview=False,
            )
            _latent, audio, images = _unwrap(result)
            images = images.detach().cpu().contiguous()
            if images.shape[0] != shot.frames:
                raise RuntimeError(f"第 {shot.index} 组返回 {images.shape[0]} 帧，期望 {shot.frames} 帧。")
            images_out.append(images)
            audios.append(audio)
            start = cursor / layout.frame_rate
            cursor += shot.frames
            lines.append(
                f"组 {shot.index:02d}  {start:06.2f}–{cursor / layout.frame_rate:06.2f}s  "
                f"{shot.frames}f  图{len(pictures)} 视频{len(shot.video_files)} 音频{len(shot.audio_files)}  {used}"
            )
            previous = images
            del _latent
            if kwargs.get("clear_vram_between_segments", True):
                _release_vram()

        report = "\n".join(lines + [f"合计 {cursor} 帧"])
        return (
            torch.cat(images_out, dim=0),
            _join_audio(audios),
            float(layout.frame_rate),
            int(cursor),
            report,
        )


def validate_overlap(value: int, layout: TimelineLayout) -> int:
    if layout.continuity_enabled and layout.continuity_overlap:
        value = int(layout.continuity_overlap)
    value = 17 * max(0, int(round((value - 5) / 17))) + 5
    return max(MIN_TAIL_FRAMES, min(value, MAX_TAIL_FRAMES))


MAX_TAIL_FRAMES = 345


NODE_CLASS_MAPPINGS = {
    "MieTelaDirector": TelaDirector,
    "MieTelaDirectorReferenceToVideo": TelaDirector,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "MieTelaDirector": "Tela Director 🐑",
    "MieTelaDirectorReferenceToVideo": "Tela Director · 参考生视频 🐑",
}