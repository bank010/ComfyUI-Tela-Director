import { app } from "../../scripts/app.js";

const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);

const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

const SAMPLE_DEFAULTS = {
    int: { seed: 7, steps: 8, continuity_frames: 22 },
    float: { cfg: 1.0, frame_rate: 24, denoise: 1.0, video_shift: 6.0, audio_shift: 3.0 },
    combo: { sampler: "euler", scheduler: "default", attention: "spark", vram_budget: "auto" },
};

const refreshScheduled = new WeakSet();

function isBadWidgetValue(v) {
    return v === undefined || v === null || v === ""
        || (typeof v === "number" && Number.isNaN(v));
}

function assignWidget(w, value) {
    if (!w || Object.is(w.value, value)) return;
    w.value = value;
}

function sanitizeTelaDirectorWidgets(node) {
    if (!NODE_TYPES.has(node?.comfyClass || node?.type) || node._telaSanitizingWidgets) return;
    if (typeof globalThis.normalizeTelaDirectorSampleWidgets === "function") {
        globalThis.normalizeTelaDirectorSampleWidgets(node);
        return;
    }
    node._telaSanitizingWidgets = true;
    try {
        for (const w of node.widgets || []) {
            const name = w.name;
            if (isBadWidgetValue(w.value)) {
                if (name in SAMPLE_DEFAULTS.int) assignWidget(w, SAMPLE_DEFAULTS.int[name]);
                else if (name in SAMPLE_DEFAULTS.float) assignWidget(w, SAMPLE_DEFAULTS.float[name]);
                else if (name in SAMPLE_DEFAULTS.combo) assignWidget(w, SAMPLE_DEFAULTS.combo[name]);
            } else if (name === "sampler" && typeof w.value === "number") {
                assignWidget(w, SAMPLE_DEFAULTS.combo.sampler);
            } else if (name === "denoise" && typeof w.value === "number" && w.value > 1.0) {
                assignWidget(w, SAMPLE_DEFAULTS.float.denoise);
            }
        }
        const seedW = node.widgets?.find((w) => w.name === "seed");
        for (const lw of seedW?.linkedWidgets || []) {
            if (!isBadWidgetValue(lw.value)) continue;
            const opts = lw.options?.values || lw.options?.enum;
            assignWidget(lw, opts?.[0] ?? "randomize");
        }
        node.setDirtyCanvas?.(true, true);
    } finally {
        node._telaSanitizingWidgets = false;
    }
}

function stripLegacyInputs(node) {
    if (!node?.inputs?.length) return;
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        if (REMOVED_INPUTS.has(node.inputs[i]?.name)) node.removeInput(i);
    }
}

function scheduleTelaDirectorRefresh(node) {
    if (!NODE_TYPES.has(node?.comfyClass || node?.type) || refreshScheduled.has(node)) return;
    refreshScheduled.add(node);
    let tries = 0;
    const tick = () => {
        tries += 1;
        const sync = node._minimaxEditor?.syncTelaDirectorR2vUi;
        if (typeof sync === "function") {
            sync.call(node._minimaxEditor, { scrollToBatch: tries <= 2 });
            return;
        }
        if (tries < 120) requestAnimationFrame(tick);
    };
    queueMicrotask(() => {
        sanitizeTelaDirectorWidgets(node);
        requestAnimationFrame(tick);
    });
}

function warnIfNoMiniMaxUi(node) {
    setTimeout(() => {
        if (node._minimaxEditor || node._minimaxDomWidget) return;
        console.warn(
            "[Tela Director] 未加载 MiniMax 导演台 UI。请确认已安装 ComfyUI_MiniMaxH3_Director，"
            + "重启 ComfyUI（本插件会在启动时自动挂接导演台），再硬刷新浏览器。",
        );
    }, 1200);
}

app.registerExtension({
    name: "Mie.TelaDirector.NodeHooks",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (!NODE_TYPES.has(nodeData.name)) return;
        const opt = nodeData.input?.optional;
        if (opt) {
            for (const key of REMOVED_INPUTS) delete opt[key];
        }
        const onCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function onNodeCreated() {
            const result = onCreated?.apply(this, arguments);
            stripLegacyInputs(this);
            scheduleTelaDirectorRefresh(this);
            warnIfNoMiniMaxUi(this);
            return result;
        };
        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function onConfigure() {
            const result = onConfigure?.apply(this, arguments);
            queueMicrotask(() => sanitizeTelaDirectorWidgets(this));
            return result;
        };
    },
    async loadedGraphNode(node) {
        if (!NODE_TYPES.has(node.comfyClass || node.type)) return;
        stripLegacyInputs(node);
        scheduleTelaDirectorRefresh(node);
        warnIfNoMiniMaxUi(node);
    },
});