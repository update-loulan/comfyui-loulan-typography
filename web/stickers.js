// Artwork stays local. Workflows contain only bounded PNGs, never SVG markup or external links.
const prefix = "data:image/png;base64,";
const maxURL = 450000;
const svgLimit = 512 * 1024;
const pngLimit = 8 * 1024 * 1024;
const ns = "http://www.w3.org/2000/svg";
const maxSide = 1536;
const kinds = {svg:"SVG", emoji:"Emoji", png:"PNG"};
export const stickerKind = kind => kinds[kind];

export function checkSticker(b) {
  if (!b || typeof b.kind !== "string" || !Object.hasOwn(kinds, b.kind) || typeof b.label !== "string" ||
      !b.label.trim() || b.label.length > 64 || !Number.isFinite(b.opacity) || b.opacity < 0 || b.opacity > 1 ||
      typeof b.png !== "string" || b.png.length > maxURL || !b.png.startsWith(prefix + "iVBORw0KGgo")) return false;
  const encoded = b.png.slice(prefix.length);
  if (encoded.length < 44 || encoded.length % 4 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) return false;
  const bytes = atob(encoded.slice(0, 32));
  const header = new DataView(Uint8Array.from(bytes, c => c.charCodeAt(0)).buffer);
  return bytes.slice(12, 16) === "IHDR" && [16, 20].every(i => header.getUint32(i) > 0 && header.getUint32(i) <= maxSide);
}

export function fitSticker(asset, width, height) {
  const {field, kind, label, png, aspect, cx = .5, cy = .5} = asset;
  const factor = aspect * height / width;
  const side = kind === "emoji" ? .2 : .29;
  const w = Math.max(.001, Math.min(side, side * factor));
  const h = Math.max(.001, Math.min(side, side / factor));
  return {field, kind, label, png, x:cx-w/2, y:cy-h/2, w, h, angle:0, opacity:1, behind:false};
}

function canvas(width, height) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(width));
  c.height = Math.max(1, Math.round(height));
  return c;
}

function pack(kind, label, source) {
  let c = source;
  let png = c.toDataURL("image/png");
  while (png.length > maxURL) {
    const k = Math.min(.85, Math.sqrt(maxURL / png.length) * .92);
    c = canvas(c.width * k, c.height * k);
    const ctx = c.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(source, 0, 0, c.width, c.height);
    png = c.toDataURL("image/png");
  }
  const data = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
  let visible = false;
  for (let i = 3; i < data.length; i += 4) {
    if (data[i]) { visible = true; break; }
  }
  if (!visible) throw Error(kind === "png" ? "预览中的 PNG 完全透明，请检查图层可见性或裁去多余的透明区域。"
    : "没有可见图案，请检查图形、颜色和画布范围。");
  const asset = {field:"sticker", kind, label, png, aspect:c.width / c.height, width:c.width, height:c.height};
  if (!checkSticker({...asset, opacity:1})) throw Error("贴纸生成失败，请换一份素材。");
  return asset;
}

// Check the PNG header and walk chunk boundaries before allocating any decoded pixels.
function checkPNG(buffer) {
  const data = new DataView(buffer);
  const invalid = () => { throw Error("PNG 文件损坏或格式不符，请重新导出静态 PNG。"); };
  if (data.byteLength < 33 || data.getUint32(0) !== 0x89504e47 || data.getUint32(4) !== 0x0d0a1a0a ||
      data.getUint32(8) !== 13 || data.getUint32(12) !== 0x49484452) invalid();
  const w = data.getUint32(16), h = data.getUint32(20);
  if (!w || !h) invalid();
  if (Math.max(w,h) > 8192 || w*h > 4096*4096)
    throw Error("PNG 尺寸过大，请裁剪或缩小图片。最长边不得超过 8192 像素，总像素数不得超过 4096 × 4096。");
  let hasPixels = false;
  for (let offset = 33; offset + 12 <= data.byteLength; offset += data.getUint32(offset) + 12) {
    const tag = data.getUint32(offset + 4);
    if (tag === 0x6163544c) throw Error("暂不支持动画 PNG，请将需要的一帧导出为静态 PNG。"); // acTL
    if (tag === 0x49444154) hasPixels = true; // IDAT
    if (tag === 0x49454e44 && hasPixels && data.getUint32(offset) === 0) return; // IEND
  }
  invalid();
}

