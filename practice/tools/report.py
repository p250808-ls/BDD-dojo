"""把測試結果翻成不會寫程式的人看得懂的中文報表（Markdown）。

用法：
    python tools/report.py 測試結果.json --junit 測試結果.xml [--mutation 變異統計.json]
                           [--coverage-json coverage.json] [--pyproject pyproject.toml]
                           [--changed 檔名 ...] [--base 比較的版本] [--spec-mutation spec-mutation.json]
                           [--title 標題]

- 測試結果.json：pytest --cucumberjson 產生的檔案（每一句規格的結果）
- 測試結果.xml：pytest --junitxml 產生的檔案（每個場景最後算不算通過；規格裡有句子
  還沒有對應程式時，只有這裡看得到）
- 變異統計.json：mutmut export-cicd-stats 產生的 mutants/mutmut-cicd-stats.json
- --coverage-json：pytest --cov-report=json:coverage.json 產生的檔案（這次實際量到的覆蓋率）
- --pyproject：覆蓋率門檻（[tool.coverage.report] fail_under）從這裡讀，只在一個地方設定
- --coverage：直接給覆蓋率數字（舊用法，門檻一樣從 pyproject.toml 讀）
- --changed：這次修改動到的所有檔案（CI 用 git diff 找出來，不先篩選）。報表自己挑出規格
  （.feature、ux/ 底下的 .json 設計檔）和自動關卡（CI 設定、pyproject、報表程式、守門員、測試設定……），
  判斷規則和守門員（.claude/hooks/guard.py）一模一樣
- --spec-mutation：tools/spec_mutation.py 產生的結果（故意改掉規格裡的預期值，看測試會不會變紅）。
  有值改掉以後測試照樣通過、或結果檔不在（沒跑完），都不能合併；
  沒被檢查的「那麼」句、跑太久的值和句型固定的字只列出來（數字分開寫），不擋合併
- --base：這次修改是跟哪個版本比（git 的版本代號）。有給的話，報表會比對改到的步驟檔：
  新增的句型列出來；改掉或刪掉已經存在的句型（包括它用到的共用程式被改了）特別標出來，
  並列出用到這個句型的規格句子。兩種都只標出來，不會擋下合併

錯誤訊息、測試名稱和規格句子都先經過 tools/clean_error.py（遮住金鑰、拿掉電腦上的資料夾位置），再寫進報表。

結果印在畫面上；在 GitHub Actions 裡會另外寫進該次執行的摘要頁。
"""
import argparse
import ast
import json
import math
import os
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:      # 從別的地方載入報表時，也找得到同資料夾的 clean_error.py
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from clean_error import clean, one_line  # noqa: E402

# ---- 哪些檔案是規格或關卡：和守門員（.claude/hooks/guard.py）一模一樣，路徑先轉小寫、反斜線換成 / ----
SPEC = re.compile(r"(\.feature$|(^|/)ux/.+\.json$)")
TEST_CONFIG = r"\.coveragerc|\.?pytest\.(ini|toml)|\.?ruff\.toml|setup\.cfg|tox\.ini|conftest\.py"
# 資安檢查的設定檔：提交前的檢查、整理結果的程式、各工具的排除設定
SECURITY_CONFIG = (r"\.githooks/|tools/security\.py$|security-accept\.toml$|\.gitleaks\.toml$|\.gitleaksignore$|"
                   r"\.semgrepignore$|zizmor\.ya?ml$")
# 套件清單和鎖定檔、JavaScript 檢查（ESLint、TypeScript、StrykerJS、Biome）的設定、哪些檔案不提交
PACKAGE_CONFIG = (r"package\.json|package-lock\.json|npm-shrinkwrap\.json|\.npmrc|uv\.lock|\.gitignore|"
                  r"biome\.jsonc?|\.?stryker\.(conf|config)\.(json|js|mjs|cjs)|tsconfig[\w.-]*\.json")
GATES = re.compile(
    r"(^|/)(\.github/workflows/|\.claude/|pyproject\.toml$|tools/report\.py$|tools/spec_mutation\.py$|"
    r"tools/eol_check\.py$|tools/clean_error\.py$|tools/js_checks\.py$|tools/eslint\.checks\.mjs$|tools/(web|db)_checks\.(py|toml)$|"
    r"claude\.md$|" + SECURITY_CONFIG
    + r"|(" + TEST_CONFIG + r"|" + PACKAGE_CONFIG + r")$)"
)


def _posix(path: str) -> str:
    """路徑統一成正斜線（Windows 的反斜線路徑也能比對），去掉開頭的 ./。"""
    return path.replace("\\", "/").removeprefix("./")


def unseen_features(feature_uris, seen_features) -> list[str]:
    """測試有跑到（feature_uris）、但規格變異測試沒看到（seen_features）的規格。
    兩邊都先轉成正斜線再比，所以在 Windows（uri 是反斜線）也不會誤判。回傳原始寫法，方便顯示。"""
    seen = [_posix(p) for p in seen_features]
    out = []
    for uri in dict.fromkeys(feature_uris):
        if not uri:
            continue
        here = _posix(uri)
        if not any(p == here or p.endswith("/" + here) or here.endswith("/" + p) for p in seen):
            out.append(uri)
    return out


def kind(path: str) -> str:
    """這個檔案是「規格」、「關卡」，還是一般檔案（空字串）。"""
    p = path.replace("\\", "/").lower()
    if SPEC.search(p):
        return "規格"
    if GATES.search(p):
        return "關卡"
    return ""


# ---- 步驟有變動時：比對這次修改前後的步驟檔 ----
STEP_WORDS = {"given", "when", "then", "step"}
KEYWORDS = re.compile(r"^\s*(假設|當|那麼|而且|並且|但是|Given|When|Then|And|But|\*)\s+(.+?)\s*$")


def _git(root: str, *args: str) -> str | None:
    # git 印出的檔名和內容是 UTF-8（core.quotepath=false 時中文檔名不跳脫）：用 UTF-8 讀，Windows 才讀得懂
    done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8")
    return done.stdout if done.returncode == 0 else None


