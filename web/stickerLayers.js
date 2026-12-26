import { checkSticker, fitSticker, installStickers, stickerKind } from "./stickers.js";

const maxLength = 1_500_000;
const maxCount = 12;
const clamp = (v, lo, hi) => +Math.max(lo, Math.min(hi, v)).toFixed(6);
const position = v => clamp(v, -1, 1.5);
const pct = n => (n * 100).toFixed(4) + "%";
const valid = (v, lo, hi) => Number.isFinite(v) && v >= lo && v <= hi;
const tooLarge = "贴纸数据超过 150 万字符，请删除部分贴纸或缩小图片后重新导入。";

function parse(source) {
  if (source.length > maxLength) throw Error();
  const list = JSON.parse(source);
  if (!Array.isArray(list) || list.length > maxCount) throw Error();
  return list.map(entry => {
    const s = { angle:0, behind:false, opacity:1, ...entry };
    if (s.field !== "sticker" || !checkSticker(s) || typeof s.behind !== "boolean" ||
        !valid(s.x,-1,1.5) || !valid(s.y,-1,1.5) || !valid(s.w,.001,1.5) ||
        !valid(s.h,.001,1.5) || !valid(s.angle,-180,180)) throw Error();
    return s;
  });
}

function make(parent, tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}

function button(parent, label, action) {
  const b = make(parent, "button", "", label);
  b.type = "button";
  b.onclick = action;
  return b;
}

