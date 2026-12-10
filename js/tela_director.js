import { app } from "../../scripts/app.js";

/** 仅改节点定义；导演台逻辑在 MiniMax minimax_timeline.js 的 Tela 挂接里，避免与工作流加载/onConfigure 叠层递归。 */
const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);

const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

app.registerExtension({
    name: "Mie.TelaDirector.NodeHooks",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (!NODE_TYPES.has(nodeData.name)) return;
        const opt = nodeData.input?.optional;
        if (opt) {
            for (const key of REMOVED_INPUTS) delete opt[key];
        }
    },
});