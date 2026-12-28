"""dotfiles-sync and store-sync with two made-up machines, a made-up GitHub and a made-up alert server."""

import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).parents[1]
BIN = REPO / "local_bin/.local/bin"
JOB = REPO / "ansible/machines/roles/jobs/files/bin/store-sync"
STORES = {"open": ".password-store", "locked": ".password-store-locked"}


class Machine:
    def __init__(self, home: Path, url: str) -> None:
        self.home = home
        self.env = {
            "HOME": str(home), "PATH": f"{BIN}:/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "STORE_SYNC_URL": url,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
        }  # fmt: skip

    def git(self, repo: str, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", self.home / repo, *args], env=self.env, check=True, capture_output=True, text=True
        ).stdout.strip()

    def sync(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([BIN / "dotfiles-sync", *args], env=self.env, capture_output=True, text=True)

    def job(self, now: int) -> int:
        return subprocess.run([JOB], env=self.env | {"STORE_SYNC_NOW": str(now)}, capture_output=True).returncode

    def put(self, repo: str, name: str, data: bytes) -> None:
        """What `pass insert` does: write the file and commit it."""
        (self.home / repo / name).write_bytes(data)
        self.git(repo, "add", name)
        self.git(repo, "commit", "-qm", name)

    def read(self, repo: str, name: str) -> bytes:
        return (self.home / repo / name).read_bytes()


@pytest.fixture
def alerts():
    got: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            got.append(self.headers["Title"].split(": ")[1])
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    got_url = f"http://127.0.0.1:{server.server_port}/x"
    yield got, got_url
    server.shutdown()


@pytest.fixture
def two(tmp_path: Path, alerts):
    """Two machines that already have the same stores and dotfiles. b only follows the dotfiles."""
    a, b = (Machine(tmp_path / n, alerts[1]) for n in "ab")
    for m in (a, b):
        m.home.mkdir()
    for repo in (*STORES.values(), ".dotfiles"):
        remote = tmp_path / f"remote{repo}"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", remote], check=True)
        a.git(".", "clone", "-q", str(remote), repo)
        a.put(repo, ".gitattributes", b"*.gpg binary\n")
        a.put(repo, "one.gpg", b"first\n")
        a.git(repo, "push", "-q")
        b.git(".", "clone", "-q", str(remote), repo)
    b.git(".dotfiles", "config", "dotfiles.pullonly", "true")
    return a, b


@pytest.mark.parametrize("repo", STORES.values())
def test_change_reaches_the_other_machine(two, repo: str) -> None:
    a, b = two
    a.put(repo, "new.gpg", b"\x00\xff secret")
    assert a.sync("--pass-only").returncode == 0
    assert b.sync("--pass-only").returncode == 0
    assert b.read(repo, "new.gpg") == b"\x00\xff secret"


def test_different_passwords_changed_on_both(two) -> None:
    a, b = two
    repo = STORES["open"]
    a.put(repo, "a.gpg", b"a")
    b.put(repo, "b.gpg", b"b")
    for m in (a, b, a):
        assert m.sync("--pass-only").returncode == 0
    assert a.git(repo, "rev-parse", "HEAD") == b.git(repo, "rev-parse", "HEAD")
    assert (a.read(repo, "b.gpg"), b.read(repo, "a.gpg")) == (b"b", b"a")


def test_same_password_changed_on_both_leaves_the_store_working(two) -> None:
    a, b = two
    repo = STORES["open"]
    a.put(repo, "one.gpg", b"from a\n")
    b.put(repo, "one.gpg", b"from b\n")
    assert a.sync("--pass-only").returncode == 0
    for _ in range(2):
        assert b.sync("--pass-only").returncode != 0
        assert b.read(repo, "one.gpg") == b"from b\n"
        assert not (b.home / repo / ".git/MERGE_HEAD").exists()
        assert b.git(repo, "status", "--porcelain") == ""
    b.put(repo, "later.gpg", b"x")  # pass still works
    assert a.read(repo, "one.gpg") == b"from a\n"


def test_trouble_in_one_store_does_not_stop_the_other(two) -> None:
    a, b = two
    a.put(STORES["open"], "one.gpg", b"from a\n")
    b.put(STORES["open"], "one.gpg", b"from b\n")
    a.put(STORES["locked"], "new.gpg", b"n")
    a.sync("--pass-only")
    assert b.sync("--pass-only").returncode != 0
    assert b.read(STORES["locked"], "new.gpg") == b"n"


def test_closed_volume_is_skipped(two) -> None:
    a, b = two
    locked = b.home / STORES["locked"]
    locked.rename(b.home / "volume")
    locked.symlink_to(b.home / "closed")
    a.put(STORES["open"], "new.gpg", b"n")
    a.sync("--pass-only")
    result = b.sync("--pass-only")
    assert result.returncode == 0 and "closed - skipping" in result.stdout
    assert b.read(STORES["open"], "new.gpg") == b"n"
    locked.unlink()
    locked.symlink_to(b.home / "volume")  # opened again
    a.put(STORES["locked"], "new.gpg", b"n")
    a.sync("--pass-only")
    assert b.sync("--pass-only").returncode == 0
    assert b.read(STORES["locked"], "new.gpg") == b"n"


def test_follower_fetches_dotfiles_but_never_sends(two) -> None:
    a, b = two
    before = b.git(".dotfiles", "rev-parse", "HEAD")
    (b.home / ".dotfiles/junk").write_text("private")
    (b.home / ".dotfiles/one.gpg").write_text("changed by a program")
    assert b.sync("--dotfiles-only").returncode == 0
    assert b.git(".dotfiles", "rev-parse", "HEAD") == before
    a.put(".dotfiles", "news", b"n")
    a.git(".dotfiles", "push", "-q")
    assert b.sync("--dotfiles-only").returncode == 0
    assert b.read(".dotfiles", "news") == b"n"
    assert b.read(".dotfiles", "one.gpg") == b"changed by a program"
    assert b.git(".dotfiles", "rev-parse", "HEAD") == b.git(".dotfiles", "rev-parse", "origin/master")
    a.put(".dotfiles", "one.gpg", b"collides")
    a.git(".dotfiles", "push", "-q")
    assert b.sync("--dotfiles-only").returncode != 0
    assert b.read(".dotfiles", "one.gpg") == b"changed by a program"


def test_writer_still_commits_and_pushes_dotfiles(two) -> None:
    a, b = two
    (a.home / ".dotfiles/one.gpg").write_text("edited")
    assert a.sync("--dotfiles-only").returncode == 0
    assert b.sync("--dotfiles-only").returncode == 0
    assert b.read(".dotfiles", "one.gpg") == b"edited"


def test_alert_once_after_an_hour_and_once_when_it_works(two, alerts, tmp_path: Path) -> None:
    _, b = two
    remote = tmp_path / "remote.password-store"
    assert b.job(0) == 0
    remote.rename(tmp_path / "gone")
    assert [b.job(t) for t in (1000, 2000, 4599)] == [1, 1, 1] and alerts[0] == []
    assert [b.job(t) for t in (4600, 9000)] == [1, 1] and alerts[0] == ["sync does not work"]
    (tmp_path / "gone").rename(remote)
    assert [b.job(t) for t in (9900, 10800)] == [0, 0]
    assert alerts[0] == ["sync does not work", "sync works again"]


def test_short_outage_is_not_reported(two, alerts, tmp_path: Path) -> None:
    _, b = two
    remote = tmp_path / "remote.password-store"
    remote.rename(tmp_path / "gone")
    b.job(1000)
    (tmp_path / "gone").rename(remote)
    assert b.job(1900) == 0
    assert alerts[0] == []
