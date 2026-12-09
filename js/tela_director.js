import { app } from "../../scripts/app.js";

const NODE = "MieTelaDirector";
const FPS = 24;
const RULER_H = 18;
const TRACK_H = 54;
const STYLE_ID = "tela-director-style";

const STYLE = `
.td-wrap{box-sizing:border-box;width:100%;height:100%;min-height:0;display:flex;flex-direction:column;gap:8px;padding:2px 2px 8px;color:#e8e8e8;font:11px/1.4 ui-sans-serif,system-ui,-apple-system,sans-serif}
.td-shared{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(140px,.6fr);gap:8px}
.td-field{display:flex;flex-direction:column;gap:4px;min-width:0}
.td-field span{color:#8d93a3;font-size:10px;letter-spacing:.04em}
.td-wrap input,.td-wrap textarea,.td-wrap select{width:100%;box-sizing:border-box;background:#141414;color:#f2f2f2;border:1px solid #2c2c2c;border-radius:6px;padding:7px 9px;font:12px/1.45 ui-sans-serif,system-ui,sans-serif;outline:none}
.td-controls{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.td-check{display:flex;align-items:center;gap:6px;min-height:32px;color:#c8c8c8;font-size:11px}
.td-check input{width:14px;height:14px;accent-color:#6ab0ff}
.td-wrap textarea{resize:vertical}
.td-wrap input:focus,.td-wrap textarea:focus{border-color:#7a9cff}
.td-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px}
.td-meta{color:#9aa0ae;font-size:11px}
.td-actions{display:flex;gap:6px}
.td-btn{height:28px;padding:0 12px;border-radius:4px;border:1px solid #3a3a3a;background:#222;color:#eee;cursor:pointer;font:11px/1 ui-sans-serif,system-ui,sans-serif}
.td-btn:hover{background:#2e2e2e;border-color:#555}
.td-btn.danger:hover{background:#4a1515;border-color:#c44;color:#faa}
.td-btn:disabled{opacity:.4;cursor:default}
.td-viewport{background:#1a1a1a;border:1px solid #2a2a2a;border-radius:8px;overflow:hidden;flex:0 0 auto}
.td-viewport canvas{display:block;width:100%;height:72px;cursor:pointer}
.td-panel{background:linear-gradient(165deg,#1c1c1c 0%,#141414 55%,#111 100%);border:1px solid #2c2c2c;border-radius:12px;padding:12px 14px;box-shadow:inset 0 1px 0 rgba(255,255,255,.04);display:flex;flex-direction:column;gap:10px;min-height:0;flex:1 1 auto}
.td-head{display:flex;align-items:center;gap:10px;min-width:0}
.td-head b{color:#f0f0f0;font-size:13px;font-weight:650;letter-spacing:.02em}
.td-head .td-meta{margin-right:auto}
.td-continuity{display:inline-flex;align-items:center;gap:6px;color:#b7c3d6;font-size:11px;user-select:none;cursor:pointer}
.td-continuity input{width:14px;height:14px;margin:0;accent-color:#6ab0ff}
.td-grid{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(150px,.55fr);gap:12px;align-items:stretch;min-height:0;flex:1 1 auto}
.td-prompt{min-height:220px;height:100%}
.td-side{display:flex;flex-direction:column;gap:8px}
.td-error{color:#f88;font-size:11px}
`;

function framesForSeconds(seconds) {
    const requested = Math.round(Number(seconds) * FPS);
    let frames = 17 * Math.max(0, Math.round((requested - 5) / 17)) + 5;
    if (frames < 22) frames = 22;
    const maxFrames = 17 * Math.floor((14400 - 5) / 17) + 5;
    return Math.min(frames, maxFrames);
}

function snapFrames(frames) {
    let value = 17 * Math.max(0, Math.round((Number(frames) - 5) / 17)) + 5;
    if (value < 22) value = 22;
    const maxFrames = 17 * Math.floor((14400 - 5) / 17) + 5;
    return Math.min(value, maxFrames);
}

function readShots(raw) {
    let data;
    try {
        data = JSON.parse(raw);
    } catch {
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
                frames: snapFrames(frames),
                continuity: Boolean(item.continuityFromPrev || item.continuity),
                imageFile: item.imageFile || (ref ? (ref.imageFile || ref.fileName) : "") || "",
            };
        }),
    };
}

