"""讓 Python 的測試直接呼叫 web/rules/ 裡的 JavaScript、TypeScript 規則（由 AI 維護）。

不開瀏覽器：用 Node 執行規則檔，把結果拿回來。Node 22.18 以上可以直接執行 TypeScript。
"""
import json
import subprocess
from pathlib import Path

RUN = ("const [file, name, args] = process.argv.slice(1);"
       "const rules = await import(file);"
       "console.log(JSON.stringify({ value: rules[name](...JSON.parse(args)) ?? null }));")


def _root() -> Path:
    """往上找到放 tools/js_checks.py 的資料夾：變異測試會把 tests/ 複製到別的地方跑。"""
    return next(p for p in Path(__file__).resolve().parents if (p / "tools/js_checks.py").is_file())


def call(file: str, name: str, *args):
    """呼叫 web/rules/<file> 裡的 <name>，例如 call("discount.ts", "price", 1000, "金卡")。"""
    root = _root()
    done = subprocess.run(["node", "--input-type=module", "-e", RUN, (root / "web/rules" / file).as_uri(), name,
                           json.dumps(args)], cwd=root, capture_output=True, encoding="utf-8")
    assert done.returncode == 0, f"規則 {file} 的 {name} 執行出錯：{done.stderr}"
    return json.loads(done.stdout.splitlines()[-1])["value"]
