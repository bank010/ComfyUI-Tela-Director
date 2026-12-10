"""Install-time hook: register Tela nodes with MiniMax H3 Director timeline UI."""

from __future__ import annotations

import logging
import re
from pathlib import Path

log = logging.getLogger("ComfyUI-Tela-Director")

MARKER = "/* TELA_DIRECTOR_NODE_BRIDGE */"
WIRED_MARKER = "/* TELA_WIRED_INPUT_SYNC */"
R2V_MARKER = "/* TELA_R2V_UI_SYNC */"

R2V_BLOCK = """
/* TELA_R2V_UI_SYNC */
function telaAssignWidget(w, value) {
    if (!w || Object.is(w.value, value)) return;
    w.value = value;
}

function normalizeTelaDirectorSampleWidgets(node) {
    if (!isTelaDirectorNode(node) || node._telaNormalizingWidgets) return;
    node._telaNormalizingWidgets = true;
    try {
    const intDefaults = { seed: 7, steps: 8, continuity_frames: 22 };
    const floatDefaults = {
        cfg: 1.0,
        frame_rate: 24,
        denoise: 1.0,
        video_shift: 6.0,
        audio_shift: 3.0,
    };
    const comboDefaults = {
        sampler: "euler",
        scheduler: "default",
        attention: "spark",
        vram_budget: "auto",
    };
    const isBad = (v) => v === undefined || v === null || v === ""
        || (typeof v === "number" && Number.isNaN(v));
    for (const w of node.widgets || []) {
        const name = w.name;
        if (isBad(w.value)) {
            if (name in intDefaults) telaAssignWidget(w, intDefaults[name]);
            else if (name in floatDefaults) telaAssignWidget(w, floatDefaults[name]);
            else if (name in comboDefaults) telaAssignWidget(w, comboDefaults[name]);
        } else if (name === "sampler" && typeof w.value === "number") {
            telaAssignWidget(w, comboDefaults.sampler);
        } else if (name === "steps" && typeof w.value !== "number") {
            const n = parseInt(String(w.value), 10);
            telaAssignWidget(w, Number.isFinite(n) ? n : intDefaults.steps);
        } else if (name === "seed" && typeof w.value !== "number") {
            const n = parseInt(String(w.value), 10);
            telaAssignWidget(w, Number.isFinite(n) ? n : intDefaults.seed);
        } else if (name === "denoise" && typeof w.value === "number" && w.value > 1.0) {
            telaAssignWidget(w, floatDefaults.denoise);
        }
    }
    const seedW = node.widgets?.find((w) => w.name === "seed");
    if (seedW?.linkedWidgets) {
        for (const lw of seedW.linkedWidgets) {
            if (!isBad(lw.value)) continue;
            const opts = lw.options?.values || lw.options?.enum;
            telaAssignWidget(lw, opts?.[0] ?? "randomize");
        }
    }
    node.setDirtyCanvas?.(true, true);
    } finally {
        node._telaNormalizingWidgets = false;
    }
}
globalThis.normalizeTelaDirectorSampleWidgets = normalizeTelaDirectorSampleWidgets;

function stripLegacyTelaDirectorInputs(node) {
    if (!isTelaDirectorNode(node) || node._telaLegacyInputsStripped) return;
    node._telaLegacyInputsStripped = true;
  const names = new Set(["reference_video", "reference_audio"]);
  for (let n = 1; n <= 9; n++) names.add(`picture_${n}`);
    for (let i = (node.inputs || []).length - 1; i >= 0; i--) {
      if (names.has(node.inputs[i]?.name)) node.removeInput(i);
    }
}

function telaSegmentHasR2vThumb(editor, seg) {
    if (!seg) return false;
    const refs = [...(seg.refs || [])];
    const common = listCommonImageRefs?.(editor) || [];
    const img = refs.find((r) => r?.imageFile)?.imageFile
        || common.find((r) => r?.imageFile)?.imageFile;
    if (img) return true;
    if (seg.previewB64 || (Array.isArray(seg.previewFrames) && seg.previewFrames.length)) return true;
    return [...(seg.refVideos || [])].some((r) => (
        r?.videoFile || r?.previewImageFile || r?.previewImageUrl || r?.linked
    ));
}

MiniMaxH3DirectorEditor.prototype.scrollTelaBatchCardIntoView = function scrollTelaBatchCardIntoView() {
    if (!isTelaDirectorNode(this.node) || !this.isR2vBatch?.()) return;
    this.batchPanel?.classList.remove("hidden");
    this.root?.classList.add("bd-batch-fill");
    const idx = Number(this.selectedIndex ?? 0);
    const card = this.batchList?.querySelector(`.bd-batch-card[data-batch-index="${idx}"]`)
        || this.batchList?.querySelector(".bd-batch-card");
    card?.scrollIntoView({ block: "nearest", behavior: "smooth" });
};

MiniMaxH3DirectorEditor.prototype.syncTelaDirectorR2vUi = function syncTelaDirectorR2vUi(opts = {}) {
    if (!isTelaDirectorNode(this.node) || this._telaSyncingR2vUi) return;
    this._telaSyncingR2vUi = true;
    try {
    normalizeTelaDirectorSampleWidgets(this.node);
    const R2V_LABEL = "r2v — 参考主体生视频(Reference to Video)";
    if (this.taskTypeWidget) telaAssignWidget(this.taskTypeWidget, R2V_LABEL);
    if (this.globalTask) this.globalTask.value = "r2v";
    const fpsW = this.frameRateWidget;
    const fps = parseFloat(fpsW?.value || this.timeline?.frameRate || 24);
    if (!Number.isFinite(fps) || fps > 60 || fps < 8) {
        telaAssignWidget(fpsW, 24);
        if (this.timeline) this.timeline.frameRate = 24;
    }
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
    if (opts.scrollToBatch !== false && !this._telaBatchScrolledOnce) {
        this._telaBatchScrolledOnce = true;
        this.scrollTelaBatchCardIntoView?.();
    }
    } finally {
        this._telaSyncingR2vUi = false;
    }
};

if (!MiniMaxH3DirectorEditor.prototype._telaR2vDrawPatched) {
    MiniMaxH3DirectorEditor.prototype._telaR2vDrawPatched = true;
    const _telaOrigDrawSegThumb = MiniMaxH3DirectorEditor.prototype.drawSegmentThumbnails;
    MiniMaxH3DirectorEditor.prototype.drawSegmentThumbnails = function telaDrawSegmentThumbnails(
        ctx, seg, startX, pxWidth, y0, h, index,
    ) {
        _telaOrigDrawSegThumb.call(this, ctx, seg, startX, pxWidth, y0, h, index);
        if (!isTelaDirectorNode(this.node) || !this.isR2vBatch?.() || telaSegmentHasR2vThumb(this, seg)) {
            return;
        }
        ctx.save();
        ctx.beginPath();
        ctx.rect(startX + 2, y0 + 4, pxWidth - 4, h - 8);
        ctx.clip();
        ctx.fillStyle = "rgba(0,0,0,.55)";
        ctx.fillRect(startX + 2, y0 + h * 0.55, pxWidth - 4, h * 0.4);
        ctx.fillStyle = "#9ad4b0";
        ctx.font = "11px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("↓ 请在下方「素材组」上传图/视频/音频", startX + pxWidth / 2, y0 + h * 0.72);
        ctx.restore();
    };

    const _telaOrigMouseDown = MiniMaxH3DirectorEditor.prototype.onMouseDown;
    MiniMaxH3DirectorEditor.prototype.onMouseDown = function telaOnMouseDown(e) {
        _telaOrigMouseDown.call(this, e);
        if (!isTelaDirectorNode(this.node) || !this.isR2vBatch?.()) return;
        queueMicrotask(() => this.scrollTelaBatchCardIntoView?.());
    };
}

if (!initDirectorEditor._telaDirectorWrapped) {
    const _telaOrigInitDirectorEditor = initDirectorEditor;
    initDirectorEditor = function initDirectorEditorTelaWrap(node) {
        if (isTelaDirectorNode(node)) {
            stripLegacyTelaDirectorInputs(node);
            normalizeTelaDirectorSampleWidgets(node);
        }
        const editor = _telaOrigInitDirectorEditor(node);
        if (editor && isTelaDirectorNode(node)) {
            queueMicrotask(() => editor.syncTelaDirectorR2vUi?.({
                scrollToBatch: !editor._telaR2vLayoutSynced,
            }));
            editor._telaR2vLayoutSynced = true;
        }
        return editor;
    };
    initDirectorEditor._telaDirectorWrapped = true;
}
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
            if (tt && !tt.value) tt.value = r2vLabel;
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

CONFIGURE_HOOK_OLD = """                ed.scheduleSettleRender?.();
            }, 80);
            return out;
        };
    },
});"""

CONFIGURE_HOOK_NEW = """                ed.scheduleSettleRender?.();
                if (isTelaDirectorNode(this)) {
                    ed.syncTelaDirectorR2vUi?.({ scrollToBatch: false });
                }
            }, 80);
            return out;
        };
    },
});"""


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


# bank010/ComfyUI_MiniMaxH3_Director：素材组由固定任务节点类型打开，不要改写整份 timeline。
FORK_TASK_KEYS = """const FIXED_DIRECTOR_TASK_KEYS = Object.freeze({
    MiniMaxH3DirectorTextToVideo: "t2v",
    MiniMaxH3DirectorImageToVideo: "fl2v",
    MiniMaxH3DirectorReferenceToVideo: "r2v",
    MiniMaxH3DirectorReferenceToVideoV2: "r2v",
});"""

FORK_TASK_KEYS_TELA = """const FIXED_DIRECTOR_TASK_KEYS = Object.freeze({
    MiniMaxH3DirectorTextToVideo: "t2v",
    MiniMaxH3DirectorImageToVideo: "fl2v",
    MiniMaxH3DirectorReferenceToVideo: "r2v",
    MiniMaxH3DirectorReferenceToVideoV2: "r2v",
    MieTelaDirector: "r2v",
    MieTelaDirectorReferenceToVideo: "r2v",
});"""


def patch_text(text: str) -> str:
    if "FIXED_DIRECTOR_TASK_KEYS" in text:
        if 'MieTelaDirectorReferenceToVideo: "r2v"' in text:
            return text
        if FORK_TASK_KEYS not in text:
            raise RuntimeError(
                "这是 bank010 导演台，但 FIXED_DIRECTOR_TASK_KEYS 和预期不一致，已停止修改以免盖掉素材组。"
            )
        return text.replace(FORK_TASK_KEYS, FORK_TASK_KEYS_TELA, 1)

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
    if CONFIGURE_HOOK_OLD in updated and "ed.syncTelaDirectorR2vUi?.({ scrollToBatch: false })" not in updated:
        updated = updated.replace(CONFIGURE_HOOK_OLD, CONFIGURE_HOOK_NEW, 1)
    if R2V_MARKER in updated and "stripLegacyTelaDirectorInputs" not in updated:
        updated = re.sub(
            r"/\* TELA_R2V_UI_SYNC \*/.*?initDirectorEditor\._telaDirectorWrapped = true;\n}",
            R2V_BLOCK.strip().rstrip(";") + "\n}",
            updated,
            count=1,
            flags=re.DOTALL,
        )
    return updated


def apply_minimax_ui_patch(custom_nodes: Path | None = None) -> str:
    """Patch MiniMax timeline JS so Tela nodes use the director UI. Idempotent."""
    root = custom_nodes or default_custom_nodes_dir()
    path = locate_timeline(root)
    if path is None:
        return "missing_minimax"
    original = path.read_text(encoding="utf-8")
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