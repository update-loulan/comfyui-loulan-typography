import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { installStickers, checkSticker, fitSticker, stickerKind } from "./stickers.js";
import { editHistory } from "./history.js";
import { treatments, checkEffects } from "./treatments.js";
import { openCoverGallery } from "./coverGallery.js";

const fields = {
  masthead: "刊名", subtitle: "副标题", issue: "期号",
  left: "左栏标题", left_note: "左栏说明", right: "右栏标题", right_note: "右栏说明",
  feature: "主标题", kicker: "引题", footer: "页脚",
};
const types = { ...fields, literal: "自由文字", line: "线条", box: "色块", code: "条码", sticker: "贴纸 · PNG / SVG / Emoji" };
const isText = b => b && (Object.hasOwn(fields,b.field) || b.field==="literal");
const faces = {font: "主字体", body_font: "正文字体", accent_font: "强调字体"};
const sampleFonts = {font:"times.ttf", body_font:"arialbd.ttf", accent_font:"georgiai.ttf"};
const palette = {ink: "正文", accent: "强调", paper: "底纸"};
const custom = "自定义版式";
const random = "随机版式";
const storage = "loulan.art.cover.v1";
const pct = n => +(n * 100).toFixed(3);
const constrain = (n, min, max) => +Math.min(max, Math.max(min, n)).toFixed(5);
const widget = (node, key) => node.widgets?.find(item => item.name === key);
const hex = c => typeof c === "string" && /^#[\da-f]{6}$/i.test(c);
const sticker = b => b.field === "sticker";
const layerName = (b,i) => (i+1)+" · "+(sticker(b) ? stickerKind(b.kind)+" "+b.label : types[b.field]);
let schema;

function block(field) {
  return {
    field, x:.1, y:.45, w:.5, h:field === "line" ? .004 : .08, face:"font", color:"ink",
    align:"left", angle:0, tracking:0, behind:false, stretch:false, metal:false, shadow:false,
    ...(field === "literal" ? {text:"新文字"} : {}),
    ...(field === "sticker" ? {kind:"", label:"", png:"", opacity:1} : {}),
  };
}

function checkTemplate(t) {
  const bad = () => { throw Error("请检查封面模板名称、颜色、图层和参数范围。"); };
  const checkKeys = (item, allowed) => {
    const unknown = Object.keys(item).filter(k => !allowed.includes(k));
    if (unknown.length) throw Error("模板中含有不支持的字段 " + unknown.join(", ").slice(0,80));
  };
  if (typeof t?.name !== "string" || !t.name.trim() || t.name.length > 60 ||
      !Object.keys(palette).every(k => hex(t[k])) || !Array.isArray(t.blocks) || t.blocks.length > 40) bad();
  checkKeys(t, ["name", ...Object.keys(palette), "blocks"]);
  let stickerCount = 0;
  const blocks = t.blocks.map(source => {
    if (typeof source?.field !== "string" || !Object.hasOwn(types, source.field)) bad();
    const keys = Object.keys(block(sticker(source) ? "sticker" : "literal"));
    if (isText(source)) keys.push("effects");
    checkKeys(source, keys);
    if (source.effects !== undefined) checkEffects(source.effects);
    const b = { ...block(source.field), ...source };
    if (sticker(b)) {
      if (++stickerCount > 12) throw Error("每套封面最多可添加 12 张贴纸。");
      if (!checkSticker(b)) throw Error("贴纸数据无效，请重新添加 PNG、SVG 或 Emoji。");
    }
    const valid = (k,min,max) => Number.isFinite(b[k]) && b[k] >= min && b[k] <= max;
    if (!valid("x",-1,1.5) || !valid("y",-1,1.5) || !valid("w",.001,1.5) || !valid("h",.001,1.5) ||
        !valid("tracking",-.15,1) || !valid("angle",-180,180) || typeof b.face !== "string" || !Object.hasOwn(faces,b.face) ||
        !["left","center","right"].includes(b.align) || typeof b.color !== "string" || !(hex(b.color) || Object.hasOwn(palette,b.color)) ||
        ["behind","stretch","metal","shadow"].some(k=>typeof b[k]!=="boolean") ||
        (b.text !== undefined && (typeof b.text !== "string" || b.text.length > 512))) bad();
    return b;
  });
  const result = {name:t.name.trim(), ink:t.ink, accent:t.accent, paper:t.paper, blocks};
  if (JSON.stringify(result).length > 1_500_000) throw Error("版式数据超过 150 万字符，请减少贴纸数量。");
  return result;
}

function readTemplates() {
  return JSON.parse(localStorage.getItem(storage) || "[]").map(checkTemplate);
}

