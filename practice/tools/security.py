"""把資安工具的結果整理成白話，交給中文報表（tools/report.py --security）。

用法（CI 先執行各個工具、把結果存成 JSON，再交給這支程式）：
    python tools/security.py --out security.json
        [--gitleaks gitleaks.json] [--env] [--bandit bandit.json]
        [--pip-audit 專案套件=a.json] [--accept security-accept.toml] [--zizmor zizmor.json] [--web]
        [--eslint js-results/eslint.json] [--npm-audit js-results/npm-audit.json]

規則（specs/資安檢查.feature）：
- 有指定、結果檔卻不在或看不懂：等於工具沒跑完，算沒通過，不可以當作沒問題。
- 絕不印出金鑰內容：gitleaks 只取檔案、行數、哪一次提交、哪一種金鑰，不碰 Secret、Match 這些欄位。
- 沒有修正版的套件漏洞只列出來、由使用者決定，不擋合併；有修正版的擋下。
- --web：專案有網頁檔、又沒有交 --eslint 時寫「尚未開始」（還沒有裝 JavaScript 檢查），不算通過、也不擋。
- 沒有交結果的工具（例如在自己的電腦上只跑了一部分）：寫「這次沒有檢查」，不算通過、也不擋。
- --eslint、--npm-audit：裝了選配的 JavaScript 檢查才有（specs/JavaScript檢查.feature）。

結果印在畫面上（白話），也寫進 --out 指定的 JSON。有任何一項沒通過或沒跑完，結束碼是 1。
"""
import argparse
import json
import re
import subprocess
import sys
import tomllib
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

PASSED, FAILED, INCOMPLETE, NOT_STARTED = "passed", "failed", "incomplete", "not_started"
MARK = {PASSED: "✅", FAILED: "❌", INCOMPLETE: "❌", NOT_STARTED: "⏸️"}
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")
ENV_EXAMPLES = re.compile(r"\.(example|sample|template)$")
PAGES = ("*.html", "*.htm")
SCRIPTS = ("*.js", "*.mjs", "*.cjs", "*.jsx", "*.ts", "*.mts", "*.cts", "*.tsx")
WEB_FILES = PAGES + SCRIPTS
# 會讓別人的程式混進網頁的寫法（ESLint 的規則名稱）；其他規則算「寫法」，由 tools/report.py 判斷
DANGER = {"no-unsanitized/method", "no-unsanitized/property", "no-eval", "no-implied-eval", "no-new-func",
          "no-script-url"}
NPM_SCOPE = "JavaScript 套件"       # 暫時接受清單裡，JavaScript 套件的範圍（scope）


def load(path: str):
    """讀工具的 JSON 結果；檔案不在或不是 JSON 就回傳 None（代表工具沒跑完）。"""
    file = Path(path)
    if not file.is_file():
        return None
    try:
        return json.loads(file.read_text(encoding="utf-8") or "null")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def check(name: str, tool: str, status: str, summary: str, findings: list[dict] | None = None,
          notes: list[dict] | None = None) -> dict:
    return {"name": name, "tool": tool, "status": status, "summary": summary,
            "findings": findings or [], "notes": notes or []}


def incomplete(name: str, tool: str) -> dict:
    return check(name, tool, INCOMPLETE,
                 f"**{tool} 沒有跑完**（沒有產生結果，或結果看不懂）：不知道有沒有問題，算沒通過")


def not_checked(name: str, tool: str) -> dict:
    """沒有交結果的工具：老實寫出來，不然看起來像全部都檢查過。"""
    return check(name, tool, NOT_STARTED, "**這次沒有檢查**，不是通過。以 GitHub 上 PR 的檢查為準")


# 每個專案都要有的檢查：沒有交結果時也要列出來
ALWAYS = (("gitleaks", "金鑰外流（全部提交歷史）", "gitleaks"), ("env", ".env 沒有被提交", "git"),
          ("bandit", "Python 寫法", "bandit"), ("pip_audit", "套件漏洞", "pip-audit"),
          ("zizmor", "自動化設定（.github/workflows/）", "zizmor"))


