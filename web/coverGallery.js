import { api } from "../../scripts/api.js";

function add(parent, tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}

function button(parent, cls, text, action) {
  const el = add(parent,"button",cls,text);
  el.type = "button";
  el.onclick = action;
  return el;
}

function picture(parent, lazy) {
  const frame = add(parent,"div","lc-gallery-frame");
  const image = add(frame,"img");
  image.alt = "";
  image.draggable = false;
  image.decoding = "async";
  if (lazy) image.loading = "lazy";
  image.onerror = ()=>frame.classList.add("lc-unavailable");
  image.onload = ()=>frame.classList.remove("lc-unavailable");
  return image;
}

// This dialog only stages a selection. The studio owns all edits and undo steps.
export function openCoverGallery({dialog,names,current,locked,choose}) {
  const panel = add(document.body,"dialog","lc-gallery");
  panel.setAttribute("aria-label","封面图库");
  const request = new AbortController();
  const head = add(panel,"div","lc-gallery-head");
  add(head,"strong","","封面图库");
  const count = add(head,"output");
  count.setAttribute("aria-live","polite");
  const close = ()=>panel.close();
  button(head,"lc-gallery-close","×",close).setAttribute("aria-label","关闭图库");

  const filters = add(panel,"div","lc-gallery-filters");
  const search = add(filters,"input","lc-gallery-search");
  search.type = "search";
  search.placeholder = "搜索版式名称或编号";
  search.setAttribute("aria-label",search.placeholder);
  search.autofocus = true;
  const group = add(filters,"select","lc-gallery-group");
  group.setAttribute("aria-label","版式分类");
  group.add(new Option("全部分类",""));
  const shots = add(filters,"div","lc-gallery-shots");
  shots.setAttribute("role","group");
  shots.setAttribute("aria-label","景别");
  const random = button(filters,"lc-gallery-random","结果内随机",()=>{
    const others = visible.filter(item=>item!==selected);
    select(others[Math.floor(Math.random()*others.length)] || selected);
  });
  random.disabled = true;

  const body = add(panel,"div","lc-gallery-body");
  const grid = add(body,"div","lc-gallery-grid");
  grid.setAttribute("role","group");
  grid.setAttribute("aria-label","封面版式");
  const message = add(grid,"div","lc-gallery-message");
  const hint = add(message,"p","","正在读取封面图库…");
  const reset = button(message,"lc-gallery-reset","清除筛选",()=>{
    search.value = group.value = shot = "";
    filter();
    search.focus();
  });
  reset.hidden = true;

  const detail = add(body,"div","lc-gallery-detail");
  const preview = picture(detail,false);
  const summary = add(detail,"div","lc-gallery-summary");
  summary.setAttribute("aria-live","polite");
  const title = add(summary,"strong");
  const meta = add(summary,"small");
  const label = add(detail,"label","lc-gallery-option");
  const sample = add(label,"input","lc-gallery-sample");
  sample.type = "checkbox";
  sample.disabled = locked;
  add(label,"span","","同时套用示例文案和字体");
  const advice = add(detail,"p","lc-gallery-advice",locked
    ? "版式由上游提供，仅可浏览。"
    : "示例使用 3:4 铺满裁切。保留当前底图和裁切设置，跳过已连线字段与缺失字体。");
  const apply = button(detail,"lc-gallery-apply",locked ? "仅可浏览" : "选用版式",()=>{
    if (!selected || locked || !dialog.open) return;
    try {
      if (choose(selected.name,sample.checked ? selected.copy : null)) close();
    } catch(error) {
      advice.textContent = error.message;
    }
  });
  apply.disabled = true;

  let selected, shot = "", visible = [];
  const all = [];
  for (const key of ["","全身","半身","特写"]) {
    button(shots,"",key || "全部",()=>{ shot = key; filter(); }).dataset.shot = key;
  }
  function select(item, focus=false) {
    if (selected) {
      selected.card.setAttribute("aria-pressed","false");
      selected.card.tabIndex = -1;
    }
    selected = item;
    apply.disabled = !item || locked;
    sample.disabled = locked || !item?.copy;
    detail.classList.toggle("lc-gallery-empty",!item);
    if (!item) {
      preview.removeAttribute("src");
      title.textContent = meta.textContent = "";
      return;
    }
    item.card.setAttribute("aria-pressed","true");
    item.card.tabIndex = 0;
    title.textContent = item.number+"   "+item.name;
    meta.textContent = item.group+"   /   "+item.shot;
    preview.src = item.url;
    preview.alt = item.name+"封面大图";
    if (focus) item.card.focus({preventScroll:true});
    item.card.scrollIntoView({block:"nearest",inline:"nearest"});
  }
  function filter() {
    if (!all.length) return;
    const query = search.value.trim().normalize("NFKC").toLowerCase().replace(/^#\s*/,"");
    const id = /^\d+$/.test(query) ? Number(query) : null;
    for (const b of shots.children) b.setAttribute("aria-pressed",String(b.dataset.shot===shot));
    visible = all.filter(item=>{
      item.card.hidden = Boolean(
        (group.value && item.group!==group.value) || (shot && item.shot!==shot) ||
        (query && !item.name.toLowerCase().includes(query) && item.id!==id)
      );
      return !item.card.hidden;
    });
    count.textContent = visible.length+" / "+all.length+" 套";
    message.hidden = visible.length>0;
    hint.textContent = "没有符合条件的版式";
    reset.hidden = false;
    random.disabled = visible.length < 2;
    select(visible.includes(selected) ? selected : visible[0]);
  }

  search.oninput = group.onchange = filter;
  panel.onkeydown = event=>{
    event.stopPropagation();
    if (event.isComposing) return;
    if (event.key==="Escape") {
      event.preventDefault();
      return close();
    }
    if (!selected) return;
    if (event.target===search && event.key==="ArrowDown") {
      event.preventDefault();
      select(selected,true);
      return;
    }
    if (!grid.contains(event.target)) return;
    if (event.key==="Enter") {
      event.preventDefault();
      return apply.click();
    }
    const i = visible.indexOf(selected);
    const columns = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
    const target = {ArrowUp:i-columns,ArrowDown:i+columns,ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:visible.length-1};
    if (Object.hasOwn(target,event.key)) {
      event.preventDefault();
      if (visible[target[event.key]]) select(visible[target[event.key]],true);
    }
  };
  dialog.addEventListener("close",close,{once:true});
  const resize = new ResizeObserver(()=>{
    selected?.card.scrollIntoView({block:"nearest",inline:"nearest"});
  });
  panel.onclose = ()=>{
    resize.disconnect();
    request.abort();
    dialog.removeEventListener("close",close);
    panel.remove();
  };
  panel.showModal();
  resize.observe(grid);
  select(null);

  async function load() {
    const response = await api.fetchApi("/loulan-art/cover-catalog",{signal:request.signal});
    if (!response.ok) throw Error();
    const catalog = await response.json();
    if (!panel.open || !dialog.open) return;
    const groups = new Set();
    for (const name of names) {
      const entry = catalog?.[name];
      if (!Number.isInteger(entry?.id) || entry.id<1 || entry.id>999) continue;
      const number = String(entry.id).padStart(3,"0");
      const url = new URL("./portraits/"+number+".webp",import.meta.url).href;
      const item = { ...entry, name, number, url };
      groups.add(item.group);
      all.push(item);
    }
    if (!all.length) throw Error();
    for (const key of groups) group.add(new Option(key,key));
    for (const item of all.sort((a,b)=>a.id-b.id)) {
      const card = item.card = button(grid,"lc-gallery-card","",()=>select(item));
      card.tabIndex = -1;
      card.dataset.id = item.number;
      card.setAttribute("aria-pressed","false");
      card.setAttribute("aria-label",[item.number,item.name,item.group,item.shot].join(" "));
      if (item.name===current) {
        card.setAttribute("aria-current","true");
        selected = item;
      }
      picture(card,true).src = item.url;
      const caption = add(card,"div","lc-gallery-caption");
      add(caption,"small","",item.number);
      add(caption,"strong","",item.name);
      add(caption,"span","",item.shot);
      card.ondblclick = ()=>apply.click();
    }
    filter();
  }
  load().catch(()=>{
    if (!panel.open) return;
    hint.textContent = "无法读取封面图库，请刷新页面后重试。仍可在工作室左侧切换内置版式。";
    reset.hidden = true;
  });
}
