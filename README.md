# AI 開發守門員

給**使用 AI 的開發者**的學習網站（repo 名稱沿用 BDD-dojo，網址不變）：程式的撰寫、測試、部署都交給 AI，
你只用中文寫規格（假設／當／那麼），再由自動關卡確保 AI 改 A 的時候不會弄壞 B。

## 核心做法

| 誰 | 負責 |
|---|---|
| 你 | 用拖拉式工作台設計畫面與流程、寫中文規格（`.feature`）、看中文報表、決定能不能合併 |
| AI（Claude Code） | 寫程式、把規格的每一句接上檢查、重構、部署 |
| 自動關卡（GitHub Actions） | 每次修改重跑全部規格＋靜態檢查＋覆蓋率＋變異測試＋E2E；沒過就不准合併、不准部署 |

- **規格直接執行**：用 [pytest-bdd](https://pytest-bdd.readthedocs.io/) 跑中文 Gherkin，引號「」裡的輸入和預期結果照字面比對，AI 改不到。
- **規格鎖**：`.claude/hooks/guard.py` 在 AI 每個動作的前後各檢查一次：事前，用檔案工具或指令要動規格或關卡設定時跳出確認視窗（沒寫出檔名、只寫資料夾或萬用字元也算）；事後，規格或關卡檔案有任何變動就馬上提醒你；兩個動作之間被改了，下一個動作開始前也會告訴你。
- **中文報表**：`practice/tools/report.py` 把測試結果翻成白話，PR 上自動留言。

## 打開網站

線上版（兩個網址內容一樣；合併到 main、全部檢查通過後自動發佈）：
- GitHub Pages：<https://p250808-ls.github.io/BDD-dojo/>
- Cloudflare Pages：<https://bdd-dojo.pages.dev/>

本機開（網站是純 HTML／CSS／JS，不用安裝套件）：

```bash
python -m http.server 8000 -d site
```

再開 <http://localhost:8000>。

## 跑檢查（通常由 AI 執行）

需要 Python 3.12+ 與 [uv](https://docs.astral.sh/uv/)。

```bash
cd practice
uv run --group dev pytest                 # 全部規格＋參考解答（應該全綠）
uv run --group dev pytest exercises       # 你的練習（一開始是紅的）
uv run --group dev --group mutation mutmut run   # 變異測試
uv run --group e2e playwright install chromium
uv run --group e2e pytest e2e             # E2E：用瀏覽器測這個網站
```

完整指令與中文報表的產生方式見 `CLAUDE.md`。

## 內容

| 路徑 | 內容 | 誰負責 |
|---|---|---|
| `site/` | 學習網站：總覽與測試方法地圖、9 章、練習素材、對 AI 說什麼；含拖拉式設計工作台、規格檢查器、紅綠重構步驟 | AI |
| `practice/specs/` | 範例規格：「新增一筆支出」 | 你 |
| `practice/ledger/`、`practice/tests/` | 記帳範例程式、步驟定義、單元測試 | AI |
| `practice/e2e/` | E2E 規格與步驟：用 Playwright 測網站的關鍵路徑、設計工作台與無障礙檢查 | 你寫場景，AI 接程式 |
| `practice/exercises/` | 練習題：民國生日解析（改編自我工作中寫過的功能，情境換成軟體公司） | 你 |
| `practice/solutions/` | 參考解答（做完再看） | — |
| `practice/ecommerce_security/` | 第 8 章教材：電商七大商業邏輯攻擊的規格（`features/`）、安全版與漏洞版商店、步驟定義；CI 只跑安全版，`SHOP_IMPL=vulnerable` 切換漏洞版 | 規格是你的，程式 AI |
| `practice/tools/report.py` | 中文報表 | 關卡 |
| `practice/tools/spec_mutation.py` | 規格變異測試：故意改掉規格裡的預期值，看測試會不會變紅 | 關卡 |
| `.github/workflows/ci.yml` | 自動關卡、部署、上線後冒煙測試 | 改動要你同意 |
| `.claude/` | Claude Code 守門員設定（權限 ask 規則＋Hook） | 改動要你同意 |
| `starter/` | 新專案起手包：全域 CLAUDE.md、apply-gatekeeper 技能、專案範本 | 帶到你自己的專案 |

學習進度存在瀏覽器的 localStorage，不會上傳。

### 替 `main` 開分支保護（只要做一次）

repo 的 **Settings → Rules → Rulesets → New branch ruleset**：

1. Enforcement status 選 **Active**；Target branches 選 **Include default branch**。
2. 勾 **Restrict deletions**、**Block force pushes**。
3. 勾 **Require a pull request before merging**，**Required approvals 設 0**（只有你一個人時，自己不能核准自己的 PR）。
4. 勾 **Require status checks to pass**，按 **Add checks** 打字搜尋，加入 CI 的三個檢查：
   「規格、靜態檢查、覆蓋率、變異測試」「E2E（用瀏覽器走一遍關鍵流程）」「起手包本身也要能跑」。
5. 按 **Create**。之後檢查沒全綠，PR 的合併按鈕就按不下去。

注意：**私人 repo 要 GitHub Pro 以上才能用**；免費帳號的私人 repo 沒有這道強制關卡，只能靠「一律開 PR、看報表再合併」。
