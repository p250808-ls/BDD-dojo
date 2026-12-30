// JavaScript 和 TypeScript 的寫法檢查。這個檔案決定「什麼才算通過」，AI 要改會先問使用者。
// tools/js_checks.py 指定只用這一份：專案裡其他的 ESLint 設定（例如 eslint.config.js）不會影響檢查結果。
// 執行時也加了 --no-inline-config：寫在程式裡的「關掉檢查」註解一律沒有作用。
import js from "@eslint/js";
import typescript from "@typescript-eslint/parser";
import unsanitized from "eslint-plugin-no-unsanitized";
import globals from "globals";

const SCRIPT = ["**/*.{js,mjs,cjs,jsx}"];
const TYPED = ["**/*.{ts,mts,cts,tsx}"];

export default [
  // 工具自己產生的和下載來的，不是專案的程式
  { ignores: ["**/node_modules/", ".venv/", "mutants/", "spec-mutants/", ".stryker-tmp/", "js-results/"] },
  js.configs.recommended,
  {
    files: [...SCRIPT, ...TYPED],
    plugins: { "no-unsanitized": unsanitized },
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: {
      // 會讓別人的程式混進網頁的寫法（tools/security.py 的 DANGER 也有這份清單）
      "no-unsanitized/method": "error",
      "no-unsanitized/property": "error",
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-script-url": "error",
      // 不可以用註解關掉檢查
      "no-warning-comments": [
        "error",
        { terms: ["@ts-ignore", "@ts-nocheck", "@ts-expect-error", "eslint-disable", "stryker disable"], location: "anywhere" },
      ],
    },
  },
  {
    // TypeScript：名稱有沒有寫錯、有沒有用到，由型別檢查（tsc）負責
    files: TYPED,
    languageOptions: { parser: typescript },
    rules: { "no-undef": "off", "no-unused-vars": "off", "no-redeclare": "off" },
  },
];
