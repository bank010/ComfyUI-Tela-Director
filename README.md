# ComfyUI Tela Director

> [!IMPORTANT]
> **本项目已停止维护，后续更新请移步 [ComfyUI-Tela-Director-Pro](https://github.com/bank010/ComfyUI-Tela-Director-Pro)。**
>
> 旧版需要三个插件配合使用。`ComfyUI_MiniMaxH3_Director` 提供导演台界面，`ComfyUI-Mie-Tela` 调用 Tela 引擎，本项目负责连接两者。三个项目各自更新，用户安装时要核对多个版本，遇到问题也很难判断是哪一环出了错。
>
> 为了简化安装和维护，我们把多段导演台和 Tela 引擎接口整合到了 **Pro 版**，无需再单独安装上述两个插件。今后的新功能、引擎适配和问题修复都将在 Pro 版进行。
>
> **新用户**请直接查看 [Pro 版安装说明](https://github.com/bank010/ComfyUI-Tela-Director-Pro#六安装方式)。如果你已经在用旧版，建议先备份工作流，再用 [Pro 版示例工作流](https://github.com/bank010/ComfyUI-Tela-Director-Pro/tree/main/example_workflows) 验证环境。下方文档仅供旧版用户查阅。

多段 **r2v（参考主体生视频）**：画布用 **MiniMax H3 导演台**（时间轴、素材组、参考图/音视频上传），每一段用 **[ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela)** 做加速采样。本插件 **不再** 提供第二层简化导演台 UI。

成片在 ComfyUI 里接 **CreateVideo → SaveVideo**（输出 mp4，不是 SaveImage）。

---

## 一、需要哪些仓库（全部清单）

下面 **四个部分** 缺一不可（前三个是 Git 仓库，第四个是 ComfyUI 本体与模型文件）。

| # | 内容 | 仓库 / 来源 | 装到哪 | 作用 |
|---|------|-------------|--------|------|
| 1 | **ComfyUI 主干** | [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) 或 [comfyanonymous/ComfyUI](https://github.com/comfyanonymous/ComfyUI) | 你的 ComfyUI 根目录 | 需 **≥ v0.30.0**，自带官方 **MiniMax H3** 节点与模型目录约定 |
| 2 | **本插件** | [bank010/ComfyUI-Tela-Director](https://github.com/bank010/ComfyUI-Tela-Director) | `ComfyUI/custom_nodes/ComfyUI-Tela-Director` | 多段 timeline 解析 + 逐段调用 Tela `sample_h3` |
| 3 | **MiniMax 导演台** | [bank010/ComfyUI_MiniMaxH3_Director](https://github.com/bank010/ComfyUI_MiniMaxH3_Director) | `ComfyUI/custom_nodes/ComfyUI_MiniMaxH3_Director` | **完整导演台**（时间轴、素材组、图/视频/音频）。用这一份，不要换成上游 AIMixer 原版 |
| 4 | **Tela 运行时包装** | [MieMieeeee/ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela) | `ComfyUI/custom_nodes/ComfyUI-Mie-Tela` | 提供 `sample_h3`、Ref2VA 采样；需跑其 **install** 下载 Tela 官方 Linux/Windows 包 |

### 本仓库里还包含什么（clone 后自带）

| 路径 | 说明 |
|------|------|
| `director_node.py` / `plan.py` | 后端节点与 `timeline_data` v5 解析 |
| `js/tela_director.js` | 只去掉旧的 `picture_*` 输入定义，不画界面、不在加载工作流时改控件 |
| `minimax_ui_patch.py` | 启动时把 `MieTelaDirector*` 写进导演台的 `FIXED_DIRECTOR_TASK_KEYS`，固定为 **r2v** |
| `scripts/patch_minimax_timeline_for_tela.py` | 手动挂接（调试用；正常不必执行） |
| `example_workflows/*.json` | API 示例（部分为低分辨率快跑通用） |
| `scripts/run_api_test_*.py` | 服务器 API 联调脚本（可选） |
| `tests/` | 单元测试 |

### 不需要安装的仓库

- **[ComfyUI-Mie-Tela-Director](https://github.com/MieMieeeee/ComfyUI-Mie-Tela-Director)**（若存在拆节点方案）：**不要**与本项目混用；本方案是 **Tela Director + MiniMax 导演台**，不是 Mie 拆节点导演台。

### 可选（画质二采 / 放大）

| 内容 | 仓库 | 说明 |
|------|------|------|
| MiniMax **Director Refine** 节点 | 已包含在 **ComfyUI_MiniMaxH3_Director** 内 | 一采后再放大精修；Tela Director 直连 SaveVideo 时 **没有** 二采 |
| H3 latent 放大权重 | 见 MiniMax Director README | 放 `ComfyUI/models/latent_upscale_models/` |

---

## 二、模型与权重（ComfyUI `models/` 下）

节点下拉框会从 ComfyUI 扫描文件名；名称因下载源可能略有不同，但类型需对齐：

| 类型 | `folder_paths` 目录 | 本节点优先匹配的名字（子串） |
|------|-------------------|------------------------------|
| 扩散 / Ref2VA checkpoint | `models/diffusion_models/` | 含 **`_tela`** 或 **`ref2va`** 的 Ref2VA 权重 |
| 文本编码器 | `models/text_encoders/` | **`qwen3vl_32b_minimax_h3_int8_convrot`** 或 **`minimax_h3`** |
| 视频 VAE | `models/vae/` | **`minimax_h3_video_vae_int8_convrot`** 或 **`minimax_h3_video_vae_fp16`**（fp16 通常略更清晰） |
| 音频 VAE（**必填**） | `models/vae/` | **`minimax_h3_audio_vae_fp32.safetensors`**（与 Tela Ref2VA Sampler 同一项；无则 r2v 无法正常出音轨） |

具体下载方式见 [ComfyUI MiniMax H3 文档](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 与 MiniMax / Comfy 官方工作流。  
**Mie-Tela** 安装完成后，用节点 **「Tela Check Runtime 🐑」** 检查 CUDA 与 Tela 包是否就绪（不代替模型是否齐全）。

---

## 三、环境要求

- **OS**：与 Mie-Tela 一致——**Linux x86_64** 或 **Windows x64**
- **GPU**：NVIDIA + CUDA（Tela 加速依赖官方 Tela 运行时）
- **Python**：≥ 3.10（与当前 ComfyUI 环境一致）
- **ComfyUI**：≥ **0.30.0**（含官方 MiniMax H3）

---

## 四、全新安装（从零到能用）

以下路径假设 ComfyUI 根目录为 `ComfyUI`，请按你的实际路径替换。

### 1. 安装 ComfyUI 并确认版本 ≥ 0.30.0

按官方文档安装即可。

### 2. 克隆三个 custom_nodes 插件

```bash
cd ComfyUI/custom_nodes

git clone https://github.com/bank010/ComfyUI-Tela-Director.git
git clone https://github.com/bank010/ComfyUI_MiniMaxH3_Director.git
git clone https://github.com/MieMieeeee/ComfyUI-Mie-Tela.git
```

### 3. Python 依赖

使用 **ComfyUI 正在使用的同一个 Python**：

```bash
# MiniMax 导演台（时间轴读视频等）
pip install -r ComfyUI_MiniMaxH3_Director/requirements.txt

# Mie-Tela：按该仓库 README 执行 install（会下载 Tela 官方包到插件 .runtime/）
# 常见做法（以 Mie-Tela 仓库当前文档为准）：
#   python ComfyUI-Mie-Tela/install.py
# 或通过 ComfyUI Manager 安装 Mie-Tela 时自动执行
```

### 4. 安装模型

将 H3 / Ref2VA / VAE / 文本编码器放到上表对应 `models/` 子目录。

### 5. MiniMax 导演台挂接（无需手跑命令）

导演台界面在 **bank010/ComfyUI_MiniMaxH3_Director** 的 `minimax_timeline.js` 里。素材组只在节点被登记为固定 **r2v** 时出现（与 `MiniMaxH3DirectorReferenceToVideo` 相同）。

本插件启动时只做这一件事：在 `FIXED_DIRECTOR_TASK_KEYS` 里加上

- `MieTelaDirector`
- `MieTelaDirectorReferenceToVideo`

两者都映射为 `r2v`。不会整文件替换导演台脚本。

- 不用手跑 patch 脚本
- 已登记则跳过
- `git pull` 导演台之后，重启 ComfyUI 会再登记一次

自检：

```bash
grep MieTelaDirectorReferenceToVideo \
  ComfyUI/custom_nodes/ComfyUI_MiniMaxH3_Director/web/js/minimax_timeline.js
```

应能看到它出现在 `FIXED_DIRECTOR_TASK_KEYS` 里。

### 6. 重启与浏览器

```bash
# 按你的方式重启 ComfyUI（systemd / supervisor / 手动）
```

浏览器打开 ComfyUI 后 **硬刷新**（Mac：`Cmd+Shift+R`，Windows：`Ctrl+Shift+R`）。

### 7. 画布上添加节点

在节点菜单添加：

- **Tela Director · 参考生视频 🐑**（类名 `MieTelaDirectorReferenceToVideo`）

应看到 **一整块 MiniMax 导演台**（公共参数、素材 1 卡片、时间轴刻度、预览），**不应**再出现本插件早期的「内置简化导演台」顶栏。

**图 / 视频 / 音频上传位置（与 [bank010 导演台](https://github.com/bank010/ComfyUI_MiniMaxH3_Director) 的参考生视频节点相同）：**

1. 在导演台里找到 **「素材 1」** 卡片，使用 **参考图片 / 参考视频 / 参考音频**。
2. 全片共用素材放在上方 **公共参数**（打开公共启用）；每一组再追加本组素材。
3. 上方时间轴用于预览、选段和时长，上传在素材组里完成。

不要找节点上的 `picture_1`…`picture_9` 接口。

### 8. 成片接线

```
Tela Director (images, fps, audio)
    → CreateVideo
    → SaveVideo
```

### 9. 验证 Tela（建议）

添加 **Tela Check Runtime 🐑**，点 **Check Runtime**，显示就绪后再跑长任务。

---

## 五、导演台挂接说明（必读）

| 问题 | 答案 |
|------|------|
| 用哪一份导演台？ | **[bank010/ComfyUI_MiniMaxH3_Director](https://github.com/bank010/ComfyUI_MiniMaxH3_Director)**。不要用 AIMixer 原版替换服务器上的这一份。 |
| 能否完全不改导演台文件？ | 不能。Tela 类名必须写进 `FIXED_DIRECTOR_TASK_KEYS`，否则没有素材组。启动时自动写入。 |
| 还要手动跑 patch 脚本吗？ | 不用。更新本插件后重启 ComfyUI。 |
| 升级导演台后要做什么？ | 重启 ComfyUI，让自动登记再跑一遍，然后硬刷新，删掉旧节点重拖。 |
| 没有素材组、或宽高变成 NaN？ | 多半是加载了旧节点或旧脚本。硬刷新后 **从菜单重新添加节点**，不要沿用画布上已经错位的那个。 |

---

## 六、已装环境如何更新

```bash
cd ComfyUI/custom_nodes/ComfyUI-Tela-Director
git pull

cd ../ComfyUI_MiniMaxH3_Director
git pull

cd ../ComfyUI-Mie-Tela
git pull
# 若 Mie-Tela 要求，重新运行其 install.py

# 重启 ComfyUI（会自动重新挂接 MiniMax 导演台）+ 浏览器硬刷新
```

云服务器若 `git pull` 因权限失败，可用本机 `rsync` / `scp` 同步 `ComfyUI-Tela-Director` 目录，**重启 ComfyUI** 即可。

---

## 七、节点能力与常用参数

| 项目 | 说明 |
|------|------|
| `task_type` | 固定 **r2v**；补丁后界面上会隐藏多余项 |
| `timeline_data` | 导演台序列化的 JSON（v5）；**`output.width/height` 优先于** 节点上陈旧的 width/height |
| `continuity` | **关闭** = 每段独立；多段衔接用「上一段末帧」或「上一段尾部引导」 |
| `clear_vram_between_segments` | 多段时建议 **开启** |
| `audio_vae` / `start_from` | 与 **Tela Ref2VA Sampler** 一致；多段一采保持 **`empty latent`** |
| `steps` / `denoise` / `sampler` | 与 Mie-Tela 单段采样一致；快跑可用 4 步，常规定 **8** 步起 |
| `report` 输出 | 跑完后查看 `canvas=宽×高`，那是真实采样分辨率 |

---

## 八、画质与输出分辨率

| 项目 | 说明 |
|------|------|
| 默认档位 | 导演台 **0.4 百万像素** → 9:16 约 **480×864**（H3 一采常用档） |
| 更清晰 | 输出区 **百万像素 1.0** → 9:16 约 **768×1376**；显存与时间显著增加 |
| 预览 | 舞台预览被缩小，**糊不代表成片**；以 `report` 的 `canvas=` 为准 |
| 示例 API | `example_workflows/tela_*_api.json` 中部分为 **320×576、少步数**，仅用于跑通 |
| 官网级锐利 | 一采后可接 MiniMax **Director Refine**（同一 MiniMax 插件内） |

---

## 九、示例与工作流

| 文件 | 用途 |
|------|------|
| `example_workflows/tela_director_ref2v_api.json` | 较长 r2v API 示例（480×864 档） |
| `example_workflows/tela_4seg_1s_video_api.json` | 4 段短视频 API（偏低分辨率测试） |
| `example_workflows/tela_test_1s_per_segment_api.json` | 2 段 API 测试 |

---

## 十、开发

```bash
cd ComfyUI-Tela-Director
PYTHONPATH=. python -m unittest discover -s tests -v
```

---

## 十一、架构关系（简图）

```
ComfyUI (≥0.30, 官方 H3 模型目录)
    ├── ComfyUI-Mie-Tela          → sample_h3 / Ref2VA 加速
    ├── ComfyUI_MiniMaxH3_Director（bank010）→ 导演台 UI、素材组、媒体读写
    └── ComfyUI-Tela-Director     → 解析 timeline，逐段调 Tela
              ↑
    minimax_ui_patch：把 MieTelaDirector* 登记为 r2v
```

---

## License

Apache-2.0（见仓库）。MiniMax、Tela、各模型权重遵循其各自许可证与使用条款。