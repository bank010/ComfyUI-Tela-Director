import { app } from "../../scripts/app.js";

const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);

const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

/** 只挂 MiniMax H3 导演台 UI；不要在本插件再叠一层简化导演台。 */
function stripLegacyInputs(node) {
    if (!node?.inputs?.length) return;
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        if (REMOVED_INPUTS.has(node.inputs[i]?.name)) node.removeInput(i);
    }
}

function warnIfNoMiniMaxUi(node) {
    setTimeout(() => {
        if (node._minimaxEditor || node._minimaxDomWidget) return;
        console.warn(
            "[Tela Director] 未加载 MiniMax 导演台 UI。请安装 ComfyUI_MiniMaxH3_Director，并执行：\n"
            + "  python3 ComfyUI-Tela-Director/scripts/patch_minimax_timeline_for_tela.py <custom_nodes路径>\n"
            + "然后硬刷新浏览器。",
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
            warnIfNoMiniMaxUi(this);
            return result;
        };
    },
    async loadedGraphNode(node) {
        if (!NODE_TYPES.has(node.comfyClass || node.type)) return;
        stripLegacyInputs(node);
        warnIfNoMiniMaxUi(node);
    },
});