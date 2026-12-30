"""daily-watch with made-up repositories, systemd answers and alert server."""

import json
import os
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "local_bin/.local/bin/daily-watch"
DAY = 86400


class Machine:
    def __init__(self, tmp: Path) -> None:
        self.home, self.now, self.alerts, self.screen = tmp / "home", int(time.time()), [], tmp / "screen"
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.home.mkdir()
        machine = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                machine.alerts.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port
        self.config("backup/alert-url", f"http://127.0.0.1:{self.port}/t")
        self.command("notify-send", f'echo "$*" >> "{self.screen}"')
        self.command(
            "systemctl",
            f'[ "$2" = show ] && {{ cat "{tmp}/state-$5" 2>/dev/null || echo inactive; }} || cat "{tmp}/timers"',
        )
        self.command("journalctl", f'cat "{tmp}/worked-$3" 2>/dev/null || true')
        self.command("tailscale", "exit 1")
        self.tmp, self.online = tmp, f"127.0.0.1:{self.port}"

    def command(self, name: str, text: str) -> None:
        (self.bin / name).write_text(f"#!/bin/sh\n{text}\n")
        (self.bin / name).chmod(0o755)

    def config(self, name: str, text: str) -> None:
        file = self.home / ".config" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text + "\n")

    def job(self, name: str, *, worked: float | None, every: float = 0.01, on: bool = True) -> None:
        """A job that ended well so many days ago. None: never."""
        timers = json.loads((self.tmp / "timers").read_text()) if (self.tmp / "timers").exists() else []
        timers = [t for t in timers if t["unit"] != f"{name}.timer"]
        last = self.now * 1_000_000
        row = {"unit": f"{name}.timer", "last": last, "next": int(last + every * DAY * 1_000_000) if on else None}
        (self.tmp / "timers").write_text(json.dumps([*timers, row]))
        (self.tmp / f"state-{name}.timer").write_text("active" if on else "inactive")
        if worked is not None:
            stamp = str(int((self.now - worked * DAY) * 1_000_000))
            (self.tmp / f"worked-{name}").write_text(json.dumps({"__REALTIME_TIMESTAMP": stamp}) + "\n")

    def git(self, repo: Path, *args: str, days: float = 0) -> str:
        when = f"{int(self.now - days * DAY)} +0000"
        env = os.environ | {"GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when, "GIT_CONFIG_GLOBAL": "/dev/null"}
        cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args]
        return subprocess.run(cmd, env=env, check=True, capture_output=True, text=True).stdout

    def repo(self, name: str, *, server: bool = True) -> Path:
        repo = self.home / name
        repo.mkdir(parents=True)
        self.git(repo, "init", "-qb", "main")
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "first", days=9)
        if server:
            bare = self.tmp / "servers" / name
            self.git(repo, "clone", "-q", "--bare", ".", str(bare))
            self.git(repo, "remote", "add", "origin", f"file://localhost{bare}")
            self.git(repo, "fetch", "-q")
        return repo

    def file(self, path: Path, *, days: float) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        os.utime(path, (self.now - days * DAY,) * 2)

    def run(self, kind: str, *args: str, later: float = 0) -> str:
        """The new alert, if any."""
        before = len(self.alerts)
        env = os.environ | {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "STATE_DIRECTORY": str(self.tmp / "state"),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "DAILY_WATCH_NOW": str(int(self.now + later * DAY)),
            "DAILY_WATCH_PAUSE": "0",
            "DAILY_WATCH_ONLINE": self.online,
            "DAILY_WATCH_SSH_PORT": str(self.port),
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        done = subprocess.run([SCRIPT, kind, *args], env=env, capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stderr
        return done.stdout if args else "".join(self.alerts[before:])


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    m = Machine(tmp_path)
    m.job("fetcher", worked=0.1)
    m.config("daily-watch/jobs", "fetcher")
    return m


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_quiet_when_all_is_well(machine: Machine) -> None:
    machine.repo("work/a")
    machine.file(machine.home / "backup/pc/snapshots/1", days=0.5)
    assert machine.run("server") == ""
    assert machine.run("work") == ""
    assert machine.run("work", "--print") == "all is well\n"


def test_old_backup(machine: Machine) -> None:
    snapshots = machine.home / "backup/no-such-machine.invalid/snapshots"
    machine.file(snapshots / "1", days=30)
    machine.file(snapshots / "2", days=2)
    assert machine.run("server") == ""  # off for a weekend
    assert "No backup of no-such-machine" in machine.run("server", later=2)
    assert machine.run("server", later=3) == ""  # said once
    assert "No backup of" in machine.run("server", later=9)  # and again after a week
    machine.file(snapshots / "3", days=-9)
    assert machine.run("server", later=9.1) == ""


def test_old_backup_of_a_machine_that_is_on(machine: Machine) -> None:
    machine.file(machine.home / "backup/no-such-machine.invalid/snapshots/1", days=1.5)
    assert machine.run("server") == ""
    machine.command("tailscale", '[ "$3" = no-such-machine.invalid ] && echo 127.0.0.1')
    assert "no-such-machine.invalid is on, but its last backup is from" in machine.run("server")


def test_empty_backup_place(machine: Machine) -> None:
    (machine.home / "backup/pc/snapshots").mkdir(parents=True)
    assert "pc has no backup" in machine.run("server")


def test_failing_job(machine: Machine) -> None:
    machine.job("fetcher", worked=3)
    assert "fetcher has not worked for 3 days" in machine.run("server")
    assert machine.run("server", later=1) == ""
    machine.job("fetcher", worked=0)
    assert machine.run("server", later=1) == ""


def test_weekly_job_is_not_late_after_a_day(machine: Machine) -> None:
    machine.job("fetcher", worked=6, every=7)
    assert machine.run("server") == ""


def test_job_that_never_worked(machine: Machine) -> None:
    machine.job("new", worked=None)
    machine.config("daily-watch/jobs", "new")
    assert machine.run("server") == ""
    assert "new has not worked" in machine.run("server", later=2)


def test_timer_that_is_off_or_gone(machine: Machine) -> None:
    machine.job("fetcher", worked=0, on=False)
    machine.config("daily-watch/jobs", "fetcher\nmissing")
    text = machine.run("server")
    assert "timer of fetcher is off" in text
    assert "timer of missing is off" in text


def test_timer_of_a_job_that_runs_now_is_not_off(machine: Machine) -> None:
    timers = json.loads((machine.tmp / "timers").read_text())
    (machine.tmp / "timers").write_text(json.dumps([timers[0] | {"next": None}]))
    assert machine.run("server") == ""


def test_git_server_that_needs_the_vpn(machine: Machine) -> None:
    repo = machine.repo("work/a")
    machine.git(repo, "remote", "set-url", "origin", "git@no-such-server.invalid:a.git")
    machine.job("fetcher", worked=-8)
    assert machine.run("server") == ""
    assert machine.run("server", later=5) == ""


def test_git_server_out_of_reach(machine: Machine) -> None:
    machine.repo("work/a")
    broken = machine.repo("work/b")
    machine.git(broken, "remote", "set-url", "origin", "file://localhost/nowhere")
    machine.job("fetcher", worked=-8)
    assert machine.run("server") == ""
    assert machine.run("server", later=5) == ""  # one of its clones could be fetched
    machine.git(machine.home / "work/a", "remote", "set-url", "origin", "file://localhost/nowhere")
    assert machine.run("server", later=6) == ""
    assert "Nothing could be fetched from localhost for 3 days" in machine.run("server", later=8)


def test_fetching_changes_no_branch_or_file(machine: Machine) -> None:
    repo = machine.repo("work/a")
    head = machine.git(repo, "rev-parse", "HEAD")
    other = machine.tmp / "other"
    machine.git(repo, "clone", "-q", str(machine.tmp / "servers/work/a"), str(other))
    machine.git(other, "commit", "-q", "--allow-empty", "-m", "new")
    machine.git(other, "push", "-q")
    machine.run("server")
    assert machine.git(repo, "rev-parse", "HEAD") == head
    assert machine.git(repo, "rev-list", "--count", "HEAD..origin/main") == "1\n"


def test_work_over_a_day_old(machine: Machine) -> None:
    machine.config("backup/pc/include", "work")
    repo = machine.repo("work/a")
    machine.git(repo, "commit", "-q", "--allow-empty", "-m", "fresh")
    machine.file(repo / "fresh.txt", days=0.2)
    assert machine.run("work") == ""
    machine.git(repo, "commit", "-q", "--allow-empty", "-m", "old", days=2)
    machine.file(repo / "old þæö.txt", days=2)
    text = machine.run("work")
    assert "In the backup, but over a day old and not on the git server: work/a (1 commits, 1 files)." in text
    machine.git(repo, "commit", "-q", "--allow-empty", "-m", "one more", days=2)
    assert machine.run("work", later=1) == ""  # the same repository, already said
    machine.git(repo, "add", "-A")
    machine.git(repo, "commit", "-qm", "all")
    machine.git(repo, "push", "-q", "origin", "main")
    machine.git(repo, "fetch", "-q")
    assert machine.run("work", "--print") == "all is well\n"


def test_worktrees_count_once_with_their_repository(machine: Machine) -> None:
    machine.config("backup/pc/include", "work")
    repo = machine.repo("work/a")
    machine.git(repo, "worktree", "add", "-q", "-b", "side", str(machine.home / "work/a-side"))
    machine.git(machine.home / "work/a-side", "commit", "-q", "--allow-empty", "-m", "old", days=2)
    machine.file(machine.home / "work/a-side/new.txt", days=2)
    assert "server: work/a (1 commits, 1 files)." in machine.run("work")


def test_most_commits_come_first(machine: Machine) -> None:
    machine.config("backup/pc/include", "work")
    for number, name in enumerate("abcdefgh"):
        repo = machine.repo(f"work/{name}")
        for _ in range(number + 1):
            machine.git(repo, "commit", "-q", "--allow-empty", "-m", "old", days=2)
    text = machine.run("work")
    assert "server: work/h (8 commits), work/g (7 commits)" in text
    assert "work/c (3 commits) and 2 more.\nSee all" in text


def test_work_outside_the_backup(machine: Machine) -> None:
    machine.config("backup/pc/include", "safe")
    machine.repo("local", server=False)
    machine.repo("safe/local", server=False)
    text = machine.run("work")
    assert "NOT in the backup and on no server: local (1 commits)." in text
    assert "safe" not in text


def test_ignored_folders(machine: Machine) -> None:
    machine.repo("old/x/local", server=False)
    machine.config("daily-watch/ignore", "# done\nold")
    assert machine.run("work") == ""


def test_repository_git_cannot_read(machine: Machine) -> None:
    (machine.home / "x").mkdir()
    (machine.home / "x/.git").write_text("gitdir: /nowhere")
    assert "Not checked: x: git cannot read it" in machine.run("work")


def test_server_is_off(machine: Machine) -> None:
    machine.config("backup/alert-url", f"http://127.0.0.1:{closed_port()}/t")
    machine.run("work")
    assert "The home server does not answer" in machine.screen.read_text()


def test_no_network_says_nothing(machine: Machine) -> None:
    machine.config("backup/alert-url", f"http://127.0.0.1:{closed_port()}/t")
    machine.online = f"127.0.0.1:{closed_port()}"
    machine.run("work")
    assert not machine.screen.exists()


def test_one_broken_check_does_not_stop_the_others(machine: Machine) -> None:
    (machine.home / "backup/pc/snapshots").mkdir(parents=True)
    (machine.tmp / "timers").write_text("not json")
    text = machine.run("server")
    assert "pc has no backup" in text
    assert "The check 'jobs' does not work" in text


def test_nothing_is_remembered_when_nobody_could_be_told(machine: Machine) -> None:
    machine.job("fetcher", worked=3)
    good = (machine.home / ".config/backup/alert-url").read_text()
    machine.config("backup/alert-url", f"http://127.0.0.1:{closed_port()}/t")
    machine.command("notify-send", "exit 1")
    with pytest.raises(AssertionError):
        machine.run("server")
    machine.config("backup/alert-url", good)
    assert "fetcher has not worked" in machine.run("server")
