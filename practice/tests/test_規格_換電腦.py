"""把 specs/換電腦.feature 接到起手包的 check_leaving.py 上（步驟定義）。

這個檔案由 AI 維護。專案和「GitHub」都放在暫存資料夾：用 git 的 insteadOf 設定，把 GitHub 的網址
換成暫存資料夾裡的 repo，所以不會連到真的 GitHub，也不看這台電腦自己的 git 設定。
"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/換電腦.feature")


def _repo_root() -> Path:
    """往上找到 repo 的根目錄（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


CHECK = _repo_root() / "starter" / "global" / "skills" / "change-computer" / "check_leaving.py"
URL = "https://github.com/demo/"


@pytest.fixture
def pc(tmp_path):
    """一台假電腦：projects/ 放專案，github/ 假裝是 GitHub。"""
    config = tmp_path / "gitconfig"
    github = tmp_path / "github"
    config.write_text("[user]\n\tname = demo\n\temail = demo@example.com\n[init]\n\tdefaultBranch = main\n"
                      "[core]\n\tautocrlf = false\n"
                      f'[url "{github.as_posix()}/"]\n\tinsteadOf = {URL}\n', encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
    (tmp_path / "projects").mkdir()
    github.mkdir()
    return {"home": tmp_path / "projects", "github": github, "env": env, "tmp": tmp_path}


def _git(pc, folder: Path, *args: str):
    subprocess.run(["git", "-C", str(folder), *args], env=pc["env"], check=True, capture_output=True)


def _save(pc, folder: Path, name: str, text: str):
    (folder / name).write_text(text, encoding="utf-8")
    _git(pc, folder, "add", "-A")
    _git(pc, folder, "commit", "-qm", f"改 {name}")


def _new_project(pc, name: str) -> Path:
    folder = pc["home"] / name
    folder.mkdir(parents=True)
    _git(pc, folder, "init", "-q")
    (folder / ".gitignore").write_text("notes/\n.env\n.venv/\n", encoding="utf-8", newline="\n")
    _save(pc, folder, "app.txt", "1\n")
    return folder


@given(parsers.re(r"專案「(?P<name>.+)」的內容都推上 GitHub 了"))
def _pushed(pc, name):
    folder = _new_project(pc, name)
    repo = f"{folder.name}.git"
    _git(pc, pc["github"], "init", "-q", "--bare", repo)
    _git(pc, folder, "remote", "add", "origin", f"{URL}{repo}")
    _git(pc, folder, "push", "-q", "-u", "origin", "main")


@given(parsers.re(r"專案「(?P<name>.+)」只存在這台電腦上"))
def _only_here(pc, name):
    _new_project(pc, name)


@given(parsers.re(r"「(?P<name>[^」]+)」裡有(?P<what>改了|還沒加進專案的新|提交了|從來|用 git|另一個"
                  r"|只用標籤|改過名字|同名|操作紀錄|做到一半|貼在|沒推送的分支).+"))
def _left_behind(pc, name, what):
    folder = pc["home"] / name
    if what == "改了":
        (folder / "app.txt").write_text("2\n", encoding="utf-8")
    elif what == "還沒加進專案的新":
        (folder / "new.txt").write_text("1\n", encoding="utf-8")
    elif what == "提交了":
        _save(pc, folder, "app.txt", "2\n")
    elif what == "從來":
        _git(pc, folder, "switch", "-qc", "feat/search")
        _save(pc, folder, "search.txt", "1\n")
        _git(pc, folder, "switch", "-q", "main")
    elif what in ("用 git", "操作紀錄"):
        (folder / "app.txt").write_text("2\n", encoding="utf-8")
        _git(pc, folder, "stash", "-q")
        if what == "操作紀錄":
            _git(pc, folder, "reflog", "expire", "--expire=now", "--all")
    elif what == "只用標籤":
        _git(pc, folder, "switch", "-q", "--detach")
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "tag", "v2")
        _git(pc, folder, "switch", "-q", "main")
    elif what == "貼在":
        _git(pc, folder, "tag", "-a", "v1.0", "-m", "第一版")
    elif what == "沒推送的分支":                  # 分支叫 tags/v1.0，標籤叫 v1.0：git 裡是兩個不同的東西
        _git(pc, folder, "tag", "v1.0")
        _git(pc, folder, "push", "-q", "origin", "refs/tags/v1.0")
        _git(pc, folder, "switch", "-qc", "tags/v1.0")
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "switch", "-q", "main")
    elif what == "改過名字":
        _git(pc, folder, "worktree", "add", "-q", "-b", "other", str(pc["home"] / "wt1"))
        (pc["home"] / "wt1" / "app.txt").write_text("2\n", encoding="utf-8")
        (pc["home"] / "wt1").rename(pc["home"] / "wt2")
    elif what == "同名":                          # 只有中間那個有沒推送的提交，前後兩個停在已經推送的舊提交
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "push", "-q")
        for place in ("a", "b", "c"):
            _git(pc, folder, "worktree", "add", "-q", "--detach", str(pc["tmp"] / place / "wt"), "HEAD~1")
        _save(pc, pc["tmp"] / "b" / "wt", "app.txt", "3\n")
    elif what == "做到一半":                      # exit 1 讓 rebase 停在一半；修改被收進 .git/rebase-merge/autostash
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "push", "-q")
        (folder / "app.txt").write_text("3\n", encoding="utf-8")
        rebase = ["rebase", "-q", "--autostash", "--exec", "exit 1", "HEAD~1"]
        stopped = subprocess.run(["git", "-C", str(folder), *rebase], env=pc["env"], capture_output=True)
        assert stopped.returncode and (folder / "app.txt").read_text(encoding="utf-8") == "2\n", stopped.stderr
    else:
        other = pc["tmp"] / "other"             # 放在 projects/ 外面：只能從主專案找到它
        _git(pc, folder, "worktree", "add", "-q", "-b", "other", str(other))
        (other / "app.txt").write_text("2\n", encoding="utf-8")


