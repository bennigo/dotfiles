"""vault-sync and dotfiles-sync --vault-only with two made-up machines, a made-up GitHub and a made-up alert server."""

import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).parents[1]
BIN = REPO / "local_bin/.local/bin"
JOB = BIN / "vault-sync"
SCRIPTS = Path(os.environ.get("VAULT_SCRIPTS", Path.home() / "notes/bgovault/.scripts"))
NOTE = "".join(f"line {i}\n" for i in range(20))
LOCK = ".git/vault-writer.lock"

pytestmark = pytest.mark.skipif(
    not (SCRIPTS / "vault-lock.sh").exists(), reason="needs the vault's own scripts"
)


class Machine:
    def __init__(self, root: Path, name: str, url: str) -> None:
        self.home = root / name
        self.vault = self.home / "notes/bgovault"
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".dotfiles").mkdir()
        (self.home / ".local/bin/gitleaks-staged").symlink_to(BIN / "gitleaks-staged")
        self.env = {
            "HOME": str(self.home), "PATH": f"{BIN}:/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "VAULT_SYNC_URL": url,
            "VAULT_SYNC_QUIET": "0", "VAULT_LOCK_WAIT": "1",
            "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": "t@t",
        }  # fmt: skip

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", self.vault, *args],
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def job(self, now: int = 0, **env: str) -> int:
        done = subprocess.run(
            [JOB],
            env=self.env | {"VAULT_SYNC_NOW": str(now)} | env,
            capture_output=True,
            text=True,
            timeout=100,
        )
        self.out = done.stdout + done.stderr
        return done.returncode

    def write(self, name: str, text: str) -> None:
        (self.vault / name).write_text(text)

    def read(self, name: str) -> str:
        return (self.vault / name).read_text()

    def change(self, line: int, text: str) -> None:
        self.write(
            "note.md", self.read("note.md").replace(f"line {line}\n", f"{text}\n")
        )


