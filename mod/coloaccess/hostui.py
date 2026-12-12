"""Screens the PC port adds itself (not in the original game).

These are drawn by the port's own code, so their state is in colosseum.exe's own
memory rather than the game's. They are found by their shape in the executable's
writable sections while they are on screen.

The hero picker ("Who will you play as?", host/player.c) keeps
    struct { int shown, at; float frames; u32 model, scratch, names; float turning; int zoomed; }
with `at` the hero shown (0 Wes .. 4 Leaf) and `model` the menu model in game memory.
"""
import ctypes
import os
import re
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
                            if self.proc.raw(model, 1)[0] in (1, 2):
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
            # (not the model's state: it is reloaded with each hero shown)
            ok = shown in (0, 1) and 0 <= at < len(HEROES) and frames >= 0 and _game_ptr(model)
        except OSError:
            ok = False
        if not ok:
            self.picker = None
            return None
        return bool(shown), at


SAVES_DOC = """
The save picker (host/saveslots.c), at the title's New Game and Continue when there is more
than one save: "Where should the new game be saved?" / "Which save do you want to play?".
The port logs each list as it opens ("saves: new game row 0: slot 2 new save, empty") and
how it ended ("saves: new game: back -1"); the launcher keeps that log in its activity log.
The rows are kept in `static ColoCardSlot rows[100]` (int n, has_save; long long saved;
char trainer[48], detail[160]: 224 bytes each) with the cursor, `sel`, just after them.
Each save's summary is the launcher's save-info.txt beside it (trainer=, detail=).
"""
SLOT_SIZE = 224
SLOT_ROWS = 100
SEL_AFTER_ROWS = 0x1C
_ROW_RE = re.compile(r"saves: (new game|continue) row (\d+): slot (\d+)( \(in use\))?( new save)?, "
                     r"(saved|empty)(?:: (.*))?$")
_END_RE = re.compile(r"saves: (new game|continue): (back|row) (-?\d+)")


