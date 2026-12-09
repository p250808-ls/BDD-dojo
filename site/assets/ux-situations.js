// 第 1 章「筆記模式」的通用狀況清單：依欄位類型，列出容易出錯、須注意的寫法。
// 這裡放的是規則和給使用者看的文字；畫面（ux-designer.js）只負責呼叫、顯示結果。

export const TYPES = {
  text: "文字",
  num: "金額或數字",
  int: "整數",
  date: "日期",
  time: "時間",
  phone: "電話",
  email: "Email",
  choice: "選項",
};

// 標籤：最常見＝幾乎一定要寫；容易漏＝新手常忘記；須決定＝沒講清楚 AI 會自己猜；自己加的＝清單裡沒有、使用者自己想到的
export const TAGS = { common: "最常見", miss: "容易漏", decide: "須決定", own: "自己加的" };

// name 接在欄位名稱後面（「單價」＋「是 0 或負數」）；bad 是會踩到的例子；msg 是建議的提示
// when 可以改寫規格裡「當」那一句（例如沒填、太長，沒辦法寫成「輸入某個值」）
const kind = (name, tag, note, bad, msg, when) => ({ name, tag, note, bad, msg, when });
export const KINDS = {
  empty: kind("沒填", "common", "直接按儲存，欄位是空的。不擋就會存進一筆缺資料的記錄。", "",
    (f) => `請填寫${f}`, (f) => `「${f}」沒有填`),
  blank: kind("只打了空白", "miss", "按了空白鍵，看起來有填，其實沒有內容。", "（空白鍵）",
    (f) => `請填寫${f}`, (f) => `在「${f}」只打了空白`),
  long: kind("太長", "decide", "貼上一大段文字，會把畫面撐壞。上限要幾個字？", "（貼上 300 個字）",
    (f) => `${f}最多 50 個字`, (f) => `在「${f}」貼上 300 個字`),
  nan: kind("不是數字", "miss", "打成「一百」、全形數字，或混了文字，看起來有填，其實不是數字。", "一百",
    (f) => `${f}請填數字`),
  neg: kind("是 0 或負數", "miss", "常常只想到負數，忘了 0 也不合理。", "-5",
    (f) => `${f}要大於 0`),
  big: kind("大得不合理", "miss", "多打一個 0，120 變成 1200。要擋下，還是只提醒確認？", "1200000",
    (f) => `${f}好像太大了，請再確認`),
  frac: kind("有小數", "common", "整數欄位不接受小數點，例如 1.5 個。", "1.5",
    (f) => `${f}要是整數`),
  baddate: kind("格式不對", "common", "只接受西元年/月/日。12/9、2026.12.9、民國 115/12/9 都要擋下。", "12/9",
    (f) => `${f}請照「2026/12/09」的格式填`),
  noday: kind("是不存在的日子", "miss", "格式對了，但沒有這一天。", "2026/02/30",
    (f) => `${f}沒有這一天，請再確認`),
  future: kind("是未來的日子", "decide", "要依用途決定：記帳選「不能是未來」，預約選「不能是過去」。", "2099/01/01",
    (f) => `${f}不能是未來的日子`),
  badtime: kind("格式不對", "common", "下午 2 點、2:30pm 都不收，只收 24 小時制。", "下午2點",
    (f) => `${f}請照「14:30」的格式填`),
  digits: kind("位數不對", "common", "少打或多打一碼。", "091234567",
    (f) => `${f}要 10 碼`),
  noat: kind("格式不對", "common", "少了 @，或少了 @ 後面的網域。", "abc.gmail.com",
    (f) => `${f}格式不對`),
  nopick: kind("沒選", "common", "下拉選單還停在「請選擇」。", "請選擇",
    (f) => `請選擇${f}`, (f) => `「${f}」沒有選`),
};

// 須決定的狀況：設計者自己選答案，名稱、提示、規格和試跑都照選的答案
export const DECISIONS = {
  long: {
    def: "50",
    options: [["20", "最多 20 個字"], ["50", "最多 50 個字"], ["100", "最多 100 個字"], ["200", "最多 200 個字"]],
  },
  future: {
    def: "future",
    options: [["future", "不能是未來"], ["past", "不能是過去"]],
  },
};
export const decisionOf = (c) => DECISIONS[c.kind];
export function choiceOf(c) {
  const d = DECISIONS[c.kind];
  if (!d) return null;
  return d.options.some(([v]) => v === c.choice) ? c.choice : d.def;
}
const longLimit = (c) => Number(choiceOf(c));
const isPast = (c) => c.kind === "future" && choiceOf(c) === "past";

const BY_TYPE = {
  text: ["empty", "blank", "long"],
  num: ["empty", "nan", "neg", "big"],
  int: ["empty", "nan", "neg", "frac"],
  date: ["empty", "baddate", "noday", "future"],
  time: ["empty", "badtime"],
  phone: ["empty", "digits"],
  email: ["empty", "noat"],
  choice: ["nopick"],
};

export function kindsOf(type) {
  return BY_TYPE[type] || [];
}

// 依欄位名稱猜類型；猜錯了，使用者可以自己改
export function guessType(name) {
  const n = String(name || "");
  if (/日期|日子|生日/.test(n)) return "date";
  if (/時間|時段/.test(n)) return "time";
  if (/電話|手機/.test(n)) return "phone";
  if (/email|信箱|郵件/i.test(n)) return "email";
  if (/數量|個數|次數|人數/.test(n)) return "int";
  if (/價|金額|錢|費|元/.test(n)) return "num";
  if (/類|種類|方式|選/.test(n)) return "choice";
  return "text";
}

