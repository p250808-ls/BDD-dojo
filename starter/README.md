# AI 開發守門員：新專案起手包

把這個 repo 的做法帶到你自己的新專案。分成三部分：

| 資料夾 | 放到哪裡 | 內容 |
|---|---|---|
| `global/CLAUDE.md` | 自己電腦的 `~/.claude/CLAUDE.md` | 所有專案共用的合作原則（只要放一次） |
| `global/skills/apply-gatekeeper/` | 自己電腦的 `~/.claude/skills/apply-gatekeeper/` | 技能：在任何專案說「幫這個專案套上守門員」就會自動套用 |
| `project/` | 每個新專案的根目錄 | 專案 CLAUDE.md、規格鎖、守門員、自動關卡（含變異測試、規格變異測試）、中文報表、範例規格 |
| `optional/PII-Guard.md` | 不用自己放；套用時 AI 會問你要不要 | 選配：程式會把個資送給 Claude／OpenAI 時，先經過 PII Guard 遮蔽（目前是訓練用，只能用假個資） |

## 三種用法

1. **最簡單**：裝好上面兩個 `global/` 的東西後，在新專案打開 Claude Code，說「幫這個專案套上守門員」。
2. **手動複製**：把 `project/` 裡的所有檔案（包含 `.claude/`、`.github/` 這些點開頭的資料夾）複製到新專案根目錄。要不要加 PII Guard，看 `optional/PII-Guard.md`。
3. **請 AI 照這份說明做**：把這個 README 的網址給 Claude Code，請它幫你放好。

需要先安裝 [uv](https://docs.astral.sh/uv/)（守門員和檢查都用它來跑 Python）。

## 三層規則的差別

- **全域 CLAUDE.md**：跟專案無關的個人原則。是「拜託」，AI 可能忘記。
- **專案 CLAUDE.md**：這個專案的指令和結構。也是「拜託」。
- **`.claude/settings.json`**：`permissions.ask` 規則和守門員 Hook。是「強制」：AI 要改規格、自動檢查或 CLAUDE.md 時，事前跳視窗問你；不管用什麼方法改到了，事後也會馬上提醒你；兩個動作之間被改了（例如背景指令），下一個動作開始前也會告訴你。

詳細說明見網站的〈把規則交給 AI〉一章。
