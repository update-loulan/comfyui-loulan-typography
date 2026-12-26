import { checkSticker, pngArt } from "./stickers.js";

const css = document.createElement("link");
css.rel = "stylesheet";
css.href = new URL("treatments.css", import.meta.url).href;
document.head.append(css);

const unit = [[0,0],[1,0],[1,1],[0,1]];
const materials = ["原样","鎏金","拉丝银","幻彩","大理石","棉纸","外接贴图"];
const defaults = {
  material:"原样", mix:100, scale:100, depth:0, direction:45, side:"#825026",
  bevel:0, light:225, specular:0, glow:0, glow_color:"#FFCC66",
  shadow:0, shadow_blur:0, shadow_color:"#130D24B3",
};
const geometry = {corners:unit, arc:0, wave:0, waves:2, shear:0};
const ranges = {
  mix:["材质混合",0,100], scale:["纹理缩放",25,400], depth:["立体厚度",0,30,.1],
  direction:["延伸方向",0,360,1,"°"], bevel:["倒角宽度",0,10,.1], light:["光源方向",0,360,1,"°"],
  specular:["高光强度",0,100], glow:["外发光",0,20,.1], shadow:["投影距离",0,30,.1],
  shadow_blur:["投影模糊",0,20,.1], arc:["弧度",-1,1,.01], wave:["波幅",-1,1,.01],
  waves:["波数",1,6,1,""], shear:["倾斜",-1,1,.01],
};
const looks = [
  ["鎏金", {depth:7,direction:62,side:"#7F390F",bevel:2.4,specular:48,shadow:3,shadow_blur:3}],
  ["拉丝银", {depth:5,direction:125,side:"#385371",bevel:1.4,specular:60,light:246,shadow:4,shadow_blur:2}],
  ["幻彩", {depth:6,side:"#66308F",bevel:2,specular:55,glow:5,glow_color:"#856CFFC9"}],
  ["大理石", {depth:4,side:"#627893",bevel:1.6,specular:25,shadow:3,shadow_blur:3}],
  ["棉纸", {bevel:1,light:236,shadow:2.5,shadow_color:"#2E2019AF",shadow_blur:1}],
];

function validQuad(corners) {
  if (!Array.isArray(corners) || corners.length !== 4 || !corners.every(p =>
    Array.isArray(p) && p.length === 2 && p.every(n => Number.isFinite(n) && n >= -.5 && n <= 1.5))) return false;
  return corners.every(([x,y],i) => {
    const [ax,ay] = corners[(i+2)%4], [bx,by] = corners[(i+3)%4];
    return (bx-ax)*(y-by) - (by-ay)*(x-bx) >= .0001;
  });
}

