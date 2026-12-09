// 第 1 章：拖拉式「設計使用體驗」工作台。
// 把元件拖進手機畫面、為每個畫面設計五種狀態、把按鈕拉到目的地串起流程；
// 自動產生文案表、UX 檢查與中文畫面規格（Gherkin 草稿）。內容只存在這台電腦的瀏覽器裡。

import { TYPES, TAGS, guessType, kindsOf, key, tagOf, noteOf as situationNote, checkName, checkMessage, badExample, defaultChecks, ownCheck, checkSentences, EXAMPLES, placeholderOf, trialValue, runTrial } from "./ux-situations.js";

const STORE = "bdd-dojo:ux-design";
const MODE_STORE = "bdd-dojo:ux-mode";
const STEP_STORE = "bdd-dojo:ux-step";

// 引導模式：一次只做一件事
const GUIDE_STEPS = [
  { name: "有哪些畫面", hint: "每個畫面是使用者會看到的一頁。先列出這個功能需要的 2～4 個畫面，例如「新增支出」「本月支出」。" },
  { name: "每個畫面放什麼", hint: "一次看一個畫面，先放「一切順利時」會看到的東西：標題、輸入框、按鈕。按鈕要去哪裡，下一步再設定。" },
  { name: "按鈕通到哪裡", hint: "每個按鈕按下去，會到哪個畫面？選好之後，下面的流程會跟著列出來。" },
  { name: "出狀況時怎麼辦", hint: "真實使用時不會永遠順利。一次回答一個問題；這個畫面不會遇到的情況，可以直接跳過。" },
  { name: "檢查與下載", hint: "看看還有沒有漏掉的地方，然後下載設計檔和畫面規格，交給 AI。" },
];
const GUIDE_STATES = ["空的", "載入中", "錯誤", "成功"];
const GUIDE_QUESTION = {
  空的: (n) => `「${n}」還沒有任何資料時（例如第一次使用），要給使用者看什麼？`,
  載入中: (n) => `「${n}」正在讀取或儲存時，要怎麼讓使用者知道系統有在動？`,
  錯誤: (n) => `「${n}」出錯時（輸入錯了、網路斷了），要怎麼說明原因、下一步怎麼做？`,
  成功: (n) => `「${n}」完成之後，要怎麼讓使用者知道做好了、接下來可以做什麼？`,
};
export const STATES = ["正常", "空的", "載入中", "錯誤", "成功"];
const STATE_HINT = {
  正常: "資料都在、一切順利時",
  空的: "還沒有任何資料時（例如第一次使用）",
  載入中: "等待資料或儲存時",
  錯誤: "輸入有誤、或系統出問題時",
  成功: "動作完成之後",
};
const STATE_TITLE = { 空的: "還沒有資料時", 載入中: "載入中", 錯誤: "出錯時", 成功: "成功時" };
const STATE_GIVEN = {
  空的: "還沒有任何資料",
  載入中: "資料還在載入",
  錯誤: "發生錯誤",
  成功: "動作已經完成",
};

export const PARTS = {
  title: { label: "標題", text: "標題", noun: "標題" },
  text: { label: "文字", text: "說明文字", noun: "文字" },
  input: { label: "輸入框", text: "欄位名稱", noun: "輸入框" },
  select: { label: "選單", text: "選項", noun: "選單" },
  button: { label: "按鈕", text: "按鈕", noun: "按鈕" },
  list: { label: "清單", text: "清單", noun: "清單" },
  message: { label: "提示訊息", text: "提示訊息", noun: "提示" },
  image: { label: "圖片", text: "圖片說明", noun: "圖片" },
};
const TONES = { info: "一般", success: "成功", error: "錯誤" };

let seq = 0;
const uid = (p) => `${p}${Date.now().toString(36)}${(seq++).toString(36)}`;

function part(type, extra = {}) {
  return { id: uid("c"), type, text: PARTS[type].text, ...extra };
}
function emptyStates() {
  return Object.fromEntries(STATES.map((s) => [s, []]));
}
export function newScreen(name) {
  return { id: uid("s"), name, states: emptyStates() };
}
export function blankDesign() {
  const s = newScreen("第一個畫面");
  return { v: 1, title: "我的功能", screens: [s], note: blankNote() };
}

// 筆記模式：要記下哪些東西（欄位）、要排除的狀況（檢查，照順序）、拿掉的狀況（之後可以放回）
export function blankNote() {
  return { fields: [], checks: [], removed: [] };
}

export function exampleDesign() {
  const add = newScreen("新增支出");
  const list = newScreen("本月支出");
  const t = (text) => part("title", { text });
  const msg = (text, tone) => part("message", { text, tone });
  const btn = (text, screen, state = "正常") => part("button", { text, to: { screen: screen.id, state } });
  const inp = (text, example) => part("input", { text, example });
  add.states.正常 = [t("新增一筆支出"), inp("項目", "午餐"), inp("金額", "120"), btn("儲存", add, "成功"), btn("看本月支出", list)];
  add.states.載入中 = [t("新增一筆支出"), msg("儲存中…", "info")];
  add.states.錯誤 = [t("新增一筆支出"), inp("項目", "午餐"), inp("金額", "0"), msg("金額要大於 0", "error"), btn("儲存", add, "成功")];
  add.states.成功 = [t("新增一筆支出"), msg("已記錄：午餐 120 元（餐飲）", "success"), btn("再記一筆", add)];
  list.states.正常 = [t("本月支出"), part("list", { text: "支出清單" }), part("text", { text: "本月合計" }), btn("新增一筆", add)];
  list.states.空的 = [t("本月支出"), part("text", { text: "這個月還沒有記錄，按下方按鈕新增第一筆" }), btn("新增一筆", add)];
  list.states.載入中 = [t("本月支出"), msg("載入中…", "info")];
  list.states.錯誤 = [t("本月支出"), msg("讀不到資料，請稍後再試", "error"), btn("重試", list)];
  const fields = [{ name: "品名", type: "text" }, { name: "單價", type: "num" }, { name: "數量", type: "int" }];
  const note = { fields, checks: fields.flatMap(defaultChecks), removed: [] };
  return { v: 1, title: "記帳：新增與查看支出", screens: [add, list], note };
}

// 引導模式第 4 步的「建議的內容」：從這個畫面「正常」時的樣子改出來，使用者再改成自己的話
export function suggestState(screen, state) {
  const normal = screen.states.正常;
  const copy = (c) => ({ ...c, id: uid("c") });
  const titles = normal.filter((c) => c.type === "title").map(copy);
  const firstButton = normal.filter((c) => c.type === "button").slice(0, 1).map(copy);
  const msg = (text, tone) => part("message", { text, tone });
  switch (state) {
    case "空的": return [...titles, msg("這裡還沒有資料，按下方按鈕新增第一筆", "info"), ...firstButton];
    case "載入中": return [...titles, msg("載入中…", "info")];
    case "錯誤": {
      const parts = normal.map(copy);
      const at = parts.findIndex((c) => c.type === "button");
      parts.splice(at < 0 ? parts.length : at, 0, msg("出了點問題，請檢查後再試一次", "error"));
      return parts;
    }
    default: return [...titles, msg("已完成", "success"), ...firstButton];
  }
}

// ---------- 由設計產生的東西（純函式，方便測試） ----------

function screenById(design, id) {
  return design.screens.find((s) => s.id === id);
}

function seeLine(c) {
  const text = (c.text || "").trim();
  switch (c.type) {
    case "title":
    case "text":
      return `看到「${text}」`;
    case "message":
      return `看到${c.tone === "error" ? "錯誤" : c.tone === "success" ? "成功" : ""}提示「${text}」`;
    default:
      return `看到${PARTS[c.type].noun}「${text}」`;
  }
}

export function copyTable(design) {
  const rows = [];
  for (const s of design.screens) {
    for (const st of STATES) {
      for (const c of s.states[st]) {
        rows.push({ screen: s.name, state: st, part: PARTS[c.type].label, text: c.text || "" });
        if (c.type === "input" && c.example) rows.push({ screen: s.name, state: st, part: "輸入範例", text: c.example });
      }
    }
  }
  return rows;
}

export function triggersOf(design, screenId, state) {
  const out = [];
  for (const s of design.screens) {
    for (const st of STATES) {
      for (const c of s.states[st]) {
        if (c.type === "button" && c.to && c.to.screen === screenId && c.to.state === state) out.push({ from: s, state: st, button: c });
      }
    }
  }
  return out;
}

