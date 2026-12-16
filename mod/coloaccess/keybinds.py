"""The mod's own keys and controller buttons, which the player can change in the mod settings.

Each action (repeat, party, where you are...) has a keyboard key and may have a controller
button. They are kept in settings.json ("keyboard_keys" and "controller_buttons"); an action
not listed there has its default.

Keyboard keys are chosen by pressing them. Keys the PC port uses for the game (its
bindings.txt: Space X C Shift V F Z Q E Enter 1-4 WASD arrows IJKL G Tab Ctrl...) are
refused, so a mod key never does something in the game as well.

Controller buttons are chosen from a list, as the mod can't take a button away from the game:
the list holds LB with a button the mod's own list doesn't use (the right stick pushed a way,
the triggers...) and the right stick on its own, which the game doesn't use.
"""
import ctypes
import json
import logging
import os

from . import pad as gpad
from . import profile

SETTINGS = profile.user("settings.json")

# (action, words for it, default key)
ACTIONS = [
    ("repeat", "Repeat the last thing said", ord("R")),
    ("party", "Your party", ord("P")),
] + [("mon%d" % n, "Details of party Pokemon %d" % n, 0x70 + n - 1) for n in range(1, 7)] + [
    ("money", "Money", ord("M")),
    ("where", "Where you are", ord("N")),
    ("screen", "Read all the text on screen", ord("T")),
    ("battle", "Everyone's HP in a battle", ord("B")),
    ("next", "Next thing nearby", ord("H")),
    ("prev", "Previous thing nearby", ord("O")),
    ("target", "Beep the way to the one picked", ord("Y")),
    ("autowalk", "Auto walk to the one picked", ord("U")),
    ("describe", "Audio descriptions on or off", ord("9")),
    ("pictures", "Pictures for descriptions on or off", ord("8")),
    ("beeps3d", "3D beeps on or off", ord("7")),
    ("help", "Help with the keys", ord("0")),
]
WORDS = {a: w for a, w, _ in ACTIONS}
DEFAULT_KEYS = {a: k for a, _, k in ACTIONS}

# The keys the PC port gives the game (and Windows), which a mod key may not be.
GAME_KEYS = {0x20, ord("X"), ord("C"), 0x10, 0xA0, 0xA1, ord("V"), ord("F"), ord("Z"), ord("Q"),
             ord("E"), 0x0D, ord("1"), ord("2"), ord("3"), ord("4"), ord("W"), ord("A"), ord("S"),
             ord("D"), 0x25, 0x26, 0x27, 0x28, ord("I"), ord("J"), ord("K"), ord("L"), ord("G"),
             0x09, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5, 0x5B, 0x5C, 0x5D, 0x1B, 0x08,
             0x77, 0x78, 0x7A, 0x7B,      # F8 (co-op), F9, F11 (full screen), F12
             0x14, 0x90, 0x91, 0x2C}      # Caps Lock, Num Lock, Scroll Lock, Print Screen
# Keys never picked up while choosing: mouse buttons and the like
NOT_KEYS = set(range(0, 8)) | {0x10, 0x11, 0x12}    # (the left and right forms are seen instead)

# Controller buttons: id -> (words, buttons that must be held, the button pressed)
LB = gpad.LB
PAD_CHOICES = [
    ("none", "no button", 0, 0),
    ("lb_rs_up", "LB and right stick up", LB, gpad.RS_UP),
    ("lb_rs_down", "LB and right stick down", LB, gpad.RS_DOWN),
    ("lb_rs_left", "LB and right stick left", LB, gpad.RS_LEFT),
    ("lb_rs_right", "LB and right stick right", LB, gpad.RS_RIGHT),
    ("lb_lt", "LB and left trigger", LB, gpad.LT),
    ("lb_rt", "LB and right trigger", LB, gpad.RT),
    ("lb_y", "LB and Y, which the game hears too", LB, gpad.Y),
    ("lb_x", "LB and X, which the game hears too", LB, gpad.X),
    ("lb_back", "LB and Back, which the game hears too", LB, 0x0020),
    ("lb_start", "LB and Start, which the game hears too", LB, 0x0010),
    ("rs_up", "right stick up", 0, gpad.RS_UP),
    ("rs_down", "right stick down", 0, gpad.RS_DOWN),
    ("rs_left", "right stick left", 0, gpad.RS_LEFT),
    ("rs_right", "right stick right", 0, gpad.RS_RIGHT),
    ("r3", "pressing the right stick in, on its own", 0, gpad.R3),
]
PAD = {c[0]: c for c in PAD_CHOICES}
DEFAULT_PAD = {"repeat": "lb_rs_up", "where": "lb_rs_down", "party": "lb_rs_left",
               "screen": "lb_rs_right", "battle": "lb_lt", "help": "lb_rt", "money": "r3"}

