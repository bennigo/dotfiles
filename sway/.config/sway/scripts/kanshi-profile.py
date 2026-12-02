#!/usr/bin/env python3
"""kanshi-profile — save the CURRENT sway screen layout into a kanshi profile.

Workflow: arrange the screens (wdisplays, $mod+F7 → Arrange), then
    kanshi-profile.py save NAME [--layout default|work]

* NAME exists  → UPDATE in place: every `output` line keeps its matching rule
  (connector, "make model serial", `*`, `"* * *"`) and only its enable/position/
  transform/scale are rewritten. Hand-tuned matching (work: both Dells report
  the same serial, the HP shows up twice) survives. Refused if the profile's
  rules don't match the screens connected now.
* NAME is new  → a block is generated and inserted above `profile other`
  (kanshi uses the first matching profile; `other` is the catch-all).

Then kanshi is reloaded; on a config error the backup is restored.

    kanshi-profile.py list [--long]   # name, [active], [fallback]; --long adds
                                      # "fits now", config line, screens (TSV)
    kanshi-profile.py delete NAME
    kanshi-profile.py save NAME [--layout default|work] [--dry-run] [--no-reload]

Env: KANSHI_CONFIG overrides the config path (tests).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

FALLBACK = "other"
LAYOUT_CMD = "~/.config/sway/scripts/workspace-layout.sh"
BACKUP_DIR = (
    Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "kanshi-profile"
)

# sway IPC reports rotation clockwise, kanshi (Wayland) counter-clockwise:
# kanshi `transform 270` shows up as sway "90". Swap the quarter turns.
_SWAP = {
    "90": "270",
    "270": "90",
    "flipped-90": "flipped-270",
    "flipped-270": "flipped-90",
}


def sway_to_kanshi_transform(t: str | None) -> str:
    t = t or "normal"
    return _SWAP.get(t, t)


def config_path() -> Path:
    env = os.environ.get("KANSHI_CONFIG")
    p = Path(env) if env else Path.home() / ".config/kanshi/config"
    return p.resolve()  # write through the stow symlink, never replace it


# ---------------------------------------------------------------- outputs ----
@dataclass
class Output:
    name: str
    make: str
    model: str
    serial: str
    active: bool
    x: int
    y: int
    scale: float
    transform: str  # kanshi convention

    @property
    def descriptor(self) -> str:
        return f"{self.make} {self.model} {self.serial}"

    @classmethod
    def from_ipc(cls, d: dict) -> Output:
        rect = d.get("rect") or {}
        return cls(
            name=d["name"],
            make=d.get("make") or "Unknown",
            model=d.get("model") or "Unknown",
            serial=d.get("serial") or "Unknown",
            active=bool(d.get("active")),
            x=int(rect.get("x", 0)),
            y=int(rect.get("y", 0)),
            scale=float(d.get("scale") or 1.0),
            transform=sway_to_kanshi_transform(d.get("transform")),
        )


def get_outputs() -> list[Output]:
    raw = subprocess.run(
        ["swaymsg", "-t", "get_outputs", "-r"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [Output.from_ipc(d) for d in json.loads(raw)]


def _fmt_scale(s: float) -> str:
    return f"{s:g}"


# ------------------------------------------------------------ config model ----
@dataclass
class Block:
    name: str
    start: int  # line index of `profile NAME {`
    end: int  # line index of closing `}`


_PROFILE_RE = re.compile(r"^\s*profile\s+(\S+)\s*\{\s*$")


def find_blocks(lines: list[str]) -> list[Block]:
    blocks, cur = [], None
    for i, line in enumerate(lines):
        if cur is None:
            m = _PROFILE_RE.match(line)
            if m:
                cur = (m.group(1), i)
        elif line.strip() == "}":
            blocks.append(Block(cur[0], cur[1], i))
            cur = None
    return blocks


@dataclass
class OutLine:
    idx: int
    indent: str
    ellipsis: bool
    crit: str  # unquoted criterion
    quoted: bool
    attrs: list[str]


_OUT_RE = re.compile(r'^(\s*)(\.\.\.)?output\s+("([^"]*)"|(\S+))\s*(.*)$')


def parse_output_line(idx: int, line: str) -> OutLine | None:
    m = _OUT_RE.match(line)
    if not m:
        return None
    quoted = m.group(4) is not None
    crit = m.group(4) if quoted else m.group(5)
    attrs = shlex.split(m.group(6).split("#", 1)[0]) if m.group(6) else []
    return OutLine(idx, m.group(1), bool(m.group(2)), crit, quoted, attrs)


def _crit_matches(crit: str, o: Output) -> bool:
    if crit == "*":
        return True
    parts = crit.split()
    if len(parts) == 1:
        return crit == o.name
    want = [o.make, o.model, o.serial]
    # descriptor: "make model serial", each field may be `*`; make/model may
    # contain spaces, so compare against the full string when no wildcards.
    if "*" not in parts:
        return crit == o.descriptor
    if len(parts) == 3:
        return all(p == "*" or p == w for p, w in zip(parts, want))
    return False


def _is_wild(crit: str) -> bool:
    return "*" in crit.split()


def match_profile(outlines: list[OutLine], outputs: list[Output]) -> dict[int, Output]:
    """Assign connected outputs to the profile's output lines like kanshi does:
    exact rules first, wildcards take what is left. Raises if it doesn't fit."""
    free = list(outputs)
    assigned: dict[int, Output] = {}
    plain = [ol for ol in outlines if not ol.ellipsis]
    for wild in (False, True):
        for ol in plain:
            if _is_wild(ol.crit) != wild:
                continue
            hit = next((o for o in free if _crit_matches(ol.crit, o)), None)
            if hit is None:
                raise ValueError(f"no connected screen matches `output {ol.crit}`")
            assigned[ol.idx] = hit
            free.remove(hit)
    if free and not any(ol.ellipsis for ol in outlines):
        names = ", ".join(o.name for o in free)
        raise ValueError(f"screens not covered by the profile: {names}")
    return assigned


