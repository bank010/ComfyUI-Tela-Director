# ComfyUI Tela Director

一个节点里的多段 MiniMax H3 导演台。分段、提示词、参考图和段间衔接都在节点内完成，每一段的采样直接走 [ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela) 的加速推理。

它不把每一段拆成画布上的独立采样器，也不走官方导演台的 ComfyUI `KSampler`。Tela 运行时负责 Spark-H3、显存预算、采样器和日程。

## 依赖

- ComfyUI，且已经安装 `ComfyUI-Mie-Tela`，运行时检查通过
- Tela 可用的 Ref2VA checkpoint、Qwen3-VL 文本编码器、视频 VAE、音频 VAE

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/bank010/ComfyUI-Tela-Director.git
```

重启 ComfyUI。节点在 **Mie/Tela** 分类，名称是 **Tela Director 🐑**。

## 接线

节点自己按文件名加载 Tela 权重，不接 `MODEL` / `CLIP` / `VAE` 对象。

可选输入：

| 输入 | 作用 |
| --- | --- |
| `picture_1` … `picture_3` | 所有片段共用的参考图。接了以后不再读文件名 |
| `reference_video` / `reference_audio` | 所有片段共用的参考视频、参考音频 |
| `lora_stack` | 接 **Tela Add LoRA 🐑** |
| `sigmas` | 接了以后覆盖步数和调度器 |

输出 `images` 和 `audio` 接到 Video Combine。帧率用 `fps` 输出，固定 24。

## 时间轴

节点里直接添加片段：时长、是否衔接上一段、这段自己的参考图文件名、提示词。文件名指向 ComfyUI 的 `input` 目录。

也可以把原来 MiniMax 导演台的时间轴 JSON 贴进 `segments`。会读取每段的 `prompt`、`frameCount` / `length` / `durationSec`、`continuityFromPrev` 和 `refs[].imageFile`。5 秒对齐到 124 帧，15 秒对齐到 362 帧，帧网格是 `17×n+5`。

时间轴里的参考视频和参考音频文件不会偷偷忽略。这种片段会直接报错，需要改接到 `reference_video` 或 `reference_audio`。

## 加速

- **Attention** 默认 `spark`，使用 Tela 的 Spark-H3
- **VRAM Budget** 默认 `auto`，也可以填 `7230mb`、`24gb` 这类自定义预算
- **Sampler** 支持 `euler`、`lcm`、`pika_6`、`res_multistep`
- **Scheduler** 默认 `default`，用 Tela 自己的日程。要对齐旧导演台时改成 `simple`
- 8 步 Turbo 权重通常把 **Steps** 设在 4 到 8，**Video Shift** 常用 6，**Audio Shift** 常用 3

`res_multistep` 遇到参考视频时会自动打开单窗口，避免 Tela 选到不支持的分窗。

## 段间衔接

| 选项 | 行为 |
| --- | --- |
| 关闭 | 每段独立采样 |
| 上一段末帧 | 勾了衔接的片段，把上一段最后一帧追加为一张参考图 |
| 上一段尾部引导 | 勾了衔接的片段，把上一段结尾做成参考视频。已接入 `reference_video` 时保留接入的视频 |

第一段不会衔接。参考图加上末帧后不能超过 9 张。

## 开发

```bash
PYTHONPATH=. python -m unittest discover -s tests -v
```

规划逻辑不加载模型和 Tela。真正出片需要在装好 Tela 的 ComfyUI 里运行节点。
