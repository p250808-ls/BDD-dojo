---
name: apply-gatekeeper
description: 幫目前的專案套上「AI 開發守門員」起手包：中文規格直接執行、規格鎖、自動關卡與中文報表。使用者說「套上守門員」、「套用守門員」、「apply gatekeeper」，或要替新專案加上規格與自動檢查時使用。
---

# 套上 AI 開發守門員

使用者不會寫程式。全程用繁體中文白話說明，做完給他看中文報表。

## 步驟

1. **確認環境**：執行 `git --version` 和 `uv --version`。守門員每個動作都靠 uv 執行，沒有 uv 會擋下所有修改；下載起手包要用 git。
   缺了就停下來，把缺什麼、安裝指令和來源列給使用者，**使用者同意才裝，不要自己裝**：

   | 程式 | 安裝指令（Windows，來源是微軟官方的 winget） | Mac、Linux |
   |---|---|---|
   | uv | `winget install --id astral-sh.uv -e --source winget` | 官方安裝說明 https://docs.astral.sh/uv/getting-started/installation/ |
   | git | `winget install --id Git.Git -e --source winget` | 官方安裝說明 https://git-scm.com/downloads |

   裝好後請使用者關掉再重開終端機和 Claude Code，再檢查一次。
   Python 套件不用在這裡裝：第 7 步跑檢查時，uv 只從 PyPI 下載，照 `uv.lock` 記的指紋核對（`uv sync --locked`），對不上就停下來、不會裝。
   複製到專案以後，`tools/check_env.py` 是同一份檢查，換電腦時可以跑 `python tools/check_env.py` 再檢查一次。
   接著確認目前資料夾是 git repo，不是的話先問使用者要不要 `git init`。
   完成：`git --version` 和 `uv --version` 都有版本號，目前資料夾是 git repo。
2. **下載起手包**：在暫存資料夾執行 `git clone --depth 1 https://github.com/p250808-ls/BDD-dojo`，起手包在 `starter/project/`。失敗就停下來告訴使用者。完成：`starter/project/` 存在。
3. **檢查會不會蓋到東西**：拿 `starter/project/` 裡的每個檔案（含點開頭的，例如 `.gitattributes`；也包含 `tools/eol_check.py`、`tools/check_env.py`）和專案比對，已經存在的列給使用者，每一個都問他要「保留原本的」「換成起手包的」還是「合併」，不要直接覆蓋。專案原本就有審查員（`.claude/agents/` 裡的審查或審核員）時，建議「合併」：保留原本的專案重點，不要變成兩個審查員。完成：每個重複的檔案都有使用者的決定。
4. **複製到專案**：專案裡有 `.py`、`pyproject.toml`、`requirements.txt`，或是全新的空資料夾，就算 Python 專案。
   - Python 專案：照第 3 步的決定，複製 `starter/project/` 的全部檔案（含 `.claude/`、`.github/`、`.gitignore`、`.gitattributes` 這些點開頭的）。
     `.gitattributes` 讓換行在每台電腦都一樣，`tools/eol_check.py` 會檢查它。
   - 不是 Python：只複製 `CLAUDE.md` 和 `.claude/`（規格鎖與守門員）；`specs/` 不複製，照它的寫法替這個專案寫規格。
     用白話告訴使用者原因：起手包的範例規格和步驟是給 Python 專案用的，直接複製到別種專案跑不起來，所以只參考寫法、替這個專案重新寫。
     也告訴他：自動關卡和中文報表要依專案語言另外接，問他要不要現在做。
   - 用什麼語言：使用者不會寫程式，**不要直接問他「有沒有用 JavaScript」**。
     規劃時已經選好的（專案文件或 `CLAUDE.md` 有寫），直接照用，不再問一次。
     還沒選的，先問清楚專案要做什麼，再用白話建議一種、說明原因和缺點，列出 2 到 3 個選項讓他選：
     | 要做的東西 | 建議 |
     |---|---|
     | 後台、訂單、報表、AI、資料處理 | Python（畫面也由 Python 產生，加少量 JavaScript） |
     | 內容為主的網站、教材 | Python 產生網頁＋少量 JavaScript |
     | 拖拉、白板、多人同時編輯 | TypeScript 和前端框架（起手包還沒有這種專案的自動檢查，要先說清楚） |
     Python 專案有用到 JavaScript 或 TypeScript：照 `starter/optional/javascript/README.md` 裝上選配的檢查。
     它的第一段寫了哪些專案可以裝；只有 JavaScript、沒有 Python 的專案，或用了前端框架的，還不支援，不要裝。
     沒有用到：不要裝。使用者的選擇寫進專案 `CLAUDE.md`。
   - 畫面審查員（`.claude/agents/design-reviewer.md`）只給有畫面的專案。先問使用者：「這個專案有沒有給人看的畫面，例如網頁或後台？」
     - 有：留著，第 5 步一起填設定。Python 專案再照 `starter/optional/web/README.md` 裝上選配的網頁畫面檢查
       （用真的瀏覽器打開每一頁；還沒有任何網頁時先不裝，做出第一頁再裝，並在專案 `CLAUDE.md` 記一句）。再問一句：「要不要放外觀設計技能？還沒決定顏色和字體時，它可以幫你提案，你同意後才做畫面。」
       - 要：把整個 `starter/optional/frontend-design-zh/` 資料夾（含 `LICENSE.txt`）複製到專案的 `.claude/skills/frontend-design-zh/`。
         專案裡已經有同名的，先問使用者要保留原本的還是換掉，不要直接覆蓋。
       - 不要或還不確定：不複製。
     - 沒有：不複製這個檔案。
     - 還不確定：留著，設定先不填，第一次做畫面之前再問。
   - 問使用者：「這個專案要不要存資料？會不會有好幾個客戶共用同一套系統？」
     Python 專案用 PostgreSQL：照 `starter/optional/database/README.md` 裝上選配的資料庫檢查
     （還沒有任何資料表時先不裝，做出第一張表再裝，並在專案 `CLAUDE.md` 記一句）。
     用別的資料庫：還不支援，不要裝，照實告訴使用者。不存資料：不要裝。
   完成：列出複製了哪些檔案，使用者選了語言，也回答了有沒有畫面、要不要存資料；有畫面時，也回答了要不要放外觀設計技能。
