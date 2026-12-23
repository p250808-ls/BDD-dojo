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

## 畫面與使用體驗（避免之後大改）

- 畫面照 `ux/設計.json`（使用者用網站的設計工作台做的）和 `specs/畫面.feature` 做。設計檔由使用者決定，跟規格一樣不能自己改；
  覺得設計有問題（例如少了錯誤狀態），停下來用白話說明，由使用者回到工作台修改。
- **規則程式和畫面程式分開**：金額檢查、日期解析這類規則不准寫在畫面裡，畫面只負責呼叫規則、顯示結果。
- **畫面上給使用者看的文字集中在一個文案檔**，不要散在程式各處。
- 設計檔裡每個畫面有幾種狀態（正常、空的、載入中、錯誤、成功），就要做出幾種，不可以省略。
- 改畫面時，規則規格必須照樣全綠；規則規格變紅，代表改畫面動到了規則，要先停下來說明。
- 有畫面的專案，E2E 要包含無障礙檢查（axe），沒有「嚴重」或「重大」等級的問題才算通過。

## 每次修改的流程

1. 在新分支工作，不直接改 `main`。
2. 新功能或修 bug：先確認對應的場景存在而且是紅的，再寫程式。修 bug 時，先把 bug 寫成場景，請使用者確認。
3. 規格裡有還沒接上的句子：`tests/` 平常是鎖住的，先請使用者在訊息開頭打 `#解鎖測試`（只解鎖那一輪），再在 `tests/` 補步驟。
   被測試鎖擋下時要停下來請使用者解鎖，不可以改用腳本或其他指令繞過。
   步驟只負責把引號「」裡的字拿去比對，預期值一律從規格傳進來。
   步驟比對一律用 `assert`：值不對時要是比對沒過，不可以是報錯（例如先把預期值轉成日期或選項，轉不過去就報錯）；
   規格變異測試只把比對沒過算成抓到，報錯會被列為沒辦法檢查。
   「」裡放的是檔名、路徑這類輸入、不是預期答案時，不要為了變成 assert 先加「存在」檢查；讓它報錯、列為沒辦法檢查就好。
4. 測試不可以連真的外部服務（資料庫、LINE、網路、電腦時鐘）：用假的物件，日期由規格的「假設 今天是……」決定。
5. 每次改完跑全部檢查，並把中文報表貼給使用者。只說「測試通過了」不夠。
6. 推上 GitHub、開 PR；PR 說明用白話寫「這次新增或改變了哪些行為、對應哪些場景」。

## 指令

```bash
uv run --group dev ruff check .
uv run --group dev pytest --cov --cov-report=term --cov-report=json:coverage.json \
    --cucumberjson=report.json --junitxml=report.xml
uv run --group dev --group mutation mutmut run && uv run --group mutation mutmut export-cicd-stats
uv run --group dev python tools/spec_mutation.py --out spec-mutation.json      # 規格變異測試
uv run --no-project python tools/report.py report.json --junit report.xml \
    --mutation mutants/mutmut-cicd-stats.json --coverage-json coverage.json --spec-mutation spec-mutation.json \
    --changed-since main                                                       # 中文報表（跟 CI 同一個指令）
uv run --no-project python tools/eol_check.py                                 # 換行檢查（缺 .gitattributes 或有 CRLF 就沒通過）
```

CI 的檢查一律寫成 Python 指令，不依賴 bash，ubuntu 和 windows 各跑一次；變異測試（mutmut）不支援 Windows，只在 ubuntu 跑。

變異測試有「沒抓到」的時候：先用白話告訴使用者「哪個行為改壞了也沒人發現」，建議補哪一句規格，由使用者決定。
規格變異測試（故意改掉規格「」裡的預期值）有「沒抓到」的時候：代表那一句的步驟沒有真的在比對這個值，
要修的是步驟，不是規格；先用白話說明是哪一句，再修。

## 結構

- `ux/設計.json`：畫面與流程設計（使用者用設計工作台做的）
- `specs/`：規格（使用者的），包含 `specs/畫面.feature`
- `tests/`：步驟定義與單元測試（你的）
- `app/`：程式（你的）。[如果改了資料夾名稱，記得同步 pyproject.toml 的 coverage 和 mutmut 設定，並先問使用者]
- `tools/report.py`：中文報表；`tools/spec_mutation.py`：規格變異測試；`tools/eol_check.py`：換行檢查；
  `.github/workflows/ci.yml`：自動關卡
- `.gitattributes`：換行一律 LF（Windows 批次檔 .bat、.cmd 用 CRLF），換行檢查會確認它在
