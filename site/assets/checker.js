// 第 1 階段：規格檢查器。只在瀏覽器裡跑，內容存在 localStorage，不會上傳。
// 看得懂兩種寫法：.feature 的中文關鍵字（場景／假設／當／那麼）和舊的「情境 1：……」。
const DRAFT = "bdd-dojo:gwt-draft";

export const EXAMPLE = `# language: zh-TW
功能: 新增一筆支出

  背景:
    假設 使用者已登入

  場景: 正常輸入
    當 輸入「午餐 120」
    那麼 記錄一筆「餐飲」支出 120 元
    而且 回覆「已記錄：午餐 120 元（餐飲）」

  場景大綱: 輸入有問題時說明原因
    當 輸入「<輸入>」
    那麼 回覆「<回覆>」
    而且 不寫入資料庫

    例子: 空值與格式錯誤
      | 輸入      | 回覆                                |
      |           | 請輸入「項目 金額」，例如：午餐 120 |
      | 午餐 一百 | 金額請輸入數字                      |

    例子: 邊界值
      | 輸入         | 回覆                                  |
      | 午餐 0       | 金額要大於 0                          |
      | 午餐 -50     | 金額要大於 0                          |
      | 午餐 1000001 | 金額太大，請確認（上限 1,000,000 元） |

  場景: 剛好等於上限可以記錄
    當 輸入「午餐 1000000」
    那麼 記錄一筆「餐飲」支出 1000000 元`;

// 必看的情境類型：至少要想過一次
export const COVERAGE = [
  { name: "正常情況", re: /正常|成功|一般/ },
  { name: "空值（什麼都沒輸入）", re: /空|「」|沒有輸入|未輸入|沒填|null|None|^\s*\|\s+\|/im },
  { name: "格式錯誤（不是數字、看不懂）", re: /不是數字|看不懂|格式|錯誤|國字|文字/ },
  { name: "邊界值：0", re: /(^|[^\d.,])0(?![\d.,])|零/m },
  { name: "邊界值：負數", re: /負|-\d/ },
  { name: "邊界值：超大或上限", re: /上限|超過|太大|超大|最大|最多/ },
];

const VAGUE = /^(正常|成功|正確|沒問題|順利|OK|可以|運作正常|如預期)[。！]?$/i;
const KEY = {
  given: /^\s*(Given|假設|假如|假定|前提)[\s:：]*/i,
  when: /^\s*(When|當)[\s:：]*/i,
  then: /^\s*(Then|那麼)[\s:：]*/i,
  and: /^\s*(And|But|而且|並且|同時|但是)[\s:：]*/i,
};
const HEAD = /^(場景大綱|劇本大綱|場景|劇本|情境|Scenario Outline|Scenario)\s*([^：:]*?)\s*[：:]\s*(.*)$/i;
const BACKGROUND = /^(背景|Background)\s*[：:]/i;
const EXAMPLES = /^(例子|Examples)\s*[：:]/i;

export function parseScenarios(text) {
  const out = [];
  let cur = null;
  let last = null;
  let background = null;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    if (BACKGROUND.test(line)) {
      background = { given: [] };
      cur = background;
      last = null;
      continue;
    }
    const head = line.match(HEAD);
    if (head) {
      const outline = /大綱|Outline/i.test(head[1]);
      const label = head[2] ? `${head[1]} ${head[2]}` : head[1];
      cur = { title: label + (head[3] ? `：${head[3]}` : ""), outline, given: [], when: [], then: [], rows: 0, hasExamples: false };
      out.push(cur);
      last = null;
      continue;
    }
    if (!cur) continue;
    if (EXAMPLES.test(line) && cur !== background) { cur.hasExamples = true; cur.header = false; continue; }
    if (line.startsWith("|") && cur.hasExamples) {
      if (cur.header) cur.rows += 1; else cur.header = true;
      continue;
    }
    let matched = false;
    for (const k of ["given", "when", "then"]) {
      if (KEY[k].test(line) && cur[k]) {
        cur[k].push(line.replace(KEY[k], "").trim());
        last = k;
        matched = true;
        break;
      }
    }
    if (!matched && KEY.and.test(line) && last && cur[last]) cur[last].push(line.replace(KEY.and, "").trim());
  }
  const bgGiven = background ? background.given : [];
  out.forEach((s) => { s.inheritedGiven = bgGiven.length > 0; });
  return out;
}

