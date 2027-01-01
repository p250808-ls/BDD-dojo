"""把 specs/中文報表.feature 接到 tools/report.py 上（步驟定義）。

這個檔案由 AI 維護。測試時在暫存資料夾做出假的測試結果檔，再照 CI 的用法執行報表程式；
引號「」裡的字會原封不動傳進來，所以預期結果寫在規格裡，不是寫在這裡。
"""
import importlib.util
import json
import re
import shlex
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/中文報表.feature")

_spec = importlib.util.spec_from_file_location("report", Path(__file__).parent.parent / "tools" / "report.py")
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)


@pytest.fixture
def run():
    return {"passed": [], "skipped": [], "unit_failed": [], "collect_errors": [], "mutation": None,
            "mutation_missing": False, "fail_under": None, "covered": None, "changed": [],
            "base": {}, "head": {}, "spec": None, "spec_missing": False,
            "security": None, "security_missing": False, "errors": {}, "failed": []}


@given(parsers.re(r"跑了 (?P<n>\d+) 個場景，全部通過"))
def _passed(run, n):
    run["passed"] = [f"場景{i + 1}" for i in range(int(n))]


@given(parsers.re(r"跑了 (?P<n>\d+) 個場景，全部通過，規格路徑寫成「(?P<uri>.+)」"))
def _passed_at(run, n, uri):
    """測試報表裡規格的路徑照規格寫（例如 Windows 的反斜線 specs\\示範.feature）。"""
    run["passed"] = [f"場景{i + 1}" for i in range(int(n))]
    run["uri"] = uri


@given("一個場景都沒有跑到")
def _nothing(run):
    run["passed"] = []


@given(parsers.re(r"「(?P<name>.+)」這個場景被跳過"))
def _skipped(run, name):
    run["skipped"].append(name)


@given(parsers.re(r"專案設定的覆蓋率門檻是 (?P<n>[\d.]+)%"))
def _fail_under(run, n):
    run["fail_under"] = n


@given(parsers.re(r"這次實際量到的覆蓋率是 (?P<n>[\d.]+)%"))
def _covered(run, n):
    run["covered"] = float(n)


@given(parsers.re(r"這次修改動到了「(?P<path>[^」]+)」"))
def _changed(run, path):
    run["changed"].append(path)


@given(parsers.re(r"這次修改動到了「(?P<a>[^」]+)」和「(?P<b>[^」]+)」"))
def _changed_two(run, a, b):
    run["changed"] += [a, b]


@given("變異測試的統計檔是空的")
def _mutation_empty(run):
    run["mutation"] = {}


# ---- 步驟檔：用句型產生假的步驟檔（『回覆「…」』的「…」是會換的部分）----
def _code(sentences, *, check="assert {v} in out", helper=None, helper_body="return text.strip()",
          comment=False, blank=False, docstring=False, names="_step"):
    lines = ['"""步驟。"""', "from pytest_bdd import parsers, then", ""]
    if helper:
        lines += ["", f"def {helper}(text):", f"    {helper_body}", ""]
    for i, sentence in enumerate(sentences):
        pattern = sentence.replace("…", "(?P<v0>.+)", 1)
        value = f"{helper}(v0)" if helper else "v0"
        lines += ["", f'@then(parsers.re(r"{pattern}"))', f"def {names}{i}(out, v0):"]
        if docstring:
            lines.append('    """檢查輸出。"""')
        if comment:
            lines.append("    # 看輸出裡有沒有這段字")
        lines.append("    " + check.format(v=value))
        if blank:
            lines += ["", ""]
    return "\n".join(lines) + "\n"


@given(parsers.re(r"步驟檔「(?P<path>[^」]+)」原本有『(?P<s>.+)』這一句的檢查"))
def _step_file(run, path, s):
    run["step_file"], run["sentences"] = path, [s]
    run["base"][path] = run["head"][path] = _code([s])


@given(parsers.re(r"這次修改在「(?P<path>[^」]+)」新增了『(?P<s>.+)』這一句的檢查"))
def _add_step(run, path, s):
    run["head"][path] = _code(run["sentences"] + [s])


@given(parsers.re(r"這次修改新增了步驟檔「(?P<path>[^」]+)」，裡面有『(?P<s>.+)』這一句的檢查"))
def _new_step_file(run, path, s):
    run["head"][path] = _code([s])


