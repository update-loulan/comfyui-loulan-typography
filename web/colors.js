import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const PALETTE = "LoulanArtPalette";
const WHEEL = "LoulanArtHarmony";
const MANUAL = "自定义色卡";
const PHOTO = "图像取色";
const ROLES = { main: "主色", secondary: "辅助色", ink: "填充", edge: "描边", shade: "阴影" };
const SCHEMES = ["互补色", "类似色", "三等分色", "分裂互补色", "单色调", "自定义"];
const clamp = (n, max = 1) => Math.min(max, Math.max(0, n));
const widget = (node, key) => node.widgets?.find(w => w.name === key);

function el(parent, tag, text, cls) {
  const item = document.createElement(tag);
  if (cls) item.className = cls;
  if (text) item.textContent = text;
  parent.append(item);
  return item;
}
function button(parent, text, onclick, cls) {
  const b = el(parent, "button", text, cls);
  b.type = "button";
  b.onclick = onclick;
  return b;
}
function input(parent, label, type, cls) {
  const field = el(parent, "input", "", cls);
  field.type = type;
  field.setAttribute("aria-label", label);
  return field;
}
function choose(parent, label, options, selected) {
  const field = el(parent, "select");
  field.setAttribute("aria-label", label);
  for (const value of options) field.add(new Option(value, value));
  field.value = selected;
  return field;
}
function exportColors(colors, filename) {
  const link = document.createElement("a");
  link.download = filename + ".json";
  link.href = URL.createObjectURL(new Blob([JSON.stringify(colors, null, 2)], { type: "application/json" }));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function parse(payload) {
  const response = await api.fetchApi("/loulan-art/colors", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw Error((await response.text()).slice(0, 180) || "无法读取色值，请检查输入。");
  return response.json();
}

// Upload only a small PNG sample to the local quantizer; retain only swatches in workflow data.
function sampleImage(img) {
  const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
  const scale = Math.min(1, 224 / Math.max(w, h));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(w * scale));
  canvas.height = Math.max(1, Math.round(h * scale));
  canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/png");
}

function hsv(hex) {
  const [r, g, b] = hex.match(/[0-9a-f]{2}/gi).map(c => parseInt(c, 16) / 255);
  const v = Math.max(r, g, b), diff = v - Math.min(r, g, b);
  const hue = !diff ? 0 : v === r ? (g-b)/diff : v === g ? (b-r)/diff + 2 : (r-g)/diff + 4;
  return [(hue * 60 + 360) % 360, v ? diff / v : 0, v];
}
function rgb(h, s, v) {
  return [5, 3, 1].map(n => {
    const k = (n + h / 60) % 6;
    return Math.round(255 * v * (1 - s * clamp(Math.min(k, 4-k))) + 1e-9);
  });
}
function hex(channels) {
  return "#" + channels.map(n => n.toString(16).padStart(2, "0")).join("").toUpperCase();
}

function picker(host, edit, submit) {
  const track = el(host, "div", "", "ll-disk");
  const wheel = el(track, "canvas", "", "ll-wheel");
  const cursor = el(track, "i");
  wheel.tabIndex = 0;
  wheel.setAttribute("aria-label", "色轮，左右键调色相，上下键调饱和度");
  const radius = 224;
  wheel.width = wheel.height = radius * 2;
  const ctx = wheel.getContext("2d");
  const frame = ctx.createImageData(wheel.width, wheel.height);
  function polar(x, y) {
    return [(Math.atan2(x, -y) * 180 / Math.PI + 360) % 360, clamp(Math.hypot(x, y))];
  }
  for (let y = 0; y < wheel.height; ++y) {
    for (let x = 0; x < wheel.width; ++x) {
      const [h, s] = polar(x / radius - 1, y / radius - 1);
      frame.data.set([...rgb(h, s, 1), 255], (y*wheel.width + x)*4);
    }
  }
  ctx.putImageData(frame, 0, 0);
  const exposure = el(host, "label", "明度", "ll-crow");
  const level = input(exposure, "明度", "range");
  level.min = 0;
  level.max = 100;
  level.step = .1;
  const percent = el(exposure, "output");
  const strip = el(host, "div", "", "ll-crow");
  const chip = el(strip, "i", "", "ll-chip");
  const channels = ["R","G","B"].map(label => {
    const c = input(el(strip, "label", label), label, "number");
    c.min = 0;
    c.max = 255;
    c.step = 1;
    c.oninput = () => {
      if (channels.every(c => c.value && c.validity.valid)) {
        pick(hsv(hex(channels.map(k => k.valueAsNumber))), true);
      }
    };
    c.onchange = () => { if (!c.value || !c.validity.valid) pick(values, false); };
    return c;
  });
  const row = el(host, "div", "", "ll-crow");
  const code = input(row, "色号", "text", "ll-code");
  code.placeholder = "#RRGGBB / RGB / 色号";
  button(row, "使用色号", submit);
  code.onkeydown = e => { if (e.key === "Enter" && !e.isComposing) submit(); };
  el(host, "p", "支持 HEX、RGB、HSL、HSV、CMYK。潘通等专色色号需先导入对应色库。");
  let values, active, savedCode;
  function pick(hsvValues, publish) {
    values = hsvValues;
    const [h, s, v] = values;
    const trio = rgb(h, s, v);
    active = hex(trio);
    const rad = h * Math.PI / 180;
    cursor.style.left = (50 + 50 * s * Math.sin(rad)) + "%";
    cursor.style.top = (50 - 50 * s * Math.cos(rad)) + "%";
    cursor.style.background = chip.style.background = active;
    wheel.style.filter = "brightness(" + v + ")";
    wheel.title = "色相 " + h.toFixed() + "°   饱和度 " + (s*100).toFixed() + "%";
    percent.textContent = Math.round(v * 100) + "%";
    level.value = v * 100;
    level.style.background = "linear-gradient(90deg, #000," + hex(rgb(h,s,1)) + ")";
    savedCode = code.value = active;
    channels.forEach((c, i) => { if (c.valueAsNumber !== trio[i]) c.value = trio[i]; });
    if (publish) edit(active);
  }
  function point(event) {
    const r = wheel.getBoundingClientRect();
    pick([...polar((event.clientX-r.left)*2/r.width-1, (event.clientY-r.top)*2/r.height-1), values[2]], true);
  }
  wheel.onpointerdown = e => {
    if (e.button !== 0) return;
    wheel.setPointerCapture(e.pointerId);
    point(e);
  };
  wheel.onpointermove = e => { if (wheel.hasPointerCapture(e.pointerId)) point(e); };
  wheel.onkeydown = e => {
    const [h,s,v] = values;
    const d = e.shiftKey ? 10 : 1;
    if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    const x = (e.key === "ArrowRight") - (e.key === "ArrowLeft");
    const y = (e.key === "ArrowUp") - (e.key === "ArrowDown");
    pick([(h + x*d + 360) % 360, clamp(s + y*d/100), v], true);
  };
  level.oninput = () => pick([values[0], values[1], level.valueAsNumber/100], true);
  pick(hsv("#FF7459"), false);
  return {
    code, get color() { return active; }, get pending() { return savedCode !== code.value; },
    set(color, publish = false) { pick(hsv(color), publish); },
  };
}

function openStudio(node, palette) {
  const graph = node.graph;
  const linked = key => node.inputs?.some(i => i.name === key && i.link != null);
  const read = (key, fallback) => widget(node, key)?.value ?? fallback;
  const dialog = el(document.body, "dialog", "", "ll-colors");
  const header = el(dialog, "header");
  const title = palette ? "自定义色卡" : "配色轮";
  dialog.setAttribute("aria-label", title);
  el(header, "strong", "楼兰  /  " + title);
  el(header, "span", "LOULAN COLOR STUDIO");
  button(header, "取消", () => dialog.close());
  const apply = button(header, "应用到节点", () => run(save), "ll-primary");
  const body = el(dialog, "div", "", "ll-colbody");
  const left = el(body, "section", "", "ll-colleft");
  const right = el(body, "section", "", "ll-colright");
  const status = el(dialog, "output", "", "ll-colstatus");
  status.setAttribute("aria-live", "polite");
  function message(text, error = false) {
    status.textContent = text;
    status.classList.toggle("ll-warning", error);
  }
  async function run(work) {
    if (body.inert) return;
    apply.disabled = body.inert = true;
    message("正在读取颜色…");
    try {
      await work();
      if (status.textContent === "正在读取颜色…") message("");
    } catch (error) {
      message(error.message, true);
    } finally {
      apply.disabled = body.inert = false;
    }
  }
  let library = read("library", ""), libraryColors = [];
  const tools = picker(left, color => editor.edit(color), () => run(useCode));
  async function useCode() {
    const {colors} = await parse({colors: tools.code.value, library});
    if (colors.length !== 1) throw Error("请输入一个色号，多个颜色请用右侧导入功能。");
    tools.set(colors[0].hex, true);
    if (colors[0].name) editor.nameColor?.(colors[0].name);
    message("已选择 " + (colors[0].name || "") + " " + colors[0].hex);
  }
  function fileButton(parent, text, cls, allowImage, action) {
    const file = input(parent, text, "file", cls);
    file.hidden = true;
    file.accept = ".csv,.json,.txt" + (allowImage ? ",.png,.jpg,.jpeg,.webp" : "");
    file.onchange = () => {
      const selected = file.files[0];
      file.value = "";
      if (selected) run(async () => {
        if (allowImage && /\.(png|jpe?g|webp)$/i.test(selected.name)) {
          const img = await createImageBitmap(selected);
          try { await action(null, sampleImage(img)); }
          finally { img.close(); }
        } else {
          if (selected.size > 1024*1024) throw Error("文本色表请控制在 1 MB 以内。");
          await action((await selected.text()).replace(/^\uFEFF/, ""));
        }
      });
    };
    return button(parent, text, () => file.click());
  }

  const editor = palette ? setupCard() : setupHarmony();
  const libraryHead = el(right, "div", "", "ll-crow ll-libraryhead");
  const libraryTitle = el(libraryHead, "strong", "我的色库");
  fileButton(libraryHead, "导入色库", "ll-library-file", false, value => loadLibrary(value, true)).disabled = linked("library");
  const exportLibrary = button(libraryHead, "导出色库", () => exportColors(libraryColors, "Loulan 色库"));
  const search = input(right, "检索色库", "search", "ll-search");
  search.placeholder = "搜索色号或 HEX";
  const grid = el(right, "div", "", "ll-library");
  const details = el(right, "details");
  el(details, "summary", "粘贴色库与格式说明");
  el(details, "p", "每行写“色号 = 颜色”，如「品牌蓝 = #1368DD」。支持 CSV、TXT 和 JSON。潘通与 RAL 等须使用自己的对照数据。");
  const data = el(details, "textarea");
  data.value = library;
  data.placeholder = "品牌蓝 = #1368DD\n日落 = rgb(255, 115, 93)";
  data.setAttribute("aria-label", "色库数据");
  data.disabled = linked("library");
  button(details, "更新色库", () => run(() => loadLibrary(data.value, true))).disabled = linked("library");
  if (node.inputs?.some(i => i.name !== "image" && i.link != null)) {
    el(right, "p", "已连线参数由上游提供，当前预览使用本节点的保存值。", "ll-warning");
  }
  function showLibrary() {
    grid.replaceChildren();
    const query = search.value.trim().toLowerCase();
    const matching = query ? libraryColors.filter(s => (s.name + " " + s.hex).toLowerCase().includes(query)) : libraryColors;
    libraryTitle.textContent = "我的色库 · " + libraryColors.length;
    exportLibrary.disabled = !libraryColors.length;
    search.hidden = !libraryColors.length;
    if (!matching.length) el(grid, "p", query ? "没有匹配的色号。" : "可导入命名对照表，点击色块即可选色。");
    for (const item of matching.slice(0, 100)) {
      const b = button(grid, "", () => {
        tools.set(item.hex, true);
        editor.nameColor?.(item.name);
        message(item.name + "   " + item.hex);
      });
      b.title = item.name + "  " + item.hex;
      el(b, "i").style.background = item.hex;
      el(b, "span", item.name);
    }
    if (matching.length > 100) el(grid, "p", "显示前 100 色，可搜索全部色号。");
  }
  search.oninput = showLibrary;
  async function loadLibrary(value, edited) {
    const result = value.trim() ? (await parse({library: value})).library : [];
    if (edited) {
      library = data.value = value;
      details.open = false;
      search.value = "";
      message("已更新 " + result.length + " 个色号，应用后随工作流保存。");
    }
    libraryColors = result;
    showLibrary();
  }

  async function save() {
    if (node.graph !== graph) return dialog.close();
    if (data.value !== library) await loadLibrary(data.value, true);
    if (tools.pending) await useCode();
    const edits = await editor.finish();
    edits.library = library;
    if (!dialog.open) return;
    graph?.beforeChange?.();
    try {
      for (const [key, value] of Object.entries(edits)) {
        const w = widget(node, key);
        if (!w || linked(key) || w.value === value) continue;
        w.value = value;
        if (!w.component) w.callback?.call(w, value, app.canvas, node);
      }
    } finally {
      graph?.afterChange?.();
      graph?.change?.();
      node.setDirtyCanvas?.(true, true);
      dialog.close();
    }
  }
  dialog.addEventListener("keydown", e => e.stopPropagation());
  dialog.onclose = () => dialog.remove();
  dialog.showModal();
  run(async () => {
    showLibrary();
    await loadLibrary(library, false);
    await editor.init();
  });


  function setupCard() {
    const heading = el(right, "div", "", "ll-crow ll-source");
    el(heading, "strong", "色卡来源");
    const source = choose(heading, "色卡来源", [PHOTO, MANUAL], read("source", PHOTO));
    if (!linked("image") && !linked("source")) source.value = MANUAL;
    source.disabled = linked("source");
    const count = choose(el(heading, "label", "取色数"), "提取数量", Array.from({ length: 15 }, (_, n) => n+2), read("count", 6));
    count.disabled = linked("count");
    count.title = "图片提取数量";
    const hint = el(right, "p");
    const chips = el(right, "div", "", "ll-swatches");
    const editRow = el(right, "div", "", "ll-crow");
    const name = input(editRow, "色名", "text");
    name.maxLength = 128;
    name.placeholder = "色名（可选）";
    const add = button(editRow, "添加颜色", () => run(() => store(false)));
    const change = button(editRow, "替换选中", () => run(() => store(true)));
    const remove = button(editRow, "删除", () => {
      const removed = index+1;
      cards.splice(index, 1);
      for (const f of Object.values(roles)) {
        if (+f.value >= removed) f.value = +f.value === removed ? 0 : +f.value - 1;
      }
      selectCard(Math.min(index, cards.length-1));
    });
    const files = el(right, "div", "", "ll-crow");
    const importButton = fileButton(files, "导入色卡", "ll-card-file", true, importCard);
    const saveCard = button(files, "导出色卡", () => exportColors(visible(), "Loulan 色卡"));
    const paste = button(files, "批量输入");
    const panel = el(right, "div");
    panel.hidden = true;
    const lines = el(panel, "textarea");
    lines.placeholder = "#7254F6\n橘红 = rgb(255, 88, 51)\n品牌蓝";
    lines.setAttribute("aria-label", "批量输入色卡");
    const applyBatch = button(panel, "使用这组颜色", () => run(() => importCard(lines.value)));
    paste.onclick = () => { panel.hidden = !panel.hidden; if (!panel.hidden) lines.focus(); };
    el(right, "p", "支持 JPG、PNG、WebP 图片和 CSV、TXT、JSON。导入会替换本次编辑中的色卡。");
    const roleRow = el(right, "div", "", "ll-roles");
    const roles = Object.fromEntries(Object.entries(ROLES).map(([key,label]) => {
      const field = el(el(roleRow, "label", label), "select");
      field.setAttribute("aria-label", label);
      field.disabled = linked(key);
      return [key,field];
    }));
    const writeable = !linked("colors") && !linked("source");
    let cards = [], photo = [], index = -1, pending = false, inheritedName = "";
    const visible = () => source.value === MANUAL ? cards : photo;
    function refresh(reset = false) {
      const custom = source.value === MANUAL;
      const list = visible();
      const length = list.length || (custom ? 0 : +count.value);
      hint.textContent = custom ? "选色后点添加或替换。手动色卡会随工作流保存。" :
        "执行时从上游图像取色。可导入图片或添加颜色，转为自定义色卡。";
      chips.replaceChildren();
      if (!list.length) el(chips, "p", custom ? "从色轮选一个颜色，或导入自己的色卡。" : "暂未取得上游预览，运行时按颜色占比排序。");
      list.forEach((entry,n) => {
        const chip = button(chips, "", () => selectCard(n));
        chip.title = (entry.name || "色卡 " + (n+1)) + "  " + entry.hex;
        chip.setAttribute("aria-pressed", String(n === index));
        el(chip, "i").style.background = entry.hex;
        el(chip, "b", String(n+1).padStart(2,"0"));
        el(chip, "span", entry.name || entry.hex);
      });
      for (const f of Object.values(roles)) {
        const value = reset ? 0 : +f.value;
        f.replaceChildren(new Option("自动","0"));
        for (let n = 1; n <= length; ++n) {
          const c = list[n-1];
          f.add(new Option(String(n).padStart(2,"0") + (c ? " " + (c.name || c.hex) : ""), n));
        }
        f.value = value <= length ? value : 0;
        const chooseRole = () => { f.style.borderBottomColor = list[+f.value-1]?.hex || ""; };
        f.onchange = chooseRole;
        chooseRole();
      }
      saveCard.disabled = !list.length;
      name.disabled = add.disabled = importButton.disabled = paste.disabled = applyBatch.disabled = !writeable;
      change.disabled = remove.disabled = !custom || !writeable || index < 0;
    }
    function selectCard(n, reset = false) {
      index = n;
      pending = false;
      const entry = visible()[index];
      inheritedName = name.value = entry?.name || "";
      if (entry) tools.set(entry.hex);
      refresh(reset);
      chips.querySelector('[aria-pressed="true"]')?.scrollIntoView({block:"nearest"});
    }
    async function store(replace) {
      if (tools.pending) await useCode();
      if (!replace && cards.length >= 256) throw Error("色卡最多 256 色。");
      const wasPhoto = source.value === PHOTO;
      if (wasPhoto) source.value = MANUAL;
      const n = replace ? index : cards.length;
      cards[n] = {name:name.value.trim(), hex: tools.color};
      selectCard(n, wasPhoto);
      message("已写入第 " + (n+1) + " 色。");
    }
    async function importCard(raw, sample) {
      const { colors } = await parse(sample ? {sample, count:+count.value} : {colors:raw, library});
      if (!colors.length) throw Error("没有读到颜色，请检查色卡格式。");
      cards = colors;
      panel.hidden = true;
      lines.value = "";
      source.value = MANUAL;
      selectCard(0, true);
      message("已读入 " + cards.length + " 个颜色。");
    }
    async function refreshPhoto(reset) {
      const upstream = linked("image") && node.getInputNode?.(node.inputs.findIndex(i => i.name === "image"));
      const img = upstream?.imgs?.[0];
      if (img?.naturalWidth) {
        photo = (await parse({sample: sampleImage(img), count:+count.value})).colors;
      }
      selectCard(-1, reset);
    }
    source.onchange = () => source.value === MANUAL ? selectCard(cards.length ? 0 : -1, true) : run(() => refreshPhoto(true));
    count.onchange = () => { if (source.value === PHOTO) run(() => refreshPhoto(true)); };
    name.oninput = () => { pending = true; inheritedName = ""; };
    refresh();
    return {
      async init() {
        const raw = read("colors", "");
        if (raw) cards = (await parse({colors:raw, library})).colors;
        if (source.value === PHOTO) await refreshPhoto(false);
        else selectCard(cards.length ? 0 : -1);
        for (const [key, f] of Object.entries(roles)) {
          const value = read(key, 0);
          if (value < f.options.length) f.value = value;
          f.onchange();
        }
      },
      edit() {
        if (!writeable) return message("色卡由上游提供，请先断开连线。", true);
        pending = true;
        if (inheritedName) name.value = inheritedName = "";
        message(index >= 0 && source.value === MANUAL
          ? "应用时将替换第 " + (index+1) + " 色，点添加颜色可另存。"
          : "应用时将添加到自定义色卡。");
      },
      nameColor(value) { inheritedName = name.value = value; },
      async finish() {
        if (writeable && pending) await store(index >= 0 && source.value === MANUAL);
        if (source.value === MANUAL && !cards.length && !linked("colors")) {
          throw Error("请先添加颜色或导入色卡。");
        }
        const fields = {source: source.value, count:+count.value};
        if (writeable && cards.length) {
          fields.colors = JSON.stringify(cards);
          await parse({colors: fields.colors, library});
        }
        for (const [key, field] of Object.entries(roles)) fields[key] = +field.value;
        return fields;
      },
    };
  }

  function setupHarmony() {
    const targets = el(right, "div", "", "ll-targets");
    const targetsByName = {};
    const preview = el(right, "div", "", "ll-gradient");
    const options = el(right, "div", "", "ll-schemes");
    const schemes = [];
    let base = "#FF7459", second = "#59E4FF", scheme = read("scheme", SCHEMES[0]);
    let current = linked("base") ? "second" : "base";
    const values = {};
    function derived() {
      const [h,s,v] = hsv(base);
      return [...[180,30,120,150].map(d => hex(rgb(h+d,s,v))),
        hex(rgb(h,s,v>.6 ? v*.62 : .4 + v*.6)),second];
    }
    function redraw() {
      const colors = derived();
      const end = colors[SCHEMES.indexOf(scheme)] || second;
      preview.style.background = "linear-gradient(105deg," + base + "," + end + ")";
      for (const [key,{chip,value,btn}] of Object.entries(targetsByName)) {
        value.textContent = chip.style.backgroundColor = key === "base" ? base : end;
        btn.setAttribute("aria-pressed", String(current === key));
      }
      schemes.forEach(({chip,btn,value}, i) => {
        btn.setAttribute("aria-pressed", String(scheme === SCHEMES[i]));
        value.textContent = chip.style.backgroundColor = colors[i];
      });
    }
    function target(key) {
      current = key;
      tools.set(key === "base" ? base : derived()[SCHEMES.indexOf(scheme)]);
      redraw();
    }
    for (const [key,title] of [["base","基色"],["second","第二色"]]) {
      const btn = button(targets, "", () => target(key));
      btn.disabled = linked(key) || (key === "second" && linked("scheme") && scheme !== "自定义");
      const chip = el(btn, "i");
      el(btn, "strong", title);
      targetsByName[key] = {btn,chip,value: el(btn,"span")};
    }
    SCHEMES.forEach((label,i) => {
      const btn = button(options, "", () => {
        scheme = label;
        target(i === 5 && !linked("second") ? "second" : linked("base") ? "second" : "base");
      });
      btn.disabled = linked("scheme");
      const chip = el(btn,"i");
      el(btn,"strong",label);
      schemes.push({btn,chip,value:el(btn,"span")});
    });
    el(right,"p", linked("base") ? "基色由上游提供。可在此指定第二色，或断开基色连线后自行选色。" :
      "点选基色或第二色，再拖动色轮。单独调整第二色时，会切换到自定义配色。");
    redraw();
    return {
      async init() {
        const rawBase = linked("base") ? base : read("base",base);
        const rawSecond = linked("second") ? second : read("second",second);
        const reply = await parse({base:rawBase || base, second:rawSecond || second, library});
        base = reply.base;
        second = reply.second;
        target(current);
      },
      edit(color) {
        if (targetsByName[current].btn.disabled) {
          message("当前颜色由上游提供。", true);
          return;
        }
        if (current === "second") {
          scheme = "自定义";
          second = values.second = color;
        } else base = values.base = color;
        redraw();
        message("已选择 " + color);
      },
      async finish() {
        const target = {base: values.base || read("base",base), second: values.second || read("second",second), scheme};
        if (linked("base")) target.base = base;
        if (linked("second")) target.second = second;
        await parse({...target,library});
        return { ...values, scheme };
      },
    };
  }
}

app.registerExtension({
  name: "loulan.artistic.colors",
  nodeCreated(node) {
    const id = node.comfyClass ?? node.type;
    if (![PALETTE, WHEEL].includes(id)) return;
    if (!document.querySelector("link[data-loulan-colors]")) {
      const style = el(document.head, "link");
      style.rel = "stylesheet";
      style.dataset.loulanColors = "";
      style.href = new URL("colors.css", import.meta.url).href;
    }
    const label = id === PALETTE ? "打开色卡" : "打开配色轮";
    const action = node.addWidget("button", label, null, () => openStudio(node, id === PALETTE), {serialize:false});
    action.serialize = false;
  },
});