def gitleaks(path: str) -> dict:
    name, tool = "金鑰外流（全部提交歷史）", "gitleaks"
    data = load(path)
    if not isinstance(data, list):
        return incomplete(name, tool)
    findings = [{
        # 只放位置和種類；Secret、Match、Line 這些欄位有金鑰內容，一律不拿
        "where": f"`{f.get('File', '?')}` 第 {f.get('StartLine', '?')} 行"
                 f"（提交 {str(f.get('Commit', ''))[:8] or '尚未提交'}）",
        "what": f"看起來像金鑰（{f.get('RuleID', '未知種類')}）",
        "risk": "別人拿到這把金鑰，就能用你的帳號花錢或讀資料",
        "fix": "已經推上 GitHub 的話，先到該服務的後台停用這把金鑰，再從檔案和歷史中移除；只刪檔案不夠",
    } for f in data if isinstance(f, dict)]
    if findings:
        return check(name, tool, FAILED, f"發現 {len(findings)} 處疑似金鑰", findings)
    return check(name, tool, PASSED, "全部提交歷史裡沒有發現金鑰")


def git_lines(*args: str) -> list[str] | None:
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=false", *args], capture_output=True, text=True,
                             encoding="utf-8", check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [line for line in out.splitlines() if line.strip()]


def env_committed() -> dict:
    name, tool = ".env 沒有被提交", "git"
    now = git_lines("ls-files")
    history = git_lines("log", "--all", "--diff-filter=A", "--name-only", "--format=")
    if now is None or history is None:
        return incomplete(name, tool)

    def is_env(path: str) -> bool:
        return bool(ENV_FILE.search(path)) and not ENV_EXAMPLES.search(path)

    found = sorted({p for p in now + history if is_env(p)})
    if found:
        return check(name, tool, FAILED, f"有 {len(found)} 個 .env 檔被提交過", [{
            "where": f"`{p}`" + ("（現在還在）" if p in now else "（只在歷史裡）"),
            "what": ".env 是放金鑰的檔案，不應該進 git",
            "risk": "裡面的金鑰會跟著程式碼被別人看到",
            "fix": "先到後台停用裡面的金鑰，再從 git 移除，並確認 .gitignore 有 .env",
        } for p in found])
    return check(name, tool, PASSED, "現在和歷史裡都沒有 .env 檔")


def bandit(path: str) -> dict:
    name, tool = "Python 寫法", "bandit"
    data = load(path)
    if not isinstance(data, dict) or "results" not in data:
        return incomplete(name, tool)
    if data.get("errors"):
        files = "、".join(f"`{e.get('filename', '?')}`" for e in data["errors"])
        return check(name, tool, INCOMPLETE, f"**bandit 有檔案沒檢查到**：{files}，算沒通過")
    bad = [r for r in data["results"] if r.get("issue_severity") in ("MEDIUM", "HIGH")]
    findings = [{
        "where": f"`{r.get('filename', '?')}` 第 {r.get('line_number', '?')} 行",
        "what": f"{r.get('test_id', '')}：{r.get('issue_text', '')}（嚴重度 {r.get('issue_severity')}）",
        "risk": "這種寫法可能被人利用來執行不該執行的程式或讀到不該讀的資料",
        "fix": "請 AI 說明這一行為什麼被判定、建議改法；是誤報的話由你決定，只排除那一行並寫原因",
    } for r in bad]
    files = len(data.get("metrics", {})) - 1 if data.get("metrics") else 0
    if findings:
        return check(name, tool, FAILED, f"發現 {len(findings)} 個中度以上的問題", findings)
    return check(name, tool, PASSED, f"檢查了 {max(files, 0)} 個檔案，沒有中度以上的問題")


def short(text: str | None, limit: int = 120) -> str:
    """漏洞說明的開頭一段：拿掉 Markdown 標題（### Summary）、換行和表格用的 |。"""
    text = re.sub(r"#+\s*summary\s*", "", text or "", flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).replace("|", "／").strip()
    return text[:limit] + ("……" if len(text) > limit else "")


def load_accept(path: str | None) -> dict | None:
    """暫時接受清單（security-accept.toml）；沒指定就是空的，指定了卻讀不到回傳 None（當成沒跑完）。"""
    if not path:
        return {"accept": []}
    try:
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None


def accepted_until(accept: dict, label: str, package: str, vuln: dict) -> str | None:
    """這個漏洞在暫時接受清單裡嗎？在的話回傳到期日（YYYY-MM-DD）。只認清單上的範圍、套件和編號。"""
    names = {vuln.get("id", ""), *vuln.get("aliases", [])}
    for entry in accept.get("accept", []):
        if (entry.get("scope") == label and entry.get("package", "").lower() == package.lower()
                and names & set(entry.get("ids", []))):
            return str(entry.get("until", ""))
    return None