_NAMES = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x1B: "Escape", 0x20: "Space",
          0x21: "Page Up", 0x22: "Page Down", 0x23: "End", 0x24: "Home", 0x25: "Left arrow",
          0x26: "Up arrow", 0x27: "Right arrow", 0x28: "Down arrow", 0x2D: "Insert", 0x2E: "Delete",
          0x6A: "numpad star", 0x6B: "numpad plus", 0x6D: "numpad minus", 0x6E: "numpad dot",
          0x6F: "numpad slash", 0xBA: "semicolon", 0xBB: "equals", 0xBC: "comma", 0xBD: "minus",
          0xBE: "full stop", 0xBF: "slash", 0xC0: "apostrophe", 0xDB: "left bracket",
          0xDC: "backslash", 0xDD: "right bracket", 0xDE: "hash", 0xDF: "backtick",
          0xE2: "backslash", 0xA0: "left Shift", 0xA1: "right Shift", 0xA2: "left Ctrl",
          0xA3: "right Ctrl", 0xA4: "left Alt", 0xA5: "right Alt", 0x5B: "Windows key",
          0x14: "Caps Lock", 0x90: "Num Lock", 0x91: "Scroll Lock", 0x2C: "Print Screen",
          0x13: "Pause"}


def key_name(vk):
    if not vk:
        return "no key"
    if ord("0") <= vk <= ord("9") or ord("A") <= vk <= ord("Z"):
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return "F%d" % (vk - 0x6F)
    if 0x60 <= vk <= 0x69:
        return "numpad %d" % (vk - 0x60)
    if vk in _NAMES:
        return _NAMES[vk]
    try:
        user32 = ctypes.windll.user32
        scan = user32.MapVirtualKeyW(vk, 0)
        buf = ctypes.create_unicode_buffer(64)
        if scan and user32.GetKeyNameTextW(scan << 16, buf, 64):
            return buf.value
    except Exception:
        pass
    return "key %d" % vk


def _load():
    try:
        with open(SETTINGS, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save(key, value):
    try:
        settings = _load()
        settings[key] = value
        with open(SETTINGS, "w", encoding="utf-8") as fh:
            json.dump(settings, fh)
    except (OSError, ValueError, TypeError):
        logging.exception("keybinds: saving")


class Binds:
    def __init__(self):
        saved = _load()
        self.keys = dict(DEFAULT_KEYS)
        for a, k in (saved.get("keyboard_keys") or {}).items():
            if a in self.keys and isinstance(k, int):
                self.keys[a] = k
        self.pad = {a: DEFAULT_PAD.get(a, "none") for a in WORDS}
        for a, c in (saved.get("controller_buttons") or {}).items():
            if a in self.pad and c in PAD:
                self.pad[a] = c
        if self.pad.get("money", "none") == "none" and "r3" not in self.pad.values():
            self.pad["money"] = "r3"        # (added later: money on the right stick pressed in)

    # ---- keyboard

    def key_codes(self):
        """{action: key} for the Keys watcher (no key: left out)."""
        return {a: k for a, k in self.keys.items() if k}

    def set_key(self, action, vk):
        """Give an action a key; one that had it swaps to this one's old key. Returns the action
        it was taken from, or None."""
        old = self.keys.get(action, 0)
        other = next((a for a, k in self.keys.items() if k == vk and a != action), None)
        self.keys[action] = vk
        if other:
            self.keys[other] = old
        _save("keyboard_keys", self.keys)
        return other

    def reset_key(self, action):
        return self.set_key(action, DEFAULT_KEYS[action])

    # ---- controller

    def pad_words(self, action):
        return PAD[self.pad.get(action, "none")][1]

    def step_pad(self, action, step):
        """The next (step 1) or previous (-1) button in the list for an action. A button another
        action has is passed over. Returns its words."""
        ids = [c[0] for c in PAD_CHOICES]
        taken = {c for a, c in self.pad.items() if a != action and c != "none"}
        at = ids.index(self.pad.get(action, "none"))
        for _ in ids:
            at = (at + step) % len(ids)
            if ids[at] not in taken:
                break
        self.pad[action] = ids[at]
        _save("controller_buttons", self.pad)
        return self.pad_words(action)

    def pad_pressed(self, held, pressed):
        """Actions whose controller button was just pressed."""
        hits = []
        for action, cid in self.pad.items():
            _, _, need, button = PAD[cid]
            if button and pressed & button and held & need == need:
                if not need and held & LB:
                    continue                # (with LB held these buttons do the list's things)
                hits.append(action)
        return hits

    def lb_buttons(self):
        """Buttons that do a mod action with LB held (so the list leaves them alone)."""
        out = 0
        for cid in self.pad.values():
            _, _, need, button = PAD[cid]
            if need & LB:
                out |= button
        return out

    # ---- help

    def help_keys(self):
        parts = []
        for a, words, _ in ACTIONS:
            k = self.keys.get(a)
            line = "%s: %s" % (key_name(k), words.lower()) if k else "%s: no key" % words
            pad = self.pad.get(a, "none")
            if pad != "none":
                line += ", or %s on the controller" % PAD[pad][1].split(",")[0]
            parts.append(line + ".")
        return " ".join(parts)
