"""離開舊電腦前的檢查：找出只存在這台電腦上、還沒推上 GitHub 的東西。

    uv run --directory <這個程式的資料夾> --no-project --isolated python check_leaving.py <放專案的資料夾> [更多資料夾…]

這個程式**只看不改**：不提交、不推送、不下載、不刪除，也不讀檔案的內容，只列出檔名。
有沒有推送，是用使用者平常的登入，直接問 GitHub 現在有什麼（git ls-remote）；問不到就說沒辦法確認。
看不清楚的時候一律說「沒辦法確認」，不會說可以離開；其他看得清楚的項目照樣檢查。
只用來檢查使用者自己建立、或自己從 GitHub 下載的專案。別人傳來的整包資料夾，裡面的 git 設定可能藏了東西：
這裡會擋掉認得出來的，但不保證擋得住每一種故意做假的。
已知限制：
- Windows 上特別開了「分大小寫」的資料夾裡，名稱只差大小寫的兩個專案只會檢查到一個。
- 放在 .git 裡的設定和自己加的 hook 不會檢查。只開了名字、還沒有新內容的分支，不會列出來。
- 連線卡住超過時間時會停掉不等；少數自訂的登入程式可能會留在背景，重開機就沒了。
- 專案有用 Git LFS 時，git 會在 .git/lfs 多放一份暫存副本（平常執行 git status 也會），使用者的檔案不會變。
- 不屬於任何專案的資料夾只寫資料夾名稱，不會提醒裡面有沒有金鑰。
- 專案有不在 KNOWN 裡的設定時，就算是無害的，也會說沒辦法確認。
結束碼：0 可以離開（可能有檔案要使用者決定）、1 先不要離開、2 沒辦法確認。
"""

from __future__ import annotations

import os
import re
import signal
import stat
import subprocess
import sys
from functools import cache
from pathlib import Path

LEAVE, DECIDE, UNSURE, STAY = 0, 1, 2, 3        # 數字越大越要先處理：好幾個專案時，以最大的為準
VERDICTS = {LEAVE: "✅ 結論：可以離開", DECIDE: "🟡 結論：可以離開，但有檔案要你決定",
            UNSURE: "❓ 結論：沒辦法確認", STAY: "🔴 結論：先不要離開"}
EXIT = {LEAVE: 0, DECIDE: 0, UNSURE: 2, STAY: 1}
# 可以重新產生的資料夾：不列名稱，只說有幾項；檔案可能是使用者自己寫的，所以寫出檔名
REMADE_FOLDERS = {".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache",
                  ".hypothesis", "htmlcov", "mutants", "spec-mutants", "test-results"}
REMADE_FILES = re.compile(r"(\.pyc|^\.coverage|^(coverage|report|security|spec-mutation)\.json|^report\.(md|xml)"
                          r"|^vulnerable\.xml)$")
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
SECRET = re.compile(r"^\.env(\..+)?$|^id_(rsa|dsa|ecdsa|ed25519)$|\.(pem|key|pfx|p12)$|credential|secret|token", re.I)
SECRET_NOTE = "（可能有金鑰：不要提交，也不要用聊天傳，到新電腦重新設定）"
# 整個網址都要符合，而且真的要連到 github.com：@ 前面只是帳號密碼，後面才是要連的電腦
GITHUB = re.compile(r"(https?://(\w[\w.~%!$&'()*+,;=:-]*@)?|ssh://(\w[\w.-]*@)?)(?ai:([\w-]+\.)*github\.com)(:\d+)?/[\w.~/-]+"
                    r"|\w[\w.-]*@(?ai:([\w-]+\.)*github\.com):[\w.~/-]+")
