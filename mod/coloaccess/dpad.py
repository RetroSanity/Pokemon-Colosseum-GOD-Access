"""Keeping the mod's own controller presses (LB + the D-pad) away from the game.

The PC port reads the controller itself, so while LB is held for the mod's list the D-pad
still reached the game and walked the hero or moved the battle menu. So the mod takes the
D-pad away from the game in the port's bindings.txt and hands it back as the keys F13 to F16,
but only while LB is not held. With LB held the D-pad belongs to the mod alone.

bindings.txt is read when the game starts, so after the mod first adds its lines the game
has to be started again once. Until then the D-pad works as before (the keys the mod sends
do nothing), so nothing is ever lost.
"""
import ctypes
import glob
import logging
import os
import threading
import time

from . import pad as gpad
from .walker import INPUT, KEYBDINPUT, user32

kernel32 = ctypes.windll.kernel32

BEGIN = "# Colosseum PC Access (begin)"
END = "# Colosseum PC Access (end)"
# The keyboard keeps 1 to 4; #104 to #107 are F13 to F16 (SDL scancodes); the controller's
# D-pad is moved to two paddles held together, which an Xbox controller doesn't have.
# Commas, not spaces, before the # (a # after a space starts a comment in bindings.txt).
BLOCK = [
    BEGIN + ": the mod hands the controller's D-pad to the game as F13 to F16,",
    "# so the D-pad pressed with LB (the mod's list) does not move you. Delete these lines to undo.",
    "DPAD_UP = 1,#104,PAD_PADDLE1+PAD_PADDLE2",
    "DPAD_DOWN = 2,#105,PAD_PADDLE1+PAD_PADDLE2",
    "DPAD_LEFT = 3,#106,PAD_PADDLE1+PAD_PADDLE2",
    "DPAD_RIGHT = 4,#107,PAD_PADDLE1+PAD_PADDLE2",
    END,
]
# F13 to F16 as Windows scan codes (no typed character, so the screen reader says nothing).
SCANS = {gpad.UP: 0x64, gpad.DOWN: 0x65, gpad.LEFT: 0x66, gpad.RIGHT: 0x67}
RELEASES = os.path.join(os.environ.get("APPDATA", ""), "colosseum-launcher", "game.releases")


def _send(scan, up):
    inp = INPUT(type=1)
    inp.ki = KEYBDINPUT(0, scan, 0x0008 | (0x0002 if up else 0), 0, 0)   # scan code, key up
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def exe_path(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        name = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
            return name.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _add_block(path):
    """Put the mod's lines at the end of one bindings.txt. True if the file changed."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    lines = text.splitlines()
    if BEGIN in text:
        start = next(i for i, line in enumerate(lines) if line.startswith(BEGIN))
        end = next((i for i, line in enumerate(lines) if i > start and line.startswith(END)), None)
        if end is not None and lines[start:end + 1] == BLOCK and end == len(lines) - 1:
            return False
        lines = lines[:start] + (lines[end + 1:] if end is not None else [])
    while lines and not lines[-1].strip():
        lines.pop()
    lines += [""] + BLOCK
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return True


def ensure_bindings(pid):
    """Add the lines to the running game's bindings.txt and to every other installed release.
    Returns True when the running game's file had to change (so it needs starting again)."""
    running = ""
    exe = exe_path(pid) if pid else ""
    if exe:
        running = os.path.join(os.path.dirname(os.path.dirname(exe)), "bindings.txt")
    dirs = {os.path.normcase(os.path.dirname(p)) for p in glob.glob(os.path.join(RELEASES, "*", "run.cmd"))}
    paths = [os.path.join(d, "bindings.txt") for d in dirs]
    if running and os.path.isdir(os.path.dirname(running)):
        paths.append(running)
    changed_running = False
    done = set()
    for path in paths:
        key = os.path.normcase(os.path.abspath(path))
        if key in done:
            continue
        done.add(key)
        try:
            changed = _add_block(path)
        except OSError:
            logging.exception("could not change %s", path)
            continue
        if changed:
            logging.info("added the D-pad lines to %s", path)
            if running and key == os.path.normcase(os.path.abspath(running)):
                changed_running = True
    return changed_running


class DpadForwarder(threading.Thread):
    """Hands the D-pad to the game as F13 to F16, except while LB is held."""

    def __init__(self, in_front):
        super().__init__(daemon=True, name="dpad")
        self.in_front = in_front
        self.pad = gpad.Pad()
        self.down = set()        # D-pad directions held down in the game
        self.kept = set()        # pressed with LB held: the mod's, until let go

    def run(self):
        if not self.pad.dll:
            return
        failed = 0.0
        while True:
            try:
                self.step()
            except Exception:
                if time.monotonic() - failed > 10:
                    failed = time.monotonic()
                    logging.exception("D-pad forwarding failed")
            time.sleep(0.008)

    def step(self):
        held, pressed, released = self.pad.poll()
        front = None
        for bit, scan in SCANS.items():
            if held & bit:
                if bit in self.down or bit in self.kept:
                    if bit in self.down:
                        if front is None:
                            front = self.in_front()
                        if not front:
                            _send(scan, True)
                            self.down.discard(bit)
                            self.kept.add(bit)
                    continue
                if front is None:
                    front = self.in_front()
                if held & gpad.LB or not front:
                    self.kept.add(bit)
                else:
                    _send(scan, False)
                    self.down.add(bit)
            else:
                self.kept.discard(bit)
                if bit in self.down:
                    _send(scan, True)
                    self.down.discard(bit)

    def release_all(self):
        for bit in list(self.down):
            _send(SCANS[bit], True)
        self.down.clear()