def global_scales(lines: list[str]) -> dict[str, float]:
    """`output X … scale S` lines OUTSIDE profiles (e.g. eDP-1 scale 2) apply
    everywhere, so a profile need not repeat that scale."""
    inside = set()
    for b in find_blocks(lines):
        inside.update(range(b.start, b.end + 1))
    scales = {}
    for i, line in enumerate(lines):
        ol = None if i in inside else parse_output_line(i, line)
        if ol and "scale" in ol.attrs[:-1]:
            scales[ol.crit] = float(ol.attrs[ol.attrs.index("scale") + 1])
    return scales


def render_attrs(
    o: Output, keep: list[str] | None = None, base_scale: float = 1.0
) -> str:
    """enable/disable + position/transform/scale; other attrs (mode, …) kept."""
    if not o.active:
        return "disable"
    kept: list[str] = []
    old = keep or []
    had_scale = had_transform = False
    i = 0
    while i < len(old):
        tok = old[i]
        if tok in ("enable", "disable"):
            i += 1
        elif tok in ("position", "transform", "scale"):
            had_scale |= tok == "scale"
            had_transform |= tok == "transform"
            i += 2
        else:
            kept.append(tok)
            i += 1
    parts = ["enable", *kept]
    if had_scale or o.scale != base_scale:
        parts += ["scale", _fmt_scale(o.scale)]
    if had_transform or o.transform != "normal":
        parts += ["transform", o.transform]
    parts += ["position", f"{o.x},{o.y}"]
    return " ".join(parts)


def _fmt_crit(crit: str, quoted: bool) -> str:
    return f'"{crit}"' if quoted or " " in crit else crit


def update_block(lines: list[str], block: Block, outputs: list[Output]) -> list[str]:
    outlines = [
        ol
        for i in range(block.start + 1, block.end)
        if (ol := parse_output_line(i, lines[i]))
    ]
    assigned = match_profile(outlines, outputs)
    scales = global_scales(lines)
    new = list(lines)
    for ol in outlines:
        if ol.ellipsis:
            continue
        o = assigned[ol.idx]
        base = scales.get(o.name, scales.get(o.descriptor, 1.0))
        new[ol.idx] = (
            f"{ol.indent}output {_fmt_crit(ol.crit, ol.quoted)} "
            f"{render_attrs(o, ol.attrs, base)}"
        )
    return new


