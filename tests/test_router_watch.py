"""router-watch: parsing and comparison only. No SSH, no notifications, no state files."""

import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "local_bin/.local/bin/router-watch"
LOADER = importlib.machinery.SourceFileLoader("router_watch", str(SOURCE))
SPEC = importlib.util.spec_from_loader("router_watch", LOADER)
assert SPEC is not None
rw = importlib.util.module_from_spec(SPEC)
import sys

sys.modules["router_watch"] = rw
LOADER.exec_module(rw)

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA test"
FP = rw.key_fingerprints([KEY])[0]
LAN = "192.168.50."


def state(**over):
    base = {
        "settings": {"wps_enable": "0", "buildno": "388"},
        "keys": [FP],
        "fw": ["-P INPUT ACCEPT", "-A INPUT -j DROP"],
        "listeners": ["tcp 0.0.0.0:2260 dropbear"],
        "accounts": ["admin:0:/bin/sh"],
        "persist": ["# cron"],
        "uptime": 1000,
        "seen": [],
    }
    return {**base, **over}


def current(**over):
    s = state()
    del s["seen"]
    return {**s, "devices": {}, "log": [], "seclog": [], "uptime": 2000, **over}


class Parsing(unittest.TestCase):
    def test_sections_split_on_markers(self):
        out = rw.parse_sections("noise\n@@a\n1\n2\n@@b\n@@end\n")
        self.assertEqual(out, {"a": ["1", "2"], "b": [], "end": []})

    def test_settings_keep_equals_in_value(self):
        self.assertEqual(rw.parse_settings(["a=b=c", "x="]), {"a": "b=c", "x": ""})

    def test_fingerprint_matches_openssh_format(self):
        self.assertRegex(FP, r"^SHA256:[A-Za-z0-9+/]{43}$")
        self.assertEqual(rw.key_fingerprints(["", "garbage"]), [])
        self.assertTrue(
            rw.key_fingerprints(["ssh-rsa not*base64"])[0].startswith("unparsable:")
        )

    def test_listeners_drop_loopback_and_random_ports(self):
        lines = [
            "Proto Recv-Q Send-Q Local Address Foreign Address State PID/Program name",
            "tcp        0      0 127.0.0.1:80            0.0.0.0:*               LISTEN      29911/httpd",
            "tcp        0      0 0.0.0.0:2260            0.0.0.0:*               LISTEN      29871/dropbear",
            "udp        0      0 0.0.0.0:44693           0.0.0.0:*                           1579/avahi-daemon:",
            "tcp        0      0 :::2260                 :::*                    LISTEN      29871/dropbear",
        ]
        self.assertEqual(
            rw.normalise_listeners(lines),
            [
                "tcp 0.0.0.0:2260 dropbear",
                "tcp :::2260 dropbear",
                "udp 0.0.0.0:high avahi-daemon",
            ],
        )

    def test_listeners_drop_only_dnsmasq_lookup_ports(self):
        def udp(port, prog="1547/dnsmasq"):
            return f"udp        0      0 0.0.0.0:{port}            0.0.0.0:*                           {prog}"

        lines = [
            udp(67),
            udp(4095),
            udp(4096),
            udp(4318),
            udp(51106),
            udp(4318, "99/other"),
            "tcp        0      0 0.0.0.0:4318            0.0.0.0:*               LISTEN      1547/dnsmasq",
        ]
        self.assertEqual(
            rw.normalise_listeners(lines),
            [
                "tcp 0.0.0.0:4318 dnsmasq",
                "udp 0.0.0.0:4095 dnsmasq",
                "udp 0.0.0.0:4318 other",
                "udp 0.0.0.0:67 dnsmasq",
            ],
        )

    def test_devices_merge_leases_over_neighbours(self):
        neigh = [
            "192.168.50.9 lladdr AA:bb:cc:dd:ee:01 STALE",
            "192.168.50.8 FAILED",
            "192.168.50.7 lladdr aa:bb:cc:dd:ee:02 FAILED",
        ]
        leases = [
            "1 aa:bb:cc:dd:ee:01 192.168.50.9 tv 01:aa",
            "1 aa:bb:cc:dd:ee:03 192.168.50.3 * *",
        ]
        self.assertEqual(
            rw.parse_devices(leases, neigh),
            {
                "aa:bb:cc:dd:ee:01": {"ip": "192.168.50.9", "name": "tv"},
                "aa:bb:cc:dd:ee:03": {"ip": "192.168.50.3", "name": ""},
            },
        )