@pytest.fixture
def alerts():
    got: list[tuple[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            text = self.rfile.read(int(self.headers["Content-Length"])).decode()
            got.append((self.headers["Title"].split(": ")[1], text))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield got, f"http://127.0.0.1:{server.server_port}/x"
    server.shutdown()


@pytest.fixture
def two(tmp_path: Path, alerts):
    subprocess.run(
        ["git", "init", "-q", "--bare", "-b", "main", tmp_path / "github"], check=True
    )
    a, b = (Machine(tmp_path, n, alerts[1]) for n in "ab")
    for m in (a, b):
        subprocess.run(
            ["git", "clone", "-q", tmp_path / "github", m.vault],
            check=True,
            capture_output=True,
        )
        if m is a:
            shutil.copytree(
                SCRIPTS,
                a.vault / ".scripts",
                ignore=lambda d, names: [
                    n for n in names if "." not in n or not n.endswith((".sh", ".py"))
                ],
            )
            a.write("note.md", NOTE)
            a.git("add", "-A")
            a.git("commit", "-qm", "start")
            a.git("push", "-q")
    return a, b


def same(a: Machine, b: Machine) -> bool:
    return a.git("rev-parse", "HEAD") == b.git("rev-parse", "HEAD") and not a.git(
        "status", "--porcelain"
    )


def test_changes_in_the_same_note_meet(two) -> None:
    a, b = two
    a.change(2, "from a")
    b.change(17, "from b")
    b.write("new á.md", "x")
    assert [m.job() for m in (a, b, a)] == [0, 0, 0], a.out + b.out
    assert same(a, b)
    assert (
        "from a" in b.read("note.md")
        and "from b" in a.read("note.md")
        and a.read("new á.md") == "x"
    )


def test_conflict_keeps_both_and_tells_once(two, alerts) -> None:
    a, b = two
    a.change(5, "from a")
    b.change(5, "from b")
    assert a.job() == 0
    for _ in range(3):
        assert b.job() == 1
        assert "from b" in b.read("note.md") and "<<<<" not in b.read("note.md")
        assert (
            not (b.vault / ".git/MERGE_HEAD").exists()
            and b.git("status", "--porcelain") == ""
        )
    assert [t for t, _ in alerts[0]] == [
        "conflict in the notes"
    ] and "note.md" in alerts[0][0][1]
    b.write("later.md", "work goes on")
    assert b.job() == 1 and "later.md" in b.git("ls-files")
    subprocess.run(
        ["git", "-C", b.vault, "pull", "-q", "--no-rebase"],
        env=b.env,
        capture_output=True,
    )
    b.write("note.md", "both\n")
    b.git("add", "-A")
    b.git("commit", "-qm", "solved")
    assert (b.job(), a.job()) == (0, 0) and same(a, b)
    assert alerts[0][-1][0] == "notes sync works again"


def test_someone_is_writing(two) -> None:
    a, b = two
    a.write("half.md", "not fin")
    assert a.job(VAULT_SYNC_QUIET="2") == 0
    assert a.git("ls-files", "half.md") == ""
    old = time.time() - 600
    os.utime(a.vault / "half.md", (old, old))
    assert a.job(VAULT_SYNC_QUIET="2") == 0
    assert b.job() == 0 and b.read("half.md") == "not fin"


def test_secret_is_not_committed_and_the_rest_still_arrives(two, alerts) -> None:
    a, b = two
    b.write("other.md", "x")
    b.job()
    a.write("s.md", "key = ghp_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dF3gH5"[:36] + "\n")
    assert a.job(1000) == 1
    assert (
        a.git("ls-files", "s.md") == ""
        and a.git("diff", "--cached", "--name-only") == ""
    )
    assert a.read("other.md") == "x"
    assert a.job(4600) == 1 and a.job(9000) == 1
    assert [t for t, _ in alerts[0]] == ["notes do not sync"]


def test_paused_merge_is_left_alone(two) -> None:
    a, _ = two
    (a.vault / ".git/MERGE_HEAD").write_text(a.git("rev-parse", "HEAD") + "\n")
    a.write("x.md", "x")
    assert a.job() == 1 and a.git("ls-files", "x.md") == ""


def test_uncommitted_change_in_the_way_is_not_lost(two) -> None:
    a, b = two
    a.change(2, "from a")
    a.job()
    b.change(2, "being written")
    assert b.job(VAULT_SYNC_QUIET="2") == 1
    assert "being written" in b.read("note.md")


def test_locked_vault_is_skipped(two) -> None:
    a, _ = two
    a.write("x.md", "x")
    env = a.env | {"PATH": "/usr/bin:/bin"}
    holder = subprocess.Popen(["flock", a.vault / LOCK, "sleep", "30"], env=env)
    try:
        time.sleep(0.3)
        done = subprocess.run(
            [BIN / "dotfiles-sync", "--vault-only"],
            env=a.env,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 0 and "in use" in done.stdout + done.stderr
    finally:
        subprocess.run(["pkill", "-P", str(holder.pid)])
        holder.kill()


def test_push_refused_once_is_tried_again(two, tmp_path: Path) -> None:
    a, _ = two
    hook = tmp_path / "github/hooks/pre-receive"
    hook.write_text(
        f"#!/bin/sh\n[ -e {tmp_path}/once ] || {{ touch {tmp_path}/once; exit 1; }}\n"
    )
    hook.chmod(0o755)
    a.write("x.md", "x")
    assert a.job() == 0 and "try 1 of 3" in a.out


def test_no_connection(two, alerts, tmp_path: Path) -> None:
    a, _ = two
    (tmp_path / "github").rename(tmp_path / "gone")
    a.write("x.md", "x")
    assert [a.job(t) for t in (1000, 4599)] == [1, 1] and alerts[0] == []
    assert a.job(4600) == 1 and a.git("ls-files", "x.md") == "x.md"
    (tmp_path / "gone").rename(tmp_path / "github")
    assert a.job(5000) == 0
    assert [t for t, _ in alerts[0]] == ["notes do not sync", "notes sync works again"]


def test_window_layout_alone_is_no_reason_to_commit(two) -> None:
    a, _ = two
    (a.vault / ".obsidian").mkdir()
    a.write(".obsidian/workspace.json", "1")
    before = a.git("rev-parse", "HEAD")
    assert a.job() == 0 and a.git("rev-parse", "HEAD") == before
    # A layout that was just written does not hold back a finished note.
    a.change(3, "real")
    os.utime(a.vault / "note.md", (time.time() - 600,) * 2)
    assert a.job(VAULT_SYNC_QUIET="2") == 0
    assert a.git("rev-parse", "HEAD") != before and a.git("status", "--porcelain") == ""


def test_alert_address_from_the_file(two, alerts) -> None:
    a, b = two
    folder = a.home / ".config/backup"
    folder.mkdir(parents=True)
    (folder / "alert-url").write_text(a.env.pop("VAULT_SYNC_URL") + "\n")
    a.change(5, "from a")
    b.change(5, "from b")
    assert b.job() == 0 and a.job() != 0
    assert len(alerts[0]) == 1
