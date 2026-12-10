"""Install-time hook: register Tela nodes with MiniMax H3 Director timeline UI."""

from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger("ComfyUI-Tela-Director")

MARKER = "/* TELA_DIRECTOR_NODE_BRIDGE */"
WIRED_MARKER = "/* TELA_WIRED_INPUT_SYNC */"
R2V_MARKER = "/* TELA_R2V_UI_SYNC */"

R2V_BLOCK = """
/* TELA_R2V_UI_SYNC */
MiniMaxH3DirectorEditor.prototype.syncTelaDirectorR2vUi = function syncTelaDirectorR2vUi() {
    if (!isTelaDirectorNode(this.node)) return;
    const R2V_LABEL = "r2v — 参考主体生视频(Reference to Video)";
    if (this.taskTypeWidget) {
        this.taskTypeWidget.value = R2V_LABEL;
        this.taskTypeWidget.callback?.(R2V_LABEL);
    }
    if (this.globalTask) this.globalTask.value = "r2v";
    this.timeline ||= {};
    this.timeline.global ||= {
        refs: [], refVideos: [], refAudios: [],
        commonEnabled: false, commonCollapsed: false,
    };
    this.timeline.global.taskType = "r2v";
    this.timeline.batchWorkspaces ||= { r2v: { segments: [], globalCommon: {} } };
    this.timeline.batchWorkspaces.r2v.globalCommon ||= { refs: [], refVideos: [], refAudios: [] };
    ensureImageBatchTimeline(this);
    this._directorMode = "prompt_batch";
    this.applyTaskLayout(this._directorMode);
    this.populateTaskSelect?.(this.globalTask, this.taskTypeWidget?.value);
    if (this.isR2vBatch?.()) setR2vToolbar(this, true);
    this.setEditMode?.(this.timeline.editMode || "global");
    this.updateModeUI?.();
    this.renderImageBatchGroups?.();
    if (taskUsesReferenceAudios("r2v")) this.renderRefAudioSlots?.();
    if (this.usesR2vCommonPanel?.()) this.renderR2vCommonVideoSlots?.();
    this.scheduleTimelineSync?.();
    this.updateDomWidgetHeight?.();
};

const _telaWrapInitDirectorEditor = initDirectorEditor;
initDirectorEditor = function initDirectorEditorTelaWrap(node) {
    const editor = _telaWrapInitDirectorEditor(node);
    if (editor && isTelaDirectorNode(node)) {
        queueMicrotask(() => editor.syncTelaDirectorR2vUi());
        setTimeout(() => editor.syncTelaDirectorR2vUi(), 150);
    }
    return editor;
};
"""

IS_NODE_OLD = """function isMiniMaxH3DirectorNode(node) {
    const cls = node?.comfyClass || node?.type || "";
    return cls === "MiniMaxH3Director" || cls === "ComfyMiniMaxH3Director";
}"""

IS_NODE_NEW = f"""{MARKER}
function isTelaDirectorNode(node) {{
    const cls = node?.comfyClass || node?.type || "";
    return cls === "MieTelaDirector" || cls === "MieTelaDirectorReferenceToVideo";
}}

function isMiniMaxH3DirectorNode(node) {{
    const cls = node?.comfyClass || node?.type || "";
    return cls === "MiniMaxH3Director" || cls === "ComfyMiniMaxH3Director" || isTelaDirectorNode(node);
}}"""

IS_DEF_OLD = """function isDirectorNodeDef(nodeType, nodeData) {
    const cls = nodeType?.comfyClass || nodeData?.name || "";
    return cls === "MiniMaxH3Director" || cls === "ComfyMiniMaxH3Director";
}"""

IS_DEF_NEW = f"""function isDirectorNodeDef(nodeType, nodeData) {{
    const cls = nodeType?.comfyClass || nodeData?.name || "";
    return cls === "MiniMaxH3Director" || cls === "ComfyMiniMaxH3Director" || isTelaDirectorNode({{ comfyClass: cls }});
}}"""

HIDE_HOOK = """        for (const w of node.widgets || []) {
            if (HIDDEN_WIDGETS.includes(w.name)) hideWidget(w);
        }

        this.timelineWidget = this.widget("timeline_data");"""

