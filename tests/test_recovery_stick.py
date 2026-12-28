"""recovery-stick, tested with made-up keys only (own GPG folder, own store, a folder instead of a stick)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "local_bin/.local/bin/recovery-stick"
PINENTRY = """#!/bin/bash
echo "OK ready"
while read -r c _; do case $c in
  GETPIN) echo "D $(cat "{pw}")"; echo OK;; BYE) echo OK; exit;; *) echo OK;;
esac; done
"""


class Box:
    def __init__(self, root: Path, passphrase: str) -> None:
        self.root, self.stick, self.store = root, root / "stick", root / "store"
        self.home, self.pw = root / "gnupg", root / "typed"
        for d in (self.stick, self.home):
            d.mkdir(mode=0o700)
        self.pw.write_text(passphrase)
        pin = root / "pinentry"
        pin.write_text(PINENTRY.replace("{pw}", str(self.pw)))
        pin.chmod(0o755)
        (self.home / "gpg-agent.conf").write_text(f"pinentry-program {pin}\n")
        self.env = os.environ | {
            "GNUPGHOME": str(self.home),
            "PASSWORD_STORE_DIR": str(self.store),
            "PASSWORD_STORE_LOCKED_DIR": str(root / "no-locked-store"),
            "RECOVERY_STICK_ANY_DIR": "1",
        }
        loop = ["--batch", "--quiet", "--pinentry-mode", "loopback"]
        self.sh("gpg", *loop, "--passphrase", passphrase, "--quick-gen-key", "made-up", "default", "default", "never")
        self.sh("pass", "init", "made-up")
        for name in ("a/one", "b/two"):
            self.sh("pass", "insert", "-e", name, stdin=f"dummy-{name}\n")

    def sh(self, *cmd: str, stdin: str = "") -> None:
        subprocess.run(cmd, env=self.env, input=stdin, text=True, check=True, capture_output=True)

    def run(self, *args: str) -> tuple[int, str]:
        r = subprocess.run([str(SCRIPT), *args], env=self.env, text=True, capture_output=True, timeout=60, check=False)
        return r.returncode, r.stdout + r.stderr


def make(passphrase: str) -> Iterator[Box]:
    root = Path(tempfile.mkdtemp(prefix="rs.", dir="/dev/shm"))  # short path: GPG sockets have a length limit
    box = Box(root, passphrase)
    yield box
    subprocess.run(["gpgconf", "--kill", "all"], env=box.env, capture_output=True, check=False)
    shutil.rmtree(root)


@pytest.fixture
def box() -> Iterator[Box]:
    yield from make("made-up-passphrase")


@pytest.fixture
def open_box() -> Iterator[Box]:
    yield from make("")


def test_write_then_open_without_the_original(box: Box) -> None:
    header = box.root / "x-luks-header.img"
    header.write_bytes(b"dummy")
    code, out = box.run("write", str(box.stick), "--extra", str(header))
    assert code == 0, out
    assert "all 2 passwords open" in out
    assert (box.stick / "recovery" / header.name).exists()
    shutil.rmtree(box.store)
    subprocess.run(["gpgconf", "--kill", "all"], env=box.env, check=False)
    shutil.rmtree(box.home / "private-keys-v1.d")
    code, out = box.run("test", str(box.stick))
    assert code == 0 and "all 2 passwords open" in out, out


def test_stick_has_no_readable_secret(box: Box) -> None:
    assert box.run("write", str(box.stick))[0] == 0
    data = b"".join(p.read_bytes() for p in box.stick.rglob("*") if p.is_file())
    assert b"dummy-a/one" not in data and b"made-up-passphrase" not in data


def test_wrong_passphrase_fails(box: Box) -> None:
    assert box.run("write", str(box.stick))[0] == 0
    box.pw.write_text("wrong")
    code, out = box.run("test", str(box.stick))
    assert code != 0 and "did not open" in out


def test_damaged_file_fails(box: Box) -> None:
    assert box.run("write", str(box.stick))[0] == 0
    tar = box.stick / "recovery/password-store.tar"
    raw = bytearray(tar.read_bytes())
    raw[len(raw) // 2] ^= 1
    tar.write_bytes(raw)
    code, out = box.run("test", str(box.stick))
    assert code != 0 and "damaged" in out


def test_failed_update_keeps_the_working_copy(box: Box) -> None:
    assert box.run("write", str(box.stick))[0] == 0
    before = (box.stick / "recovery/SHA256SUMS").read_text()
    (box.store / "a/broken.gpg").write_text("not encrypted data")
    assert box.run("write", str(box.stick))[0] != 0
    assert (box.stick / "recovery/SHA256SUMS").read_text() == before


def test_update_keeps_the_previous_copy(box: Box) -> None:
    for _ in range(2):
        assert box.run("write", str(box.stick))[0] == 0
    assert sorted(p.name for p in box.stick.iterdir()) == ["recovery", "recovery.old"]


def test_unencrypted_file_in_store_is_refused(box: Box) -> None:
    (box.store / "notes.txt").write_text("plain")
    code, out = box.run("write", str(box.stick))
    assert code != 0 and "not encrypted" in out and not list(box.stick.iterdir())


def test_key_without_passphrase_is_refused_and_removed(open_box: Box) -> None:
    code, out = open_box.run("write", str(open_box.stick))
    assert code != 0 and "no passphrase" in out, out
    assert not list(open_box.stick.iterdir())


def test_ordinary_folder_is_refused(box: Box) -> None:
    del box.env["RECOVERY_STICK_ANY_DIR"]
    code, out = box.run("write", str(box.stick))
    assert code != 0 and "not a mounted stick" in out


def test_nothing_is_left_in_memory(box: Box) -> None:
    run = Path(os.environ.get("XDG_RUNTIME_DIR", "/dev/shm"))
    assert box.run("write", str(box.stick))[0] == 0
    assert not list(run.glob("recovery.*"))


@pytest.fixture
def two(box: Box) -> Iterator[Box]:
    """The same, with a locked store that has another key and another passphrase."""
    for other in make("another-passphrase"):
        box.env |= {"PASSWORD_STORE_LOCKED_DIR": str(other.store), "GNUPGHOME_LOCKED": str(other.home)}
        yield box


def test_locked_store_goes_along(two: Box) -> None:
    code, out = two.run("write", str(two.stick))
    assert code == 0 and "all 2 passwords open" in out and "all 2 locked passwords open" in out, out


def test_damage_in_the_locked_store_is_noticed(two: Box) -> None:
    (Path(two.env["PASSWORD_STORE_LOCKED_DIR"]) / "a/broken.gpg").write_text("not encrypted data")
    code, out = two.run("write", str(two.stick))
    assert code != 0 and "1 of 3 locked passwords did not open" in out, out
    assert not (two.stick / "recovery").exists()
