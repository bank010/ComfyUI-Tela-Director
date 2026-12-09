import { app } from "../../scripts/app.js";
import { bindRefSlot, pickFile, relPath, uploadImage } from "./tela_media.js";

const NODE_TYPES = new Set(["MieTelaDirector", "MieTelaDirectorReferenceToVideo"]);
const STYLE_ID = "tela-director-standalone-style";
const FPS = 24;

const ASPECTS = [
    ["9:16 (竖屏)", 9, 16],
    ["16:9 (宽屏)", 16, 9],
    ["1:1 (方形)", 1, 1],
];

const REMOVED_INPUTS = new Set([
    ...Array.from({ length: 9 }, (_, i) => `picture_${i + 1}`),
    "reference_video",
    "reference_audio",
]);

const HIDDEN_WIDGETS = new Set([
    "timeline_data", "segments", "global_prompt", "task_type",
    "width", "height", "ref_max_size", "total_frames", "frame_rate",
]);

const STYLE = `
.td-wrap{box-sizing:border-box;width:100%;min-height:680px;display:flex;flex-direction:column;gap:8px;padding:2px;color:#e8e8e8;font:11px/1.4 system-ui,sans-serif}
.td-panel{background:#1a1a1a;border:1px solid #2c2c2c;border-radius:10px;padding:10px;display:flex;flex-direction:column;gap:8px}
.td-panel>b{font-size:12px;color:#f0f0f0}
.td-grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.td-grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.td-field{display:flex;flex-direction:column;gap:3px}
.td-field span{color:#8d93a3;font-size:10px}
.td-wrap input,.td-wrap textarea,.td-wrap select{width:100%;box-sizing:border-box;background:#121212;color:#f2f2f2;border:1px solid #333;border-radius:6px;padding:6px 8px;font:12px/1.4 system-ui,sans-serif}
.td-wrap textarea{resize:vertical;min-height:120px}
.td-prompt{min-height:200px}
.td-toolbar{display:flex;justify-content:space-between;align-items:center;gap:8px}
.td-meta{color:#9aa0ae;font-size:11px}
.td-btn{height:28px;padding:0 12px;border-radius:4px;border:1px solid #3a3a3a;background:#222;color:#eee;cursor:pointer}
.td-btn.danger:hover{background:#4a1515;border-color:#c44}
.td-viewport{background:#151515;border:1px solid #2a2a2a;border-radius:8px;overflow:hidden}
.td-viewport canvas{display:block;width:100%;height:74px;cursor:pointer}
.td-check{display:inline-flex;align-items:center;gap:6px;font-size:11px}
.td-ref-slot{position:relative;aspect-ratio:1;background:#0f0f0f;border:1px dashed #444;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:10px;color:#888;cursor:pointer;overflow:hidden;text-align:center;padding:4px}
.td-ref-slot.has-file{border-style:solid;border-color:#555}
.td-ref-slot img{width:100%;height:100%;object-fit:cover;display:block}
.td-ref-x{position:absolute;top:2px;right:2px;width:20px;height:20px;border:0;border-radius:4px;background:#400c;color:#fff;cursor:pointer;line-height:1}
.td-ref-name{font-size:9px;padding:4px;word-break:break-all}
.td-note{color:#7a8290;font-size:10px}
`;

function snapDim(v) {
    const n = Math.max(32, Math.round(Number(v) || 32));
    return Math.round(n / 32) * 32;
}

function snapFrames(frames) {
    let f = 17 * Math.max(0, Math.round((Number(frames) - 5) / 17)) + 5;
    return Math.max(22, Math.min(f, 17 * Math.floor((14400 - 5) / 17) + 5));
}

function durationToFrames(sec) {
    return snapFrames(Math.round(Number(sec) * FPS));
}

function resolutionFromAspect(label, mp) {
    const row = ASPECTS.find(([l]) => l === label) || ASPECTS[0];
    const [, w, h] = row;
    const pixels = Math.max(0.1, Number(mp) || 0.4) * 1024 * 1024;
    const scale = Math.sqrt(pixels / (w * h));
    return { width: snapDim(w * scale), height: snapDim(h * scale), aspect: row[0] };
}

function newSegment() {
    return {
        id: `seg_${Date.now().toString(36)}`,
        start: 0,
        length: 124,
        frameCount: 124,
        durationSec: 5.167,
        prompt: "",
        negativePrompt: "",
        refs: [],
        refAudios: [],
        refVideos: [],
        continuityFromPrev: false,
    };
}

