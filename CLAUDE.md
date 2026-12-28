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
   `tests/` 被 `.claude/hooks/test_lock.py`（測試鎖）擋下時也一樣。

## 畫面與使用體驗（避免之後大改）

- 這個 repo 的學習網站（`site/`）沒有設計檔，畫面規格就是 `practice/e2e/網站.feature`。
  用起手包做的新專案，才會有使用者用設計工作台做的設計檔和畫面規格（放法見 `starter/project/CLAUDE.md`）；
  設計檔由使用者決定，跟規格一樣不能自己改。覺得設計有問題（例如少了錯誤狀態），停下來用白話說明，由使用者回到工作台修改。
- **規則程式和畫面程式分開**：金額檢查、日期解析這類規則不准寫在畫面裡，畫面只負責呼叫規則、顯示結果。
- **畫面上給使用者看的文字集中在一個文案檔**，不要散在程式各處。
- 設計檔裡每個畫面有幾種狀態（正常、空的、載入中、錯誤、成功），就要做出幾種，不可以省略。
- 改畫面時，規則規格必須照樣全綠；規則規格變紅，代表改畫面動到了規則，要先停下來說明。
- 有畫面的專案，E2E 要包含無障礙檢查（axe），沒有「嚴重」或「重大」等級的問題才算通過。

## 章節（加章、刪章、改章名、換順序）

- **側欄的章節清單是唯一的標準**（`site/assets/app.js` 的 `PAGES`）：先改這裡，其他地方全部照它改。
- 要一起改的地方：
  - 每一頁的「上一章／下一章」按鈕（連結和文字）
  - 分頁標題（`<title>`）
  - 頁首寫的章號和名稱
  - 簡報（`site/deck/index.html`）：「學習路線」那一頁的章號、名稱和章數，以及每一章的介紹頁
- `practice/e2e/網站.feature` 的 4 個「章節連貫」場景（照下一章走完、照上一章倒著走、各處章號名稱一致、簡報章節跟網站一樣）
  要保持綠燈；有一個變紅，代表還有地方沒跟上，補齊再開 PR，不可以改這些場景來遷就。

## 每次修改的流程

1. 在新分支工作，不直接改 `main`。
2. 新功能或修 bug：先確認對應的場景存在而且是**紅的**，再寫程式。修 bug 時，先請使用者把 bug 寫成場景（或寫好請他確認）。
3. 規格裡有還沒接上的句子：`tests/` 平常是鎖住的，先請使用者在訊息開頭打 `#解鎖測試`（只解鎖那一輪），
   再在 `tests/`（或練習題自己的 `test_規格.py`）補步驟。被測試鎖擋下時要停下來請使用者解鎖，不可以改用腳本或其他指令繞過。
   步驟只負責把引號「」裡的字拿去比對，
   **預期值一律從規格傳進來，不要寫死在步驟裡**。
   **步驟比對一律用 `assert`**：值不對時要是比對沒過（AssertionError），不可以是報錯（例如先把預期值轉成日期、列舉或讀成檔案才比對，轉不過去就報錯）。
   規格變異測試只把比對沒過算成抓到，步驟報錯會被列為沒辦法檢查。
   「」裡放的是檔名、路徑這類輸入、不是預期答案時，不要為了變成 assert 先加「存在」檢查；讓它報錯、列為沒辦法檢查就好。
4. 測試不可以連真的外部服務（資料庫、LINE、網路、電腦時鐘）：用假的物件，日期由規格的「假設 今天是……」決定。
5. 每次改完跑全部檢查，並把中文報表貼給使用者（見下方指令）。只說「測試通過了」不夠，要給報表。
6. 推上 GitHub、開 PR；PR 說明用白話寫「這次新增或改變了哪些行為、對應哪些場景」。
7. **合併由使用者決定**：使用者說要合併才合併，不要自己決定合併。
8. 合併後確認 main 上的「部署網站」「部署到 Cloudflare」和兩個「上線後冒煙測試」都綠了，再跟使用者回報。

## 指令（都在 `practice/` 底下執行）

