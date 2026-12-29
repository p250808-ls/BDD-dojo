// 第 2 階段：一步一步走「紅 → 綠 → 重構」——從不會寫程式的人看到的角度。
// 每一步：你對 AI 說什麼、規格長怎樣、你看到的中文報表。內容用 textContent 放進去，不用跳脫。
export const STEPS = [
  {
    phase: "red", title: "第 1 輪・紅：規格寫好，先執行一次",
    text: "你只寫了規格，還沒有任何程式。對 AI 說：「執行測試，給我中文報表。先不要寫程式。」",
    file: "specs/新增一筆支出.feature（你寫的）",
    code: `場景: 正常輸入
  假設 使用者已登入
  當 輸入「午餐 120」
  那麼 記錄一筆「餐飲」支出 120 元`,
    run: `❌ 有問題，不能合併，也不會上線。 把下面的內容貼給 AI，請它修正。
你寫的場景：0 個通過、1 個沒通過。

❌ 正常輸入
   卡在：當 輸入「午餐 120」
   原因：功能還沒寫：請 AI 寫程式讓它通過`,
    why: "一定要先看到紅燈。紅燈證明你的規格真的有被電腦執行；從來沒紅過的檢查，你不知道它有沒有在檢查。",
  },
  {
    phase: "red", title: "第 1 輪・紅：出現新句型時",
    text: "如果你用了一句電腦還沒學過的話，報表會直接告訴你是哪一句。對 AI 說：「替這句規格補上步驟，不可以改規格。」",
    file: "specs/新增一筆支出.feature",
    code: `  那麼 記錄一筆「餐飲」支出 120 元
  而且 這筆支出記在這位使用者名下   ← 新句型`,
    run: `❌ 正常輸入
   卡在：這筆支出記在這位使用者名下
   原因：這句規格還沒有對應的程式：請 AI 補上步驟（不可以改規格）`,
    why: "你寫的每一句話，AI 都要接上對應的檢查。漏接一句，報表就不會是綠的，所以 AI 沒辦法偷偷跳過你的要求。",
  },
  {
    phase: "green", title: "第 1 輪・綠：請 AI 寫程式",
    text: "對 AI 說：「寫程式讓報表全綠。不可以改 .feature 檔。」AI 寫完，你只看報表，不用讀程式。",
    file: "（程式由 AI 寫，你不用打開）",
    code: `ledger/parser.py
ledger/service.py`,
    run: `✅ 這一關全部通過。 還要等 GitHub 上其他的檢查也全綠（例如 E2E），才可以合併、上線。
你寫的場景：1 個通過、0 個沒通過。

✅ 正常輸入`,
    why: "「午餐 120」「餐飲」「120 元」這些預期結果寫在你的規格裡，AI 改不到。它只能改程式去符合你，不能反過來。",
  },
  {
    phase: "red", title: "第 2 輪・紅：加一列例子",
    text: "想到 0 元的情況？不用新寫一段，在表格加一列就好。加完先執行，確認它是紅的。",
    file: "specs/新增一筆支出.feature",
    code: `場景大綱: 輸入有問題時說明原因，而且不記錄
  當 輸入「<輸入>」
  那麼 回覆「<回覆>」

  例子: 邊界值
    | 輸入   | 回覆         |
    | 午餐 0 | 金額要大於 0 |   ← 新加的一列`,
    run: `❌ 輸入有問題時說明原因，而且不記錄（午餐 0-金額要大於 0）
   卡在：那麼 回覆「金額要大於 0」
   原因：結果和規格不一樣：應該回覆「金額要大於 0」，實際回覆 ['已記錄：午餐 0 元（餐飲）']`,
    why: "報表把「應該」和「實際」並排給你看。你不用懂程式，也看得出系統把 0 元記下來了，這就是一個真正的錯誤。",
  },
  {
    phase: "green", title: "第 2 輪・綠：修好，舊的也一起確認",
    text: "對 AI 說：「把報表貼給你，請修到全綠，不可以改規格。」每次都是全部場景重跑，不是只跑新的那一個。",
    file: "（程式由 AI 改）",
    code: `ledger/parser.py`,
    run: `✅ 這一關全部通過。 還要等 GitHub 上其他的檢查也全綠（例如 E2E），才可以合併、上線。
你寫的場景：2 個通過、0 個沒通過。

✅ 正常輸入                       ← 舊的也重新確認過
✅ 輸入有問題時說明原因（午餐 0）`,
    why: "這就是迴歸測試：改了 B，A 也自動重新檢查。只要 A 的場景還在，改 B 時把 A 弄壞，報表就會變紅。",
  },
  {
    phase: "refactor", title: "第 3 輪・重構：讓 AI 整理程式",
    text: "功能都對了以後，對 AI 說：「重構程式讓它好讀、好改。規格和測試都不能動，做完給我報表。」",
    file: "（程式由 AI 整理）",
    code: `ledger/parser.py`,
    run: `✅ 這一關全部通過。 還要等 GitHub 上其他的檢查也全綠（例如 E2E），才可以合併、上線。

防止「改 A 壞 B」的自動檢查
✅ 變異測試：故意把程式改壞 74 次，測試抓到 74 次
✅ 覆蓋率：有 100% 的程式被測試跑到`,
    why: "重構前後報表一樣全綠，你就知道 AI 整理程式時沒有改壞任何行為。變異測試再進一步確認：這些測試是真的抓得到錯，不是擺著好看。（74 次只算記帳範例程式。）",
  },
];

const LABEL = { red: "紅", green: "綠", refactor: "重構" };

export function mount(root) {
  let i = 0;
  const dots = root.querySelector(".steps");
  dots.innerHTML = STEPS.map((s, n) =>
    `<button type="button" class="dot ${s.phase}" data-n="${n}">${n + 1}・${LABEL[s.phase]}</button>`).join("");
  const $ = (sel) => root.querySelector(sel);
  function show() {
    const s = STEPS[i];
    dots.querySelectorAll(".dot").forEach((d, n) => {
      if (n === i) d.setAttribute("aria-current", "step");
      else d.removeAttribute("aria-current");
    });
    $(".phase").className = `phase ${s.phase}`;
    $(".phase").textContent = LABEL[s.phase];
    $(".s-title").textContent = s.title;
    $(".s-text").textContent = s.text;
    $(".s-file").textContent = s.file;
    $(".s-code").textContent = s.code;
    $(".s-run").innerHTML = "";
    s.run.split("\n").forEach((line) => {
      const span = document.createElement("span");
      if (line.includes("✅")) span.className = "ok";
      else if (line.includes("❌")) span.className = "ng";
      span.textContent = line + "\n";
      $(".s-run").appendChild(span);
    });
    $(".s-why").textContent = s.why;
    $("[data-act=prev]").disabled = i === 0;
    $("[data-act=next]").disabled = i === STEPS.length - 1;
    $(".s-count").textContent = `${i + 1} / ${STEPS.length}`;
  }
  dots.addEventListener("click", (e) => {
    const n = e.target.closest(".dot")?.dataset.n;
    if (n !== undefined) { i = Number(n); show(); }
  });
  $("[data-act=prev]").addEventListener("click", () => { if (i > 0) { i--; show(); } });
  $("[data-act=next]").addEventListener("click", () => { if (i < STEPS.length - 1) { i++; show(); } });
  show();
}