function emptyTimeline() {
    const seg = newSegment();
    return {
        version: 5,
        editMode: "segment",
        timelineMode: "prompt_batch",
        frameRate: FPS,
        totalFrames: seg.frameCount,
        width: 480,
        height: 864,
        refMaxSize: 864,
        output: {
            aspectRatio: "9:16 (竖屏)",
            megapixels: 0.4,
            width: 480,
            height: 864,
            longEdge: 864,
            continuityEnabled: false,
            continuityOverlapFrames: 22,
        },
        global: { commonEnabled: false, prompt: "", refs: [], refAudios: [], refVideos: [] },
        segments: [seg],
        batchWorkspaces: {
            r2v: {
                segments: [seg],
                globalCommon: { commonEnabled: false, prompt: "", refs: [], refAudios: [], refVideos: [] },
            },
        },
    };
}

function parseTimeline(raw) {
    if (!raw?.trim()) return emptyTimeline();
    try {
        const data = JSON.parse(raw);
        if (Array.isArray(data)) return { ...emptyTimeline(), segments: data.length ? data : [newSegment()] };
        if (!data.segments?.length) data.segments = [newSegment()];
        data.batchWorkspaces ||= { r2v: { segments: [], globalCommon: {} } };
        data.batchWorkspaces.r2v.segments = data.segments;
        return data;
    } catch {
        return emptyTimeline();
    }
}

function syncTotals(data) {
    const fps = Number(data.frameRate) || FPS;
    let cursor = 0;
    for (const seg of data.segments) {
        const frames = snapFrames(seg.frameCount || seg.length || durationToFrames(seg.durationSec || 5));
        seg.frameCount = frames;
        seg.length = frames;
        seg.start = cursor;
        seg.durationSec = Number((frames / fps).toFixed(3));
        cursor += frames;
    }
    data.totalFrames = cursor;
    data.batchWorkspaces.r2v.segments = data.segments;
    return data;
}

function hideWidget(w) {
    w.hidden = true;
    w.options = w.options || {};
    w.options.hidden = true;
    w.computeSize = () => [0, -4];
    if (w.element) w.element.style.display = "none";
}

function widgetByName(node, name) {
    return (node.widgets || []).find((w) => w.name === name);
}

function ensureRefList(arr, limit, fileKey) {
    const list = arr || [];
    while (list.length < limit) {
        list.push({ [fileKey]: "", fileName: "", index: list.length });
    }
    return list;
}

function stripLegacyInputs(node) {
    for (let i = (node.inputs || []).length - 1; i >= 0; i--) {
        if (REMOVED_INPUTS.has(node.inputs[i]?.name)) node.removeInput(i);
    }
}

