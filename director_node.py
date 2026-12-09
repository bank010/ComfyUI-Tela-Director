"""One director node. Every segment is sampled inside this node by Tela."""

from __future__ import annotations

import logging
import sys
from fractions import Fraction
from pathlib import Path

from .plan import FPS, parse_timeline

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


def _combo(kind: str, preferred: tuple[str, ...]):
    names = _listed(kind) or [MISSING]
    default = names[0]
    folded = [name.lower() for name in names]
    for needle in preferred:
        for name, low in zip(names, folded):
            if needle in low:
                return (names, {"default": name})
    return (names, {"default": default})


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
        raise ValueError(f"非法参考图路径: {name}")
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
    raise FileNotFoundError(
        f"找不到参考图 {Path(raw).name}。把它放到 ComfyUI 的 input 目录，或改接 picture 输入口。"
    )


def _load_image(name: str):
    import numpy as np
    import torch
    from PIL import Image

    with Image.open(_resolve_input_file(name)) as image:
        array = np.asarray(image.convert("RGB"), dtype="float32") / 255.0
    return torch.from_numpy(array).unsqueeze(0)


def _tail_video(images, frames: int):
    from comfy_api.latest import InputImpl, Types

    count = images.shape[0]
    n = (min(frames, count) - 5) // 17
    valid = 17 * n + 5
    if valid < 22:
        raise ValueError("上一段不足 22 帧，不能作为尾部引导。")
    clip = images[-valid:].contiguous()
    return InputImpl.VideoFromComponents(Types.VideoComponents(
        images=clip, frame_rate=Fraction(FPS, 1),
    ))


def _join_audio(audios: list):
    import torch

    waveform = audios[0]["waveform"]
    rate = int(audios[0]["sample_rate"])
    parts = [waveform]
    for audio in audios[1:]:
        if int(audio["sample_rate"]) != rate:
            raise RuntimeError("各段音频采样率不一致。")
        if audio["waveform"].shape[:2] != waveform.shape[:2]:
            raise RuntimeError("各段音频通道数不一致。")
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