@given(parsers.re(r"規格「(?P<path>[^」]+)」裡有一句「(?P<line>.+)」"))
def _spec_line(run, path, line):
    run["base"][path] = run["head"][path] = f"# language: zh-TW\n功能: 示範\n\n  場景: 示範\n    {line}\n"


@given(parsers.re(r"這次修改改了『(?P<s>.+)』的檢查方式"))
def _change_check(run, s):
    run["head"][run["step_file"]] = _code([s], check="assert out")


@given(parsers.re(r"這次修改刪掉了『(?P<s>.+)』的檢查"))
def _delete_step(run, s):
    run["head"][run["step_file"]] = _code([x for x in run["sentences"] if x != s])


@given(parsers.re(r"這次修改把『(?P<a>.+)』的句型改成『(?P<b>.+)』"))
def _change_pattern(run, a, b):
    run["head"][run["step_file"]] = _code([b if x == a else x for x in run["sentences"]])


@given("這次修改刪掉了整個步驟檔")
def _delete_step_file(run):
    run["head"][run["step_file"]] = None


@given(parsers.re(r"步驟檔「(?P<path>[^」]+)」裡，『(?P<a>.+)』和『(?P<b>.+)』都透過共用的「(?P<h>.+)」執行"))
def _shared_helper(run, path, a, b, h):
    run["step_file"], run["sentences"], run["helper"] = path, [a, b], h
    run["base"][path] = run["head"][path] = _code([a, b], helper=h)


@given(parsers.re(r"這次修改只改了共用的「(?P<h>.+)」"))
def _change_helper(run, h):
    run["head"][run["step_file"]] = _code(run["sentences"], helper=h, helper_body="return text")


@given(parsers.re(r"這次修改只改了(?P<what>註解|空白和換行|說明文字（docstring）|函式的名稱)"))
def _cosmetic(run, what):
    option = {"註解": "comment", "空白和換行": "blank", "說明文字（docstring）": "docstring"}.get(what)
    kwargs = {option: True} if option else {"names": "_check_"}
    run["head"][run["step_file"]] = _code(run["sentences"], **kwargs)


@given(parsers.re(r"單元測試「(?P<name>.+)」沒通過"))
def _unit_failed(run, name):
    run["unit_failed"].append(name)


@given(parsers.re(r"(?P<what>場景|單元測試)「(?P<name>[^」]+)」沒通過，錯誤是「(?P<error>.+)」"))
def _failed_with(run, what, name, error):
    run["failed" if what == "場景" else "unit_failed"].append(name)
    run["errors"][name] = error


@given(parsers.re(r"測試檔「(?P<path>.+)」載入失敗"))
def _collect_error(run, path):
    run["collect_errors"].append(path)


@given(parsers.re(r"變異測試把程式改壞 (?P<total>\d+) 次，抓到 (?P<killed>\d+) 次"))
def _mutation(run, total, killed):
    total, killed = int(total), int(killed)
    run["mutation"] = {"killed": killed, "survived": total - killed, "no_tests": 0, "total": total}


@given(parsers.re(r"變異測試要把程式改壞 (?P<total>\d+) 次，但只檢查了 (?P<done>\d+) 次就停了"))
def _mutation_stopped(run, total, done):
    """mutmut 中途出錯時，統計檔還是會產生，只是大部分的改壞都沒有結果。"""
    run["mutation"] = {"killed": int(done), "survived": 0, "no_tests": 0, "total": int(total)}


@given(parsers.re(r"規格變異測試改掉 (?P<n>\d+) 個預期值，抓到 (?P<m>\d+) 個(，沒抓到的是「(?P<line>.+)」)?"))
def _spec_mutation(run, n, m, line):
    survived = [{"file": "specs/示範.feature", "line": 5, "text": line, "value": "✗"}] if line else []
    run["spec"] = {"total": int(n), "killed": int(m), "survived": survived, "cannot": [],
                   "features": ["specs/示範.feature"]}


@given(parsers.re(r"規格變異測試的「那麼」句共 (?P<n>\d+) 句，其中 (?P<m>\d+) 句有被檢查"))
def _spec_then(run, n, m):
    run["spec"] |= {"then_total": int(n), "then_checked": int(m)}


@given(parsers.re(r"規格變異測試有 (?P<n>\d+) 句「那麼」句沒被檢查"))
def _spec_unchecked(run, n):
    run["spec"]["unchecked"] = [{"file": "specs/示範.feature", "line": 10 + i, "text": f"那麼 報表沒有寫「X{i}」",
                                 "reason": "否定句"} for i in range(int(n))]