function writeShots(segments) {
    return JSON.stringify({
        version: 1,
        segments: segments.map((segment, index) => {
            const item = {
                prompt: segment.prompt,
                frames: snapFrames(segment.frames),
                continuityFromPrev: Boolean(segment.continuity) && index > 0,
            };
            if (segment.imageFile.trim()) item.imageFile = segment.imageFile.trim();
            return item;
        }),
    }, null, 2);
}

function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    document.head.append(style);
}

function hideWidget(widget) {
    widget.hidden = true;
    if (!widget.options) widget.options = {};
    widget.options.hidden = true;
    widget.computeSize = () => [0, 0];
    widget.draw = () => {};
    if (widget.element) widget.element.style.display = "none";
}

function widgetByName(node, name) {
    return (node.widgets || []).find((widget) => widget.name === name);
}

function drawGroupHeader(ctx, width, y, height, label) {
    const margin = 10;
    const barH = Math.max(18, height - 6);
    ctx.save();
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(margin, y + 3, width - margin * 2, barH, 4);
    else ctx.rect(margin, y + 3, width - margin * 2, barH);
    ctx.fillStyle = "#2a2a2a";
    ctx.fill();
    ctx.strokeStyle = "#555";
    ctx.stroke();
    ctx.fillStyle = "#7a9cff";
    ctx.fillRect(margin, y + 3, 3, barH);
    ctx.fillStyle = "#d8dce8";
    ctx.font = "600 11px ui-sans-serif, system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(label, margin + 12, y + 3 + barH / 2);
    ctx.restore();
}

function makeGroup(name, label) {
    return {
        name,
        type: "BDGROUP",
        value: label,
        serialize: false,
        options: { serialize: false },
        computeSize: (width) => [width, 28],
        draw(ctx, _node, width, y, height) {
            drawGroupHeader(ctx, width, y, height, label);
        },
        mouse() { return false; },
    };
}

function orderWidgets(node) {
    const order = [
        makeGroup("td_group_model", "模型"), "checkpoint", "text_encoder", "video_vae", "audio_vae",
        makeGroup("td_group_canvas", "画布"), "width", "height",
        "tela_director_editor",
    ];
    const byName = new Map(node.widgets.map((widget) => [widget.name, widget]));
    const next = [];
    for (const item of order) {
        const widget = typeof item === "string" ? byName.get(item) : item;
        if (widget && !next.includes(widget)) next.push(widget);
    }
    for (const widget of node.widgets) {
        if (!next.includes(widget)) next.push(widget);
    }
    node.widgets = next;
}

