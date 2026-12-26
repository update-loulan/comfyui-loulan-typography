// Editor-local snapshots. The host graph only gets one change when Apply is clicked.
export function editHistory(dialog, before, snapshot, restore, busy) {
  const stack = [snapshot()];
  let index = 0, pending = false, restoring = false, batch, last, time = 0;
  const bar = document.createElement("div");
  bar.className = "ll-history";
  before.before(bar);
  const action = (label, key, step) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.setAttribute("aria-label", label.slice(2));
    button.title = label.slice(2) + "   Ctrl+" + key;
    button.onclick = () => move(step);
    bar.append(button);
    return button;
  };
  const undo = action("↶ 撤销","Z",-1);
  const redo = action("↷ 重做","Y",1);
  function refresh() {
    undo.disabled = index === 0;
    redo.disabled = index === stack.length - 1;
  }
  function commit() {
    if (!pending) return;
    pending = false;
    stack.length = index + 1;
    const now = performance.now();
    const continuous = batch && batch === last &&
      (batch.matches(":active,.is-dragging") || now-time < 750);
    if (continuous && index > 0) stack[index] = snapshot();
    else {
      stack.push(snapshot());
      if (stack.length > 51) stack.shift();
      index = stack.length-1;
    }
    last = batch;
    time = now;
    refresh();
  }
  function record(source) {
    if (restoring) return;
    const input = source ?? document.activeElement;
    batch = dialog.contains(input) && input.matches("textarea, input:is([type=text], [type=number], [type=range], [type=color], :not([type])), .ll-warp-grid") ? input : null;
    if (!pending) queueMicrotask(commit);
    pending = true;
  }
  function move(step) {
    if (busy?.() || dialog.querySelector(".ll-warp-grid.is-dragging")) return;
    commit();
    const target = index + step;
    if (target < 0 || target >= stack.length) return;
    last = null;
    restoring = true;
    try {
      restore(stack[target]);
      index = target;
    } finally {
      restoring = false;
      refresh();
    }
  }
  // Each new pointer gesture starts a step, even on the same slider.
  dialog.addEventListener("pointerdown", () => {last = null;}, true);
  // An inspector rebuild can remove the focused control and return keyboard
  // focus to body. Keep shortcuts local to the topmost editor in either case.
  const keydown = event => {
    if (event.isComposing || !(event.ctrlKey || event.metaKey) || event.altKey) return;
    const key = event.key.toLowerCase();
    if (key !== "z" && key !== "y") return;
    if (!dialog.open || [...document.querySelectorAll("dialog[open]")].at(-1) !== dialog) return;
    if (event.target !== document.body && event.target !== document && !dialog.contains(event.target)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    move(key === "y" || event.shiftKey ? 1 : -1);
  };
  window.addEventListener("keydown",keydown,true);
  dialog.addEventListener("close",()=>window.removeEventListener("keydown",keydown,true),{once:true});
  refresh();
  // A random cover's final layout and seed arrive after its edit was recorded.
  record.resolve = () => { if (!pending && !restoring) stack[index]=snapshot(); };
  return record;
}
