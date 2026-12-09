"""Tela Director: a multi-segment H3 director that samples through Tela."""

import logging

from .director_node import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

_log = logging.getLogger("ComfyUI-Tela-Director")
try:
    from .minimax_ui_patch import apply_minimax_ui_patch

    _patch_status = apply_minimax_ui_patch()
    if _patch_status == "patched":
        _log.info("MiniMax 导演台已自动挂接 Tela 节点（重启后请硬刷新浏览器）")
    elif _patch_status.startswith("failed:"):
        _log.warning("MiniMax 导演台自动挂接失败: %s", _patch_status[7:])
except Exception as _exc:  # noqa: BLE001 — 不因 UI 挂接失败阻止节点加载
    _log.warning("MiniMax 导演台自动挂接跳过: %s", _exc)

WEB_DIRECTORY = "./js"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
