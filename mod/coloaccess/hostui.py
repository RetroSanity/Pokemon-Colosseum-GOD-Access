"""Screens the PC port adds itself (not in the original game).

These are drawn by the port's own code, so their state is in colosseum.exe's own
memory rather than the game's. They are found by their shape in the executable's
writable sections while they are on screen.

The hero picker ("Who will you play as?", host/player.c) keeps
    struct { int shown, at; float frames; u32 model, scratch, names; float turning; int zoomed; }
with `at` the hero shown (0 Wes .. 4 Leaf) and `model` the menu model in game memory.
"""
import ctypes
import struct
import time
from ctypes import wintypes

from . import profile

HEROES = [("WES", "Pokémon Colosseum"), ("BRENDAN", "Pokémon Ruby and Sapphire"),
          ("MAY", "Pokémon Ruby and Sapphire"), ("RED", "Pokémon FireRed and LeafGreen"),
          ("LEAF", "Pokémon FireRed and LeafGreen")]

psapi = ctypes.WinDLL("psapi")
psapi.EnumProcessModulesEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]


def _game_ptr(p):
    return 0x70000000 <= p < 0x82000000


STARTERS_DOC = """
The starter picker (host/starters.c), after answering NO to beginning with Espeon and Umbreon:
    struct { int shown, loading; u32 step; s32 at, top; float frames; u32 out; u16 chosen[2]; }
step 0 is the first Pokemon, 1 the second; at is the cursor's index in its alphabetical list.
What the cursor is on is written as text into the port's own message group (0x7C8): key 6
"No.197  UMBREON", key 7 "Lv26".
"""
STARTER_INFO = 0x7C800006
STARTER_LEVEL = 0x7C800007
STARTER_HEADINGS = (0x7C800002, 0x7C800003)     # "Choose your first/second POKeMON."
STARTER_HINT = 0x7C800004


class HostUI:
    def __init__(self, proc):
        self.proc = proc
        self.sections = None
        self.picker = None          # host address of the hero picker's state
        self.starters = None        # host address of the starter picker's state
        self._next_scan = 0.0
        self._next_starter_scan = 0.0

    def _writable_sections(self):
        if self.sections is not None:
            return self.sections
        mods = (ctypes.c_uint64 * 1024)()
        need = wintypes.DWORD()
        if not psapi.EnumProcessModulesEx(self.proc.handle, mods, ctypes.sizeof(mods),
                                          ctypes.byref(need), 3):
            return []
        base = mods[0]
        hdr = self.proc.raw(base, 0x1000)
        pe = struct.unpack_from("<I", hdr, 0x3C)[0]
        nsec = struct.unpack_from("<H", hdr, pe + 6)[0]
        opt = struct.unpack_from("<H", hdr, pe + 20)[0]
        out = []
        for i in range(nsec):
            at = pe + 24 + opt + i * 40
            name, vsize, va = struct.unpack_from("<8sII", hdr, at)
            flags = struct.unpack_from("<I", hdr, at + 36)[0]
            if flags & 0x80000000 and name.rstrip(b"\0") in (b".data", b".bss"):
                out.append((base + va, vsize))
        self.sections = out
        return out

    def find_picker(self):
        """Look for the hero picker's state (only findable while it is shown)."""
        now = time.monotonic()
        if now < self._next_scan:
            return None
        self._next_scan = now + 3.0
        for start, size in self._writable_sections():
            try:
                data = self.proc.raw(start, size)
            except OSError:
                continue
            off = data.find(struct.pack("<i", 1))
            while off >= 0:
                if off % 4 == 0 and off + 36 <= len(data):
                    at, frames, model, scratch = struct.unpack_from("<ifII", data, off + 4)
                    if 0 <= at < len(HEROES) and frames >= 1.0 and _game_ptr(model) and _game_ptr(scratch):
                        try:
                            if self.proc.raw(model, 1)[0] == 2:
                                self.picker = start + off
                                return self.picker
                        except OSError:
                            pass
                off = data.find(struct.pack("<i", 1), off + 1)
        return None

    def find_starters(self):
        """Look for the starter picker's state (only findable while it is shown)."""
        now = time.monotonic()
        if now < self._next_starter_scan:
            return None
        self._next_starter_scan = now + 3.0
        one = struct.pack("<i", 1)
        for start, size in self._writable_sections():
            try:
                data = self.proc.raw(start, size)
            except OSError:
                continue
            off = data.find(one)
            while off >= 0:
                if off % 4 == 0 and off + 32 <= len(data):
                    loading, step, at, top, frames, out, c0, c1 = struct.unpack_from("<iIiifIHH", data, off + 4)
                    # (XD picks one Pokemon: its second slot is padding)
                    if (loading in (0, 1) and step in (0, 1) and 0 <= at < 5000 and -2 <= top <= at // 7 + 2
                            and 1.0 <= frames < 1e7 and out < 1000 and 0 < c0 < 5000
                            and (0 < c1 < 5000 or (profile.XD and step == 0))):
                        self.starters = start + off
                        return self.starters
                off = data.find(one, off + 1)
        return None

    def starters_state(self):
        """(shown, step, at) or None if not known."""
        if self.starters is None:
            return None
        try:
            shown, loading, step, at = struct.unpack("<iiIi", self.proc.raw(self.starters, 16))
        except OSError:
            self.starters = None
            return None
        if shown not in (0, 1) or step not in (0, 1) or not 0 <= at < 5000:
            self.starters = None
            return None
        return bool(shown), step, at

    def picker_state(self):
        """(shown, hero index) or None if not known."""
        if self.picker is None:
            return None
        try:
            shown, at, frames, model = struct.unpack("<iifI", self.proc.raw(self.picker, 16))
            ok = (shown in (0, 1) and 0 <= at < len(HEROES) and frames >= 0 and _game_ptr(model)
                  and self.proc.raw(model, 1)[0] == 2)
        except OSError:
            ok = False
        if not ok:
            self.picker = None
            return None
        return bool(shown), at
