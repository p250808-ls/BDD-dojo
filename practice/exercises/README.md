# 練習：民國生日解析（素材取自我的長照專案）

我的長照專案匯入個案名冊時，要把各種寫法的出生日期轉成標準日期
（原始程式是裡面的 `parse_birth`）。
這裡把它簡化成一個獨立的練習：**你已經知道它該做什麼，可以專心練測試。**

## 步驟

1. **自己寫** `roc_birth/規格.md` 的 Given / When / Then（不要交給 AI）。
   提示：想想正常寫法有哪幾種、空值、看不懂的、不存在的日期（2 月 30 日）、未來的日期、民國 0 年以前……
2. 請 Claude Code 把你的情境轉成 `roc_birth/test_roc_birth.py`，你逐條檢查。
3. 執行 `uv run pytest exercises`，確認全部是**紅的**。
4. 請 Claude Code 寫 `roc_birth/roc_birth.py` 直到全綠，再請它重構，測試仍要全綠。
5. 寫完才看 `solutions/roc_birth/`，比較你漏了哪些情境。

> 規則：`parse_birth(text, today)` 的 `today` 由呼叫的人傳進來，不在函式裡呼叫 `date.today()`。
> 想想看為什麼？（答案在網站第 3 階段）