def choose_criterion(o: Output, outputs: list[Output]) -> str:
    """Stable identity for a NEW profile: the EDID descriptor when it is unique
    and real, else the connector name (always for the built-in panel)."""
    if o.name.startswith(("eDP", "LVDS", "DSI")):
        return o.name
    same = [p for p in outputs if p.descriptor == o.descriptor]
    if o.serial not in ("", "Unknown") and len(same) == 1:
        return f'"{o.descriptor}"'
    return o.name


def generate_block(
    name: str,
    outputs: list[Output],
    layout: str,
    scales: dict[str, float] | None = None,
) -> list[str]:
    scales = scales or {}
    stamp = time.strftime("%Y-%m-%d")
    out = [
        f"# Saved from the live layout with kanshi-profile ({stamp}).",
        f"profile {name} {{",
    ]
    for o in sorted(outputs, key=lambda o: (not o.active, o.x, o.y)):
        base = scales.get(o.name, scales.get(o.descriptor, 1.0))
        out.append(
            f"    output {choose_criterion(o, outputs)} {render_attrs(o, None, base)}"
        )
    out.append(f"    exec {LAYOUT_CMD} {layout}")
    out.append("}")
    return out


def save(
    lines: list[str], name: str, outputs: list[Output], layout: str
) -> tuple[list[str], str]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise ValueError(f"invalid profile name {name!r} (letters, digits, _ . -)")
    if name == FALLBACK:
        raise ValueError(
            f"`{FALLBACK}` is the catch-all fallback; save under another name"
        )
    blocks = {b.name: b for b in find_blocks(lines)}
    if name in blocks:
        return update_block(lines, blocks[name], outputs), "updated"
    new_block = generate_block(name, outputs, layout, global_scales(lines))
    if FALLBACK in blocks:
        at = blocks[FALLBACK].start
        # keep the comment paragraph that belongs to `other` below the new block
        while at > 0 and lines[at - 1].lstrip().startswith("#"):
            at -= 1
        return lines[:at] + new_block + [""] + lines[at:], "created"
    return lines + [""] + new_block, "created"


def _block_outlines(lines: list[str], block: Block) -> list[OutLine]:
    return [
        ol
        for i in range(block.start + 1, block.end)
        if (ol := parse_output_line(i, lines[i]))
    ]


def summarize(lines: list[str], block: Block) -> str:
    """One line per profile for menus: `DP-2 ⟳270 · HDMI-A-1 · HP E24 G4 ✕ · any`."""
    parts = []
    for ol in _block_outlines(lines, block):
        if ol.ellipsis:
            parts.append("+any")
            continue
        if _is_wild(ol.crit):
            label = "any"
        elif " " in ol.crit:
            label = ol.crit.rsplit(" ", 1)[0]  # drop the serial
            label = re.sub(r"^(\S+ Inc\.|\S+ Corp\.|\S+ Display Corp\.) ", "", label)
        else:
            label = ol.crit
        if "disable" in ol.attrs:
            label += " ✕"
        elif "transform" in ol.attrs[:-1]:
            t = ol.attrs[ol.attrs.index("transform") + 1]
            if t != "normal":
                label += f" ⟳{t}"
        parts.append(label)
    return " · ".join(parts)


def fits(lines: list[str], block: Block, outputs: list[Output]) -> bool:
    try:
        match_profile(_block_outlines(lines, block), outputs)
    except ValueError:
        return False
    return True


def delete(lines: list[str], name: str) -> list[str]:
    if name == FALLBACK:
        raise ValueError(f"`{FALLBACK}` is the catch-all fallback; it can't be deleted")
    block = next((b for b in find_blocks(lines) if b.name == name), None)
    if block is None:
        raise ValueError(f"no profile named {name!r}")
    start, end = block.start, block.end + 1
    # take along our own one-line stamp, never hand-written comment paragraphs
    if start > 0 and lines[start - 1].startswith("# Saved from the live layout"):
        start -= 1
    if end < len(lines) and not lines[end].strip():
        end += 1  # the blank separator after the block
    return lines[:start] + lines[end:]


# ----------------------------------------------------------- kanshi daemon ----
def active_profile(since: str = "-0") -> str | None:
    args = ["journalctl", "--user", "-u", "kanshi", "-o", "cat", "--no-pager"]
    args += ["-b"] if since == "-0" else ["--since", since]
    log = subprocess.run(
        args, capture_output=True, text=True, errors="replace", check=False
    ).stdout
    hits = re.findall(r"^configuration for profile '(.+)' applied$", log, re.MULTILINE)
    return hits[-1] if hits else None


