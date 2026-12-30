"""執行 JavaScript 和 TypeScript 的檢查，把結果存進 js-results/，再交給中文報表和資安檢查。

用法（先執行一次 npm ci --ignore-scripts；本機和 CI 是同一個指令）：
    uv run --group dev python tools/js_checks.py eslint types mutation audit

- eslint：寫法和危險寫法 → js-results/eslint.json
- types：TypeScript 型別 → js-results/types.json
- mutation：故意改壞 web/rules/ 的規則，看規格抓不抓得到 → js-results/mutation.json
- audit：套件漏洞（只讀 package-lock.json）→ js-results/npm-audit.json

這支程式只負責執行，不判斷通不通過：由 tools/report.py 和 tools/security.py 判斷。
每次先刪掉舊的結果；工具中途出錯就沒有結果檔，等於沒跑完，會被擋下。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

OUT = Path("js-results")
FILES = {"eslint": "eslint.json", "types": "types.json", "mutation": "mutation.json", "audit": "npm-audit.json"}
TYPED = ("*.ts", "*.mts", "*.cts", "*.tsx")
RULES = "tools/eslint.checks.mjs"       # 只用這一份設定，不看專案裡其他的 ESLint 設定
ACCEPT = Path("security-accept.toml")   # 使用者同意不檢查的檔案（別人寫好的程式）也寫在這裡


def run(*command: str, show: bool = False) -> subprocess.CompletedProcess:
    # 變異測試會執行 python：要用現在這一個（專案的環境），不可以抓到電腦上別的
    env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""))
    if show:
        return subprocess.run(command, env=env)
    # 先寫進暫存檔再讀：Node 直接交出很長的結果時，後半段可能會不見
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        code = subprocess.run(command, env=env, stdout=out, stderr=err).returncode
        texts = []
        for file in (out, err):
            file.seek(0)
            texts.append(file.read().decode("utf-8", errors="replace"))
    return subprocess.CompletedProcess(command, code, *texts)


def node(script: str, *args: str, show: bool = False) -> subprocess.CompletedProcess:
    return run("node", f"node_modules/{script}", *args, show=show)


def git(*args: str) -> list[str]:
    done = run("git", "-c", "core.quotepath=false", "ls-files", *args)
    if done.returncode:
        raise OSError("git ls-files 沒有執行成功")
    return done.stdout.splitlines()


def skipped() -> list[str]:
    """不用檢查的：git 本來就不管的資料夾（例如 dist/），和使用者同意不檢查的檔案。

    同意的內容有沒有被改過，由 tools/security.py 核對；多略過了要檢查的檔案，它也會當成沒檢查到、擋下。
    """
    folders = git("--others", "--ignored", "--exclude-standard", "--directory")
    listed = tomllib.loads(ACCEPT.read_text(encoding="utf-8")).get("third_party", []) if ACCEPT.is_file() else []
    return [f for f in folders if f.endswith("/") and "__pycache__" not in f] + [str(e.get("file")) for e in listed]


def eslint() -> str | None:
    ignores = [arg for path in skipped() for arg in ("--ignore-pattern", path)]
    done = node("eslint/bin/eslint.js", "--config", RULES, "--no-inline-config", *ignores, "--format", "json", ".")
    print(done.stderr, end="")
    return done.stdout if done.returncode in (0, 1) else None      # 2：設定有錯或中途出錯


def types() -> str | None:
    files = [f for f in git("--cached", "--others", "--exclude-standard", *TYPED) if Path(f).is_file()]
    if not files:
        return json.dumps({"files": 0, "errors": []})
    done = node("typescript/bin/tsc", "--project", "tsconfig.json", "--pretty", "false", "--listFiles")
    print(done.stderr, end="")
    if done.returncode not in (0, 1, 2):
        return None
    errors, seen = [], set()
    for line in done.stdout.splitlines():
        found = re.match(r"(?:(.+?)\((\d+),\d+\): )?error (TS\d+: .*)", line)
        if found:
            errors.append({"file": found[1] or "tsconfig.json", "line": int(found[2] or 0), "text": found[3]})
        elif Path(line).is_file():
            seen.add(Path(line).resolve())
    if done.returncode and not errors:
        return None
    errors += [{"file": f, "line": 0, "text": "這個檔案沒有檢查到"} for f in files if Path(f).resolve() not in seen]
    return json.dumps({"files": len(files), "errors": errors}, ensure_ascii=False)


def mutation() -> None:
    node("@stryker-mutator/core/bin/stryker.js", "run", show=True)     # 結果由 StrykerJS 自己寫進 js-results/


def audit() -> str | None:
    npm = shutil.which("npm")
    return run(npm, "audit", "--package-lock-only", "--json").stdout if npm else None


def main(names: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):     # Windows 導出輸出時預設不是 UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
    unknown = [n for n in names if n not in FILES]
    if unknown or not names:
        print(f"用法：js_checks.py {' '.join(FILES)}（可以只寫其中幾個）")
        return 2
    OUT.mkdir(exist_ok=True)
    missing = []
    for name in names:
        target = OUT / FILES[name]
        target.unlink(missing_ok=True)
        try:
            text = {"eslint": eslint, "types": types, "mutation": mutation, "audit": audit}[name]()
        except (OSError, tomllib.TOMLDecodeError) as e:       # 例如沒有裝 Node、清單格式寫錯
            print(f"❌ 沒辦法執行：{e}")
            text = None
        if text:
            target.write_text(text, encoding="utf-8", newline="\n")
        if not target.is_file():
            missing.append(name)
        print(f"{'❌ 沒有跑完' if name in missing else '跑完了'}：{name}")
    if missing:
        print("沒有跑完時，先確認 node --version 是 22.18 以上，而且執行過 npm ci --ignore-scripts。")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
