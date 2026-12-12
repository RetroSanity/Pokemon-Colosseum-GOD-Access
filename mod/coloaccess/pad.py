"""Reading the game controller directly (XInput), for the entity list.

The PC port reads the controller itself; dpad.py keeps the D-pad from it while LB is held.
While the left bumper is held, the list uses the right stick (which the game does
not use there) and the stick buttons, so nothing happens in the game by accident.
"""
import ctypes
from ctypes import wintypes

UP, DOWN, LEFT, RIGHT = 0x0001, 0x0002, 0x0004, 0x0008
LB, RB = 0x0100, 0x0200
L3, R3 = 0x0040, 0x0080       # pressing the sticks in
A, B, X, Y = 0x1000, 0x2000, 0x4000, 0x8000
# The right stick pushed one way, as if it were buttons (for the list while LB is held:
# the PC port gives the D-pad to the game, but the game does not use the right stick there).
RS_UP, RS_DOWN, RS_LEFT, RS_RIGHT = 0x10000, 0x20000, 0x40000, 0x80000
LT, RT = 0x100000, 0x200000   # the triggers, pulled most of the way
RS_ON, RS_OFF = 20000, 12000      # how far it must go to count, and come back to let go


class _Gamepad(ctypes.Structure):
    _fields_ = [("wButtons", wintypes.WORD), ("bLeftTrigger", ctypes.c_ubyte),
                ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short),
                ("sThumbRY", ctypes.c_short)]


class _State(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", _Gamepad)]


def _load():
    for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            return ctypes.WinDLL(name)
        except OSError:
            continue
    return None


class Pad:
    """Buttons held on the first connected controller, and which were just pressed."""

    def __init__(self):
        self.dll = _load()
        self.held = 0
        self.stick = (0, 0)       # left stick, -32768 to 32767 each way
        self.slot = None
        self._retry = 0
        self._rs = 0

    def _read(self):
        if not self.dll:
            return 0
        state = _State()
        slots = [self.slot] if self.slot is not None else range(4)
        for slot in slots:
            if self.dll.XInputGetState(slot, ctypes.byref(state)) == 0:
                self.slot = slot
                self.stick = (state.Gamepad.sThumbLX, state.Gamepad.sThumbLY)
                trig = (LT if state.Gamepad.bLeftTrigger > 120 else 0) | \
                    (RT if state.Gamepad.bRightTrigger > 120 else 0)
                return state.Gamepad.wButtons | trig | self._right_stick(state.Gamepad.sThumbRX,
                                                                         state.Gamepad.sThumbRY)
        # Lost it: look on every slot again, now and then.
        self._retry += 1
        if self._retry >= 20:
            self._retry = 0
            self.slot = None
        return 0

    def _right_stick(self, x, y):
        """The right stick as four buttons, with a little give so it does not flicker."""
        bits = 0
        for bit, value in ((RS_RIGHT, x), (RS_LEFT, -x), (RS_UP, y), (RS_DOWN, -y)):
            if value > RS_ON or (self._rs & bit and value > RS_OFF):
                bits |= bit
        # Only the stronger direction, so a diagonal push does not do two things.
        if bits & (RS_LEFT | RS_RIGHT) and bits & (RS_UP | RS_DOWN):
            bits &= (RS_LEFT | RS_RIGHT) if abs(x) >= abs(y) else (RS_UP | RS_DOWN)
        self._rs = bits
        return bits

    def poll(self):
        """Returns (held, newly pressed, just released) button masks."""
        now = self._read()
        pressed = now & ~self.held
        released = self.held & ~now
        self.held = now
        return now, pressed, released
