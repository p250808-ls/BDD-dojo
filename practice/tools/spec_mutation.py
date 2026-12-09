"""規格變異測試：故意把規格「」裡的預期值改掉，看測試會不會變紅。

用法：
    python tools/spec_mutation.py [--project 專案資料夾] [--out spec-mutation.json] [--jobs N]

做法：
1. 找出測試要跑的規格（pyproject.toml 的 testpaths 底下，用 scenarios("…feature") 接上的規格）。
2. 每個場景裡，「那麼」以後的句子（包括接著寫的「而且」「並且」「但是」）裡的預期值：
   - 「」裡的值：改掉它（數字加 1，文字前面加「✗」；固定的結論改成相反的說法）。
   - 「」外面的數字：加 1（例如「支出 120 元」改成「支出 121 元」）。
   - 「」外面固定的結論：改成相反的說法（放行 ↔ 要求確認、可以合併 ↔ 不能合併）。
   - 場景大綱的欄位（例如 <金額>、「<回覆>」）：例子表格每一列的那一格各改一次。
     這一欄在「假設」「當」裡也用到時不改（改了等於連前提一起改），列為沒辦法檢查。
   - 否定句（「」前面緊接著「沒有」「不」等字，例如「報表沒有寫「X」」）：把 X 改掉本來就還會通過，
     不改，列為沒辦法檢查。
3. 每改一個值，就只跑那一個場景一次：變紅算「抓到」，照樣通過算「沒抓到」。
   先不改任何值跑一次那個場景，本來就不會過的話，裡面的值列為沒辦法檢查（不然每個都會被誤算成抓到）。
   改了以後句子對不上任何步驟（改到的是句型固定的字），不算抓到，列為沒辦法檢查。
4. 真的沒辦法改的句子一律列進「沒辦法檢查」，不悄悄跳過；另外算出「那麼」句一共幾句、其中幾句有被檢查
   （至少改了一個值、改的值全部抓到，而且句子裡沒有改不了的值）。

跑的時候把專案複製到 spec-mutants/ 底下（跟 mutmut 的 mutants/ 一樣），不會動到原本的檔案；跑完就刪掉。
結果寫成 JSON：{"total": 改掉幾個, "killed": 抓到幾個, "survived": [沒抓到的值], "cannot": [沒辦法檢查的句子],
              "then_total": 「那麼」句幾句, "then_checked": 其中幾句有被檢查}
"""
import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

STEP = re.compile(r"^\s*(假設|當|那麼|而且|並且|但是)\s+(.*?)\s*$")
SCENARIO = re.compile(r"^\s*(場景|場景大綱|背景|劇本|劇本大綱)\s*:")
EXAMPLES = re.compile(r"^\s*例子\s*:")
# 否定：「」前面緊接著否定的字（中間最多隔 3 個字），例如「沒有寫「」「不回覆「」「回覆不是「」。
# 「沒抓到的句子有「」這種，「沒」離「」很遠、不是在否定「」裡的值，不算
NEGATIVE = re.compile(r"(沒有|沒|不|無|未|別|非)[^「」，。、；]{0,3}$")
COLUMN = re.compile(r"<([^<>]+)>")
NUMBER = re.compile(r"\d+")
# 固定的結論和它相反的說法
OPPOSITE = {"放行": "要求確認", "要求確認": "放行", "可以合併": "不能合併", "不能合併": "可以合併"}
OPPOSITE_WORDS = re.compile("|".join(sorted(OPPOSITE, key=len, reverse=True)))
SKIP = {".venv", "mutants", "spec-mutants", "e2e", "__pycache__", ".pytest_cache", "htmlcov", ".git",
        "node_modules", "test-results"}


def quotes(text: str) -> list[tuple[int, int]]:
    """最外層的「」：回傳每一段裡面文字的（開始, 結束）位置。裡面可以再有「」。"""
    spans, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "「":
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == "」" and depth:
            depth -= 1
            if depth == 0:
                spans.append((start, i))
    return spans


def mutate(value: str) -> str:
    """固定的結論改成相反的說法；數字加 1；都不是就在前面加「✗」。"""
    if value in OPPOSITE:
        return OPPOSITE[value]
    m = NUMBER.search(value)
    if m:
        return value[:m.start()] + str(int(m[0]) + 1) + value[m.end():]
    return "✗" + value


def cells(row: str) -> list[tuple[int, int]]:
    """表格一列裡每一格文字的（開始, 結束）位置；「\\|」是格子裡的 |，不是分隔線。"""
    bars = [i for i, ch in enumerate(row) if ch == "|" and (i == 0 or row[i - 1] != "\\")]
    spans = []
    for a, b in zip(bars, bars[1:], strict=False):
        text = row[a + 1:b]
        lead = len(text) - len(text.lstrip())
        spans.append((a + 1 + lead, a + 1 + len(text.rstrip())))
    return spans