ALIAS = re.compile(r"\w[\w.-]*@(?a:[\w-]+|github\.com-[\w-]+):[\w.~/-]+")       # 例如 git@github-work:公司/專案
# 專案自己的設定可以叫 git 執行別的程式、或連到別的地方。列出危險的設定一定會漏，所以反過來：
# 只接受這些認得的設定（這個檢查用到的 git 指令碰到它們，不會執行別的程式），有其他的就不檢查，說沒辦法確認
KNOWN = re.compile(
    r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks|autocrlf|eol"
    r"|safecrlf|longpaths|quotepath|sparsecheckout|sparsecheckoutcone|hookspath|fsmonitor|untrackedcache|worktree"
    r"|excludesfile|attributesfile|editor|compression|whitespace|commentchar|protectntfs|protecthfs)"
    r"|remote\..+\.(url|pushurl|fetch|push|mirror|tagopt|prune|prunetags|gh-resolved|promisor|partialclonefilter"
    r"|skipdefaultupdate|skipfetchall|followremotehead)"
    r"|(branch|submodule|extensions|user|author|committer|init|pull|push|fetch|rebase|commit|tag|gc|maintenance|rerere"
    r"|advice|color|gui|log|index|feature|pack|i18n|gitflow)\..+"
    r"|merge\.(conflictstyle|ff|log|renames|tool)|status\.showuntrackedfiles|gpg\.format"
    r"|http\.(postbuffer|version|maxrequestbuffer|lowspeedlimit|lowspeedtime)"
    r"|credential\.(.+\.)?(username|usehttppath)"
    r"|lfs\.(repositoryformatversion|(.+\.)?(access|locksverify))", re.I | re.S)
# 做到一半的動作：git 可能把修改收在這些地方，git status 和 git stash 都看不到
HALFWAY = {"rebase-merge": "rebase", "rebase-apply": "rebase", "MERGE_HEAD": "merge", "MERGE_AUTOSTASH": "merge",
           "CHERRY_PICK_HEAD": "cherry-pick", "REVERT_HEAD": "revert"}
JUNCTION = 0xA0000003                           # Windows 的連結資料夾，例如「文件」裡的 My Music
WAIT = 60                                       # 一個 git 指令最多等幾秒
SHOW = 20                                       # 一次最多列幾個，超過就寫還有幾個；金鑰檔案一定全部列出來


class Unsure(Exception):
    """git 沒辦法回答：這個專案不可以說可以離開。"""


@cache
def real_git() -> str:
    """真正的 git 在哪裡。只寫 "git" 的話，Windows 會先找目前的資料夾，可能執行到專案裡放的假 git.exe。"""
    for place in os.get_exec_path():
        file = Path(place.strip('"')) / ("git.exe" if sys.platform == "win32" else "git")
        if file.is_absolute() and file.is_file() and os.access(file, os.X_OK):
            return str(file)
    raise Unsure("找不到 git")


def run(folder: Path, *args: str, stdin: str | None = None, connect: bool = False) -> tuple[str, str]:
    """執行只讀的 git 指令，回傳（輸出, 警告）。網址裡可能有金鑰，所以錯誤訊息不印出來。
    connect：可不可以連線。只有問 GitHub 的時候可以，而且網址要先確認過。"""
    leave_out = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_ASKPASS", "SSH_ASKPASS")   # ASKPASS：問密碼的視窗
    env = {k: v for k, v in os.environ.items() if k not in leave_out}
    env |= {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "LC_ALL": "C",
            "GIT_NO_LAZY_FETCH": "1", "NoDefaultCurrentDirectoryInExePath": "1"}
    if not connect:
        env["GIT_ALLOW_PROTOCOL"] = "none"
    elif not own_ssh(folder):                   # 使用者有指定自己的 ssh 程式時，照他的
        env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")
    command = [real_git(), "-c", "core.fsmonitor=false", "-c", "core.askPass=", "-C", str(folder), *args]
    try:
        going = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, start_new_session=sys.platform != "win32")
    except OSError as e:
        raise Unsure(f"git {args[0]} 沒有回應") from e
    try:
        out, err = going.communicate((stdin or "").encode("utf-8"), timeout=WAIT)
    except subprocess.TimeoutExpired as e:
        stop(going)
        raise Unsure(f"git {args[0]} 沒有回應") from e
    if going.returncode:
        raise Unsure(f"git {args[0]} 沒有執行成功")
    return out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace").strip()


def stop(going: subprocess.Popen):
    """git 會再叫起別的程式（例如 ssh）。只停 git 的話，那些程式還在，就會一直等，所以要一起停。"""
    try:
        if sys.platform == "win32":
            taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
            subprocess.run([str(taskkill), "/T", "/F", "/PID", str(going.pid)], capture_output=True, timeout=10)
        else:
            os.killpg(going.pid, signal.SIGKILL)
        going.kill()
        going.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass                                    # 停不掉也不再等