@given(parsers.re(r"「(?P<name>[^」]+)」裡有不進 GitHub 的檔案「(?P<path>[^」]+)」，內容是「(?P<text>[^」]+)」"))
def _ignored(pc, name, path, text):
    file = pc["home"] / name / path
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")


@given(parsers.re(r"「(?P<name>[^」]+)」裡有還沒加進專案的金鑰檔案「(?P<path>.+)」"))
def _new_secret(pc, name, path):
    file = pc["home"] / name / path
    file.parent.mkdir(exist_ok=True)
    file.write_text("x\n", encoding="utf-8")


@given(parsers.re(r"「(?P<name>[^」]+)」裡有 (?P<count>\d+) 個還沒加進專案的新檔案"))
def _many_new(pc, name, count):
    for i in range(int(count)):
        (pc["home"] / name / f"a{i:03}.txt").write_text("x\n", encoding="utf-8")


def _add_part(pc, folder: Path):
    """把專案「元件」加進來當子專案，並推上 GitHub。"""
    _pushed(pc, "元件")
    _git(pc, folder, "-c", "protocol.file.allow=always", "submodule", "add", "-q", f"{URL}元件.git", "part")
    _git(pc, folder, "commit", "-qm", "加子專案")
    _git(pc, folder, "push", "-q")


@given(parsers.re(r"「(?P<name>[^」]+)」有一個範圍外的工作資料夾，裡面的子專案「(?P<part>[^」]+)」改了還沒提交"))
def _part_outside(pc, name, part):
    folder, other = pc["home"] / name, pc["tmp"] / "other"
    _add_part(pc, folder)
    _git(pc, folder, "worktree", "add", "-q", "--detach", str(other))
    _git(pc, other, "-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init")
    (other / "part" / "app.txt").write_text("2\n", encoding="utf-8")