function add(parent, tag, text = "", cls = "") {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}

function button(parent, text, action, cls) {
  const b = add(parent, "button", text, cls);
  b.type = "button";
  b.onclick = action;
  return b;
}

function select(parent, label, options, value, change) {
  const el = add(parent, "select");
  el.setAttribute("aria-label", label);
  for (const [key, title] of Object.entries(options)) el.add(new Option(title, key));
  el.value = value;
  el.onchange = () => change(el.value);
  return el;
}

async function reference(node) {
  const index = node.inputs.findIndex(s => s.name === "image");
  const upstream = node.getInputNode?.(index);
  let photo = upstream?.imgs?.[0];
  const kind = upstream?.comfyClass ?? upstream?.type;
  let response;
  if (kind === "LoulanArtPaper" && !upstream.inputs?.some(input => input.link != null)) {
    const backdrop = Object.fromEntries(upstream.widgets.map(w => [w.name,w.value]));
    response = await api.fetchApi("/loulan-art/proof",{
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({width:backdrop.width,height:backdrop.height,backdrop,paper_only:true}),
    });
  } else if (!photo?.naturalWidth && kind === "LoadImage") {
    const file = widget(upstream, "image")?.value;
    if (typeof file !== "string" || !file) return;
    const parts = file.replace(/ \[input\]$/, "").replaceAll("\\","/").split("/");
    if (parts.some(p => !p || p === ".." || p === "." || p.includes(":"))) return;
    const query = new URLSearchParams({filename: parts.pop(), subfolder: parts.join("/"), type:"input"});
    response = await api.fetchApi("/view?" + query);
  }
  if (response) {
    if (!response.ok || !response.headers.get("Content-Type")?.startsWith("image/")) return;
    const source = URL.createObjectURL(await response.blob());
    try {
      photo = new Image();
      photo.src = source;
      await photo.decode();
    } finally { URL.revokeObjectURL(source); }
  }
  if (!photo?.naturalWidth) return;
  const canvas = document.createElement("canvas");
  const k = Math.min(1, 840/Math.max(photo.naturalWidth, photo.naturalHeight));
  canvas.width = Math.max(1, Math.round(photo.naturalWidth*k));
  canvas.height = Math.max(1, Math.round(photo.naturalHeight*k));
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(photo, 0, 0, canvas.width, canvas.height);
  try {
    return { data:canvas.toDataURL("image/jpeg", .86), ratio:canvas.width/canvas.height };
  } catch {
    return undefined;
  }
}

