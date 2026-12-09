#!/usr/bin/env python3
"""Register MieTelaDirector* in MiniMax timeline UI; sync wired picture_* into bottom material strip."""

from __future__ import annotations

import sys
from pathlib import Path

MARKER = "/* TELA_DIRECTOR_NODE_BRIDGE */"
WIRED_MARKER = "/* TELA_WIRED_INPUT_SYNC */"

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

WIRED_BLOCK = '''
/* TELA_WIRED_INPUT_SYNC */
function collectTelaWiredPictureRefs(graph, node) {
    const refs = [];
    for (let n = 1; n <= 9; n++) {
        const name = `picture_${n}`;
        const inp = (node?.inputs || []).find((i) => i?.name === name);
        if (!inp || inp.link == null) continue;
        patchUpstreamImageWidgetSync(graph, node, name);
        const path = resolveLinkedImageFile(graph, node, name);
        if (path) {
            refs.push({
                index: n - 1,
                imageFile: path,
                imageB64: "",
                _telaWired: true,
                wiredFrom: name,
            });
        }
    }
    return refs;
}

function syncTelaWiredInputsToEditor(editor) {
    if (!editor?.node || !isTelaDirectorNode(editor.node)) return;
    const graph = app.graph ?? app.canvas?.graph;
    const node = editor.node;
    const pics = collectTelaWiredPictureRefs(graph, node);
    const vidPath = resolveLinkedVideoFile(graph, node, "reference_video");
    const audPath = resolveLinkedAudioFile(graph, node, "reference_audio");

    editor.timeline ||= {};
    editor.timeline.global ||= {};
    editor.timeline.batchWorkspaces ||= { r2v: { globalCommon: {}, segments: [] } };
    editor.timeline.batchWorkspaces.r2v ||= { globalCommon: {}, segments: [] };
    const gc = editor.timeline.batchWorkspaces.r2v.globalCommon;

    const stripWired = (arr) => (arr || []).filter((r) => !r?._telaWired);
    gc.refs = stripWired(gc.refs);
    gc.refVideos = stripWired(gc.refVideos);
    gc.refAudios = stripWired(gc.refAudios);

    if (pics.length || vidPath || audPath) {
        editor.timeline.global.commonEnabled = true;
        gc.commonEnabled = true;
    }
    if (pics.length) {
        gc.refs = [...gc.refs, ...pics].sort(
            (a, b) => Number(a.index ?? 0) - Number(b.index ?? 0),
        );
    }
    if (vidPath) {
        gc.refVideos = [...gc.refVideos, {
            index: 0,
            videoFile: vidPath,
            fileName: mediaBaseName(vidPath),
            type: "input",
            subfolder: "",
            _telaWired: true,
        }];
    }
    if (audPath) {
        gc.refAudios = [...gc.refAudios, {
            index: 0,
            audioFile: audPath,
            fileName: mediaBaseName(audPath),
            type: "input",
            subfolder: "",
            _telaWired: true,
        }];
    }

    editor.timeline.global.refs = gc.refs;
    editor.timeline.global.refVideos = gc.refVideos;
    editor.timeline.global.refAudios = gc.refAudios;

    editor.renderImageBatchGroups?.();
    editor.updateSelectionUI?.();
}

if (typeof MiniMaxH3DirectorEditor !== "undefined" && !MiniMaxH3DirectorEditor.prototype.syncTelaWiredInputs) {
    MiniMaxH3DirectorEditor.prototype.syncTelaWiredInputs = function syncTelaWiredInputs() {
        syncTelaWiredInputsToEditor(this);
    };
}
'''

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


def locate_timeline(custom_nodes: Path) -> Path:
    candidates = [
        custom_nodes / "ComfyUI_MiniMaxH3_Director" / "web" / "js" / "minimax_timeline.js",
        custom_nodes / "ComfyUI-MiniMaxH3-Director" / "web" / "js" / "minimax_timeline.js",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(f"minimax_timeline.js not found under {custom_nodes}")


def patch(text: str) -> str:
    updated = text
    if MARKER not in updated:
        if IS_NODE_OLD not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (isMiniMaxH3DirectorNode)")
        updated = updated.replace(IS_NODE_OLD, IS_NODE_NEW, 1)
        if IS_DEF_OLD not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (isDirectorNodeDef)")
        updated = updated.replace(IS_DEF_OLD, IS_DEF_NEW, 1)
        if HIDE_HOOK not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (DirectorEditor ctor)")
        updated = updated.replace(HIDE_HOOK, HIDE_HOOK_NEW, 1)

    if WIRED_MARKER not in updated:
        anchor = "function findDirectorNode(nodeId) {"
        if anchor not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (findDirectorNode anchor)")
        updated = updated.replace(anchor, WIRED_BLOCK + "\n" + anchor, 1)
        if CONN_HOOK_OLD not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (onConnectionsChange)")
        updated = updated.replace(CONN_HOOK_OLD, CONN_HOOK_NEW, 1)
        if INIT_HOOK_OLD not in updated:
            raise RuntimeError("minimax_timeline.js layout changed (editor init tail)")
        updated = updated.replace(INIT_HOOK_OLD, INIT_HOOK_NEW, 1)

    return updated


def main() -> int:
    if len(sys.argv) > 1 and str(sys.argv[1]).endswith("minimax_timeline.js"):
        path = Path(sys.argv[1])
    else:
        custom_nodes = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "ComfyUI" / "custom_nodes"
        path = locate_timeline(custom_nodes)
    original = path.read_text(encoding="utf-8")
    updated = patch(original)
    if updated == original:
        print(f"already fully patched: {path}")
        return 0
    path.write_text(updated, encoding="utf-8")
    print(f"patched: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())