def _pattern(decorator: ast.expr) -> tuple[str, str] | None:
    """@given("句型") 或 @then(parsers.re(r"句型"))：回傳（寫法, 句型）；不是步驟就回傳 None。"""
    if not isinstance(decorator, ast.Call) or not decorator.args:
        return None
    func = decorator.func
    if (func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")) not in STEP_WORDS:
        return None
    arg, style = decorator.args[0], "string"
    if isinstance(arg, ast.Call) and arg.args:
        style = arg.func.id if isinstance(arg.func, ast.Name) else getattr(arg.func, "attr", "")
        arg = arg.args[0]
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return style, arg.value
    return None


def _content(node: ast.AST) -> str:
    """只比內容：不看名稱、註解、空白、說明文字（docstring）。"""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body = body[1:]
        parts = [ast.dump(d) for d in node.decorator_list] + [ast.dump(s) for s in body]
        if not isinstance(node, ast.ClassDef):
            parts.append(ast.dump(node.args))
        return "\n".join(parts)
    return ast.dump(node)


def _names(node: ast.AST) -> set[str]:
    """這段程式用到的名字（包括參數名稱，pytest 的 fixture 是用參數名稱接上的）。"""
    used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    return used | {a.arg for a in ast.walk(node) if isinstance(a, ast.arg)}


def _steps(source: str | None) -> tuple[dict, dict]:
    """（步驟：{句型: (寫法, 節點)}，共用的程式：{名字: 節點}）。"""
    steps, shared = {}, {}
    if source is None:
        return steps, shared
    for node in ast.parse(source).body:
        found = [p for d in getattr(node, "decorator_list", []) if (p := _pattern(d))]
        for style, pattern in found:
            steps[pattern] = (style, node)
        if not found and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            shared[node.name] = node
        elif not found and isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            shared.update({t.id: node for t in targets if isinstance(t, ast.Name)})
    return steps, shared


def _show(pattern: str) -> str:
    """給人看的句型：會換的部分寫成「…」。"""
    shown = re.sub(r"\(\?P<\w+>(?:[^()]|\([^()]*\))*\)|\{\w*(?::[^}]*)?\}", "…", pattern)
    return re.sub(r"\\(.)", r"\1", shown)


def _regex(style: str, pattern: str) -> re.Pattern:
    if style == "re":
        return re.compile(pattern)
    parts = re.split(r"\{\w*(?::[^}]*)?\}", pattern) if style in ("parse", "cfparse") else [pattern]
    return re.compile("(.+)".join(re.escape(p) for p in parts))


def _users(root: str, style: str, pattern: str) -> list[str]:
    """規格裡用到這個句型的句子：「`檔名` 第 N、M 行：那麼 ……」，同一個檔案裡一樣的句子併成一列。"""
    regex, found = _regex(style, pattern), {}
    for path in (_git(root, "ls-files", "*.feature") or "").splitlines():
        lines = (Path(root) / path).read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            m = KEYWORDS.match(line)
            if m and regex.fullmatch(m[2]):
                found.setdefault((path, line.strip()), []).append(str(number))
    return [f"`{path}` 第 {'、'.join(numbers)} 行：{text}" for (path, text), numbers in found.items()]


def step_changes(changed: list[str], base: str) -> tuple[list[str], list[str]]:
    """（新增的句型，改掉或刪掉的句型）各自整理成報表的列。"""
    root = (_git(".", "rev-parse", "--show-toplevel") or "").strip()
    added: list[str] = []
    altered: list[str] = []
    for path in changed:
        if not root or not path.endswith(".py"):
            continue
        new_file = Path(root) / path
        old = _git(root, "show", f"{base}:{path}")
        new = new_file.read_text(encoding="utf-8") if new_file.is_file() else None
        if "pytest_bdd" not in (old or "") + (new or ""):
            continue
        (old_steps, old_shared), (new_steps, new_shared) = _steps(old), _steps(new)
        added += [f"- 『{_show(p)}』（`{path}`）" for p in new_steps if p not in old_steps]
        touched = {name for name, node in old_shared.items()
                   if name not in new_shared or _content(node) != _content(new_shared[name])}
        for pattern, (style, node) in old_steps.items():
            if pattern not in new_steps:
                why = "檢查被刪掉了"
            elif _content(node) != _content(new_steps[pattern][1]):
                why = "檢查方式被改了"
            else:
                used, todo = set(), _names(node)
                while todo:
                    name = todo.pop()
                    if name in old_shared and name not in used:
                        used.add(name)
                        todo |= _names(old_shared[name])
                hit = sorted(used & touched)
                if not hit:
                    continue
                why = "、".join(f"共用的「{name}」被改了" for name in hit)
            users = _users(root, style, pattern)
            altered.append(f"- 『{_show(pattern)}』：{why}（`{path}`）")
            altered += [f"  - 用到它的規格：{u}" for u in users] or ["  - 規格裡目前沒有句子用到它"]
    return added, altered


def explain(error: str) -> str:
    """把 Python 的錯誤訊息換成白話。"""
    if "StepDefinitionNotFoundError" in error:
        return "這句規格還沒有對應的程式：請 AI 補上步驟（不可以改規格）"
    if "NotImplementedError" in error:
        return "功能還沒寫：請 AI 寫程式讓它通過"
    error = clean(error)      # 一定要先遮整段，再挑出一行、截短：順序反過來，剩下半段金鑰會認不出來
    lines = [ln[2:].strip() for ln in error.splitlines() if ln.startswith("E ")]
    detail = lines[0] if lines else error.strip().splitlines()[-1] if error.strip() else ""
    what = failure_kind(detail)
    detail = one_line(re.sub(r"^(AssertionError|assert)\s*:?\s*", "", detail))
    return f"{what}：{detail}" if detail else what


def failure_kind(detail: str) -> str:
    """這個錯誤是哪一種。由上往下比，符合第一個就停；只影響報表怎麼寫，不影響有沒有通過。"""
    if re.match(r"(AssertionError|assert)\b", detail):
        return "結果和規格不一樣"
    if "net::ERR_" in detail:
        return "網頁打不開"
    if (re.match(r"[\w.]*Timeout(Error|Expired|Exception)?\b|Failed: Timeout", detail)
            or re.search(r"Timeout \d+ms exceeded", detail)):
        return "等太久"
    if re.match(r"Failed\b", detail):                     # pytest.fail、該報錯卻沒有報錯
        return "結果和規格不一樣"
    if re.match(r"[A-Za-z_][\w.]*(:|$)", detail):         # 開頭是錯誤的名稱，例如 ValueError:
        return "步驟出錯"
    return "結果和規格不一樣"


def safe_name(name: str) -> str:
    """印在報表上的名稱和句子：先遮住金鑰。只用來顯示，判斷通不通過一律用原本的名稱。"""
    text = clean(name)
    return text + "]" if name.endswith("]") and not text.endswith("]") else text      # 名稱[測試資料]：括號補回來


def _as_code(text: str) -> str:
    """錯誤原文：先遮金鑰，再用程式碼的樣子顯示，不會被當成排版符號。"""
    return "`" + one_line(text).replace("`", "'") + "`"


def _too_long(timeouts: list[dict], note: str = "") -> list[str]:
    """跑太久的值：列出是哪一句、改成什麼、跑了幾秒。"""
    if not timeouts:
        return []
    return [f"### ⏱️ 規格預期值：有 {len(timeouts)} 個跑太久{note}", "",
            "跑到時間上限還沒跑完，就停掉了。這不是步驟出錯，也不能算抓到，所以列進「沒被檢查」：", "",
            *(f"- `{s['file']}` 第 {s['line']} 行：{s['text']}（{s['changed']}，跑了 {s['seconds']} 秒）"
              for s in timeouts), ""]


def junit_skipped(path: str | None) -> list[str]:
    """被跳過的測試名稱（去掉開頭的 test_）。跳過的場景不會出現在 cucumber 結果裡，只有這裡看得到。"""
    if not path:
        return []
    # bandit B314 誤報（使用者同意只排除這一行）：讀的是同一次檢查裡 pytest 剛產生的 report.xml，不是外面來的檔案
    return [re.sub(r"^test_", "", case.get("name", ""))
            for case in ET.parse(path).getroot().iter("testcase")  # nosec B314
            if case.find("skipped") is not None]


def junit_failures(path: str | None) -> dict[str, str]:
    """{測試名稱: 錯誤訊息}，只列沒通過的。"""
    if not path:
        return {}
    failures = {}
    # bandit B314 誤報（使用者同意只排除這一行）：讀的是同一次檢查裡 pytest 剛產生的 report.xml，不是外面來的檔案
    for case in ET.parse(path).getroot().iter("testcase"):  # nosec B314
        for tag in ("failure", "error"):
            node = case.find(tag)
            if node is not None:
                failures[case.get("name", "")] = (node.get("message") or "") + "\n" + (node.text or "")
    return failures


def describe_other(name: str, error: str) -> str:
    """不屬於任何規格場景的錯誤：載入失敗的測試檔、單元測試……換成看得懂的一行。"""
    if "collection failure" in error:
        return f"`{safe_name(name.replace('.', '/'))}.py`：測試檔載入失敗，裡面的測試一個都沒有跑"
    return f"{safe_name(re.sub(r'^test_', '', name))}：{explain(error)}"


def scenario_status(element: dict, junit_error: str | None) -> tuple[str, str, str]:
    """回傳 (狀態, 出問題的那一句, 原因)。"""
    if junit_error and "StepDefinitionNotFoundError" in junit_error:
        m = re.search(r'Step definition is not found: \w+ "(.*?)"', junit_error)
        return "failed", m[1] if m else "", explain(junit_error)
    for step in element["steps"]:
        result = step.get("result", {})
        if result.get("status") == "failed":
            return "failed", f"{step['keyword']} {step['name']}", explain(result.get("error_message", ""))
        if result.get("status") == "skipped":
            return "failed", f"{step['keyword']} {step['name']}", "這個場景被跳過，沒有真的檢查"
    if junit_error:
        return "failed", "", explain(junit_error)
    if not element["steps"]:
        return "failed", "", "這個場景沒有任何步驟"
    return "passed", "", ""


def build(
    results: list,
    failures: dict[str, str],
    mutation: dict | None,
    coverage: float | None,
    changed: list[str],
    title: str,
    skipped: list[str] | None = None,
    mutation_missing: bool = False,
    fail_under: float = 100,
    steps: tuple[list[str], list[str]] = ([], []),
    spec_mutation: dict | None = None,
    spec_mutation_missing: bool = False,
    security: dict | None = None,
    security_missing: bool = False,
    javascript: tuple[list[str], list[str], str] = ([], [], "passed"),
    web: tuple[list[str], list[str], str] = ([], [], "passed"),
    database: tuple[list[str], list[str], str] = ([], [], "passed"),
    other_scenes: str = "",
    compare_note: str = "",
) -> tuple[str, bool]:
    skipped = skipped or []
    changed_specs = [p for p in changed if kind(p) == "規格"]
    changed_gates = [p for p in changed if kind(p) == "關卡"]
    out: list[str] = []
    failed_total = 0
    passed_total = 0
    sections: list[str] = []

    scenario_ids = {el.get("id", "") for feature in results for el in feature.get("elements", [])}
    others = [describe_other(name, error) for name, error in failures.items() if name not in scenario_ids]
    for feature in results:
        rows_ok, rows_bad = [], []
        for el in feature.get("elements", []):
            status, step, why = scenario_status(el, failures.get(el.get("id", "")))
            example = re.search(r"\[(.*)\]$", el.get("id", ""))
            name = safe_name(el["name"]) + (f"（{safe_name(example[1])}）" if example else "")
            if status == "passed":
                rows_ok.append(name)
            else:
                rows_bad.append((name, safe_name(step), why))
        passed_total += len(rows_ok)
        failed_total += len(rows_bad)
        mark = "✅" if not rows_bad else "❌"
        part = [f"### {mark} 功能：{safe_name(feature['name'])}"
                f"（{len(rows_ok)} / {len(rows_ok) + len(rows_bad)} 通過）",
                f"規格檔：`{feature.get('uri', '')}`", ""]
        if rows_bad:
            part += ["| 沒通過的場景 | 卡在哪一句 | 原因 |", "|---|---|---|"]
            part += [f"| {n} | {s} | {w} |" for n, s, w in rows_bad]
            part.append("")
        if rows_ok:
            part += ["<details><summary>通過的場景</summary>", ""]
            part += [f"- ✅ {n}" for n in rows_ok]
            part += ["", "</details>", ""]
        sections.append("\n".join(part))

    guards_ok = True
    guard_lines: list[str] = []
    if mutation is not None:
        killed, survived = mutation.get("killed", 0), mutation.get("survived", 0)
        no_tests = mutation.get("no_tests", 0)
        total = mutation.get("total", 0)
        # mutmut 中途出錯時統計檔照樣會產生，只是有些改壞沒有結果：這些加起來少於總數，就是沒跑完
        checked = sum(mutation.get(k, 0) for k in ("killed", "survived", "no_tests", "timeout", "suspicious",
                                                   "segfault", "skipped"))
        mutation_missing |= checked < total
    if mutation_missing:
        guards_ok = False
        guard_lines.append("| ❌ 變異測試 | **變異測試沒有跑完**（中途出錯，沒有產生完整的統計）："
                           "不知道改壞程式時測試抓不抓得到 |")
    elif mutation is not None and total == 0:
        # 一次都沒改壞（例如統計檔是空的、或沒有程式可以改）：沒有真的檢查到，不能算通過
        guards_ok = False
        guard_lines.append("| ❌ 變異測試 | **變異測試一次都沒有把程式改壞**：沒有真的檢查到"
                           "「改壞程式時測試抓不抓得到」，請 AI 查明原因 |")
    elif mutation is not None:
        ok = survived == 0 and no_tests == 0
        guards_ok &= ok
        guard_lines.append(
            f"| {'✅' if ok else '❌'} 變異測試 | 故意把程式改壞 {total} 次，測試抓到 {killed} 次"
            + ("" if ok else f"，**有 {survived + no_tests} 次沒抓到**：代表規格或測試有漏洞，"
                             "請 AI 列出是哪裡、建議補哪個場景")
            + " |")
    spec_lines: list[str] = []
    if spec_mutation_missing:
        guards_ok = False
        guard_lines.append("| ❌ 規格預期值 | **規格預期值檢查沒有跑完**（中途出錯，沒有產生結果）："
                           "不知道改掉規格的預期值時測試抓不抓得到 |")
    elif spec_mutation is not None and spec_mutation.get("no_specs"):
        # 新專案還沒寫規格：這一項沒東西可以檢查，不擋（一個場景都沒跑到，另外會擋下）
        guard_lines.append("| ✅ 規格預期值 | 還沒有規格可以檢查 |")
    elif spec_mutation is not None and spec_mutation.get("total", 0) == 0:
        # 有規格卻一個值都沒改到：工具沒有真的檢查到，跟變異測試總數是 0 一樣，不能算通過
        guards_ok = False
        guard_lines.append("| ❌ 規格預期值 | **規格預期值一次都沒有改掉**：專案裡有規格，卻沒有真的檢查到"
                           "「改掉預期值時測試抓不抓得到」，請 AI 查明原因 |")
        spec_lines += _too_long(spec_mutation.get("timeouts", []))
    elif spec_mutation is not None:
        total, caught = spec_mutation.get("total", 0), spec_mutation.get("killed", 0)
        missed = spec_mutation.get("survived", [])
        unchecked, fixed = spec_mutation.get("unchecked", []), spec_mutation.get("fixed", [])
        timeouts = spec_mutation.get("timeouts", [])
        ok = not missed
        guards_ok &= ok
        sentences = ""
        if "then_total" in spec_mutation:
            sentences = (f"；那麼句共 {spec_mutation['then_total']} 句，"
                         f"其中 {spec_mutation.get('then_checked', 0)} 句有被檢查")
        mark = "✅" if ok else "❌"
        guard_lines.append(f"| {mark} 規格預期值 | 規格預期值：改掉 {total} 個，抓到 {caught} 個{sentences}"
                           + ("" if ok else f"，**有 {len(missed)} 個沒抓到**：改掉以後測試照樣通過，"
                                            "代表那一句的步驟沒有真的在檢查這個值")
                           + (f"；**有 {len(timeouts)} 個跑太久**，沒辦法檢查" if timeouts else "") + " |")
        if missed:
            spec_lines += [f"### ❌ 規格預期值：有 {len(missed)} 個改掉以後，測試照樣通過", "",
                           "把規格裡的預期值改掉，測試應該要變紅。下面這些改了還是通過，"
                           "代表這一句的步驟沒有真的在檢查這個值。請 AI 說明原因、建議怎麼補：", ""]
            spec_lines += [f"- `{s['file']}` 第 {s['line']} 行：{s['text']}（「{s['value']}」改成"
                           f"「{s.get('changed_to', '')}」照樣通過）" for s in missed]
            spec_lines.append("")
        # 下面三種只列出來、不擋合併；數字分開寫
        spec_lines += _too_long(timeouts, "（只列出，不擋合併）")
        spec_lines += [f"<details><summary>那麼句沒被檢查：{len(unchecked)} 句（只列出，不擋合併）</summary>", ""]
        for s in unchecked:
            spec_lines.append(f"- `{s['file']}` 第 {s['line']} 行：{s['text']}（{s.get('reason', '')}）")
            if s.get("error"):
                spec_lines.append(f"  - 原本的錯誤：{_as_code(s['error'])}")
        spec_lines += ["", "</details>", ""]
        spec_lines += [f"<details><summary>句型固定的字：{len(fixed)} 處（改了只會對不上步驟，不是預期值）</summary>",
                       ""]
        spec_lines += [f"- `{s['file']}` 第 {s['line']} 行：{s['text']}（「{s.get('value', '')}」）" for s in fixed]
        spec_lines += ["", "</details>", ""]
    if spec_mutation is not None and not spec_mutation_missing:
        # 測試有跑到、規格變異測試卻沒看到的規格（例如測試的接法工具認不得）：那些預期值沒人檢查，不能合併
        unseen = unseen_features((f.get("uri", "") for f in results), spec_mutation.get("features", []))
        if unseen:
            guards_ok = False
            guard_lines.append(f"| ❌ 規格預期值 | **有 {len(unseen)} 份規格測試有跑到、規格變異測試卻沒看到**："
                               "那些規格的預期值沒有被檢查 |")
            spec_lines += ["### ❌ 規格變異測試沒看到的規格", "",
                           "這些規格測試有跑到，規格變異測試卻沒有看到，裡面的預期值改掉時測試抓不抓得到，沒人知道。"
                           "請 AI 查明測試是怎麼接上這些規格的：", ""]
            spec_lines += [f"- `{u}`" for u in unseen]
            spec_lines.append("")
    if coverage is not None:
        ok = coverage >= fail_under
        shown = math.floor(coverage * 10) / 10     # 只捨不入：99.96% 顯示 99.9%，不會看起來像過了
        guards_ok &= ok
        guard_lines.append(f"| {'✅' if ok else '❌'} 覆蓋率 | 有 {shown:g}% 的程式被測試跑到"
                           + ("" if ok else f"（門檻 {fail_under:g}%）：沒跑到的程式碼沒人把關") + " |")

    for rows, details, status in (javascript, web, database):          # 選配的檢查
        guards_ok &= status != "failed"
        guard_lines += rows
        spec_lines += details

    # 資安檢查（tools/security.py 的結果）：沒有結果、或任何一項沒通過、沒跑完，都不能合併
    security_text: list[str] = []
    waiting = "not_started" in (javascript[2], web[2], database[2])
    if security_missing:
        guards_ok = False
        security_text = ["### ❌ 資安檢查沒有跑完", "",
                         "沒有產生資安檢查的結果：不知道有沒有金鑰外流、漏洞或危險寫法，算沒通過。", ""]
    elif security is not None:
        checks = security.get("checks", [])
        if not checks or any(c.get("status") not in ("passed", "not_started") for c in checks):
            guards_ok = False
        waiting |= any(c.get("status") == "not_started" for c in checks)
        security_text = [_security_render(checks), ""]

    nothing_ran = passed_total + failed_total == 0
    all_ok = failed_total == 0 and guards_ok and not skipped and not nothing_ran and not others
    if all_ok:
        verdict = "✅ **這一關全部通過。** 還要等 GitHub 上其他的檢查也全綠（例如 E2E），才可以合併、上線。"
        if waiting:
            verdict += "\n\n⏸️ 下面標 ⏸️ 的項目還沒有檢查，**不是通過**。"
    else:
        verdict = "❌ **有問題，不能合併，也不會上線。** 把下面的內容貼給 AI，請它修正。"
    out += [f"## {title}", "", verdict, "",
            f"你寫的場景：{passed_total} 個通過、{failed_total} 個沒通過。{other_scenes}", ""]
    if compare_note:
        out += [f"📝 {compare_note}", ""]
    if nothing_ran:
        out += ["### ❌ 一個場景都沒有跑到", "",
                "沒有任何規格真的被檢查，不能算通過。請 AI 查出為什麼場景沒有執行。", ""]
    if others:
        out += [f"### ❌ 測試程式本身出錯（{len(others)} 個）", "",
                "這些不是規格場景，是單元測試或測試檔本身出了問題；沒修好前不能算通過。把下面的內容貼給 AI：", ""]
        out += [f"- {line}" for line in others]
        out.append("")
    if skipped:
        out += [f"### ❌ 有 {len(skipped)} 個測試被跳過", "",
                "被跳過的測試沒有真的檢查，不能算通過。跳過測試是削弱關卡，請 AI 說明原因、由你決定：", ""]
        out += [f"- {safe_name(n)}" for n in skipped]
        out.append("")

    if changed_specs:
        out += ["### ⚠️ 這次修改動到了規格", "",
                "規格只能由你決定。請打開下面的檔案看「Files changed」，確認每一處改動都是你同意的：", ""]
        out += [f"- `{p}`" for p in changed_specs]
        out.append("")

    if changed_gates:
        out += ["### ⚠️ 這次修改動到了自動關卡", "",
                "這些檔案決定「什麼才算通過」。請打開「Files changed」確認改動是你同意的，"
                "特別是有沒有放寬門檻、跳過檢查：", ""]
        out += [f"- `{p}`" for p in changed_gates]
        out.append("")

    added_steps, altered_steps = steps
    if altered_steps:
        out += ["### ⚠️ 這次修改改到了已經存在的步驟", "",
                "步驟決定規格裡的一句話要怎麼檢查。下面這些句型的檢查方式變了，等於改了這些規格句子的檢查方式。"
                "請打開「Files changed」確認是你同意的（只標出來，不會擋下合併）：", ""]
        out += altered_steps
        out.append("")

    if added_steps:
        out += ["### 📝 這次修改新增了步驟", "", "新增的句型（列出來給你看，不用特別處理）：", ""]
        out += added_steps
        out.append("")

    out += sections
    if guard_lines:
        out += ["### 防止「改 A 壞 B」的自動檢查", "", "| 檢查 | 結果 |", "|---|---|", *guard_lines, ""]
    out += spec_lines
    out += security_text
    return "\n".join(out), all_ok


def _security_render(checks: list[dict]) -> str:
    """資安結果的白話表格：和 tools/security.py 印出來的一模一樣（共用同一段程式）。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from security import render  # noqa: PLC0415 — 只有給了 --security 才需要

    return render(checks)


def _read_json(path: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _listed(title: str, note: str, rows: list[str]) -> list[str]:
    return [f"### ❌ {title}", "", note, "", *(f"- {r}" for r in rows), ""] if rows else []


def _js_style(path: str) -> tuple[str, list[str]]:
    from security import DANGER, eslint_results  # noqa: PLC0415 — 只有裝了 JavaScript 檢查才需要

    result = eslint_results(path)
    if not result or not result[0]:
        return "| ❌ JavaScript 寫法 | **JavaScript 寫法檢查沒有跑完**：不知道有沒有問題，算沒通過 |", []
    bad = [m for m in result[1] if m["rule"] not in DANGER]          # 危險的寫法列在資安檢查
    if not bad:
        return f"| ✅ JavaScript 寫法 | 檢查了 {len(result[0])} 個檔案，沒有問題 |", []
    return (f"| ❌ JavaScript 寫法 | **JavaScript 寫法有問題**：{len(bad)} 個地方，列在下面 |",
            _listed(f"JavaScript 寫法：{len(bad)} 個地方有問題", "把下面的內容貼給 AI，請它修正：",
                    [f"`{m['file']}` 第 {m['line']} 行：{_as_code(m['text'])}（{m['rule'] or '看不懂這個檔案'}）"
                     for m in bad]))


def _js_types(path: str) -> tuple[str, list[str]]:
    data = _read_json(path)
    try:
        files, errors = int(data["files"]), [(e["file"], e["line"], e["text"]) for e in data["errors"]]
    except (TypeError, KeyError, ValueError):
        return "| ❌ TypeScript 型別 | **TypeScript 型別檢查沒有跑完**：不知道有沒有問題，算沒通過 |", []
    if not errors:
        return (f"| ✅ TypeScript 型別 | 檢查了 {files} 個檔案，都對得起來 |" if files else ""), []
    return (f"| ❌ TypeScript 型別 | **TypeScript 型別對不起來**：{len(errors)} 個地方，例如把文字當成金額，列在下面 |",
            _listed(f"TypeScript 型別：{len(errors)} 個地方對不起來", "把下面的內容貼給 AI，請它修正：",
                    [f"`{file}` 第 {line} 行：{_as_code(text)}" for file, line, text in errors]))


def _js_mutation(path: str) -> tuple[str, list[str]]:
    name = "JavaScript 變異測試"
    try:
        mutants = [(file, m["status"], m["location"]["start"]["line"])
                   for file, result in _read_json(path)["files"].items() for m in result["mutants"]]
    except (TypeError, KeyError, AttributeError):
        return f"| ❌ {name} | **{name}沒有跑完**：不知道改壞規則時測試抓不抓得到 |", []
    if not mutants:
        return f"| ❌ {name} | **一次都沒有把程式改壞**：沒有真的檢查到，請 AI 查明原因 |", []
    killed, slow = (sum(status == wanted for _, status, _ in mutants) for wanted in ("Killed", "Timeout"))
    # 只有「抓到」算數；沒抓到、沒測到、被略過、中途出錯都算沒抓到
    missed = [(file, line) for file, status, line in mutants if status not in ("Killed", "Timeout")]
    ok = not missed and killed > 0
    row = (f"| {'✅' if ok else '❌'} {name} | 故意把程式改壞 {len(mutants)} 次，抓到 {killed} 次"
           + (f"；跑太久 {slow} 次，沒辦法檢查" if slow else "")
           + (f"，**有 {len(missed)} 次沒抓到**：代表規格或測試有漏洞" if missed else "") + " |")
    return row, _listed(f"{name}：有 {len(missed)} 次沒抓到",
                        "下面這些地方改壞了，測試還是通過。請 AI 說明原因、建議補哪個場景：",
                        [f"`{file}` 第 {line} 行" for file, line in dict.fromkeys(missed)])


def javascript_checks(eslint: str | None, types: str | None, mutation: str | None) -> tuple[list[str], list[str], str]:
    """選配的 JavaScript 檢查（specs/JavaScript檢查.feature）：回傳（表格的列, 沒通過的清單, 狀態）。

    有指定、結果檔卻不在或看不懂，就是沒跑完，算沒通過。都沒指定：專案有程式檔就寫「尚未開始」，沒有就不列。
    """
    done = [judge(path) for judge, path in ((_js_style, eslint), (_js_types, types), (_js_mutation, mutation)) if path]
    if done:
        rows = [row for row, _ in done if row]
        failed = any(row.startswith("| ❌") for row in rows)
        return rows, [line for _, lines in done for line in lines], "failed" if failed else "passed"
    files = (_git(".", "ls-files", *(f"*.{e}" for e in ("js", "mjs", "cjs", "jsx", "ts", "mts", "cts", "tsx"))) or "")
    if not files:
        return [], [], "passed"
    return ([f"| ⏸️ JavaScript 和 TypeScript | **尚未開始**：專案有 {len(files.splitlines())} 個程式檔，還沒有裝檢查。"
             "這一項不是通過，請 AI 接上起手包選配的 JavaScript 檢查 |"], [], "not_started")


def other_scenes(web: str | None, database: str | None) -> str:
    """畫面和資料庫的場景另外執行：數字分開寫，不然開頭會說「0 個沒通過」，下面卻是紅的。"""
    said = []
    for path, name in ((web, "畫面"), (database, "資料庫")):
        data = _read_json(path) if path else None
        try:
            total, bad = int(data["scenarios"]), len({r["where"] for r in data["scenario_problems"]})
        except (TypeError, KeyError, ValueError):
            continue                         # 沒跑完、看不懂：由各自的那一列擋下
        if total:
            said.append(f"{name} {total} 個（" + (f"有 {bad} 個沒通過" if bad else "全部通過") + "）")
    return f"另外執行的場景：{'、'.join(said)}。" if said else ""


def no_base(base: str | None) -> str:
    """沒有可以比對的版本時，說清楚為什麼沒有列出改了哪些規格和關卡。"""
    if not base or _git(".", "cat-file", "-e", base) is not None:
        return ""
    if not base.strip("0") or _git(".", "rev-parse", "--verify", "HEAD") is None:
        return "這是第一次，沒有舊版可以比對，所以沒有列出改了哪些規格和關卡。"
    return f"找不到可以比對的版本（{safe_name(base)}），所以**沒有列出改了哪些規格和關卡**。"


def web_checks(path: str | None) -> tuple[list[str], list[str], str]:
    """選配的網頁畫面檢查（specs/網頁畫面檢查.feature）：讀 tools/web_checks.py 的結果。

    回傳（表格的列, 清單, 狀態）。
    """
    if not path:
        found = _git(".", "ls-files", "*.html", "*.htm", "*.jinja", "*.jinja2", "specs/畫面*.feature") or ""
        if not found:
            return [], [], "passed"
        return (["| ⏸️ 網頁畫面 | **尚未開始**：專案有網頁，還沒有用瀏覽器檢查。這一項不是通過，"
                 "請 AI 接上起手包選配的網頁畫面檢查 |"], [], "not_started")
    data = _read_json(path)
    try:
        pages, features, total = len(data["pages"]), int(data["features"]), int(data["scenarios"])
        problems, scenes, notes = ([f"`{r['where']}`：{r['text']}" if key != "scenario_problems"
                                    else f"{safe_name(r['where'])}：{r['text']}" for r in data[key]]
                                   for key in ("problems", "scenario_problems", "notes"))
    except (TypeError, KeyError, ValueError):
        return ["| ❌ 網頁畫面 | **網頁畫面檢查沒有跑完**：不知道網頁有沒有壞掉，算沒通過 |"], [], "failed"
    if not pages:
        return ["| ❌ 網頁畫面 | **一頁都沒有檢查到**：請 AI 查明原因 |"], [], "failed"
    rows = [f"| {'❌' if problems else '✅'} 網頁畫面 | 用瀏覽器檢查了 {pages} 頁（電腦和手機寬度），"
            + (f"**有 {len(problems)} 個問題**，列在下面 |" if problems else "沒有問題 |")]
    if features:
        ok = not scenes and total > 0
        rows.append(f"| {'✅' if ok else '❌'} 畫面規格 | 照著操作 {total} 個場景，"
                    + ("全部通過 |" if ok else f"**有 {len(scenes)} 個沒有通過**，列在下面 |" if scenes
                       else "**一個場景都沒有** |"))
    else:
        ok = True
        rows.append("| 📝 畫面規格 | 還沒有畫面規格（`specs/畫面.feature`）：只檢查了每一頁，沒有照著操作 |")
    note = "把下面的內容貼給 AI，請它修正（截圖在這次執行的附件 web）："
    details = _listed(f"網頁畫面：{len(problems)} 個問題", note, problems)
    details += _listed(f"畫面規格：{len(scenes)} 個沒有通過", note, scenes)
    if notes:
        details += [f"<details><summary>網頁畫面：{len(notes)} 件事給你參考（不擋合併）</summary>", "",
                    *(f"- {n}" for n in notes), "", "</details>", ""]
    return rows, details, "passed" if ok and not problems else "failed"


def db_checks(path: str | None) -> tuple[list[str], list[str], str]:
    """選配的資料庫檢查（specs/PostgreSQL檢查.feature）：讀 tools/db_checks.py 的結果。回傳（表格的列, 清單, 狀態）。"""
    if not path:
        if not _git(".", "ls-files", "*.sql", "*alembic.ini", "specs/資料庫*.feature"):
            return [], [], "passed"
        return (["| ⏸️ 資料庫 | **尚未開始**：專案有用資料庫，還沒有用真的資料庫檢查。這一項不是通過。"
                 "用 PostgreSQL 的，請 AI 接上起手包選配的資料庫檢查；其他資料庫還不支援 |"], [], "not_started")
    data = _read_json(path)
    if isinstance(data, dict) and isinstance(data.get("stopped"), str):
        why = _as_code(data["stopped"])
        # 電腦上沒有裝 PostgreSQL：本機不算紅燈，由 GitHub 檢查；在 GitHub 上遇到一樣擋下
        if data.get("no_postgres") is True and not os.environ.get("CI"):
            return [f"| ⏸️ 資料庫 | **這次沒有檢查**，不是通過：{why} |"], [], "not_started"
        return [f"| ❌ 資料庫 | **資料庫檢查沒有跑完**：{why}。不知道客戶的資料有沒有隔開，算沒通過 |"], [], "failed"
    try:
        version, tables, separated = safe_name(str(data["version"])), int(data["tables"]), int(data["separated"])
        features, total = int(data["features"]), int(data["scenarios"])
        problems, scenes, notes = ([f"`{r['where']}`：{r['text']}" if key != "scenario_problems"
                                    else f"{safe_name(r['where'])}：{r['text']}" for r in data[key]]
                                   for key in ("problems", "scenario_problems", "notes"))
    except (TypeError, KeyError, ValueError):
        return ["| ❌ 資料庫 | **資料庫檢查沒有跑完**：不知道客戶的資料有沒有隔開，算沒通過 |"], [], "failed"
    if not tables:
        return ["| ❌ 資料庫 | **一張表都沒有檢查到**：請 AI 查明原因 |"], [], "failed"
    rows = [f"| {'❌' if problems else '✅'} 資料庫 | 用臨時的 PostgreSQL {version} 檢查了 {tables} 張表"
            f"（{separated} 張每個客戶分開），"
            + (f"**有 {len(problems)} 個問題**，列在下面" if problems else "沒有問題")
            + ("（這是第一次，建表檔案沒有舊版可以比對）" if data.get("first") is True else "") + " |"]
    ok = not features or (not scenes and total > 0)
    if features:
        rows.append(f"| {'✅' if ok else '❌'} 資料庫規格 | 在真的資料庫執行 {total} 個場景，"
                    + ("全部通過 |" if ok else f"**有 {len(scenes)} 個沒有通過**，列在下面 |" if scenes
                       else "**一個場景都沒有** |"))
    else:
        rows.append("| 📝 資料庫規格 | 還沒有資料庫規格（`specs/資料庫.feature`）：只檢查了資料表 |")
    note = "把下面的內容貼給 AI，請它修正："
    details = _listed(f"資料庫：{len(problems)} 個問題", note, problems)
    details += _listed(f"資料庫規格：{len(scenes)} 個沒有通過", note, scenes)
    if notes:
        details += [f"<details><summary>資料庫：{len(notes)} 件事請你確認（不擋合併）</summary>", "",
                    *(f"- {n}" for n in notes), "", "</details>", ""]
    return rows, details, "passed" if ok and not problems else "failed"


def read_fail_under(pyproject: str) -> float:
    """覆蓋率門檻只在 pyproject.toml 設定一次；讀不到就用最嚴格的 100%。"""
    path = Path(pyproject)
    if not path.is_file():
        return 100
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    return float(config.get("tool", {}).get("coverage", {}).get("report", {}).get("fail_under", 100))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--junit")
    ap.add_argument("--mutation")
    ap.add_argument("--coverage", type=float)
    ap.add_argument("--coverage-json")
    ap.add_argument("--pyproject", default="pyproject.toml")
    ap.add_argument("--changed", nargs="*", default=[])
    ap.add_argument("--base")
    ap.add_argument("--spec-mutation")
    ap.add_argument("--security", help="tools/security.py 的結果；有指定、檔案卻不在或看不懂，就是沒跑完，不能合併")
    ap.add_argument("--js-eslint", help="以下三個有裝 JavaScript 檢查才有；結果檔不在或看不懂，就是沒跑完，不能合併")
    ap.add_argument("--js-types")
    ap.add_argument("--js-mutation")
    ap.add_argument("--web", help="有裝網頁畫面檢查才有：tools/web_checks.py 的結果")
    ap.add_argument("--db", help="有裝資料庫檢查才有：tools/db_checks.py 的結果")
    ap.add_argument("--title", default="測試報表")
    # 以下是 CI 和本機共用的選項（以前寫在 CI 的 bash 裡，現在改由報表自己做，Windows 和 Linux 都一樣）
    ap.add_argument("--changed-since", help="跟這個版本比，這次改到的所有檔案都交給報表（版本不存在就當沒改）")
    ap.add_argument("--lint", help="靜態檢查的結果（success 以外都算沒通過）")
    ap.add_argument("--tests", help="跑全部規格那一步的結果（success 以外都算出錯）")
    ap.add_argument("--out", help="報表另外寫進這個檔案（UTF-8）")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):     # Windows 導出輸出時預設不是 UTF-8，印不出 ✅、❌
        sys.stdout.reconfigure(encoding="utf-8")
    # 結果檔不在時，跟以前 CI 的「[ -f 檔案 ] && 才交給報表」一樣：當成沒給
    if args.junit and not Path(args.junit).is_file():
        args.junit = None
    if args.coverage_json and not Path(args.coverage_json).is_file():
        args.coverage_json = None
    if args.changed_since and _git(".", "cat-file", "-e", args.changed_since) is not None:
        listed = _git(".", "diff", "--name-only", args.changed_since, "HEAD") or ""
        args.changed = [*args.changed, *listed.splitlines()]
        args.base = args.base or args.changed_since

    results = json.loads(Path(args.results).read_text(encoding="utf-8"))
    # 有指定變異統計、檔案卻不在：代表變異測試中途出錯，要算沒通過，不可以當成「沒做這項檢查」。
    mutation_missing = bool(args.mutation) and not Path(args.mutation).is_file()
    mutation = None
    if args.mutation and not mutation_missing:
        mutation = json.loads(Path(args.mutation).read_text(encoding="utf-8"))
    failures = junit_failures(args.junit)
    changed = [p for p in args.changed if p]
    # 規格變異測試：結果檔不在就是沒跑完，不能合併
    spec_missing = bool(args.spec_mutation) and not Path(args.spec_mutation).is_file()
    spec = None
    if args.spec_mutation and not spec_missing:
        spec = json.loads(Path(args.spec_mutation).read_text(encoding="utf-8"))
    security = None
    if args.security and Path(args.security).is_file():
        try:
            security = json.loads(Path(args.security).read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            security = None
    coverage = args.coverage
    if args.coverage_json:
        coverage = json.loads(Path(args.coverage_json).read_text(encoding="utf-8"))["totals"]["percent_covered"]
    text, ok = build(results, failures, mutation, coverage, changed, args.title,
                     skipped=junit_skipped(args.junit), mutation_missing=mutation_missing,
                     fail_under=read_fail_under(args.pyproject),
                     steps=step_changes(changed, args.base) if args.base else ([], []),
                     spec_mutation=spec, spec_mutation_missing=spec_missing,
                     security=security, security_missing=bool(args.security) and security is None,
                     javascript=javascript_checks(args.js_eslint, args.js_types, args.js_mutation),
                     web=web_checks(args.web), database=db_checks(args.db),
                     other_scenes=other_scenes(args.web, args.db), compare_note=no_base(args.changed_since))

    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    # 報表以外的兩關：沒通過時在報表後面補一段，而且一定擋下
    extra = []
    if args.lint is not None and args.lint != "success":
        extra.append("\n### ❌ 靜態檢查沒通過\n程式碼有錯字或沒用到的東西。"
                     "請 AI 執行 `uv run --group dev ruff check .` 並修正。\n")
        ok = False
    elif args.tests is not None and args.tests != "success" and ok:
        extra.append("\n### ❌ 測試程式本身出錯\n請 AI 查看這次執行的紀錄（Actions → 這次執行 → 全部規格）並修正。\n")
    if args.tests is not None and args.tests != "success":
        ok = False
    for part in extra:
        print(part, end="")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(part)
    if args.out:
        Path(args.out).write_text(text + "\n" + "".join(extra), encoding="utf-8", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