def blocks(lines: list[str]) -> tuple[list[str], list[tuple[int, int]]]:
    """（場景前面的共同部分，每個場景的（開始行, 結束行））；背景算共同部分。"""
    starts = [i for i, line in enumerate(lines) if SCENARIO.match(line) and not line.strip().startswith("背景")]
    if not starts:
        return lines, []
    return lines[:starts[0]], list(zip(starts, starts[1:] + [len(lines)], strict=True))


def _outside(line: str, start: int, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """句子裡「」外面的各段（開始, 結束）位置。"""
    parts, last = [], start
    for a, b in spans:
        parts.append((last, a - 1))
        last = b + 1
    return parts + [(last, len(line))]


def candidates(path: str, lines: list[str], start: int, end: int) -> tuple[list[dict], list[dict], list[dict]]:
    """一個場景裡（要改的值，沒辦法檢查的句子，所有的「那麼」句）。"""
    todo, cannot, sentences = [], [], []
    phase, in_examples, header = None, False, None
    setup_columns: set[str] = set()
    then_columns: dict[str, list[dict]] = {}
    rows: list[int] = []
    outline = "大綱" in lines[start]     # 只有場景大綱的 <…> 是例子表格的欄位；一般場景裡只是文字

    def add(where: dict, r: int, a: int, b: int, keys: list) -> None:
        value = lines[r][a:b]
        todo.append({**where, "edit": (r, a, b), "value": value, "new": mutate(value), "keys": keys})

    for i in range(start, end):
        line = lines[i]
        if EXAMPLES.match(line):
            in_examples, header = True, None
            continue
        if in_examples and line.strip().startswith("|"):
            if header is None:
                header = [line[a:b] for a, b in cells(line)]
            else:
                rows.append(i)
            continue
        m = STEP.match(line)
        if not m:
            continue
        if m[1] in ("假設", "當"):
            phase = "setup"
        elif m[1] == "那麼":
            phase = "then"
        if phase != "then":
            setup_columns |= set(COLUMN.findall(line)) if outline else set()
            continue
        where = {"file": path, "line": i + 1, "text": f"{m[1]} {m[2]}"}
        key = [(path, i + 1)]
        sentences.append(where)
        spans = quotes(line)
        negative = [(a, b) for a, b in spans if NEGATIVE.search(line[:a - 1])]
        if negative:
            cannot.append({**where, "reason": "否定句：把預期值改掉本來就還會通過"})
        for a, b in spans:
            if (a, b) in negative:
                continue
            names = COLUMN.findall(line[a:b]) if outline else []
            if names:
                then_columns.setdefault(names[0], []).append(where)
            else:
                add(where, i, a, b, key)
        for a, b in _outside(line, m.start(2), spans):
            segment = line[a:b]
            placeholders = [(p.start(), p.end()) for p in COLUMN.finditer(segment)] if outline else []
            for p in COLUMN.finditer(segment) if outline else []:
                then_columns.setdefault(p[1], []).append(where)
            for hit in [*NUMBER.finditer(segment), *OPPOSITE_WORDS.finditer(segment)]:
                if not any(s <= hit.start() < e for s, e in placeholders):
                    add(where, i, a + hit.start(), a + hit.end(), key)
    for name, wheres in then_columns.items():
        if name in setup_columns:
            cannot += [{**w, "reason": f"例子表格的「{name}」在「假設」或「當」裡也用到"} for w in wheres]
        elif header is None or name not in header:
            cannot += [{**w, "reason": f"例子表格裡找不到「{name}」這一欄"} for w in wheres]
        else:
            col = header.index(name)
            for r in rows:
                add(wheres[0], r, *cells(lines[r])[col], [(w["file"], w["line"]) for w in wheres])
    return todo, cannot, sentences


def bound_features(project: Path) -> dict[Path, Path]:
    """{規格檔: 接上它的測試檔}，只看 testpaths 底下的測試檔。"""
    paths = ["tests"]
    config = project / "pyproject.toml"
    if config.is_file():
        options = tomllib.loads(config.read_text(encoding="utf-8")).get("tool", {}).get("pytest", {})
        paths = options.get("ini_options", {}).get("testpaths", paths)
    found = {}
    for folder in paths:
        for test in sorted((project / folder).rglob("test_*.py")):
            for rel in re.findall(r"scenarios\(\s*[\"']([^\"']+\.feature)[\"']", test.read_text(encoding="utf-8")):
                feature = (test.parent / rel).resolve()
                if feature.is_file():     # 測試程式裡當範本用的字串（不是真的規格檔）不算
                    found[feature] = test
    return found


def run_one(copy: Path, feature: Path, test: Path, text: str) -> str:
    """在複本裡把規格換成 text，跑接上它的測試檔。
    回傳 "passed"（通過）、"failed"（變紅）或 "no_step"（改了以後句子對不上任何步驟：
    「」裡是句型固定的字，不是預期值，這種變紅不算抓到）。"""
    target = copy / feature
    original = target.read_text(encoding="utf-8")
    target.write_text(text, encoding="utf-8")
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(test)],
                              cwd=copy, capture_output=True, text=True, timeout=300)
        if done.returncode == 0:
            return "passed"
        return "no_step" if "StepDefinitionNotFoundError" in done.stdout else "failed"
    except subprocess.TimeoutExpired:
        return "failed"
    finally:
        target.write_text(original, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--out", default="spec-mutation.json")
    ap.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    args = ap.parse_args(argv)
    project = Path(args.project).resolve()

    # 先整理出要跑的工作：每個場景單獨成一份規格（共同部分＋這個場景），先不改跑一次，再每個值改一次
    jobs, cannot, sentences = [], [], []
    for feature, test in bound_features(project).items():
        rel = feature.relative_to(project)
        lines = feature.read_text(encoding="utf-8").splitlines()
        common, scenes = blocks(lines)
        for start, end in scenes:
            todo, skipped, said = candidates(rel.as_posix(), lines, start, end)
            cannot += skipped
            sentences += said
            if todo:
                jobs.append({"feature": rel, "test": test.relative_to(project), "common": common,
                             "lines": lines, "start": start, "end": end, "todo": todo})

    def source(job: dict, item: dict | None) -> str:
        lines = list(job["lines"])
        if item:
            r, a, b = item["edit"]
            lines[r] = lines[r][:a] + item["new"] + lines[r][b:]
        return "\n".join(job["common"] + lines[job["start"]:job["end"]]) + "\n"

    work = project / "spec-mutants"
    shutil.rmtree(work, ignore_errors=True)
    copies: queue.Queue = queue.Queue()
    jobs_n = max(1, args.jobs)
    for n in range(jobs_n):
        dest = work / f"w{n}"
        shutil.copytree(project, dest, ignore=lambda _d, names: [x for x in names if x in SKIP])
        copies.put(dest)

    def task(job: dict, edit) -> str:
        copy = copies.get()
        try:
            return run_one(copy, job["feature"], job["test"], source(job, edit))
        finally:
            copies.put(copy)

    try:
        with ThreadPoolExecutor(max_workers=jobs_n) as pool:
            baseline = list(pool.map(lambda job: task(job, None), jobs))
            runnable = []
            for job, ok in zip(jobs, baseline, strict=True):
                if ok == "passed":
                    runnable += [(job, item) for item in job["todo"]]
                else:
                    cannot += [{k: item[k] for k in ("file", "line", "text")}
                               | {"reason": "單獨跑這個場景本來就不會過，沒辦法比較"} for item in job["todo"]]
            results = list(pool.map(lambda pair: task(pair[0], pair[1]), runnable))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    survived, killed, total = [], 0, 0
    outcome: dict[tuple, set] = {}
    for (_job, item), status in zip(runnable, results, strict=True):
        for key in item["keys"]:
            outcome.setdefault(key, set()).add(status)
        if status == "no_step":
            cannot.append({k: item[k] for k in ("file", "line", "text")}
                          | {"reason": f"「{item['value']}」是句型裡固定的字，不是預期值"})
            continue
        total += 1
        if status == "passed":
            survived.append({k: item[k] for k in ("file", "line", "text", "value")} | {"changed_to": item["new"]})
        else:
            killed += 1
    # 一句都沒改到、也還沒列出原因的「那麼」句：不悄悄跳過
    listed = {(c["file"], c["line"]) for c in cannot}
    tried = {key for item in (it for job in jobs for it in job["todo"]) for key in item["keys"]}
    cannot += [{**s, "reason": "句子裡沒有可以改的值"} for s in sentences
               if (s["file"], s["line"]) not in listed | tried]
    # 有被檢查：至少改了一個值，改的全部抓到，而且句子裡沒有改不了的值（句型固定的字不是預期值，不算）
    gaps = {(c["file"], c["line"]) for c in cannot if "句型裡固定的字" not in c["reason"]}
    checked = [s for s in sentences if {"failed"} <= outcome.get((s["file"], s["line"]), set())
               and "passed" not in outcome[(s["file"], s["line"])] and (s["file"], s["line"]) not in gaps]
    unique_cannot = list({(c["file"], c["line"], c["reason"]): c for c in cannot}.values())
    result = {"total": total, "killed": killed, "survived": survived, "cannot": unique_cannot,
              "then_total": len(sentences), "then_checked": len(checked)}
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"規格預期值：改掉 {total} 個，抓到 {killed} 個；「那麼」句共 {len(sentences)} 句，"
          f"其中 {len(checked)} 句有被檢查；沒辦法用這招檢查：{len(unique_cannot)} 項")
    return 0


if __name__ == "__main__":
    sys.exit(main())
