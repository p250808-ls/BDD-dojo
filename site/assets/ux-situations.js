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
  frac: kind("有小數", "decide", "1.5 個要不要允許？沒講清楚，AI 會自己猜。", "1.5",
    (f) => `${f}要是整數`),
  baddate: kind("格式不對", "common", "只接受西元年/月/日。12/9、2026.12.9、民國 115/12/9 都要擋下。", "12/9",
    (f) => `${f}請照「2026/12/09」的格式填`),
  noday: kind("是不存在的日子", "miss", "格式對了，但沒有這一天。", "2026/02/30",
    (f) => `${f}沒有這一天，請再確認`),
  future: kind("是未來的日子", "decide", "記帳不能是未來，預約不能是過去：要依用途決定。", "2099/01/01",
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
export const checkName = (c) => (isOwn(c) ? `${c.field}${c.name}` : `${c.field}${KINDS[c.kind].name}`);
export const checkMessage = (c) => (isOwn(c) ? c.msg : KINDS[c.kind].msg(c.field));
export const badExample = (c) => (isOwn(c) ? c.bad : KINDS[c.kind].bad);

// 加欄位時預設要檢查的狀況：這個類型常見的全部都要，不需要的再拿掉
export function defaultChecks(field) {
  return kindsOf(field.type).map((k) => ({ field: field.name, kind: k }));
}

// 一項檢查寫成規格的句子：[關鍵字, 句子]
export function checkSentences(c, where) {
  let when;
  if (isOwn(c)) when = c.bad ? (c.field ? `在「${c.field}」輸入「${c.bad}」` : `輸入「${c.bad}」`) : `發生「${checkName(c)}」`;
  else when = KINDS[c.kind].when ? KINDS[c.kind].when(c.field) : `在「${c.field}」輸入「${KINDS[c.kind].bad}」`;
  return [
    where,
    ["而且", "其他欄位都照正常填好"],
    ["當", when],
    ["那麼", `看到提示「${checkMessage(c)}」`],
    ["而且", "這筆資料不會被存下來"],
  ];
}
