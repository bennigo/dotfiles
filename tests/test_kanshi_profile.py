"""kanshi-profile tests: mocked outputs, scratch config copies — no screens touched."""

import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sway/.config/sway/scripts/kanshi-profile.py"
SPEC = importlib.util.spec_from_file_location("kanshi_profile", SOURCE)
assert SPEC is not None and SPEC.loader is not None
kp = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = kp  # dataclasses resolve string annotations via sys.modules
SPEC.loader.exec_module(kp)

REAL_CONFIG = ROOT / "kanshi/.config/kanshi/config"


def out(
    name, make, model, serial, x=0, y=0, active=True, scale=1.0, transform="normal"
):
    return kp.Output.from_ipc(
        {
            "name": name,
            "make": make,
            "model": model,
            "serial": serial,
            "active": active,
            "rect": {"x": x, "y": y},
            "scale": scale,
            "transform": transform,
        }
    )


def work_dup_outputs():
    """The live work desk on 2026-12-02 (sway IPC conventions)."""
    return [
        out("DP-2", "Dell Inc.", "DELL P2419H", "55C9PM2", 0, 0, transform="90"),
        out("HDMI-A-1", "HP Inc.", "HP E24 G4", "CN421428Y3", 1080, 0),
        out(
            "eDP-1", "Samsung Display Corp.", "0x4165", "Unknown", 1080, 1080, scale=2.0
        ),
        out("DVI-I-2", "HP Inc.", "HP E24 G4", "CN421428Y3", active=False),
        out("DVI-I-1", "Dell Inc.", "DELL P2419H", "2GSWYR2", 3000, 0),
    ]


class TransformTests(unittest.TestCase):
    def test_quarter_turns_swap_between_sway_and_kanshi(self):
        self.assertEqual(kp.sway_to_kanshi_transform("90"), "270")
        self.assertEqual(kp.sway_to_kanshi_transform("270"), "90")
        self.assertEqual(kp.sway_to_kanshi_transform("flipped-90"), "flipped-270")

    def test_others_unchanged(self):
        for t in ("normal", "180", "flipped", "flipped-180"):
            self.assertEqual(kp.sway_to_kanshi_transform(t), t)
        self.assertEqual(kp.sway_to_kanshi_transform(None), "normal")


class UpdateExistingTests(unittest.TestCase):
    def setUp(self):
        self.lines = REAL_CONFIG.read_text().splitlines()

    def block_text(self, lines, name):
        b = next(b for b in kp.find_blocks(lines) if b.name == name)
        return "\n".join(lines[b.start : b.end + 1])

    def test_work_dup_roundtrip_keeps_rules_and_is_stable(self):
        new, what = kp.save(self.lines, "work-dup", work_dup_outputs(), "default")
        self.assertEqual(what, "updated")
        text = self.block_text(new, "work-dup")
        self.assertIn("output DP-2 enable transform 270 position 0,0", text)
        self.assertIn('output "HP Inc. HP E24 G4 CN421428Y3" disable', text)
        self.assertIn("output * enable position 3000,0", text)
        self.assertIn("exec ~/.config/sway/scripts/workspace-layout.sh work", text)
        # The live layout equals the config, so nothing but whitespace may change.
        self.assertEqual(self.block_text(self.lines, "work-dup"), text)

    def test_work_dock_matches_after_hdmi_unplug_even_if_ports_swap(self):
        blocks = kp.find_blocks(self.lines)
        for centre, right in [("DVI-I-2", "DVI-I-1"), ("DVI-I-1", "DVI-I-2")]:
            outs = [o for o in work_dup_outputs() if o.name != "HDMI-A-1"]
            hp, dell = outs[-2:]
            hp.name, dell.name = centre, right
            # The dock HP is still disabled at matching time.
            first = next(b for b in blocks if kp.fits(self.lines, b, outs))
            self.assertEqual(first.name, "work-dock")
            hp.active, hp.x = True, 1080
            new, _ = kp.save(self.lines, first.name, outs, "work")
            self.assertEqual(new, self.lines)
            self.assertIn("workspace-layout.sh work", self.block_text(new, first.name))

    def test_moved_screen_updates_position_only(self):
        outs = work_dup_outputs()
        outs[4].x = 3100
        new, _ = kp.save(self.lines, "work-dup", outs, "default")
        self.assertIn(
            "output * enable position 3100,0", self.block_text(new, "work-dup")
        )
        # other profiles untouched
        self.assertEqual(
            self.block_text(new, "work"), self.block_text(self.lines, "work")
        )

    def test_profile_for_other_screens_refused(self):
        laptop_only = [
            out("eDP-1", "Samsung Display Corp.", "0x4165", "Unknown", scale=2.0)
        ]
        with self.assertRaisesRegex(ValueError, "no connected screen matches"):
            kp.save(self.lines, "work", laptop_only, "default")

    def test_extra_screen_refused_without_ellipsis(self):
        with self.assertRaisesRegex(ValueError, "not covered"):
            kp.save(self.lines, "laptop", work_dup_outputs(), "default")

    def test_fallback_cannot_be_overwritten(self):
        with self.assertRaisesRegex(ValueError, "catch-all"):
            kp.save(self.lines, "other", work_dup_outputs(), "default")


