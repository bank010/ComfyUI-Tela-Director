# ComfyUI Tela Director

单节点多段 **r2v 导演台**：内置导演台 UI（无需改 MiniMax 插件），`timeline_data` 与 MiniMax H3 **version 5** 兼容；每段采样走 [ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela)。

## 依赖

- ComfyUI + **ComfyUI-Mie-Tela**
- 参考视频/音频从 input 加载时，需要 [ComfyUI_MiniMaxH3_Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) 的 `audio_io` / `video_io`（仅后端读文件，**不必**给界面打补丁）

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/bank010/ComfyUI-Tela-Director.git
```

重启 ComfyUI，硬刷新浏览器。节点：**Mie/Tela → Tela Director · 参考生视频 🐑**

## 界面（内置独立导演台）

- **无需**执行 `patch_minimax_timeline_for_tela.py`（该脚本仅给「想用 MiniMax 原版超大 UI」的进阶用户，见 `scripts/`）。
- 节点内自带：分辨率、公共参考图上传、时间轴、每组 Picture 1–9 点击上传、提示词/负向/时长。
- **种子、降噪、步数、显存**等仍用 Comfy **原生 widget**（含种子 randomize）。
- 成片：`images` + `fps` + `audio` → **CreateVideo** → **SaveVideo**。

## 可选接线

| 输入 | 作用 |
| --- | --- |
| `lora_stack` | Tela Add LoRA |
| `sigmas` | 自定义 sigma |

参考图请在导演台格子里上传，不要接 `picture_*`（已取消）。

## 帧网格

5s → **124** 帧，15s → **362** 帧；合法帧数 `17×n+5`。

## 开发

```bash
PYTHONPATH=. python -m unittest discover -s tests -v
```