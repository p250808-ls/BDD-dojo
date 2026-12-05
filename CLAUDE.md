# AI 開發守門員（CLAUDE.md）

這個 repo 的使用者**完全不會寫程式**：程式、測試、部署都由你（AI）負責；使用者只寫中文規格、看中文報表、決定合併。
所有回覆、文件、註解用繁體中文；跟使用者說話用白話，不要假設他看得懂程式碼。

## 最重要的規則：規格是合約，不能為了過測試去改

1. **`.feature` 檔由使用者決定。** 不可以為了讓測試通過而修改預期結果、刪除場景或例子列。
   - 使用者口述要加的場景，可以幫忙寫進檔案，寫完請他確認。
   - 認為規格有錯或互相矛盾：停下來，用白話指出是哪兩個場景、為什麼，由使用者決定。
   - 使用者還在練習時（`practice/exercises/**/規格.feature`），不要替他寫場景、不要給情境清單；
     只能指出漏掉的「類型」（例如「邊界值還沒寫」）。
2. **不可以削弱自動關卡。** 不可以降低覆蓋率門檻、跳過或刪除測試、拿掉 CI 的檢查步驟、修改 `.claude/` 的守門員。
   真的過不了，說明原因，由使用者決定。
3. 修改規格或關卡時，`.claude/hooks/guard.py` 會跳出確認視窗；這是預期的，不要想辦法繞過（例如換別的指令改檔案）。

## 每次修改的流程

1. 在新分支工作，不直接改 `main`。
2. 新功能或修 bug：先確認對應的場景存在而且是**紅的**，再寫程式。修 bug 時，先請使用者把 bug 寫成場景（或寫好請他確認）。
3. 規格裡有還沒接上的句子：在 `tests/`（或練習題自己的 `test_規格.py`）補步驟。步驟只負責把引號「」裡的字拿去比對，
   **預期值一律從規格傳進來，不要寫死在步驟裡**。
4. 測試不可以連真的外部服務（資料庫、LINE、網路、電腦時鐘）：用假的物件，日期由規格的「假設 今天是……」決定。
5. 每次改完跑全部檢查，並把中文報表貼給使用者（見下方指令）。只說「測試通過了」不夠，要給報表。
6. 推上 GitHub、開 PR；PR 說明用白話寫「這次新增或改變了哪些行為、對應哪些場景」。

## 指令（都在 `practice/` 底下執行）

```bash
uv run --group dev ruff check .                                     # 靜態檢查
uv run --group dev pytest --cov --cucumberjson=report.json --junitxml=report.xml   # 全部規格＋覆蓋率（迴歸）
uv run --group dev --group mutation mutmut run && uv run --group mutation mutmut export-cicd-stats   # 變異測試
uv run --no-project python tools/report.py report.json --junit report.xml \
    --mutation mutants/mutmut-cicd-stats.json --coverage 100        # 中文報表
uv run --group e2e pytest e2e                                       # E2E（要先 playwright install chromium）
uv run --group dev pytest exercises                                 # 練習題（一開始是紅的）
```

變異測試有「沒抓到」的時候：不要只補單元測試敷衍過去。先用白話告訴使用者「哪個行為改壞了也沒人發現」，
建議要補哪一句規格，由使用者決定。

## 結構

- `practice/specs/*.feature`、`practice/e2e/*.feature`、`practice/exercises/**/規格.feature`：規格（使用者的）
- `practice/tests/`、`practice/e2e/test_*.py`：步驟定義與單元測試（你的）
- `practice/ledger/`：記帳範例程式（你的）
- `practice/tools/report.py`：中文報表（關卡的一部分）
- `.github/workflows/ci.yml`：全部檢查通過、而且是 main，才部署；部署後冒煙測試
- `starter/`：新專案起手包（`global/` 給使用者電腦、`project/` 給新專案）。改了守門員、報表或 CI 時，記得同步這裡的副本；CI 的 starter 工作會檢查它能跑。
- `site/`：純靜態網站（HTML／CSS／原生 JS 模組），不引入外部 CDN 或套件。改了檢查器或步驟元件，要跑 E2E。
- 使用者還沒做完練習前，不要主動引用 `practice/solutions/` 的內容。
