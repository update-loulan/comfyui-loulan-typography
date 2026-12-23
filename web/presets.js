const storageKey = "loulan.art.presets.v1";
const css = new URL("presets.css", import.meta.url).href;
const plain = {
  fill: ["#FFFFFF"], stops: [], angle: 90,
  stroke: ["#000000"], stroke_stops: [], stroke_width: 0,
  depth: 0, side: "#000000",
  shadow: "#00000099", shadow_x: 0, shadow_y: 0, shadow_blur: 0,
  inner: "#00000099", inner_x: 0, inner_y: 0, inner_blur: 0,
  glow: "#FFFFFF", glow_blur: 0,
};
const hex = /^#[\da-f]{6}([\da-f]{2})?$/i;
const limits = key => key === "angle" ? [-360, 360] : /_[xy]$/.test(key) ? [-60, 60] : [0, 25];
const clone = data => JSON.parse(JSON.stringify(data));

function checked(item) {
  const name = typeof item?.name === "string" ? item.name.trim() : "";
  if (!name || name.length > 60 || /[\x00-\x1f]/.test(name)) throw Error("请输入 1 到 60 个字符的预设名称。");
  const raw = item.style;
  if (!raw || typeof raw !== "object" || !raw.fill || Object.keys(raw).some(k => !Object.hasOwn(plain, k))) {
    throw Error("请选择楼兰预设 JSON，每项需包含 name 和 style。");
  }
  const style = { ...plain, ...raw };
  for (const [key, value] of Object.entries(style)) {
    let ok;
    if (key === "fill" || key === "stroke") {
      ok = Array.isArray(value) && value.length >= 1 && value.length <= 64 &&
        value.every(c => typeof c === "string" && hex.test(c));
    } else if (key.endsWith("stops")) {
      const colors = key === "stops" ? style.fill : style.stroke;
      ok = Array.isArray(value) && (!value.length || value.length === colors?.length) &&
        value.every((x, i) => Number.isFinite(x) && x >= 0 && x <= 1 && (!i || x >= value[i-1]));
    } else if (typeof plain[key] === "string") {
      ok = typeof value === "string" && hex.test(value);
    } else {
      const [min, max] = limits(key);
      ok = Number.isFinite(value) && value >= min && value <= max;
    }
    if (!ok) throw Error("请检查「" + name + "」的 " + key + " 参数。");
  }
  return { name, style: clone(style) };
}

function library() {
  const list = JSON.parse(localStorage.getItem(storageKey) || "[]");
  return list.map(checked);
}

export function readPresets() {
  try {
    return library();
  } catch {
    // A disabled or malformed local library must not prevent workflow rendering.
    return [];
  }
}

function add(parent, tag, text, className) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  parent.append(el);
  return el;
}

function button(parent, text, action, className) {
  const el = add(parent, "button", text, className);
  el.type = "button";
  el.onclick = action;
  return el;
}

function input(parent, type, value, label) {
  const el = add(parent, "input");
  el.type = type;
  el.value = value;
  el.setAttribute("aria-label", label);
  return el;
}

function positions(colors, stops) {
  return stops.length ? stops : colors.map((_, i) => i / Math.max(1, colors.length-1));
}

function ramp(colors, stops) {
  if (colors.length === 1) return colors[0];
  const offsets = positions(colors, stops);
  return "linear-gradient(90deg," + colors.map((c, i) => c + " " + offsets[i]*100 + "%").join(",") + ")";
}