export function check(text) {
  const scenarios = parseScenarios(text);
  const problems = [];
  const looksLikeFeature = /^\s*(場景|劇本|功能)\s*[：:]/m.test(text);
  if (looksLikeFeature && !/^\s*#\s*language:\s*zh-TW/m.test(text)) {
    problems.push({ level: "fail", msg: "第一行要寫「# language: zh-TW」，電腦才看得懂中文關鍵字。" });
  }
  scenarios.forEach((s) => {
    if (!s.given.length && !s.inheritedGiven) problems.push({ level: "hint", msg: `${s.title}：沒有「假設」（前提）。如果真的沒有前提可以省略，但先想一下「使用者是什麼狀態」。` });
    if (!s.when.length) problems.push({ level: "fail", msg: `${s.title}：沒有「當」，看不出使用者做了什麼。` });
    if (!s.then.length) problems.push({ level: "fail", msg: `${s.title}：沒有「那麼」，不知道怎樣才算對。` });
    if (s.when.some((w) => !w)) problems.push({ level: "fail", msg: `${s.title}：「當」後面是空的。` });
    if (s.then.some((t) => !t)) problems.push({ level: "fail", msg: `${s.title}：「那麼」後面是空的。` });
    s.then.filter((t) => t && VAGUE.test(t)).forEach((t) =>
      problems.push({ level: "fail", msg: `${s.title}：「那麼 ${t}」太模糊，寫成看得到的結果，例如「回覆「……」」或「記錄一筆 120 元」。` }));
    s.when.filter((w) => w && !/[「"“'\d<]/.test(w)).forEach((w) =>
      problems.push({ level: "hint", msg: `${s.title}：「當 ${w}」沒有具體的輸入值，試著寫出實際輸入，例如「輸入「午餐 120」」。` }));
    if (s.outline && !s.rows) problems.push({ level: "fail", msg: `${s.title}：場景大綱下面要有「例子:」表格，而且至少一列資料。` });
  });
  const coverage = COVERAGE.map((c) => ({ name: c.name, found: c.re.test(text) }));
  const cases = scenarios.reduce((n, s) => n + (s.outline ? s.rows : 1), 0);
  return { scenarios, problems, coverage, cases };
}

function esc(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function render(box, result) {
  const { scenarios, problems, coverage, cases } = result;
  if (!scenarios.length) {
    box.innerHTML = `<p class="summary" data-testid="summary">找不到場景。每個場景用「場景: ……」開頭，下面寫 假設／當／那麼。</p>`;
    return;
  }
  const fails = problems.filter((p) => p.level === "fail").length;
  const missing = coverage.filter((c) => !c.found).length;
  const count = cases === scenarios.length ? `${scenarios.length} 個場景` : `${scenarios.length} 個場景（展開例子後共 ${cases} 個檢查）`;
  const summary = fails === 0 && missing === 0
    ? `${count}，格式都完整，常見的邊界也都想到了。`
    : `${count}，${fails} 個要修正，${missing} 種情況還沒想到。`;
  box.innerHTML = `
    <p class="summary" data-testid="summary">${summary}</p>
    <h4>格式檢查</h4>
    <ul data-testid="problems">${problems.length
      ? problems.map((p) => `<li class="${p.level}">${p.level === "fail" ? "✗" : "△"} ${esc(p.msg)}</li>`).join("")
      : `<li class="pass">✓ 每個場景都有「當」和「那麼」，結果也寫得具體。</li>`}</ul>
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
