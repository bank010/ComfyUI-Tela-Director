import { app } from "../../scripts/app.js";

const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);

const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

function stripLegacyInputs(node) {
    if (!node?.inputs?.length) return;
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        if (REMOVED_INPUTS.has(node.inputs[i]?.name)) node.removeInput(i);
    }
}

function refreshTelaR2vDirector(node) {
    const sync = node._minimaxEditor?.syncTelaDirectorR2vUi;
    if (typeof sync === "function") {
        sync.call(node._minimaxEditor);
        return true;
    }
    return false;
}

function scheduleTelaDirectorRefresh(node) {
    let tries = 0;
    const tick = () => {
        tries += 1;
        if (refreshTelaR2vDirector(node)) return;
        if (tries < 60) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    setTimeout(() => refreshTelaR2vDirector(node), 400);
}

function warnIfNoMiniMaxUi(node) {
    setTimeout(() => {
        if (node._minimaxEditor || node._minimaxDomWidget) {
            scheduleTelaDirectorRefresh(node);
            return;
        }
        console.warn(
            "[Tela Director] 未加载 MiniMax 导演台 UI。请确认已安装 ComfyUI_MiniMaxH3_Director，"
            + "重启 ComfyUI（本插件会在启动时自动挂接导演台），再硬刷新浏览器。",
        );
    }, 800);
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
        const onSelected = nodeType.prototype.onSelected;
        nodeType.prototype.onSelected = function onSelected() {
            const result = onSelected?.apply(this, arguments);
            refreshTelaR2vDirector(this);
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