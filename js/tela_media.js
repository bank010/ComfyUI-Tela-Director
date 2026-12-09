import { api } from "../../scripts/api.js";

export function viewUrl(imageFile) {
    const norm = String(imageFile || "").replace(/\\/g, "/");
    const parts = norm.split("/");
    const filename = parts.pop();
    const subfolder = parts.join("/");
    const params = new URLSearchParams({ filename, type: "input" });
    if (subfolder) params.set("subfolder", subfolder);
    return `/view?${params}`;
}

export function relPath(upload) {
    const name = upload?.name || upload?.filename || "";
    const sub = String(upload?.subfolder || "").replace(/\\/g, "/").replace(/\/$/, "");
    return sub ? `${sub}/${name}` : name;
}

export async function uploadImage(file) {
    const body = new FormData();
    body.append("image", file, file.name);
    body.append("overwrite", "true");
    const resp = await api.fetchApi("/upload/image", { method: "POST", body });
    if (!resp.ok) throw new Error(await resp.text() || `upload ${resp.status}`);
    return resp.json();
}

export function pickFile(accept, onPick) {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.onchange = () => {
        const file = input.files?.[0];
        if (file) onPick(file);
    };
    input.click();
}

export function bindRefSlot(el, ref, label, onUpload, onClear) {
    const file = ref?.imageFile || ref?.videoFile || ref?.audioFile || ref?.fileName || "";
    const isImage = /\.(png|jpe?g|webp|gif|bmp)$/i.test(file) || !ref?.videoFile && !ref?.audioFile;
    el.className = `td-ref-slot${file ? " has-file" : ""}`;
    el.innerHTML = "";
    el.title = file ? file : `点击上传 ${label}`;
    if (file && isImage) {
        const img = document.createElement("img");
        img.src = viewUrl(file);
        img.alt = label;
        el.append(img);
    } else if (file) {
        const cap = document.createElement("span");
        cap.className = "td-ref-name";
        cap.textContent = file.split("/").pop();
        el.append(cap);
    } else {
        el.textContent = label;
    }
    if (file) {
        const x = document.createElement("button");
        x.type = "button";
        x.className = "td-ref-x";
        x.textContent = "×";
        x.onclick = (e) => {
            e.stopPropagation();
            onClear();
        };
        el.append(x);
    }
    el.onclick = () => onUpload();
}