// Keep the original text proof independent of sticker bitmaps and drag updates.
export function stickerLayers({dialog, stage, paper, layer, sidebar, settings, addSticker, tip,
                               proofW, proofH, source, locked, protectedImage, hitTitle, onChange = () => {}}) {
  let list = [], selected, changed = false, frames = true, broken = false;
  const textTip = tip.textContent;
  const error = make(sidebar, "p", "ll-sticker-error");
  error.setAttribute("role", "alert");
  const warn = message => {
    error.textContent = message;
    sidebar.scrollTop = 0;
  };
  if (source && !locked) {
    try { list = parse(source); }
    catch { broken = true; }
  }

  const strip = make(sidebar, "div", "ll-sticker-strip");
  const panel = make(sidebar, "div", "ll-sticker-panel");
  sidebar.prepend(error, strip, panel);
  const below = make(paper, "div", "ll-sticker-plane");
  const above = make(paper, "div", "ll-sticker-plane");
  layer.before(below);
  layer.after(above);
  const views = new Map();
  const sliders = [];
  if (locked) {
    addSticker.disabled = true;
    tip.textContent = "贴纸参数不可编辑。已连线的贴纸在运行时生效，断开连线后可编辑。";
  }

  function place(s) {
    const box = views.get(s);
    Object.assign(box.style, {
      left:pct(s.x), top:pct(s.y), width:pct(s.w), height:pct(s.h), transform:"rotate(" + s.angle + "deg)",
    });
    box.firstChild.style.opacity = s.opacity;
    if (s === selected) sliders.forEach(sync => sync());
  }
  function edit(s, changes) {
    Object.assign(s, changes);
    changed = true;
    place(s);
  }
  function resize(s, start, factor) {
    const scale = clamp(factor, .001/Math.min(start.w,start.h), 1.5/Math.max(start.w,start.h));
    const w = clamp(start.w*scale, .001, 1.5), h = clamp(start.h*scale, .001, 1.5);
    edit(s, { w, h, x:position(start.x + (start.w-w)/2), y:position(start.y + (start.h-h)/2) });
  }
  function mount(s) {
    const box = make(s.behind ? below : above, "div", "ll-sticker-item");
    views.set(s, box);
    const img = make(box, "img");
    img.src = s.png;
    img.alt = s.label;
    img.draggable = false;
    const grip = make(box, "i", "ll-sticker-grip");
    grip.title = "拖动等比缩放";
    place(s);
    box.onpointerdown = e => {
      // A full-bleed background sticker should not steal drags from the title.
      if (e.altKey || (s.behind && s !== selected && hitTitle?.(e))) return;
      e.stopPropagation();
      if (e.button !== 0 || !e.isPrimary) return;
      e.preventDefault();
      if (selected !== s) select(s);
      const start = {...s};
      const rect = paper.getBoundingClientRect();
      const cx = rect.x + (s.x+s.w/2)*rect.width;
      const cy = rect.y + (s.y+s.h/2)*rect.height;
      const distance = ev => Math.hypot(ev.clientX-cx, ev.clientY-cy);
      const radius = Math.max(1, distance(e));
      box.setPointerCapture(e.pointerId);
      box.onpointermove = ev => {
        if (ev.pointerId !== e.pointerId) return;
        if (e.target === grip) resize(s, start, distance(ev)/radius);
        else edit(s, {
          x:position(start.x+(ev.clientX-e.clientX)/rect.width),
          y:position(start.y+(ev.clientY-e.clientY)/rect.height),
        });
      };
      box.onlostpointercapture = () => {
        box.onpointermove = null;
        if (views.has(s) && ["x","y","w","h"].some(k => s[k] !== start[k])) onChange();
      };
    };
  }
  function insert(s) {
    if (list.length >= maxCount) throw Error("一个画布最多可放 12 张贴纸。");
    if (JSON.stringify([...list,s]).length > maxLength) throw Error(tooLarge);
    list.push(s);
    changed = true;
    mount(s);
    select(s);
    onChange();
  }
  const stickers = installStickers({
    dialog, stage, paper, disabled: () => locked || broken, onError:message => broken ? showBroken() : warn(message),
    onAdd:asset => insert(fitSticker(asset,proofW,proofH)),
  });
  addSticker.onclick = () => stickers.open();
  function showBroken() {
    warn("贴纸数据无法读取。清空后可重新添加，取消编辑可保留原数据。");
    addSticker.disabled = true;
    button(error, "清空贴纸", () => {
      broken = addSticker.disabled = false;
      changed = true;
      select();
      onChange();
    });
  }

  function slider(label, min, max, step, read, write, unit) {
    const group = make(panel, "label", "ll-sticker-slider", label);
    const value = make(group, "span");
    const input = make(group, "input");
    Object.assign(input,{type:"range", min, max, step});
    input.setAttribute("aria-label", label);
    input.oninput = () => {
      write(input.valueAsNumber);
      onChange(input);
    };
    sliders.push(() => {
      input.value = read();
      value.textContent = +read().toFixed(1) + unit;
    });
  }

  function inspector(s) {
    const intro = make(panel, "div", "ll-sticker-intro");
    const name = make(intro, "strong", "", stickerKind(s.kind) + "  ·  " + s.label);
    name.title = s.label;
    const hide = button(intro, frames ? "隐藏线框" : "显示线框", () => {
      frames = !frames;
      paper.classList.toggle("ll-no-frames", !frames);
      hide.textContent = frames ? "隐藏线框" : "显示线框";
    });
    slider("贴纸宽度", .1, 150, .1, () => s.w*100, n => resize(s,s,n/(s.w*100)), "%");
    slider("贴纸旋转", -180, 180, 1, () => s.angle, angle => edit(s,{angle}), "°");
    slider("贴纸不透明度", 0, 100, 1, () => s.opacity*100, n => edit(s,{opacity:n/100}), "%");
    const alignment = make(panel, "div", "ll-sticker-align");
    const order = make(alignment, "label");
    const behind = make(order, "input");
    behind.type = "checkbox";
    behind.checked = s.behind;
    make(order,"span","","置于文字下方");
    behind.onchange = () => {
      s.behind = behind.checked;
      list.splice(list.indexOf(s),1);
      list.push(s);
      rerank(s);
    };
    button(alignment,"居中",() => {
      edit(s, {x:(1-s.w)/2,y:(1-s.h)/2});
      onChange();
    });
    const actions = make(panel, "div", "ll-sticker-actions");
    const peers = list.filter(item => item.behind === s.behind);
    function move(i) {
      const a = list.indexOf(s), b = list.indexOf(peers[peers.indexOf(s)+i]);
      [list[a],list[b]] = [list[b],list[a]];
      rerank(s);
    }
    button(actions, "下移", () => move(-1)).disabled = peers[0] === s;
    button(actions, "上移", () => move(1)).disabled = peers.at(-1) === s;
    button(actions, "复制", () => {
      try { insert({...s,x:position(s.x+.03),y:position(s.y+.03)}); }
      catch (err) { warn(err.message); }
    }).disabled = list.length >= maxCount;
    button(actions, "删除", () => {
      const i = list.indexOf(s);
      list.splice(i,1);
      views.get(s).remove();
      views.delete(s);
      changed = true;
      select(list[i] ?? list[i-1]);
      onChange();
    }).className = "ll-sticker-delete";
    if (protectedImage) make(panel,"p","","贴纸在运行时应用保护遮罩。");
    sliders.forEach(sync => sync());
  }

  function rerank(s) {
    for (const item of list) (item.behind ? below : above).append(views.get(item));
    changed = true;
    select(s);
    onChange();
  }
  function select(s) {
    selected = s;
    for (const [item,view] of views) view.classList.toggle("ll-selected", item === s);
    error.textContent = "";
    strip.replaceChildren();
    panel.replaceChildren();
    sliders.length = 0;
    strip.hidden = !list.length;
    panel.hidden = !s;
    settings.hidden = !!s;
    sidebar.scrollTop = 0;
    tip.textContent = s ? "拖右下角等比缩放。点击空白处返回文字排版，按住 Alt 可穿过贴纸拖动文字。" : textTip;
    if (!list.length) return;
    const row = make(strip,"div","ll-sticker-label");
    make(row,"span","","图层");
    make(row,"span","",list.length + " / " + maxCount + " 贴纸");
    const items = make(strip,"div","ll-sticker-list");
    for (const item of [...list.filter(i=>i.behind),undefined,...list.filter(i=>!i.behind)]) {
      const pick = button(items, item ? "" : "文字", () => select(item));
      pick.setAttribute("aria-pressed", String(s === item));
      if (item) {
        const icon = make(pick,"img");
        icon.src = item.png;
        icon.alt = item.label;
        pick.title = item.label + (item.behind ? " · 文字下方" : " · 文字上方");
      } else pick.title = "返回文字排版";
    }
    if (s) inspector(s);
  }

  list.forEach(mount);
  if (!locked) select();
  if (broken) showBroken();
  return {
    snapshot() {
      // Keep immutable PNG strings shared across the undo stack.
      return {list:list.map(s => ({...s})), selected:list.indexOf(selected), changed, broken};
    },
    restore(state) {
      if (locked) return;
      for (const view of views.values()) view.remove();
      views.clear();
      list = state.list.map(s => ({...s}));
      changed = state.changed;
      broken = state.broken;
      addSticker.disabled = broken;
      list.forEach(mount);
      select(list[state.selected]);
      if (broken) showBroken();
    },
    deselect() {
      if (!selected) return false;
      select();
      return true;
    },
    serialize() {
      if (!changed) return undefined;
      const json = list.length ? JSON.stringify(list) : "";
      if (json.length <= maxLength) return json;
      warn(tooLarge);
      return null;
    },
  };
}