function attachStandaloneEditor(node) {
    if (node.__telaStandaloneUi) return;
    const timelineWidget = widgetByName(node, "timeline_data") || widgetByName(node, "segments");
    if (!timelineWidget) return;
    node.__telaStandaloneUi = true;
    stripLegacyInputs(node);

    if (!document.getElementById(STYLE_ID)) {
        const style = document.createElement("style");
        style.id = STYLE_ID;
        style.textContent = STYLE;
        document.head.append(style);
    }

    const root = document.createElement("div");
    root.className = "td-wrap";

    const outPanel = document.createElement("div");
    outPanel.className = "td-panel";
    outPanel.innerHTML = "<b>输出 / 分辨率</b><p class='td-note'>内置导演台（无需 MiniMax 补丁）。采样参数用节点原生控件：种子、降噪、步数等。</p>";
    const aspect = document.createElement("select");
    for (const [label] of ASPECTS) {
        const o = document.createElement("option");
        o.value = label;
        o.textContent = label;
        aspect.append(o);
    }
    const megapixels = document.createElement("input");
    megapixels.type = "number";
    megapixels.step = "0.1";
    megapixels.value = "0.4";
    const widthInput = document.createElement("input");
    widthInput.type = "number";
    widthInput.step = "32";
    const heightInput = document.createElement("input");
    heightInput.type = "number";
    heightInput.step = "32";
    const refMax = document.createElement("input");
    refMax.type = "number";
    refMax.step = "32";
    const outGrid = document.createElement("div");
    outGrid.className = "td-grid4";
    const field = (label, el) => {
        const box = document.createElement("label");
        box.className = "td-field";
        const span = document.createElement("span");
        span.textContent = label;
        box.append(span, el);
        return box;
    };
    outGrid.append(
        field("画幅", aspect),
        field("百万像素", megapixels),
        field("宽", widthInput),
        field("高", heightInput),
        field("参考图长边", refMax),
    );
    outPanel.append(outGrid);

    const commonPanel = document.createElement("div");
    commonPanel.className = "td-panel";
    const commonEnable = document.createElement("input");
    commonEnable.type = "checkbox";
    const commonHead = document.createElement("label");
    commonHead.className = "td-check";
    commonHead.append(commonEnable, document.createTextNode(" 公共参数（与每组提示词拼接）"));
    const commonPrompt = document.createElement("textarea");
    commonPrompt.rows = 4;
    commonPrompt.placeholder = "subject_definitions / SET 等，可选";
    const commonRefs = document.createElement("div");
    commonRefs.className = "td-grid3";
    commonPanel.append(document.createElement("b"), commonHead, field("公共提示词", commonPrompt), commonRefs);
    commonPanel.querySelector("b").textContent = "公共参考图（点击上传）";

    const toolbar = document.createElement("div");
    toolbar.className = "td-toolbar";
    const meta = document.createElement("div");
    meta.className = "td-meta";
    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "td-btn";
    addBtn.textContent = "添加素材组";
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "td-btn danger";
    delBtn.textContent = "删除当前组";
    const actions = document.createElement("div");
    actions.append(addBtn, delBtn);
    toolbar.append(meta, actions);

    const viewport = document.createElement("div");
    viewport.className = "td-viewport";
    const canvas = document.createElement("canvas");
    viewport.append(canvas);

    const groupPanel = document.createElement("div");
    groupPanel.className = "td-panel";
    const groupTitle = document.createElement("b");
    groupTitle.textContent = "素材组";
    const duration = document.createElement("input");
    duration.type = "number";
    duration.step = "0.1";
    duration.min = "0.9";
    const prompt = document.createElement("textarea");
    prompt.className = "td-prompt";
    const negative = document.createElement("textarea");
    negative.rows = 2;
    negative.placeholder = "负向提示词（可选）";
    const segContinuity = document.createElement("input");
    segContinuity.type = "checkbox";
    const imgGrid = document.createElement("div");
    imgGrid.className = "td-grid3";
    const vidGrid = document.createElement("div");
    vidGrid.className = "td-grid3";
    const audGrid = document.createElement("div");
    audGrid.className = "td-grid3";
    groupPanel.append(
        groupTitle,
        field("时长（秒，自动对齐 17×n+5 帧）", duration),
        field("参考图 Picture 1–9（点击格子本地上传）", imgGrid),
        field("参考视频（文件名入 input；可先传到 Comfy input 再点格子上传图片式选文件）", vidGrid),
        field("参考音频", audGrid),
        field("提示词（六段式可直接贴这里）", prompt),
        field("负向", negative),
        (() => {
            const row = document.createElement("label");
            row.className = "td-check";
            row.append(segContinuity, document.createTextNode(" 衔接上一组"));
            return row;
        })(),
    );

    root.append(outPanel, commonPanel, toolbar, viewport, groupPanel);

    let data = emptyTimeline();
    let selected = 0;
    let writing = false;
    let boxes = [];
    const ctx = canvas.getContext("2d");

    function globalCommon() {
        data.batchWorkspaces.r2v.globalCommon ||= { commonEnabled: false, prompt: "", refs: [], refAudios: [], refVideos: [] };
        return data.batchWorkspaces.r2v.globalCommon;
    }

    function syncWidgets() {
        for (const name of ["width", "height", "ref_max_size", "total_frames", "frame_rate"]) {
            const w = widgetByName(node, name);
            if (!w) continue;
            const map = {
                width: data.output.width ?? data.width,
                height: data.output.height ?? data.height,
                ref_max_size: data.refMaxSize ?? data.output.longEdge,
                total_frames: data.totalFrames,
                frame_rate: data.frameRate ?? FPS,
            };
            w.value = map[name];
            w.callback?.(w.value);
        }
    }

    function commit() {
        writing = true;
        data = syncTotals(data);
        data.width = data.output.width;
        data.height = data.output.height;
        data.refMaxSize = data.output.longEdge;
        timelineWidget.value = JSON.stringify(data, null, 2);
        timelineWidget.callback?.(timelineWidget.value);
        syncWidgets();
        writing = false;
        draw();
        renderAll();
        meta.textContent = `${data.segments.length} 组 · ${data.totalFrames} 帧 · ${(data.totalFrames / (data.frameRate || FPS)).toFixed(2)} 秒`;
    }

    async function uploadToSlot(ref, fileKey, file) {
        if (file.type.startsWith("image/")) {
            const up = await uploadImage(file);
            const path = relPath(up);
            ref[fileKey] = path;
            ref.fileName = path;
            return;
        }
        const body = new FormData();
        body.append("image", file, file.name);
        body.append("overwrite", "true");
        try {
            const up = await uploadImage(file);
            ref[fileKey] = relPath(up);
            ref.fileName = ref[fileKey];
        } catch (err) {
            alert("请先把视频/音频放到 ComfyUI input 目录，或使用图片上传。\n" + err.message);
        }
    }

    function renderCommonRefs() {
        commonRefs.replaceChildren();
        const gc = globalCommon();
        gc.refs = ensureRefList(gc.refs, 3, "imageFile");
        gc.refs.forEach((ref, i) => {
            const slot = document.createElement("div");
            bindRefSlot(slot, ref, `公共图 ${i + 1}`, () => {
                pickFile("image/*", async (file) => {
                    try {
                        await uploadToSlot(ref, "imageFile", file);
                        commit();
                    } catch (e) {
                        alert(e.message);
                    }
                });
            }, () => {
                ref.imageFile = "";
                ref.fileName = "";
                commit();
            });
            commonRefs.append(slot);
        });
    }

    function renderSegmentMedia() {
        const seg = data.segments[selected];
        if (!seg) return;
        groupTitle.textContent = `素材组 ${selected + 1} · ${seg.frameCount} 帧`;
        duration.value = seg.durationSec;
        prompt.value = seg.prompt || "";
        negative.value = seg.negativePrompt || "";
        segContinuity.checked = !!seg.continuityFromPrev;
        segContinuity.disabled = selected === 0;

        imgGrid.replaceChildren();
        seg.refs = ensureRefList(seg.refs, 9, "imageFile");
        seg.refs.forEach((ref, i) => {
            ref.index = i;
            const slot = document.createElement("div");
            bindRefSlot(slot, ref, `图 ${i + 1}`, () => {
                pickFile("image/*", async (file) => {
                    try {
                        await uploadToSlot(ref, "imageFile", file);
                        commit();
                    } catch (e) {
                        alert(e.message);
                    }
                });
            }, () => {
                ref.imageFile = "";
                ref.fileName = "";
                commit();
            });
            imgGrid.append(slot);
        });

        const renderMedia = (grid, list, key, label, accept) => {
            grid.replaceChildren();
            seg[list] = ensureRefList(seg[list], 3, key);
            seg[list].forEach((ref, i) => {
                const slot = document.createElement("div");
                bindRefSlot(slot, ref, `${label} ${i + 1}`, () => {
                    pickFile(accept, async (file) => {
                        try {
                            await uploadToSlot(ref, key, file);
                            commit();
                        } catch (e) {
                            alert(e.message);
                        }
                    });
                }, () => {
                    ref[key] = "";
                    ref.fileName = "";
                    commit();
                });
                grid.append(slot);
            });
        };
        renderMedia(vidGrid, "refVideos", "videoFile", "视频", "video/*,.mp4,.mov,.webm");
        renderMedia(audGrid, "refAudios", "audioFile", "音频", "audio/*,.wav,.mp3");
        delBtn.disabled = data.segments.length <= 1;
    }

    function renderAll() {
        renderCommonRefs();
        renderSegmentMedia();
    }

    function draw() {
        const width = Math.max(320, viewport.clientWidth || 640);
        const height = 74;
        const dpr = window.devicePixelRatio || 1;
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, width, height);
        const total = Math.max(1, data.totalFrames);
        const fps = data.frameRate || FPS;
        boxes = [];
        let cursor = 0;
        data.segments.forEach((seg, index) => {
            const frames = seg.frameCount || 124;
            const x = (cursor / total) * width;
            const w = Math.max(40, (frames / total) * width - 2);
            const active = index === selected;
            ctx.fillStyle = active ? "#1e3348" : "#2a2a2a";
            ctx.fillRect(x, 22, w, 44);
            ctx.fillStyle = "#ddd";
            ctx.font = "11px sans-serif";
            ctx.fillText(`${index + 1} · ${seg.durationSec}s`, x + 6, 48);
            boxes.push({ index, x, w, y: 22, h: 44 });
            cursor += frames;
        });
    }

    function select(index) {
        selected = Math.max(0, Math.min(data.segments.length - 1, index));
        renderSegmentMedia();
        draw();
    }

    function loadFromWidget() {
        if (writing) return;
        data = parseTimeline(timelineWidget.value);
        selected = Math.min(selected, data.segments.length - 1);
        aspect.value = data.output.aspectRatio || ASPECTS[0][0];
        megapixels.value = data.output.megapixels ?? 0.4;
        widthInput.value = data.output.width ?? data.width;
        heightInput.value = data.output.height ?? data.height;
        refMax.value = data.output.longEdge ?? 864;
        const gc = globalCommon();
        commonEnable.checked = !!(data.global.commonEnabled || gc.commonEnabled);
        commonPrompt.value = gc.prompt || data.global.prompt || "";
        commit();
    }

    aspect.addEventListener("change", () => {
        const res = resolutionFromAspect(aspect.value, megapixels.value);
        data.output.aspectRatio = res.aspect;
        data.output.width = res.width;
        data.output.height = res.height;
        widthInput.value = res.width;
        heightInput.value = res.height;
        commit();
    });
    megapixels.addEventListener("change", () => {
        data.output.megapixels = Number(megapixels.value);
        const res = resolutionFromAspect(aspect.value, megapixels.value);
        data.output.width = res.width;
        data.output.height = res.height;
        widthInput.value = res.width;
        heightInput.value = res.height;
        commit();
    });
    for (const [el, key] of [[widthInput, "width"], [heightInput, "height"], [refMax, "longEdge"]]) {
        el.addEventListener("change", () => {
            const v = snapDim(el.value);
            el.value = v;
            if (key === "longEdge") {
                data.output.longEdge = v;
                data.refMaxSize = v;
            } else {
                data.output[key] = v;
                data[key] = v;
            }
            commit();
        });
    }
    commonEnable.addEventListener("change", () => {
        data.global.commonEnabled = commonEnable.checked;
        globalCommon().commonEnabled = commonEnable.checked;
        commit();
    });
    commonPrompt.addEventListener("input", () => {
        globalCommon().prompt = commonPrompt.value;
        data.global.prompt = commonPrompt.value;
        commit();
    });
    duration.addEventListener("change", () => {
        const seg = data.segments[selected];
        seg.durationSec = Number(duration.value) || 5;
        seg.frameCount = durationToFrames(seg.durationSec);
        commit();
    });
    prompt.addEventListener("input", () => {
        data.segments[selected].prompt = prompt.value;
        commit();
    });
    negative.addEventListener("input", () => {
        data.segments[selected].negativePrompt = negative.value;
        commit();
    });
    segContinuity.addEventListener("change", () => {
        data.segments[selected].continuityFromPrev = segContinuity.checked;
        commit();
    });
    addBtn.addEventListener("click", () => {
        data.segments.push(newSegment());
        select(data.segments.length - 1);
        commit();
    });
    delBtn.addEventListener("click", () => {
        if (data.segments.length <= 1) return;
        data.segments.splice(selected, 1);
        if (data.segments[0]) data.segments[0].continuityFromPrev = false;
        select(Math.min(selected, data.segments.length - 1));
        commit();
    });
    canvas.addEventListener("click", (ev) => {
        const rect = canvas.getBoundingClientRect();
        const x = ev.clientX - rect.left;
        const y = ev.clientY - rect.top;
        const hit = boxes.find((b) => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
        if (hit) select(hit.index);
    });

    node.addDOMWidget("tela_director_ui", "director", root, {
        getValue: () => "",
        setValue: () => {},
        getMinHeight: () => 720,
        hideOnZoom: false,
    }).serialize = false;

    for (const w of node.widgets || []) {
        if (HIDDEN_WIDGETS.has(w.name)) hideWidget(w);
    }
    if (!node.size || node.size[0] < 720) node.setSize([760, 940]);

    const prevConfigure = node.onConfigure;
    node.onConfigure = function onConfigure() {
        prevConfigure?.apply(this, arguments);
        loadFromWidget();
    };
    node.onResize = () => {
        draw();
    };
    loadFromWidget();
}

app.registerExtension({
    name: "Mie.TelaDirector.Standalone",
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
            attachStandaloneEditor(this);
            return result;
        };
    },
    async loadedGraphNode(node) {
        if (!NODE_TYPES.has(node.comfyClass || node.type)) return;
        stripLegacyInputs(node);
        if (!node.__telaStandaloneUi) attachStandaloneEditor(node);
    },
});