export function checkDesign(design) {
  const issues = [];
  const first = design.screens[0];
  for (const s of design.screens) {
    const normal = s.states.正常;
    if (!normal.length) issues.push({ level: "fail", msg: `「${s.name}」的「正常」狀態是空的，先放上這個畫面平常會看到的東西。` });
    const hasInput = normal.some((c) => c.type === "input" || c.type === "select");
    const hasList = normal.some((c) => c.type === "list");
    if (hasInput && !s.states.錯誤.some((c) => c.type === "message"))
      issues.push({ level: "fail", msg: `「${s.name}」有輸入框，但「錯誤」狀態沒有提示訊息：輸入錯了，使用者會看到什麼？` });
    if (hasList && !s.states.空的.length)
      issues.push({ level: "fail", msg: `「${s.name}」有清單，但沒有設計「空的」狀態：第一次使用、還沒有資料時，畫面長怎樣？` });
    if (!s.states.錯誤.length && !hasInput)
      issues.push({ level: "hint", msg: `「${s.name}」沒有設計「錯誤」狀態：網路斷線或讀不到資料時要顯示什麼？` });
    for (const st of STATES) {
      for (const c of s.states[st]) {
        if (c.type === "button" && !c.to) issues.push({ level: "fail", msg: `「${s.name}」（${st}）的按鈕「${c.text}」還沒設定按下去會到哪裡。` });
        if (c.type === "button" && c.to && !screenById(design, c.to.screen)) issues.push({ level: "fail", msg: `「${s.name}」的按鈕「${c.text}」指向一個已經刪掉的畫面。` });
        if (c.type === "input" && !c.example && st === "正常") issues.push({ level: "hint", msg: `「${s.name}」的輸入框「${c.text}」沒有範例輸入；有範例，產生的規格才寫得出實際的值。` });
        if ((c.text || "").trim() === PARTS[c.type].text) issues.push({ level: "hint", msg: `「${s.name}」（${st}）還有預設文字「${c.text}」，換成使用者真的會看到的字。` });
      }
    }
    if (s !== first && !triggersOf(design, s.id, "正常").length && !STATES.some((st) => triggersOf(design, s.id, st).length))
      issues.push({ level: "fail", msg: `沒有任何按鈕可以到「${s.name}」：使用者要怎麼進來？` });
  }
  return issues;
}

export function featureText(design) {
  const L = [
    "# language: zh-TW",
    "# 由「設計使用體驗」工作台產生的畫面規格草稿。",
    "# 請先檢查、改成你要的說法，再存成 specs/畫面.feature 交給 AI（AI 會替每一句接上 E2E 步驟）。",
    "",
    `功能: ${design.title || "畫面與流程"}`,
    "",
  ];
  const sentence = (kw, text) => `    ${kw} ${text}`;
  for (const s of design.screens) {
    const normal = s.states.正常;
    if (normal.length) {
      L.push(`  場景: 打開「${s.name}」畫面`);
      L.push(sentence("當", `打開「${s.name}」畫面`));
      normal.forEach((c, i) => L.push(sentence(i === 0 ? "那麼" : "而且", seeLine(c))));
      L.push("");
    } else {
      // 還沒放東西的畫面也列出來（註解，不是場景），改名、調順序時才看得到變化
      L.push(`  # 「${s.name}」畫面還沒有內容：在「每個畫面放什麼」放了東西，這裡就會長出場景`);
      L.push("");
    }
    // 按鈕帶到別的畫面
    for (const c of normal) {
      if (c.type !== "button" || !c.to || c.to.screen === s.id) continue;
      const target = screenById(design, c.to.screen);
      if (!target) continue;
      L.push(`  場景: 從「${s.name}」按「${c.text}」`);
      L.push(sentence("假設", `在「${s.name}」畫面`));
      L.push(sentence("當", `按「${c.text}」`));
      L.push(sentence("那麼", `進到「${target.name}」畫面`));
      if (c.to.state !== "正常") L.push(sentence("而且", `畫面是「${c.to.state}」狀態`));
      L.push("");
    }
    // 其他狀態
    for (const st of STATES.slice(1)) {
      const parts = s.states[st];
      if (!parts.length) continue;
      const trigger = triggersOf(design, s.id, st).find((t) => t.from.id === s.id && t.state === "正常")
        || (st === "錯誤" ? { button: s.states.正常.find((c) => c.type === "button" && c.to && c.to.screen === s.id && c.to.state === "成功") } : null);
      const inputs = parts.filter((c) => c.type === "input" && c.example);
      L.push(`  場景: 「${s.name}」${STATE_TITLE[st]}`);
      L.push(sentence("假設", `在「${s.name}」畫面`));
      if (trigger && trigger.button && (st === "成功" || st === "錯誤")) {
        const fills = (inputs.length ? inputs : s.states.正常.filter((c) => c.type === "input" && c.example));
        fills.forEach((c, i) => L.push(sentence(i === 0 ? "當" : "而且", `在「${c.text}」輸入「${c.example}」`)));
        L.push(sentence(fills.length ? "而且" : "當", `按「${trigger.button.text}」`));
      } else {
        L.push(sentence("而且", STATE_GIVEN[st]));
      }
      parts.filter((c) => c.type !== "input").forEach((c, i) => L.push(sentence(i === 0 ? "那麼" : "而且", seeLine(c))));
      L.push("");
    }
  }
  const checks = (design.note || blankNote()).checks;
  if (checks.length) {
    // 筆記模式的檢查：照檢查清單的順序，每一項一個場景
    const form = design.screens.find((s) => s.states.正常.some((c) => c.type === "input" || c.type === "select"));
    const where = form ? ["假設", `在「${form.name}」畫面`] : ["假設", `打開「${design.title || "畫面與流程"}」`];
    L.push("  # 要排除的狀況（筆記模式的檢查清單，照順序）");
    L.push("");
    for (const c of checks) {
      L.push(`  場景: ${checkName(c)}`);
      checkSentences(c, where).forEach(([kw, text]) => L.push(sentence(kw, text)));
      L.push("");
    }
  }
  return L.join("\n").trimEnd() + "\n";
}

// 筆記模式的資料：欄位名稱不重複、類型認得；檢查要對得上欄位和類型
export function normalizeNote(n) {
  const note = n && typeof n === "object" ? n : {};
  const fields = [];
  for (const f of Array.isArray(note.fields) ? note.fields : []) {
    const name = String((f && f.name) || "").trim();
    if (!name || fields.some((x) => x.name === name)) continue;
    fields.push({ name, type: TYPES[f.type] ? f.type : "text" });
  }
  const seen = new Set();
  const clean = (list) => {
    const out = [];
    for (const c of Array.isArray(list) ? list : []) {
      if (!c || typeof c !== "object") continue;
      let x = null;
      if (c.kind === "own") {
        const name = String(c.name || "").trim();
        const field = fields.some((f) => f.name === c.field) ? c.field : "";
        if (name && String(c.msg || "").trim()) x = ownCheck(field, name, String(c.bad || ""), String(c.msg));
      } else if (fields.some((f) => f.name === c.field && kindsOf(f.type).includes(c.kind))) {
        x = { field: c.field, kind: c.kind };
      }
      if (x && !seen.has(key(x))) { seen.add(key(x)); out.push(x); }
    }
    return out;
  };
  const checks = clean(note.checks);
  // 舊版存的是「標成不需要」的代號（欄位|狀況），換成拿掉的狀況
  const old = (Array.isArray(note.dismissed) ? note.dismissed : []).map((k) => { const [field, kind] = String(k).split("|"); return { field, kind }; });
  const removed = clean([...(Array.isArray(note.removed) ? note.removed : []), ...old]);
  return { fields, checks, removed };
}

// ---------- 畫面 ----------

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}

function load() {
  try {
    const raw = localStorage.getItem(STORE);
    if (raw) return normalize(JSON.parse(raw));
  } catch { /* 讀不到就用空白設計 */ }
  return blankDesign();
}

