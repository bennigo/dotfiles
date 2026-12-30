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
        self.home, self.fake = tmp / "home", tmp / "bin"
        self.fake.mkdir()
        self.command("pg_dump", 'echo "-- dump" > "$3"')
        # Databases are files in one folder
        self.db = tmp / "db"
        self.db.mkdir()
        self.command("createdb", f'echo empty > "{self.db}/$2"')
        self.command("dropdb", f'rm "{self.db}/$2"')
        self.command(
            "psql",
            f'cd "{self.db}"; case "$1$4" in -Atlw) for d in *; do echo "$d|x"; done;; '
            '*-c) set -- $(echo "$5" | tr -d \'"\'); mv "$3" "$6";; '
            '*) [ -e ../fail ] && { echo broke >&2; exit 2; }; echo loaded > "$3";; esac',
        )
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
        self.config("databases", "new\nsecond")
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

    def databases(self) -> dict[str, str]:
        return {file.name: file.read_text().strip() for file in self.db.iterdir()}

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
    assert spare.databases() == {"new": "loaded", "second": "loaded"}
    assert done.stdout.endswith("Ready.\n")

    again = spare.run("pc")
    assert again.returncode == 1
    assert "already finished" in again.stderr
    assert "Ready." not in again.stdout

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


def test_try_touches_nothing_else(spare: Spare) -> None:
    goal = spare.home / "try"
    assert spare.run("pc", "--try", str(goal)).returncode == 0
    assert (goal / "work/a/new.txt").read_text() == "newest"
    assert spare.read("work/a/new.txt") == "old clone"
    assert not spare.databases()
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


def test_a_newer_takeover_after_the_old_one_is_moved_away(spare: Spare) -> None:
    assert spare.run("pc").returncode == 0
    spare.write("work/a/new.txt", "work since then")
    (spare.home / "before-takeover").rename(spare.home / "before-1")
    for name in ("new", "second"):
        (spare.db / name).unlink()
    assert spare.run("pc").returncode == 0
    assert spare.read("work/a/new.txt") == "newest"
    assert spare.read("before-takeover/work/a/new.txt") == "work since then"


def test_a_database_that_was_there_is_not_called_ready(spare: Spare) -> None:
    (spare.db / "new").write_text("mine")
    done = spare.run("pc")
    assert done.returncode == 1
    assert "NOT loaded: new" in done.stdout
    assert "Ready." not in done.stdout
    assert spare.databases() == {"new": "mine", "second": "loaded"}


def test_a_half_loaded_database_is_loaded_again(spare: Spare) -> None:
    fail = spare.db.parent / "fail"
    fail.touch()
    done = spare.run("pc")
    assert done.returncode == 1
    assert set(spare.databases()) == {"new_takeover_half", "second_takeover_half"}
    fail.unlink()
    done = spare.run("pc")
    assert "work: done before" in done.stdout
    assert done.returncode == 0
    assert spare.databases() == {"new": "loaded", "second": "loaded"}