function attachEditor(node) {
    if (node.__telaDirector) return;
    const source = widgetByName(node, "segments");
    const globalPrompt = widgetByName(node, "global_prompt");
    const referenceFiles = widgetByName(node, "reference_files");
    if (!source) return;
    node.__telaDirector = true;
    ensureStyle();

    const root = document.createElement("div");
    root.className = "td-wrap";
    const controls = document.createElement("div");
    controls.className = "td-controls";
    const shared = document.createElement("div");
    shared.className = "td-shared";
    const toolbar = document.createElement("div");
    toolbar.className = "td-toolbar";
    const meta = document.createElement("div");
    meta.className = "td-meta";
    const actions = document.createElement("div");
    actions.className = "td-actions";
    const add = document.createElement("button");
    add.type = "button";
    add.className = "td-btn";
    add.textContent = "添加片段";
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "td-btn danger";
    remove.textContent = "删除这段";
    actions.append(add, remove);
    toolbar.append(meta, actions);
    const viewport = document.createElement("div");
    viewport.className = "td-viewport";
    const canvas = document.createElement("canvas");
    viewport.append(canvas);
    const error = document.createElement("div");
    error.className = "td-error";
    const panel = document.createElement("div");
    panel.className = "td-panel";
    root.append(controls, shared, toolbar, viewport, error, panel);

    let shots = [];
    let selected = 0;
    let writing = false;
    let boxes = [];
    const ctx = canvas.getContext("2d");

    function commit() {
        writing = true;
        source.value = writeShots(shots);
        source.callback?.(source.value);
        writing = false;
        draw();
        const total = shots.reduce((sum, shot) => sum + shot.frames, 0);
        meta.textContent = `${shots.length} 段 · ${total} 帧 · ${(total / FPS).toFixed(2)} 秒`;
        remove.disabled = shots.length <= 1;
    }

    function field(label, element) {
        const box = document.createElement("label");
        box.className = "td-field";
        const title = document.createElement("span");
        title.textContent = label;
        box.append(title, element);
        return box;
    }

    function choiceList(widget) {
        const values = widget?.options?.values;
        return Array.isArray(values) ? values : [];
    }

    function bindChoice(widget, label) {
        const select = document.createElement("select");
        for (const value of choiceList(widget)) {
            const option = document.createElement("option");
            option.value = String(value);
            option.textContent = String(value);
            select.append(option);
        }
        select.value = String(widget.value ?? "");
        select.addEventListener("change", () => {
            const match = choiceList(widget).find((value) => String(value) === select.value);
            widget.value = match === undefined ? select.value : match;
            widget.callback?.(widget.value);
        });
        return field(label, select);
    }

    function bindNumber(widget, label, step) {
        const input = document.createElement("input");
        input.type = "number";
        input.step = step;
        if (widget.options?.min != null) input.min = widget.options.min;
        if (widget.options?.max != null) input.max = widget.options.max;
        input.value = widget.value ?? "";
        input.addEventListener("change", () => {
            widget.value = Number(input.value);
            widget.callback?.(widget.value);
        });
        return field(label, input);
    }

    function bindCheck(widget, label) {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.checked = Boolean(widget.value);
        input.addEventListener("change", () => {
            widget.value = input.checked;
            widget.callback?.(widget.value);
        });
        const box = document.createElement("label");
        box.className = "td-check";
        const title = document.createElement("span");
        title.textContent = label;
        box.append(input, title);
        return box;
    }

    function renderControls() {
        controls.replaceChildren();
        const spec = [
            ["sampler", "采样器", "choice"],
            ["steps", "步数", "1"],
            ["scheduler", "调度", "choice"],
            ["attention", "注意力", "choice"],
            ["video_shift", "画面 shift", "0.1"],
            ["audio_shift", "音频 shift", "0.1"],
            ["seed", "种子", "1"],
            ["denoise", "降噪", "0.01"],
            ["vram_budget", "显存", "choice"],
            ["continuity", "段间衔接", "choice"],
            ["continuity_frames", "衔接帧", "1"],
            ["custom_vram_budget", "自定义显存", "text"],
        ];
        for (const [name, label, kind] of spec) {
            const widget = widgetByName(node, name);
            if (!widget) continue;
            if (kind === "choice") controls.append(bindChoice(widget, label));
            else if (kind === "text") {
                const input = document.createElement("input");
                input.placeholder = "7230mb";
                input.value = widget.value || "";
                input.addEventListener("change", () => {
                    widget.value = input.value;
                    widget.callback?.(input.value);
                });
                controls.append(field(label, input));
            } else controls.append(bindNumber(widget, label, kind));
        }
        for (const [name, label] of [["force_single_pass", "强制单窗口"], ["clear_vram_between_segments", "段间清显存"]]) {
            const widget = widgetByName(node, name);
            if (widget) controls.append(bindCheck(widget, label));
        }
    }

    function renderShared() {
        shared.replaceChildren();
        if (!globalPrompt && !referenceFiles) return;
        if (globalPrompt) {
            const input = document.createElement("textarea");
            input.rows = 2;
            input.placeholder = "加在每一段提示词前面";
            input.value = globalPrompt.value || "";
            input.addEventListener("input", () => {
                globalPrompt.value = input.value;
                globalPrompt.callback?.(input.value);
            });
            shared.append(field("公共提示词", input));
        }
        if (referenceFiles) {
            const input = document.createElement("input");
            input.placeholder = "a.jpg, b.png";
            input.value = referenceFiles.value || "";
            input.addEventListener("change", () => {
                referenceFiles.value = input.value;
                referenceFiles.callback?.(input.value);
            });
            shared.append(field("共用参考图", input));
        }
    }

    function renderPanel() {
        panel.replaceChildren();
        const shot = shots[selected];
        if (!shot) return;
        const head = document.createElement("div");
        head.className = "td-head";
        const title = document.createElement("b");
        title.textContent = `片段 ${selected + 1}`;
        const detail = document.createElement("span");
        detail.className = "td-meta";
        const continuity = document.createElement("input");
        continuity.type = "checkbox";
        continuity.checked = selected > 0 && shot.continuity;
        continuity.disabled = selected === 0;
        continuity.addEventListener("change", () => {
            shot.continuity = continuity.checked;
            commit();
        });
        const continuityText = document.createElement("span");
        continuityText.textContent = "衔接上一段";
        const continuityLabel = document.createElement("label");
        continuityLabel.className = "td-continuity";
        continuityLabel.append(continuity, continuityText);
        head.append(title, detail, continuityLabel);

        const prompt = document.createElement("textarea");
        prompt.className = "td-prompt";
        prompt.placeholder = "这一段的提示词";
        prompt.value = shot.prompt;
        prompt.addEventListener("input", () => {
            shot.prompt = prompt.value;
            commit();
        });

        const seconds = document.createElement("input");
        seconds.type = "number";
        seconds.min = "0.9";
        seconds.max = "60";
        seconds.step = "0.1";
        seconds.value = (shot.frames / FPS).toFixed(3);
        seconds.addEventListener("change", () => {
            shot.frames = framesForSeconds(seconds.value);
            detail.textContent = `${(shot.frames / FPS).toFixed(2)} 秒 · ${shot.frames} 帧`;
            seconds.value = (shot.frames / FPS).toFixed(3);
            commit();
        });
        const image = document.createElement("input");
        image.placeholder = "input 目录中的文件名，可空";
        image.value = shot.imageFile;
        image.addEventListener("change", () => {
            shot.imageFile = image.value;
            commit();
        });
        const side = document.createElement("div");
        side.className = "td-side";
        side.append(field("时长（秒）", seconds), field("这段的参考图", image));
        const grid = document.createElement("div");
        grid.className = "td-grid";
        grid.append(prompt, side);
        detail.textContent = `${(shot.frames / FPS).toFixed(2)} 秒 · ${shot.frames} 帧`;
        panel.append(head, grid);
    }

    function draw() {
        const width = Math.max(320, viewport.clientWidth || node.size?.[0] - 24 || 640);
        const height = RULER_H + TRACK_H;
        const dpr = window.devicePixelRatio || 1;
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
        canvas.style.height = `${height}px`;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, width, height);
        ctx.fillStyle = "#252525";
        ctx.fillRect(0, 0, width, RULER_H);
        const total = Math.max(1, shots.reduce((sum, shot) => sum + shot.frames, 0));
        const seconds = total / FPS;
        ctx.fillStyle = "#8d8d8d";
        ctx.font = "10px ui-sans-serif, sans-serif";
        ctx.textBaseline = "alphabetic";
        const step = seconds > 40 ? 5 : seconds > 16 ? 2 : 1;
        for (let second = 0; second <= seconds + 0.001; second += step) {
            const x = (second / seconds) * width;
            ctx.fillRect(x, RULER_H - 7, 1, 7);
            if (x < width - 28) ctx.fillText(`${second.toFixed(0)}s`, x + 3, 11);
        }
        boxes = [];
        let cursor = 0;
        const gap = shots.length > 1 ? 3 : 0;
        shots.forEach((shot, index) => {
            const x = (cursor / total) * width + (index ? gap / 2 : 0);
            const w = Math.max(28, (shot.frames / total) * width - gap);
            const y = RULER_H + 8;
            const h = TRACK_H - 16;
            const active = index === selected;
            ctx.fillStyle = active ? "#1e3348" : "#2a2a2a";
            ctx.strokeStyle = active ? "#7a9cff" : "#3a3a3a";
            ctx.lineWidth = active ? 1.5 : 1;
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(x, y, w, h, 6);
            else ctx.rect(x, y, w, h);
            ctx.fill();
            ctx.stroke();
            if (shot.continuity && index > 0) {
                ctx.fillStyle = "#6ab0ff";
                ctx.fillRect(x, y, 3, h);
            }
            ctx.fillStyle = active ? "#f4f7ff" : "#c8c8c8";
            ctx.font = "600 11px ui-sans-serif, sans-serif";
            ctx.textBaseline = "middle";
            const label = w > 72 ? `${index + 1}  ${(shot.frames / FPS).toFixed(1)}s` : `${index + 1}`;
            ctx.fillText(label, x + 10, y + h / 2);
            boxes.push({ index, x, w, y, h });
            cursor += shot.frames;
        });
    }

    function select(index, { rebuild = true } = {}) {
        selected = Math.max(0, Math.min(shots.length - 1, index));
        if (shots[0]) shots[0].continuity = false;
        if (rebuild) renderPanel();
        commit();
    }

    function refresh() {
        if (writing) return;
        const parsed = readShots(source.value || "");
        shots = parsed.segments.length ? parsed.segments : [{
            prompt: "", frames: 124, continuity: false, imageFile: "",
        }];
        if (shots[0]) shots[0].continuity = false;
        selected = Math.min(selected, shots.length - 1);
        error.textContent = parsed.error || "";
        renderControls();
        renderShared();
        renderPanel();
        commit();
    }

    function syncDuration() {
        const shot = shots[selected];
        if (!shot) return;
        const detail = panel.querySelector(".td-head .td-meta");
        if (detail) detail.textContent = `${(shot.frames / FPS).toFixed(2)} 秒 · ${shot.frames} 帧`;
        const seconds = panel.querySelector('.td-side input[type="number"]');
        if (seconds && document.activeElement !== seconds) seconds.value = (shot.frames / FPS).toFixed(3);
    }

    let drag = null;
    canvas.addEventListener("pointerdown", (event) => {
        const rect = canvas.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        const hit = boxes.find((box) => x >= box.x && x <= box.x + box.w && y >= box.y && y <= box.y + box.h);
        if (!hit) return;
        if (hit.index === selected && x >= hit.x + hit.w - 10) {
            const total = Math.max(1, shots.reduce((sum, shot) => sum + shot.frames, 0));
            drag = {
                index: hit.index,
                startX: x,
                startFrames: shots[hit.index].frames,
                pxPerFrame: rect.width / total,
            };
            canvas.setPointerCapture(event.pointerId);
        } else if (hit.index !== selected) {
            select(hit.index);
        }
    });
    canvas.addEventListener("pointermove", (event) => {
        if (!drag) {
            const rect = canvas.getBoundingClientRect();
            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;
            const edge = boxes.find((box) => box.index === selected && x >= box.x + box.w - 10 && x <= box.x + box.w && y >= box.y && y <= box.y + box.h);
            canvas.style.cursor = edge ? "ew-resize" : "pointer";
            return;
        }
        const rect = canvas.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const frames = snapFrames(drag.startFrames + (x - drag.startX) / Math.max(drag.pxPerFrame, 0.01));
        if (shots[drag.index].frames !== frames) {
            shots[drag.index].frames = frames;
            syncDuration();
            commit();
        }
    });
    canvas.addEventListener("pointerup", () => {
        drag = null;
    });

    add.addEventListener("click", () => {
        shots.push({ prompt: "", frames: 124, continuity: shots.length > 0, imageFile: "" });
        select(shots.length - 1);
    });
    remove.addEventListener("click", () => {
        if (shots.length <= 1) return;
        shots.splice(selected, 1);
        if (shots[0]) shots[0].continuity = false;
        select(Math.min(selected, shots.length - 1));
    });

    const widget = node.addDOMWidget("tela_director_editor", "director", root, {
        getValue() { return ""; },
        setValue() {},
        hideOnZoom: false,
        getMinHeight: () => 460,
    });
    widget.serialize = false;
    hideWidget(source);
    if (globalPrompt) hideWidget(globalPrompt);
    if (referenceFiles) hideWidget(referenceFiles);
    for (const name of ["seed", "sampler", "steps", "scheduler", "denoise", "video_shift", "audio_shift", "attention", "vram_budget", "custom_vram_budget", "continuity", "continuity_frames", "force_single_pass", "clear_vram_between_segments"]) {
        const widget = widgetByName(node, name);
        if (widget) hideWidget(widget);
    }
    orderWidgets(node);
    if (!node.size || node.size[0] < 680) node.setSize([720, Math.max(node.size?.[1] || 0, 860)]);

    const previous = node.onConfigure;
    node.onConfigure = function onConfigure() {
        previous?.apply(this, arguments);
        refresh();
    };
    const previousResize = node.onResize;
    node.onResize = function onResize(size) {
        const result = previousResize?.apply(this, arguments);
        draw();
        return result;
    };
    requestAnimationFrame(() => refresh());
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
