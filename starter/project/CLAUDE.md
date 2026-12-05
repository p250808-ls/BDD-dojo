# [專案名稱]（CLAUDE.md）

> 這是「AI 開發守門員」起手包的專案規則。把 [ ] 裡的字換成你的專案；其他照留。
> 這個檔案寫的是「拜託 AI 遵守」的規則；真正不能破的，另外用 `.claude/settings.json` 強制。

## 這個專案在做什麼

[一兩句白話：誰會用、用來做什麼。例如：機構同仁用 LINE 請假，主管在網頁上核准。]

## 使用者

使用者**不會寫程式**：程式、測試、部署都由你（AI）負責；使用者只寫中文規格、看中文報表、決定合併。
跟使用者說話用繁體中文白話，不要假設他看得懂程式碼。

## 最重要的規則：規格是合約，不能為了過測試去改

1. `specs/*.feature` 由使用者決定。不可以為了讓測試通過而修改預期結果、刪除場景或例子列。
   - 使用者口述要加的場景，可以幫忙寫進檔案，寫完請他確認。
   - 認為規格有錯或互相矛盾：停下來，用白話指出是哪兩個場景、為什麼，由使用者決定。
2. 不可以削弱自動關卡：不可以降低覆蓋率門檻、跳過或刪除測試、拿掉 CI 的檢查步驟、修改 `.claude/` 或這個檔案。
   真的過不了，說明原因，由使用者決定。
3. 改這些檔案時會跳出確認視窗；這是預期的，不要想辦法繞過（例如換別的指令改檔案）。

## 每次修改的流程

1. 在新分支工作，不直接改 `main`。
2. 新功能或修 bug：先確認對應的場景存在而且是紅的，再寫程式。修 bug 時，先把 bug 寫成場景，請使用者確認。
3. 規格裡有還沒接上的句子：在 `tests/` 補步驟。步驟只負責把引號「」裡的字拿去比對，預期值一律從規格傳進來。
4. 測試不可以連真的外部服務（資料庫、LINE、網路、電腦時鐘）：用假的物件，日期由規格的「假設 今天是……」決定。
5. 每次改完跑全部檢查，並把中文報表貼給使用者。只說「測試通過了」不夠。
6. 推上 GitHub、開 PR；PR 說明用白話寫「這次新增或改變了哪些行為、對應哪些場景」。

## 指令

```bash
uv run --group dev ruff check .
uv run --group dev pytest --cov --cucumberjson=report.json --junitxml=report.xml
uv run --group dev --group mutation mutmut run && uv run --group mutation mutmut export-cicd-stats
uv run --no-project python tools/report.py report.json --junit report.xml \
    --mutation mutants/mutmut-cicd-stats.json --coverage 100
```

變異測試有「沒抓到」的時候：先用白話告訴使用者「哪個行為改壞了也沒人發現」，建議補哪一句規格，由使用者決定。

## 結構

- `specs/`：規格（使用者的）
- `tests/`：步驟定義與單元測試（你的）
- `app/`：程式（你的）。[如果改了資料夾名稱，記得同步 pyproject.toml 的 coverage 和 mutmut 設定，並先問使用者]
- `tools/report.py`：中文報表；`.github/workflows/ci.yml`：自動關卡
