"""update-watch with made-up system files, commands and alert server."""

import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).parents[1] / "ansible/machines/roles/jobs/files/bin/update-watch"
)
PHASED = "The following upgrades have been deferred due to phasing:\n  nautilus\n"


class Machine:
    def __init__(self, tmp: Path) -> None:
        self.tmp, self.now, self.alerts, self.broken = tmp, 1_800_000_000, [], False
        for d in ("run", "var/log/unattended-upgrades", "var/lib/apt/periodic", "bin"):
            (tmp / d).mkdir(parents=True)
        self.log = tmp / "var/log/unattended-upgrades/unattended-upgrades.log"
        self.log.write_text("")
        self.command("systemctl", "success")
        self.command("apt-get", PHASED)
        machine = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                if not machine.broken:
                    machine.alerts.append((self.headers["Title"], body))
                self.send_response(500 if machine.broken else 200)
                self.end_headers()

            def log_message(self, *_: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def command(self, name: str, output: str) -> None:
        (self.tmp / f"{name}.out").write_text(output)
        path = self.tmp / "bin" / name
        path.write_text(f"#!/bin/sh\ncat '{self.tmp}/{name}.out'\n")
        path.chmod(0o755)

    def morning(self, stamps: bool = True) -> int:
        """The next morning. The number of new alerts, or -1 if the job failed."""
        self.now += 86400
        for stamp in ("update-success-stamp", "upgrade-stamp"):
            path = self.tmp / "var/lib/apt/periodic" / stamp
            if stamps:
                path.touch()
                os.utime(path, (self.now, self.now))
        before = len(self.alerts)
        env = os.environ | {
            "PATH": f"{self.tmp}/bin:{os.environ['PATH']}",
            "UPDATE_WATCH_ROOT": str(self.tmp),
            "UPDATE_WATCH_NOW": str(self.now),
            "UPDATE_WATCH_URL": f"http://127.0.0.1:{self.server.server_port}/t",
            "STATE_DIRECTORY": str(self.tmp / "state"),
        }
        done = subprocess.run([SCRIPT], env=env, capture_output=True, check=False)
        return len(self.alerts) - before if done.returncode == 0 else -1

    def error(self, text: str) -> None:
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now + 3600))
        with self.log.open("a") as fh:
            fh.write(f"{when},123 ERROR {text}\n")


@pytest.fixture
def machine(tmp_path: Path):
    m = Machine(tmp_path)
    yield m
    m.server.shutdown()


def test_quiet_when_updates_are_only_held_back(machine: Machine) -> None:
    assert [machine.morning() for _ in range(10)] == [0] * 10


def test_restart_is_said_once_then_weekly_until_done(machine: Machine) -> None:
    flag = machine.tmp / "run/reboot-required"
    flag.touch()
    assert [machine.morning() for _ in range(8)] == [1, 0, 0, 0, 0, 0, 0, 1]
    assert "restart needed" in machine.alerts[0][0]
    flag.unlink()
    assert machine.morning() == 0
    flag.touch()
    assert machine.morning() == 1


def test_error_in_the_log_is_said_once(machine: Machine) -> None:
    machine.morning()
    machine.error("cannot install")
    assert [machine.morning(), machine.morning()] == [1, 0]
    assert "cannot install" in machine.alerts[0][1]


def test_updates_that_stopped_running(machine: Machine) -> None:
    machine.morning()
    assert [machine.morning(stamps=False) for _ in range(5)] == [0, 0, 0, 1, 0]


def test_failed_service(machine: Machine) -> None:
    machine.command("systemctl", "exit-code")
    assert machine.morning() == 1


def test_stuck_update_only_after_a_week(machine: Machine) -> None:
    machine.command("apt-get", "Inst sudo [1] (2 Ubuntu)\n")
    assert [machine.morning() for _ in range(8)] == [0, 0, 0, 0, 0, 0, 0, 1]
    assert "sudo" in machine.alerts[0][1]


def test_tries_again_when_the_alert_could_not_be_sent(machine: Machine) -> None:
    machine.morning()
    (machine.tmp / "run/reboot-required").touch()
    machine.error("cannot install")
    machine.broken = True
    assert machine.morning() == -1
    machine.broken = False
    assert machine.morning() == 1
    assert "cannot install" in machine.alerts[0][1]
