"""Walking the player to a chosen spot by holding the arrow keys.

Dolphin's controller 1 also reads the keyboard's arrow keys as the main
stick, so holding them here moves the player just as the stick would.
"""
import ctypes
import math
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")

# Arrow keys, as the extended scan codes DirectInput expects.
SCANS = {"up": 0x48, "down": 0x50, "left": 0x4B, "right": 0x4D}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(name, up):
    flags = 0x0008 | 0x0001 | (0x0002 if up else 0)   # scan code, extended, key up
    inp = INPUT(type=1)
    inp.ki = KEYBDINPUT(0, SCANS[name], flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def press_a():
    """Tap the game's A button (the space bar on the keyboard)."""
    for up in (False, True):
        inp = INPUT(type=1)
        inp.ki = KEYBDINPUT(0, 0x39, 0x0008 | (0x0002 if up else 0), 0, 0)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.08)


class Walker:
    ARRIVE = 9.0        # close enough, in world units (about one step)
    CORNER = 5.0        # how close to get to a turning point on the way
    STUCK = 1.2         # seconds without moving before giving up
    LIMIT = 90.0        # seconds before giving up anyway

    def __init__(self):
        self.held = set()
        self.goal = None

    @property
    def walking(self):
        return self.goal is not None

    def start(self, name, x, z, via=(), near=None, face=None):
        """Walk to (x, z), first passing through the points in `via`.
        `near` is how close counts as there (people and things cannot be
        walked into); `face` is a point to turn towards on arrival."""
        self.goal = (name, x, z)
        self.face = face
        self.facing = False
        self.near = near or self.ARRIVE
        self.via = list(via)
        self.started = time.monotonic()
        self.still_since = self.started
        self.best = None
        self.detour = []          # [(keys, until)] tried when something is in the way
        self.detours_used = 0

    def stop(self):
        self.goal = None
        self._hold(set())

    def press_a(self):
        press_a()

    def _hold(self, wanted):
        for key in list(self.held):
            if key not in wanted:
                _send(key, True)
                self.held.discard(key)
        for key in wanted:
            if key not in self.held:
                _send(key, False)
                self.held.add(key)

    def step(self, hero, axes):
        """Steer one tick. Returns None while walking, else 'arrived',
        'blocked' or 'gave up'."""
        name, x, z = self.goal
        now = time.monotonic()
        if self.facing:
            if self.detour and now < self.detour[0][1]:
                return None
            self.stop()
            return "arrived"
        if self.via and not self.face and math.hypot(x - hero[0], z - hero[2]) < self.near:
            self.via = []           # already close enough to the end
        if self.via:
            x, z = self.via[0]
        dx, dz = x - hero[0], z - hero[2]
        dist = math.hypot(dx, dz)
        if dist < (self.CORNER if self.via else self.near):
            if self.via:
                self.via.pop(0)
                self.detours_used = 0
                self.best = None
                return None
            if self.face:
                # Turn to face the thing with a short push towards it.
                self.facing = True
                keys = self._keys_towards(self.face[0] - hero[0], self.face[1] - hero[2], axes)
                self.detour = [(keys, now + 0.25)]
                self._hold(keys)
                return None
            self.stop()
            return "arrived"
        # Stuck means not getting any nearer to where we are heading (just
        # moving is not enough: pushing against someone jiggles you about).
        if self.best is None or dist < self.best - 1.0:
            self.best = dist
            self.still_since = now
        if now - self.started > self.LIMIT:
            self.stop()
            return "gave up"
        (ux, uz), (rx, rz) = axes
        u = (dx * ux + dz * uz) / dist
        r = (dx * rx + dz * rz) / dist
        direct = self._keys_towards(dx, dz, axes)
        # Following a detour round something?
        while self.detour and now >= self.detour[0][1]:
            self.detour.pop(0)
            self.still_since = now
            self.best = None
        if self.detour:
            self._hold(self.detour[0][0])
            return None
        if now - self.still_since > self.STUCK:
            if self.detours_used >= 2:
                self.stop()
                return "blocked"
            self.detours_used += 1
            self._plan_detour(u, r, now)
            return None
        self._hold(direct)
        return None

    DIRECTIONS = [{"up"}, {"up", "right"}, {"right"}, {"down", "right"},
                  {"down"}, {"down", "left"}, {"left"}, {"up", "left"}]

    @staticmethod
    def _keys_towards(dx, dz, axes):
        """Arrow keys for a direction. The keys only give 8 directions, so
        for anything in between it switches quickly between the two nearest
        ones, in proportion, which walks a straight line at any angle."""
        (ux, uz), (rx, rz) = axes
        dist = math.hypot(dx, dz) or 1.0
        u = (dx * ux + dz * uz) / dist
        r = (dx * rx + dz * rz) / dist
        sector = (math.degrees(math.atan2(r, u)) % 360) / 45.0
        base = int(sector) % 8
        frac = sector - int(sector)
        phase = (time.monotonic() * 4.0) % 1.0      # a quarter-second cycle
        index = (base + 1) % 8 if phase < frac else base
        return set(Walker.DIRECTIONS[index])

    def _plan_detour(self, u, r, now):
        """Slide along whatever is in the way for a moment, trying a
        different way each time: sideways one way, then the other, then back
        and sideways."""
        vertical = "up" if u >= 0 else "down"
        sideways = "right" if r >= 0 else "left"
        other = "left" if sideways == "right" else "right"
        back = "down" if vertical == "up" else "up"
        if abs(u) >= abs(r):
            plans = [{sideways}, {other}, {back, sideways}]
        else:
            plans = [{vertical}, {back}, {back, sideways}]
        start = self.detours_used - 1
        chosen = plans[start % len(plans):] + plans[:start % len(plans)]
        self.detour = [(chosen[0], now + 0.9)]