export function checkEffects(data) {
  const object = obj => obj && typeof obj === "object" && !Array.isArray(obj);
  const bad = () => {throw Error("请检查文字变形、材质图和字效参数。");};
  if (!object(data) || Object.keys(data).some(k => !["finish","warp","texture"].includes(k))) bad();
  for (const [key,base] of [["finish",defaults],["warp",geometry]]) {
    if (!(key in data)) continue;
    if (!object(data[key])) bad();
    for (const [k,v] of Object.entries(data[key])) {
      if (!Object.hasOwn(base,k)) bad();
      if (k === "material") { if (!materials.includes(v)) bad(); }
      else if (k === "corners") { if (!validQuad(v)) bad(); }
      else if (Object.hasOwn(ranges,k)) {
        const [,lo,hi] = ranges[k];
        if (!Number.isFinite(v) || v<lo || v>hi || (k==="waves" && !Number.isInteger(v))) bad();
      } else if (typeof v !== "string" || !/^#[a-f\d]{6}([a-f\d]{2})?$/i.test(v)) bad();
    }
  }
  if (data.finish?.material === "外接贴图") {
    if (!checkSticker({kind:"png",label:"贴图",opacity:1,png:data.texture})) bad();
  } else if ("texture" in data) bad();
  return data;
}

function add(parent, tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}
function button(parent, text, action, cls) {
  const b = add(parent,"button",cls,text);
  b.type = "button";
  b.onclick = action;
  return b;
}

function quad(parent, initial, change) {
  let points = initial, dragging;
  const grid = add(parent,"div","ll-warp-grid");
  const canvas = add(grid,"canvas");
  canvas.width = 480;
  canvas.height = 268;
  const ctx = canvas.getContext("2d");
  const draw = () => {
    ctx.clearRect(0,0,480,268);
    ctx.setLineDash([6,6]);
    ctx.strokeStyle="#8590a4";
    ctx.lineWidth=1;
    ctx.strokeRect(120,67,240,134);
    ctx.setLineDash([]);
    ctx.strokeStyle="#ffcc83";
    ctx.fillStyle="rgba(250,197,120,.10)";
    ctx.lineWidth=2.5;
    ctx.beginPath();
    points.forEach(([x,y],i) => {
      const a=(x+.5)*240, b=(y+.5)*134;
      ctx.lineTo(a,b);
      grips[i].style.left=a/4.8+"%";
      grips[i].style.top=b/2.68+"%";
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle="rgba(250,197,120,.42)";
    ctx.lineWidth=1;
    function along(i,j,t) {
      const [x,y]=points[i],[a,b]=points[j];
      return [(x+(a-x)*t+.5)*240,(y+(b-y)*t+.5)*134];
    }
    for (const t of [.25,.5,.75]) {
      ctx.beginPath();
      ctx.moveTo(...along(0,1,t)); ctx.lineTo(...along(3,2,t));
      ctx.moveTo(...along(0,3,t)); ctx.lineTo(...along(1,2,t));
      ctx.stroke();
    }
  };
  const adjust = (i,x,y) => {
    const limit = n => Math.min(1.5,Math.max(-.5,+n.toFixed(3)));
    const next=points.slice();
    next[i]=[limit(x),limit(y)];
    if (!validQuad(next)) return;
    points=next;
    draw();
    change(points,grid);
  };
  const grips=["左上","右上","右下","左下"].map((label,i)=>{
    const b=add(grid,"button");
    b.type="button";
    b.setAttribute("aria-label",label+"角点");
    b.title=label+"角 · 拖动或按方向键微调";
    b.onpointerdown=e=>{
      if(e.button!==0 || dragging) return;
      e.preventDefault();
      b.setPointerCapture(e.pointerId);
      dragging={id:e.pointerId,x:e.clientX,y:e.clientY,point:points[i]};
      grid.classList.add("is-dragging");
    };
    b.onpointermove=e=>{
      if(dragging?.id!==e.pointerId) return;
      const [x,y]=dragging.point;
      adjust(i,x+(e.clientX-dragging.x)*2/grid.clientWidth,y+(e.clientY-dragging.y)*2/grid.clientHeight);
    };
    b.onlostpointercapture=()=>{dragging=null;grid.classList.remove("is-dragging");};
    b.onkeydown=e=>{
      if(!e.key.startsWith("Arrow")) return;
      e.preventDefault();
      const [x,y]=points[i], d=e.shiftKey ? .1 : .01;
      adjust(i,x+d*((e.key==="ArrowRight")-(e.key==="ArrowLeft")),y+d*((e.key==="ArrowDown")-(e.key==="ArrowUp")));
    };
    return b;
  });
  draw();
}

function compact(values,base) {
  return Object.fromEntries(Object.entries(values).filter(([k,v]) =>
    k==="corners" ? JSON.stringify(v)!==JSON.stringify(unit) : v!==base[k]));
}

// A shared, per-text-layer inspector. Only non-default properties enter the workflow.
export function treatments(parent, source, change, prefs) {
  const root = add(parent,"div","ll-fx");
  let state;
  try {
    state = checkEffects(typeof source==="string" ? JSON.parse(source || "{}") : source ?? {});
  } catch {
    add(root,"p","ll-fx-warning","当前字效无法读取。可清空字效后重新编辑。");
    button(root,"清空字效",()=>{root.remove();change({});treatments(parent,{},change,prefs);});
    return;
  }
  let finish={...defaults,...state.finish}, warp={...geometry,...state.warp}, texture=state.texture;
  const top=add(root,"div","ll-fx-head");
  add(top,"b",null,"文字效果");
  button(top,"全部重置",()=>{finish={...defaults};warp={...geometry};texture=null;emit();render();});
  const labels=["材质与立体","光影","自由变形"];
  const tabs=add(root,"div","ll-fx-tabs");
  const pane=add(root,"div","ll-fx-content");
  const message=add(root,"p","ll-fx-warning");
  labels.forEach((label,i)=>button(tabs,label,()=>{prefs.tab=i;render();}));
  function emit(input) {
    const data={};
    const a=compact(finish,defaults), b=compact(warp,geometry);
    if (Object.keys(a).length) data.finish=a;
    if (Object.keys(b).length) data.warp=b;
    if (finish.material==="外接贴图") data.texture=texture;
    change(data,input);
  }
  function slider(key) {
    const [title,min,max,step=1,suffix="%"]=ranges[key];
    const data=Object.hasOwn(geometry,key)?warp:finish;
    const row=add(pane,"label","ll-fx-slider");
    add(row,"span",null,title);
    const input=add(row,"input");
    Object.assign(input,{type:"range",min,max,step,value:data[key]});
    input.setAttribute("aria-label",title);
    const out=add(row,"output");
    const sync=()=>{out.textContent=+(data[key]*(min===-1?100:1)).toFixed(1)+suffix;};
    input.oninput=()=>{data[key]=input.valueAsNumber;sync();emit(input);};
    input.ondblclick=()=>{
      input.value=(data===warp?geometry:defaults)[key];
      input.oninput();
    };
    sync();
  }
  function color(parent,key,title) {
    const label=add(parent,"label","ll-fx-color");
    add(label,"span",null,title);
    const el=add(label,"input");
    el.type="color";
    el.value=finish[key].slice(0,7);
    el.oninput=()=>{finish[key]=el.value+finish[key].slice(7);emit(el);};
  }
  function material() {
    const cards=add(pane,"div","ll-fx-looks");
    looks.forEach(([name,options],i)=>{
      const card=button(cards,name,()=>{
        finish={...defaults,...options,material:name};
        emit();render();
      });
      card.title="套用"+name+"字效，保留当前变形";
      const art=add(card,"i");
      art.style.backgroundPosition=(i*25)+"% center";
      card.prepend(art);
    });
    const row=add(pane,"div","ll-fx-row");
    const select=add(row,"select");
    select.setAttribute("aria-label","材质填充");
    for(const item of materials) select.add(new Option(item,item));
    select.value=finish.material;
    const file=add(pane,"input");
    file.type="file";
    file.accept="image/png,.png";
    file.hidden=true;
    const choose=button(row,finish.material==="外接贴图"?"更换 PNG":"导入 PNG",()=>file.click());
    if(finish.material==="外接贴图") add(choose,"img").src=texture;
    file.onchange=async()=>{
      if(!file.files[0]) return;
      try{
        const art=await pngArt(file.files[0]);
        if(!file.isConnected) return;
        texture=art.png;
        finish.material="外接贴图";
        emit();render();
      }catch(e){message.textContent=e.message;}
      finally{file.value="";}
    };
    select.onchange=()=>{
      if(select.value==="外接贴图" && !texture){select.value=finish.material;file.click();return;}
      finish.material=select.value;emit();render();
    };
    if(finish.material!=="原样"){slider("mix");slider("scale");}
    const group=add(pane,"div","ll-fx-head");
    add(group,"b",null,"立体字");
    color(group,"side","侧面");
    slider("depth");slider("direction");slider("bevel");
    add(pane,"p",null,"上方卡片一键套用整组字效。只换材质请用下拉菜单。");
  }
  function render() {
    const tab=prefs.tab??0;
    [...tabs.children].forEach((b,i)=>b.setAttribute("aria-pressed",String(i===tab)));
    message.textContent="";
    pane.replaceChildren();
    if(tab===0) material();
    if(tab===1){
      slider("light");slider("specular");slider("bevel");
      const colors=add(pane,"div","ll-fx-head");
      color(colors,"glow_color","发光色");
      color(colors,"shadow_color","投影色");
      slider("glow");slider("shadow");slider("shadow_blur");
      add(pane,"p",null,"角度从右侧顺时针计算。光源决定高光和投影方向。");
    }
    if(tab===2){
      const bar=add(pane,"div","ll-fx-head");
      add(bar,"b",null,"四角透视");
      button(bar,"复位四角",()=>{warp.corners=unit;emit();render();});
      quad(pane,warp.corners,(points,input)=>{warp.corners=points;emit(input);});
      add(pane,"p",null,"拖动四角调整透视，按方向键微调。");
      slider("arc");slider("shear");slider("wave");slider("waves");
    }
    const reset=button(pane,tab===2?"清除变形":"清除材质、立体与光影",()=>{
      if (tab===2) warp={...geometry};
      else {finish={...defaults};texture=null;}
      emit();render();
    },"ll-fx-clear");
    reset.title="恢复原文字样式中的对应效果";
  }
  render();
}