def accept_note(entries: list[dict], accepted: list[str]) -> str:
    """「暫時接受幾個、到期日」；清單是空的就不寫。"""
    listed = sum(len(e.get("ids", [])) for e in entries)
    if not listed:
        return ""
    dates = "、".join(sorted(set(accepted))) or "、".join(sorted({str(e.get("until")) for e in entries}))
    return f"；**暫時接受 {len(accepted)} 個，到期日 {dates}**（清單上共 {listed} 個編號）"


def accept_row(where: str, until: str, risk: str, today: date) -> tuple[bool, dict]:
    """暫時接受清單上的漏洞：回傳（過期了嗎, 要列出來的那一列）。"""
    try:
        expired = date.fromisoformat(until) < today
    except ValueError:       # 到期日寫錯：不能當成接受
        expired = True
    if expired:
        return True, {"where": where, "what": f"暫時接受的期限（{until}）已經過了，自動變回擋下",
                      "risk": "照著漏洞說明，別人可能利用這個套件攻擊",
                      "fix": "升級，或由你決定是否再延長（最多 30 天）"}
    return False, {"where": where, "what": f"暫時接受，到 {until}", "risk": risk,
                   "fix": "到期前升級；到期後自動變回擋下"}


def pip_audit(specs: list[str], accept_path: str | None = None, today: date | None = None) -> dict:
    name, tool = "套件漏洞", "pip-audit"
    today = today or date.today()
    accept = load_accept(accept_path)
    if accept is None:
        return check(name, tool, INCOMPLETE, f"**讀不到暫時接受清單 `{accept_path}`**，算沒通過")
    findings, notes, total = [], [], 0
    accepted: list[str] = []
    for spec in specs:
        label, _, path = spec.partition("=")
        data = load(path)
        if not isinstance(data, dict) or "dependencies" not in data:
            return check(name, tool, INCOMPLETE, f"**pip-audit 沒有跑完**（{label}）：不知道有沒有漏洞，算沒通過")
        skipped = [d.get("name", "?") for d in data["dependencies"] if d.get("skip_reason")]
        if skipped:
            return check(name, tool, INCOMPLETE,
                         f"**pip-audit 有套件沒檢查到**（{label}：{'、'.join(skipped)}），算沒通過")
        total += len(data["dependencies"])
        for dep in data["dependencies"]:
            for vuln in dep.get("vulns", []):
                where = f"{label}：`{dep.get('name')}` {dep.get('version')}（{vuln.get('id', '')}）"
                until = accepted_until(accept, label, dep.get("name", ""), vuln)
                if until is not None:
                    expired, row = accept_row(where, until, short(vuln.get("description")), today)
                    (findings if expired else notes).append(row)
                    accepted += [] if expired else [until]
                    continue
                if vuln.get("fix_versions"):
                    findings.append({"where": where, "what": "這個版本有已知漏洞，而且已經有修正版",
                                     "risk": "照著漏洞說明，別人可能利用這個套件攻擊",
                                     "fix": f"升級到 {'、'.join(vuln['fix_versions'])} 以上"})
                else:
                    notes.append({"where": where, "what": "有已知漏洞，但還沒有修正版",
                                  "risk": short(vuln.get("description")) or "請 AI 說明影響",
                                  "fix": "由你決定：換掉、等待，或接受（接受要寫期限，最多 30 天）"})
    accept_text = accept_note([e for e in accept.get("accept", []) if e.get("scope") != NPM_SCOPE], accepted)
    unfixed = len(notes) - len(accepted)
    if findings:
        return check(name, tool, FAILED, f"有 {len(findings)} 個漏洞要處理（有修正版或接受已到期）{accept_text}",
                     findings, notes)
    summary = f"檢查了 {total} 個套件，沒有可以修正的漏洞{accept_text}"
    if unfixed:
        summary += f"；有 {unfixed} 個還沒有修正版的漏洞，列在下面由你決定"
    return check(name, tool, PASSED, summary, notes=notes)


def zizmor_where(finding: dict) -> str:
    """zizmor 的位置欄位版本間會變，盡量找出檔名和行數，找不到就寫 ?。"""
    for loc in finding.get("locations", []):
        text = json.dumps(loc, ensure_ascii=False)
        path = re.search(r'"given_path":\s*"([^"]+)"', text)
        row = re.search(r'"start_point":\s*\{\s*"row":\s*(\d+)', text)
        if path:
            return f"`{path[1]}` 第 {int(row[1]) + 1 if row else '?'} 行"
    return "`.github/workflows/`"


