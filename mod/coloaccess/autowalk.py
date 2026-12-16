"""Auto walk: holding the game's keyboard walking keys (W A S D) to steer the player.

The PC port reads W, A, S and D as the main stick pushed up, left, down and right (relative to
the camera, like the stick), so holding one or two of them walks in one of eight directions.
The mod picks, every moment, the one of those eight closest to the way it wants to go.
Keys are only ever held while the game's own window is in front, so nothing is typed into
another window.
"""
import ctypes
import math
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")

SCANS = {"up": 0x11, "left": 0x1E, "down": 0x1F, "right": 0x20,   # W A S D
         "walk": 0x1D}                                                # left Ctrl: half tilt, walking


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(name, up):
    inp = INPUT(type=1)
    inp.ki = KEYBDINPUT(0, SCANS[name], 0x0008 | (0x0002 if up else 0), 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


# The eight ways, as an angle on the stick (0 = up, clockwise) and the keys for it.
WAYS = [(i * math.pi / 4, keys) for i, keys in enumerate((
    {"up"}, {"up", "right"}, {"right"}, {"down", "right"},
    {"down"}, {"down", "left"}, {"left"}, {"up", "left"}))]


class AutoWalker:
    def __init__(self):
        self.held = set()
        self.walking = False
        self.way = None             # index into WAYS being held
        self.acc = 0.0              # share carried over between the two nearest ways
        self.sneak = False          # walk (half tilt) rather than run: creeping up on a
                                    # Pokémon that runs off when you run at it (Bonsly)

    def hold(self, keys):
        keys = set(keys)
        if keys and self.sneak:
            keys.add("walk")
        for key in list(self.held):
            if key not in keys:
                _send(key, True)
                self.held.discard(key)
        for key in keys:
            if key not in self.held:
                _send(key, False)
                self.held.add(key)

    def release(self):
        self.hold(set())
        self.way = None

    def stop(self):
        self.walking = False
        self.sneak = False
        self.release()

    def steer(self, up_amount, right_amount):
        """Walk as if pushing the stick by (up_amount, right_amount). Only eight ways can be
        held with keys, so when the way wanted lies between two of them, the two are taken in
        turns, each for its share of the time: on average you go the way wanted, which keeps
        you off the walls of narrow corridors."""
        angle = math.atan2(right_amount, up_amount) % (2 * math.pi)
        step = math.pi / 4
        lower = int(angle // step) % 8
        share = (angle - lower * step) / step         # 0: all `lower`, 1: all the next one
        self.acc += share
        if self.acc >= 1.0:
            self.acc -= 1.0
            way = (lower + 1) % 8
        else:
            way = lower
        self.way = way
        self.hold(WAYS[way][1])

    def toward(self, up_amount, right_amount):
        """The nearest of the eight ways, held (for a single quick turn)."""
        angle = math.atan2(right_amount, up_amount) % (2 * math.pi)
        best = min(range(8), key=lambda i: _gap(angle, WAYS[i][0]))
        self.way = best
        self.hold(WAYS[best][1])


def _gap(a, b):
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)
