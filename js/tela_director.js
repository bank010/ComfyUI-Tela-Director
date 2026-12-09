import { app } from "../../scripts/app.js";

const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);

/** 已从 Python 定义删除；旧工作流序列化仍会带回这些口。 */
const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

function isTelaNode(node) {
    const cls = node?.comfyClass || node?.type || "";
    return NODE_TYPES.has(cls);
}

function stripLegacyInputs(node) {
    if (!isTelaNode(node) || !node.inputs?.length) return false;
    let changed = false;
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        const name = node.inputs[i]?.name;
        if (REMOVED_INPUTS.has(name)) {
            node.removeInput(i);
            changed = true;
        }
    }
    if (changed) {
        node.setSize(node.computeSize());
    }
    return changed;
}

function scheduleStrip(node) {
    const run = () => stripLegacyInputs(node);
    run();
    queueMicrotask(run);
    setTimeout(run, 0);
    setTimeout(run, 100);
    setTimeout(run, 500);
}

app.registerExtension({
    name: "Mie.TelaDirector.NodeHooks",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (!NODE_TYPES.has(nodeData.name)) return;

        const opt = nodeData.input?.optional;
        if (opt) {
            for (const key of REMOVED_INPUTS) {
                delete opt[key];
            }
        }

        const onCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function onNodeCreated() {
            const result = onCreated?.apply(this, arguments);
            scheduleStrip(this);
            if (!this._minimaxDomWidget) {
                console.warn(
                    "[Tela Director] 请执行 scripts/patch_minimax_timeline_for_tela.py 并硬刷新浏览器。",
                );
            }
            return result;
        };

        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function onConfigure(data) {
            const result = onConfigure?.apply(this, arguments);
            scheduleStrip(this);
            return result;
        };
    },

    async loadedGraphNode(node) {
        if (!isTelaNode(node)) return;
        scheduleStrip(node);
    },

    async nodeCreated(node) {
        if (!isTelaNode(node)) return;
        scheduleStrip(node);
    },
});