@given(parsers.re(r"規格變異測試有 (?P<n>\d+) 處句型固定的字"))
def _spec_fixed(run, n):
    run["spec"]["fixed"] = [{"file": "specs/示範.feature", "line": 30 + i, "text": f"那麼 第 {i} 章都對",
                             "value": str(i)} for i in range(int(n))]


@given(parsers.re(r"規格變異測試有 (?P<n>\d+) 個值跑了 (?P<seconds>\d+) 秒還沒跑完，是「(?P<line>.+)」"))
def _spec_timeouts(run, n, seconds, line):
    run["spec"]["timeouts"] = [{"file": "specs/示範.feature", "line": 50 + i, "text": line,
                                "changed": "「已記錄」改成「✗已記錄」", "seconds": int(seconds)} for i in range(int(n))]


@given("規格變異測試的結果是專案裡還沒有任何規格檔")
def _spec_no_specs(run):
    run["spec"] = {"total": 0, "killed": 0, "survived": [], "no_specs": True}


@given(parsers.re(r"規格變異測試看過的規格只有「(?P<path>.+)」"))
def _spec_seen(run, path):
    run["spec"]["features"] = [path]


@given("規格變異測試中途出錯，沒有產生結果")
def _spec_missing(run):
    run["spec_missing"] = True


@given("變異測試中途出錯，沒有產生統計")
def _mutation_missing(run):
    run["mutation_missing"] = True


@given(parsers.re(r"資安檢查的「(?P<name>.+)」這一項是「(?P<status>通過|沒通過|沒跑完|尚未開始)」"))
def _security(run, name, status):
    codes = {"通過": "passed", "沒通過": "failed", "沒跑完": "incomplete", "尚未開始": "not_started"}
    run["security"] = {"checks": [{"name": name, "tool": "示範工具", "status": codes[status], "summary": "示範",
                                   "findings": [], "notes": []}]}


@given("資安檢查中途出錯，沒有產生結果")
def _security_missing(run):
    run["security_missing"] = True


@given(parsers.re(r"另外執行了 (?P<total>\d+) 個「(?P<kind>畫面|資料庫)」的場景，有 (?P<bad>\d+) 個沒通過"))
def _other_scenes(run, total, kind, bad):
    """選配的檢查交出來的結果：除了場景，其他都沒有問題。"""
    run["other"] = ("--web" if kind == "畫面" else "--db", {
        "pages": ["/"], "version": "16.0", "tables": 1, "separated": 0, "features": 1, "scenarios": int(total),
        "problems": [], "notes": [],
        "scenario_problems": [{"where": f"場景{i}", "text": "沒通過"} for i in range(int(bad))]})


@given(parsers.re(r"要比對的版本是「(?P<base>.+)」"))
def _compare_to(run, base):
    run["compare"] = base


def _repo_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


def _ci_step(name: str) -> tuple[dict, str]:
    """從 .github/workflows/ci.yml 取出某一步的 env 和 run（照原樣，不重寫）。"""
    lines = (_repo_root() / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    indent = len(lines[start]) - len(lines[start].lstrip()) + 2
    env, script, mode = {}, [], None
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        if line.strip().startswith("- name:") and len(line) - len(line.lstrip()) == indent - 2:
            break
        key = line.strip()
        if len(line) - len(line.lstrip()) == indent and key.endswith(":") or key.startswith(("run: |", "run: >")):
            mode = key.split(":")[0]
            continue
        if mode == "env" and ":" in key:
            k, v = key.split(":", 1)
            env[k.strip()] = v.strip()
        elif mode == "run":
            script.append(line[indent + 2:])
    return env, "\n".join(script) + "\n"


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                   capture_output=True)