export function normalize(d) {
  if (!d || !Array.isArray(d.screens)) throw new Error("不是設計檔");
  return {
    v: 1,
    title: String(d.title || "我的功能"),
    screens: d.screens.map((s) => ({
      id: String(s.id || uid("s")),
      name: String(s.name || "未命名畫面"),
      states: Object.fromEntries(STATES.map((st) => [st, ((s.states || {})[st] || [])
        .filter((c) => c && PARTS[c.type])
        .map((c) => ({ ...c, id: String(c.id || uid("c")), text: String(c.text ?? "") }))])),
    })),
    note: normalizeNote(d.note),
  };
}

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function mount(root) {
  let design = load();
  let savedMode = null;
  let savedStep = 1;
  try {
    savedMode = localStorage.getItem(MODE_STORE);
    // 引導做到第幾步也記住，重新整理後接著做；存的值不對就從第 1 步開始
    const n = Number(localStorage.getItem(STEP_STORE));
    if (Number.isInteger(n) && n >= 1 && n <= GUIDE_STEPS.length) savedStep = n;
  } catch { /* 讀不到就用預設 */ }
  const ui = { trial: { values: {}, ran: false, scene: "" }, active: {}, selected: null, tab: "check", mode: ["free", "note"].includes(savedMode) ? savedMode : "guide", step: savedStep, focus: null, q: 0 };
  // 即時規格：記住上一次的規格，比出這次多了、少了哪幾句
  const live = { lines: null, ops: [] };
  const $ = (sel) => root.querySelector(sel);
  const status = $(".ux-status");

  function save() {
    try { localStorage.setItem(STORE, JSON.stringify(design)); } catch { /* 存不了也能繼續用 */ }
  }
  function say(text) { status.textContent = text; }
  function activeOf(s) { return ui.active[s.id] || "正常"; }
  function find(id) {
    for (const s of design.screens) for (const st of STATES) {
      const i = s.states[st].findIndex((c) => c.id === id);
      if (i >= 0) return { screen: s, state: st, index: i, part: s.states[st][i] };
    }
    return null;
  }
  function targetScreen() {
    const sel = ui.selected && find(ui.selected);
    if (sel) return sel.screen;
    return design.screens[design.screens.length - 1];
  }
  function commit(msg) {
    save();
    render();
    if (msg) say(msg);
  }
  // 離開輸入框（change）時要重畫，但如果是因為「按了別的按鈕」才離開，
  // 立刻重畫會把那顆按鈕換掉，這一下就按不到。所以按住滑鼠期間先不畫，等放開、這一下按完再畫。
  // 如果這一下點的是另一個輸入框，重畫會把它換掉、游標跟著不見，接著打的字就沒進去：
  // 所以重畫前記下游標在第幾個輸入框、選到哪裡，重畫後放回同一個位置。
  let pointerDown = false;
  let renderPending = false;
  const FIELDS = "input, textarea, select";
  function renderKeepingFocus() {
    const el = document.activeElement;
    const fields = [...root.querySelectorAll(FIELDS)];
    const index = el && el.matches(FIELDS) ? fields.indexOf(el) : -1;
    const caret = index >= 0 && typeof el.selectionStart === "number" ? [el.selectionStart, el.selectionEnd] : null;
    render();
    if (index < 0) return;
    const again = root.querySelectorAll(FIELDS)[index];
    if (!again || again === document.activeElement) return;
    again.focus();
    if (caret && typeof again.setSelectionRange === "function") {
      try { again.setSelectionRange(...caret); } catch { /* 有些欄位不能設選取範圍 */ }
    }
  }
  // 等這一下按完再畫：「click」在放開的同一刻觸發，而且按鈕自己的動作已經做完，在這裡馬上重畫，
  // 才不會被接著按的鍵盤搶先（例如點完立刻全選、刪掉，重畫又把舊字放回去）。
  // 放開的地方跟按下去的不同時沒有 click，就由 pointerup 之後的計時器補畫。
  function flushRender() {
    pointerDown = false;
    if (renderPending) { renderPending = false; renderKeepingFocus(); }
  }
  document.addEventListener("pointerdown", () => { pointerDown = true; }, true);
  document.addEventListener("click", flushRender);
  document.addEventListener("pointerup", () => setTimeout(flushRender), true);
  function commitSoon(msg) {
    save();
    if (msg) say(msg);
    if (pointerDown) renderPending = true;
    else render();
  }

  // ---- 拖放 ----
  let drag = null;
  function startDrag(e, payload) {
    drag = payload;
    e.dataTransfer.effectAllowed = payload.kind === "link" ? "link" : "move";
    e.dataTransfer.setData("text/plain", payload.kind);
  }
  function dropIndex(list, y) {
    const items = [...list.querySelectorAll(":scope > .ux-part")];
    for (let i = 0; i < items.length; i++) {
      const r = items[i].getBoundingClientRect();
      if (y < r.top + r.height / 2) return i;
    }
    return items.length;
  }
  function clearMarks() {
    root.querySelectorAll(".ux-drop-here, .ux-link-target").forEach((el) => el.classList.remove("ux-drop-here", "ux-link-target"));
  }
  function insertPart(screen, state, index, p) {
    screen.states[state].splice(index, 0, p);
    ui.selected = p.id;
  }

  function onListDrop(e, screen, state, list) {
    e.preventDefault();
    clearMarks();
    if (!drag) return;
    if (drag.kind === "link") return linkTo(screen, state);
    const index = dropIndex(list, e.clientY);
    if (drag.kind === "new") {
      insertPart(screen, state, index, part(drag.type));
      commit(`已加入「${PARTS[drag.type].label}」到「${screen.name}」（${state}）`);
    } else if (drag.kind === "move") {
      const src = find(drag.id);
      if (!src) return;
      src.screen.states[src.state].splice(src.index, 1);
      const sameList = src.screen === screen && src.state === state;
      insertPart(screen, state, sameList && src.index < index ? index - 1 : index, src.part);
      commit(`已移動「${src.part.text}」`);
    }
    drag = null;
  }
  function linkTo(screen, state) {
    const src = drag && find(drag.id);
    drag = null;
    clearMarks();
    if (!src) return;
    src.part.to = { screen: screen.id, state };
    ui.selected = src.part.id;
    commit(`按鈕「${src.part.text}」→「${screen.name}」（${state}）`);
  }

  // ---- 元件 ----
  function partView(screen, state, c) {
    const selected = ui.selected === c.id;
    let body;
    switch (c.type) {
      case "title": body = h("div", { class: "ux-p-title", text: c.text }); break;
      case "text": body = h("div", { class: "ux-p-text", text: c.text }); break;
      case "input": body = h("div", { class: "ux-p-input" }, h("span", { text: c.text }), h("span", { class: "ux-p-field", text: c.example || " " })); break;
      case "select": body = h("div", { class: "ux-p-input" }, h("span", { text: c.text }), h("span", { class: "ux-p-field", text: "▾" })); break;
      case "button": body = h("div", { class: "ux-p-button", text: c.text }); break;
      case "list": body = h("div", { class: "ux-p-list" }, h("span", { text: c.text }), h("span", { class: "ux-p-row" }), h("span", { class: "ux-p-row" })); break;
      case "message": body = h("div", { class: `ux-p-msg ${c.tone || "info"}`, text: c.text }); break;
      case "image": body = h("div", { class: "ux-p-image", text: `🖼 ${c.text}` }); break;
    }
    const el = h("div", {
      class: `ux-part${selected ? " selected" : ""}`, draggable: "true", tabindex: "0", role: "button",
      "aria-pressed": selected ? "true" : "false",
      "aria-label": `${PARTS[c.type].label}：${c.text}`, "data-part": c.id,
      ondragstart: (e) => { e.stopPropagation(); startDrag(e, { kind: "move", id: c.id }); },
      onclick: () => { ui.selected = c.id; render(); },
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ui.selected = c.id; render(); } },
    }, body);
    if (c.type === "button") {
      const target = c.to && screenById(design, c.to.screen);
      el.append(h("span", {
        class: "ux-link-handle", draggable: "true", title: "拖到目的地畫面或狀態，設定按下去會到哪裡",
        "aria-hidden": "true", text: target ? `→ ${target.name}${c.to.state === "正常" ? "" : `（${c.to.state}）`}` : "⇢ 拖去連結",
        ondragstart: (e) => { e.stopPropagation(); startDrag(e, { kind: "link", id: c.id }); },
      }));
    }
    return el;
  }

  function screenView(s) {
    const state = activeOf(s);
    const list = h("div", {
      class: "ux-drop", "data-testid": `drop-${s.name}`, "aria-label": `${s.name}（${state}）的內容`,
      ondragover: (e) => { e.preventDefault(); clearMarks(); list.classList.add(drag && drag.kind === "link" ? "ux-link-target" : "ux-drop-here"); },
      ondragleave: () => list.classList.remove("ux-drop-here", "ux-link-target"),
      ondrop: (e) => onListDrop(e, s, state, list),
    }, s.states[state].map((c) => partView(s, state, c)));
    if (!s.states[state].length) list.append(h("p", { class: "ux-empty", text: `把元件拖到這裡：${STATE_HINT[state]}` }));
    const tabs = h("div", { class: "ux-tabs", role: "group", "aria-label": `${s.name} 的狀態` },
      STATES.map((st) => h("button", {
        type: "button", class: `ux-tab${st === state ? " on" : ""}`, "aria-pressed": st === state ? "true" : "false",
        "data-screen": s.id, "data-state": st, title: STATE_HINT[st],
        onclick: () => { ui.active[s.id] = st; render(); },
        ondragover: (e) => { if (drag && drag.kind === "link") { e.preventDefault(); clearMarks(); e.currentTarget.classList.add("ux-link-target"); } },
        ondrop: (e) => { e.preventDefault(); if (drag && drag.kind === "link") linkTo(s, st); },
      }, st, s.states[st].length ? h("small", { text: String(s.states[st].length) }) : null)));
    return h("section", { class: "ux-screen", "data-screen": s.id, "aria-label": `畫面：${s.name}` },
      h("input", {
        class: "ux-name", value: s.name, "aria-label": "畫面名稱",
        oninput: (e) => { const name = e.target.value.trim(); if (name) { s.name = name; save(); refreshOutputs(); } },
        onchange: (e) => { e.target.value = s.name; commitSoon("已改名"); },
      }),
      tabs,
      h("div", { class: "ux-phone" }, list),
      h("div", { class: "ux-screen-foot" },
        h("button", {
          type: "button", class: "ux-mini", text: `複製「正常」到${state === "正常" ? "其他空的狀態" : "這個狀態"}`,
          onclick: () => {
            const copy = (st) => { s.states[st] = s.states.正常.map((c) => ({ ...c, id: uid("c") })); };
            if (state === "正常") STATES.slice(1).filter((st) => !s.states[st].length).forEach(copy); else copy(state);
            commit("已複製，再把不一樣的地方改掉");
          },
        }),
        design.screens.length > 1 ? h("button", {
          type: "button", class: "ux-mini danger", text: "刪除畫面",
          onclick: () => {
            if (!confirm(`刪除「${s.name}」？`)) return;
            design.screens = design.screens.filter((x) => x !== s);
            commit(`已刪除「${s.name}」`);
          },
        }) : null));
  }

  function propsView() {
    const sel = ui.selected && find(ui.selected);
    if (!sel) return h("p", { class: "ux-muted", text: "點一下畫面裡的元件，就能在這裡改文字、設定按鈕要去哪裡。" });
    const c = sel.part;
    const field = (label, input) => h("label", { class: "ux-field" }, h("span", { text: label }), input);
    const textInput = (key, label) => field(label, h("input", {
      value: c[key] || "", "aria-label": label,
      oninput: (e) => { c[key] = e.target.value; save(); refreshOutputs(); const v = root.querySelector(`[data-part="${c.id}"]`); if (v) v.setAttribute("aria-label", `${PARTS[c.type].label}：${c.text}`); },
      onchange: () => commitSoon(),
    }));
    const box = [h("p", { class: "ux-muted", text: `${PARTS[c.type].label}・在「${sel.screen.name}」的「${sel.state}」狀態` })];
    box.push(textInput("text", c.type === "input" || c.type === "select" ? "欄位名稱" : c.type === "image" ? "圖片說明" : "文字"));
    if (c.type === "input") box.push(textInput("example", "範例輸入（產生規格時用）"));
    if (c.type === "message") {
      box.push(field("類型", h("select", { "aria-label": "提示類型", onchange: (e) => { c.tone = e.target.value; commit(); } },
        Object.entries(TONES).map(([v, t]) => h("option", { value: v, selected: (c.tone || "info") === v }, t)))));
    }
    if (c.type === "button") {
      const value = c.to ? `${c.to.screen}|${c.to.state}` : "";
      const opts = [h("option", { value: "", text: "（還沒設定）" })];
      for (const s of design.screens) for (const st of STATES) opts.push(h("option", { value: `${s.id}|${st}`, selected: value === `${s.id}|${st}`, text: `${s.name}（${st}）` }));
      box.push(field("按下去會到", h("select", {
        "aria-label": "按下去會到",
        onchange: (e) => { const [screen, state] = e.target.value.split("|"); c.to = screen ? { screen, state } : undefined; commit("已設定按鈕目的地"); },
      }, opts)));
    }
    const list = sel.screen.states[sel.state];
    const move = (d) => { const j = sel.index + d; if (j < 0 || j >= list.length) return; list.splice(sel.index, 1); list.splice(j, 0, c); commit(); };
    box.push(h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn", text: "↑ 上移", onclick: () => move(-1) }),
      h("button", { type: "button", class: "btn", text: "↓ 下移", onclick: () => move(1) }),
      h("button", { type: "button", class: "btn", text: "刪除", onclick: () => { list.splice(sel.index, 1); ui.selected = null; commit("已刪除元件"); } })));
    return h("div", {}, box);
  }

  function arrows() {
    const board = $(".ux-board");
    const svg = $(".ux-arrows");
    if (!board || !svg) return;
    svg.setAttribute("width", board.scrollWidth);
    svg.setAttribute("height", board.scrollHeight);
    svg.querySelectorAll("path").forEach((p) => p.remove());
    const base = board.getBoundingClientRect();
    const pos = (r) => ({ x: r.left - base.left + board.scrollLeft, y: r.top - base.top + board.scrollTop, w: r.width, h: r.height });
    let lane = 0;
    for (const s of design.screens) {
      const frame = root.querySelector(`.ux-screen[data-screen="${s.id}"] .ux-phone`);
      for (const c of s.states[activeOf(s)]) {
        if (c.type !== "button" || !c.to) continue;
        const from = root.querySelector(`[data-part="${c.id}"]`);
        const to = root.querySelector(`.ux-tab[data-screen="${c.to.screen}"][data-state="${c.to.state}"]`);
        if (!from || !to || !frame) continue;
        // 走直角線：從按鈕右邊出去，沿著畫面右側往上，在畫面上方的「走道」橫過去，再往下接到目的地的狀態標籤
        const a = pos(from.getBoundingClientRect());
        const f = pos(frame.getBoundingClientRect());
        const b = pos(to.getBoundingClientRect());
        const y1 = a.y + a.h / 2;
        const gutter = f.x + f.w + 12 + (lane % 4) * 6;
        const laneY = 10 + (lane % 5) * 8;
        const x2 = b.x + b.w / 2;
        lane += 1;
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        path.setAttribute("d", `M ${a.x + a.w} ${y1} H ${gutter} V ${laneY} H ${x2} V ${b.y - 3}`);
        path.setAttribute("marker-end", "url(#ux-arrowhead)");
        svg.append(path);
      }
    }
  }

  // 比對兩版規格（最長共同子序列）：留下的句子、新增的句子、拿掉的句子，照原本的順序排在一起
  function diffLines(a, b) {
    const n = a.length, m = b.length;
    const t = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) {
      t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    }
    const ops = [];
    let i = 0, j = 0;
    while (i < n || j < m) {
      if (i < n && j < m && a[i] === b[j]) { ops.push({ op: "same", text: b[j] }); i++; j++; }
      else if (i < n && (j === m || t[i + 1][j] >= t[i][j + 1])) { ops.push({ op: "removed", text: a[i] }); i++; }
      else { ops.push({ op: "added", text: b[j] }); j++; }
    }
    return ops;
  }

  function refreshLive() {
    const lines = featureText(design).trimEnd().split("\n");
    const diff = $(".ux-live-diff");
    if (!live.lines) {
      live.ops = lines.map((text) => ({ op: "same", text }));
      diff.textContent = live.note || "改一下設計，這裡會標出規格跟著變的句子。";
      live.note = null;
    } else if (lines.join("\n") !== live.lines.join("\n")) {
      live.ops = diffLines(live.lines, lines);
      const count = (op) => live.ops.filter((o) => o.op === op && o.text.trim()).length;
      const parts = [];
      if (count("added")) parts.push(`多了 ${count("added")} 句`);
      if (count("removed")) parts.push(`少了 ${count("removed")} 句`);
      diff.textContent = parts.length ? `剛才的修改：規格${parts.join("、")}` : "剛才的修改：只動到空行";
    }
    live.lines = lines;
    const sel = ui.selected && find(ui.selected);
    const mark = sel && sel.part.text ? `「${sel.part.text}」` : null;
    const pre = $(".ux-live-body");
    pre.innerHTML = "";
    // 試跑走到的場景：從「場景: 名稱」那一行，標到下一個空行
    const trialHead = ui.trial.scene ? `  場景: ${ui.trial.scene}` : null;
    let inTrial = false;
    for (const o of live.ops) {
      if (o.op === "removed" && !o.text.trim()) continue; // 被刪掉的空行不用顯示，不然會多出一行空白
      if (o.op !== "removed") inTrial = trialHead && (o.text === trialHead || (inTrial && o.text.trim() !== ""));
      const changed = o.op !== "same" && o.text.trim();
      const cls = [changed ? o.op : "", o.op !== "removed" && mark && o.text.includes(mark) ? "related" : "", inTrial && o.op !== "removed" ? "trial" : ""].filter(Boolean).join(" ");
      pre.append(h("span", cls ? { class: cls, text: o.text || " " } : { text: o.text || " " }));
    }
    const first = pre.querySelector(".removed, .added") || pre.querySelector(".related") || pre.querySelector(".trial");
    if (first) pre.scrollTop = Math.max(0, first.offsetTop - pre.clientHeight / 3);
  }

  function refreshOutputs() {
    refreshLive();
    const issues = checkDesign(design);
    const fails = issues.filter((i) => i.level === "fail").length;
    $(".ux-check-summary").textContent = issues.length
      ? `${fails} 個要處理、${issues.length - fails} 個建議`
      : "沒有發現問題";
    const out = $(".ux-out-body");
    out.innerHTML = "";
    if (ui.tab === "check") {
      out.append(h("ul", { "data-testid": "ux-checks" }, issues.length
        ? issues.map((i) => h("li", { class: i.level, text: `${i.level === "fail" ? "✗" : "△"} ${i.msg}` }))
        : h("li", { class: "pass", text: "✓ 每個畫面的狀態、按鈕的去處都想到了。接著找 3～5 個人試用看看。" })));
    } else if (ui.tab === "copy") {
      const rows = copyTable(design);
      out.append(h("table", { "data-testid": "ux-copy" },
        h("thead", {}, h("tr", {}, ["畫面", "狀態", "元件", "文字"].map((t) => h("th", { text: t })))),
        h("tbody", {}, rows.map((r) => h("tr", {}, [r.screen, r.state, r.part, r.text].map((t) => h("td", { text: t })))))));
    } else {
      out.append(h("pre", { class: "ux-feature", "data-testid": "ux-feature", tabindex: "0", role: "region", "aria-label": "畫面規格", text: featureText(design) }));
    }
    root.querySelectorAll(".ux-out-tab").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tab === ui.tab ? "true" : "false"));
  }

  function render() {
    $(".ux-title").value = design.title;
    const board = $(".ux-board-inner");
    board.innerHTML = "";
    design.screens.forEach((s) => board.append(screenView(s)));
    board.append(h("button", {
      type: "button", class: "ux-add-screen", text: "＋ 新增畫面",
      onclick: () => { design.screens.push(newScreen(`畫面 ${design.screens.length + 1}`)); commit("已新增畫面"); },
    }));
    renderGuide();
    renderNote();
    const props = $(".ux-props-body");
    props.innerHTML = "";
    props.append(propsView());
    refreshOutputs();
    requestAnimationFrame(arrows);
  }

  // ---- 引導模式 ----
  // 拖拉改順序：抓住左邊的把手，放到同一份清單的另一列上半部（放前面）或下半部（放後面）。
  // 手機和鍵盤用旁邊的 ↑ ↓ 按鈕。
  let rowDrag = null;
  function moveItem(list, from, to) {
    if (to < 0 || to >= list.length || to === from) return false;
    const [item] = list.splice(from, 1);
    list.splice(to, 0, item);
    return true;
  }
  function clearRowMarks() {
    root.querySelectorAll(".ux-row-before, .ux-row-after").forEach((el) => el.classList.remove("ux-row-before", "ux-row-after"));
  }
  function reorderable(row, list, index, msg) {
    const below = (e) => { const r = row.getBoundingClientRect(); return e.clientY > r.top + r.height / 2; };
    const grip = h("span", {
      class: "ux-grip", draggable: "true", title: "按住拖拉，改變順序", "aria-hidden": "true", text: "⠿",
      ondragstart: (e) => {
        rowDrag = { list, index };
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", "row");
        e.dataTransfer.setDragImage(row, 16, 16);
        row.classList.add("ux-dragging");
      },
      ondragend: () => { rowDrag = null; row.classList.remove("ux-dragging"); clearRowMarks(); },
    });
    row.addEventListener("dragover", (e) => {
      if (!rowDrag || rowDrag.list !== list) return;
      e.preventDefault();
      clearRowMarks();
      row.classList.add(below(e) ? "ux-row-after" : "ux-row-before");
    });
    row.addEventListener("drop", (e) => {
      if (!rowDrag || rowDrag.list !== list) return;
      e.preventDefault();
      const from = rowDrag.index;
      let to = below(e) ? index + 1 : index;
      if (to > from) to -= 1;
      rowDrag = null;
      clearRowMarks();
      if (moveItem(list, from, to)) commit(msg);
    });
    row.prepend(grip);
    row.classList.add("ux-sortable");
    return row;
  }

  function partEditor(screen, state, c, list, index) {
    const label = PARTS[c.type].label;
    const typed = (key) => (e) => { c[key] = e.target.value; save(); refreshOutputs(); };
    const focus = () => { ui.selected = c.id; refreshLive(); };
    const move = (d) => { if (moveItem(list, index, index + d)) commit("已調整順序"); };
    const tools = h("div", { class: "ux-g-tools" },
      h("button", { type: "button", class: "ux-mini", text: "↑", "aria-label": `上移「${c.text}」`, onclick: () => move(-1) }),
      h("button", { type: "button", class: "ux-mini", text: "↓", "aria-label": `下移「${c.text}」`, onclick: () => move(1) }),
      h("button", { type: "button", class: "ux-mini danger", text: "刪除", "aria-label": `刪除「${c.text}」`, onclick: () => { list.splice(index, 1); commit("已刪除元件"); } }));
    const fields = [h("span", { class: "ux-g-kind", text: label }),
      h("div", { class: "ux-g-line" }, h("input", {
        value: c.text, "aria-label": `${label}的文字`, "data-g-text": "",
        oninput: typed("text"), onfocus: focus, onchange: () => commitSoon(),
      }), tools)];
    if (c.type === "input") {
      fields.push(h("input", {
        value: c.example || "", placeholder: "範例輸入（例如 午餐）", "aria-label": `${c.text}的範例輸入`,
        oninput: typed("example"), onfocus: focus, onchange: () => commitSoon(),
      }));
    }
    if (c.type === "message") {
      fields.push(h("select", { "aria-label": `${c.text}的提示類型`, onchange: (e) => { c.tone = e.target.value; commit(); } },
        Object.entries(TONES).map(([v, t]) => h("option", { value: v, selected: (c.tone || "info") === v, text: `${t}提示` }))));
    }
    return reorderable(h("div", { class: "ux-g-row", "data-part": c.id }, h("div", { class: "ux-g-fields" }, fields)), list, index, "已調整順序");
  }

  function partsWork(screen, state) {
    const list = screen.states[state];
    const add = h("div", { class: "ux-g-add" }, h("span", { class: "ux-g-kind", text: "按一下就加入" }),
      Object.entries(PARTS).map(([type, p]) => h("button", {
        type: "button", class: "ux-palette-item", "aria-label": `加入${p.label}`, text: `＋ ${p.label}`,
        onclick: () => { const c = part(type); list.push(c); ui.selected = c.id; commit(`已加入「${p.label}」`); },
      })));
    const phone = h("div", { class: "ux-phone", "aria-label": `${screen.name}（${state}）的內容` },
      list.length ? list.map((c, i) => partEditor(screen, state, c, list, i))
        : h("p", { class: "ux-empty", text: "還沒有東西。從左邊按一下要放的元件。" }));
    return h("div", { class: "ux-g-work" }, add, phone);
  }

  function focusScreen() {
    return screenById(design, ui.focus) || design.screens[0];
  }

  function guideQuestions() {
    return design.screens.flatMap((s) => GUIDE_STATES.map((st) => ({ screen: s, state: st })));
  }

  function guideStep() {
    const body = [];
    if (ui.step === 1) {
      const many = design.screens.length > 1;
      const moveScreen = (i, d) => { if (moveItem(design.screens, i, i + d)) commit("已調整畫面順序"); };
      body.push(h("div", { class: "ux-g-list" }, design.screens.map((s, i) => reorderable(h("div", { class: "ux-g-item" },
        h("input", {
          value: s.name, "aria-label": `畫面 ${i + 1} 的名稱`,
          // 邊打邊更新右邊的規格；不重畫整頁，游標才不會跑掉
          oninput: (e) => { const name = e.target.value.trim(); if (name) { s.name = name; save(); refreshOutputs(); } },
          onchange: (e) => { e.target.value = s.name; commitSoon("已改名"); },
        }),
        many ? h("div", { class: "ux-g-tools" },
          h("button", { type: "button", class: "ux-mini", text: "↑", disabled: i === 0, "aria-label": `上移畫面「${s.name}」`, onclick: () => moveScreen(i, -1) }),
          h("button", { type: "button", class: "ux-mini", text: "↓", disabled: i === design.screens.length - 1, "aria-label": `下移畫面「${s.name}」`, onclick: () => moveScreen(i, 1) })) : null,
        many ? h("button", {
          type: "button", class: "ux-mini danger", text: "刪除", "aria-label": `刪除畫面「${s.name}」`,
          onclick: () => {
            if (STATES.some((st) => s.states[st].length) && !confirm(`「${s.name}」裡已經有東西，確定刪除？`)) return;
            design.screens = design.screens.filter((x) => x !== s);
            commit(`已刪除「${s.name}」`);
          },
        }) : null), design.screens, i, "已調整畫面順序")),
      h("div", {}, h("button", {
        type: "button", class: "btn", text: "＋ 新增畫面",
        onclick: () => { design.screens.push(newScreen(`畫面 ${design.screens.length + 1}`)); commit("已新增畫面"); },
      }))));
    } else if (ui.step === 2) {
      const s = focusScreen();
      body.push(h("div", { class: "ux-steps", role: "group", "aria-label": "選擇畫面" }, design.screens.map((x) => h("button", {
        type: "button", text: x.name, "aria-pressed": x === s ? "true" : "false", "aria-current": x === s ? "step" : null,
        onclick: () => { ui.focus = x.id; render(); },
      }))));
      body.push(partsWork(s, "正常"));
    } else if (ui.step === 3) {
      const links = [];
      const flow = [];
      for (const s of design.screens) {
        for (const c of s.states.正常) {
          if (c.type !== "button") continue;
          const value = c.to ? `${c.to.screen}|${c.to.state}` : "";
          const opts = [h("option", { value: "", text: "（還沒設定）" })];
          for (const t of design.screens) for (const st of STATES) {
            if (st !== "正常" && t !== s && value !== `${t.id}|${st}`) continue;
            opts.push(h("option", { value: `${t.id}|${st}`, selected: value === `${t.id}|${st}`, text: st === "正常" ? t.name : `${t.name}（${st}）` }));
          }
          links.push(h("label", { class: "ux-g-link" },
            h("span", { text: `「${s.name}」的「${c.text}」按下去會到` }),
            h("select", {
              "aria-label": `「${s.name}」的「${c.text}」按下去會到`,
              onchange: (e) => { const [screen, state] = e.target.value.split("|"); c.to = screen ? { screen, state } : undefined; commit("已設定按鈕去處"); },
            }, opts)));
          const target = c.to && screenById(design, c.to.screen);
          if (target) flow.push(h("li", { text: `${s.name} ─「${c.text}」→ ${target.name}${c.to.state === "正常" ? "" : `（${c.to.state}）`}` }));
        }
      }
      body.push(links.length ? h("div", {}, links) : h("p", { class: "ux-g-hint", text: "還沒有按鈕。回第 2 步，在畫面上加一個按鈕。" }));
      if (flow.length) body.push(h("div", {}, h("p", { class: "ux-g-kind", text: "目前的流程" }), h("ul", { class: "ux-g-flow" }, flow)));
    } else if (ui.step === 4) {
      const qs = guideQuestions();
      ui.q = Math.min(Math.max(ui.q, 0), qs.length - 1);
      const { screen, state } = qs[ui.q];
      body.push(h("p", { class: "ux-g-count", text: `第 ${ui.q + 1} / ${qs.length} 題` }));
      body.push(h("p", { class: "ux-g-question", text: GUIDE_QUESTION[state](screen.name) }));
      if (!screen.states[state].length) {
        body.push(h("div", { class: "btn-row" },
          h("button", {
            type: "button", class: "btn primary", text: "用建議的內容",
            onclick: () => { screen.states[state] = suggestState(screen, state); commit(`已加入「${screen.name}」${state}時的建議內容，改成你的說法`); },
          }),
          h("button", { type: "button", class: "btn", text: "這個畫面不會遇到，跳過", onclick: () => { ui.q += 1; render(); } })));
      } else {
        body.push(partsWork(screen, state));
      }
      body.push(h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn", text: "上一題", disabled: ui.q === 0, onclick: () => { ui.q -= 1; render(); } }),
        h("button", { type: "button", class: "btn", text: "下一題", disabled: ui.q === qs.length - 1, onclick: () => { ui.q += 1; render(); } })));
    } else {
      const issues = checkDesign(design);
      body.push(h("ul", { class: "ux-g-flow" }, issues.length
        ? issues.map((i) => h("li", { class: i.level, text: `${i.level === "fail" ? "✗" : "△"} ${i.msg}` }))
        : h("li", { class: "pass", text: "✓ 每個畫面的狀態、按鈕的去處都想到了。接著找 3～5 個人試用看看。" })));
      body.push(h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn", text: "下載設計檔", onclick: () => download("設計.json", JSON.stringify(design, null, 2), "application/json") }),
        h("button", { type: "button", class: "btn primary", text: "下載畫面規格", onclick: () => download("畫面.feature", featureText(design), "text/plain;charset=utf-8") })));
    }
    return body;
  }

  function renderGuide() {
    const steps = $(".ux-steps");
    steps.innerHTML = "";
    GUIDE_STEPS.forEach((st, i) => steps.append(h("button", {
      type: "button", text: `${i + 1}. ${st.name}`, class: i + 1 < ui.step ? "done" : null,
      "aria-current": i + 1 === ui.step ? "step" : null,
      onclick: () => { ui.step = i + 1; render(); },
    })));
    const step = GUIDE_STEPS[ui.step - 1];
    try { localStorage.setItem(STEP_STORE, String(ui.step)); } catch { /* 存不了也能繼續用 */ }
    const body = $(".ux-guide-body");
    body.innerHTML = "";
    body.append(
      h("h3", { text: `第 ${ui.step} 步：${step.name}` }),
      h("p", { class: "ux-g-hint", text: step.hint }),
      ...guideStep(),
      h("div", { class: "ux-g-nav" },
        h("button", { type: "button", class: "btn", text: "上一步", disabled: ui.step === 1, onclick: () => { ui.step -= 1; render(); } }),
        ui.step < GUIDE_STEPS.length ? h("button", { type: "button", class: "btn primary next", text: "下一步", onclick: () => { ui.step += 1; render(); } }) : null));
  }

  // ---- 筆記模式 ----
  // 先想「要記下哪些東西」，再列出容易出錯、要排除的狀況；每一項檢查都會變成規格裡的一個場景
  function noteOf() {
    if (!design.note) design.note = blankNote();
    return design.note;
  }
  function renameField(f, name) {
    const note = noteOf();
    if (!name || name === f.name || note.fields.some((x) => x.name === name)) return false;
    const old = f.name;
    f.name = name;
    [...note.checks, ...note.removed].forEach((c) => { if (c.field === old) c.field = name; });
    return true;
  }
  const mini = (text, label, onclick, extra = {}) => h("button", { type: "button", class: "ux-mini", text, "aria-label": label, onclick, ...extra });

  function noteFieldRow(f, i, fields) {
    const note = noteOf();
    return h("div", { class: "ux-n-field" },
      h("input", {
        value: f.name, "aria-label": `欄位 ${i + 1} 的名稱`,
        oninput: (e) => { if (renameField(f, e.target.value.trim())) { save(); refreshOutputs(); } },
        onchange: (e) => { e.target.value = f.name; commitSoon("已改欄位名稱"); },
      }),
      h("select", {
        "aria-label": `「${f.name}」的類型`,
        onchange: (e) => {
          f.type = e.target.value;
          // 換類型：舊類型的檢查拿掉，新類型常見的檢查全部加進來（自己加的狀況留著）
          const keep = (c) => c.field !== f.name || c.kind === "own" || kindsOf(f.type).includes(c.kind);
          note.checks = note.checks.filter(keep);
          note.removed = note.removed.filter(keep);
          const taken = new Set([...note.checks, ...note.removed].map(key));
          note.checks.push(...defaultChecks(f).filter((c) => !taken.has(key(c))));
          commit(`「${f.name}」改成${TYPES[f.type]}，檢查清單換成這個類型常見的狀況`);
        },
      }, Object.entries(TYPES).map(([v, t]) => h("option", { value: v, selected: f.type === v, text: t }))),
      mini("↑", `上移欄位「${f.name}」`, () => { if (moveItem(fields, i, i - 1)) commit("已調整欄位順序"); }, { disabled: i === 0 }),
      mini("↓", `下移欄位「${f.name}」`, () => { if (moveItem(fields, i, i + 1)) commit("已調整欄位順序"); }, { disabled: i === fields.length - 1 }),
      h("button", {
        type: "button", class: "ux-mini danger", text: "刪除", "aria-label": `刪除欄位「${f.name}」`,
        onclick: () => {
          note.fields.splice(i, 1);
          note.checks = note.checks.filter((c) => c.field !== f.name);
          note.removed = note.removed.filter((c) => c.field !== f.name);
          commit(`已刪除欄位「${f.name}」和跟它有關的檢查`);
        },
      }));
  }

  // ---- 試跑與流程圖 ----
  function trialValues(note) {
    return Object.fromEntries(note.fields.map((f) => [f.name, ui.trial.values[f.name] ?? EXAMPLES[f.type] ?? ""]));
  }
  function startTrial(values) {
    ui.trial.values = values;
    ui.trial.ran = true;
    render();
  }
  function trialView(note) {
    const values = trialValues(note);
    const inputs = note.fields.map((f) => h("label", { class: "ux-n-tfield" },
      h("span", { text: f.name }),
      h("input", {
        value: values[f.name], placeholder: placeholderOf(f.type), "aria-label": `試跑：${f.name}`,
        oninput: (e) => { ui.trial.values[f.name] = e.target.value; if (ui.trial.ran) renderFlow(); },
      })));
    const examples = () => Object.fromEntries(note.fields.map((f) => [f.name, EXAMPLES[f.type] ?? ""]));
    const presets = [
      h("button", { type: "button", class: "btn primary", text: "跑一遍", onclick: () => startTrial({ ...trialValues(note) }) }),
      h("button", { type: "button", class: "ux-mini", text: "正常一筆", onclick: () => startTrial(examples()) }),
      ...note.checks.map((c) => h("button", {
        type: "button", class: "ux-mini", text: `試：${checkName(c)}`,
        onclick: () => { const v = examples(); if (c.field) v[c.field] = trialValue(c); else if (note.fields[0]) v[note.fields[0].name] = trialValue(c); startTrial(v); },
      }))];
    const flow = h("div", { class: "ux-flow-box" });
    const view = [
      h("h3", { text: "試跑：假裝你是使用者，填一筆看看會走哪條路" }),
      h("p", { class: "ux-g-hint", text: "空格裡的淡字是格式範例。自己填值後按「跑一遍」，或直接按「試：某一項」，自動填入會踩到的值。" }),
      h("div", { class: "ux-n-trial" }, inputs),
      h("div", { class: "ux-n-presets" }, presets),
      flow];
    flowBox = flow;
    renderFlow();
    return view;
  }
  let flowBox = null;
  function renderFlow() {
    const note = noteOf();
    if (!flowBox) return;
    flowBox.innerHTML = "";
    if (!ui.trial.ran) {
      ui.trial.scene = "";
      flowBox.append(h("p", { class: "ux-muted", text: "按「跑一遍」，這裡會畫出這筆資料走的路線。" }));
      refreshLive();
      return;
    }
    const values = trialValues(note);
    const r = runTrial(note, values);
    ui.trial.scene = r.scenario;
    const ICON = { ok: "✓", bad: "✗", skip: "⊘" };
    const row = (state, text, extra = {}) => h("div", { class: "ux-f-row", "data-state": state, ...extra }, h("span", { class: "ux-f-icon", "aria-hidden": "true", text: ICON[state] }), h("span", { text }));
    const card = (title, state, rows, extra = {}) => h("div", { class: `ux-f-card ${state}`, ...extra }, h("p", { class: "ux-f-title", text: title }), ...rows);
    flowBox.append(h("div", { class: "ux-flow", role: "group", "aria-label": "試跑的流程圖" },
      card("1 填寫欄位", "ok", note.fields.map((f) => row("ok", `${f.name}：${values[f.name] === "" ? "（空白）" : values[f.name]}`))),
      h("span", { class: "ux-f-arrow", "aria-hidden": "true", text: "→" }),
      card("2 檢查（照順序）", r.saved ? "ok" : "bad", r.checks.length ? r.checks.map((c) => row(c.state, c.name)) : [h("p", { class: "ux-muted", text: "沒有檢查" })], { "data-testid": "ux-flow-checks" }),
      h("span", { class: "ux-f-branch", "aria-hidden": "true" }, h("span", { class: r.saved ? "on" : "", text: "↗" }), h("span", { class: r.saved ? "" : "on", text: "↘" })),
      h("div", { class: "ux-f-ends" },
        card("3a 全部通過", r.saved ? "ok" : "skip", [row(r.saved ? "ok" : "skip", "存下這筆", { "data-testid": "ux-flow-saved" })]),
        card("3b 被擋下", r.saved ? "skip" : "bad", [row(r.saved ? "skip" : "bad", r.saved ? "提示並不存檔" : `提示「${r.message}」，不存檔`, { "data-testid": "ux-flow-blocked" })]))));
    flowBox.append(h("p", { class: "ux-f-path", "data-testid": "ux-flow-path", text: r.saved
      ? "走的路線：填寫 → 檢查全部通過 → 存檔"
      : `走的路線：填寫 → 檢查到第 ${r.stop + 1} 項「${r.scenario}」被擋下 → 提示「${r.message}」，沒有存檔（右邊規格用黃底標出「場景: ${r.scenario}」）` }));
    refreshLive();
  }

  function renderNote() {
    const box = $(".ux-note");
    if (!box) return;
    const note = noteOf();
    box.innerHTML = "";
    if (note.fields.length) box.append(...trialView(note));
    else ui.trial.scene = "";
    // 要記下哪些東西
    const nameBox = h("input", { placeholder: "例如：日期", "aria-label": "新欄位名稱" });
    const typeBox = h("select", { "aria-label": "新欄位的類型" },
      Object.entries(TYPES).map(([v, t]) => h("option", { value: v, text: t })));
    nameBox.addEventListener("input", () => { typeBox.value = guessType(nameBox.value); });
    const addField = () => {
      const name = nameBox.value.trim();
      if (!name) { say("先填欄位名稱"); nameBox.focus(); return; }
      if (note.fields.some((f) => f.name === name)) { say(`已經有「${name}」這個欄位了`); nameBox.focus(); return; }
      const field = { name, type: typeBox.value };
      note.fields.push(field);
      const added = defaultChecks(field);
      note.checks.push(...added);
      commit(added.length
        ? `已加入欄位「${name}」，並把 ${added.length} 項常見的狀況加進檢查；不需要的再刪掉`
        : `已加入欄位「${name}」`);
    };
    nameBox.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addField(); } });
    box.append(
      h("h3", { text: "要記下哪些東西" }),
      h("p", { class: "ux-g-hint", text: "想想使用者會填什麼，例如記帳：品名、單價、數量。名稱打好，類型會自動猜，猜錯再改。" }),
      h("div", { class: "ux-n-fields", "data-testid": "ux-note-fields" },
        note.fields.length ? note.fields.map((f, i) => noteFieldRow(f, i, note.fields)) : h("p", { class: "ux-muted", text: "還沒有欄位。" })),
      h("div", { class: "ux-n-add" }, nameBox, typeBox, h("button", { type: "button", class: "btn", text: "加入欄位", onclick: addField })));

    // 要排除的狀況（照順序）
    const checks = note.checks;
    const tag = (c) => h("span", { class: `ux-n-tag ${tagOf(c)}`, text: TAGS[tagOf(c)] });
    const detail = (c) => [
      h("p", { text: situationNote(c) }),
      h("small", { text: `例子：${badExample(c) || "（空白）"}　→　提示「${checkMessage(c)}」` })];
    box.append(
      h("h3", { text: "要排除的狀況（照順序檢查）" }),
      h("p", { class: "ux-g-hint", text: "加欄位時，這個類型常見的狀況會全部先放進來；特殊情況不需要的，按「刪除」拿掉。同時有兩個錯時，會先被排在前面的那一項擋下。每一項都會變成右邊規格裡的一個場景。" }),
      h("div", { class: "ux-n-checks", "data-testid": "ux-note-checks" }, checks.length ? checks.map((c, i) => {
        const name = checkName(c);
        return h("div", { class: "ux-n-check" },
          h("div", { class: "ux-n-body" }, h("div", {}, tag(c), h("span", { class: "ux-n-name", text: `${i + 1}. ${name}` })), ...detail(c)),
          mini("↑", `上移檢查「${name}」`, () => { if (moveItem(checks, i, i - 1)) commit("已調整檢查順序"); }, { disabled: i === 0 }),
          mini("↓", `下移檢查「${name}」`, () => { if (moveItem(checks, i, i + 1)) commit("已調整檢查順序"); }, { disabled: i === checks.length - 1 }),
          h("button", {
            type: "button", class: "ux-mini danger", text: "刪除", "aria-label": `刪除檢查「${name}」`,
            onclick: () => { checks.splice(i, 1); note.removed.push(c); commit(`已拿掉「${name}」，可以在「拿掉的狀況」放回來`); },
          }));
      }) : h("p", { class: "ux-muted", text: note.fields.length ? "沒有要檢查的狀況。" : "先在上面加欄位，常見的狀況會自動放進來。" })));

    // 自己加一個沒想到的狀況
    const ownField = h("select", { "aria-label": "新狀況的欄位" },
      h("option", { value: "", text: "（不限欄位）" }), note.fields.map((f) => h("option", { value: f.name, text: f.name })));
    const ownName = h("input", { "aria-label": "新狀況的名稱", placeholder: "例如：超過本月預算" });
    const ownBad = h("input", { "aria-label": "會踩到的輸入", placeholder: "例如：5000（可不填）" });
    const ownMsg = h("input", { "aria-label": "要給使用者的提示", placeholder: "例如：已超過本月預算，確定要記嗎？" });
    const addOwn = () => {
      const name = ownName.value.trim();
      const msg = ownMsg.value.trim();
      if (!name) { say("先寫狀況的名稱"); ownName.focus(); return; }
      if (!msg) { say("先寫要給使用者的提示"); ownMsg.focus(); return; }
      const c = ownCheck(ownField.value, name, ownBad.value.trim(), msg);
      if ([...checks, ...note.removed].some((x) => key(x) === key(c))) { say(`已經有「${checkName(c)}」了`); return; }
      checks.push(c);
      commit(`已加入自己想到的狀況「${checkName(c)}」`);
    };
    box.append(
      h("h3", { text: "自己加一個沒想到的狀況" }),
      h("p", { class: "ux-g-hint", text: "清單不可能想到全部。用的時候發現新的狀況，就加在這裡，例如「單價超過本月預算」。" }),
      h("div", { class: "ux-n-own" }, ownField, ownName, ownBad, ownMsg, h("button", { type: "button", class: "btn", text: "加入狀況", onclick: addOwn })));

    // 拿掉的狀況
    if (note.removed.length) {
      box.append(
        h("h3", { text: "拿掉的狀況（不需要檢查的）" }),
        h("div", { class: "ux-n-todos", "data-testid": "ux-note-removed" }, note.removed.map((c, i) => {
          const name = checkName(c);
          return h("div", { class: "ux-n-todo" },
            h("div", { class: "ux-n-body" }, h("div", {}, tag(c), h("span", { class: "ux-n-name", text: name })), ...detail(c)),
            h("button", {
              type: "button", class: "btn", text: "放回檢查", "aria-label": `放回檢查：${name}`,
              onclick: () => { note.removed.splice(i, 1); checks.push(c); commit(`已把「${name}」放回檢查`); },
            }));
        })));
    }
  }

  function setMode(mode) {
    ui.mode = mode;
    root.dataset.mode = mode;
    try { localStorage.setItem(MODE_STORE, mode); } catch { /* 存不了也能繼續用 */ }
    root.querySelectorAll("[data-mode]").forEach((b) => { if (b.dataset.mode) b.setAttribute("aria-pressed", b.dataset.mode === mode ? "true" : "false"); });
    render();
  }

  // ---- 元件盒 ----
  const palette = $(".ux-palette-items");
  Object.entries(PARTS).forEach(([type, p]) => palette.append(h("button", {
    type: "button", class: "ux-palette-item", draggable: "true", "data-type": type,
    title: "拖到畫面裡；或按一下，加到目前選取的畫面",
    ondragstart: (e) => startDrag(e, { kind: "new", type }),
    onclick: () => {
      const s = targetScreen();
      const st = activeOf(s);
      insertPart(s, st, s.states[st].length, part(type));
      commit(`已加入「${p.label}」到「${s.name}」（${st}）`);
    },
  }, p.label)));

  root.querySelectorAll(".ux-mode [data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  root.addEventListener("dragend", () => { drag = null; clearMarks(); });
  $(".ux-board").addEventListener("scroll", () => requestAnimationFrame(arrows));
  window.addEventListener("resize", () => requestAnimationFrame(arrows));

  // 功能名稱：邊打邊更新右邊的規格；離開欄位時，空白就還原成原本的名稱
  $(".ux-title").addEventListener("input", (e) => {
    const title = e.target.value.trim();
    if (title) { design.title = title; save(); refreshOutputs(); }
  });
  $(".ux-title").addEventListener("change", () => commitSoon());

  // 換掉整份設計（範例、清空、匯入）：右邊的規格重新開始比對，不拿舊設計來劃線
  function replaceDesign(next, msg) {
    design = next;
    ui.active = {}; ui.selected = null; ui.focus = null; ui.q = 0;
    live.lines = null;
    live.note = `${msg}，右邊換成新的規格；接下來改了什麼，會在這裡標出來。`;
    commit(msg);
  }
  root.querySelectorAll(".ux-out-tab").forEach((b) => b.addEventListener("click", () => { ui.tab = b.dataset.tab; refreshOutputs(); }));

  const act = (name, fn) => root.querySelector(`[data-act=${name}]`).addEventListener("click", fn);
  act("example", () => {
    if (design.screens.some((s) => STATES.some((st) => s.states[st].length)) && !confirm("要用記帳範例蓋掉目前的設計嗎？")) return;
    replaceDesign(exampleDesign(), "已載入記帳範例");
  });
  act("clear", () => {
    if (!confirm("確定要清空整份設計嗎？")) return;
    replaceDesign(blankDesign(), "已清空");
  });
  act("copy-feature", async () => {
    try { await navigator.clipboard.writeText(featureText(design)); say("已複製畫面規格"); }
    catch { say("這個瀏覽器不讓網頁寫入剪貼簿，請改用「下載畫面規格」"); }
  });
  act("download-feature", () => download("畫面.feature", featureText(design), "text/plain;charset=utf-8"));
  act("download-json", () => download("設計.json", JSON.stringify(design, null, 2), "application/json"));
  const file = root.querySelector("input[type=file]");
  act("import", () => file.click());
  file.addEventListener("change", async () => {
    const f = file.files[0];
    if (!f) return;
    try {
      const next = normalize(JSON.parse(await f.text()));
      replaceDesign(next, `已匯入「${next.title}」`);
    } catch {
      say("這個檔案看不懂：請選從這裡下載的「設計.json」");
    }
    file.value = "";
  });

  setMode(ui.mode);
}
