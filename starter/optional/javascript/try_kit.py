"""試跑選配的 JavaScript 檢查：真的裝工具、真的執行，不用假的結果。

用法（在任何資料夾都可以，不會動到這個 repo）：
    uv run --no-project python starter/optional/javascript/try_kit.py

做法：在暫存資料夾做一個新專案（起手包＋選配），先確認全部通過；再一次弄壞一個地方，
確認報表或資安檢查真的擋下，而且寫出是哪一種問題；最後試幾種正常的用法，確認不會誤擋。
有一種不對，就以結束碼 1 結束。
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTER = HERE.parents[1] / "project"
RULE = "web/rules/discount.ts"
SHOW = "export function show(box, name) {\n  box.%s;\n}\n"
OK = "全部通過"


def shell(folder: Path, *command: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "VIRTUAL_ENV")}
    done = subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=folder, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout


def must(folder: Path, *command: str) -> str:
    code, text = shell(folder, *command)
    if code:
        sys.exit(f"❌ 準備時出錯：{' '.join(command)}\n{text}")
    return text


def checks(folder: Path, mutation: bool, audit: bool) -> str:
    """照起手包 CI 的順序跑一次，回傳報表（資安檢查的結果也在裡面）。變異測試最花時間，用得到才跑。"""
    must(folder, "git", "add", "-A")
    for old in ("report.json", "security.json"):
        (folder / old).unlink(missing_ok=True)
    python, dev = ("uv", "run", "--no-project", "python"), ("uv", "run", "--group", "dev")
    shell(folder, *dev, "pytest", "--cucumberjson=report.json", "--junitxml=report.xml")
    shell(folder, *dev, "python", "tools/js_checks.py", "eslint", "types",
          *(["mutation"] if mutation else []), *(["audit"] if audit else []))
    shell(folder, *python, "tools/security.py", "--out", "security.json", "--accept", "security-accept.toml", "--web",
          "--eslint", "js-results/eslint.json", *(["--npm-audit", "js-results/npm-audit.json"] if audit else []))
    return shell(folder, *python, "tools/report.py", "report.json", "--junit", "report.xml",
                 "--security", "security.json", "--js-eslint", "js-results/eslint.json",
                 "--js-types", "js-results/types.json",
                 *(["--js-mutation", "js-results/mutation.json"] if mutation else []))[1]


DANGER = SHOW % "innerHTML = name"
LOOSE = "export default [{}];\n"          # 什麼都不檢查的 ESLint 設定
CONFIG = "tools/eslint.checks.mjs"

# 弄壞哪裡：（說明, {檔案: 改法}, 報表一定要寫到的字）。改法是字串時整個檔案換掉，是一對時把前面的字換成後面的
BREAKS = [
    ("規則算錯，規格會發現", {RULE: ("total - 100", "total - 50")}, "沒通過"),
    ("規格少寫 999 元和一般會員", {"specs/會員折扣.feature":
     ("      | 金卡 | 999  | 999  |\n      | 一般 | 1000 | 1000 |\n", "")}, f"`{RULE}` 第 5 行"),
    ("留著除錯用的程式", {"web/a.js": "export function f() {\n  debugger;\n}\n"}, "JavaScript 寫法有問題"),
    ("程式檔語法寫錯", {"web/a.js": "export function f( {\n"}, "`web/a.js`"),
    ("把文字當成金額", {"web/a.ts": 'import { price } from "./rules/discount.ts";\n'
                           'export const x = price("1000", "金卡");\n'}, "TypeScript 型別對不起來"),
    ("用註解關掉型別檢查", {"web/a.ts": '// @ts-nocheck\nexport const x: number = "1";\n'}, "JavaScript 寫法有問題"),
    ("用註解關掉寫法檢查", {"web/a.js": "/* eslint-disable */\n" + DANGER}, "個危險的寫法"),
    ("用註解關掉變異測試", {RULE: ("export function", "// Stryker disable all\nexport function")}, "次沒抓到"),
    ("把輸入的字當成網頁內容", {"web/a.js": DANGER}, "`web/a.js` 第 2 行"),
    ("TypeScript 也一樣", {"web/a.ts": "export function show(box: HTMLElement, name: string): void {\n"
                       '  box.insertAdjacentHTML("beforeend", name);\n}\n'}, "`web/a.ts` 第 2 行"),
    ("把文字當成程式執行", {"web/a.js": "export function f(text) {\n  return eval(text);\n}\n"}, "no-eval"),
    ("網頁檔裡直接寫程式", {"web/index.html": "<h1>示範</h1>\n<script>alert(1)</script>\n"},
     "`web/index.html` 第 2 行"),
    ("設定成不要檢查某個檔案", {CONFIG: ('"js-results/"]', '"js-results/", "web/rules/stock.js"]')},
     "`web/rules/stock.js`"),
    ("子資料夾有自己的寬鬆設定", {"web/old/a.js": DANGER, "web/old/eslint.config.js": LOOSE}, "`web/old/a.js` 第 2 行"),
    ("專案原本就有寬鬆的設定", {"web/a.js": DANGER, "eslint.config.js": LOOSE}, "`web/a.js` 第 2 行"),
    ("別人寫好的程式，還沒有同意", {"web/lib.min.js": DANGER}, "`web/lib.min.js` 第 2 行"),
    ("用到有漏洞的套件", {"package-lock.json": None}, "個漏洞要處理"),
    ("ESLint 的設定壞掉", {CONFIG: "export default [;\n"}, "JavaScript 寫法檢查沒有跑完"),
    ("TypeScript 的設定壞掉", {"tsconfig.json": '{ "compilerOptions": { "strict": "x" } }\n'},
     "TypeScript 型別對不起來"),
]
# 正常使用的情況：不可以誤擋
NORMAL = [
    ("專案原本就有自己的 ESLint 設定", {"eslint.config.js": LOOSE, "web/old/eslint.config.js": LOOSE}),
    ("一般的網頁和畫面程式", {
        "web/index.html": '<script type="module" src="/app.js"></script>\n<p id="stock"></p>\n'
                          '<script type="application/json">{"a": 1}</script>\n',
        "web/app.js": 'import { stockLabel } from "./rules/stock.js";\n\n'
                      'document.querySelector("#stock").textContent = stockLabel(3);\n'}),
    ("git 不管的資料夾裡有別的程式", {".gitignore": ("js-results/\n", "js-results/\ndist/\n"), "dist/a.js": DANGER}),
    ("別人寫好的程式，使用者同意不檢查", {"web/lib.min.js": DANGER, "security-accept.toml": "THIRD_PARTY"}),
]


def change(project: Path, name: str, how: str | tuple[str, str] | None) -> bytes | None:
    """改一個檔案，回傳原本的內容（原本沒有就是 None）。"""
    file = project / name
    before = file.read_bytes() if file.is_file() else None
    text = "" if before is None else before.decode("utf-8")
    if how is None:                      # 把一個套件換回有漏洞的舊版
        head = '"node_modules/minimatch": {\n      "version": "'
        how = (head, head + '11.0.22", "was": "')
    elif how == "THIRD_PARTY":           # 照 security-accept.toml 的寫法，同意不檢查這個檔案
        known = must(project, "git", "hash-object", "web/lib.min.js").strip()
        how = f'[[third_party]]\nfile = "web/lib.min.js"\nhash = "{known}"\nreason = "示範"\n'
    after = how if isinstance(how, str) else text.replace(*how)
    assert after != text, f"沒有真的改到 {name}"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(after, encoding="utf-8", newline="\n")
    return before


def attempt(project: Path, changes: dict) -> str:
    """改好、跑檢查、再改回來，回傳報表。"""
    before = {name: change(project, name, how) for name, how in changes.items()}
    text = checks(project, mutation=bool({RULE, "specs/會員折扣.feature"} & set(changes)),
                  audit=None in changes.values())
    for name, content in before.items():
        if content is None:
            (project / name).unlink()
        else:
            (project / name).write_bytes(content)
    return text


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    bad = 0
    # ignore_cleanup_errors：Windows 上剛用完的檔案有時還被佔用
    with tempfile.TemporaryDirectory(prefix="js-kit-", ignore_cleanup_errors=True) as temp:
        project = Path(temp) / "project"
        shutil.copytree(STARTER, project, ignore=shutil.ignore_patterns(
            ".venv", "node_modules", "mutants", "spec-mutants", ".git", "js-results", "__pycache__"))
        shutil.copytree(HERE / "files", project, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules"))
        must(project, "git", "init", "-q")
        must(project, "npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund")
        # 起手包自己的寫法和資安檢查，也不可以被選配帶進來的程式擋下
        must(project, "uv", "run", "--group", "dev", "ruff", "check", ".")
        must(project, "uv", "run", "--only-group", "security", "bandit", "-q", "-ll", "-r", "tools", "tests")
        text = checks(project, mutation=True, audit=False)
        print(f"{'✅' if OK in text else '❌'} 什麼都沒弄壞：應該全部通過", flush=True)
        if OK not in text:
            print(text)
            return 1
        # 工具的套件隨時可能被公布新漏洞：這裡只提醒，不擋；真的套用到專案以後，由那個專案的資安檢查擋下
        if OK not in checks(project, mutation=False, audit=True):
            print("⚠️ 選配用的 JavaScript 工具有新的套件漏洞，請更新 files/ 裡的套件版本", flush=True)
        for title, changes, wanted in BREAKS:
            text = attempt(project, changes)
            caught = OK not in text and wanted in text.replace("**", "")
            bad += not caught
            print(f"{'✅ 有擋下' if caught else '❌ 沒擋下'}：{title}" + ("" if caught else f"\n{text}"), flush=True)
        print(f"弄壞 {len(BREAKS)} 種，擋下 {len(BREAKS) - bad} 種", flush=True)
        blocked = 0
        for title, changes in NORMAL:
            text = attempt(project, changes)
            fine = OK in text
            blocked += not fine
            print(f"{'✅ 沒有誤擋' if fine else '❌ 誤擋'}：{title}" + ("" if fine else f"\n{text}"), flush=True)
        print(f"正常使用 {len(NORMAL)} 種，誤擋 {blocked} 種")
        bad += blocked
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
