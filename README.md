# BDD 道場

一個人開發的測試學習網站：從 **Given / When / Then 寫驗收條件**和 **pytest 做 TDD** 入手，
再學 mock 處理外部依賴，需要時才學 Playwright E2E。不學整套 BDD／ATDD 框架。

## 打開網站

線上版：<https://p250808-ls.github.io/BDD-dojo/>（推到 main 時由 GitHub Actions 自動發佈）

本機開（網站是純 HTML／CSS／JS，不用安裝套件）：

```bash
python -m http.server 8000 -d site
```

再開 <http://localhost:8000>。（直接雙擊 `site/index.html` 也看得到內容，但 JS 模組在 `file://` 下不會執行，檢查器和進度要用上面的方式。）

## 跑練習程式

需要 Python 3.12+ 與 [uv](https://docs.astral.sh/uv/)。

```bash
cd practice
uv run --group dev pytest                 # 記帳範例＋參考解答（應該全綠）
uv run --group dev pytest exercises       # 你的練習（一開始是紅的）
uv run --group e2e playwright install chromium
uv run --group e2e pytest e2e             # 第 4 階段：用 Playwright 測這個網站
```

## 內容

| 路徑 | 內容 |
|---|---|
| `site/` | 學習網站：總覽、4 個階段、練習素材、搭配 Claude Code 的練法；含驗收條件檢查器、紅綠重構步驟 |
| `practice/specs/` | 第 1 階段：「新增一筆支出」的 13 個情境 |
| `practice/ledger/`、`practice/tests/` | 第 2、3 階段：記帳範例的實作與測試（純函式＋fake／Mock） |
| `practice/e2e/` | 第 4 階段：Playwright 測網站本身的 4 條關鍵路徑 |
| `practice/exercises/` | 練習題：民國生日解析（取自我的長照專案 `parse_birth`） |
| `practice/solutions/` | 參考解答（做完再看） |

學習進度存在瀏覽器的 localStorage，不會上傳。