def zizmor(path: str) -> dict:
    name, tool = "自動化設定（.github/workflows/）", "zizmor"
    data = load(path)
    if not isinstance(data, list):
        return incomplete(name, tool)
    findings = [{
        "where": zizmor_where(f),
        "what": f"{f.get('ident', '')}：{f.get('desc', '')}"
                f"（嚴重度 {f.get('determinations', {}).get('severity', '?')}）",
        "risk": "自動化流程可能被人利用，拿到 repo 的權限或改掉檢查結果",
        "fix": "請 AI 依 zizmor 的說明修正；是誤報的話由你決定，只排除那一行並寫原因",
    } for f in data if isinstance(f, dict)]
    if findings:
        return check(name, tool, FAILED, f"發現 {len(findings)} 個中度以上的問題", findings)
    return check(name, tool, PASSED, "沒有中度以上的問題")


def patched_version(advisory_range: str) -> str | None:
    """受影響的範圍寫「<2.5.6」，代表 2.5.6 已經修好；寫「<=2.88.2」或「*」，代表還沒有修正版。"""
    found = re.findall(r"<\s*(\d[^\s|]*)", advisory_range)
    return found[-1] if found else None


def npm_audit(path: str, accept_path: str | None = None, today: date | None = None) -> dict:
    """npm audit --json 的結果。連不上網時它也會寫出 JSON，但沒有漏洞清單，不可以當成 0 個漏洞。"""
    name, tool = "JavaScript 套件漏洞", "npm audit"
    today = today or date.today()
    accept, data = load_accept(accept_path), load(path)
    if accept is None:
        return check(name, tool, INCOMPLETE, f"**讀不到暫時接受清單 `{accept_path}`**，算沒通過")
    if not isinstance(data, dict) or not isinstance(data.get("vulnerabilities"), dict):
        return incomplete(name, tool)
    total = data.get("metadata", {}).get("dependencies", {}).get("total", 0)
    if not total:
        return check(name, tool, INCOMPLETE, "**npm audit 沒有檢查到任何套件**，算沒通過")
    findings, notes = [], []
    accepted: list[str] = []
    for package, entry in data["vulnerabilities"].items():
        # via 裡的文字是「因為用了哪個套件」，那個套件自己會另外列一筆；有內容的才是漏洞本身
        for advisory in [via for via in entry.get("via", []) if isinstance(via, dict)]:
            number = advisory.get("url", "").rsplit("/", 1)[-1]
            where, risk = f"`{package}`（{number}）", short(advisory.get("title")) or "請 AI 說明影響"
            until = accepted_until(accept, NPM_SCOPE, package, {"id": number})
            if until is not None:
                expired, row = accept_row(where, until, risk, today)
                (findings if expired else notes).append(row)
                accepted += [] if expired else [until]
                continue
            # npm 說不能修，常常只是上層套件鎖住舊版；修正版已經有了，就要擋下
            patched = patched_version(advisory.get("range", ""))
            if patched or entry.get("fixAvailable"):
                fix = f"升級到 {patched} 以上" if patched else "請 AI 用 npm audit 查看要升級哪個套件"
                findings.append({"where": where, "what": "這個版本有已知漏洞，而且已經有修正版", "risk": risk,
                                 "fix": fix + "；上層套件鎖住舊版時，在 package.json 的 overrides 指定版本"})
            else:
                notes.append({"where": where, "what": "有已知漏洞，但還沒有修正版（或公告沒寫清楚）", "risk": risk,
                              "fix": "由你決定：換掉、等待，或接受（接受要寫期限，最多 30 天）"})
    if data["vulnerabilities"] and not findings and not notes:
        return check(name, tool, INCOMPLETE, "**npm audit 說有漏洞，卻找不到是哪一個**，算沒通過")
    text = accept_note([e for e in accept.get("accept", []) if e.get("scope") == NPM_SCOPE], accepted)
    if findings:
        return check(name, tool, FAILED, f"有 {len(findings)} 個漏洞要處理（有修正版或接受已到期）{text}",
                     findings, notes)
    summary = f"檢查了 {total} 個套件，沒有可以修正的漏洞{text}"
    if len(notes) > len(accepted):
        summary += f"；有 {len(notes) - len(accepted)} 個還沒有修正版的漏洞，列在下面由你決定"
    return check(name, tool, PASSED, summary, notes=notes)


