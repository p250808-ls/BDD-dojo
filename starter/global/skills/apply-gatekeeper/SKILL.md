---
name: apply-gatekeeper
description: 幫目前的專案套上「AI 開發守門員」起手包：中文規格直接執行、規格鎖、自動關卡與中文報表。使用者說「套上守門員」「套用守門員」「apply gatekeeper」或要替新專案加上規格與自動檢查時使用。
---

# 套上 AI 開發守門員

使用者不會寫程式。全程用繁體中文白話說明，做完給他看中文報表。

## 步驟

1. **確認目前位置**：目前資料夾要是一個 git repo。不是的話，先問使用者要不要 `git init`。
2. **檢查會不會蓋到東西**：下列檔案或資料夾如果已經存在，先列給使用者看，問他要「保留原本的」「換成起手包的」還是「合併」，**不要直接覆蓋**：
   `CLAUDE.md`、`.claude/`、`.github/workflows/ci.yml`、`pyproject.toml`、`.gitignore`、`.gitattributes`、`specs/`、`tests/`、`app/`、`tools/report.py`、`tools/spec_mutation.py`、`tools/eol_check.py`、`ux/`
3. **下載起手包**：在暫存資料夾執行
   `git clone --depth 1 https://github.com/p250808-ls/BDD-dojo`，起手包在其中的 `starter/project/`。
4. **複製到專案**：照第 2 步使用者的決定，把 `starter/project/` 裡的檔案（含 `.claude/`、`.github/`、`.gitignore`、`.gitattributes` 這些點開頭的）複製到專案根目錄。
5. **專案不是 Python 時**：只複製 `CLAUDE.md`、`.claude/`（規格鎖與守門員）和 `specs/` 的寫法；用白話告訴使用者，自動關卡和中文報表需要依專案語言另外接，問他要不要現在做。
6. **改專案名稱**：請使用者用一兩句話說明專案在做什麼，填進 `CLAUDE.md` 的 [ ] 處（改這個檔案會跳確認視窗，這是正常的）。
7. **問要不要套用 PII Guard**（送給 AI 之前先遮個資）：先讀第 3 步下載的 `starter/optional/PII-Guard.md`，再問使用者：
   「這個專案的程式會不會把文字送給 Claude 或 OpenAI？內容可能有姓名、身分證、電話、地址或生日嗎？」
   依文件的表格給建議，由使用者選「要」「不用」「還不確定」，**不要自己決定**。同時告訴他：目前是訓練用、只能用假個資，也不保證全部抓到。
   - 要：照文件的「給 AI 的套用步驟」做。
   - 不用：不加任何東西。
   - 還不確定：在專案 `CLAUDE.md` 記一句「PII Guard 還沒決定；第一次寫呼叫 AI 的程式之前，先問使用者」。
8. **跑一次確認會動**（需要先裝 uv）：
   ```bash
   uv run --group dev pytest --cov --cov-report=json:coverage.json --cucumberjson=report.json --junitxml=report.xml
   uv run --group dev python tools/spec_mutation.py --out spec-mutation.json
   uv run --no-project python tools/report.py report.json --junit report.xml --coverage-json coverage.json \
       --spec-mutation spec-mutation.json
   ```
   把中文報表貼給使用者，應該是全綠（範例規格「成績等第」15 個檢查；規格預期值每一個改掉都抓到）。
9. **說明接下來**：
   - 範例 `specs/成績等第.feature` 和 `app/grade.py` 只是示範，可以請 AI 換成真正的功能。
   - 有畫面的功能，先到 https://p250808-ls.github.io/BDD-dojo/ux.html 用設計工作台畫好畫面，把下載的 `設計.json` 放到 `ux/`、`畫面.feature` 放到 `specs/`。
   - 推上 GitHub 後，到 Settings → Rules → Rulesets 替 `main` 開分支保護（這一步要使用者自己按）：Active、目標 default branch，
     勾 Restrict deletions、Block force pushes、Require a pull request（Required approvals 設 0）、Require status checks
     （用 Add checks 打字搜尋，加入 CI 每個工作的名稱）。私人 repo 要 GitHub Pro 才能用；免費的私人 repo 只能靠一律開 PR。
   - 守門員要在 Claude Code 從專案根目錄開啟時才會生效。

刪掉暫存的 clone。不要 commit `report.json`、`report.xml`、`mutants/`、`spec-mutation.json`、`spec-mutants/` 這些產生出來的檔案（`.gitignore` 已經排除）。