```bash
uv run --group dev ruff check .                                     # 靜態檢查
uv run --group dev pytest --cov --cov-report=term --cov-report=json:coverage.json \
    --cucumberjson=report.json --junitxml=report.xml                # 全部規格＋覆蓋率（迴歸）
uv run --group dev --group mutation mutmut run && uv run --group mutation mutmut export-cicd-stats   # 變異測試
uv run --group dev python tools/spec_mutation.py --out spec-mutation.json   # 規格變異測試
uv run --no-project python tools/report.py report.json --junit report.xml \
    --mutation mutants/mutmut-cicd-stats.json --coverage-json coverage.json \
    --spec-mutation spec-mutation.json --changed-since main                 # 中文報表（跟 CI 同一個指令；覆蓋率門檻照 pyproject.toml）
uv run --no-project python tools/eol_check.py                            # 換行檢查（缺 .gitattributes 或有 CRLF 就沒通過）
python tools/check_env.py                                                # 環境檢查：uv、git 有沒有裝（只列出 winget 安裝指令，不會自己裝）
uv run --group e2e pytest e2e                                       # E2E（要先 playwright install chromium）
uv run --group dev pytest exercises                                 # 練習題（一開始是紅的）
```

變異測試有「沒抓到」的時候：不要只補單元測試敷衍過去。先用白話告訴使用者「哪個行為改壞了也沒人發現」，
建議要補哪一句規格，由使用者決定。

## 結構

- `practice/specs/*.feature`、`practice/e2e/*.feature`、`practice/exercises/**/規格.feature`：規格（使用者的）
- `practice/tests/`、`practice/e2e/test_*.py`：步驟定義與單元測試（你的）
- `practice/ledger/`：記帳範例程式（你的）
- `practice/ecommerce_security/features/*.feature`：第 8 章電商資安規格（使用者的；既有場景不可改，只能在檔尾或新檔新增場景）
- `practice/ecommerce_security/`（features 以外）：示範商店與步驟定義（你的）；CI 只跑安全版，`SHOP_IMPL=vulnerable` 才跑漏洞版
- `practice/tools/report.py`：中文報表（關卡的一部分）
- `practice/tools/spec_mutation.py`：規格變異測試（關卡的一部分）
- `practice/tools/eol_check.py`：換行檢查（關卡的一部分）
- `practice/tools/clean_error.py`：錯誤訊息寫進報表前，先遮住金鑰和電腦路徑（關卡的一部分）
- `practice/tools/security.py`：把資安工具的結果整理成白話（關卡的一部分；給起手包用，這個 repo 自己的 CI 還沒有跑資安檢查）
- CI 的檢查一律寫成 Python 指令，不依賴 bash，ubuntu 和 windows 各跑一次；變異測試（mutmut）不支援 Windows，只在 ubuntu 跑。
- `.github/workflows/ci.yml`：全部檢查通過、而且是 main，才部署；部署後冒煙測試
- `starter/`：新專案起手包（`global/` 給使用者電腦、`project/` 給新專案）。改了守門員、報表或 CI 時，記得同步這裡的副本；
  CI 的 starter 工作會檢查它能跑，`practice/specs/專案一致.feature` 會檢查守門員、測試鎖、報表、規格變異測試和資安整理程式的副本跟主程式一模一樣。
- `site/ux.html`＋`site/assets/ux-designer.js`：設計工作台（第 1 章，筆記模式＋自由模式）；改了它要跑 E2E。
  通用狀況清單和試跑的判斷規則在 `site/assets/ux-situations.js`，畫面只呼叫它。
- `site/`：純靜態網站（HTML／CSS／原生 JS 模組），不引入外部 CDN 或套件。改了檢查器或步驟元件，要跑 E2E。
- 使用者還沒做完練習前，不要主動引用 `practice/solutions/` 的內容。

## 踩過的坑

- CI 裡用 git 列出中文檔名時要加 `-c core.quotepath=false`，否則路徑會變成 `\346\226...` 這種跳脫字元，比對不到檔案。
- Windows 上直接打 `bash` 可能叫到 WSL（`C:\Windows\System32\bash.exe`），不是 Claude Code 用的 Git Bash；測試要模擬 Claude Code 時，要明確找 Git Bash。
- Windows 讀子程式輸出、印出 ✅❌ 時預設不是 UTF-8：`subprocess` 要加 `encoding="utf-8"`，程式開頭把 stdout 改成 UTF-8。
- repo 是私人的：CI 的部署工作要有 `permissions: contents: read` 才下載得到程式碼，不要拿掉。
- 設計工作台預設是筆記模式（引導模式已拿掉）；畫面、拖拉、點畫布上的元件、新增和調整畫面只有自由模式才有，E2E 步驟要先切到自由模式（`practice/e2e/test_網站.py` 的 `_free_mode`）。
- 網站內建簡報 `site/deck/index.html` 是使用者放在 claude.ai 上的面試簡報（Slides）的複本：改了這裡，要提醒使用者同步那一份。
