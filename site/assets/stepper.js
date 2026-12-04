// 第 2 階段：一步一步走「紅 → 綠 → 重構」。程式碼用 textContent 放進去，不用跳脫。
export const STEPS = [
  {
    phase: "red", title: "第 1 輪・紅：先寫情境 1 的測試",
    text: "還沒有任何實作，只寫測試。測試名稱就是情境名稱；斷言就是 Then。",
    file: "tests/test_parser.py",
    code: `from ledger.parser import Expense, parse_expense


def test_正常輸入_記錄餐飲支出():
    # When
    result = parse_expense("午餐 120")
    # Then
    assert result == Expense(item="午餐", category="餐飲", amount=120)`,
    run: `$ uv run pytest
E   ImportError: cannot import name 'parse_expense' from 'ledger.parser'
1 error`,
    ok: false,
    why: "一定要先看到它失敗。沒看過紅燈的測試，你不知道它是不是真的有在檢查東西。",
  },
  {
    phase: "green", title: "第 1 輪・綠：用最少的程式讓它通過",
    text: "最少到什麼程度？連「寫死答案」都可以。這叫 Fake it：先讓燈變綠，下一個測試會逼你寫出真正的邏輯。",
    file: "ledger/parser.py",
    code: `from dataclasses import dataclass


@dataclass(frozen=True)
class Expense:
    item: str
    category: str
    amount: int


def parse_expense(text):
    return Expense("午餐", "餐飲", 120)   # 先寫死`,
    run: `$ uv run pytest
.
1 passed`,
    ok: true,
    why: "看起來很蠢，但它確認了測試、import、資料結構都接對了。卡住的時候，退回這種小步伐最有用。",
  },
  {
    phase: "red", title: "第 2 輪・紅：加一個例子，讓寫死的答案撐不住",
    text: "這叫三角定位（Triangulation）：用第二個例子逼出一般化的邏輯。這裡用 parametrize 一次列多組。",
    file: "tests/test_parser.py",
    code: `import pytest


@pytest.mark.parametrize(("text", "expected"), [
    ("午餐 120", Expense("午餐", "餐飲", 120)),
    ("捷運 30", Expense("捷運", "交通", 30)),
    ("衛生紙 89", Expense("衛生紙", "其他", 89)),
])
def test_正常輸入(text, expected):
    assert parse_expense(text) == expected`,
    run: `$ uv run pytest
.FF
E   AssertionError: assert Expense(item='午餐', category='餐飲', amount=120)
                        == Expense(item='捷運', category='交通', amount=30)
2 failed, 1 passed`,
    ok: false,
    why: "失敗訊息有清楚寫出「預期」和「實際」，這就是 assert 的好處，不用自己 print。",
  },
  {
    phase: "green", title: "第 2 輪・綠：寫出真正的解析和分類",
    text: "現在才寫一般化的邏輯。只寫讓這三個例子通過需要的程式，不多寫。",
    file: "ledger/parser.py",
    code: `CATEGORIES = {
    "餐飲": ("早餐", "午餐", "晚餐", "宵夜", "飲料"),
    "交通": ("公車", "捷運", "計程車", "油錢"),
}


def parse_expense(text):
    item, amount = text.split()
    category = "其他"
    for name, words in CATEGORIES.items():
        if item in words:
            category = name
    return Expense(item, category, int(amount))`,
    run: `$ uv run pytest
...
3 passed`,
    ok: true,
    why: "注意這裡還沒處理錯誤輸入。不是忘了，是還沒有測試要求它——下一輪再來。",
  },
  {
    phase: "red", title: "第 3 輪・紅：錯誤和邊界值",
    text: "把第 1 階段寫的錯誤情境、邊界值情境轉成測試。用 pytest.raises 檢查「應該丟出錯誤」。",
    file: "tests/test_parser.py",
    code: `@pytest.mark.parametrize(("text", "message"), [
    ("午餐 一百", "金額請輸入數字"),
    ("午餐 0", "金額要大於 0"),
    ("午餐 -50", "金額要大於 0"),
    ("午餐 1000001", "金額太大，請確認（上限 1,000,000 元）"),
], ids=["不是數字", "零元", "負數", "超過上限"])
def test_輸入錯誤要回覆原因(text, message):
    with pytest.raises(ExpenseError) as exc:
        parse_expense(text)
    assert str(exc.value) == message`,
    run: `$ uv run pytest
...FFFF
FAILED test_輸入錯誤要回覆原因[不是數字] - ValueError: invalid literal for int()
FAILED test_輸入錯誤要回覆原因[零元] - Failed: DID NOT RAISE
FAILED test_輸入錯誤要回覆原因[負數] - Failed: DID NOT RAISE
FAILED test_輸入錯誤要回覆原因[超過上限] - Failed: DID NOT RAISE
4 failed, 3 passed`,
    ok: false,
    why: "ids 讓失敗的那一行直接寫出是哪個情境，比 [text2] 好讀很多。",
  },
  {
    phase: "green", title: "第 3 輪・綠：一條一條補檢查",
    text: "先在 parse_expense 裡直接加 if，能過就好。程式有點亂沒關係，下一步就是要整理它。",
    file: "ledger/parser.py",
    code: `class ExpenseError(ValueError):
    pass


def parse_expense(text):
    item, raw = text.split()
    if not raw.lstrip("-").isdigit():
        raise ExpenseError("金額請輸入數字")
    amount = int(raw)
    if amount <= 0:
        raise ExpenseError("金額要大於 0")
    if amount > 1000000:
        raise ExpenseError("金額太大，請確認（上限 1,000,000 元）")
    category = "其他"
    for name, words in CATEGORIES.items():
        if item in words:
            category = name
    return Expense(item, category, amount)`,
    run: `$ uv run pytest
.......
7 passed`,
    ok: true,
    why: "全綠了，這時候才可以放心改結構。",
  },
  {
    phase: "refactor", title: "第 3 輪・重構：整理結構，行為不變",
    text: "把金額檢查、分類拆成小函式，上限改成常數。重構只改「長相」，不加新行為；每改一小步就跑一次測試。",
    file: "ledger/parser.py",
    code: `MAX_AMOUNT = 1_000_000


def categorize(item):
    for name, words in CATEGORIES.items():
        if item in words:
            return name
    return "其他"


def parse_amount(raw):
    if not re.fullmatch(r"-?\\d+", raw):
        raise ExpenseError("金額請輸入數字")
    amount = int(raw)
    if amount <= 0:
        raise ExpenseError("金額要大於 0")
    if amount > MAX_AMOUNT:
        raise ExpenseError(f"金額太大，請確認（上限 {MAX_AMOUNT:,} 元）")
    return amount


def parse_expense(text):
    item, raw = text.split()
    return Expense(item, categorize(item), parse_amount(raw))`,
    run: `$ uv run pytest
.......
7 passed`,
    ok: true,
    why: "測試完全沒改，還是全綠，所以你知道重構沒有改壞東西。這就是「商業邏輯不怕改壞」的意思。接下來的空值、小數、全形數字，就是你自己再走幾輪的練習。",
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
      if (/passed$/.test(line) && !/failed/.test(line)) span.className = "ok";
      else if (/^(E |FAILED|\d+ failed|\d+ error)/.test(line)) span.className = "ng";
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