def eslint_results(path: str) -> tuple[set[str], list[dict]] | None:
    """ESLint 的結果：回傳（檢查過的檔案, 發現的問題）。路徑換成從專案算起；看不懂就回傳 None。"""
    data = load(path)
    if not isinstance(data, list):
        return None
    try:
        files, found = set(), []
        for result in data:
            file = Path(result["filePath"])
            file = file.resolve().relative_to(Path.cwd().resolve()) if file.is_absolute() else file
            files.add(file.as_posix())
            found += [{"file": file.as_posix(), "line": m.get("line", "?"), "rule": m.get("ruleId"),
                       "text": m.get("message", "")} for m in result["messages"]]
        return files, found
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


class Page(HTMLParser):
    """找出直接寫在網頁檔裡的程式：ESLint 看不到，所以一律要搬到獨立的程式檔。"""

    def __init__(self, text: str):
        super().__init__()
        self.found: list[tuple[int, str]] = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, values = self.getpos()[0], dict(attrs)
        kind = (values.get("type") or "").strip().lower()
        # 有 src 的是另外的檔案；type 是資料（例如 application/json、text/template）的不會被執行
        if tag == "script" and "src" not in values and (kind in ("", "module") or "javascript" in kind
                                                       or "ecmascript" in kind):
            self.found.append((line, "直接寫在 `<script>` 裡的程式"))
        for name, value in attrs:
            if name.startswith("on"):
                self.found.append((line, f"直接寫在 `{name}` 裡的程式"))
            elif re.sub(r"[\s\x00-\x1f]", "", value or "").lower().startswith("javascript:"):
                self.found.append((line, f"寫在 `{name}` 裡的 javascript: 網址"))


def third_party(entries: list[dict]) -> tuple[list[dict], list[str]]:
    """使用者同意不檢查的檔案（別人寫好的程式）：回傳（要列出來的, 內容和同意時不一樣的檔案）。"""
    notes, changed = [], []
    for entry in entries:
        file = str(entry.get("file"))
        if not Path(file).is_file():             # 已經刪掉的，不用管
            continue
        if (git_lines("hash-object", "--", file) or [None])[0] != entry.get("hash"):
            changed.append(file)
        else:
            notes.append({"where": f"`{file}`", "what": "別人寫好的程式，你同意不檢查",
                          "risk": "裡面有危險的寫法也不會列出來",
                          "fix": short(entry.get("reason")) or "（沒有寫原因）"})
    return notes, changed


def web_code(path: str, accept_path: str | None = None) -> dict:
    """會讓別人的程式混進網頁的寫法：程式檔看 ESLint 的結果，網頁檔自己找。"""
    name, tool = "網頁與 JavaScript 寫法", "ESLint"
    result = eslint_results(path)
    if result is None:
        return incomplete(name, tool)
    accept = load_accept(accept_path)
    if accept is None:
        return check(name, tool, INCOMPLETE, f"**讀不到清單 `{accept_path}`**，算沒通過")
    checked, found = result
    # 還沒 git add 的新檔案也要檢查，本機和 GitHub 的結果才會一樣
    listed = ("ls-files", "--cached", "--others", "--exclude-standard")
    pages, scripts = git_lines(*listed, *PAGES), git_lines(*listed, *SCRIPTS)
    if pages is None or scripts is None:
        return incomplete(name, "git")
    notes, changed = third_party(accept.get("third_party", []))
    if changed:
        files = "、".join(f"`{f}`" for f in changed)
        return check(name, tool, FAILED, f"**{files} 的內容和你同意的時候不一樣**，要重新檢查或重新同意", notes=notes)
    skipped = {n["where"].strip("`") for n in notes}
    pages, scripts = ([f for f in files if f not in skipped and Path(f).exists()] for files in (pages, scripts))
    found = [m for m in found if m["file"] not in skipped]
    rows = [(m["file"], m["line"], f"{m['rule']}：{short(m['text'])}") for m in found if m["rule"] in DANGER]
    for page in pages:
        try:
            rows += [(page, line, what) for line, what in Page(Path(page).read_text(encoding="utf-8")).found]
        except (OSError, UnicodeDecodeError):
            checked.discard(page)
            scripts.append(page)
    findings = [{"where": f"`{file}` 第 {line} 行", "what": what,
                 "risk": "別人輸入的內容可能變成程式，在其他使用者的網頁上執行",
                 "fix": "內容改用 textContent 顯示；網頁檔裡的程式搬到獨立的 .js 檔。"
                        "別人寫好的程式或誤報，由你決定要不要列進不檢查的清單"}
                for file, line, what in rows]
    # ESLint 讀不懂的檔案（ruleId 是空的）等於沒檢查；被設定略過的檔案不會出現在結果裡
    unread = {m["file"] for m in found if m["rule"] is None}
    missed = sorted({s for s in scripts if s not in checked} | unread)
    if missed:
        files = "、".join(f"`{p}`" for p in missed)
        return check(name, tool, INCOMPLETE, f"**有 {len(missed)} 個檔案沒檢查到**：{files}，算沒通過", findings, notes)
    if findings:
        return check(name, tool, FAILED, f"發現 {len(findings)} 個危險的寫法", findings, notes)
    more = f"；另外 {len(notes)} 個檔案你同意不檢查，列在下面" if notes else ""
    return check(name, tool, PASSED, f"檢查了 {len(scripts)} 個程式檔、{len(pages)} 個網頁檔，沒有發現危險的寫法{more}",
                 notes=notes)


