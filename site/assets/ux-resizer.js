// 設計工作台：寬螢幕上，工作區和即時規格左右並排，中間的分隔線可以拖拉、也可以用鍵盤調整即時規格的寬度。
// 寬度有上下限，調好的寬度記在瀏覽器裡，下次打開還是一樣。螢幕不夠寬（上下排）時，分隔線不顯示。
export const MIN = 260;
export const MAX = 640;
const START = 340;
const STEP = 20;     // 方向鍵每按一次調整幾像素
const STORE = "bdd-dojo:ux-side-width";

export function mountResizer(root) {
  const grid = root.querySelector(".ux");
  const handle = root.querySelector(".ux-resizer");
  if (!grid || !handle) return;
  let width = START;

  function set(w, save = true) {
    width = Math.round(Math.min(MAX, Math.max(MIN, w)));
    grid.style.setProperty("--ux-side-width", `${width}px`);
    handle.setAttribute("aria-valuenow", String(width));
    handle.setAttribute("aria-valuetext", `${width} 像素`);
    if (save) {
      try { localStorage.setItem(STORE, String(width)); } catch { /* 存不了也能繼續用 */ }
    }
  }

  handle.setAttribute("aria-valuemin", String(MIN));
  handle.setAttribute("aria-valuemax", String(MAX));
  let saved = NaN;
  try { saved = Number(localStorage.getItem(STORE)); } catch { /* 讀不到就用預設寬度 */ }
  set(Number.isFinite(saved) && saved > 0 ? saved : START, false);

  // 拖拉：往左拖，即時規格變寬；往右拖，變窄
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const x0 = e.clientX;
    const w0 = width;
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    const move = (ev) => set(w0 - (ev.clientX - x0), false);
    const up = () => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
      handle.classList.remove("dragging");
      set(width);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });

  // 鍵盤：← 變寬、→ 變窄（跟拖拉的方向一樣），Home 最窄、End 最寬
  handle.addEventListener("keydown", (e) => {
    const next = { ArrowLeft: width + STEP, ArrowRight: width - STEP, Home: MIN, End: MAX }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    set(next);
  });
}