class NewProfileTests(unittest.TestCase):
    def setUp(self):
        self.lines = REAL_CONFIG.read_text().splitlines()

    def test_inserted_above_other_and_its_comments(self):
        home = [
            out(
                "eDP-1",
                "Samsung Display Corp.",
                "0x4165",
                "Unknown",
                1920,
                0,
                scale=2.0,
            ),
            out("HDMI-A-1", "LG", "27UL500", "ABC123", 0, 0),
        ]
        new, what = kp.save(self.lines, "home", home, "default")
        self.assertEqual(what, "created")
        names = [b.name for b in kp.find_blocks(new)]
        self.assertEqual(names[-2:], ["home", "other"])
        i = new.index("profile home {")
        block = new[i : new.index("}", i) + 1]
        self.assertIn('    output "LG 27UL500 ABC123" enable position 0,0', block)
        # scale 2 comes from the global `output eDP-1 … scale 2` line
        self.assertIn("    output eDP-1 enable position 1920,0", block)
        # the comment paragraph describing `other` still sits right above it
        j = new.index("profile other {")
        self.assertTrue(new[j - 1].startswith("#"))
        self.assertFalse(any("Anything else" in line for line in new[i : j - 8]))

    def test_duplicate_descriptor_falls_back_to_connector(self):
        new, _ = kp.save(self.lines, "desk2", work_dup_outputs(), "work")
        i = new.index("profile desk2 {")
        block = "\n".join(new[i : new.index("}", i) + 1])
        self.assertIn("output HDMI-A-1 enable position 1080,0", block)
        self.assertIn("output DVI-I-2 disable", block)
        self.assertIn('output "Dell Inc. DELL P2419H 2GSWYR2"', block)
        self.assertIn("transform 270", block)
        self.assertIn("workspace-layout.sh work", block)

    def test_invalid_name(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            kp.save(self.lines, "my desk", work_dup_outputs(), "default")

    def test_result_parses_back(self):
        new, _ = kp.save(self.lines, "desk2", work_dup_outputs(), "default")
        new2, what = kp.save(new, "desk2", work_dup_outputs(), "default")
        self.assertEqual(what, "updated")
        self.assertEqual(new, new2)


class ListDeleteTests(unittest.TestCase):
    def setUp(self):
        self.lines = REAL_CONFIG.read_text().splitlines()
        self.blocks = {b.name: b for b in kp.find_blocks(self.lines)}

    def test_summary_shows_rotation_disabled_and_wildcards(self):
        self.assertEqual(
            kp.summarize(self.lines, self.blocks["work-dup"]),
            "DP-2 ⟳270 · HDMI-A-1 · eDP-1 · HP E24 G4 ✕ · any",
        )
        self.assertEqual(
            kp.summarize(self.lines, self.blocks["other"]), "eDP-1 · any · +any"
        )

    def test_fits_mirrors_kanshi_matching(self):
        outs = work_dup_outputs()
        self.assertTrue(kp.fits(self.lines, self.blocks["work-dup"], outs))
        self.assertFalse(
            kp.fits(self.lines, self.blocks["work"], outs)
        )  # 5 screens, 4 rules
        self.assertTrue(
            kp.fits(
                self.lines,
                self.blocks["work"],
                [o for o in outs if o.name != "DVI-I-2"],
            )
        )
        self.assertFalse(kp.fits(self.lines, self.blocks["laptop"], outs))

    def test_delete_generated_profile_restores_original(self):
        added, _ = kp.save(self.lines, "desk2", work_dup_outputs(), "work")
        self.assertEqual(kp.delete(added, "desk2"), self.lines)

    def test_delete_keeps_hand_written_comments(self):
        new = kp.delete(self.lines, "work")
        self.assertNotIn("profile work {", new)
        self.assertIn("profile work-dup {", new)
        self.assertTrue(
            any(
                "Duplicate dock cable to the centre HP UNPLUGGED" in line
                for line in new
            )
        )

    def test_delete_refuses_fallback_and_unknown(self):
        with self.assertRaisesRegex(ValueError, "catch-all"):
            kp.delete(self.lines, "other")
        with self.assertRaisesRegex(ValueError, "no profile"):
            kp.delete(self.lines, "nope")


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self.tmp.name) / "config"
        shutil.copy(REAL_CONFIG, self.cfg)
        self.env = patch.dict(
            os.environ,
            {"KANSHI_CONFIG": str(self.cfg), "XDG_CACHE_HOME": self.tmp.name},
        )
        self.env.start()
        self.enterContext(
            patch.object(kp, "BACKUP_DIR", Path(self.tmp.name) / "kanshi-profile")
        )

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_dry_run_writes_nothing(self):
        before = self.cfg.read_text()
        with (
            patch.object(kp, "get_outputs", work_dup_outputs),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(kp.main(["save", "desk2", "--dry-run"]), 0)
        self.assertEqual(self.cfg.read_text(), before)

    def test_save_writes_atomically_with_backup(self):
        with (
            patch.object(kp, "get_outputs", work_dup_outputs),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(kp.main(["save", "desk2", "--no-reload"]), 0)
        self.assertIn("profile desk2 {", self.cfg.read_text())
        backups = list(kp.BACKUP_DIR.iterdir())
        self.assertEqual(len(backups), 1)
        self.assertNotIn("desk2", backups[0].read_text())

    def test_refusal_exit_code(self):
        with (
            patch.object(kp, "get_outputs", work_dup_outputs),
            patch("sys.stderr", io.StringIO()),
        ):
            self.assertEqual(kp.main(["save", "laptop", "--no-reload"]), 1)


if __name__ == "__main__":
    unittest.main()
