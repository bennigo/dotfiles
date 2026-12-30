"""backup-home with the real restic, made-up files and a made-up home folder."""

import os
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "local_bin/.local/bin/backup-home"


class Home:
    def __init__(self, tmp: Path) -> None:
        self.home, self.repo, self.alerts = tmp / "home", tmp / "repo", tmp / "alerts"
        fake = tmp / "bin"
        fake.mkdir()
        (fake / "notify-send").write_text(f'#!/bin/sh\necho "$*" >> "{self.alerts}"\n')
        (fake / "notify-send").chmod(0o755)
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{fake}:{os.environ['PATH']}",
            "RESTIC_PASSWORD_COMMAND": "echo made-up",
            "TZ": "Atlantic/Reykjavik",
        }
        self.write("docs/a.txt", "one")
        self.write("docs/skjöl með bili/þ [1]*.txt", "two")
        self.write("docs/junk/big.tmp", "junk")
        self.write(".local/share/ki-idkendur/p.csv", "secret")
        self.config("repo", str(self.repo))
        self.config("include", "# comment\ndocs\n.local/share")
        self.config("exclude", "junk")

    def write(self, path: str, text: str) -> Path:
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return file

    def config(self, name: str, text: str) -> None:
        self.write(f".config/backup/t/{name}", text + "\n")

    def run(self, command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [SCRIPT, command, "t"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def restic(self, *args: str) -> str:
        env = self.env | {"RESTIC_REPOSITORY": str(self.repo)}
        return subprocess.run(
            ["restic", *args], env=env, capture_output=True, text=True, check=True
        ).stdout

    def told(self) -> str:
        return self.alerts.read_text() if self.alerts.exists() else ""


@pytest.fixture
def home(tmp_path: Path) -> Home:
    return Home(tmp_path)


def test_save_and_restore(home: Home, tmp_path: Path) -> None:
    assert home.run("init").returncode == 0
    assert home.run("run").returncode == 0
    checked = home.run("check")
    assert checked.returncode == 0, checked.stderr
    assert "2 random files opened" in checked.stdout
    home.restic("restore", "latest", "--target", str(tmp_path / "back"))
    back = tmp_path / "back" / home.home.relative_to("/")
    files = {str(p.relative_to(back)) for p in back.rglob("*") if p.is_file()}
    assert files == {"docs/a.txt", "docs/skjöl með bili/þ [1]*.txt"}
    assert (back / "docs/a.txt").read_text() == "one"
    assert home.told() == ""


def test_older_version_can_be_restored(home: Home) -> None:
    home.run("init")
    home.run("run")
    file = home.write("docs/a.txt", "overwritten by mistake")
    home.run("run")
    first = home.restic("snapshots", "--json").split('"short_id":"')[1][:8]
    assert home.restic("dump", first, str(file)) == "one"


def test_athletes_data_is_refused(home: Home) -> None:
    home.config("include", ".local/share/ki-idkendur")
    assert home.run("run").returncode == 1
    (home.home / "innocent").symlink_to(home.home / ".local/share/ki-idkendur")
    home.config("include", "innocent")
    assert home.run("run").returncode == 1
    assert "must never" in home.told()


def test_list_writes_nothing(home: Home) -> None:
    home.run("init")
    result = home.run("list")
    assert result.returncode == 0
    assert "Would add" in result.stdout
    assert '"short_id"' not in home.restic("snapshots", "--json")


def test_damaged_backup_is_noticed(home: Home) -> None:
    home.run("init")
    home.run("run")
    pack = next(p for p in (home.repo / "data").rglob("*") if p.is_file())
    pack.chmod(0o600)
    pack.write_bytes(b"x" * pack.stat().st_size)
    assert home.run("check").returncode == 1
    assert "Backup problem" in home.told()


def age(home: Home, stamp: str, hours: float) -> None:
    then = time.time() - hours * 3600
    os.utime(home.home / f".local/state/backup/t.{stamp}", (then, then))


def test_missing_folder_is_reported_once_and_the_rest_is_saved(home: Home) -> None:
    home.run("init")
    home.config("include", "docs\ngone")
    assert [home.run("run").returncode for _ in range(2)] == [0, 0]
    assert home.told().count("gone is in the list but does not exist") == 1
    assert "a.txt" in home.restic("ls", "latest")


def test_no_backup_is_reported_once_when_it_is_late(home: Home) -> None:
    assert home.run("run").returncode == 75
    assert home.told() == ""
    home.run("init")
    assert home.run("run").returncode == 0
    away = home.repo.rename(home.repo.with_name("away"))
    assert home.run("run").returncode == 75
    age(home, "ok", 40)
    assert home.run("run").returncode == 75
    assert home.told() == ""  # just woke up: too early to say
    age(home, "failing", 3)
    assert [home.run("run").returncode for _ in range(2)] == [75, 75]
    assert home.told().count("No backup for 40 hours") == 1
    away.rename(home.repo)
    assert home.run("run").returncode == 0
    assert home.told().count("works again") == 1


def test_unreadable_file_is_reported(home: Home) -> None:
    home.run("init")
    home.write("docs/locked", "x").chmod(0)
    assert home.run("run").returncode == 0
    assert "could not be read" in home.told()


def test_alert_goes_to_the_screen_when_the_phone_cannot_be_reached(home: Home) -> None:
    home.run("init")
    home.write(".config/backup/alert-url", "http://127.0.0.1:9/x")
    home.config("include", "docs\ngone")
    home.run("run")
    assert "does not exist" in home.told()


def test_only_what_git_knows_and_changed_lists_make_one_history(home: Home) -> None:
    home.run("init")
    home.run("run")
    repo = home.home / "data"
    home.write("data/.gitignore", "*.raw\n")
    home.write("data/x.raw", "large")
    home.write("data/new þ.py", "not committed")
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    home.write("data/gone.py", "x")
    subprocess.run([*git, "add", "gone.py"], check=True)
    (repo / "gone.py").unlink()
    home.config("git-only", "data")
    assert home.run("run").returncode == 0
    saved = home.restic("ls", "latest")
    assert "new þ.py" in saved and "data/.git/HEAD" in saved and "x.raw" not in saved
    assert home.told() == ""
    assert home.run("check").returncode == 0
    assert '"parent"' in home.restic("snapshots", "--json", "latest")


def fake_postgres(home: Home, dump: str) -> None:
    fake = Path(home.env["PATH"].split(":")[0]) / "pg_dump"
    fake.write_text(f"#!/bin/sh\n{dump}\n")
    fake.chmod(0o755)


def test_database_is_dumped_and_a_failed_dump_is_reported(home: Home) -> None:
    home.run("init")
    home.config("databases", "health")
    fake_postgres(home, 'echo rows > "$3"')
    assert home.run("run").returncode == 0
    assert "health.sql" in home.restic("ls", "latest") and home.told() == ""
    dump = home.home / ".local/share/backup-dumps/health.sql"
    assert dump.stat().st_mode & 0o077 == 0
    fake_postgres(home, 'echo half > "$3"; exit 1')
    assert home.run("run").returncode == 0
    assert "health could not be dumped" in home.told() and dump.read_text() == "rows\n"


def test_disk_not_plugged_in(home: Home, tmp_path: Path) -> None:
    home.config("drive", str(tmp_path / "disk"))
    assert home.run("run").returncode == 0
    assert home.told() == ""
    old = time.time() - 20 * 86400
    os.utime(home.home / ".local/state/backup/t.waiting", (old, old))
    home.run("run")
    home.run("run")
    assert home.told().count("no backup for 20 days") == 1
    assert not home.repo.exists()