class TelaDirector:
    """Multi-segment Ref2VA director. Sampling stays inside the node and runs on Tela."""

    DESCRIPTION = "多段参考生视频。每一段都在节点内部走 Tela 加速推理，不经过 ComfyUI KSampler。"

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
                "audio_vae": _combo("vae", ("minimax_h3_audio_vae_fp32", "audio_vae")),
                "width": ("INT", {"default": 864, "min": 32, "max": 4096, "step": 32}),
                "height": ("INT", {"default": 480, "min": 32, "max": 4096, "step": 32}),
                "global_prompt": ("STRING", {
                    "default": "", "multiline": True,
                    "tooltip": "加在每一段提示词前面。留空则使用时间轴 JSON 里的 global.prompt。",
                }),
                "reference_files": ("STRING", {
                    "default": "",
                    "tooltip": "所有片段共用的参考图文件名，逗号分隔，文件放在 ComfyUI 的 input 目录。接了 picture 口时以接线为准。",
                }),
                "segments": ("STRING", {
                    "default": (
                        '{\n  "version": 1,\n  "segments": [\n'
                        '    {"prompt": "", "frames": 124, "continuityFromPrev": false}\n'
                        "  ]\n}\n"
                    ),
                    "multiline": True,
                    "tooltip": "导演时间轴。可用本节点的版本 1 JSON，也可以粘贴 MiniMax 导演台导出的 timeline。",
                }),
                "seed": ("INT", {
                    "default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF,
                    "control_after_generate": True,
                }),
                "sampler": (SAMPLER_CHOICES, {"default": "euler"}),
                "steps": ("INT", {
                    "default": 8, "min": 1, "max": 100,
                    "tooltip": "8 步 Turbo 权重通常用 4 到 8 步。pika_6 会固定为 6 步。",
                }),
                "scheduler": (SCHEDULER_CHOICES, {
                    "default": "default",
                    "tooltip": "default 用 Tela 自己的日程。要对齐旧导演台时选 simple。",
                }),
                "denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "video_shift": ("FLOAT", {"default": 6.0, "min": 1.0, "max": 24.0, "step": 0.1}),
                "audio_shift": ("FLOAT", {"default": 3.0, "min": 0.1, "max": 24.0, "step": 0.1}),
                "attention": (ATTENTION_CHOICES, {
                    "default": "spark",
                    "tooltip": "spark 打开 Tela 的 Spark-H3 加速。运行时不支持时会退回密集注意力。",
                }),
                "vram_budget": (VRAM_CHOICES, {"default": "auto"}),
                "custom_vram_budget": ("STRING", {
                    "default": "",
                    "tooltip": "例如 7230mb 或 24gb。填写后覆盖上面的显存档位。",
                }),
                "continuity": (CONTINUITY_CHOICES, {
                    "default": "上一段末帧",
                    "tooltip": "只作用于勾了“衔接上一段”的片段。末帧会作为额外参考图；尾部引导会把上一段结尾当成参考视频。",
                }),
                "continuity_frames": ("INT", {
                    "default": 22, "min": 22, "max": 362, "step": 17,
                    "tooltip": "尾部引导使用的帧数，会落到 17×n+5 网格。",
                }),
                "force_single_pass": ("BOOLEAN", {
                    "default": False,
                    "tooltip": "让 Tela 把整段放进一个窗口。显存不够就关掉，或提高显存预算。",
                }),
                "clear_vram_between_segments": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "picture_1": ("IMAGE", {"tooltip": "Picture 1。接了任意图片口后，不再读取文件名。"}),
                "picture_2": ("IMAGE",),
                "picture_3": ("IMAGE",),
                "reference_video": ("VIDEO", {"tooltip": "所有片段共用的参考视频。"}),
                "reference_audio": ("AUDIO", {"tooltip": "所有片段共用的参考音频。"}),
                "lora_stack": ("MIE_TELA_LORA_STACK", {"tooltip": "接 Tela Add LoRA 的输出。"}),
                "sigmas": ("SIGMAS", {"tooltip": "接了以后覆盖 scheduler 和 steps。"}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "INT", "STRING")
    RETURN_NAMES = ("images", "audio", "fps", "frame_count", "report")
    FUNCTION = "run"
    CATEGORY = "Mie/Tela"

    def run(self, **kwargs):
        import torch

        if kwargs["checkpoint"] == MISSING or kwargs["text_encoder"] == MISSING or kwargs["video_vae"] == MISSING or kwargs["audio_vae"] == MISSING:
            raise ValueError("先在 ComfyUI 的模型目录里放好 Tela 可用的权重、文本编码器和 VAE。")
        width, height = int(kwargs["width"]), int(kwargs["height"])
        if width % 32 or height % 32:
            raise ValueError("宽和高必须是 32 的倍数。")
        continuity = CONTINUITY_KEYS.get(kwargs["continuity"])
        if continuity is None:
            raise ValueError(f"未知的段间衔接方式: {kwargs['continuity']}")
        shots = parse_timeline(
            kwargs["segments"],
            global_prompt=kwargs.get("global_prompt") or "",
            reference_files="" if any(kwargs.get(key) is not None for key in ("picture_1", "picture_2", "picture_3"))
            else kwargs.get("reference_files") or "",
        )
        wired = []
        for key in ("picture_1", "picture_2", "picture_3"):
            wired.extend(_single_images(kwargs.get(key)))
        if len(wired) > 9:
            raise ValueError("参考图最多 9 张。")

        sample_h3 = _find_sample_h3()
        scheduler = kwargs["scheduler"]
        denoise = float(kwargs["denoise"])
        if kwargs["sampler"] == "pika_6":
            scheduler = "default"
            denoise = 1.0
        bar = None
        try:
            import comfy.utils
            bar = comfy.utils.ProgressBar(len(shots))
        except Exception:
            bar = None

        images_out = []
        audios = []
        lines = [
            "Tela Director",
            f"attention={kwargs['attention']} sampler={kwargs['sampler']} steps={kwargs['steps']} "
            f"scheduler={scheduler} shift={kwargs['video_shift']:g}/{kwargs['audio_shift']:g} "
            f"canvas={width}x{height} continuity={continuity}",
        ]
        previous = None
        cursor = 0
        for shot in shots:
            _check_interrupt()
            if bar is not None:
                bar.update_absolute(shot.index - 1, len(shots))
            pictures = list(wired) if wired else [_load_image(name) for name in shot.image_files]
            guide = kwargs.get("reference_video")
            used = "独立"
            if continuity != "off" and shot.continuity and previous is not None:
                if continuity == "last_frame":
                    if len(pictures) >= 9:
                        raise ValueError(f"第 {shot.index} 段已经有 9 张参考图，放不下上一段末帧。")
                    pictures.append(previous[-1:].contiguous())
                    used = "上一段末帧"
                else:
                    if guide is None:
                        guide = _tail_video(previous, int(kwargs["continuity_frames"]))
                        used = "上一段尾部引导"
                    else:
                        used = "使用接入的参考视频"
            single_pass = bool(kwargs["force_single_pass"])
            if kwargs["sampler"] == "res_multistep" and guide is not None and not single_pass:
                single_pass = True
                used += "，res_multistep 改为单窗口"
            reference_images = None
            if len(pictures) > 1:
                reference_images = {
                    f"ref_image_{index}": image
                    for index, image in enumerate(pictures[1:], start=1)
                }
            log.info("Tela Director segment %s/%s frames=%s continuity=%s", shot.index, len(shots), shot.frames, used)
            result = sample_h3(
                samples=_empty_latent(width, height, shot.frames),
                start_from="empty latent",
                model_type="Ref2VA",
                checkpoint=kwargs["checkpoint"],
                prompt=shot.prompt,
                sampler=kwargs["sampler"],
                steps=int(kwargs["steps"]),
                denoise=denoise,
                seed=int(kwargs["seed"]),
                vram_budget=kwargs["vram_budget"],
                custom_vram_budget=kwargs.get("custom_vram_budget") or "",
                lora_stack=kwargs.get("lora_stack"),
                reference_image=pictures[0] if pictures else None,
                reference_images=reference_images,
                reference_video=guide,
                reference_audio=kwargs.get("reference_audio"),
                video_shift=float(kwargs["video_shift"]),
                text_encoder=kwargs["text_encoder"],
                video_vae=kwargs["video_vae"],
                audio_vae=kwargs["audio_vae"],
                attention_mode=kwargs["attention"],
                scheduler=scheduler,
                audio_shift=float(kwargs["audio_shift"]),
                force_single_pass=single_pass,
                sigmas=kwargs.get("sigmas"),
                live_preview=False,
            )
            _latent, audio, images = _unwrap(result)
            if not isinstance(audio, dict) or "waveform" not in audio:
                raise RuntimeError(f"第 {shot.index} 段没有返回音频。")
            images = images.detach().cpu().contiguous()
            if images.ndim != 4 or images.shape[0] != shot.frames:
                raise RuntimeError(
                    f"第 {shot.index} 段返回了 {tuple(images.shape)} ，期望 {shot.frames} 帧。"
                )
            if images_out and images.shape[1:] != images_out[0].shape[1:]:
                raise RuntimeError("各段画面尺寸不一致。")
            images_out.append(images)
            audios.append(audio)
            start = cursor / FPS
            cursor += shot.frames
            lines.append(
                f"段 {shot.index:02d}  {start:06.2f}–{cursor / FPS:06.2f}s  "
                f"{shot.frames} 帧  {used}  参考图 {len(pictures)}"
            )
            previous = images
            del _latent
            if kwargs["clear_vram_between_segments"]:
                _release_vram()

        report = "\n".join(lines + [f"合计 {cursor} 帧，{cursor / FPS:.2f} 秒"])
        return (torch.cat(images_out, dim=0), _join_audio(audios), float(FPS), int(cursor), report)


NODE_CLASS_MAPPINGS = {"MieTelaDirector": TelaDirector}
NODE_DISPLAY_NAME_MAPPINGS = {"MieTelaDirector": "Tela Director 🐑"}