def own_ssh(folder: Path) -> bool:
    """使用者的電腦有沒有指定 ssh 程式。專案自己指定的不算：那種設定不在 KNOWN 裡，早就停下來了。"""
    keys = git(folder, "config", "--list", "--name-only", "-z").split("\0")
    return "GIT_SSH" in os.environ or any(k.lower() == "core.sshcommand" for k in keys)


def git(folder: Path, *args: str, stdin: str | None = None) -> str:
    return run(folder, *args, stdin=stdin)[0]


def limited(names: list[str]) -> list[str]:
    shown = [n for i, n in enumerate(names) if i < SHOW or n.endswith(SECRET_NOTE)]
    more = len(names) - len(shown)
    return [*shown, f"……還有 {more} 個"] if more else shown


def marked(name: str) -> str:
    return name + SECRET_NOTE if SECRET.search(name.rstrip("/").split("/")[-1]) else name


def is_link(path: Path) -> bool:
    return path.is_symlink() or getattr(os.lstat(path), "st_reparse_tag", 0) == JUNCTION


def is_folder_link(link: Path) -> bool:
    """連結指到的是不是資料夾。Windows 把這件事記在連結本身，所以不用跟過去看：一跟過去，就可能去登入別台電腦。"""
    if sys.platform == "win32":
        return bool(os.lstat(link).st_file_attributes & stat.FILE_ATTRIBUTE_DIRECTORY)
    return os.path.isdir(link)


def loops(link: Path) -> bool:
    """連結指回自己，永遠走不到底。一段一段讀連結寫了什麼，不跟著走；碰到網路位置就停。"""
    here, left, hops = Path(link.anchor), list(link.parts[1:]), 0
    try:
        while left:
            part = left.pop(0)
            here = here.parent if part == ".." else here / part
            if part == ".." or not is_link(here):
                continue
            hops += 1
            target = os.readlink(here)
            if hops > 64:                       # Windows 和 Linux 都不會跟超過這麼多層
                return True
            if re.match(r"[\\/]{2}(?![?.][\\/]([a-z]:|Volume\{))", target, re.I):
                return False
            here, goes = here.parent, Path(target)
            if goes.anchor:
                here, left = here / goes.anchor, [*goes.parts[1:], *left]
            else:
                left = [*goes.parts, *left]
    except OSError:
        pass
    return False


# ---- 找出有哪些專案，和哪些東西沒有檢查 ----

class Look:
    def __init__(self, root: Path):
        self.root = root
        self.projects: list[Path] = []
        self.others: list[str] = []             # 不屬於任何專案，沒有檢查
        self.closed: list[str] = []             # 打不開
        self.scan(root, False)

    def scan(self, folder: Path, inside: bool, remade: bool = False) -> bool:
        """往下一層一層看；回傳這裡面有沒有專案。沒有的話，由上一層把整個資料夾列出來。"""
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
            links = {e.name for e in entries if is_link(Path(e.path))}
        except OSError:
            self.closed.append(str(folder))
            return False
        here = any(e.name == ".git" for e in entries)
        if here:                                # .git 是檔案時，是子專案，或同一個專案的另一個工作資料夾
            self.projects.append(folder)
        found, idle = here, []
        for entry in entries:
            name = Path(entry.path).relative_to(self.root).as_posix()
            if entry.name == ".git" or entry.name in SYSTEM_FILES:
                continue
            if entry.name in links:
                if not (inside or here):
                    idle.append(f"{name}（這是連結，沒有檢查它指到的地方）")
                elif remade:
                    continue
                elif loops(Path(entry.path)):
                    self.closed.append(f"{name}（連結指回自己）")
                elif is_folder_link(Path(entry.path)):
                    self.others.append(f"{name}（這是連結，沒有檢查它指到的地方）")
            elif entry.is_dir(follow_symlinks=False):
                if self.scan(Path(entry.path), inside or here, remade or entry.name in REMADE_FOLDERS):
                    found = True
                else:
                    idle.append(f"{name}/")
            else:
                idle.append(marked(name))
        if found and not (inside or here):
            self.others += idle
        return found


