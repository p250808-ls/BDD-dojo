"""把測試結果翻成不會寫程式的人看得懂的中文報表（Markdown）。

用法：
    python tools/report.py 測試結果.json --junit 測試結果.xml [--mutation 變異統計.json]
                           [--coverage 數字] [--changed-specs 檔名 ...] [--title 標題]

- 測試結果.json：pytest --cucumberjson 產生的檔案（每一句規格的結果）
- 測試結果.xml：pytest --junitxml 產生的檔案（每個場景最後算不算通過；規格裡有句子
  還沒有對應程式時，只有這裡看得到）
- 變異統計.json：mutmut export-cicd-stats 產生的 mutants/mutmut-cicd-stats.json
- --changed-specs：這次修改動到的 .feature 檔（由 CI 用 git diff 找出來）

結果印在畫面上；在 GitHub Actions 裡會另外寫進該次執行的摘要頁。
"""
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def explain(error: str) -> str:
    """把 Python 的錯誤訊息換成白話。"""
    if "StepDefinitionNotFoundError" in error:
        return "這句規格還沒有對應的程式：請 AI 補上步驟（不可以改規格）"
    if "NotImplementedError" in error:
        return "功能還沒寫：請 AI 寫程式讓它通過"
    lines = [ln[2:].strip() for ln in error.splitlines() if ln.startswith("E ")]
    detail = lines[0] if lines else error.strip().splitlines()[-1] if error.strip() else ""
    detail = re.sub(r"^(AssertionError|assert)\s*:?\s*", "", detail)
    return f"結果和規格不一樣：{detail}"[:300] if detail else "結果和規格不一樣"


def junit_skipped(path: str | None) -> list[str]:
    """被跳過的測試名稱（去掉開頭的 test_）。跳過的場景不會出現在 cucumber 結果裡，只有這裡看得到。"""
    if not path:
        return []
    return [re.sub(r"^test_", "", case.get("name", ""))
            for case in ET.parse(path).getroot().iter("testcase") if case.find("skipped") is not None]


def junit_failures(path: str | None) -> dict[str, str]:
    """{測試名稱: 錯誤訊息}，只列沒通過的。"""
    if not path:
        return {}
    failures = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        for tag in ("failure", "error"):
            node = case.find(tag)
            if node is not None:
                failures[case.get("name", "")] = (node.get("message") or "") + "\n" + (node.text or "")
    return failures


def describe_other(name: str, error: str) -> str:
    """不屬於任何規格場景的錯誤：載入失敗的測試檔、單元測試……換成看得懂的一行。"""
    if "collection failure" in error:
        return f"`{name.replace('.', '/')}.py`：測試檔載入失敗，裡面的測試一個都沒有跑"
    return f"{re.sub(r'^test_', '', name)}：{explain(error)}"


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
    changed_specs: list[str],
    title: str,
    skipped: list[str] | None = None,
    mutation_missing: bool = False,
) -> tuple[str, bool]:
    skipped = skipped or []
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
            name = el["name"] + (f"（{example[1]}）" if example else "")
            if status == "passed":
                rows_ok.append(name)
            else:
                rows_bad.append((name, step, why))
        passed_total += len(rows_ok)
        failed_total += len(rows_bad)
        mark = "✅" if not rows_bad else "❌"
        part = [f"### {mark} 功能：{feature['name']}（{len(rows_ok)} / {len(rows_ok) + len(rows_bad)} 通過）",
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
    elif mutation is not None:
        ok = survived == 0 and no_tests == 0
        guards_ok &= ok
        guard_lines.append(
            f"| {'✅' if ok else '❌'} 變異測試 | 故意把程式改壞 {total} 次，測試抓到 {killed} 次"
            + ("" if ok else f"，**有 {survived + no_tests} 次沒抓到**：代表規格或測試有漏洞，"
                             "請 AI 列出是哪裡、建議補哪個場景")
            + " |")
    if coverage is not None:
        ok = coverage >= 100
        guards_ok &= ok
        guard_lines.append(f"| {'✅' if ok else '❌'} 覆蓋率 | 有 {coverage:g}% 的程式被測試跑到"
                           + ("" if ok else "：沒跑到的程式碼沒人把關") + " |")

    nothing_ran = passed_total + failed_total == 0
    all_ok = failed_total == 0 and guards_ok and not skipped and not nothing_ran and not others
    if all_ok:
        verdict = "✅ **全部通過，可以合併、可以上線。**"
    else:
        verdict = "❌ **有問題，不能合併，也不會上線。** 把下面的內容貼給 AI，請它修正。"
    out += [f"## {title}", "", verdict, "",
            f"你寫的場景：{passed_total} 個通過、{failed_total} 個沒通過。", ""]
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
        out += [f"- {n}" for n in skipped]
        out.append("")

    if changed_specs:
        out += ["### ⚠️ 這次修改動到了規格", "",
                "規格只能由你決定。請打開下面的檔案看「Files changed」，確認每一處改動都是你同意的：", ""]
        out += [f"- `{p}`" for p in changed_specs]
        out.append("")

    out += sections
    if guard_lines:
        out += ["### 防止「改 A 壞 B」的自動檢查", "", "| 檢查 | 結果 |", "|---|---|", *guard_lines, ""]
    return "\n".join(out), all_ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--junit")
    ap.add_argument("--mutation")
    ap.add_argument("--coverage", type=float)
    ap.add_argument("--changed-specs", nargs="*", default=[])
    ap.add_argument("--title", default="測試報表")
    args = ap.parse_args(argv)

    results = json.loads(Path(args.results).read_text(encoding="utf-8"))
    # 有指定變異統計、檔案卻不在：代表變異測試中途出錯，要算沒通過，不可以當成「沒做這項檢查」。
    mutation_missing = bool(args.mutation) and not Path(args.mutation).is_file()
    mutation = None
    if args.mutation and not mutation_missing:
        mutation = json.loads(Path(args.mutation).read_text(encoding="utf-8"))
    failures = junit_failures(args.junit)
    text, ok = build(results, failures, mutation, args.coverage, [p for p in args.changed_specs if p], args.title,
                     skipped=junit_skipped(args.junit), mutation_missing=mutation_missing)

    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