def web_files() -> dict | None:
    """專案有網頁檔時，說清楚網頁還沒有檢查；沒有網頁檔就不列這一項。"""
    name, tool = "網頁與 JavaScript 寫法", "還沒有接上"
    files = git_lines("ls-files", *WEB_FILES)
    if files is None:
        return incomplete(name, "git")
    if not files:
        return None
    return check(name, tool, NOT_STARTED,
                 f"**尚未開始**：專案有 {len(files)} 個網頁檔，還沒有工具檢查。這一項不是通過，請 AI 接上網頁檢查")


def render(checks: list[dict]) -> str:
    out = ["### 資安檢查", "", "| 檢查 | 工具 | 結果 |", "|---|---|---|"]
    out += [f"| {MARK[c['status']]} {c['name']} | {c['tool']} | {c['summary']} |" for c in checks]
    out.append("")
    for c in checks:
        if c["findings"]:
            out += [f"#### ❌ {c['name']}：發現的問題", "", "| 在哪裡 | 發現什麼 | 可能發生什麼事 | 怎麼修 |",
                    "|---|---|---|---|"]
            out += [f"| {f['where']} | {f['what']} | {f['risk']} | {f['fix']} |" for f in c["findings"]]
            out.append("")
        if c["notes"]:
            out += [f"#### ⚠️ {c['name']}：暫時接受或需要你決定（不擋合併）", "", "| 在哪裡 | 狀況 | 影響 | 怎麼處理 |",
                    "|---|---|---|---|"]
            out += [f"| {f['where']} | {f['what']} | {f['risk']} | {f['fix']} |" for f in c["notes"]]
            out.append("")
    return "\n".join(out)


def blocking(checks: list[dict]) -> bool:
    return any(c["status"] in (FAILED, INCOMPLETE) for c in checks)


def main(argv: list[str] | None = None, today: date | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--gitleaks")
    ap.add_argument("--env", action="store_true")
    ap.add_argument("--bandit")
    ap.add_argument("--pip-audit", action="append", default=[], metavar="名稱=結果.json")
    ap.add_argument("--zizmor")
    ap.add_argument("--web", action="store_true")
    ap.add_argument("--eslint", help="有裝 JavaScript 檢查時才有：ESLint 的結果")
    ap.add_argument("--npm-audit", help="有裝 JavaScript 檢查時才有：npm audit 的結果")
    ap.add_argument("--accept", help="暫時接受清單（security-accept.toml）")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):     # Windows 導出輸出時預設不是 UTF-8，印不出 ✅、❌
        sys.stdout.reconfigure(encoding="utf-8")
    checks = []
    if args.gitleaks:
        checks.append(gitleaks(args.gitleaks))
    if args.env:
        checks.append(env_committed())
    if args.bandit:
        checks.append(bandit(args.bandit))
    if args.pip_audit:
        checks.append(pip_audit(args.pip_audit, args.accept, today))
    if args.zizmor:
        checks.append(zizmor(args.zizmor))
    if args.npm_audit:
        checks.append(npm_audit(args.npm_audit, args.accept, today))
    if args.eslint:
        checks.append(web_code(args.eslint, args.accept))
    elif args.web and (web := web_files()):
        checks.append(web)
    checks += [not_checked(name, tool) for option, name, tool in ALWAYS if not getattr(args, option)]
    Path(args.out).write_text(json.dumps({"checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(render(checks))
    return 1 if blocking(checks) else 0


if __name__ == "__main__":
    sys.exit(main())
