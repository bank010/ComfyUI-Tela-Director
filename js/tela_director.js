import { app } from "../../scripts/app.js";

const NODE = "MieTelaDirector";
const FPS = 24;

function framesForSeconds(seconds) {
    const requested = Math.round(Number(seconds) * FPS);
    let frames = 17 * Math.max(0, Math.round((requested - 5) / 17)) + 5;
    if (frames < 22) frames = 22;
    const maxFrames = 17 * Math.floor((14400 - 5) / 17) + 5;
    return Math.min(frames, maxFrames);
}

function readShots(raw) {
    let data;
    try {
        data = JSON.parse(raw);
    } catch (error) {
        return { error: "时间轴 JSON 无法解析", segments: [] };
    }
    if (Array.isArray(data)) data = { segments: data };
    const items = data && Array.isArray(data.segments) ? data.segments : [];
    return {
        error: "",
        segments: items.map((item) => {
            const frames = Number(item.frames || item.frameCount || item.length) || framesForSeconds(item.seconds || item.durationSec || 5);
            const ref = Array.isArray(item.refs) ? item.refs.find((entry) => entry && (entry.imageFile || entry.fileName)) : null;
            return {
                prompt: item.prompt || "",
                frames,
                continuity: Boolean(item.continuityFromPrev || item.continuity),
                imageFile: item.imageFile || (ref ? (ref.imageFile || ref.fileName) : "") || "",
            };
        }),
    };
}

function snapFrames(frames) {
    let value = 17 * Math.max(0, Math.round((Number(frames) - 5) / 17)) + 5;
    if (value < 22) value = 22;
    const maxFrames = 17 * Math.floor((14400 - 5) / 17) + 5;
    return Math.min(value, maxFrames);
}

function writeShots(segments) {
    return JSON.stringify({
        version: 1,
        segments: segments.map((segment) => {
            const item = {
                prompt: segment.prompt,
                frames: snapFrames(segment.frames),
                continuityFromPrev: Boolean(segment.continuity) && segments.indexOf(segment) > 0,
            };
            if (segment.imageFile.trim()) item.imageFile = segment.imageFile.trim();
            return item;
        }),
    }, null, 2);
}

function hideWidget(widget) {
    widget.hidden = true;
    widget.computeSize = () => [0, -4];
}

function field(labelText, element) {
    const row = document.createElement("label");
    row.style.display = "grid";
    row.style.gap = "4px";
    row.style.margin = "6px 0";
    const label = document.createElement("span");
    label.textContent = labelText;
    label.style.opacity = "0.75";
    label.style.fontSize = "12px";
    row.append(label, element);
    return row;
}

function attachEditor(node) {
    if (node.__telaDirector) return;
    const source = (node.widgets || []).find((widget) => widget.name === "segments");
    if (!source) return;
    node.__telaDirector = true;

    const root = document.createElement("div");
    root.style.padding = "8px";
    root.style.display = "grid";
    root.style.gap = "8px";
    const status = document.createElement("div");
    status.style.fontSize = "12px";
    status.style.opacity = "0.8";
    const list = document.createElement("div");
    list.style.display = "grid";
    list.style.gap = "8px";
    const add = document.createElement("button");
    add.type = "button";
    add.textContent = "添加片段";
    root.append(status, list, add);

    let shots = [];
    let writing = false;

    function commit(rerender) {
        writing = true;
        source.value = writeShots(shots);
        source.callback?.(source.value);
        writing = false;
        if (rerender) render();
        else status.textContent = `${shots.length} 段 · ${shots.reduce((sum, shot) => sum + shot.frames, 0)} 帧`;
    }

    function render() {
        list.replaceChildren();
        const total = shots.reduce((sum, shot) => sum + shot.frames, 0);
        status.textContent = shots.length
            ? `${shots.length} 段 · ${total} 帧 · ${(total / FPS).toFixed(2)} 秒`
            : "还没有片段";
        shots.forEach((shot, index) => {
            const card = document.createElement("div");
            card.style.border = "1px solid rgba(255,255,255,0.15)";
            card.style.borderRadius = "8px";
            card.style.padding = "8px";
            const title = document.createElement("div");
            title.textContent = `片段 ${index + 1} · ${shot.frames} 帧 · ${(shot.frames / FPS).toFixed(2)} 秒`;
            title.style.fontWeight = "600";
            const seconds = document.createElement("input");
            seconds.type = "number";
            seconds.min = "0.9";
            seconds.max = "60";
            seconds.step = "0.1";
            seconds.value = (shot.frames / FPS).toFixed(3);
            seconds.addEventListener("change", () => {
                shot.frames = framesForSeconds(seconds.value);
                commit(true);
            });
            const continuity = document.createElement("input");
            continuity.type = "checkbox";
            continuity.checked = shot.continuity;
            continuity.disabled = index === 0;
            continuity.addEventListener("change", () => {
                shot.continuity = continuity.checked;
                commit(false);
            });
            const continuityLabel = document.createElement("span");
            continuityLabel.textContent = " 衔接上一段";
            const continuityRow = document.createElement("label");
            continuityRow.append(continuity, continuityLabel);
            const image = document.createElement("input");
            image.type = "text";
            image.placeholder = "input 目录中的文件名，可空";
            image.value = shot.imageFile;
            image.addEventListener("change", () => {
                shot.imageFile = image.value;
                commit(false);
            });
            const prompt = document.createElement("textarea");
            prompt.rows = 5;
            prompt.style.width = "100%";
            prompt.style.boxSizing = "border-box";
            prompt.value = shot.prompt;
            prompt.addEventListener("change", () => {
                shot.prompt = prompt.value;
                commit(false);
            });
            const remove = document.createElement("button");
            remove.type = "button";
            remove.textContent = "删除这段";
            remove.disabled = shots.length === 1;
            remove.addEventListener("click", () => {
                shots.splice(index, 1);
                if (shots[0]) shots[0].continuity = false;
                commit(true);
            });
            card.append(
                title,
                field("时长（秒）", seconds),
                continuityRow,
                field("这段的参考图", image),
                field("提示词", prompt),
                remove,
            );
            list.append(card);
        });
        const height = Math.max(280, root.scrollHeight + 20);
        if (node.__telaWidget) node.__telaWidget.computeSize = () => [node.size[0], height];
        node.setDirtyCanvas(true, true);
    }

    function refresh() {
        if (writing) return;
        const parsed = readShots(source.value || "");
        shots = parsed.segments.length ? parsed.segments : [{
            prompt: "", frames: 124, continuity: false, imageFile: "",
        }];
        if (parsed.error) status.textContent = parsed.error;
        render();
    }

    add.addEventListener("click", () => {
        shots.push({ prompt: "", frames: 124, continuity: shots.length > 0, imageFile: "" });
        commit(true);
    });

    const widget = node.addDOMWidget("tela_director_editor", "TELA_DIRECTOR_EDITOR", root, {
        getValue() { return ""; },
        setValue() {},
    });
    widget.serialize = false;
    node.__telaWidget = widget;
    hideWidget(source);
    const previous = node.onConfigure;
    node.onConfigure = function onConfigure() {
        previous?.apply(this, arguments);
        refresh();
    };
    refresh();
}

app.registerExtension({
    name: "Mie.TelaDirector",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== NODE) return;
        const created = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function onNodeCreated() {
            const result = created?.apply(this, arguments);
            attachEditor(this);
            return result;
        };
    },
});
