"""power-watch with a made-up battery and a made-up alert server."""

import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "ansible/machines/roles/jobs/files/bin/power-watch"


class Machine:
    def __init__(self, tmp: Path) -> None:
        self.tmp, self.now, self.alerts, self.broken = tmp, 1_000_000, [], False
        machine = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers["Content-Length"]))
                if not machine.broken:
                    kind = "back" if "again" in self.headers["Title"] else "battery"
                    machine.alerts.append((kind, self.headers["Priority"]))
                self.send_response(500 if machine.broken else 200)
                self.end_headers()

            def log_message(self, *_: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def check(self, status: str, level: int, minutes: int = 2) -> int:
        self.now += minutes * 60
        (self.tmp / "status").write_text(status + "\n")
        (self.tmp / "capacity").write_text(f"{level}\n")
        env = os.environ | {
            "POWER_WATCH_BATTERY": str(self.tmp),
            "POWER_WATCH_URL": f"http://127.0.0.1:{self.server.server_port}/t",
            "POWER_WATCH_NOW": str(self.now),
            "STATE_DIRECTORY": str(self.tmp / "state"),
        }
        return subprocess.run(
            [SCRIPT], env=env, capture_output=True, check=False
        ).returncode


@pytest.fixture
def machine(tmp_path: Path):
    m = Machine(tmp_path)
    yield m
    m.server.shutdown()


def test_short_power_cut_is_quiet(machine: Machine) -> None:
    for status in ("Not charging", "Discharging", "Discharging", "Charging"):
        machine.check(status, 79)
    assert machine.alerts == []


def test_a_whole_day_on_battery(machine: Machine) -> None:
    for level in range(97, 3, -1):
        machine.check("Discharging", level, minutes=15)
    machine.check("Charging", 5)
    machine.check("Charging", 6)
    assert machine.alerts == [
        ("battery", "high"),
        ("battery", "high"),
        ("battery", "urgent"),
        ("battery", "urgent"),
        ("back", "default"),
    ]


def test_already_low_gives_one_alert(machine: Machine) -> None:
    for _ in range(6):
        machine.check("Discharging", 12)
    assert machine.alerts == [("battery", "urgent")]


def test_failed_alert_is_sent_again(machine: Machine) -> None:
    machine.broken = True
    machine.check("Discharging", 70)
    assert machine.check("Discharging", 69, minutes=6) != 0
    machine.broken = False
    assert machine.check("Discharging", 69) == 0
    assert machine.alerts == [("battery", "high")]


def test_next_power_cut_is_reported_again(machine: Machine) -> None:
    for _ in range(2):
        machine.check("Discharging", 70)
        machine.check("Discharging", 69, minutes=6)
        machine.check("Not charging", 80)
    assert machine.alerts == [("battery", "high"), ("back", "default")] * 2


def test_unknown_status_changes_nothing(machine: Machine) -> None:
    machine.check("Discharging", 70)
    machine.check("Unknown", 0)
    machine.check("Discharging", 69, minutes=6)
    assert machine.alerts == [("battery", "high")]