def _write(repo: Path, files: dict):
    for path, text in files.items():
        target = repo / path
        if text is None:
            target.unlink(missing_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _ci_report_command() -> str:
    """CI「中文報表」那一步的指令（run: > 底下的幾行接成一行，照原樣）。"""
    _, script = _ci_step("中文報表")
    return " ".join(line.strip() for line in script.splitlines() if line.strip())


def _ci_args(run, tmp_path, monkeypatch) -> list[str]:
    """在暫存的 git 資料夾裡，照 CI 設定原樣取得 CI 實際交給報表的參數（ubuntu 那一份），報表在這個測試裡直接呼叫。
    ${{ … }} 換成 GitHub 在 PR 時會填的值：比對的版本是 base，系統是 Linux，靜態檢查和全部規格都通過。"""
    repo = tmp_path / "repo"
    (repo / "practice").mkdir(parents=True)
    _git(repo, "init", "-q")
    _write(repo, {"README.md": "示範\n", **run["base"]})
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    _write(repo, {**run["head"], **{p: "改過\n" for p in run["changed"]}})
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "head")
    filled = {
        "github.event.pull_request.base.sha || github.event.before": base,
        "runner.os == 'Linux' && '--mutation mutants/mutmut-cicd-stats.json' || ''":
            "--mutation mutants/mutmut-cicd-stats.json",
        "steps.lint.outcome": "success",
        "steps.tests.outcome": "success",
    }
    command = _ci_report_command()
    unknown = [e for e in re.findall(r"\$\{\{ (.*?) \}\}", command) if e not in filled]
    assert not unknown, f"CI 的報表指令裡有測試不認得的 ${{{{ }}}}：{unknown}"
    command = re.sub(r"\$\{\{ (.*?) \}\}", lambda m: filled[m[1]], command)
    prefix = ["uv", "run", "--no-project", "python", "tools/report.py"]
    words = shlex.split(command)
    assert words[:len(prefix)] == prefix, f"CI 設定裡找不到呼叫報表的那一行：{command}"
    for name in ("report.json", "report.xml", "coverage.json", "pyproject.toml", "spec-mutation.json"):
        if (tmp_path / name).is_file():
            (repo / "practice" / name).write_bytes((tmp_path / name).read_bytes())
    if (tmp_path / "mutmut-cicd-stats.json").is_file():
        (repo / "practice" / "mutants").mkdir()
        (repo / "practice" / "mutants" / "mutmut-cicd-stats.json").write_bytes(
            (tmp_path / "mutmut-cicd-stats.json").read_bytes())
    monkeypatch.chdir(repo / "practice")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    return words[len(prefix):]