@given(parsers.re(r"「(?P<name>[^」]+)」有看不清楚的地方：(?P<what>.+)"))
def _unclear(pc, name, what):
    folder = pc["home"] / name
    if what == "登記過的工作資料夾找不到":
        _git(pc, folder, "worktree", "add", "-q", "-b", "other", str(pc["tmp"] / "usb"))
        (pc["tmp"] / "usb").rename(pc["tmp"] / "unplugged")
    elif what == "git 說有些檔案看不清楚":        # 真的情況是路徑太長；這裡用 git 的除錯訊息代替它的警告
        pc["env"]["GIT_TRACE"] = "1"
    elif what == "子專案被收起來了":
        _add_part(pc, folder)
        _git(pc, folder, "submodule", "deinit", "-f", "-q", "part")
    elif what == "同一個遠端設了兩個網址":
        _git(pc, folder, "remote", "set-url", "--add", "origin", "https://example.com/x.git")
    elif what == "有檔案被設定成不看有沒有改":
        _git(pc, folder, "update-index", "--assume-unchanged", "app.txt")
    elif what == "遠端多了一行空白的網址":
        _git(pc, folder, "config", "--add", "remote.origin.url", "")
    elif what == "設定叫 git 去看別的資料夾":      # 那個資料夾裡是乾淨的，這裡的修改 git 就看不到
        clean = pc["tmp"] / "clean"
        shutil.copytree(folder, clean, ignore=shutil.ignore_patterns(".git"))
        _git(pc, folder, "config", "core.worktree", clean.as_posix())
        (folder / "app.txt").write_text("2\n", encoding="utf-8")
    elif what == "用 SSH 別名連到 GitHub":
        github = f"url.{pc['github'].as_posix()}/.insteadOf"
        _git(pc, folder, "config", "--global", "--add", github, "git@github-work:demo/")
        _git(pc, folder, "remote", "set-url", "origin", f"git@github-work:demo/{name}.git")
    elif what == "只推送到另一台名稱很短的主機":
        (pc["tmp"] / "nas").mkdir()
        _git(pc, pc["tmp"] / "nas", "init", "-q", "--bare", "shop.git")
        _git(pc, folder, "config", "--global", f"url.{(pc['tmp'] / 'nas').as_posix()}/.insteadOf", "git@nas:")
        _git(pc, folder, "remote", "add", "backup", "git@nas:shop.git")
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "push", "-q", "backup", "main")
    else:
        raise ValueError(what)


@given(parsers.re(r"「(?P<name>[^」]+)」自己的 git 設定藏了會執行的程式，藏法是(?P<how>.+)"))
def _hidden_program(pc, name, how):
    """git 比對檔案內容時會執行 filter 指定的程式：它被執行就會留下 ran.txt。"""
    folder = place = pc["home"] / name
    pc["ran"] = pc["tmp"] / "ran.txt"
    program = f"echo 1 >> '{pc['ran'].as_posix()}'; cat"
    label = "" if how == "名稱是空的" else "x"
    if how == "一般的寫法":
        _git(pc, folder, "config", "filter.x.clean", program)
    elif how == "名稱是空的":
        with (folder / ".git" / "config").open("a", encoding="utf-8", newline="\n") as config:
            config.write(f'[filter ""]\n\tclean = "{program}"\n')
    elif how == "只放在另一個工作資料夾":
        place = pc["tmp"] / "other"
        _git(pc, folder, "worktree", "add", "-q", "--detach", str(place))
        _git(pc, folder, "config", "extensions.worktreeConfig", "true")
        _git(pc, place, "config", "--worktree", "filter.x.clean", program)
    elif how == "網址寫成大寫再加別名":            # git 不認得大寫的 SSH://，會去找名叫 remote-ssh 的指令或別名
        _git(pc, folder, "config", "remote.origin.url", "SSH://github.com/demo/demo")
        for alias in ("remote-SSH", "remote-ssh"):
            _git(pc, folder, "config", f"alias.{alias}", f"!{program}")
    else:
        raise ValueError(how)
    (folder / ".git" / "info").mkdir(exist_ok=True)
    (folder / ".git" / "info" / "attributes").write_text(f"* filter={label}\n", encoding="utf-8")
    os.utime(place / "app.txt", (1, 1))          # 檔案時間不一樣，git 才會重新比對內容


