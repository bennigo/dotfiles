"""mail-fetch with made-up pass, mbsync, notmuch and curl: when it runs, when it tells the phone, and that it never asks."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "ansible/machines/roles/jobs/files/bin/mail-fetch"
FAKE = '#!/bin/sh\necho "{0} $*" >> "$HOME/calls"\n{1}[ ! -e "$HOME/{0}-fails" ]\n'


@pytest.fixture
def home(tmp_path: Path) -> Path:
    (tmp_path / "bin").mkdir()
    for name in ("pass", "mbsync", "notmuch", "curl"):
        extra = 'echo "$PASSWORD_STORE_GPG_OPTS" > "$HOME/gpg-opts"\n' if name == "pass" else ""
        prog = tmp_path / "bin" / name
        prog.write_text(FAKE.format(name, extra))
        prog.chmod(0o755)
    (tmp_path / ".mbsyncrc").write_text('Sync Pull\nPassCmd "pass show email/a@b.is | head -n 1"\n')
    return tmp_path


def run(home: Path, now: int) -> tuple[int, str]:
    (home / "calls").unlink(missing_ok=True)
    env = {"HOME": str(home), "PATH": f"{home}/bin:{os.environ['PATH']}", "MAIL_FETCH_NOW": str(now)}
    code = subprocess.run([SCRIPT], env=env, capture_output=True, timeout=20).returncode
    return code, (home / "calls").read_text()


def test_fetches_and_indexes_quietly(home: Path) -> None:
    code, calls = run(home, 1000)
    assert code == 0
    assert [c.split()[0] for c in calls.splitlines()] == ["pass", "mbsync", "notmuch"]
    assert "pass show email/a@b.is" in calls
    assert "--pinentry-mode error" in (home / "gpg-opts").read_text()


def test_locked_store_is_reported_once_and_nothing_is_fetched(home: Path) -> None:
    (home / "pass-fails").touch()
    code, calls = run(home, 1000)
    assert code == 1 and "curl" in calls and "locked" in calls and "mbsync" not in calls
    assert "curl" not in run(home, 1600)[1]
    (home / "pass-fails").unlink()
    code, calls = run(home, 2200)
    assert code == 0 and "works again" in calls
    assert "curl" not in run(home, 2800)[1]


def test_failed_fetch_is_reported_after_six_hours_and_still_indexed(home: Path) -> None:
    (home / "mbsync-fails").touch()
    code, calls = run(home, 1000)
    assert code == 1 and "curl" not in calls and "notmuch" in calls
    assert "curl" not in run(home, 1000 + 21599)[1]
    assert "curl" in run(home, 1000 + 21600)[1]
    assert "curl" not in run(home, 1000 + 22200)[1]


def test_message_that_could_not_be_sent_is_tried_again(home: Path) -> None:
    (home / "pass-fails").touch()
    (home / "curl-fails").touch()
    run(home, 1000)
    (home / "curl-fails").unlink()
    assert "curl" in run(home, 1600)[1]
