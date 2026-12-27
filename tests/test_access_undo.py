"""access-undo on a made-up /etc, with made-up system commands."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "ansible/machines/roles/access/files/access-undo"
OLD = {
    "etc/ssh/sshd_config.d/a.conf": "old ssh",
    "etc/ufw/ufw.conf": "ENABLED=no\n",
    "etc/ufw/user.rules": "old rules",
    "etc/default/ufw": "old policy",
    "etc/netplan/00.yaml": "old net",
}


class Machine:
    def __init__(self, tmp: Path) -> None:
        self.root, self.log = tmp / "root", tmp / "log"
        fake = tmp / "bin"
        fake.mkdir()
        for name in ("systemctl", "ufw", "netplan"):
            (fake / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.log}"\n')
            (fake / name).chmod(0o755)
        self.env = os.environ | {
            "PATH": f"{fake}:{os.environ['PATH']}",
            "ACCESS_UNDO_ROOT": str(self.root),
        }
        for path, text in OLD.items():
            self.write(path, text)
        (self.root / "etc/systemd/system").mkdir(parents=True)

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def run(self, *args: str) -> int:
        return subprocess.run(
            [SCRIPT, *args], env=self.env, capture_output=True, check=False
        ).returncode

    def settings(self) -> dict[str, str]:
        files = (p for p in (self.root / "etc").rglob("*") if p.is_file())
        found = {str(p.relative_to(self.root)): p.read_text() for p in files}
        return {k: v for k, v in found.items() if "systemd" not in k}

    def change(self) -> None:
        self.write("etc/ssh/sshd_config.d/a.conf", "new ssh")
        self.write("etc/ssh/sshd_config.d/b.conf", "new file")
        self.write("etc/ufw/ufw.conf", "ENABLED=yes\n")
        self.write("etc/netplan/60.yaml", "new net")


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def test_undo_puts_everything_back(machine: Machine) -> None:
    assert machine.run("arm", "15") == 0
    machine.change()
    assert machine.run("undo") == 0
    assert machine.settings() == OLD
    log = machine.log.read_text()
    assert "ufw --force disable" in log
    assert "netplan apply" in log
    assert "ufw reload" not in log
    assert not (machine.root / "etc/systemd/system/access-undo.timer").exists()


def test_undo_loads_the_old_rules_when_the_firewall_was_on(machine: Machine) -> None:
    machine.write("etc/ufw/ufw.conf", "ENABLED=yes\n")
    machine.run("arm", "15")
    machine.write("etc/ufw/user.rules", "new rules")
    assert machine.run("undo") == 0
    assert (machine.root / "etc/ufw/user.rules").read_text() == "old rules"
    log = machine.log.read_text()
    assert "ufw --force enable\nufw reload" in log
    assert "netplan apply" not in log


def test_keep_leaves_the_new_settings(machine: Machine) -> None:
    machine.run("arm", "15")
    machine.change()
    new = machine.settings()
    assert machine.run("keep") == 0
    assert machine.settings() == new
    assert machine.run("undo") != 0
    assert machine.settings() == new


def test_second_change_goes_back_to_the_confirmed_settings(machine: Machine) -> None:
    machine.run("arm", "15")
    machine.change()
    machine.run("arm", "15")
    machine.run("undo")
    assert machine.settings() == OLD


def test_timer_has_a_fixed_time_and_survives_a_restart(machine: Machine) -> None:
    machine.run("arm", "15")
    timer = (machine.root / "etc/systemd/system/access-undo.timer").read_text()
    assert "OnCalendar=20" in timer
    assert "Persistent=true" in timer
    assert "enable --quiet access-undo.timer" in machine.log.read_text()


def test_nothing_happens_without_arm(machine: Machine) -> None:
    assert machine.run("undo") != 0
    assert machine.run("keep") != 0
    assert machine.settings() == OLD


def test_works_as_root_on_the_real_paths(machine: Machine) -> None:
    """Like the real machine: no test folder set, root, and /etc and /var themselves."""
    (machine.root / "var/lib").mkdir(parents=True)

    def real(*args: str) -> subprocess.CompletedProcess[str]:
        root = machine.root
        box = ["bwrap", "--unshare-user", "--uid", "0", "--dev-bind", "/", "/"]
        box += ["--bind", f"{root}/etc", "/etc", "--bind", f"{root}/var", "/var"]
        env = {k: v for k, v in machine.env.items() if k != "ACCESS_UNDO_ROOT"}
        return subprocess.run(
            [*box, SCRIPT, *args], env=env, capture_output=True, text=True, check=False
        )

    armed = real("arm", "15")
    assert armed.returncode == 0, armed.stderr
    machine.change()
    undone = real("undo")
    assert undone.returncode == 0, undone.stderr
    assert machine.settings() == OLD
