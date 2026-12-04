// 第 1 階段：驗收條件檢查器。只在瀏覽器裡跑，內容存在 localStorage，不會上傳。
const DRAFT = "bdd-dojo:gwt-draft";

export const EXAMPLE = `功能：新增一筆支出

情境 1：正常輸入
  Given 使用者已登入
  When  輸入「午餐 120」
  Then  記錄一筆餐飲支出 120 元

情境 2：金額不是數字
  Given 使用者已登入
  When  輸入「午餐 一百」
  Then  回覆「金額請輸入數字」

情境 3：空白訊息
  Given 使用者已登入
  When  輸入「」
  Then  回覆「請輸入「項目 金額」，例如：午餐 120」

情境 4：0 元
  Given 使用者已登入
  When  輸入「午餐 0」
  Then  回覆「金額要大於 0」

情境 5：負數
  Given 使用者已登入
  When  輸入「午餐 -50」
  Then  回覆「金額要大於 0」

情境 6：超大金額
  Given 使用者已登入
  When  輸入「午餐 1000001」
  Then  回覆「金額太大，請確認（上限 1,000,000 元）」`;

// 必看的情境類型：至少要想過一次
export const COVERAGE = [
  { name: "正常情況", re: /正常|成功|一般/ },
  { name: "空值（什麼都沒輸入）", re: /空|「」|沒有輸入|未輸入|沒填|null|None/i },
  { name: "格式錯誤（不是數字、看不懂）", re: /不是數字|看不懂|格式|錯誤|國字|文字/ },
  { name: "邊界值：0", re: /(^|[^\d.,])0(?![\d.,])|零/m },
  { name: "邊界值：負數", re: /負|-\d/ },
  { name: "邊界值：超大或上限", re: /上限|超過|太大|超大|最大|最多/ },
];

const VAGUE = /^(正常|成功|正確|沒問題|順利|OK|可以|運作正常|如預期)[。！]?$/i;
const KEY = {
  given: /^\s*(Given|假設|前提)[\s:：]*/i,
  when: /^\s*(When|當)[\s:：]*/i,
  then: /^\s*(Then|那麼)[\s:：]*/i,
  and: /^\s*(And|But|而且|並且|但是)[\s:：]*/i,
};

export function parseScenarios(text) {
  const out = [];
  let cur = null;
  let last = null;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const head = line.match(/^(情境|Scenario)\s*([^：:]*)[：:]?\s*(.*)$/i);
    if (head) {
      cur = { title: `${head[1]} ${head[2]}`.trim() + (head[3] ? `：${head[3]}` : ""), given: [], when: [], then: [] };
      out.push(cur);
      last = null;
      continue;
    }
    if (!cur) continue;
    for (const k of ["given", "when", "then"]) {
      if (KEY[k].test(line)) {
        cur[k].push(line.replace(KEY[k], "").trim());
        last = k;
        break;
      }
    }
    if (KEY.and.test(line) && last) cur[last].push(line.replace(KEY.and, "").trim());
  }
  return out;
}

export function check(text) {
  const scenarios = parseScenarios(text);
  const problems = [];
  scenarios.forEach((s) => {
    if (!s.given.length) problems.push({ level: "hint", msg: `${s.title}：沒有 Given（前提）。如果真的沒有前提可以省略，但先想一下「使用者是什麼狀態」。` });
    if (!s.when.length) problems.push({ level: "fail", msg: `${s.title}：沒有 When，看不出使用者做了什麼。` });
    if (!s.then.length) problems.push({ level: "fail", msg: `${s.title}：沒有 Then，不知道怎樣才算對。` });
    if (s.when.some((w) => !w)) problems.push({ level: "fail", msg: `${s.title}：When 是空的。` });
    if (s.then.some((t) => !t)) problems.push({ level: "fail", msg: `${s.title}：Then 是空的。` });
    s.then.filter((t) => t && VAGUE.test(t)).forEach((t) =>
      problems.push({ level: "fail", msg: `${s.title}：Then「${t}」太模糊，寫成看得到的結果，例如「回覆『……』」或「記錄一筆 120 元」。` }));
    s.when.filter((w) => w && !/[「"“'\d]/.test(w)).forEach((w) =>
      problems.push({ level: "hint", msg: `${s.title}：When「${w}」沒有具體的輸入值，試著寫出實際輸入，例如「輸入『午餐 120』」。` }));
  });
  const coverage = COVERAGE.map((c) => ({ name: c.name, found: c.re.test(text) }));
  return { scenarios, problems, coverage };
}

function esc(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function render(box, result) {
  const { scenarios, problems, coverage } = result;
  if (!scenarios.length) {
    box.innerHTML = `<p class="summary" data-testid="summary">找不到情境。每個情境用「情境 1：……」開頭，下面寫 Given / When / Then。</p>`;
    return;
  }
  const fails = problems.filter((p) => p.level === "fail").length;
  const missing = coverage.filter((c) => !c.found).length;
  const summary = fails === 0 && missing === 0
    ? `${scenarios.length} 個情境，格式都完整，常見的邊界也都想到了。`
    : `${scenarios.length} 個情境，${fails} 個要修正，${missing} 種情況還沒想到。`;
  box.innerHTML = `
    <p class="summary" data-testid="summary">${summary}</p>
    <h4>格式檢查</h4>
    <ul data-testid="problems">${problems.length
      ? problems.map((p) => `<li class="${p.level}">${p.level === "fail" ? "✗" : "△"} ${esc(p.msg)}</li>`).join("")
      : `<li class="pass">✓ 每個情境都有 When 和 Then，Then 也寫得具體。</li>`}</ul>
    <h4>有沒有想到這些情況？</h4>
    <ul data-testid="coverage">${coverage.map((c) =>
      `<li class="${c.found ? "pass" : "hint"}">${c.found ? "✓" : "○"} ${c.name}${c.found ? "" : "：還沒看到，想想看這個功能需不需要"}</li>`).join("")}</ul>
    <p style="font-size:14px;color:var(--muted)">檢查器只看關鍵字，不懂你的需求；它找不到的不一定是錯，它說通過的也不一定完整。最後還是要你自己判斷。</p>`;
}

export function mount(root) {
  const area = root.querySelector("textarea");
  const box = root.querySelector(".result");
  area.value = localStorage.getItem(DRAFT) || "";
  area.addEventListener("input", () => localStorage.setItem(DRAFT, area.value));
  root.querySelector("[data-act=check]").addEventListener("click", () => render(box, check(area.value)));
  root.querySelector("[data-act=example]").addEventListener("click", () => {
    if (area.value.trim() && !confirm("要用範例蓋掉目前的內容嗎？")) return;
    area.value = EXAMPLE;
    localStorage.setItem(DRAFT, area.value);
    render(box, check(area.value));
  });
  root.querySelector("[data-act=clear]").addEventListener("click", () => {
    if (area.value.trim() && !confirm("確定要清空嗎？")) return;
    area.value = "";
    localStorage.removeItem(DRAFT);
    box.innerHTML = "";
  });
}