function download(data, name) {
  const file = new Blob([JSON.stringify(data, null, 2)], {type: "application/json"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "Loulan-" + name.replace(/[<>:"/\\|?*]/g, "_") + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export async function editPreset({ presets, initial, onApply, onPreview }) {
  if (!document.querySelector("link[data-ll-presets]")) {
    const link = add(document.head, "link");
    link.rel = "stylesheet";
    link.dataset.llPresets = "";
    link.href = css;
  }
  const entry = checked(initial || {name: "新预设", style: plain});
  const dialog = add(document.body, "dialog", "", "ll-presets");
  dialog.setAttribute("aria-label", "预设工坊");
  const head = add(dialog, "header");
  add(head, "strong", "楼兰  /  预设工坊");
  add(head, "span", "TYPE  PRESETS");
  button(head, "返回", () => { if (canLeave()) dialog.close(); });
  const body = add(dialog, "div", "", "lp-body");
  const left = add(body, "div", "", "lp-left");
  const stage = add(left, "div", "", "lp-stage");
  const sample = add(stage, "img");
  sample.alt = "文字效果预览";
  sample.hidden = true;
  const proof = add(left, "div", "", "lp-row lp-proof");
  const status = add(proof, "output", "正在试排…");
  const backgrounds = add(proof, "div", "", "lp-row");
  for (const [label, bg] of [["深色", "#161E2B"], ["浅色", "#EDE9DE"], ["透明", ""]]) {
    const b = button(backgrounds, "", () => {
      stage.style.background = bg;
      for (const sibling of backgrounds.children) sibling.setAttribute("aria-pressed", String(sibling === b));
    });
    b.setAttribute("aria-label", label + "预览底色");
    b.title = label + "预览底色";
    if (bg) b.style.background = bg;
    b.setAttribute("aria-pressed", String(!bg));
  }
  const shelf = add(left, "div", "", "lp-shelf");
  const shelfHead = add(shelf, "div", "", "lp-row");
  const counter = add(shelfHead, "b");
  const file = input(shelfHead, "file", "", "导入预设");
  file.accept = ".json,application/json";
  file.hidden = true;
  button(shelfHead, "导入 JSON", () => file.click());
  const exportAll = button(shelfHead, "导出全部", () => download(readPresets(), "presets"));
  const list = add(shelf, "div", "", "lp-list");
  add(shelf, "p", "预设库存放在当前浏览器。换设备或分享给他人时，请先导出 JSON。");

  const right = add(body, "div", "", "lp-right");
  const start = add(right, "div", "", "lp-row lp-start");
  const source = add(start, "select");
  source.setAttribute("aria-label", "基于内置预设制作");
  source.add(new Option("基于内置预设制作…", ""));
  for (const name of Object.keys(presets)) source.add(new Option(name, name));
  button(start, "新建空白", () => {
    if (canLeave()) openDraft({name: unique("新预设"), style: plain});
  });
  button(start, "复制当前", () => {
    if (validFields()) openDraft({name: unique(name.value.trim() || "预设", true), style});
  });
  const naming = add(right, "div", "", "lp-row lp-name");
  const name = input(naming, "text", "", "预设名称");
  name.placeholder = "为预设命名";
  name.maxLength = 60;
  button(naming, "导出当前", () => withDraft(item => download(item, item.name)));
  const remove = button(naming, "删除", deletePreset, "lp-danger");
  const tabs = add(right, "div", "", "lp-row lp-tabs");
  const pane = add(right, "div", "", "lp-pane");
  for (const [title, key] of [["填充", "fill"], ["描边与立体", "stroke"], ["阴影与发光", "effects"]]) {
    const tab = button(tabs, title, () => { if (validFields()) render(key); });
    tab.dataset.pane = key;
  }

  const footer = add(dialog, "footer");
  const message = add(footer, "output");
  message.setAttribute("aria-live", "polite");
  button(footer, "仅应用", () => withDraft(apply));
  button(footer, "保存到库", () => withDraft(item => save(item)));
  button(footer, "保存并应用", () => withDraft(item => { if (save(item)) apply(item); }), "primary");

  const reserved = n => Object.hasOwn(presets, n) || ["智能反差", "随图配色", "随机预设", "我的预设"].includes(n) || /\.svg$/i.test(n);
  let style, selected, original, timer, request, previewUrl;
  let page = "fill";
  function unique(base, copy = false, items = readPresets()) {
    for (let i = copy ? 1 : 0; ; ++i) {
      const suffix = i === 0 ? "" : i === 1 ? " · 副本" : " · 副本 " + i;
      const candidate = base.slice(0, 60-suffix.length).trimEnd() + suffix;
      if (!reserved(candidate) && !items.some(item => item.name === candidate)) return candidate;
    }
  }

  function notice(text, error = false) {
    message.textContent = text;
    message.classList.toggle("lp-error", error);
  }

  function validFields() {
    const invalid = pane.querySelector("input:invalid");
    if (invalid) invalid.reportValidity();
    return !invalid;
  }

  function withDraft(fn) {
    if (!validFields()) return;
    try {
      const item = checked({name: name.value, style});
      if (reserved(item.name)) throw Error("内置样式名和 SVG 文件名已保留，请换一个名称。");
      fn(item);
    } catch (error) {
      notice(error.message, true);
    }
  }

  function canLeave() {
    const changed = JSON.stringify({name: name.value, style}) !== original || pane.querySelector("input:invalid");
    return !changed || confirm("放弃尚未保存的预设修改？");
  }

  function apply(item) {
    onApply(item);
    dialog.close();
  }

  function persist(change) {
    try {
      const next = change(library());
      localStorage.setItem(storageKey, JSON.stringify(next));
      return true;
    } catch (error) {
      notice(error.name === "Error" ? error.message : "本地预设库不可写，请导出 JSON 或选择「仅应用」。", true);
      return false;
    }
  }

  function save(item) {
    const ok = persist(items => {
      if (items.some(entry => entry.name === item.name && item.name !== selected)) {
        throw Error("预设库中已有同名样式，请换名或从左侧选择它进行编辑。");
      }
      return [item, ...items.filter(entry => entry.name !== selected)];
    });
    if (ok) {
      selected = name.value = item.name;
      original = JSON.stringify({name: name.value, style});
      showLibrary();
      notice("已保存到本地预设库。");
    }
    return ok;
  }

  function deletePreset() {
    if (!selected || !confirm("从本地预设库删除「" + selected + "」？已应用的工作流不受影响。")) return;
    if (persist(items => items.filter(item => item.name !== selected))) {
      selected = null;
      showLibrary();
      notice("已从预设库删除。当前样式仍可另存。");
    }
  }

  function showLibrary() {
    list.replaceChildren();
    const items = readPresets();
    counter.textContent = "我的预设 · " + items.length;
    exportAll.disabled = !items.length;
    remove.disabled = !selected;
    if (!items.length) add(list, "p", "保存后的预设会出现在这里，可随时点击修改。");
    for (const item of items) {
      const tile = button(list, "", () => { if (canLeave()) openDraft(item, item.name); });
      tile.setAttribute("aria-pressed", String(item.name === selected));
      tile.title = item.name;
      add(tile, "i").style.background = ramp(item.style.fill, item.style.stops);
      add(tile, "span", item.name);
    }
  }

  source.onchange = () => {
    const key = source.value;
    source.value = "";
    if (key && canLeave()) openDraft({name: unique(key, true), style: presets[key]});
  };
  file.onchange = async () => {
    const [picked] = file.files;
    file.value = "";
    if (!picked || !canLeave()) return;
    try {
      if (picked.size > 2 * 1024 * 1024) throw Error("请导入不超过 2 MB 的预设文件。");
      const data = JSON.parse(await picked.text());
      const entries = (Array.isArray(data) ? data : [data]).map(checked);
      if (!entries.length) throw Error("预设文件为空。");
      if (!dialog.open) return;
      const ok = persist(items => {
        for (const entry of entries) {
          entry.name = unique(entry.name, false, items);
          items.push(entry);
        }
        return items;
      });
      if (ok) {
        openDraft(entries[0], entries[0].name);
        notice("已导入 " + entries.length + " 款预设，同名项自动另存。");
      }
    } catch (error) {
      notice(error instanceof SyntaxError ? "无法读取 JSON，请检查文件格式。" : error.message, true);
    }
  };

  function openDraft(item, savedName = null) {
    selected = savedName;
    name.value = item.name;
    style = clone(item.style);
    original = JSON.stringify({name: name.value, style});
    showLibrary();
    render("fill");
    preview();
  }

  function preview() {
    notice("");
    clearTimeout(timer);
    request?.abort();
    const {signal} = request = new AbortController();
    status.textContent = "正在试排…";
    timer = setTimeout(async () => {
      try {
        const blob = await onPreview({name: "预设试样", style: clone(style)}, signal);
        if (signal.aborted) return;
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        sample.src = previewUrl = URL.createObjectURL(blob);
        sample.hidden = false;
        status.textContent = "试样底色仅用于预览";
      } catch (error) {
        if (signal.aborted) return;
        sample.hidden = true;
        status.textContent = error.message;
      }
    }, 130);
  }

  function slider(key, title) {
    const row = add(pane, "div", "", "lp-row lp-slider");
    const [min, max] = limits(key);
    add(row, "span", title);
    const range = input(row, "range", style[key], title);
    const numeric = input(row, "number", style[key], title + "数值");
    for (const field of [range, numeric]) {
      field.min = min;
      field.max = max;
      field.step = field === range ? "0.1" : "any";
      field.value = style[key];
    }
    numeric.required = true;
    range.oninput = () => {
      style[key] = range.valueAsNumber;
      numeric.value = range.value;
      preview();
    };
    numeric.oninput = () => {
      if (!numeric.validity.valid) return;
      style[key] = numeric.valueAsNumber;
      range.value = numeric.value;
      preview();
    };
  }

  function colorFields(row, value, label, update) {
    const swatch = input(row, "color", value.slice(0,7), label);
    const code = input(row, "text", value.slice(0,7), label + " HEX");
    code.required = true;
    code.maxLength = 9;
    code.title = "可输入 #RRGGBB 或 #RRGGBBAA";
    const pct = c => Math.round(parseInt(c.slice(7) || "ff", 16) / 255 * 1000) / 10;
    const alpha = input(row, "number", pct(value), label + "不透明度 %");
    Object.assign(alpha, {required:true, min:0, max:100, step:"any"});
    const changed = () => {
      if (!code.validity.valid || !alpha.validity.valid) return;
      const a = Math.round(alpha.valueAsNumber * 255 / 100);
      update((swatch.value + (a === 255 ? "" : a.toString(16).padStart(2, "0"))).toUpperCase());
      preview();
    };
    code.oninput = () => {
      const c = code.value.startsWith("#") ? code.value : "#" + code.value;
      code.setCustomValidity(hex.test(c) ? "" : code.title);
      if (!code.validity.valid) return;
      swatch.value = c.slice(0,7);
      if (c.length === 9) alpha.value = pct(c);
      changed();
    };
    code.onblur = () => { if (code.validity.valid) code.value = swatch.value.toUpperCase(); };
    swatch.oninput = () => {
      code.value = swatch.value.toUpperCase();
      code.setCustomValidity("");
      changed();
    };
    alpha.oninput = changed;
  }

  function effect(key, label) {
    const row = add(pane, "div", "", "lp-row lp-effect");
    add(row, "b", label);
    colorFields(row, style[key], label, value => { style[key] = value; });
    add(row, "span", "不透明度 %");
  }

  function gradient(key) {
    const offsets = key === "fill" ? "stops" : "stroke_stops";
    const colors = style[key];
    const pos = positions(colors, style[offsets]);
    const actions = add(pane, "div", "", "lp-row lp-actions");
    add(actions, "b", key === "fill" ? "填充色" : "描边色");
    const refresh = () => { render(page); preview(); };
    button(actions, "均分色标", () => {
      if (!validFields()) return;
      style[offsets] = [];
      refresh();
    }).disabled = colors.length === 1;
    button(actions, "添加色标", () => {
      if (!validFields()) return;
      if (colors.length === 1) {
        colors.push(colors[0].toUpperCase() === "#FFFFFF" ? "#FAC578" : "#FFFFFF");
        style[offsets] = [];
      } else {
        let index = 1;
        for (let i = 2; i < pos.length; i++) {
          if (pos[i] - pos[i-1] > pos[index] - pos[index-1]) index = i;
        }
        colors.splice(index, 0, colors[index-1]);
        pos.splice(index, 0, (pos[index] + pos[index-1]) / 2);
        style[offsets] = pos;
      }
      refresh();
    }).disabled = colors.length >= 64;
    const band = add(pane, "div", "", "lp-band");
    const redraw = () => { band.style.background = ramp(colors, pos); };
    redraw();
    const labels = add(pane, "div", "", "lp-stops lp-labels");
    for (const t of ["", "HEX", "不透明度 %", "位置 %"]) add(labels, "span", t);
    const fields = [];
    for (let i=0; i < colors.length; i++) {
      const row = add(pane, "div", "", "lp-stops");
      const label = "色标 " + (i+1);
      colorFields(row, colors[i], label, value => { colors[i] = value; redraw(); });
      const field = input(row, "number", +(100*pos[i]).toFixed(4), label + "位置 %");
      Object.assign(field, {required:true, min:0, max:100, step:"any", disabled:colors.length === 1});
      fields.push(field);
      field.oninput = () => {
        const values = fields.map(el => el.valueAsNumber / 100);
        fields.forEach((el,j) => el.setCustomValidity(j && values[j] < values[j-1] ? "色标位置应从小到大排列。" : ""));
        if (fields.some(el => !el.validity.valid)) return;
        pos.splice(0, pos.length, ...values);
        style[offsets] = pos;
        redraw();
        preview();
      };
      const minus = button(row, "−", () => {
        colors.splice(i,1);
        pos.splice(i,1);
        style[offsets] = colors.length === 1 ? [] : pos;
        refresh();
      });
      minus.setAttribute("aria-label", "移除" + label);
      minus.disabled = colors.length === 1;
    }
  }

  function render(key) {
    page = key;
    pane.replaceChildren();
    pane.scrollTop = 0;
    for (const tab of tabs.children) tab.setAttribute("aria-pressed", String(tab.dataset.pane === key));
    if (key === "fill") {
      slider("angle", "渐变角度 °");
      gradient("fill");
      add(pane, "p", "一个色标为纯色，多个色标组成渐变。不透明度设为 0 可做镂空字。填充和描边共用渐变角度。");
    } else if (key === "stroke") {
      slider("stroke_width", "描边宽度");
      gradient("stroke");
      effect("side", "立体侧面");
      slider("depth", "立体厚度");
      add(pane, "p", "宽度和厚度均按字号的百分比计算。设为 0 可关闭对应效果。");
    } else {
      for (const [field, label] of [["shadow", "投影"], ["inner", "内阴影"], ["glow", "外发光"]]) {
        effect(field, label);
        if (field !== "glow") {
          slider(field + "_x", "横向偏移");
          slider(field + "_y", "纵向偏移");
        }
        slider(field + "_blur", "模糊范围");
      }
      add(pane, "p", "偏移和模糊范围均按字号的百分比计算。不透明度设为 0 可隐藏效果。");
    }
  }

  const closed = new Promise(resolve => {
    dialog.onclose = () => {
      clearTimeout(timer);
      request?.abort();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      dialog.remove();
      resolve();
    };
  });
  dialog.oncancel = e => { if (!canLeave()) e.preventDefault(); };
  dialog.addEventListener("keydown", event => event.stopPropagation());
  const saved = readPresets().find(p => p.name === entry.name);
  const builtIn = reserved(entry.name);
  openDraft({name: builtIn ? unique(entry.name, true) : entry.name, style: entry.style}, saved?.name);
  dialog.showModal();
  return closed;
}