class SavePicker:
    """Where the save picker is and what it shows."""

    def __init__(self, proc, sections):
        self.proc = proc
        self.sections = sections
        self.log_path = None
        self.log_pos = 0
        self.mode = None            # "new game" / "continue" while open
        self.rows = []              # [(slot, in_use, new, saved, trainer)]
        self.sel_addr = None
        self._next_look = 0.0
        self._next_find = 0.0

    def _newest_log(self):
        base = os.path.join(os.environ.get("APPDATA", ""), "colosseum-launcher", "logs")
        try:
            logs = [os.path.join(base, n) for n in os.listdir(base) if n.startswith("activity-")]
        except OSError:
            return None
        return max(logs, key=os.path.getmtime) if logs else None

    def poll_log(self):
        now = time.monotonic()
        if now < self._next_look:
            return
        self._next_look = now + 0.25
        if self.log_path is None or now > getattr(self, "_next_newest", 0):
            self._next_newest = now + 5.0
            path = self._newest_log()
            if path != self.log_path:
                self.log_path = path
                self.log_pos = 0
        if not self.log_path:
            return
        try:
            size = os.path.getsize(self.log_path)
            if size < self.log_pos:
                self.log_pos = 0
            if size == self.log_pos:
                return
            with open(self.log_path, "rb") as fh:
                fh.seek(self.log_pos)
                data = fh.read()
            self.log_pos = size
        except OSError:
            return
        for line in data.decode("utf-8", "replace").splitlines():
            m = _ROW_RE.search(line)
            if m:
                mode, row = m.group(1), int(m.group(2))
                if row == 0 or mode != self.mode:
                    self.rows = []
                    self.sel_addr = None
                self.mode = mode
                self.rows.append((int(m.group(3)), bool(m.group(4)), bool(m.group(5)),
                                  m.group(6) == "saved", (m.group(7) or "").strip()))
                continue
            if _END_RE.search(line):
                self.mode = None
                self.rows = []
                self.sel_addr = None

    def find_rows(self):
        """rows[]: the list as logged, in the port's memory (the last such list there)."""
        now = time.monotonic()
        if now < self._next_find or not self.rows:
            return None
        self._next_find = now + 1.0
        anchor = next((i for i, r in enumerate(self.rows) if r[4]), None)
        if anchor is not None:
            want, back = self.rows[anchor][4].encode("utf-8") + b"\0", 16 + anchor * SLOT_SIZE
        else:
            want, back = struct.pack("<ii", self.rows[0][0], int(self.rows[0][3])), 0
        found = None
        for start, size in self.sections:
            try:
                data = self.proc.raw(start, size)
            except OSError:
                continue
            hit = data.find(want)
            while hit >= 0:
                off = hit - back
                ok = off >= 0 and off % 4 == 0 and off + SLOT_SIZE * SLOT_ROWS + SEL_AFTER_ROWS + 4 <= len(data)
                for i, (slot, _, new, saved, trainer) in enumerate(self.rows):
                    if not ok:
                        break
                    at = off + i * SLOT_SIZE
                    n, has = struct.unpack_from("<ii", data, at)
                    name = data[at + 16: at + 64].split(b"\0")[0].decode("utf-8", "replace")
                    ok = n == slot and bool(has) == saved and (not trainer or name == trainer)
                if ok:
                    found = start + off          # (rows[] comes after the other lists like it)
                hit = data.find(want, hit + 1)
        if found is not None:
            self.sel_addr = found + SLOT_SIZE * SLOT_ROWS + SEL_AFTER_ROWS
        return found

    def selected(self):
        """The highlighted row's index, or None if it can't be read."""
        if self.sel_addr is None:
            self.find_rows()
        if self.sel_addr is None:
            return None
        try:
            sel = struct.unpack("<i", self.proc.raw(self.sel_addr, 4))[0]
        except OSError:
            self.sel_addr = None
            return None
        if not 0 <= sel < len(self.rows):
            return None
        return sel

    def save_info(self, slot):
        game = "xd/" if profile.XD else ""
        d = os.path.join(os.environ.get("APPDATA", ""), "colo-port",
                         game + ("card-a-%d" % slot if slot > 1 else "card-a"))
        info = {}
        try:
            with open(os.path.join(d, "save-info.txt"), encoding="utf-8") as fh:
                for line in fh:
                    k, _, v = line.rstrip("\r\n").partition("=")
                    info[k] = v
        except OSError:
            pass
        saved = 0
        try:
            for name in os.listdir(d):
                if name.endswith(".dat"):
                    saved = max(saved, os.path.getmtime(os.path.join(d, name)))
        except OSError:
            pass
        return info, saved

    def row_label(self, index):
        slot, in_use, new, saved, trainer = self.rows[index]
        count = len(self.rows)
        if new:
            return ("New save, save %d. Starts a new game on a save of its own; your other saves "
                    "stay as they are. %d of %d" % (slot, index + 1, count))
        info, when = self.save_info(slot)
        words = [info.get("trainer") or trainer or "Save %d" % slot]
        if in_use:
            words.append("in use" if self.mode == "new game" else "last played")
        if self.mode == "new game":
            words.append("starting here overwrites this save")
        detail = info.get("detail", "")
        if detail:
            words.append(detail.replace(" · ", ", ").replace("·", ","))
        elif not saved:
            words.append("no save yet")
        if when and saved:
            t = time.localtime(when)
            words.append("saved %d %s %d, %02d:%02d" % (t.tm_mday, time.strftime("%B", t), t.tm_year,
                                                          t.tm_hour, t.tm_min))
        words.append("save %d" % slot)
        return "%s. %d of %d" % (", ".join(words), index + 1, count)

    def title(self):
        if self.mode == "new game":
            return "New game. Where should the new game be saved?"
        return "Continue. Which save do you want to play?"


class _PBI(ctypes.Structure):
    _fields_ = [("Reserved1", ctypes.c_void_p), ("PebBaseAddress", ctypes.c_void_p),
                ("Reserved2", ctypes.c_void_p * 2), ("UniqueProcessId", ctypes.c_void_p),
                ("Reserved3", ctypes.c_void_p)]


def process_env(proc):
    """The game's environment variables (from its process parameters), or {}."""
    try:
        ntdll = ctypes.WinDLL("ntdll")
        pbi = _PBI()
        got = wintypes.ULONG()
        if ntdll.NtQueryInformationProcess(proc.handle, 0, ctypes.byref(pbi), ctypes.sizeof(pbi),
                                           ctypes.byref(got)) != 0:
            return {}
        params = struct.unpack("<Q", proc.raw(pbi.PebBaseAddress + 0x20, 8))[0]
        env = struct.unpack("<Q", proc.raw(params + 0x80, 8))[0]
        size = struct.unpack("<Q", proc.raw(params + 0x3F0, 8))[0]
        if not env or not 0 < size < 0x100000:
            size = 0x8000
        block = proc.raw(env, size).decode("utf-16-le", "replace")
    except Exception:
        return {}
    out = {}
    for item in block.split("\0"):
        if "=" in item[1:]:
            k, _, v = item.partition("=") if not item.startswith("=") else ("", "", "")
            if k:
                out[k] = v
    return out
