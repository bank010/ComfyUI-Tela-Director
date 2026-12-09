# ComfyUI Tela Director

多段 **r2v** + **Tela 逐段采样**；画布界面使用 **MiniMax H3 导演台**（时间轴、素材组、参考图上传），与本插件 **不会**再叠一层简化 UI。

## 依赖

- ComfyUI + [ComfyUI-Mie-Tela](https://github.com/MieMieeeee/ComfyUI-Mie-Tela)
- [ComfyUI_MiniMaxH3_Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director)（**导演台界面** + 参考音视频读 input）
- Ref2VA 权重与 VAE / 文本编码器

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/bank010/ComfyUI-Tela-Director.git
# 还需 clone ComfyUI_MiniMaxH3_Director、ComfyUI-Mie-Tela

python3 ComfyUI-Tela-Director/scripts/patch_minimax_timeline_for_tela.py "$(pwd)"
```

重启 ComfyUI，**硬刷新**浏览器。节点：**Tela Director · 参考生视频 🐑**

`patch_minimax_timeline_for_tela.py` 只需执行一次（升级 MiniMax 插件后若界面丢失再执行）。

## 界面

- **只有** MiniMax 导演台那一套（你截图里带素材 1、预览、时间轴刻度那版）
- 采样：Comfy 原生 **seed / 降噪 / 步数 / 显存**
- 成片：**CreateVideo → SaveVideo**

参考图在导演台格子里上传，无 `picture_*` 接口。

## 开发

```bash
PYTHONPATH=. python -m unittest discover -s tests -v
```