@when("產生中文報表")
def _make_report(run, tmp_path, capsys, monkeypatch):
    """照 CI 的用法：cucumber 結果＋junit 結果＋變異統計的路徑（檔案不一定存在）。"""
    cucumber = [{
        "name": "示範功能", "uri": run.get("uri", "specs/示範.feature"),
        "elements": [{"id": f"test_{n}", "name": n,
                      "steps": [{"keyword": "當", "name": "做一件事", "result": {"status": "passed"}}]}
                     for n in run["passed"]]
                    + [{"id": f"test_{n}", "name": n,
                        "steps": [{"keyword": "當", "name": "做一件事",
                                   "result": {"status": "failed", "error_message": f"E   {run['errors'][n]}"}}]}
                       for n in run["failed"]],
    }]
    cases = [f"<testcase classname={quoteattr('tests.示範')} name={quoteattr('test_' + n)} />" for n in run["passed"]]
    cases += [f"<testcase classname={quoteattr('tests.示範')} name={quoteattr('test_' + n)}>"
              f"<skipped message={quoteattr('跳過')} /></testcase>" for n in run["skipped"]]
    cases += [f"<testcase classname={quoteattr('tests.test_單元')} name={quoteattr('test_' + n)}>"
              f"<failure message={quoteattr(error)}>{escape('E   ' + error)}</failure></testcase>"
              for n in run["unit_failed"] + run["failed"] for error in [run["errors"].get(n, "assert 1 == 2")]]
    # pytest 載入測試檔失敗時，junit 裡是一個 classname 空白、name 是模組名稱（tests.test_x）的 error
    cases += [f"<testcase classname={quoteattr('')} name={quoteattr(p.removesuffix('.py').replace('/', '.'))}>"
              f"<error message={quoteattr('collection failure')}>SyntaxError: invalid syntax</error></testcase>"
              for p in run["collect_errors"]]
    (tmp_path / "report.json").write_text(json.dumps(cucumber, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "report.xml").write_text(f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>",
                                         encoding="utf-8")
    stats = tmp_path / "mutmut-cicd-stats.json"
    if run["mutation"] is not None and not run["mutation_missing"]:
        stats.write_text(json.dumps(run["mutation"]), encoding="utf-8")
    args = [str(tmp_path / "report.json"), "--junit", str(tmp_path / "report.xml"), "--mutation", str(stats)]
    if run["spec"] is not None or run["spec_missing"]:
        spec = tmp_path / "spec-mutation.json"
        if run["spec"] is not None:
            spec.write_text(json.dumps(run["spec"], ensure_ascii=False), encoding="utf-8")
        args += ["--spec-mutation", str(spec)]
    if run["security"] is not None or run["security_missing"]:
        security = tmp_path / "security.json"
        if run["security"] is not None:
            security.write_text(json.dumps(run["security"], ensure_ascii=False), encoding="utf-8")
        args += ["--security", str(security)]
    if run["covered"] is None:
        args += ["--coverage", "100"]
    else:   # 照 CI 的用法：pytest 產生的 coverage.json，門檻寫在 pyproject.toml
        (tmp_path / "coverage.json").write_text(json.dumps({"totals": {"percent_covered": run["covered"]}}),
                                                encoding="utf-8")
        (tmp_path / "pyproject.toml").write_text(f"[tool.coverage.report]\nfail_under = {run['fail_under']}\n",
                                                 encoding="utf-8")
        args += ["--coverage-json", str(tmp_path / "coverage.json"), "--pyproject", str(tmp_path / "pyproject.toml")]
    if run["changed"] or run["head"]:
        # 這次有改到檔案：在暫存的 git 資料夾裡照 CI 設定原樣找出改到的檔案、組出參數，再交給報表
        if run["covered"] is None:
            (tmp_path / "coverage.json").write_text(json.dumps({"totals": {"percent_covered": 100}}),
                                                    encoding="utf-8")
        if run["spec"] is None and not run["spec_missing"]:
            # 場景沒提到規格變異測試：照 CI 的實際情況，結果檔在、而且全部抓到
            done = {"total": 1, "killed": 1, "survived": [], "features": ["specs/示範.feature"]}
            (tmp_path / "spec-mutation.json").write_text(json.dumps(done), encoding="utf-8")
        args = _ci_args(run, tmp_path, monkeypatch)
    if "other" in run:
        option, data = run["other"]
        (tmp_path / "other.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        args += [option, str(tmp_path / "other.json")]
    args += ["--changed-since", run["compare"]] if "compare" in run else []
    run["code"] = report.main(args)
    run["text"] = capsys.readouterr().out


@then(parsers.re(r"報表寫「(?P<text>.+)」"))
def _report_says(run, text):
    assert text in run["text"], run["text"]


@then(parsers.re(r"結論是「(?P<verdict>.+)」"))
def _verdict(run, verdict):
    """看報表最上面的結論；可以合併時結束碼是 0，不能合併時不是 0（CI 才會擋下）。"""
    first = next(line for line in run["text"].splitlines() if line.startswith(("✅", "❌")))
    assert verdict in first, run["text"]
    assert (run["code"] == 0) == (verdict == "可以合併"), run["code"]


@then(parsers.re(r"報表沒有寫「(?P<text>.+)」"))
def _report_not(run, text):
    assert text not in run["text"], run["text"]


@then(parsers.re(r"報表在「(?P<title>.+)」底下列出「(?P<item>.+)」"))
def _listed_under(run, title, item):
    lines = run["text"].splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("#") and title in line), None)
    assert start is not None, run["text"]
    section = []
    for line in lines[start + 1:]:
        if line.startswith("#"):
            break
        section.append(line)
    assert any(item in line for line in section), run["text"]


def _section(run, title):
    lines = run["text"].splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("#") and title in line), None)
    assert start is not None, run["text"]
    section = []
    for line in lines[start + 1:]:
        if line.startswith("#"):
            break
        section.append(line)
    run["section"] = section
    return section


@then(parsers.re(r"報表在「(?P<title>.+)」底下列出『(?P<item>.+)』"))
def _listed_pattern(run, title, item):
    assert any(f"『{item}』" in line for line in _section(run, title)), run["text"]


@then(parsers.re(r"報表在「(?P<title>.+)」底下寫「(?P<item>.+)」"))
def _section_says(run, title, item):
    assert any(item in line for line in _section(run, title)), run["text"]


@then(parsers.re(r"同一段列出『(?P<item>.+)』"))
def _same_section_pattern(run, item):
    assert any(f"『{item}』" in line for line in run["section"]), run["text"]


@then(parsers.re(r"同一段列出受影響的規格「(?P<path>[^」]+)」的「(?P<line>.+)」"))
def _same_section_spec(run, path, line):
    assert any(path in row and line in row for row in run["section"]), run["text"]