5. **填專案說明**：請使用者用一兩句話說明專案在做什麼，填進 `CLAUDE.md` 的 [ ] 處（改這個檔案會跳確認視窗，這是正常的）。完成：`CLAUDE.md` 裡沒有剩下 [ ]。
   專案有畫面時，再替 `design-reviewer.md` 最後的〈這個專案的設定〉擬好內容：定案的設計放在哪裡、要檢查哪些寬度。
   使用者同意後才填；還沒有定案的設計就寫「還沒有」，不可以自己編一個標準。
6. **問要不要套用 PII Guard**（送給 AI 之前先遮個資）：先讀第 2 步下載的 `starter/optional/PII-Guard.md`，再問使用者：
   「這個專案的程式會不會把文字送給 Claude 或 OpenAI？內容可能有姓名、身分證、電話、地址或生日嗎？」
   依文件的表格給建議，由使用者選「要」「不用」「還不確定」，**不要自己決定**。同時告訴他：目前是訓練用、只能用假個資，也不保證全部抓到。
   - 要：照文件的「給 AI 的套用步驟」做。
   - 不用：不加任何東西。
   - 還不確定：在專案 `CLAUDE.md` 記一句「PII Guard 還沒決定；第一次寫呼叫 AI 的程式之前，先問使用者」。
   完成：使用者選了「要」「不用」或「還不確定」，而且照他的選擇做完。
7. **跑一次確認會動**（Python 專案）：照專案 `CLAUDE.md`〈指令〉跑測試、規格變異測試、中文報表和換行檢查（`tools/eol_check.py`），把報表貼給使用者。範例規格「成績等第」應該 15 個檢查全綠，規格預期值每一個改掉都抓得到，換行檢查通過。不是全綠就停下來說明原因，不可以改規格或關卡讓它變綠。完成：使用者看到報表。
8. **問要不要啟用「提交前檢查金鑰」**（Python 專案）：說明它會在每次提交前找金鑰，要先裝 gitleaks，沒裝就不能提交，而且每台電腦要各做一次；不啟用時，仍有 CI 的資安檢查把關。
   - 要：電腦沒有 gitleaks 時，先給使用者安裝指令（Windows：`winget install --id Gitleaks.Gitleaks -e --source winget`；Mac、Linux 看 https://github.com/gitleaks/gitleaks#installing ），同意才裝；再執行 `git config core.hooksPath .githooks`。專案原本就有設定 `core.hooksPath` 時，先告訴使用者，不要直接蓋掉。
   - 不要：不用做任何事。
   完成：使用者選了要或不要，而且照他的選擇做完。
9. **刪掉暫存的 clone**。完成：暫存資料夾已經不在。
10. **說明接下來**：
   - 範例 `specs/成績等第.feature` 和 `app/grade.py` 只是示範，可以請 AI 換成真正的功能。
   - 有畫面的功能，照 `ux/README.md` 到設計工作台畫好畫面；沒有 `ux/README.md` 的專案，直接給設計工作台網址 https://p250808-ls.github.io/BDD-dojo/ux.html（打不開時用同一份的 https://bdd-dojo.pages.dev/ux）。
     畫好後，把下載的 `設計.json` 放到 `ux/`、`畫面.feature` 放到 `specs/`。
   - 有放外觀設計技能時：設計檔放好之後，可以輸入 `/frontend-design-zh`，請它提顏色和字體。剛放進去要重開 Claude Code 才找得到。
   - 推上 GitHub 後，到 Settings → Rules → Rulesets 替 `main` 開分支保護（這一步要使用者自己按）：Active、目標 default branch，
     勾 Restrict deletions、Block force pushes、Require a pull request（Required approvals 設 0）、Require status checks
     （用 Add checks 打字搜尋，加入 CI 每個工作的名稱，包含「資安檢查」）。私人 repo 要 GitHub Pro 才能用；免費的私人 repo 只能靠一律開 PR。
   - 專案有網頁檔、JavaScript 或資料庫、卻沒有裝選配的檢查時，中文報表會寫「尚未開始」，那不是通過，可以請 AI 裝上（`starter/optional/` 底下的 `javascript/`、`web/`、`database/`）。
   - 開 PR 前，AI 會請審查員（`.claude/agents/reviewer.md`）檢查這次的改動，並用白話說明模組；也可以自己說「請用 reviewer 審查這次的改動」。
   - 有改到畫面時，AI 還會請畫面審查員（`.claude/agents/design-reviewer.md`）拿截圖和定案的設計比對；也可以自己說「請用 design-reviewer 檢查現有畫面」。
     剛套用完要重開 Claude Code，才找得到這兩位審查員；叫不到就先重開，不要用一般代理代替。
   - 守門員要在 Claude Code 從專案根目錄開啟時才會生效。重開以後，第一次會說「修改先停下來」：請使用者看過清單，
     在訊息開頭自己打 `#同意關卡`（換電腦、重新下載專案時也一樣）。其他關鍵字寫在專案 `CLAUDE.md`〈守門員故障或誤擋時〉。

不要 commit `report.json`、`report.xml`、`mutants/`、`spec-mutation.json`、`spec-mutants/` 這些產生出來的檔案（`.gitignore` 已經排除）。