@given(parsers.re(r"「(?P<name>[^」]+)」自己的 git 設定有推送大檔案和提交前檢查用的設定"))
def _usual_settings(pc, name):
    _git(pc, pc["home"] / name, "config", "http.postBuffer", "524288000")
    _git(pc, pc["home"] / name, "config", "core.hooksPath", ".githooks")


@given(parsers.re(r"「(?P<name>[^」]+)」的網址換成「(?P<url>.+)」"))
def _fake_address(pc, name, url):
    _git(pc, pc["home"] / name, "config", "remote.origin.url", url)


@given(parsers.re(r"「(?P<name>[^」]+)」的(?P<place>.+)指到網路上的別台電腦"))
def _network(pc, name, place):
    folder = pc["home"] / name
    if place == "專案設定":
        with (folder / ".git" / "config").open("a", encoding="utf-8", newline="\n") as config:
            config.write("[core]\n\texcludesFile = //server.invalid/share/ignore\n")
    elif place == "工作資料夾的紀錄":
        _git(pc, folder, "worktree", "add", "-q", "--detach", str(pc["tmp"] / "other"))
        record = folder / ".git" / "worktrees" / "other" / "gitdir"
        record.write_text("//server.invalid/share/.git\n", encoding="utf-8")
    else:
        raise ValueError(place)


@given(parsers.re(r"「(?P<name>[^」]+)」遇到這種情況：(?P<what>.+)"))
def _happens(pc, name, what):
    folder, repo = pc["home"] / name, pc["github"] / f"{name}.git"
    if what == "換了新的 GitHub 專案，還沒推送過去":
        _git(pc, pc["github"], "init", "-q", "--bare", "new.git")
        _git(pc, folder, "remote", "set-url", "origin", f"{URL}new.git")
    elif what == "只用標籤留著的提交，標籤也推送了":
        _left_behind(pc, name, "只用標籤")
        _git(pc, folder, "push", "-q", "origin", "v2")
    elif what == "標籤推送以後，GitHub 上的又改貼到別的版本":
        _git(pc, folder, "tag", "v1.0")
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "push", "-q", "origin", "main", "v1.0")
        _git(pc, repo, "tag", "-f", "v1.0", "main")
    elif what == "推送過的分支，名稱取得像標籤":
        _git(pc, folder, "switch", "-qc", "tags/v1.0")
        _git(pc, folder, "push", "-q", "origin", "refs/heads/tags/v1.0")
    elif what == "多了一個連不上的遠端，但內容都推送了":
        _git(pc, folder, "remote", "add", "upstream", f"{URL}gone.git")
    elif what == "只下載最新內容的專案，推送了新分支":
        _save(pc, folder, "app.txt", "2\n")
        _git(pc, folder, "push", "-q")
        shutil.rmtree(folder, onexc=_force_remove)
        _git(pc, pc["home"], "clone", "-q", "--depth", "1", repo.as_uri(), str(folder))
        _git(pc, folder, "remote", "set-url", "origin", f"{URL}{name}.git")
        _git(pc, folder, "switch", "-qc", "feat/search")
        _save(pc, folder, "search.txt", "1\n")
        _git(pc, folder, "push", "-q", "-u", "origin", "feat/search")
    elif what in ("推送過的分支在 GitHub 上被刪掉，又更新過專案", "分支刪掉了，但內容還留在 PR 裡"):
        _git(pc, folder, "switch", "-qc", "feat/search")
        _save(pc, folder, "search.txt", "1\n")
        _git(pc, folder, "push", "-q", "-u", "origin", "feat/search")
        if "PR" in what:                         # GitHub 會一直留著每個 PR 最後的內容，分支刪掉也還在
            _git(pc, repo, "update-ref", "refs/pull/1/head", "feat/search")
        _git(pc, repo, "branch", "-qD", "feat/search")
        _git(pc, folder, "fetch", "-q")          # 一般的更新不會清掉「那個分支還在」的舊紀錄
    else:
        raise ValueError(what)


