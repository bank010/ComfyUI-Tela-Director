# ComfyUI Tela Director

单节点多段 **r2v 导演台**：分辨率、公共参数、素材组（参考图 / 视频 / 音频）、时间轴与段间衔接都在节点内编辑；每一段采样走 [ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela)，不走官方导演台的 KSampler。

`timeline_data` 与 MiniMax H3 导演台 **version 5** JSON 兼容（可整份粘贴 V6 工作流里的时间轴）。**不需要**导入 / 导出导演包。

## 依赖

- ComfyUI + [ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela)
- 参考视频 / 音频按文件名加载时，需要 [ComfyUI_MiniMaxH3_Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) 的 `audio_io` / `video_io`
- Tela Ref2VA checkpoint、Qwen3-VL 文本编码器、视频 VAE、音频 VAE

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/bank010/ComfyUI-Tela-Director.git
```

重启 ComfyUI。节点：**Mie/Tela → Tela Director 🐑**（API 名 `MieTelaDirector` / `MieTelaDirectorReferenceToVideo`）。

## 界面（重要）

安装后执行一次：

```bash
python3 ComfyUI-Tela-Director/scripts/patch_minimax_timeline_for_tela.py /path/to/ComfyUI/custom_nodes
```

然后 **硬刷新** 浏览器（Cmd/Ctrl+Shift+R），必要时删掉旧节点重新添加。

- **不要**使用已废弃的自研手写表单（会把种子、降噪、显存等 Comfy 控件错绑成文本框）。
- **时间轴 / 分辨率 / 底部素材组**（点击上传、缩略图、从 input 选择）与 MiniMax H3 导演台一致。
- **种子、降噪、采样器、显存**等保留 **ComfyUI 原生 widget**；种子带 `control_after_generate`（randomize / increment 等）。
- 成片请接 **CreateVideo → SaveVideo**（`images` + `fps` + `audio`）。

## 界面要点

| 区域 | 内容 |
| --- | --- |
| 输出 / 分辨率 | 画幅、百万像素、宽高（32 对齐）、参考图长边、帧率、段间引导 |
| 公共参数 | 可选启用；公共提示词与参考图写入 `global` / `batchWorkspaces.r2v.globalCommon` |
| 时间轴 | 点击切换素材组；时长按 `17×n+5` 帧网格 |
| 素材组 | Picture 1–9、Video 1–3、Audio 1–3（`input` 目录文件名）、提示词、负向提示词、衔接上一组 |

隐藏 widget `timeline_data` 保存完整 JSON；`width` / `height` / `ref_max_size` / `total_frames` / `frame_rate` 与 `output` 同步，供 API 与工作流读取。

## 接线（可选）

参考图 / 视频 / 音频请在 **下方导演台素材组** 上传或从 input 选择，**不必**再接左侧 `picture_*`（已取消该批接口）。

| 输入 | 作用 |
| --- | --- |
| `lora_stack` | **Tela Add LoRA 🐑** |
| `sigmas` | 覆盖步数与调度器 |

输出：`images`、`audio`、`fps`、`frame_count`、`report`。

## 帧网格

5 秒 → 124 帧，15 秒 → 362 帧；合法帧数为 `17×n+5`（22 … 14400 上限内）。

## 加速与衔接

- **Attention** 默认 `spark`；**VRAM Budget** 默认 `auto`
- **Sampler**：`euler`、`lcm`、`pika_6`、`res_multistep`
- 段间衔接：节点 `continuity` 与 time轴 `output.continuityEnabled` 共同作用；衔接帧数默认 22

## 开发

```bash
PYTHONPATH=. python -m unittest discover -s tests -v
```