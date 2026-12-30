"""takeover with the real restic and backup-home, a made-up home folder and made-up databases."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

BIN = Path(__file__).parents[1] / "local_bin/.local/bin"


class Spare:
    """One home folder: first it plays the machine that breaks, then it is emptied and plays the spare."""

    def __init__(self, tmp: Path) -> None:
        self.home, self.fake, self.calls = tmp / "home", tmp / "bin", tmp / "calls"
        self.fake.mkdir()
        self.command("pg_dump", 'echo "-- dump" > "$3"')
        self.command("createdb", f'echo "createdb $2" >> "{self.calls}"')
        self.command("psql", f'[ "$1" = -Atlw ] && echo "old|x" || {{ echo "load $3" >> "{self.calls}"; }}')
        self.env = os.environ | {
            "HOME": str(self.home),
            "PATH": f"{self.fake}:{os.environ['PATH']}",
            "RESTIC_PASSWORD_COMMAND": "echo made-up",
        }
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
            self.env.pop(name, None)
        self.write("work/a/new.txt", "newest")
        self.write("notes/n.md", "note")
        self.write(".config/systemd/user/job.timer", "timer")
        self.write(".config/home-network/x", "other machine")
        self.config("repo", f"{self.home}/backup/pc")
        self.config("include", "# mine\nwork\nnotes\n.config/systemd/user\n.config/backup\n.config/home-network")
        self.config("databases", "new\nold")
        for command in ("init", "run"):
            subprocess.run([BIN / "backup-home", command, "pc"], env=self.env, check=True, capture_output=True)
        for name in ("work", "notes", ".config", ".local"):
            shutil.rmtree(self.home / name)
        self.write("work/a/new.txt", "old clone")
        self.write("work/only-here.txt", "x")
        self.write("notes/n.md", "live note")
        self.write(".config/home-network/x", "mine")

    def command(self, name: str, text: str) -> None:
        (self.fake / name).write_text(f"#!/bin/sh\n{text}\n")
        (self.fake / name).chmod(0o755)

    def write(self, path: str, text: str) -> None:
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def config(self, name: str, text: str) -> None:
        self.write(f".config/backup/pc/{name}", text + "\n")

    def read(self, path: str) -> str:
        return (self.home / path).read_text()

    def run(self, *args: str, answer: str = "yes") -> subprocess.CompletedProcess[str]:
        cmd = [BIN / "takeover", *args]
        return subprocess.run(cmd, env=self.env, input=answer + "\n", capture_output=True, text=True, check=False)


@pytest.fixture
def spare(tmp_path: Path) -> Spare:
    return Spare(tmp_path)


def test_takeover_and_undo(spare: Spare) -> None:
    done = spare.run("pc")
    assert done.returncode == 0, done.stderr
    assert spare.read("work/a/new.txt") == "newest"
    assert not (spare.home / "work/only-here.txt").exists()
    assert spare.read("before-takeover/work/only-here.txt") == "x"
    # What belongs to this machine or comes from git
    assert spare.read("notes/n.md") == "live note"
    assert spare.read(".config/home-network/x") == "mine"
    assert not (spare.home / ".config/systemd").exists()
    assert spare.calls.read_text() == "createdb new\nload new\n"
    assert "old: exists already" in done.stdout

    spare.write("work/a/later.txt", "made after")
    assert spare.run("pc", "undo").returncode == 0
    assert spare.read("work/a/new.txt") == "old clone"
    assert spare.read("after-takeover/work/a/later.txt") == "made after"
    assert spare.run("pc", "undo").returncode == 1


def test_asks_first(spare: Spare) -> None:
    assert spare.run("pc", answer="y").returncode == 1
    assert spare.read("work/a/new.txt") == "old clone"
    assert not (spare.home / "before-takeover").exists()


def test_goes_on_after_an_interruption(spare: Spare) -> None:
    (spare.fake / "restic").write_text(
        f'#!/bin/sh\ncase "$*" in *" restore "*) mkdir -p "{spare.home}/work"; echo half > "{spare.home}/work/half"; exit 1;; esac\n'
        f'exec "{shutil.which("restic")}" "$@"\n'
    )
    (spare.fake / "restic").chmod(0o755)
    assert spare.run("pc").returncode == 1
    (spare.fake / "restic").unlink()
    assert spare.run("pc").returncode == 0
    assert spare.read("work/a/new.txt") == "newest"
    assert spare.read("before-takeover/work/a/new.txt") == "old clone"
    assert "work: done before" in spare.run("pc").stdout


def test_try_touches_nothing_else(spare: Spare) -> None:
    goal = spare.home / "try"
    assert spare.run("pc", "--try", str(goal)).returncode == 0
    assert (goal / "work/a/new.txt").read_text() == "newest"
    assert spare.read("work/a/new.txt") == "old clone"
    assert not spare.calls.exists()
    assert spare.run("pc", "--try", str(goal)).returncode == 1


def test_locked_password_says_what_to_do(spare: Spare) -> None:
    spare.env["RESTIC_PASSWORD_COMMAND"] = "false"
    done = spare.run("pc")
    assert done.returncode == 1
    assert "Is 'pass' unlocked?" in done.stderr


def test_a_lock_left_by_the_dead_machine(spare: Spare) -> None:
    (spare.home / "backup/pc/locks").chmod(0o500)
    assert spare.run("pc").returncode == 0
    (spare.home / "backup/pc/locks").chmod(0o700)