HIDE_HOOK_NEW = """        for (const w of node.widgets || []) {
            if (HIDDEN_WIDGETS.includes(w.name)) hideWidget(w);
        }
        if (isTelaDirectorNode(node)) {
            const telaHidden = new Set(["task_type", "segments"]);
            for (const w of node.widgets || []) {
                if (telaHidden.has(w.name)) hideWidget(w);
            }
            const tt = this.widget("task_type");
            const r2vLabel = "r2v — 参考主体生视频(Reference to Video)";
            if (tt && (!tt.value || tt.value === "r2v")) {
                tt.value = r2vLabel;
                tt.callback?.(tt.value);
            }
        }

        this.timelineWidget = this.widget("timeline_data");"""

WIRED_BLOCK = """
/* TELA_WIRED_INPUT_SYNC */
if (typeof MiniMaxH3DirectorEditor !== "undefined" && !MiniMaxH3DirectorEditor.prototype.syncTelaWiredInputs) {
    MiniMaxH3DirectorEditor.prototype.syncTelaWiredInputs = function syncTelaWiredInputs() {};
}
"""

CONN_HOOK_OLD = """            this._minimaxEditor?.syncExternalGroupsTimeline?.();
            return out;
        };

        const onDeselected = nodeType.prototype.onDeselected;"""

CONN_HOOK_NEW = """            this._minimaxEditor?.syncExternalGroupsTimeline?.();
            this._minimaxEditor?.syncTelaWiredInputs?.();
            return out;
        };

        const onDeselected = nodeType.prototype.onDeselected;"""

INIT_HOOK_OLD = """        this.syncExternalGroupsTimeline();
        this.scheduleSettleRender();
    }

    _inputLinkConnected(name) {"""

INIT_HOOK_NEW = """        this.syncExternalGroupsTimeline();
        this.syncTelaWiredInputs?.();
        this.scheduleSettleRender();
    }

    _inputLinkConnected(name) {"""


def default_custom_nodes_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def locate_timeline(custom_nodes: Path) -> Path | None:
    candidates = [
        custom_nodes / "ComfyUI_MiniMaxH3_Director" / "web" / "js" / "minimax_timeline.js",
        custom_nodes / "ComfyUI-MiniMaxH3-Director" / "web" / "js" / "minimax_timeline.js",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def patch_text(text: str) -> str:
    updated = text
    if MARKER not in updated:
        if IS_NODE_OLD in updated:
            updated = updated.replace(IS_NODE_OLD, IS_NODE_NEW, 1)
            updated = updated.replace(IS_DEF_OLD, IS_DEF_NEW, 1)
            updated = updated.replace(HIDE_HOOK, HIDE_HOOK_NEW, 1)
        elif "isTelaDirectorNode" not in updated or "MieTelaDirector" not in updated:
            raise RuntimeError(
                "minimax_timeline.js 结构已变，无法自动挂接 Tela 导演台。"
                "请升级 ComfyUI-Tela-Director 或向 AIMixer 提 Issue。"
            )
    anchor = "function findDirectorNode(nodeId) {"
    if anchor not in updated:
        raise RuntimeError("minimax_timeline.js 缺少 findDirectorNode，无法挂接。")
    if WIRED_MARKER not in updated:
        updated = updated.replace(anchor, WIRED_BLOCK + "\n" + anchor, 1)
        if CONN_HOOK_OLD in updated:
            updated = updated.replace(CONN_HOOK_OLD, CONN_HOOK_NEW, 1)
        if INIT_HOOK_OLD in updated:
            updated = updated.replace(INIT_HOOK_OLD, INIT_HOOK_NEW, 1)
    if R2V_MARKER not in updated:
        updated = updated.replace(anchor, R2V_BLOCK + "\n" + anchor, 1)
    return updated


def apply_minimax_ui_patch(custom_nodes: Path | None = None) -> str:
    """Patch MiniMax timeline JS so Tela nodes use the director UI. Idempotent."""
    root = custom_nodes or default_custom_nodes_dir()
    path = locate_timeline(root)
    if path is None:
        return "missing_minimax"
    original = path.read_text(encoding="utf-8")
    if MARKER in original and WIRED_MARKER in original and R2V_MARKER in original:
        return "already"
    try:
        updated = patch_text(original)
    except RuntimeError as exc:
        log.warning("%s", exc)
        return f"failed:{exc}"
    if updated == original:
        return "already"
    path.write_text(updated, encoding="utf-8")
    log.info("已为 Tela Director 挂接 MiniMax 导演台 UI: %s", path)
    return "patched"