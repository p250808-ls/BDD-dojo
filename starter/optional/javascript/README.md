# 選配：JavaScript 和 TypeScript 檢查

用 Python 做、又有用到 JavaScript 或 TypeScript 的專案才裝。純 Python 的專案不需要，所以沒有放進 `project/`。

## 哪些專案可以裝

這份選配要用起手包的中文報表、資安檢查和測試，所以**專案要先套好完整的起手包**。先確認下面三項：

| 專案 | 怎麼做 |
|---|---|
| 用 Python 做，已經套好現在這一版起手包（`tools/security.py` 裡找得到 `--npm-audit`） | 可以裝 |
| 用 Python 做，還沒套，或套的是舊版 | 先套用或更新起手包，再回來裝 |
| 只有 JavaScript、沒有 Python；或用了 React、Vue 這類前端框架（有 `.jsx`、`.tsx`、`.vue` 檔） | **還不支援，不要裝。** 照實告訴使用者：規格鎖和守門員可以用，自動檢查還沒有 |

## 裝了以後多檢查什麼

| 檢查 | 工具 | 抓什麼 |
|---|---|---|
| 規格 | 原本的 pytest-bdd | 用一樣的中文規格，直接檢查 `web/rules/` 裡的規則 |
| 寫法 | ESLint | 打錯的名稱、留著除錯用的程式、用註解關掉檢查 |
| 型別 | TypeScript | 把文字當成金額這類錯誤（只有 `.ts` 檔） |
| 變異測試 | StrykerJS | 故意改壞 `web/rules/` 的規則，看規格抓不抓得到 |
| 套件漏洞 | npm audit | 用到的套件有沒有已知漏洞 |
| 危險寫法 | ESLint | 會讓別人的程式混進網頁的寫法；網頁檔裡不可以直接寫程式 |

任何一項沒通過、或沒跑完，都不能合併。結果寫進同一份中文報表。

## 檢查不到的（要告訴使用者）

- 把 TypeScript 轉成瀏覽器能執行的檔案：瀏覽器不認得 `.ts`，網頁直接用到的程式請寫成 `.js`。
- 畫面操作、按鈕有沒有反應。
- 用 Python 組出來的網頁內容：只看得到 `.html` 檔和程式檔。
- JavaScript 的覆蓋率數字。沒被測到的規則，會在變異測試被抓出來。
- 規則沒有放在 `web/rules/` 時，變異測試不會檢查到。
- 危險寫法只找常見的幾種，沒有發現不等於一定安全。
- 副檔名大寫的檔案（例如 `.JS`）不會檢查，檔名一律用小寫的副檔名。

## 給 AI 的套用步驟

1. 執行 `node --version`。需要 22.18 以上；沒有就把安裝指令給使用者（Windows：`winget install --id OpenJS.NodeJS.LTS -e --source winget`；
   Mac、Linux 看 https://nodejs.org/ ），**使用者同意才裝**，裝好重開終端機和 Claude Code。
2. 把 `files/` 裡的全部檔案放到專案根目錄，資料夾照原樣。
   - 守門員還沒開始運作（正在套用起手包，`.claude/` 還沒放進來）：直接複製，`.claude/` 留到最後才放。
   - 守門員已經在運作：用指令複製會被擋下。用編輯工具一個一個建立，會跳確認視窗，這是正常的；
     `package-lock.json` 不用自己寫，其他檔案放好後，在專案根目錄執行 `npm install --package-lock-only --ignore-scripts` 產生。
     放好後守門員可能會說「修改先停下來」，請使用者看過清單，自己打 `#同意關卡`。
   - 已經有同名的，先列給使用者決定。`package.json` 要合併：加上這裡的 `devDependencies`、`overrides` 和 `"type": "module"`，
     版本照這裡的，再執行 `npm install --package-lock-only --ignore-scripts` 更新 `package-lock.json`。
     專案原本的 ESLint 設定可以留著，不會影響這裡的檢查。
3. 執行 `npm ci --ignore-scripts`。對不上就停下來，不要更新版本。
4. 把下面「專案 CLAUDE.md 要加的內容」加進專案的 `CLAUDE.md`。
5. 照下面的指令跑一次（正在套用起手包時，留到最後一起跑），把中文報表給使用者看。範例規格「會員折扣」應該全綠，JavaScript 的每一項都打勾。
   不是全綠就停下來說明原因，不可以改規格或設定讓它變綠。

自動檢查（`.github/workflows/ci.yml`）不用改：看到 `tools/js_checks.py` 就會自動多跑這些檢查。

## 常見的情況

- **專案裡有別人寫好的程式檔**（例如 `htmx.min.js`）被擋下：先告訴使用者那是什麼、從哪裡來、為什麼需要。
  他同意不檢查，才照 `security-accept.toml` 裡 `[[third_party]]` 的寫法加一筆；報表每次都會列出來，內容改了要重新同意。
  網頁檔（`.html`）被誤擋、又沒辦法改寫時，也用同樣的做法。自己寫的程式不可以用這個方法跳過。
  別人寫好的 TypeScript 檔（`.ts`）不支援：瀏覽器也不認得，請改放對方提供的 `.js` 檔。
- **要刪掉示範**（`discount.ts`、`stock.js`、`會員折扣.feature` 和它的測試）：先寫好第一條真正的規則和規格再刪。
  `web/rules/` 一條規則都沒有時，變異測試沒有東西可以檢查，會寫成沒跑完、不能合併。
- **變異測試說有一次沒抓到，但改壞後結果其實一樣**：不可以關掉檢查。把那一行改寫得簡單一點，通常就不會再出現；
  真的改不掉，說明是哪一行、為什麼，由使用者決定。

### 專案 CLAUDE.md 要加的內容

````markdown
## JavaScript 和 TypeScript

- 規則（金額、庫存、日期這類計算）放在 `web/rules/`，只算結果，不碰畫面；畫面程式只負責呼叫規則、顯示結果。
- 規則一樣先寫中文規格。步驟放在 `tests/js/`，用 `js_rules.py` 的 `call` 呼叫規則。
- 網頁檔（`.html`）裡不可以直接寫程式，也不可以用 `onclick` 這類寫法；程式放在獨立的檔案。
- 使用者輸入的內容用 `textContent` 顯示，不可以用 `innerHTML`。
- 不可以用註解關掉檢查。誤報時說明是哪一行、為什麼，由使用者決定。

```bash
npm ci --ignore-scripts                                                    # 第一次、或換電腦時執行一次
uv run --group dev python tools/js_checks.py eslint types mutation audit   # 執行檢查，結果放在 js-results/
uv run --no-project python tools/security.py --out security.json --env --accept security-accept.toml \
    --eslint js-results/eslint.json --npm-audit js-results/npm-audit.json
```

產生中文報表時，多加上：`--security security.json --js-eslint js-results/eslint.json --js-types js-results/types.json --js-mutation js-results/mutation.json`
````

## 更新這份選配時

`uv run --no-project python starter/optional/javascript/try_kit.py` 會在暫存資料夾做一個新專案，真的執行全部工具，
再故意弄壞十幾種地方，確認每一種都擋得下來，也確認正常使用不會誤擋。這個 repo 的 CI 也會跑。