async function open(node) {
  const response = await api.fetchApi("/loulan-art/covers");
  if (!response.ok) throw Error("无法读取版式库，请重启 ComfyUI 并刷新页面。");
  const presets = await response.json();
  const names = Object.keys(presets);
  const values = {};
  const connected = key => node.inputs?.some(s => s.name === key && s.link != null);
  const locked = connected("layout") || connected("template_json");
  const options = key => {
    const [kind, spec] = schema[key];
    return Object.fromEntries((Array.isArray(kind) ? kind : spec.options)
      .filter(item => item !== "请选择字体").map(item => [item,item]));
  };
  for (const [key, spec] of Object.entries(schema)) {
    if (key !== "image") values[key] = widget(node, key)?.value ?? spec[1]?.default;
  }
  const photo = await reference(node).catch(() => null);
  let entries = [];
  let readError = false;
  try { entries = readTemplates(); } catch { readError = true; }
  const unsaved = values.layout === custom && values.template_json?.trim();
  let design;
  try {
    design = checkTemplate(unsaved ? JSON.parse(values.template_json) : presets[values.layout] || presets[names[0]]);
  } catch (error) {
    if (!unsaved) throw error;
    const replace = confirm("当前自定义版式无法读取。使用第一款内置版式重新编辑吗？取消可保留原始数据。");
    if (!replace) return;
    values.layout = names[0];
    design = checkTemplate(presets[values.layout]);
  }
  let selected = -1, tab = "photo", savedName, timer, request, url, drag, dirty = false;
  let ratio = photo?.ratio || .75;
  let avoidRepeat = null;
  const changed = new Set();
  const fxPrefs = {};
  let record;
  for (const key of Object.keys(faces)) {
    const choices = options(key);
    if (!Object.hasOwn(choices,values[key])) {
      values[key]=Object.keys(choices)[0];
      changed.add(key);
    }
  }
  if (unsaved && values.layout !== custom) {
    changed.add("layout");
    changed.add("template_json");
  }
  const dialog = add(document.body, "dialog", "", "ll-cover");
  dialog.setAttribute("aria-label", "封面工作室");
  const header = add(dialog, "header");
  add(header, "strong", "楼兰  /  封面工作室");
  add(header, "span", "COVER  STUDIO");
  const addSticker = button(header,"＋ 贴纸",() => stickers.open(),"lc-add-sticker");
  addSticker.title = locked ? "请先断开封面版式和自定义版式的连线" : "添加 PNG、SVG 或 Emoji 贴纸";
  addSticker.disabled = locked;
  button(header,"取消",() => dialog.close());
  button(header,"应用到节点",apply,"lc-primary");
  const body = add(dialog,"div","","lc-body");
  const library = add(body,"aside");
  const browse = button(library,"浏览 "+names.length+" 套封面",()=>{
    openCoverGallery({
      dialog, names, locked,
      current: values.layout===random ? design.name : values.layout,
      choose: (key,sample)=>activate(presets[key],key,{sample}),
    });
  },"lc-gallery-open");
  browse.setAttribute("aria-haspopup","dialog");
  const builtins = add(library,"div","","lc-row lc-builtins");
  add(builtins,"b","内置版式");
  const shuffle = button(builtins,"随机版式",()=>activate(design,random,{shuffle:true}),"lc-random");
  shuffle.disabled=locked;
  shuffle.title = connected("seed") ? "使用上游提供的种子" : "换一款内置版式并记录新种子";
  const choices = add(library,"div","","lc-choices");
  const saved = add(library,"div","","lc-saved");
  const tools = add(library,"div","","lc-tools");
  const name = add(tools,"input");
  name.maxLength = 60;
  name.placeholder = "自定义版式名";
  name.setAttribute("aria-label",name.placeholder);
  name.value = values.layout === custom ? design.name : "";
  name.oninput = () => { if (values.layout===custom) changed.add("template_json"); record(name); };
  const libraryActions = add(tools,"div","","lc-row");
  button(libraryActions,"保存",saveTemplate);
  button(libraryActions,"导入",() => file.click());
  button(libraryActions,"导出",download);
  const file = add(tools,"input");
  file.type = "file";
  file.accept = ".json,application/json";
  file.hidden = true;
  file.onchange = importFile;
  if (locked) {
    name.disabled = true;
    libraryActions.children[0].disabled = true;
    libraryActions.children[1].disabled = true;
  }
  const message = add(tools,"output");
  message.setAttribute("aria-live", "polite");
  if (readError) message.textContent = "浏览器预设库不可用，仍可手动导入导出。";

  const center = add(body,"main");
  const stage = add(center,"div","","lc-stage");
  const paper = add(stage,"div","","lc-paper");
  const screen = add(paper,"img");
  screen.hidden = true;
  screen.alt = "封面试排";
  screen.draggable = false;
  if (photo) paper.style.backgroundImage = "url(" + photo.data + ")";
  const overlay = add(paper,"div","","lc-overlay");
  const info = add(center,"div","","lc-row lc-info");
  const status = add(info,"output");
  const visibility = button(info,"隐藏线框",() => showOutlines(overlay.hidden));
  function showOutlines(show) {
    overlay.hidden = !show;
    visibility.textContent = show ? "隐藏线框" : "显示线框";
  }
  const warning = add(center,"output","","lc-warning");
  warning.setAttribute("role","alert");
  const stickers = installStickers({
    dialog, stage, paper, disabled: () => locked,
    onError: message => {warning.textContent = message;},
    onAdd(asset) {
      if (locked || !dialog.open) return;
      const b = fitSticker(asset,paper.clientWidth || 800*ratio,paper.clientHeight || 800);
      appendLayer(b);
    },
  });
  const hints = [];
  if (!photo) hints.push("未取得上游缩略图，先用占位底图试排。");
  if (connected("protect")) hints.push("前景遮罩在运行时生效。");
  if (Object.keys(values).some(connected)) hints.push("连线参数由上游提供，以运行结果为准。");
  hints.push(locked ? "版式由上游提供。" : "拖动线框移位，拖右下角缩放。可粘贴 Emoji 或拖入 PNG、SVG。");
  add(center,"p",hints.join(" "));

  const right = add(body,"section");
  const tabs = add(right,"div","","lc-tabs");
  for (const [key,label] of [["photo","底图与字体"],["blocks","图层"],["words","文案"],["fx","字效"]]) {
    button(tabs,label,() => inspector(key)).dataset.tab = key;
  }
  const pane = add(right,"div","","lc-pane");
  const resize = new ResizeObserver(fit);
  resize.observe(stage);

  function fit() {
    const w = Math.min(stage.clientWidth,stage.clientHeight*ratio);
    paper.style.width = w + "px";
    paper.style.height = w/ratio + "px";
  }

  function activate(item, layout, {localName=null, shuffle=false, sample}={}) {
    if (locked || !dialog.open) return false;
    if (dirty && !confirm("切换版式将替换当前未保存的图层修改，继续吗？")) return false;
    design = checkTemplate(item);
    avoidRepeat = null;
    if (shuffle && !connected("seed")) {
      avoidRepeat = design.name;
      values.seed = Math.floor(Math.random()*2**32);
      changed.add("seed");
    }
    // Take a single history snapshot after the layout and any sample fields change.
    if (sample) {
      const copy = {};
      for (const key of Object.keys(fields)) {
        if (typeof sample[key]==="string" && sample[key].length<=512) copy[key]=sample[key];
      }
      for (const [key,file] of Object.entries(sampleFonts)) {
        const face=Object.keys(options(key)).find(s=>s.toLowerCase().endsWith("("+file+")"));
        if (face) copy[key]=face;
      }
      for (const [key,value] of Object.entries(copy)) {
        if (connected(key) || values[key]===value) continue;
        values[key]=value;
        changed.add(key);
      }
    }
    savedName = localName;
    name.value = layout === custom ? design.name : "";
    selected = -1;
    dirty = false;
    values.layout = layout;
    changed.add("layout");
    changed.add("template_json");
    redrawLibrary();
    inspector(tab);
    preview();
    record();
    return true;
  }

  function templateName() {
    return name.value.trim() || (design.name + " · 副本").slice(0,60);
  }

  function appendLayer(b) {
    if (locked) return;
    if (drag) throw Error("请先结束当前图层的拖动，再添加新图层。");
    if (design.blocks.length >= 40) throw Error("每套封面最多可添加 40 个图层。");
    // Validate the enlarged template before changing the current selection or drawing.
    design.blocks = checkTemplate({...design, name:templateName(), blocks:[...design.blocks,b]}).blocks;
    selected = design.blocks.length - 1;
    showOutlines(true);
    tab = "blocks";
    changeDesign(true);
  }

  function saveTemplate() {
    if (locked) return;
    try {
      const copy = checkTemplate({...design,name:templateName()});
      if (names.includes(copy.name) || [random,custom].includes(copy.name)) throw Error("请为自定义版式另取名称。");
      const list = readTemplates();
      if (list.some(t=>t.name===copy.name) && !confirm("覆盖本地版式「" + copy.name + "」？")) return;
      const updated = [copy,...list.filter(t=>t.name!==copy.name)];
      localStorage.setItem(storage,JSON.stringify(updated));
      entries = updated;
      dirty = false;
      activate(copy,custom,{localName:copy.name});
      message.textContent = "已保存在此浏览器。分享时请导出 JSON。";
    } catch (error) {
      message.textContent = error.name === "QuotaExceededError"
        ? "浏览器存储空间不足，请先导出 JSON 或删除旧版式。" : error.message;
    }
  }

  function download() {
    let item;
    try { item = checkTemplate({...design,name:templateName()}); }
    catch (error) { message.textContent = error.message; return; }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(item,null,2)],{type:"application/json"}));
    a.download = "Loulan-Cover-" + item.name.replace(/[<>:"/\\|?*]/g,"_") + ".json";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }

  async function importFile() {
    const [picked] = file.files;
    file.value = "";
    if (!picked || locked) return;
    try {
      if (picked.size>2_000_000) throw Error("版式 JSON 文件不可超过 2 MB。");
      const item = checkTemplate(JSON.parse(await picked.text()));
      activate(item,custom);
      message.textContent = "导入后点击「保存」可加入本地版式库。";
    } catch (error) { message.textContent = error.message; }
  }

  const shortcuts = names.map(key=>{
    const item = presets[key];
    const b = button(choices,"",()=>activate(item,key));
    b.disabled = locked;
    const icon = add(b,"span","","lc-mini");
    icon.style.background = item.paper;
    for (const layer of item.blocks) {
      const mark = add(icon,"i");
      place(mark,layer);
      mark.style.background = item[layer.color] || layer.color || item.ink;
    }
    add(b,"span",key);
    return b;
  });

  function redrawLibrary() {
    saved.replaceChildren();
    shortcuts.forEach((b,i)=>b.setAttribute("aria-pressed",String(values.layout===names[i])));
    const active=shortcuts[names.indexOf(values.layout)];
    if (active && (active.offsetTop<choices.scrollTop ||
        active.offsetTop+active.offsetHeight>choices.scrollTop+choices.clientHeight)) {
      choices.scrollTop=active.offsetTop;
    }
    shuffle.setAttribute("aria-pressed",String(values.layout===random));
    add(saved,"b","我的版式 · " + entries.length);
    if (entries.length>1) {
      const pick = button(saved,"从我的版式随机选",()=>{
        const pool = entries.filter(t=>t.name!==design.name);
        const next = pool[Math.floor(Math.random()*pool.length)];
        activate(next,custom,{localName:next.name});
      },"lc-pick");
      pick.disabled=locked;
    }
    for (const item of entries) {
      const row = add(saved,"div","","lc-row");
      const b = button(row,item.name,()=>activate(item,custom,{localName:item.name}));
      b.disabled = locked;
      b.title=item.name;
      b.setAttribute("aria-pressed",String(values.layout===custom && savedName===item.name));
      button(row,"×",()=>{
        if (!confirm("删除本地版式「"+ item.name +"」？")) return;
        try {
          entries = readTemplates().filter(t=>t.name!==item.name);
          localStorage.setItem(storage,JSON.stringify(entries));
          if (savedName===item.name) savedName=null;
          redrawLibrary();
        } catch(error) { message.textContent=error.message; }
      }).setAttribute("aria-label","删除 "+item.name);
    }
  }

  function changeDesign(rebuild=false, input) {
    if (locked) return;
    if (values.layout!==custom) {
      values.layout=custom;
      changed.add("layout");
      name.value=templateName();
      redrawLibrary();
    }
    dirty=true;
    changed.add("template_json");
    if (rebuild) inspector(tab);
    preview();
    record(input);
  }

  function update(key, value) {
    if (key==="seed") avoidRepeat = null;
    values[key]=value;
    changed.add(key);
    preview();
    record();
  }

  function place(el,b) {
    Object.assign(el.style,{left:pct(b.x)+"%",top:pct(b.y)+"%",width:pct(b.w)+"%",height:pct(b.h)+"%"});
    if (sticker(b)) el.style.transform = "rotate("+b.angle+"deg)";
  }

  function outlines() {
    overlay.replaceChildren();
    design.blocks.forEach((b,i)=>{
      const item=add(overlay,"div","","lc-block");
      item.dataset.index=i;
      item.title=layerName(b,i);
      item.classList.toggle("lc-sticker",sticker(b));
      item.classList.toggle("lc-chosen",i===selected);
      place(item,b);
      if (i===selected) add(item,"i");
    });
  }

  overlay.onpointerdown = event => {
    const el=event.target.closest(".lc-block");
    if (!el || locked || drag || event.button!==0) return;
    event.preventDefault();
    const index=Number(el.dataset.index);
    const size=event.target.tagName==="I";
    selected=index;
    drag={id:event.pointerId,x:event.clientX,y:event.clientY,original:{...design.blocks[index]},size};
    overlay.setPointerCapture(event.pointerId);
    inspector(tab==="fx" && isText(design.blocks[index]) ? "fx" : "blocks");
    outlines();
  };
  overlay.onpointermove = event => {
    if (!drag || drag.id!==event.pointerId) return;
    const b=design.blocks[selected];
    const W=paper.clientWidth, H=paper.clientHeight;
    const dx=(event.clientX-drag.x)/W, dy=(event.clientY-drag.y)/H;
    const outline=overlay.children[selected];
    if (sticker(b) && !drag.changed) {
      const ghost=add(outline,"img");
      ghost.alt="";
      ghost.src=b.png;
    }
    if (drag.size && sticker(b)) {
      // Project the drag onto the rotated diagonal, anchoring its upper-left corner.
      const {x,y,w,h,angle}=drag.original;
      const r=angle*Math.PI/180;
      const ax=w*W*Math.cos(r)-h*H*Math.sin(r);
      const ay=w*W*Math.sin(r)+h*H*Math.cos(r);
      const stretch=(dx*W*ax+dy*H*ay)/(ax*ax+ay*ay);
      const k=constrain(1+stretch,.001/Math.min(w,h),1.5/Math.max(w,h));
      b.x=constrain(x+(k-1)*(ax/W-w)/2,-1,1.5);
      b.y=constrain(y+(k-1)*(ay/H-h)/2,-1,1.5);
      b.w=constrain(k*w,.001,1.5);
      b.h=constrain(k*h,.001,1.5);
    } else if (drag.size) {
      b.w=constrain(drag.original.w+dx,.001,1.5);
      b.h=constrain(drag.original.h+dy,.001,1.5);
    } else {
      b.x=constrain(drag.original.x+dx,-1,1.5);
      b.y=constrain(drag.original.y+dy,-1,1.5);
    }
    place(outline,b);
    drag.changed=true;
    status.textContent="X "+pct(b.x)+"%  ·  Y "+pct(b.y)+"%  ·  "+pct(b.w)+" × "+pct(b.h)+"%";
  };
  overlay.onlostpointercapture = event => {
    if (drag?.id!==event.pointerId) return;
    if (drag.changed) changeDesign(true);
    drag=null;
  };

  function row(parent,label) {
    const group=add(parent,"label");
    add(group,"span",label);
    return group;
  }

  function numeric(parent,label,value,min,max,change) {
    const el=add(row(parent,label),"input");
    Object.assign(el,{type:"number",value,min,max,step:"any",required:true});
    el.oninput=()=>{if(el.validity.valid)change(el.valueAsNumber);};
    el.onblur=()=>{
      if (el.validity.valid) return;
      el.value=constrain(el.valueAsNumber || 0,min,max);
      change(el.valueAsNumber);
    };
    return el;
  }

  function field(parent,key,label) {
    const group=row(parent,label);
    let el;
    if (typeof values[key]==="boolean") {
      el=add(group,"input");
      el.type="checkbox";
      el.checked=values[key];
      el.oninput=()=>update(key,el.checked);
    } else if (typeof values[key]==="number") {
      group.remove();
      const spec=schema[key][1];
      el=numeric(parent,label,values[key],spec.min,spec.max,n=>update(key,n));
    } else if (Object.hasOwn(fields,key)) {
      el=add(group,"textarea");
      el.value=values[key];
      el.maxLength=512;
      el.placeholder="留空隐藏";
      el.oninput=()=>update(key,el.value);
    } else {
      el=select(group,label,options(key),values[key],v=>update(key,v));
    }
    el.disabled=connected(key);
    return el;
  }

  function ink(parent,label,value,change) {
    const el=add(row(parent,label),"input");
    el.type="color";
    el.value=value;
    el.oninput=()=>change(el.value);
    el.disabled=locked;
  }

  function inspector(which) {
    tab=which;
    for (const button of tabs.children) button.setAttribute("aria-pressed",String(button.dataset.tab===which));
    pane.replaceChildren();
    pane.scrollTop=0;
    if (which==="words") {
      for (const [key,title] of Object.entries(fields)) field(pane,key,title);
    } else if (which==="fx") {
      if (locked) return add(pane,"p","版式由上游提供，无法编辑字效。");
      const titles=design.blocks.map((b,i)=>[i,b]).filter(([,b])=>isText(b));
      if (!titles.length) return add(pane,"p","请先在图层中添加文字。");
      if (!isText(design.blocks[selected])) {
        selected=(titles.find(([,b])=>b.field==="masthead") ?? titles[0])[0];
      }
      const choices=Object.fromEntries(titles.map(([i,b])=>[i,layerName(b,i)+" · "+(b.text??values[b.field]??"").replaceAll("\n"," ").slice(0,15)]));
      select(pane,"字效图层",choices,selected,i=>{
        selected=Number(i);
        inspector("fx");
      }).className="lc-effects-select";
      outlines();
      const b=design.blocks[selected];
      treatments(pane,b.effects,(effect,input)=>{
        if (Object.keys(effect).length) b.effects=effect;
        else delete b.effects;
        changeDesign(false,input);
      },fxPrefs);
    } else if (which==="photo") {
      for (const [key,title] of Object.entries(faces)) field(pane,key,title);
      const paletteRow=add(pane,"div","","lc-row");
      for(const [key,title] of Object.entries(palette)) {
        ink(paletteRow,title,design[key],value=>{design[key]=value;changeDesign();});
      }
      const frame=add(pane,"div","","lc-row");
      field(frame,"framing","底图适配");
      field(frame,"ratio","画幅比例");
      const scale=add(pane,"div","","lc-row");
      field(scale,"zoom","缩放");
      field(scale,"shift_x","横移");
      field(scale,"shift_y","纵移");
      const edition=add(pane,"div","","lc-row");
      field(edition,"seed","版式种子");
      field(edition,"barcode","显示条码");
      add(pane,"p","保存版式会记录图层和三种配色。底图、文案与字体由工作流提供。");
    } else {
      const layers=add(pane,"div","","lc-row");
      const layersByIndex=Object.fromEntries(design.blocks.map((b,i)=>[i,layerName(b,i)]));
      const menu=select(layers,"选择图层",{"-1":"选择图层",...layersByIndex},selected,index=>{
        selected=Number(index);
        inspector("blocks");
        outlines();
      });
      menu.disabled=locked;
      const push=part=>{
        create.value="";
        if (part==="sticker") return stickers.open();
        try { appendLayer(block(part)); }
        catch(error) { warning.textContent=error.message; }
      };
      const create=select(layers,"添加图层",{"":"添加图层…",...types},"",v=>{if(v)push(v);});
      create.disabled=locked || design.blocks.length>=40;
      const b=design.blocks[selected];
      if(!b) {
        add(pane,"p","点击画面上的线框选中图层，或从上方添加文字、贴纸、线条、色块及条码。");
        return;
      }
      const actions=add(pane,"div","","lc-row lc-layer-actions");
      const move=by=>{
        const dest=selected+by;
        [design.blocks[dest],design.blocks[selected]]=[b,design.blocks[dest]];
        selected=dest;
        changeDesign(true);
      };
      button(actions,"下移",()=>move(-1)).disabled=selected===0;
      button(actions,"上移",()=>move(1)).disabled=selected===design.blocks.length-1;
      button(actions,"复制",()=>{
        const copy={...b,y:constrain(b.y+.03,-1,1.5)};
        try { appendLayer(copy); }
        catch(error) { warning.textContent=error.message; }
      }).disabled=design.blocks.length>=40;
      button(actions,"删除",()=>{
        design.blocks.splice(selected,1);
        selected=-1;
        changeDesign(true);
      },"lc-remove");
      const change=(key,v,rebuild=false)=>{b[key]=v;changeDesign(rebuild);};
      if (sticker(b)) {
        const card=add(pane,"div","","lc-sticker-card");
        const icon=add(card,"img");
        icon.alt="";
        icon.src=b.png;
        const caption=add(card,"div");
        add(caption,"small",stickerKind(b.kind));
        add(caption,"strong",b.label).title=b.label;
      }
      if(Object.hasOwn(fields,b.field)) field(pane,b.field,fields[b.field]);
      if(b.field==="literal") {
        const txt=add(row(pane,"自由文字"),"textarea");
        txt.maxLength=512;
        txt.value=b.text;
        txt.oninput=()=>change("text",txt.value);
      }
      for(const [x,y,a,z,min] of [["x","y","横向 %","纵向 %",-100],["w","h","宽度 %","高度 %",.1]]) {
        const dims=add(pane,"div","","lc-row");
        numeric(dims,a,pct(b[x]),min,150,v=>change(x,v/100));
        numeric(dims,z,pct(b[y]),min,150,v=>change(y,v/100));
      }
      if (sticker(b)) {
        const params=add(pane,"div","","lc-row");
        numeric(params,"旋转 °",b.angle,-180,180,v=>change("angle",v));
        numeric(params,"不透明度 %",pct(b.opacity),0,100,v=>change("opacity",v/100));
      } else if (b.field !== "code") {
        const tones=add(pane,"div","","lc-row");
        select(row(tones,"颜色"),"颜色",{...palette,other:"指定颜色"},hex(b.color)?"other":b.color,
          v=>change("color",v==="other"?design[b.color]:v,true));
        if(hex(b.color)) ink(tones,"指定颜色",b.color,c=>change("color",c));
      } else {
        field(pane, "barcode", "显示装饰条码");
      }
      const hasText = isText(b);
      if(hasText) {
        const line=add(pane,"div","","lc-row");
        select(row(line,"字体"),"字体",faces,b.face,v=>change("face",v));
        select(row(line,"对齐"),"对齐",{left:"居左",center:"居中",right:"居右"},b.align,v=>change("align",v));
        const metrics=add(pane,"div","","lc-row");
        numeric(metrics,"字距 em",b.tracking,-.15,1,v=>change("tracking",v));
        numeric(metrics,"旋转 °",b.angle,-180,180,v=>change("angle",v));
      }
      if (!hasText && !sticker(b)) numeric(pane,"旋转 °",b.angle,-180,180,v=>change("angle",v));
      const toggles=add(pane,"div","","lc-row");
      const finish=hasText ? add(pane,"div","","lc-row") : null;
      for (const [key,title,group] of [["behind","置于主体后",toggles],["stretch","拉伸铺满",hasText && toggles],
                                     ["metal","金属箔质感",finish],["shadow","柔和投影",finish]]) {
        if (!group) continue;
        const check=add(row(group,title),"input");
        check.type="checkbox";
        check.checked=b[key];
        check.oninput=()=>change(key,check.checked);
      }
      if (sticker(b)) add(pane,"p","拖右下角等比缩放。手动改宽高时，贴纸会在框内等比居中。");
    }
  }

  function payload() {
    const data={...values};
    data.template_json=values.layout===custom ? JSON.stringify(checkTemplate({...design,name:templateName()})) : "";
    return data;
  }

  function preview() {
    warning.textContent="";
    clearTimeout(timer);
    request?.abort();
    outlines();
    status.textContent="正在试排…";
    const {signal}=request=new AbortController();
    timer=setTimeout(async()=>{
      try {
        const data=payload();
        if (photo) data.photo=photo.data;
        const response=await api.fetchApi("/loulan-art/cover-proof",{
          method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),signal,
        });
        if(!response.ok)throw Error((await response.text()).slice(0,140));
        const dimensions=JSON.parse(response.headers.get("X-Loulan-Cover"));
        const image=await response.blob();
        if(signal.aborted || !dialog.open)return;
        if (values.layout===random && names.length>1 && names[dimensions.index]===avoidRepeat) {
          values.seed = Math.floor(Math.random()*2**32);
          inspector(tab);
          preview();
          return;
        }
        avoidRepeat=null;
        ratio=dimensions.width/dimensions.height;
        fit();
        if(url)URL.revokeObjectURL(url);
        screen.src=url=URL.createObjectURL(image);
        screen.hidden=false;
        if(values.layout===random && names[dimensions.index]) {
          design=checkTemplate(presets[names[dimensions.index]]);
          outlines();
          if(tab==="blocks" || tab==="fx")inspector(tab);
          if(tab==="photo") {
            const colors=pane.querySelectorAll('input[type=color]');
            Object.keys(palette).forEach((k,i)=>{colors[i].value=design[k];});
          }
          record.resolve();
        }
        status.textContent=dimensions.width+" × "+dimensions.height+"  /  "+design.name;
      }catch(error){
        if(!signal.aborted) {
          screen.hidden=true;
          status.textContent=error.message;
        }
      }
    },150);
  }

  function apply() {
    let data;
    try { data=payload(); }
    catch(error) { warning.textContent=error.message; return; }
    const graph=node.graph;
    graph?.beforeChange?.();
    try {
      for(const key of changed) {
        const w=widget(node,key);
        if(!w || connected(key))continue;
        w.value=data[key];
        if(!w.component)w.callback?.call(w,data[key],app.canvas,node);
      }
    } finally {
      graph?.afterChange?.();
      graph?.change?.();
      node.setDirtyCanvas?.(true,true);
      dialog.close();
    }
  }

  // Effects are replaced atomically. Images and immutable settings can be shared across steps.
  const copyDesign = item => ({...item,blocks:item.blocks.map(b=>({...b}))});
  record = editHistory(dialog,addSticker,()=>({
    values:{...values}, design:copyDesign(design), changed:[...changed], selected, tab,
    title:name.value, savedName, dirty, fxTab:fxPrefs.tab,
  }),state=>{
    const scroll=right.scrollTop;
    const editingEffect=tab==="fx" && isText(design.blocks[selected]) &&
      design.blocks[selected].field===state.design.blocks[selected]?.field &&
      design.blocks[selected].effects!==state.design.blocks[selected].effects;
    Object.assign(values,state.values);
    design=copyDesign(state.design);
    if(!editingEffect) selected=state.selected;
    savedName=state.savedName;
    dirty=state.dirty;
    name.value=state.title;
    if(!editingEffect) fxPrefs.tab=state.fxTab;
    changed.clear();
    state.changed.forEach(k=>changed.add(k));
    avoidRepeat=null;
    redrawLibrary();
    inspector(editingEffect?"fx":state.tab);
    right.scrollTop=scroll;
    preview();
  },()=>!!drag);
  dialog.addEventListener("keydown",event=>event.stopPropagation());
  dialog.onclose=()=>{
    clearTimeout(timer);
    request?.abort();
    if(url) URL.revokeObjectURL(url);
    resize.disconnect();
    dialog.remove();
  };
  dialog.showModal();
  redrawLibrary();
  inspector("photo");
  preview();
}

app.registerExtension({
  name:"loulan.art.cover",
  beforeRegisterNodeDef(_type,data) {
    if(data.name==="LoulanArtCover")schema=data.input.required;
  },
  nodeCreated(node) {
    if((node.comfyClass??node.type)!=="LoulanArtCover" || !schema)return;
    if(!document.querySelector("link[data-ll-cover]")) {
      const link=add(document.head,"link");
      link.rel="stylesheet";
      link.href=new URL("cover.css",import.meta.url).href;
      link.dataset.llCover="";
    }
    const btn=node.addWidget("button","封面工作室",null,()=>open(node).catch(error=>alert(error.message)),{serialize:false});
    btn.serialize=false;
  },
});