export async function pngArt(file) {
  if (file.size > pngLimit) throw Error("PNG 文件过大，请压缩到 8 MB 以内再导入。");
  let buffer;
  try { buffer = await file.arrayBuffer(); }
  catch { throw Error("无法读取 PNG 文件，请确认文件仍在本地并重新选择。"); }
  checkPNG(buffer);
  // Re-encode locally on a transparent canvas. Source metadata stays out of the workflow.
  const url = URL.createObjectURL(new Blob([buffer], {type:"image/png"}));
  const img = new Image();
  let c;
  try {
    img.src = url;
    await img.decode();
    const w = img.naturalWidth, h = img.naturalHeight;
    const scale = Math.min(1, maxSide / Math.max(w, h));
    c = canvas(w * scale, h * scale);
    const ctx = c.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, 0, 0, c.width, c.height);
  } catch {
    throw Error("浏览器无法读取此 PNG，请重新导出静态 PNG。");
  } finally { URL.revokeObjectURL(url); }
  return pack("png", file.name?.trim().slice(0,60) || "PNG 图片", c);
}

const emojiFont = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", emoji, sans-serif';
const isEmoji = text => {
  if (!text || text.length > 64) return false;
  // Include ZWJ sequences, skin tones, flags and keycaps, but not ordinary digits or captions.
  const rest = text.replace(/[0-9#*]\uFE0F?\u20E3/gu, "💠");
  return /[\p{Extended_Pictographic}\p{Regional_Indicator}]/u.test(rest) &&
    /^[\p{Extended_Pictographic}\p{Regional_Indicator}\p{Emoji_Modifier}\u200d\ufe0f\ufe0e\u{e0020}-\u{e007f} ]+$/u.test(rest);
};

function emojiArt(text) {
  if (!isEmoji(text)) throw Error("请粘贴 Emoji 或选择下方图案。");
  const segments = typeof Intl.Segmenter === "function"
    ? [...new Intl.Segmenter(undefined, {granularity:"grapheme"}).segment(text)].length
    : [...text].length;
  if (segments > 12) throw Error("一张贴纸最多放 12 个表情，可分次添加。");
  const ctx = canvas(1, 1).getContext("2d");
  ctx.font = "384px " + emojiFont;
  const bounds = ctx.measureText(text);
  const left = Math.ceil(bounds.actualBoundingBoxLeft);
  const ascent = Math.ceil(bounds.actualBoundingBoxAscent);
  const width = left + Math.ceil(bounds.actualBoundingBoxRight);
  const height = ascent + Math.ceil(bounds.actualBoundingBoxDescent);
  if (!(width > 0 && height > 0)) throw Error("浏览器无法显示该表情，请换一个。");
  const k = Math.min(1, (maxSide - 12) / Math.max(width, height));
  const c = canvas(width*k+12, height*k+12);
  const target = c.getContext("2d");
  target.scale(k,k);
  target.font = ctx.font;
  target.fillStyle = "#14151a";
  target.fillText(text, left + 6/k, ascent + 6/k);
  return pack("emoji", text, c);
}

function svgRoot(text) {
  if (text.length > svgLimit || new Blob([text]).size > svgLimit) throw Error("SVG 文件请控制在 512 KB 以内。");
  if (/<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)/i.test(text)) throw Error("请去掉 XML 声明以外的处理指令、DOCTYPE 和实体定义。");
  const doc = new DOMParser().parseFromString(text, "image/svg+xml");
  const svg = doc.documentElement;
  if (svg.localName !== "svg" || doc.querySelector("parsererror") || (svg.namespaceURI && svg.namespaceURI !== ns))
    throw Error("请粘贴完整、有效的 <svg>…</svg> 图形。");
  if (!svg.namespaceURI) svg.removeAttribute("xmlns");
  // This detached document is serialized as an image. No pasted nodes enter the page.
  for (const n of svg.querySelectorAll("metadata, desc")) n.remove();
  const elements = svg.getElementsByTagName("*");
  if (elements.length > 4000) throw Error("图形节点过多，请先简化 SVG。");
  const allowed = /^(svg|symbol|title|style|defs|g|use|path|circle|ellipse|rect|line|polyline|polygon|linearGradient|radialGradient|stop|clipPath|mask|pattern|marker|text|tspan|textPath|filter|feGaussianBlur|feColorMatrix|feOffset|feBlend|feMerge|feMergeNode|feDropShadow|feFlood|feComposite|feComponentTransfer|feFunc[RGBA])$/;
  function localOnly(value) {
    if (/@|\\|\/\*|animation\s*:|(?:https?:|data:|file:|javascript:|\/\/)|url\s*\((?!\s*['"]?#[\w.:-]+['"]?\s*\))/i.test(value))
      throw Error("SVG 只支持图内引用，请移除外部资源、动画或嵌入内容。");
  }
  for (const el of [svg, ...elements]) {
    if ((el.namespaceURI && el.namespaceURI !== ns) || !allowed.test(el.localName))
      throw Error("暂不支持 SVG 中的 " + el.localName.slice(0,32) + " 元素，请转为静态矢量路径。");
    if (el.localName === "style") localOnly(el.textContent);
    for (const a of el.attributes) {
      if (a.namespaceURI === "http://www.w3.org/2000/xmlns/") continue;
      if (/^on|^(?:src|base)$/i.test(a.localName)) throw Error("SVG 包含不允许的事件或资源属性。");
      if (a.localName === "href" && !/^#[\w.:-]+$/.test(a.value))
        throw Error("请仅使用 SVG 内部的 #id 引用。");
      if (/url|\\|\/\*|:\/\//i.test(a.value) || a.localName === "style") localOnly(a.value);
    }
  }
  return svg;
}

async function svgArt(text, name, tint) {
  const svg = svgRoot(text);
  const length = value => {
    const m = /^\s*(\d*\.?\d+)\s*(pt|px|pc|cm|mm|in)?\s*$/i.exec(value || "");
    return m ? Number(m[1]) * ({pt:96/72, pc:16, cm:96/2.54, mm:96/25.4, in:96}[m[2]?.toLowerCase()] || 1) : 0;
  };
  const box = svg.getAttribute("viewBox")?.trim().split(/[\s,]+/).map(Number);
  const width = length(svg.getAttribute("width")), height = length(svg.getAttribute("height"));
  if (box && (box.length !== 4 || !box.every(Number.isFinite) || !(box[2] > 0 && box[3] > 0)))
    throw Error("请检查 SVG 的 viewBox 范围。");
  if (!box && !(width > 0 && height > 0)) throw Error("SVG 需要 viewBox 或明确的宽度与高度。");
  if (!box) svg.setAttribute("viewBox", "0 0 " + width + " " + height);
  const ratio = width && height ? width/height : box[2]/box[3];
  if (!(ratio >= .01 && ratio <= 100)) throw Error("图形过窄或过长，请调整 SVG 画幅。");
  const c = canvas(maxSide*Math.min(ratio,1), maxSide*Math.min(1/ratio,1));
  svg.setAttribute("width", String(c.width));
  svg.setAttribute("height", String(c.height));
  let markup = new XMLSerializer().serializeToString(svg);
  if (!svg.namespaceURI) markup = markup.replace(/^<svg(?=\s|>)/, '<svg xmlns="' + ns + '"');
  const url = URL.createObjectURL(new Blob([markup], {type:"image/svg+xml;charset=utf-8"}));
  const img = new Image();
  try {
    img.src = url;
    await img.decode();
    const ctx = c.getContext("2d");
    ctx.drawImage(img,0,0,c.width,c.height);
    if (tint) {
      ctx.globalCompositeOperation = "source-in";
      ctx.fillStyle = tint;
      ctx.fillRect(0,0,c.width,c.height);
    }
  } catch {
    throw Error("浏览器无法显示该 SVG，请尝试将文字转为路径后导入。");
  } finally { URL.revokeObjectURL(url); }
  return pack("svg", (name || svg.querySelector("title")?.textContent.trim() || "SVG 图形").slice(0,60), c);
}


const groups = {
  常用: "✨ ⭐ 🌟 💫 🔥 ⚡ 🌙 ☀️ ❤️ 💖 💕 💜 🦋 🌹 🌸 🍀 👑 💎 🎀 🎨 📷 🎬 🎵 🎉",
  表情: "😀 😍 🥰 😎 🤩 😂 🤣 🤔 🥺 🤗 😘 😋 😭 🤯 😴 😏 😇 🫠 😈 🥳 👍 🙌 👏 🫶",
  自然: "🌍 🪐 🌈 ☁️ ❄️ 🌊 💧 🪷 🪻 🌷 🌻 🌿 🍁 🌵 🌴 🐳 🐬 🐼 🦊 🐈 🐕 🐇 🦄 🕊️",
  日常: "🍎 🍓 🍒 🍋 🍑 🥑 🍉 🍟 🍦 🍰 🍩 ☕ 🍹 🎂 🎈 🎁 💌 📌 📚 🏆 🚀 🚗 ✈️ 🏝️",
  符号: "💯 ❗ ❓ ‼️ ✅ ❌ ⭕ 🔔 ⏰ 🏷️ 💬 ♾️ ➕ ➖ ➡️ ⬅️ ⬆️ ⬇️ ▶️ ⏸️ 🟡 🔵 🟢 🟣",
};
const shapes = {
  "金色星芒": '<defs><linearGradient id="gold" x2="1" y2="1"><stop stop-color="#fff3ab"/><stop offset=".55" stop-color="#ffca50"/><stop offset="1" stop-color="#ff8130"/></linearGradient></defs><path fill="url(#gold)" d="M42 7Q44 46 81 54Q44 57 42 97Q39 58 3 54Q39 49 42 7M80 0Q81 15 97 18Q81 19 80 35Q78 20 64 18Q79 15 80 0M81 73Q82 81 91 83Q82 84 81 93Q80 84 71 83Q80 81 81 73"/>',
  "星环": '<g transform="rotate(-28 50 50)"><circle cx="50" cy="50" r="30" fill="#9283ff"/><ellipse cx="50" cy="50" rx="52" ry="11" stroke="#fdd7ff" fill="none" stroke-width="4"/><path d="M20 50a30 30 0 0 1 60 0" fill="#9283ff"/><circle cx="41" cy="33" r="6" fill="#c8baff"/></g>',
  "朱红花印": '<g fill="#fb5037">'+Array.from({length:10},(_,i)=>'<ellipse cx="50" cy="27" rx="10" ry="26" transform="rotate('+i*36+' 50 50)"/>').join("")+'</g><circle cx="50" cy="50" r="14" fill="#fff3d7"/>',
  "弧形箭头": '<path d="M7 91Q10 19 90 24M66 7L93 24L70 47" stroke="#73e4cb" stroke-linecap="round" stroke-linejoin="round" stroke-width="9" fill="none"/>',
};
function el(parent, tag, cls = "", text = "") {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  parent.append(n);
  return n;
}
function btn(parent, text, action, cls) {
  const n = el(parent, "button", cls, text);
  n.type = "button";
  n.onclick = action;
  return n;
}
const looksSVG = t => /^(?:<\?xml\b|<!doctype\s+svg|<!--[\s\S]{0,4096}?-->\s*<svg\b|<svg(?:\s|>))/i.test(t);
const isSVG = f => f.type === "image/svg+xml" || /\.svg$/i.test(f.name);
const isPNG = f => f.type === "image/png" || f.type === "image/apng" || /\.a?png$/i.test(f.name);
const importHint = "请拖入或粘贴 PNG、SVG 文件或 Emoji。";
async function readFile(f) {
  if (!isSVG(f)) throw Error("请选择 .svg 文件。");
  if (f.size > svgLimit) throw Error("SVG 文件请控制在 512 KB 以内。");
  return f.text();
}
function sourceFrom(event) {
  const data = event.clipboardData ?? event.dataTransfer;
  if (!data) return;
  const files = data.files?.length ? Array.from(data.files)
    : Array.from(data.items || []).filter(i => i.kind === "file").map(i => i.getAsFile()).filter(Boolean);
  const file = files.find(f => isSVG(f) || isPNG(f));
  if (file) return {file, kind:isSVG(file) ? "svg" : "png"};
  const text = (data.getData("image/svg+xml") || data.getData("text/plain")).trim();
  if (looksSVG(text)) return {text, kind:"svg"};
  if (isEmoji(text)) return {text, kind:"emoji"};
}
function trap(event) {
  event.stopPropagation();
  event.preventDefault();
}

function picker({dialog, submit}) {
  const panel = el(document.body, "dialog", "ls-picker");
  panel.setAttribute("aria-label", "添加贴纸");
  const head = el(panel,"header");
  el(head,"strong","", "添加贴纸");
  el(head,"small","", "STICKERS");
  const close = btn(head,"×",()=>panel.close(),"ls-close");
  close.setAttribute("aria-label","关闭贴纸面板");
  const body = el(panel,"div","ls-body");
  const left = el(body,"section","ls-tools");
  const tabs = el(left,"div","ls-tabs");
  const emojiTab = btn(tabs,"Emoji",()=>show("emoji"));
  const svgTab = btn(tabs,"SVG 图形",()=>show("svg"));
  const pngTab = btn(tabs,"PNG 图片",()=>show("png"));
  const emojis = el(left,"div","ls-emojis");
  const input = el(emojis,"input","ls-input");
  input.placeholder = "粘贴表情，可组合多个 Emoji";
  input.setAttribute("aria-label","自定义 Emoji");
  input.maxLength = 64;
  const groupBar = el(emojis,"div","ls-groups");
  const grid = el(emojis,"div","ls-grid");
  const files = el(left,"div","ls-files");
  const file = el(files, "input");
  file.type = "file";
  file.accept = ".svg,image/svg+xml";
  file.hidden = true;
  const choose = btn(files,"选择或拖入 .svg 文件",()=>file.click(),"ls-import");
  el(choose,"small","","单个文件不超过 512 KB");
  const source = el(files,"textarea","ls-source");
  source.spellcheck = false;
  source.placeholder = "也可以在这里粘贴完整的 <svg>…</svg> 源码";
  source.setAttribute("aria-label","SVG 源码");
  const samples = el(files,"div","ls-samples");
  el(samples,"span","","试一试");
  const tintLabel = el(samples,"label","ls-tint");
  const mono = el(tintLabel,"input");
  mono.type = "checkbox";
  el(tintLabel,"span","","单色");
  const color = el(samples,"input","ls-color");
  color.type = "color";
  color.value = "#fac578";
  color.setAttribute("aria-label","贴纸颜色");
  mono.onchange = prepare;
  color.oninput = () => { mono.checked = true; prepare(); };
  const images = el(left,"div","ls-png");
  const pngInput = el(images,"input");
  pngInput.type = "file";
  pngInput.accept = ".png,image/png";
  pngInput.hidden = true;
  const choosePNG = btn(images,"选择或拖入 .png 文件",()=>pngInput.click(),"ls-import");
  el(choosePNG,"small","","也可以直接粘贴图片");
  el(images,"small","","仅支持静态 PNG，单个文件不超过 8 MB。");
  el(images,"small","","保留透明背景，最长边自动缩至 1536 像素以内。");
  const right = el(body,"section","ls-view");
  const mat = el(right,"div","ls-mat");
  const image = el(mat,"img");
  image.alt = "贴纸预览";
  image.draggable = false;
  const caption = el(right,"strong");
  const details = el(right,"small");
  const foot = el(panel,"footer");
  const hint = el(foot,"output");
  hint.setAttribute("aria-live","polite");
  const insert = btn(foot,"添加到画布",()=>{
    if (!asset) return;
    try { submit(asset); panel.close(); }
    catch (e) { fail(e.message); }
  },"ls-apply");

  let mode, seq = 0, timer, asset, fileName = "", pngFile;
  function fail(message) {
    hint.textContent = message;
    hint.dataset.error = "true";
  }
  function prepare() {
    const n = ++seq;
    clearTimeout(timer);
    asset = null;
    image.hidden = true;
    caption.textContent = "";
    details.textContent = "";
    hint.textContent = "贴纸会随工作流保存，无需额外素材文件。";
    delete hint.dataset.error;
    insert.disabled = true;
    for (const item of grid.children) item.setAttribute("aria-pressed",String(item.textContent === input.value));
    const value = mode === "png" ? pngFile : (mode === "svg" ? source : input).value.trim();
    if (!value) {
      caption.textContent = mode === "png" ? "选择或粘贴 PNG 图片" :
        mode === "svg" ? "选择文件或粘贴源码" : "选择或粘贴表情";
      return;
    }
    caption.textContent = "正在生成预览…";
    timer = setTimeout(async()=>{
      try {
        const art = mode === "png" ? await pngArt(value) :
          mode === "svg" ? await svgArt(value,fileName,mono.checked ? color.value : null) : emojiArt(value);
        if (seq !== n || !panel.open) return;
        asset = art;
        image.src = art.png;
        image.hidden = false;
        caption.textContent = art.label;
        details.textContent = art.width + " × " + art.height + " px  ·  " +
          Math.ceil((art.png.length-prefix.length)*.75/1024) + " KB";
        insert.disabled = false;
      } catch (e) {
        if (seq !== n) return;
        caption.textContent = "无法预览";
        fail(e.message);
      }
    }, mode === "svg" ? 130 : 0);
  }
  function show(kind) {
    mode = kind;
    emojiTab.setAttribute("aria-pressed",String(kind === "emoji"));
    svgTab.setAttribute("aria-pressed",String(kind === "svg"));
    pngTab.setAttribute("aria-pressed",String(kind === "png"));
    emojis.hidden = kind !== "emoji";
    files.hidden = kind !== "svg";
    images.hidden = kind !== "png";
    prepare();
  }
  function category(label) {
    for (const button of groupBar.children) button.setAttribute("aria-pressed",String(label === button.textContent));
    grid.replaceChildren();
    for (const symbol of groups[label].split(" ")) {
      const button = btn(grid,symbol,()=>{input.value = symbol; prepare();});
      button.setAttribute("aria-pressed",String(symbol === input.value));
    }
  }
  function loadSVG(text, label = "") {
    fileName = label;
    source.value = text;
    show("svg");
  }
  for (const key of Object.keys(groups)) btn(groupBar,key,()=>category(key));
  for (const [name, shape] of Object.entries(shapes)) {
    const text = '<svg xmlns="'+ns+'" viewBox="0 0 100 100"><title>'+name+'</title>'+shape+'</svg>';
    const sample = btn(samples,"",()=>loadSVG(text,name));
    sample.setAttribute("aria-label",name);
    sample.title = name;
    const icon = el(sample,"img");
    icon.alt = "";
    icon.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
  }
  samples.append(tintLabel,color);
  input.oninput = prepare;
  source.oninput = () => { fileName = ""; prepare(); };
  input.addEventListener("focus",()=>input.select());
  async function receive({file, text, kind}) {
    try {
      if (kind === "png") { pngFile = file; show("png"); }
      else if (file) loadSVG(await readFile(file), file.name);
      else if (kind === "svg") loadSVG(text);
      else { input.value = text; show("emoji"); }
    } catch (e) {fail(e.message);}
  }
  file.onchange = () => {
    if (file.files[0]) receive({file:file.files[0]});
    file.value = "";
  };
  pngInput.onchange = () => {
    if (pngInput.files[0]) receive({file:pngInput.files[0], kind:"png"});
    pngInput.value = "";
  };
  panel.onpaste = event => {
    event.stopPropagation();
    const src = sourceFrom(event);
    if (!src && !event.clipboardData?.files?.length) return;
    if (!src) { trap(event); return fail(importHint); }
    if (event.target === input && src.kind === "emoji") return;
    trap(event);
    receive(src);
  };
  panel.ondragover = trap;
  panel.ondrop = event => {
    trap(event);
    const src = sourceFrom(event);
    if (src) receive(src);
    else fail(importHint);
  };
  panel.onkeydown = event => {
    event.stopPropagation();
    if (event.key === "Enter" && event.target === input) {event.preventDefault(); insert.click();}
  };
  const dismiss = () => panel.close();
  dialog.addEventListener("close",dismiss,{once:true});
  panel.onclose = () => {
    seq++;
    clearTimeout(timer);
    dialog.removeEventListener("close",dismiss);
    panel.remove();
  };
  category("常用");
  input.value = "✨";
  panel.showModal();
  show("emoji");
}


export function installStickers({dialog, stage, paper, onAdd, onError, disabled}) {
  if (!document.querySelector("link[data-loulan-stickers]")) {
    const style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = new URL("stickers.css", import.meta.url).href;
    style.dataset.loulanStickers = "";
    document.head.append(style);
  }
  function submit(asset) {
    if (!dialog.open) return;
    if (disabled()) throw Error("请先断开外接的贴纸或版式参数。");
    onAdd(asset);
  }
  const controller = new AbortController();
  const opts = {capture:true, signal:controller.signal};
  async function receive(event) {
    if (!dialog.open) return;
    // Clicking on blank canvas can leave the paste target on the document body.
    const onPage = event.target === document.body || event.target === document;
    if (onPage ? [...document.querySelectorAll("dialog[open]")].at(-1) !== dialog : !dialog.contains(event.target)) return;
    const drop = event.type === "drop";
    if (drop && !stage.contains(event.target)) return;
    const src = sourceFrom(event);
    if (!src && !drop && !event.clipboardData?.files?.length) return;
    trap(event);
    if (!src) return onError(importHint);
    try {
      const asset = src.kind === "png" ? await pngArt(src.file)
        : src.kind === "emoji" ? emojiArt(src.text)
        : await svgArt(src.file ? await readFile(src.file) : src.text,src.file?.name);
      if (drop) {
        const r = paper.getBoundingClientRect();
        const x = (event.clientX-r.left) / r.width, y = (event.clientY-r.top) / r.height;
        if (x >= 0 && x <= 1 && y >= 0 && y <= 1) { asset.cx = x; asset.cy = y; }
      }
      submit(asset);
    } catch (e) {
      if (dialog.open) onError(e.message);
    }
  }
  window.addEventListener("paste",receive,opts);
  window.addEventListener("dragover",event=>{
    if (!stage.contains(event.target)) return;
    trap(event);
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
  },opts);
  window.addEventListener("drop",receive,opts);
  dialog.addEventListener("close",()=>controller.abort(),{once:true});
  return {open() {
    if (!disabled() && dialog.open) picker({dialog, submit});
  }};
}