// 自己加的狀況：kind 是 "own"，名稱、例子、提示都是使用者自己寫的
export function ownCheck(field, name, bad, msg) {
  return { field: field || "", kind: "own", name, bad: bad || "", msg };
}
const isOwn = (c) => c.kind === "own";
export const key = (c) => `${c.field}|${c.kind}${isOwn(c) ? `|${c.name}` : ""}`;
export const tagOf = (c) => (isOwn(c) ? "own" : KINDS[c.kind].tag);
export const noteOf = (c) => (isOwn(c) ? "清單裡沒有、你自己想到的狀況。" : KINDS[c.kind].note);
export function checkName(c) {
  if (isOwn(c)) return `${c.field}${c.name}`;
  if (isPast(c)) return `${c.field}是過去的日子`;
  return `${c.field}${KINDS[c.kind].name}`;
}
export function checkMessage(c) {
  if (isOwn(c)) return c.msg;
  if (c.kind === "long") return `${c.field}最多 ${longLimit(c)} 個字`;
  if (isPast(c)) return `${c.field}不能是過去的日子`;
  return KINDS[c.kind].msg(c.field);
}
export function badExample(c) {
  if (isOwn(c)) return c.bad;
  if (c.kind === "long") return `（${longLimit(c) + 1} 個字）`;
  if (isPast(c)) return "2000/01/01";
  return KINDS[c.kind].bad;
}

// 加欄位時預設要檢查的狀況：這個類型常見的全部都要，不需要的再拿掉
export function defaultChecks(field) {
  return kindsOf(field.type).map((k) => ({ field: field.name, kind: k }));
}

// 一項檢查寫成規格的句子：[關鍵字, 句子]
export function checkSentences(c, where) {
  let when;
  if (isOwn(c)) when = c.bad ? (c.field ? `在「${c.field}」輸入「${c.bad}」` : `輸入「${c.bad}」`) : `發生「${checkName(c)}」`;
  else if (c.kind === "long") when = `在「${c.field}」輸入 ${longLimit(c) + 1} 個字`;
  else when = KINDS[c.kind].when ? KINDS[c.kind].when(c.field) : `在「${c.field}」輸入「${badExample(c)}」`;
  return [
    where,
    ["而且", "其他欄位都照正常填好"],
    ["當", when],
    ["那麼", `看到提示「${checkMessage(c)}」`],
    ["而且", "這筆資料不會被存下來"],
  ];
}

// ---------- 試跑：假裝使用者填了一筆，照檢查清單的順序一項一項檢查 ----------

// 試跑空格裡的格式範例（固定寫法，不跟著今天的日期變）
export const EXAMPLES = {
  text: "午餐便當", num: "120", int: "2", date: "2026/12/09",
  time: "14:30", phone: "0912345678", email: "name@example.com", choice: "餐飲",
};
export const placeholderOf = (type) => `例如：${EXAMPLES[type] || ""}`;

// 按「試：某一項」時，空格要填的值（例子是「（空白鍵）」這種說明文字的，換成真的值）
const TRIAL = { empty: "", nopick: "", blank: "   ", long: "字".repeat(60) };
export function trialValue(c) {
  if (c.kind === "own") return c.bad;
  if (c.kind === "long") return "字".repeat(longLimit(c) + 1);
  if (isPast(c)) return "2000/01/01";
  return c.kind in TRIAL ? TRIAL[c.kind] : KINDS[c.kind].bad;
}

const NUMBER = /^-?\d+(\.\d+)?$/;
function realDate(v) {
  const m = /^(\d{4})\/(\d{1,2})\/(\d{1,2})$/.exec(v);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return d.getMonth() === Number(m[2]) - 1 && d.getDate() === Number(m[3]) ? d : null;
}

// 這個值有沒有踩到這一項狀況
export function hits(c, raw, today = new Date()) {
  const v = String(raw ?? "");
  const t = v.trim();
  const num = NUMBER.test(t) ? Number(t) : null;
  switch (c.kind) {
    case "empty": case "nopick": return v === "";
    case "blank": return v !== "" && t === "";
    case "long": return [...t].length > longLimit(c);
    case "nan": return t !== "" && num === null;
    case "neg": return num !== null && num <= 0;
    case "big": return num !== null && num >= 100000;
    case "frac": return num !== null && !Number.isInteger(num);
    case "baddate": return t !== "" && !/^\d{4}\/\d{1,2}\/\d{1,2}$/.test(t);
    case "noday": return /^\d{4}\/\d{1,2}\/\d{1,2}$/.test(t) && !realDate(t);
    case "future": {
      const d = realDate(t);
      if (!d) return false;
      if (isPast(c)) return d < new Date(today.getFullYear(), today.getMonth(), today.getDate());
      return d > new Date(today.getFullYear(), today.getMonth(), today.getDate(), 23, 59, 59);
    }
    case "badtime": return t !== "" && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(t);
    case "digits": return t !== "" && t.replace(/[-\s]/g, "").length !== 10;
    case "noat": return t !== "" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(t);
    case "own": return c.bad !== "" && t === c.bad.trim();
    default: return false;
  }
}

// 跑一遍：回傳每一項檢查的結果（ok 通過、bad 擋下、skip 沒跑到），以及停在第幾項
export function runTrial(note, values, today = new Date()) {
  const valueOf = (c) => (c.field ? values[c.field] : Object.values(values).find((v) => hits(c, v, today)));
  let stop = -1;
  note.checks.forEach((c, i) => { if (stop < 0 && hits(c, valueOf(c) ?? "", today)) stop = i; });
  return {
    stop,
    saved: stop < 0,
    checks: note.checks.map((c, i) => ({ name: checkName(c), state: stop < 0 || i < stop ? "ok" : i === stop ? "bad" : "skip" })),
    message: stop < 0 ? "" : checkMessage(note.checks[stop]),
    scenario: stop < 0 ? "" : checkName(note.checks[stop]),
  };
}