def _force_remove(remove, path, _error):
    """Windows 上 git 的檔案是唯讀的，要先改成可以寫才刪得掉。"""
    os.chmod(path, stat.S_IWRITE)
    remove(path)


@given("現在連不上 GitHub")
def _offline(pc):
    pc["github"].rename(pc["tmp"] / "gone")


@given(parsers.re(r"別台電腦又推了新的內容到「(?P<name>.+)」"))
def _pushed_elsewhere(pc, name):
    other = pc["tmp"] / "another-computer"
    _git(pc, pc["tmp"], "clone", "-q", f"{URL}{name}.git", str(other))
    _save(pc, other, "app.txt", "3\n")
    _git(pc, other, "push", "-q")


@given(parsers.re(r"旁邊有一個不是 git 專案的資料夾「(?P<name>.+)」"))
def _plain_folder(pc, name):
    (pc["home"] / name).mkdir()
    (pc["home"] / name / "a.txt").write_text("1\n", encoding="utf-8")


@given(parsers.re(r"旁邊有一個連結資料夾「(?P<name>.+)」"))
def _link_folder(pc, name):
    target = pc["tmp"] / "music"
    target.mkdir()
    _link(pc["home"] / name, target)


@given(parsers.re(r"「(?P<name>[^」]+)」裡有一個指回自己的連結「(?P<path>.+)」"))
def _loop(pc, name, path):
    link = pc["home"] / name / path
    link.mkdir(parents=True)                     # Windows 只能連到已經存在的資料夾：先連過去，再換成同一個名字
    spare = pc["tmp"] / "spare"
    _link(spare, link)
    link.rmdir()
    spare.rename(link)


def _link(link: Path, target: Path):
    if sys.platform == "win32":                  # 跟「文件」裡的 My Music 同一種；不需要系統管理員權限
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _snapshot(pc) -> dict[str, str]:
    """每個檔案（含 .git 裡面的）的內容指紋。"""
    files = [Path(top) / name for top, _, names in os.walk(pc["home"]) for name in names]     # 不會走進連結資料夾
    return {p.relative_to(pc["home"]).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files if os.path.isfile(p)}


@when("檢查能不能離開這台電腦")
def _check(pc):
    pc["before"] = _snapshot(pc)
    done = subprocess.run([sys.executable, str(CHECK), str(pc["home"])], env=pc["env"], capture_output=True)
    # Windows 印出來的換行是 \r\n：先統一，後面才切得開
    pc["out"], pc["err"] = (raw.decode("utf-8").replace("\r\n", "\n") for raw in (done.stdout, done.stderr))
    pc["after"] = _snapshot(pc)


@then(parsers.re(r"結論是「(?P<verdict>.+)」"))
def _verdict(pc, verdict):
    first = pc["out"].partition("\n")[0].strip()
    assert first.partition("結論：")[2] == verdict, pc["out"] + pc["err"]


@then(parsers.re(r"「(?P<name>[^」]+)」的說明寫「(?P<text>.+)」"))
def _says(pc, name, text):
    parts = [p for p in pc["out"].split("\n\n") if p.startswith(f"{name}（")]
    assert len(parts) == 1 and text in parts[0], pc["out"] + pc["err"]


@then(parsers.re(r"說明有寫出「(?P<text>.+)」"))
def _mentions(pc, text):
    assert text in pc["out"], pc["out"] + pc["err"]


@then(parsers.re(r"說明沒有寫出「(?P<text>.+)」"))
def _never_says(pc, text):
    assert "結論：" in pc["out"] and text not in pc["out"] + pc["err"], pc["out"] + pc["err"]


@then("藏在設定裡的程式沒有被執行")
def _not_run(pc):
    assert not pc["ran"].exists(), pc["out"] + pc["err"]


@then("檢查前後，專案裡的每個檔案都一模一樣")
def _untouched(pc):
    assert pc["before"] == pc["after"] and "結論：" in pc["out"], pc["out"] + pc["err"]
