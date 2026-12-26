import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

import { editPreset, readPresets } from "./presets.js";
import { stickerLayers } from "./stickerLayers.js";
import { editHistory } from "./history.js";
import { treatments } from "./treatments.js";

const customName = "我的预设";
const id = "LoulanArtText";
const css = new URL("editor.css", import.meta.url).href;
const widget = (node, key) => node.widgets?.find(w => w.name === key);
const clamp = value => Math.max(-.5, Math.min(1.5, value));
const percent = value => (100 * value).toFixed(3) + "%";
let definitions;

function element(tag, parent, text, className) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}

function openEditor(node) {
  const specs = definitions;
  const values = {};
  for (const [key, [, props]] of Object.entries(specs)) {
    values[key] = widget(node, key)?.value ?? props.default;
  }
  values.custom_preset = widget(node, "custom_preset")?.value || "";
  values.effects_json = widget(node, "effects_json")?.value || "";
  const connected = key => node.inputs?.some(input => input.name === key && input.link != null);
  const options = key => Array.isArray(specs[key][0]) ? specs[key][0] : specs[key][1].options;
  const graph = node.graph;
  const dialog = element("dialog", document.body, "", "ll-art-editor");
  const header = element("header", dialog);
  element("strong", header, "楼兰  /  排版台");
  element("span", header, "LOULAN   TYPE   STUDIO");
  const addSticker = element("button", header, "＋ 贴纸", "ll-add-sticker");
  addSticker.title = "添加 PNG、SVG 或 Emoji 贴纸";
  const cancel = element("button", header, "取消");
  const save = element("button", header, "应用到节点", "primary");
  cancel.onclick = () => dialog.close();
  dialog.setAttribute("aria-label", "楼兰排版台");
  const content = element("div", dialog, "", "ll-body");
  const space = element("div", content, "", "ll-space");
  const stage = element("div", space, "", "ll-stage");
  const paper = element("div", stage, "", "ll-paper");
  const layer = element("img", paper);
  layer.draggable = false;
  layer.alt = "文字效果预览";
  const guide = element("i", paper, "", "ll-guide");
  const line = element("div", space, "", "ll-status");
  const status = element("output", line);
  const guides = element("button", line, "隐藏安全区");
  guides.onclick = () => {
    guide.hidden = !guide.hidden;
    guides.textContent = guide.hidden ? "显示安全区" : "隐藏安全区";
  };
  const tip = element("p", space, "点击底图定位文字，按住 Alt 可穿过贴纸拖动文字。支持粘贴 PNG、SVG 和 Emoji。");
  const libraryBar = element("div", space, "", "ll-preset-bar");
  const heading = element("span", libraryBar, "内置样式");
  const tabs = element("button", libraryBar, "我的预设");
  const author = element("button", libraryBar, "预设工坊  ＋");
  const note = element("p", space, "", "ll-note");
  const tiles = element("div", space, "", "ll-tiles");
  const sidebar = element("div", content, "", "ll-settings");
  const settings = element("div", sidebar);
  const sections = element("div", settings, "", "ll-text-tabs");
  const typeTab = element("button", sections, "文字排版");
  const effectsTab = element("button", sections, "变形与字效");
  const textPane = element("div", settings);
  const effectsPane = element("div", settings);
  const fxPrefs = {};
  let record;
  function switchPane(showEffects) {
    textPane.hidden = showEffects;
    effectsPane.hidden = !showEffects;
    typeTab.setAttribute("aria-pressed",String(!showEffects));
    effectsTab.setAttribute("aria-pressed",String(showEffects));
    sidebar.scrollTop = 0;
    if (!showEffects) return;
    effectsPane.replaceChildren();
    if (connected("effects_json") || !widget(node,"effects_json")) {
      element("p",effectsPane,connected("effects_json") ? "字效由上游节点提供。" : "请重启 ComfyUI 并刷新前端以启用字效。");
      return;
    }
    treatments(effectsPane,values.effects_json,(effect,input)=>{
      update("effects_json",Object.keys(effect).length ? JSON.stringify(effect) : "",input);
    },fxPrefs);
  }
  typeTab.onclick = () => switchPane(false);
  effectsTab.onclick = () => switchPane(true);
  switchPane(false);
  const controls = new Map();
  const changed = new Set();
  if (!options("font").includes(values.font) || values.font === "请选择字体") {
    values.font = options("font")[0];
    changed.add("font");
  }
  let layout, timer, sequence = 0, url, request, drag;
  let proofW = values.width, proofH = values.height;
  const inputIndex = node.inputs?.findIndex(slot => slot.name === "image");
  const upstream = connected("image") && node.getInputNode?.(inputIndex);
  const reference = upstream?.imgs?.[0];
  const notices = [];
  const parentOf = key => connected(key) && node.getInputNode?.(node.inputs.findIndex(input => input.name === key));
  const upstreamValues = source => Object.fromEntries(source.widgets.map(w => [w.name, w.value]));
  const styleNode = parentOf("custom");
  if (styleNode?.comfyClass === "LoulanArtStyle" && !styleNode.inputs?.some(input => input.link != null)) {
    values.designer = upstreamValues(styleNode);
    notices.push("正在预览外接样式，请在样式设计节点修改配色。");
  }
  let backgroundUrl;
  if (upstream?.comfyClass === "LoulanArtPaper" && !upstream.inputs?.some(input => input.link != null)) {
    values.backdrop = upstreamValues(upstream);
    values.use_foreground = parentOf("protect") === upstream;
    proofW = values.backdrop.width;
    proofH = values.backdrop.height;
    api.fetchApi("/loulan-art/proof", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({width:proofW, height:proofH, backdrop:values.backdrop, paper_only:true}),
    }).then(async res => {
      if (!res.ok) throw new Error();
      const blob = await res.blob();
      if (!dialog.open) return;
      const bg = new Image();
      bg.src = backgroundUrl = URL.createObjectURL(blob);
      bg.alt = "";
      paper.prepend(bg);
    }).catch(() => {note.textContent = "未取得山水底图，暂用空画布。";});
  } else if (reference?.naturalWidth && reference.naturalHeight) {
    proofW = Math.min(8192, Math.max(16, reference.naturalWidth));
    proofH = Math.min(8192, Math.max(16, reference.naturalHeight));
    const bg = reference.cloneNode();
    bg.className = "ll-reference";
    bg.alt = "";
    paper.prepend(bg);
    notices.push("底图仅供定位，智能选位和取色以运行结果为准。");
  } else if (connected("image")) {
    notices.push("未取得上游预览，暂用空画布。");
  }
  if (connected("custom") && !values.designer) notices.push("运行时外接样式将覆盖这里的预设。");
  if (connected("protect") && !values.use_foreground) notices.push("运行时才应用保护遮罩。");
  if (node.inputs?.some(input => input.link != null && specs[input.name])) notices.push("已连线的参数在运行时由上游提供。");
  note.textContent = notices.join(" ");
  const layers = stickerLayers({
    dialog, stage, paper, layer, sidebar, settings, addSticker, tip, proofW, proofH,
    source: widget(node, "stickers_json")?.value,
    locked: connected("stickers_json") || !widget(node, "stickers_json"),
    protectedImage: connected("protect"),
    hitTitle: event => !!layout && !!values.text && hitTitle(event,paper.getBoundingClientRect()),
    onChange: input => record?.(input),
  });
  function fit() {
    const scale = Math.min(stage.clientWidth / proofW, stage.clientHeight / proofH);
    paper.style.width = (proofW * scale) + "px";
    paper.style.height = (proofH * scale) + "px";
  }
  const resize = new ResizeObserver(fit);
  resize.observe(stage);

  function update(key, value, input) {
    if (values[key] === value) return;
    values[key] = value;
    changed.add(key);
    const el = controls.get(key);
    if (el && document.activeElement !== el) el.value = String(value);
    highlight();
    if (key === "position") {
      for (const k of ["left","right","top","bottom"]) controls.get(k).disabled = value === "自由定位" || connected(k);
    }
    schedule();
    record?.(input);
  }
  function field(key, label, kind, parent = textPane) {
    const wrap = element("label", parent);
    const spec = specs[key][1];
    element("span", wrap, label);
    const el = element(kind === "select" || kind === "textarea" ? kind : "input", wrap);
    if (kind === "select") {
      for (const value of options(key)) {
        if (key !== "font" || value !== "请选择字体") el.add(new Option(value, value));
      }
    } else if (kind === "number") {
      el.type = "number";
      el.min = spec.min;
      el.max = spec.max;
      el.step = spec.step ?? 1;
    } else if (kind === "checkbox") {
      el.type = kind;
      el.checked = values[key];
    } else if (kind === "color") el.type = kind;
    el.value = values[key];
    el.disabled = connected(key) || (key === 'style' && !!values.designer);
    el.oninput = () => {
      const value = kind === "number" ? el.valueAsNumber : kind === "checkbox" ? el.checked : el.value;
      if (!Number.isNaN(value)) update(key, value);
      if (key === "style") displayTiles(value === customName);
    };
    controls.set(key, el);
  }
  const pair = () => element("div", textPane, "", "ll-pair");
  field("text", "文案", "textarea");
  field("style", "文字样式", "select");
  field("font", "字体", "select");
  const a = pair();
  field("position", "画面位置", "select", a);
  field("size", "字号上限 · 0 自动", "number", a);
  const b = pair();
  field("direction", "书写方向", "select", b);
  field("align", "多行对齐", "select", b);
  const c = pair();
  field("tracking", "字距 / em", "number", c);
  field("leading", "行距 / em", "number", c);
  const d = pair();
  field("rotation", "旋转 / °", "number", d);
  field("opacity", "不透明度", "number", d);
  const e = pair();
  field("wrap", "自动换行", "checkbox", e);
  field("background", "空画布底色", "color", e);
  for (const [horizontal, vertical] of [["left","right"],["top","bottom"]]) {
    const row = pair();
    for (const fieldId of [horizontal, vertical]) field(fieldId, specs[fieldId][1].display_name, "number", row);
  }
  const axes = pair();
  field("x","文字中心 X","number",axes);
  field("y","文字中心 Y","number",axes);
  for (const k of ["x","y"]) {
    const el = controls.get(k);
    el.oninput = () => {
      if (Number.isFinite(el.valueAsNumber)) {
        update(k, el.valueAsNumber);
        update("position", "自由定位");
      }
    };
    el.disabled = connected("position") || connected(k);
  }
  for (const k of ["left","right","top","bottom"]) controls.get(k).disabled = values.position === "自由定位" || connected(k);
  const names = options("style").filter(name => !["随机预设","随图配色","智能反差",customName].includes(name) && !/\.svg$/i.test(name));
  let mine = false;
  function selected() {
    if (values.style !== customName) return null;
    try { return JSON.parse(values.custom_preset); } catch { return null; }
  }
  function highlight() {
    const active = mine ? selected()?.name : values.style;
    for (const tile of tiles.children) tile.setAttribute("aria-pressed", String(tile.title === active));
  }
  function usePreset(item) {
    update("custom_preset", JSON.stringify(item));
    update("style", customName);
    displayTiles(true);
  }
  function displayTiles(custom) {
    mine = custom;
    const items = custom ? readPresets() : names.map(name => ({name}));
    const current = selected();
    if (custom && current?.style?.fill && !items.some(item => item.name === current.name)) items.unshift(current);
    heading.textContent = custom ? "我的预设 · " + items.length : "内置样式";
    tabs.textContent = custom ? "返回内置" : "我的预设";
    tiles.replaceChildren();
    if (!items.length) element("p", tiles, "点击「预设工坊」新建样式或导入 JSON。");
    for (const [i, item] of items.entries()) {
      const tile = element("button", tiles);
      tile.title = String(item.name);
      tile.disabled = connected("style") || connected("custom") || (mine && connected("custom_preset"));
      tile.onclick = () => custom ? usePreset(item) : update("style", item.name);
      const swatch = element("div", tile);
      if (custom) {
        const colors = Array.isArray(item.style.fill) ? item.style.fill.filter(c => /^#[0-9a-f]{6,8}$/i.test(c)) : [];
        swatch.style.background = colors.length > 1 ? "linear-gradient(120deg,"+colors.join(",")+")" : colors[0] || "#222";
      } else swatch.style.backgroundPosition = percent(i%4 / 3) + " " + percent(Math.floor(i/4) / 3);
      element("span", tile, item.name);
    }
    highlight();
  }
  tabs.onclick = () => displayTiles(!mine);
  author.disabled = connected("style") || connected("custom") || connected("custom_preset");
  author.onclick = async () => {
    try {
      const response = await api.fetchApi("/loulan-art/styles");
      if (!response.ok) throw new Error("无法加载内置预设，请重启 ComfyUI 后重试。");
      const presets = await response.json();
      const base = Object.hasOwn(presets,values.style) ? values.style : names[0];
      const current = selected();
      await editPreset({presets, initial: current?.style?.fill ? current : {name:base, style:presets[base]},
        onApply: usePreset,
        onPreview: async (item, signal) => {
          const res = await api.fetchApi("/loulan-art/proof", {
            method:"POST", headers:{"Content-Type":"application/json"},signal,
            body:JSON.stringify({font:values.font,text:values.text||"Aa",mode:values.mode,style:customName,
              custom_preset:JSON.stringify(item), width:800,height:340,wrap:false})
          });
          if (!res.ok) throw Error((await res.text()).slice(0,200));
          return res.blob();
        }
      });
      displayTiles(mine);
    } catch (error) {status.textContent=error.message;}
  };
  displayTiles(values.style===customName);

  record = editHistory(dialog, addSticker, () => ({
    values:{...values}, changed:[...changed], stickers:layers.snapshot(), mine,
    fx:!effectsPane.hidden, tab:fxPrefs.tab,
  }), state => {
    const scroll = sidebar.scrollTop;
    const editingEffect = !effectsPane.hidden && values.effects_json !== state.values.effects_json;
    Object.assign(values,state.values);
    changed.clear();
    state.changed.forEach(key => changed.add(key));
    for (const [key,el] of controls) {
      if (el.type === "checkbox") el.checked = values[key];
      else el.value = values[key];
    }
    for (const key of ["left","right","top","bottom"]) {
      controls.get(key).disabled = values.position === "自由定位" || connected(key);
    }
    displayTiles(state.mine);
    if (!editingEffect) fxPrefs.tab = state.tab;
    switchPane(editingEffect || state.fx);
    layers.restore(state.stickers);
    sidebar.scrollTop = scroll;
    schedule(0);
  }, () => !!drag || !!paper.querySelector(":active"));

  function schedule(delay = 160) {
    clearTimeout(timer);
    const seq = ++sequence;
    request?.abort();
    status.textContent = "正在试排…";
    paper.style.background = values.background;
    timer = setTimeout(async () => {
      const controller = new AbortController();
      request = controller;
      try {
        // Keep the whole movable layer available while dragging back from beyond the trim.
        const floating = values.position === "自由定位" && !values.use_foreground && values.style !== "智能反差";
        const coords = floating ? {x:.5, y:.5} : {};
        const res = await api.fetchApi("/loulan-art/proof", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...values, ...coords, width: proofW, height: proofH }), signal: controller.signal,
        });
        if (!res.ok) throw new Error((await res.text()).slice(0, 160));
        const data = JSON.parse(res.headers.get("X-Loulan-Layout"));
        const blob = await res.blob();
        if (seq !== sequence || !dialog.open) return;
        layout = data;
        const [l,t,r,b] = data.bounds;
        guide.style.display = values.position === "自由定位" ? "none" : "";
        guides.disabled = values.position === "自由定位";
        Object.assign(guide.style, {
          left: percent(l/data.width), top: percent(t/data.height),
          width: percent((r-l)/data.width), height: percent((b-t)/data.height),
        });
        if (url) URL.revokeObjectURL(url);
        layer.src = url = URL.createObjectURL(blob);
        const [bx,by,bw,bh] = data.box;
        layout.cx = (bx+bw/2)/data.width;
        layout.cy = (by+bh/2)/data.height;
        if (floating) translate(values.x,values.y);
        else layer.style.transform = "";
        status.textContent = proofW + " × " + proofH + "    /    首张试排  ·  约 " + data.size + " px";
      } catch (error) {
        if (seq === sequence && error.name !== "AbortError") status.textContent = error.message;
      }
    }, delay);
  }
  function translate(x,y) {
    const [l,t,w,h] = layout.box;
    layer.style.transform = "translate(" + percent(x-(l+w/2)/layout.width) + "," + percent(y-(t+h/2)/layout.height) + ")";
    layout.cx = x;
    layout.cy = y;
  }
  function move(event) {
    if (!drag || drag.id !== event.pointerId) return;
    const { rect, offsetX, offsetY } = drag;
    const x = clamp((event.clientX-rect.left)/rect.width - offsetX);
    const y = clamp((event.clientY-rect.top)/rect.height - offsetY);
    translate(x,y);
    controls.get("x").value = x.toFixed(3);
    controls.get("y").value = y.toFixed(3);
    drag.next = [x,y];
  }
  function hitTitle(event,rect) {
    const {cx,cy,box:[,,w,h]} = layout;
    const dx = (event.clientX-rect.left)/rect.width - cx;
    const dy = (event.clientY-rect.top)/rect.height - cy;
    return Math.abs(dx)*layout.width <= w/2 && Math.abs(dy)*layout.height <= h/2;
  }
  paper.onpointerdown = event => {
    if (event.button === 0 && layers.deselect() && !event.altKey) return;
    if (!layout || drag || event.button !== 0 || ["x","y","position"].some(connected)) return;
    event.preventDefault();
    clearTimeout(timer);
    sequence++;
    request?.abort();
    const rect = paper.getBoundingClientRect();
    const {cx, cy} = layout;
    const dx = (event.clientX-rect.left)/rect.width - cx;
    const dy = (event.clientY-rect.top)/rect.height - cy;
    const onText = hitTitle(event,rect);
    drag = {id:event.pointerId,rect,offsetX:onText?dx:0,offsetY:onText?dy:0};
    paper.setPointerCapture(event.pointerId);
    guide.style.display = "none";
    move(event);
  };
  paper.onpointermove = move;
  paper.onlostpointercapture = () => {
    if (drag?.next) {
      update("position", "自由定位");
      update("x", Number(drag.next[0].toFixed(3)));
      update("y", Number(drag.next[1].toFixed(3)));
      schedule(0);
    }
    drag = null;
  };
  save.onclick = () => {
    if (node.graph !== graph) return dialog.close();
    const stickers = layers.serialize();
    if (stickers === null) return;
    for (const [key, el] of controls) {
      if (el.type === "number" && (!Number.isFinite(el.valueAsNumber) || el.validity.rangeUnderflow || el.validity.rangeOverflow)) {
        layers.deselect();
        switchPane(false);
        el.focus();
        return el.reportValidity();
      }
    }
    graph?.beforeChange?.();
    try {
      if (stickers !== undefined) changed.add("stickers_json");
      for (const key of changed) {
        const item = widget(node, key);
        if (!item || connected(key)) continue;
        const value = key === "stickers_json" ? stickers : values[key];
        item.value = value;
        if (!item.component) item.callback?.call(item, value, app.canvas, node);
      }
    } finally {
      graph?.afterChange?.();
      graph?.change?.();
      node.setDirtyCanvas?.(true, true);
      dialog.close();
    }
  };
  dialog.addEventListener("keydown", event => event.stopPropagation());
  dialog.onclose = () => {
    clearTimeout(timer);
    request?.abort();
    resize.disconnect();
    if (url) URL.revokeObjectURL(url);
    if (backgroundUrl) URL.revokeObjectURL(backgroundUrl);
    dialog.remove();
  };
  dialog.showModal();
  schedule(0);
}

app.registerExtension({
  name: "loulan.artistic.words",
  beforeRegisterNodeDef(_type, data) {
    if (data.name === id) definitions = data.input.required;
  },
  loadedGraphNode(node) {
    if (!definitions || ![id, "LoulanArtGallery", "LoulanArtSVG", "LoulanArtCover"].includes(node.comfyClass ?? node.type)) return;
    const font = widget(node,"font");
    if (font && ["请选择字体","自动","行楷优先","宋体优先"].includes(font.value)) {
      font.value = definitions.font[1].default;
    }
  },
  nodeCreated(node) {
    if ((node.comfyClass ?? node.type) !== id || !definitions) return;
    if (!document.querySelector("link[data-loulan-art]")) {
      const style = element("link", document.head);
      style.dataset.loulanArt = "";
      style.rel = "stylesheet";
      style.href = css;
    }
    const button = node.addWidget("button", "打开排版台", null, () => openEditor(node), { serialize: false });
    button.serialize = false;
  },
});