class Comparing(unittest.TestCase):
    def events(self, st, cur, known=None, **cfg):
        return rw.compare(
            st, cur, {} if known is None else known, rw.Config(lan_prefix=LAN, **cfg)
        )

    def test_no_change_is_silent(self):
        self.assertEqual(self.events(state(), current()), [])

    def test_setting_and_firmware_change_are_urgent(self):
        ev = self.events(
            state(), current(settings={"wps_enable": "1", "buildno": "389"})
        )
        self.assertEqual(
            [(e.level, e.kind) for e in ev],
            [("urgent", "firmware"), ("urgent", "setting")],
        )

    def test_hashed_setting_never_shows_a_value(self):
        ev = rw.diff_settings(
            {"ddns_hostname_x#md5": "aaa"}, {"ddns_hostname_x#md5": "bbb"}
        )
        self.assertNotIn("aaa", ev[0].text)
        self.assertNotIn("bbb", ev[0].text)

    def test_added_key_firewall_listener_account_cron(self):
        cur = current(
            keys=[FP, "SHA256:new"],
            fw=[
                "-P INPUT ACCEPT",
                "-A INPUT -p tcp --dport 53282 -j ACCEPT",
                "-A INPUT -j DROP",
            ],
            listeners=["tcp 0.0.0.0:2260 dropbear", "tcp 0.0.0.0:53282 dropbear"],
            accounts=["admin:0:/bin/sh", "x:0:/bin/sh"],
            persist=["# cron", "*/5 * * * * /tmp/x"],
        )
        ev = self.events(state(), cur)
        self.assertEqual(
            [e.kind for e in ev],
            ["ssh-keys", "firewall", "listeners", "accounts", "persistence"],
        )
        self.assertTrue(all(e.level == "urgent" for e in ev))

    def test_new_device_level_follows_config(self):
        dev = {"aa:bb:cc:dd:ee:01": {"ip": "192.168.50.9", "name": "tv"}}
        known: dict = {}
        self.assertEqual(
            self.events(state(), current(devices=dev), known)[0].level, "routine"
        )
        self.assertIn("aa:bb:cc:dd:ee:01", known)
        self.assertEqual(self.events(state(), current(devices=dev), known), [])
        self.assertEqual(
            self.events(state(), current(devices=dev), {}, new_device_urgent=True)[
                0
            ].level,
            "urgent",
        )

    def test_restart_is_routine(self):
        ev = self.events(state(uptime=5000), current(uptime=60))
        self.assertEqual([(e.level, e.kind) for e in ev], [("routine", "restart")])

    def test_log_lines_are_judged_once(self):
        line = f"Dec 23 07:00:00 dropbear[1]: Pubkey auth succeeded for 'admin' with ssh-ed25519 key {FP} from 8.8.8.8:5"
        st = state()
        first = self.events(st, current(log=[line]))
        self.assertEqual([(e.level, e.kind) for e in first], [("routine", "login")])
        self.assertEqual(self.events(st, current(log=[line])), [])

    def test_login_classes(self):
        def log(msg):
            return f"Dec 23 07:00:00 dropbear[1]: {msg}"

        lan = log(
            f"Pubkey auth succeeded for 'admin' with ssh-ed25519 key {FP} from 192.168.50.57:5"
        )
        unknown = log(
            "Pubkey auth succeeded for 'admin' with ssh-rsa key SHA256:evil from 192.168.50.57:5"
        )
        pw = log("Password auth succeeded for 'admin' from 8.8.8.8:5")
        probe = [
            log("Login attempt for nonexistent user"),
            log("Login attempt for nonexistent user "),
        ]
        ev = rw.classify_log([lan, unknown, pw, *probe], [], [FP], LAN)
        self.assertEqual(
            [(e.level, e.kind) for e in ev],
            [("urgent", "login"), ("urgent", "login"), ("routine", "probe")],
        )
        self.assertTrue(ev[2].text.startswith("2 ×"))

    def test_key_added_and_used_in_one_run_is_not_trusted(self):
        line = "Dec 23 07:00:00 dropbear[1]: Pubkey auth succeeded for 'admin' with ssh-rsa key SHA256:new from 192.168.50.99:5"
        ev = self.events(state(), current(keys=[FP, "SHA256:new"], log=[line]))
        self.assertEqual([e.kind for e in ev], ["ssh-keys", "login"])
        self.assertEqual(ev[1].level, "urgent")

    def test_web_and_remote_access(self):
        sec = [
            "Wed Dec 23 07:07:25 2026  [info] [LOGIN][https][Web] successed (192.168.50.57)",
            "Wed Dec 23 07:07:26 2026  [info] [LOGIN][https][Web] successed (8.8.8.8)",
            "Wed Dec 23 07:07:27 2026  [info] [LOGIN][https][Web] failed (192.168.50.57)",
            "Wed Dec 23 07:33:19 2026  [info] [Remote_access]:Remote access updated (app)  (192.168.50.92)",
        ]
        ev = rw.classify_log([], sec, [FP], LAN)
        self.assertEqual(
            [(e.level, e.kind) for e in ev],
            [("urgent", "login"), ("urgent", "remote-access"), ("routine", "login")],
        )
        many = rw.classify_log(
            [], [sec[2].replace(":27", f":{i:02d}") for i in range(5)], [FP], LAN
        )
        self.assertEqual(many[0].level, "urgent")

    def test_remote_script_holds_no_secret_setting(self):
        for word in ("wpa_psk", "http_passwd", "wgs_priv", "_key ", "nvram show"):
            self.assertNotIn(word, rw.REMOTE_SCRIPT)


if __name__ == "__main__":
    unittest.main()


def test_transient_firmware_listener_is_ignored() -> None:
    base = "udp        0      0 0.0.0.0:9999            0.0.0.0:*                           "
    lines = [base + "1572/infosvr", base + "9021/asusdiscovery"]
    assert rw.normalise_listeners(lines) == ["udp 0.0.0.0:9999 infosvr"]
    # the same program on another port is still reported
    other = base.replace(":9999", ":4444") + "9021/asusdiscovery"
    assert rw.normalise_listeners([other]) == ["udp 0.0.0.0:4444 asusdiscovery"]


def test_wan_dhcp_client_port_is_ignored() -> None:
    def udp(port: int, prog: str) -> str:
        return f"udp        0      0 0.0.0.0:{port}              0.0.0.0:*                           {prog}"

    lines = [udp(68, "4968/udhcpc"), udp(68, "99/other"), udp(4444, "4968/udhcpc")]
    assert rw.normalise_listeners(lines) == [
        "udp 0.0.0.0:4444 udhcpc",
        "udp 0.0.0.0:68 other",
    ]