def reload_and_check(cfg: Path, backup: Path) -> str:
    since = time.strftime("%Y-%m-%d %H:%M:%S")
    subprocess.run(["systemctl", "--user", "reload", "kanshi.service"], check=True)
    for _ in range(20):
        time.sleep(0.25)
        log = subprocess.run(
            [
                "journalctl",
                "--user",
                "-u",
                "kanshi",
                "--since",
                since,
                "-o",
                "cat",
                "--no-pager",
            ],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        ).stdout
        if "applied" in log or "no profile matched" in log:
            break
        if re.search(r"(?i)fail|error|invalid|unknown", log):
            shutil.copy2(backup, cfg)
            subprocess.run(
                ["systemctl", "--user", "reload-or-restart", "kanshi.service"],
                check=False,
            )
            raise RuntimeError(
                f"kanshi rejected the config — restored backup.\n{log.strip()}"
            )
    return active_profile(since) or "none"


def write_atomic(cfg: Path, lines: list[str]) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / f"config.{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copy2(cfg, backup)
    fd, tmp = tempfile.mkstemp(dir=cfg.parent, prefix=".kanshi-config.")
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")
    os.chmod(tmp, cfg.stat().st_mode & 0o777)
    os.replace(tmp, cfg)
    return backup


# --------------------------------------------------------------------- cli ----
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("list")
    lp.add_argument(
        "--long",
        action="store_true",
        help="TSV: name, tags (active/fits/fallback), line, screens",
    )
    dp = sub.add_parser("delete")
    dp.add_argument("name")
    dp.add_argument("--no-reload", action="store_true")
    sp = sub.add_parser("save")
    sp.add_argument("name")
    sp.add_argument(
        "--layout",
        choices=("default", "work"),
        default="default",
        help="workspace-layout.sh argument for a NEW profile",
    )
    sp.add_argument(
        "--dry-run", action="store_true", help="print the new config, write nothing"
    )
    sp.add_argument("--no-reload", action="store_true")
    a = ap.parse_args(argv)

    cfg = config_path()
    lines = cfg.read_text().splitlines()

    if a.cmd == "list":
        act = active_profile()
        outputs = get_outputs() if a.long else []
        for b in find_blocks(lines):
            tags = ["active"] if b.name == act else []
            if a.long and b.name != act and fits(lines, b, outputs):
                tags.append("fits now")
            if b.name == FALLBACK:
                tags.append("fallback")
            if a.long:
                print(
                    f"{b.name}\t{', '.join(tags) or '-'}\t{b.start + 1}\t{summarize(lines, b)}"
                )
            else:
                print(b.name + (f"\t[{', '.join(tags)}]" if tags else ""))
        return 0

    if a.cmd == "delete":
        try:
            new = delete(lines, a.name)
        except ValueError as e:
            print(f"kanshi-profile: {e}", file=sys.stderr)
            return 1
        backup = write_atomic(cfg, new)
        msg = f"deleted profile '{a.name}' (backup: {backup})"
        if not a.no_reload:
            try:
                msg += f"\nkanshi applied: {reload_and_check(cfg, backup)}"
            except RuntimeError as e:
                print(f"kanshi-profile: {e}", file=sys.stderr)
                return 2
        print(msg)
        return 0

    try:
        new, what = save(lines, a.name, get_outputs(), a.layout)
    except ValueError as e:
        print(f"kanshi-profile: {e}", file=sys.stderr)
        return 1
    if a.dry_run:
        print("\n".join(new))
        return 0
    backup = write_atomic(cfg, new)
    msg = f"{what} profile '{a.name}' in {cfg} (backup: {backup})"
    if not a.no_reload:
        try:
            applied = reload_and_check(cfg, backup)
        except RuntimeError as e:
            print(f"kanshi-profile: {e}", file=sys.stderr)
            return 2
        msg += f"\nkanshi applied: {applied}"
        if applied != a.name:
            msg += (
                f"\nnote: '{applied}' matched first — kanshi uses the first profile"
                f" whose screens match; move '{a.name}' above it to prefer it."
            )
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