# ---- 檢查一個專案 ----

def points_away(folder: Path) -> bool:
    """專案的 .git 有沒有寫到網路上的別台電腦（//電腦/資料夾），或會讀進別的設定檔。

    git 一碰到那種位置，Windows 就會去登入那台電腦。所以在執行 git 以前，先當成一般文字檔看過。"""
    def text(file: Path) -> str:
        try:
            return file.read_bytes().decode("utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError):
            return ""
        except OSError as e:
            raise Unsure("專案的設定打不開") from e

    away = re.compile(r"\s*[\\/]{2}")
    place = folder / ".git"
    if place.is_file():                         # 工作資料夾、子專案：.git 是檔案，寫著真正的位置
        target = text(place).partition(":")[2].strip()
        if away.match(target):
            return True
        place = folder / target
    parent = text(place / "commondir").strip()
    if away.match(parent):
        return True
    common = place / parent
    paths = [common / "objects" / "info" / "alternates", *(common / "worktrees").glob("*/gitdir"),
             *(common / "worktrees").glob("*/commondir")]
    if any(away.match(line) for file in paths for line in text(file).splitlines()):
        return True
    settings = [common / "config", common / "config.worktree", *(common / "worktrees").glob("*/config.worktree")]
    joined = [re.sub(r"\\\r?\n", "", text(file)) for file in settings]       # 行尾的反斜線代表下一行接著寫
    return any(re.search(r"=[\s\"]*[\\/]{2}|\[\s*include", words, re.I) for words in joined)


def unknown(folder: Path) -> list[str]:
    """這個資料夾用到的專案設定（不是使用者電腦的設定）裡，不認得的有哪些。只讀設定，不會執行。"""
    parts = git(folder, "config", "--list", "--show-scope", "--name-only", "-z").split("\0")
    own = [key for scope, key in zip(parts[::2], parts[1::2], strict=False) if scope in ("local", "worktree")]
    # 中間那段可能是帶金鑰的網址，所以只寫頭尾
    return sorted({f"{k.split('.')[0]}.….{k.split('.')[-1]}" if k.count(".") > 1 else k
                   for k in own if not KNOWN.fullmatch(k)})


def common_of(folder: Path) -> Path:
    """同一個專案的每個工作資料夾，都會得到同一個位置。這是對一個資料夾執行的第一個 git 指令，所以先看過設定。"""
    if points_away(folder):
        raise Unsure("它的設定寫到網路位置，或會讀進別的設定檔，所以沒有檢查。"
                     "不是你自己設定的話，先不要在裡面執行任何指令")
    return (folder / git(folder, "rev-parse", "--git-common-dir").strip()).resolve()


def belongs(folder: Path, common: Path) -> bool:
    try:
        return (folder / ".git").exists() and common_of(folder) == common
    except Unsure:
        return False


def worktrees(project: Path, common: Path, found: list[Path]) -> tuple[dict[Path, str], list[str]]:
    """這個專案的每一個工作資料夾和它停在哪個提交；還有登記過、現在卻找不到的。"""
    trees, lost = {}, []
    for path in found:
        common_of(path)                         # 設定寫到網路位置的，在這裡就停下來
    for block in git(project, "worktree", "list", "--porcelain").split("\n\n"):
        info = dict(line.partition(" ")[::2] for line in block.splitlines())
        if "worktree" not in info or "bare" in info:
            continue
        path = Path(info["worktree"])
        if path.resolve() == common:            # 子專案會把自己的 .git 也列進來，那不是工作資料夾
            continue
        if belongs(path, common):
            head = info.get("HEAD", "")
            trees[path.resolve()] = head if head.strip("0") else ""
        else:                                   # 不在了，或那個位置現在放的是別的東西
            lost.append(str(path))
    for path in found:                          # 改名或搬走的：git 不知道新位置，但裡面的修改還是要看
        if path not in trees:
            trees[path] = git(path, "rev-parse", "--verify", "HEAD").strip()
    return trees, lost


class Changes:
    """一個工作資料夾裡，還沒提交的、不會進 GitHub 的、設定成「有改也不要說」的檔案。"""

    def __init__(self, folder: Path):
        # 明確寫出選項：使用者的 git 設定成不顯示新檔案時，也要看得到。子專案裡面另外檢查
        out, warned = run(folder, "status", "--porcelain", "-z", "--ignored", "--untracked-files=normal",
                          "--ignore-submodules=dirty", "--no-renames")
        rows = out.split("\0")
        self.dirty = [marked(r[3:]) for r in rows if r and not r.startswith("!!")]
        self.ignored = [r[3:] for r in rows if r.startswith("!!")]
        # 整個資料夾都是新的時，上面只有資料夾的名稱：把裡面的金鑰檔案找出來
        new, warned_new = run(folder, "ls-files", "--others", "--exclude-standard", "-z")
        secrets = [marked(n) for n in new.split("\0") if marked(n) != n]
        self.dirty += [n for n in secrets if n not in self.dirty]
        silent = [r[2:] for r in git(folder, "ls-files", "-v", "-z").split("\0")
                  if r and (r[0].islower() or r[0] == "S")]
        self.silent = [n for n in silent if os.path.lexists(folder / n)]
        warnings = "\n".join(w for w in (warned, warned_new) if w)
        self.clear = not warnings
        self.unclear = sorted(set(re.findall(r"^(?:warning|error): [^'\n]*'([^'\n]+)'", warnings, re.M)))


def files_in(folder: Path) -> list[Path]:
    """裡面的每個檔案。不用 os.walk：它會跟著連結走，看指到的是不是資料夾。連結當成一個檔案列出來就好。"""
    try:
        if is_link(folder):
            return [folder]
        entries = sorted(os.scandir(folder), key=lambda e: e.name)
        inside = [e.is_dir(follow_symlinks=False) and not is_link(Path(e.path)) for e in entries]
    except OSError as e:
        raise Unsure("有資料夾打不開") from e
    files = [Path(e.path) for e, is_folder in zip(entries, inside, strict=True) if not is_folder]
    for entry, is_folder in zip(entries, inside, strict=True):
        if is_folder and entry.name != ".git" and entry.name not in REMADE_FOLDERS:
            files += files_in(Path(entry.path))
    return files


def expand(folder: Path, names: list[str]) -> tuple[list[str], int, list[str]]:
    """整個資料夾都不進 GitHub 時，把裡面的檔案列出來。
    回傳（要使用者決定的, 可以重新產生的資料夾有幾個, 看起來可以重新產生的檔案）。"""
    keep, folders_left, files_left = [], 0, []
    for name in names:
        parts = name.rstrip("/").split("/")
        if any(p in REMADE_FOLDERS for p in parts):
            folders_left += 1
        elif not name.endswith("/"):
            if parts[-1] not in SYSTEM_FILES:
                (files_left if REMADE_FILES.search(parts[-1]) else keep).append(marked(name))
        else:
            files = [f.relative_to(folder).as_posix() for f in files_in(folder / name)]
            if len(files) <= SHOW:
                keep += [marked(f) for f in files]
            else:                               # 太多就只寫有幾個，但放金鑰的一定要列出來
                keep += [f"{name}（{len(files)} 個檔案）", *(marked(f) for f in files if marked(f) != f)]
    return keep, folders_left, files_left


class GitHub:
    """直接問 GitHub 現在有哪些分支、標籤和 PR。不看這台電腦上的舊紀錄：GitHub 上刪掉的分支，舊紀錄可能還留著。"""

    def __init__(self, project: Path, remotes: dict[str, str]):
        now, pushed, pulls, self.failed = {}, set(), set(), 0       # now：GitHub 上每個分支現在停在哪裡
        self.tags: dict[str, set[str]] = {}
        for remote, url in remotes.items():
            try:
                rows = run(project, "ls-remote", "--", url, connect=True)[0].splitlines()
            except Unsure:
                self.failed += 1
                continue
            for sha, _, ref in (row.partition("\t") for row in rows):
                if ref.startswith("refs/heads/"):
                    now[f"refs/remotes/{remote}/{ref.removeprefix('refs/heads/')}"] = sha
                    pushed.add(sha)
                elif ref.startswith("refs/tags/"):
                    self.tags.setdefault(ref, set()).add(sha)
                    pushed.add(sha)
                elif re.fullmatch(r"refs/pull/\d+/head", ref):       # GitHub 會一直留著每個 PR 最後的內容
                    pulls.add(sha)
        asked = "".join(f"{sha}\n" for sha in pushed | pulls)
        rows = git(project, "cat-file", "--batch-check", stdin=asked).splitlines()
        here = {row.split()[0] for row in rows if not row.endswith("missing")}        # 這台電腦也認得的
        self.known = sorted(here & pushed)
        self.pulls = sorted(here & pulls)
        # 上次更新時看到、但 GitHub 後來又變了，而且新的內容這台電腦還沒有
        seen = git(project, "for-each-ref", "refs/remotes", "--format=%(objectname) %(refname)").splitlines()
        self.stale = [sha for sha, name in (row.split(" ", 1) for row in seen) if name in now and now[name] not in here]


def unpushed(project: Path, heads: dict[str, str], known: list[str]) -> dict[str, int]:
    """每個分支、標籤有幾個提交不在 known 裡。"""
    left = {}
    for name, sha in heads.items():
        wanted = "".join(f"{x}\n" for x in [sha, *(f"^{k}" for k in known)])
        n = int(git(project, "rev-list", "--count", "--stdin", stdin=wanted))
        if n:
            left[name] = n
    return left


def label(ref: str) -> str:
    """git 的完整名稱換成白話。比對時一律用完整名稱：分支 tags/v1 和標籤 v1 是兩個不同的東西。"""
    if ref.startswith("refs/tags/"):
        return ref.replace("refs/tags/", "標籤 ", 1)
    return re.sub(r"^refs/(heads/)?", "", ref)


def saved(project: Path) -> tuple[dict[str, str], bool]:
    """這台電腦上留著提交的每一個名字（分支、標籤……），和有沒有暫存的修改。"""
    names, stash = {}, False
    for row in git(project, "for-each-ref", "--format=%(objectname) %(refname)").splitlines():
        sha, ref = row.split(" ", 1)
        if ref == "refs/stash":
            stash = True
        elif not ref.startswith(("refs/remotes/", "refs/prefetch/")):        # prefetch：git 自己在背景預先下載的
            names[ref] = sha
    return names, stash


def looks_elsewhere(folder: Path) -> bool:
    """專案的設定（core.worktree）可以叫 git 去看別的資料夾，這裡的修改它就看不到。"""
    try:
        return not os.path.samefile(git(folder, "rev-parse", "--show-toplevel").rstrip("\r\n"), folder)
    except OSError:
        return True


def halfway(folder: Path) -> list[str]:
    place = folder / git(folder, "rev-parse", "--git-dir").strip()
    return sorted({name for mark, name in HALFWAY.items() if (place / mark).exists()})


class Check:
    """檢查一個專案。found：它的每個工作資料夾；checked：這次會檢查的每個專案。"""

    def __init__(self, common: Path, found: list[Path], checked: set[Path]):
        self.level, self.lines = LEAVE, []
        self.project, self.common, self.found, self.checked = found[0], common, found, checked
        self.trees: dict[Path, str] = {}
        if self.attempt(self.is_safe):
            for folder in self.trees:           # 一個地方看不清楚，不影響其他的照樣檢查
                self.attempt(self.files, folder)
            self.attempt(self.hidden)
            self.attempt(self.pushed)

    def attempt(self, step, *args) -> bool:
        try:
            return step(*args) is not False
        except Unsure as e:
            self.add(UNSURE, f"看不清楚這個專案：{e}")
            return False

    def add(self, new: int, title: str, names: list[str] | None = None):
        self.level = max(self.level, new)
        self.lines.extend([f"- {title}", *(f"  - {n}" for n in limited(names or []))])

    def is_safe(self) -> bool:
        """找出每個工作資料夾，每一個的設定都認得才往下檢查：設定可以只在其中一個資料夾生效。"""
        self.trees, lost = worktrees(self.project, self.common, self.found)
        strange = sorted({key for folder in {self.project, *self.trees} for key in unknown(folder)})
        if strange:
            self.add(UNSURE, "這個專案自己的 git 設定有不認得的項目，可能會執行別的程式或改連到別的地方，所以沒有檢查。"
                             "不是你自己設定的話，先不要在裡面執行任何指令：", strange)
            return False
        if lost:
            self.add(UNSURE, "登記過的工作資料夾找不到，可能改名、搬走，或在沒接上的磁碟：", lost)
        return True

    def files(self, folder: Path):
        where = "" if len(self.trees) == 1 else f"（{folder}）"
        if looks_elsewhere(folder):
            self.add(UNSURE, f"專案的設定讓 git 看的是別的資料夾，這裡的檔案有沒有改要自己確認{where}")
            return
        half = halfway(folder)
        if half:
            self.add(STAY, f"有做到一半的動作（{'、'.join(half)}），修改可能被 git 收在別的地方，先做完或取消{where}")
        now = Changes(folder)
        if now.dirty:
            self.add(STAY, f"還沒提交{where}：", now.dirty)
        if not now.clear:
            self.add(UNSURE, f"git 說有些檔案看不清楚，例如路徑太長或打不開，所以檔案可能沒有列完整{where}。"
                             "其他項目照樣檢查了", now.unclear)
        if now.silent:
            self.add(UNSURE, f"git 被設定成不看這些檔案有沒有改，要自己確認{where}：", now.silent)
        keep, folders_left, files_left = expand(folder, now.ignored)
        if keep:
            self.add(DECIDE, f"不會進 GitHub 的檔案，要不要帶走由你決定{where}：", keep)
        if files_left:
            self.add(LEAVE, f"看起來可以重新產生的檔案{where}：", files_left)
        if folders_left:
            self.add(LEAVE, f"另外有 {folders_left} 個可以重新產生的資料夾，沒有列出來{where}")

    def hidden(self):
        """收起來的子專案：工作資料夾裡的子專案，另外放在 worktrees/ 底下。"""
        places = [self.common / "modules", *sorted((self.common / "worktrees").glob("*/modules"))]
        packed = [p.parent for place in places for p in sorted(place.rglob("HEAD")) if (p.parent / "objects").is_dir()]
        names = [p.relative_to(self.common).as_posix().removeprefix("modules/")
                 for p in packed if p.resolve() not in self.checked]
        if names:
            self.add(UNSURE, "這些子專案收起來了，看不到裡面有沒有還沒推送的內容：", names)

    def pushed(self):
        project = self.project
        names, stash = saved(project)
        if stash:
            self.add(STAY, "暫存的修改：有用 git stash 收起來的內容，換電腦就不見了")
        names |= {f"沒有分支的提交（{folder}）": sha for folder, sha in self.trees.items() if sha}
        urls = {r: git(project, "config", "-z", "--get-all", f"remote.{r}.url").split("\0")[:-1]
                for r in git(project, "remote").split()}
        remotes = {r: found_urls for r, found_urls in urls.items()
                   if any(GITHUB.fullmatch(u) or ALIAS.fullmatch(u) for u in found_urls)}
        if not remotes:
            self.add(STAY, "沒有連到 GitHub：內容只存在這台電腦，或放在別的地方")
            return
        if any(len(found_urls) > 1 for found_urls in remotes.values()):
            self.add(UNSURE, "同一個遠端設定了好幾個網址，或有空白的網址，沒辦法確認 GitHub 上有沒有")
            return
        short = [r if "@" not in r else "（名稱是網址，不寫出來）"
                 for r, found_urls in remotes.items() if not GITHUB.fullmatch(found_urls[0])]
        if short:
            self.add(UNSURE, "這些遠端用了 SSH 別名或很短的主機名稱，看不出是不是 GitHub，請使用者確認：", short)
        github = GitHub(project, {r: found_urls[0] for r, found_urls in remotes.items()})
        branches = {sha for name, sha in names.items() if not name.startswith("沒有分支的提交")}

        def left(known: list[str]) -> dict[str, int]:
            return {n: count for n, count in unpushed(project, names, known).items()
                    if not (n.startswith("沒有分支的提交") and names[n] in branches)}

        def listed(found: dict[str, int]) -> list[str]:
            return [f"{label(name)}（{n} 個提交）" for name, n in found.items()]

        maybe = left([*github.known, *github.pulls])        # GitHub 有比較新的內容時，裡面有些可能其實推送了
        # 標籤貼在已經推送的版本上時，提交不會少，但標籤的名稱和說明只有這台電腦有
        tags = {n: sha for n, sha in names.items() if n.startswith("refs/tags/") and n not in maybe}
        alone = [f"{label(n)}（標籤本身沒有推送）" for n in tags if n not in github.tags]
        moved = [label(n) for n, sha in tags.items() if n in github.tags and sha not in github.tags[n]]
        if (maybe or alone) and github.failed:
            self.add(UNSURE, "連不上 GitHub（有好幾個遠端時，是其中一個），沒辦法確認這些有沒有推送。"
                             "先確認網路和登入，再檢查一次：", [*listed(maybe), *alone])
            return
        surely = left([*github.known, *github.pulls, *github.stale])
        if surely or alone:
            self.add(STAY, "還沒推送：", [*listed(surely), *alone])
        if moved:
            self.add(DECIDE, "這些標籤和 GitHub 上的不一樣，可能是 GitHub 後來改過，要不要留由你決定：", moved)
        if set(maybe) - set(surely):
            self.add(UNSURE, "GitHub 上有比較新的內容。先執行 git fetch --all，再檢查一次")
        only_pulls = {n: count for n, count in left(github.known).items() if n not in maybe}
        if only_pulls:
            self.add(LEAVE, "GitHub 上已經沒有這些分支，但內容還留在 PR 裡，需要時可以從 PR 頁面還原：",
                     listed(only_pulls))


def main(args: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):      # Windows 導出輸出時預設不是 UTF-8，印不出 ✅、🔴
            stream.reconfigure(encoding="utf-8", errors="replace")
    folders = [Path(a).expanduser().resolve() for a in args]
    if not folders:
        print("請寫出放專案的資料夾，例如：python check_leaving.py C:\\Users\\你\\Documents")
        return EXIT[UNSURE]
    level, report, groups = LEAVE, [], {}

    def add(new: int, where: Path, title: str, names: list[str] | None = None):
        nonlocal level
        level = max(level, new)
        report.extend([f"\n{where}\n- {title}", *(f"  - {n}" for n in limited(names or []))])

    def look_into(folder: Path):
        look = Look(folder)
        for project in look.projects:           # 同一個專案的好幾個工作資料夾，放在一起檢查
            try:
                common = common_of(project)
            except Unsure:
                common = project
            members = groups.setdefault(common, [])
            if project not in members:
                members.append(project)
        if look.closed:
            add(UNSURE, folder, "打不開，沒辦法檢查：", look.closed)
        if look.others:
            add(DECIDE, folder, "不屬於任何專案，沒有檢查，要不要帶走由你決定：", look.others)
        return look.projects

    for folder in folders:
        if not folder.is_dir():
            add(UNSURE, folder, "找不到這個資料夾")
        elif not look_into(folder):
            add(UNSURE, folder, "裡面找不到 git 專案")
    waiting = list(groups)
    while waiting:                              # 放在檢查範圍外的工作資料夾，裡面可能還有子專案
        common = waiting.pop()
        try:
            outside = set(worktrees(groups[common][0], common, [])[0]) - set(groups[common])
        except Unsure:
            continue                            # 檢查這個專案時會說看不清楚
        before = set(groups)
        for folder in sorted(outside):
            look_into(folder)
        waiting += set(groups) - before
    for common, members in groups.items():
        done = Check(common, members, set(groups))
        level = max(level, done.level)
        main_folder = common.parent if common.name == ".git" else members[0]       # 用主要的資料夾當標題
        fine = [] if done.level else ["- 都推上 GitHub 了"]
        report.append("\n".join([f"\n{main_folder.name}（{main_folder}）", *fine, *done.lines]))
    print(VERDICTS[level])
    print("\n".join(report))
    print("\n只檢查了上面的資料夾。桌面、下載和其他軟體裡的檔案要自己看；"
          "已經刪掉的分支、丟掉的提交也沒有檢查。這個檢查沒有改任何東西。")
    return EXIT[level]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
