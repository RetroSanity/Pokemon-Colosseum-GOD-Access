"""Pokemon Colosseum Access: speaks the game through NVDA.

Run it next to the PC port (colosseum.exe). It watches the game's memory and reads out text boxes,
the highlighted menu entry and where you are, and answers hotkeys pressed
while the game is the active window.
"""
import ctypes
import json
import re
import logging
import math
import os
import sys
import time

from .mem import Memory, NotReady
from .procmem import find_pid
from .game import Game, room_name, describe_pokemon, char_word, STAT_NAMES, PICTURE_MENUS, PC_BOX_MENU, PC_ACTION_MENU, PC_CONFIRM_MENU, PC_ITEM_MENU, MAIL_MENU, SNAG_LIST_MENU, MEMO_LIST_MENU, MEMO_DETAIL_MENU, SUMMARY_MENU, FORGET_ROW, FORGET_NEW_MOVE
from .speech import Speech
from .text import looks_like_text
from . import pad as gpad
from . import dpad
from . import game as game_mod
from .beacon import Beacon
from .sound3d import Space3D
from .autowalk import AutoWalker, WAYS
from .hostui import process_env, HostUI, SavePicker, HEROES, STARTER_INFO, STARTER_LEVEL, STARTER_HEADINGS, STARTER_HINT
from .describe import Descriptions, page_number
from .capture import Capturer

from . import profile
from . import keybinds
ROOT = profile.ROOT
LOG_FILE = profile.user(profile.LOG_NAME)

user32 = ctypes.WinDLL("user32")

TICK = 0.05
SNEAK_UP_ON = {"bonsly"}         # auto walk creeps up on these (walking, not running)

HELP = ("Keys, while the game is the active window. "
        "R: repeat the last thing said. "
        "P: your party. "
        "F1 to F6: details of that party Pokemon. "
        "M: money. "
        "N: where you are. "
        "T: read all the text on screen. "
        "B: in a battle, everyone's HP. "
        "H and O: next and previous thing nearby, such as doors, people and items, with the way to go. "
        "Y: beep the way to the one you picked. "
        "U: auto walk to the one you picked. "
        "The pause menu has a Mod settings row at the bottom: press right on it to open it. "
        "9: audio descriptions of story scenes on or off. "
        "8: taking pictures of scenes for new descriptions on or off. "
        "7: 3D beeps on or off. "
        "0: this help. "
        "On the controller, hold the left bumper for the list of things nearby. "
        "While holding it, D-pad left and right change the group: people, items, "
        "things to check, doors and exits, and battle spots. D-pad up and down move through the group. "
        "Press the right stick in, still holding the left bumper, for a knock leading you to the one you picked, "
        "or the left stick in to auto walk there. "
        "B stops the knock. Touching the controller stops auto walk. "
        "The knock leads you the way you can walk, round walls, people and other doors: "
        "it plays where the next turn of the way is, from the way you face, best heard with headphones. "
        "Turn until it is straight ahead, when a second higher knock plays, and walk. "
        "In battle, hold the left bumper and press the D-pad: left for your first Pokemon, "
        "up for your second, right for the foe's first, down for the foe's second. "
        "Four rising notes mean a scene has started; four falling notes mean you can move again.")

DIALOGUE_WINDOW = 64     # the game's text box
WORLD_MAP_ROOM = 910     # the map of Orre
COMPANIONS_FILE = os.path.join(ROOT, "companions.json")   # names of people who travel with you
MENU_ROOM = 911          # the area the pause menu's screens are drawn in
BATTLE_CHOICE_MENUS = {75, 76, 255}   # battle: what to do, which move, who to aim at
BATTLE_MENU = 75           # FIGHT, ITEMS, Pokemon, CALL
MOVE_MENU = 76             # the moves
PARTY_MENU = 99            # the party screen
SHIFT_MENU = 109           # SHIFT, SUMMARY... for a Pokemon in battle
BAG_ACTION_MENU = 90       # what to do with a thing from the bag
PORT_LIST_MENU = 231       # the PC port's own text lists
BATTLE_CHOICES = {"PKMN": "Pokémon, to switch", "ITEMS": "Items",
                  "CALL": "Call, to snap your Pokémon out of Hyper Mode or wake it"}
# The pause menu (the Y button in the field) and the menu system's keys, which hold what is pressed
# on the controller or the keyboard as the menus see it.
PAUSE_MENU = 65
PAUSE_MENUS = set()               # other menu numbers the pause menu goes by (XD: 87 with the PDA)
PAUSE_LAST = 5                    # its last entry, Exit
SAVE_ROW = 3                      # its Save entry
MENU_KEYS = 0x80404ADC           # u16: 1 up, 2 down, 4 left, 8 right, 0x10 A, 0x20 B
K_UP, K_DOWN, K_LEFT, K_RIGHT = 1, 2, 4, 8
DOOR_REACH = 22                   # a door's listed place is this far in front of its trigger
SCENE_ROOMS = set()               # areas that are only a story scene (XD's opening)
BROADCASTERS = {"VENUS"}     # people heard on TV in scenes, not standing nearby
PAUSE_WRAPS = False               # XD's pause menu goes round by itself (top to bottom and back)
CURSOR_AT = (0x95, 1)             # where a window keeps its cursor: offset, bytes
BUMP_RADIUS = 4.5                # how big a thing you walked into is taken to be
BUMPS_FILE = profile.user("learned_obstacles.json")
DEV_AIM_FLAG = os.path.join(profile.CODE_ROOT, "dev", "aim_on.txt")
DEV_AIM_FILE = os.path.join(profile.CODE_ROOT, "dev", "results", "aim.json")


def load_bumps():
    """Things walked into that the walls don't show, by area, kept between sessions."""
    try:
        with open(BUMPS_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        return {int(k): [tuple(p) for p in v] for k, v in data.items()}
    except (OSError, ValueError, TypeError):
        return {}


def save_bumps(bumps):
    try:
        with open(BUMPS_FILE, "w", encoding="utf-8") as fh:
            json.dump({str(k): [[round(x, 1), round(z, 1)] for x, z in v] for k, v in bumps.items() if v}, fh)
    except (OSError, TypeError):
        pass

# Areas that are menus, the title or its demo, not story scenes: no pictures there.
NOT_SCENES = {None, 0xFFFF, 900, 911, 912, 919, 924, 929, 0x39A, 0x384, 0x39C, 0x3A1}

# The groups of the controller's list, and which kinds of target go in each.
GROUPS = [("People", ("someone",)), ("Items", ("treasure",)),
          ("Things to check", ("object", "plate")), ("Doors and exits", ("door", "exit")),
          ("Battle spots", ("spot",))]


# Menus whose other on-screen text is not read out as it appears.
# Headings drawn above some menus, said when the menu opens (message numbers).
MENU_HEADINGS = {112: 0x2EED,     # "Your name?" over the names to choose from
                 90: 0x135}       # "What would you like to do?" (with a thing from the bag)

QUIET_MENUS = {75, 76, 255, 110, 189, 81, 89, 96}   # 89: the bag (watch_bag), 96: shop list
TITLE_WINDOW = 21           # the title screen's "PRESS START"
NAME_SCREEN_ROOMS = {929}   # a new game's naming screen (and the port's hero and starter pickers)
PICKER_ROOMS = {929}        # where the port's "Who will you play as?" is looked for
NAME_HELP = "D-pad to choose, A to type, X for %s letters, B to delete, Start when done."
LEVEL_UP_MENU = 81          # the box of stats after "grew to level"
SAVED_MSGS = set()          # "Your progress has been saved!": no warning to save again after it
NOT_SCENE_MSGS = set()      # messages that pop up by themselves but are not a story scene
BAG_MENU = 89               # the bag (see game.bag)
TARGET_MENU = 255           # who a move is aimed at (XD: 92)
HUD_WINDOWS = set()         # signs that hold you until A (XD: 151, new e-mail): said when they come up
TEXT_BOX_MENUS = {16, 64, 80}   # the boxes dialogue and battle messages are written in
YES_NO_MENUS = {17, 18}         # the YES / NO boxes that answer a question
SHOP_LIST = 96              # a shop's things to buy
# Questions the PC draws with its own code, said when their box opens.
PC_QUESTIONS = {38: "How many?"}
PDA_MENU = 114              # the P★DA: Snag List, Strategy Memo, e-mail


GAME_PID = [None]      # colosseum.exe's process id, set once attached


def game_in_front():
    """True while the game's window (or this mod's own window) is the active one."""
    hwnd = user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if GAME_PID[0] and pid.value == GAME_PID[0]:
        return True
    return profile.TITLE in foreground_title()


def game_really_in_front():
    """True only while the game's own window is the active one (it hears the controller then)."""
    hwnd = user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return bool(GAME_PID[0]) and pid.value == GAME_PID[0]


LAUNCHER_PREFS = os.path.join(os.environ.get("APPDATA", ""), "colosseum-launcher", "preferences.json")
_bg_input = [None, 0.0]


def background_input_on():
    """The launcher's "background input" setting: the game hears the controller even when its
    window is not in front."""
    now = time.monotonic()
    if _bg_input[0] is None or now - _bg_input[1] > 10:
        try:
            with open(LAUNCHER_PREFS, encoding="utf-8") as fh:
                _bg_input[0] = bool(json.load(fh).get("settings", {}).get("backgroundInput"))
        except (OSError, ValueError):
            _bg_input[0] = False
        _bg_input[1] = now
    return _bg_input[0]


def foreground_title():
    hwnd = user32.GetForegroundWindow()
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


DNA_FILE = profile.user("dna_samples.json")     # what the Lab's DNA samples turned out to be

def in_front_of(point, spot):
    """Whether a place to stand is in front of a thing's face, a little way out (from
    the thing's spot: (stand x, stand z, face x, face z), 11 out from the face)."""
    sx, sz, fx, fz = spot
    nx, nz = sx - fx, sz - fz
    length = math.hypot(nx, nz)
    if length < 1:
        return True
    nx, nz = nx / length, nz / length
    dx, dz = point[0] - fx, point[1] - fz
    out = dx * nx + dz * nz
    side = abs(dx * nz - dz * nx)
    return 6 <= out <= 17 and side <= 9


class Keys:
    """Edge-triggered key presses, only while the game (or this window) is in front."""

    def __init__(self, names):
        self.set_codes(names)

    def set_codes(self, names):
        self.codes = {name: code for name, code in names.items()}
        self.down = {name: bool(user32.GetAsyncKeyState(code) & 0x8000) for name, code in names.items()}

    def pressed(self):
        # Alt or Ctrl held means a Windows shortcut (Alt+F4 closes the game), not a mod key.
        active = game_in_front() and not (user32.GetAsyncKeyState(0x12) & 0x8000
                                          or user32.GetAsyncKeyState(0x11) & 0x8000)
        hits = []
        for name, code in self.codes.items():
            is_down = bool(user32.GetAsyncKeyState(code) & 0x8000)
            if is_down and not self.down[name] and active:
                hits.append(name)
            self.down[name] = is_down
        return hits


# None of these keys is used by the PC port's keyboard controls (bindings.txt: Space X C Shift V F Z
# Q E Enter 1-4 WASD arrows IJKL G Tab Ctrl), so pressing them does nothing in the game.
KEYS = {"repeat": ord("R"), "party": ord("P"), "money": ord("M"), "where": ord("N"),
        "help": ord("0"), "screen": ord("T"), "battle": ord("B"),
        "next": ord("H"), "prev": ord("O"), "target": ord("Y"), "autowalk": ord("U"),
        "describe": ord("9"), "pictures": ord("8"),
        "beeps3d": ord("7")}
for _n in range(1, 7):
    KEYS["mon%d" % _n] = 0x70 + _n - 1      # F1 to F6


class App:
    def __init__(self, auto=False):
        self.auto = auto              # started by the auto-start helper: stop when the game closes
        self.speech = Speech()
        self.mem = Memory()
        self.game = Game(self.mem)
        self.binds = keybinds.Binds()
        self.keys = Keys(self.binds.key_codes())
        self._capture = None       # choosing a new key: (action, until, keys down when it began)
        self._modsub = None        # in the mod settings' keyboard or controller list
        self.descriptions = Descriptions()
        self.capture = Capturer()
        self._page_key = None         # (message, page) of the dialogue showing now
        self._last_page_of = {}       # text box -> (message, page) last shown, for "after" lines
        self._page_number = 1
        self.connected = False
        self.seen_pages = {}      # message work -> (id, page) last spoken
        self.seen_cursor = {}     # window address -> (menu, position)
        self.room = None
        self.last_text = ""
        self._queue = []
        self._last_start = 0.0
        self._said_at = {}
        self._shared_last = None
        self._shared_since = 0.0
        self._cursor_moved = 0.0
        self._menu_labels = {}
        self._active_labels = set()
        self._screen_known = set()
        self._screen_first = True
        self._dialogue_ptrs = set()
        self._hp = {}
        self._battle_rooms = set()      # areas battles have taken place in
        self._speaker_rooms = {}        # NAME -> areas heard talking in
        try:
            with open(COMPANIONS_FILE, encoding="utf-8") as fh:
                self._companions = set(json.load(fh))
        except (OSError, ValueError):
            self._companions = set()
        self._hp_other = {}             # your Pokemon: (record HP, team list HP, followed)
        self._target = None
        self._highlight = None     # what the list or H and O point at; beeps only after R3 or Y
        self._path = None          # corners on the way to the beeping target
        self._path_for = None
        self._path_at = 0.0
        self._bumps = load_bumps()       # area -> [(x, z)] things walked into while led (kept)
        self._auto_bumps = []            # guesses made while auto walking (forgotten each walk)
        self._short_end = None           # where the way to the thing stops short of it
        self._corner_cue = 0.0
        self._cued = []                  # corners of the way already ticked for
        self._line = []
        self._modrow = False       # on the pause menu's extra "Mod settings" row
        self._modset = None        # in the mod settings: which one
        self._pm_pending = None    # (direction, cursor before, when to look)
        self._pm_keys = 0
        self._pm_cursor = None
        self._starter = None       # the starter picker: (step, index) last said
        self._starter_key = None
        self._starter_due = 0.0
        self._target_index = -1
        self._target_names = []
        self._target_list_room = None
        self._walk = None
        self.walker = AutoWalker()   # auto walk: LB and the left stick pressed in
        self.pad = gpad.Pad()
        # The D-pad reaches the game through the mod, so LB + D-pad (the list) never moves you.
        self.dpad = dpad.DpadForwarder(game_really_in_front)
        self.dpad.start()
        self._group = 0
        self._group_items = []
        self._group_index = 0
        self._list_open = False
        self._name_state = None
        self._map_place = None
        self._quantity = None
        self._levels = {}          # Pokemon (by PID) -> (level, stats)
        self._levelups = []        # stat changes waiting for the game's stat box
        self.beacon = Beacon()
        # The guide sound, as in Resident Access: a knock all round you (OpenAL with HRTF),
        # placed where the next turn of the way is from the way you face.
        self.space = Space3D()
        self.space.volume = self.beacon.volume / 100.0
        self._beacon_done = None      # the target the beacon has finished with
        self._scene = None            # set while the game is running a scene
        self._last_a = 0.0            # when A was last pressed on the controller
        self._battle_seen = 0.0
        self._last_window = 0

    # -------------------------------------------------------------- output

    def say(self, text, capitalise=True, interrupt=None):
        """Queue something to say this tick. interrupt=False waits for what
        is being said to finish; None decides by timing (see flush)."""
        if text:
            if text.startswith("Player ") and text[7:].startswith(("defeated ", "lost ", "was ", "won ")):
                # The PC port's battle-end line says "Player defeated WILLIE!": the hero's own name.
                try:
                    me = self.game.trainer_name()
                except Exception:
                    me = ""
                if me:
                    text = me + text[6:]
            if "team's team" in text:
                text = text.replace("team's team", "team")   # "Your team's team had SPIKES..."
            if capitalise:
                text = text[0].upper() + text[1:]
            self._queue.append((text, interrupt))
            self._said_at[text] = time.monotonic()

    def recently_said(self, text, within=1.5):
        """True if this exact text was spoken moments ago (menus draw their
        entries with the same text boxes that dialogue uses)."""
        when = self._said_at.get(text)
        return when is not None and time.monotonic() - when < within

    def flush(self):
        """Speak what this tick found.

        The first new thing cuts off whatever was being said, unless something
        was only just started: a menu entry and the help line under it often
        change a frame or two apart, and the help line must not cut off the
        entry's name.
        """
        now = time.monotonic()
        battling = None
        for text, forced in self._queue:
            if forced is None:
                # In a battle every line is read to the end: the next one waits its turn
                # instead of cutting it off (the battle doesn't wait for you, the speech does).
                if battling is None:
                    try:
                        battling = bool(self.game.in_battle())
                    except Exception:
                        battling = False
                if battling:
                    forced = False
                    self._battle_line_at = now
            if forced == "user":
                # You moved the cursor: say the new entry now, whatever was being read.
                self.speech.say(text, interrupt=True)
                self._last_start = now
                self._hold_until = 0.0
                continue
            interrupt = now - self._last_start > 0.3 if forced is None else forced
            if now < getattr(self, "_hold_until", 0.0):
                interrupt = False            # someone's line is still being read
            self.speech.say(text, interrupt=interrupt)
            self._last_start = now
        self._queue = []

    # ------------------------------------------------------------- watching

    def resolver(self, code):
        return self.game.variable(code)

    def watch_text(self):
        """Speak each new page of every text box.

        Dialogue boxes are spoken as soon as a new page starts. The shared
        text box that menus use for their help line is also used to draw
        labels all over the screen, so it is only spoken when it has settled
        on one text just after the highlight moved.
        """
        active = set()
        now = time.monotonic()
        self._dialogue_ptrs = set()
        due = getattr(self, "_use_due", None)
        if due and now >= due[0]:
            self._use_due = None
            words = self.game.use_result(due[1])
            if words:
                self.say(words)
        for addr, msg_id, start, page, cur, shared in self.game.message_works():
            if shared:
                continue      # its text is picked up by watch_screen instead
            if msg_id in self.game.RESULT_TEMPLATES:
                # Something was used on a Pokemon: say what it did (once its HP has moved).
                if self.seen_pages.get(addr) != (msg_id, page):
                    self.seen_pages[addr] = (msg_id, page)
                    snap = getattr(self, "_use_snap", None)
                    if snap:
                        self._use_due = (now + 0.8, snap)
                active.add(addr)
                continue
            self._last_box_seen = now
            active.add(addr)
            self._dialogue_ptrs.add(start)
            key = (msg_id, page)
            if self.seen_pages.get(addr) == key:
                continue
            checking = False
            if addr not in self.seen_pages and self.room is not None and self.room < 0x300 \
                    and not self.game.in_battle():
                # A box that opens without you pressing A (to talk or check something) is
                # the story talking: a scene is going until you walk about again. (A box that
                # follows straight on from one you opened with A, like the nurse's welcome
                # after the person beside her, is still that talk.)
                chained = getattr(self, "_chat_from_a", False) and \
                    now - getattr(self, "_last_box_seen", -99) < 2.0
                if now - getattr(self, "_last_a", -99) > 1.5 and not chained:
                    self._scene_at = now
                    self._talk_box = None
                    self._chat_from_a = False
                else:
                    checking = True       # you pressed A: maybe at a thing to check
                    self._talk_box = addr  # ...or at someone: they are the one talking
                    self._chat_from_a = True
            self.seen_pages[addr] = key
            text = self.game.page_text(page, self.resolver)
            if text and "door is locked" in text.lower():
                self.door_locked()
            elif text and now - getattr(self, "_bag_use_at", -99) < 4.0:
                # Something was just used from the bag (a key on a door, say): doors
                # here that were locked may not be any more.
                self._bag_use_at = -99
                self.doors_opened()
            if not looks_like_text(text) or self.recently_said(text):
                continue
            if checking:
                self.learn_thing(text)
            learning = re.match(r"^(.+?) is trying to learn (.+?)\.?$", text or "") or \
                re.match(r"^(.+?) wants to learn the move (.+?)\.?$", text or "")
            if learning:
                self.game.learning = learning.group(1).strip()   # for the move to forget
                self.game.learning_move = learning.group(2).strip()
                self.game.learning_at = time.monotonic()
            joined = re.match(r"^([A-Z][A-Za-z.'\- ]{0,18}) became a partner!", text or "")
            if joined:
                self.add_companion(joined.group(1))
            self.learn_speaker(text, talking=addr == getattr(self, "_talk_box", None))
            described = self.describe_page(msg_id, start, page)
            if described:
                self.say(described)
            self._last_page_of[addr] = (msg_id, self._page_number)
            self._page_key = (msg_id, self._page_number)
            if self.room not in NOT_SCENES and not self.game.in_battle():
                self.capture.page(now, msg_id, self._page_number, text, self.room, self.place_name())
            self.last_text = text
            self._page_time = now
            self.say(text)
            after = getattr(self.game, "page_after", None)
            extra = after(msg_id) if after and msg_id else None
            if extra:
                self.say(extra)
            dna = re.search(r"DNA SAMPLE was that of ([A-Z]+)", text)
            if dna:
                self.note_dna(dna.group(1).capitalize())
            if re.match(r"^[A-Z][A-Za-z.'\- ]{1,18}: ", text) and (
                    self.game.in_battle() or (msg_id and 30000 <= msg_id < 31000)):
                # Your partner (or anyone) talking in battle: the game moves on to the next
                # line by itself, so let them finish before the next one is read.
                self._hold_until = now + 0.8 + len(text) * 0.065
        if not active:
            self._page_key = None
        for addr in list(self.seen_pages):
            if addr not in active:
                del self.seen_pages[addr]
                last = self._last_page_of.pop(addr, None)
                after = self.descriptions.after_page(*last) if last else None
                if after:
                    self.say(after, interrupt=False)

    def watch_help(self):
        """The help line under menus (the shared text box), once it has settled.

        The Dolphin version read it from the text-log patch; the PC port has no patch,
        so it is read from the text box itself. It must stay the same for a moment,
        since the same box is sometimes used to draw other labels.
        """
        now = time.monotonic()
        current = None
        for addr, msg_id, start, page, cur, shared in self.game.message_works():
            if shared:
                current = (msg_id, page)
                break
        if current != getattr(self, "_help_seen", None):
            self._help_seen = current
            self._help_since = now
            return
        if current is None or current == getattr(self, "_help_said", None):
            return
        if now - self._help_since < 0.25:
            return
        self._help_said = current
        if self.game.active_window_id() in QUIET_MENUS:
            return
        text = self.game.page_text(current[1], self.resolver)
        if not looks_like_text(text) or text in self._active_labels or self.recently_said(text, 2.0):
            return
        # Help lines are sentences; the box also draws short labels (such as the
        # pause menu's), which the menu reading covers.
        if len(text.split()) < 3 or text.rstrip()[-1:] not in ".!?":
            return
        item = self.game.item_for_description(text)
        if item and self.game.active_window_id() != 96:
            text = "%s. %s" % (item[0], text)
            self.say(text)          # an item: its name comes first, so it can cut in
        else:
            self.say(text, interrupt=False)   # after the highlighted entry, not over it

    # ------------------------------------------------------- mod settings

    def mod_settings(self):
        """[(name, how it is set now, change it by +1 or -1)] for the mod settings on the pause menu.
        A change returns None when the setting is not available."""
        def switch(toggle):
            return lambda step: toggle()
        b = self.beacon
        return [
            ("Audio descriptions", "on" if self.descriptions.on else "off", switch(self.descriptions.toggle)),
            ("Pictures for new descriptions", "on" if self.capture.on else "off", switch(self.capture.toggle)),
            ("3D beeps", "on" if (b.use_3d and (self.space.available or b.binaural is not None))
             else "off", switch(b.toggle_3d)),
            ("Beep volume", "%d percent" % b.volume, self.change_volume),
            ("Keyboard keys", "press right to change them", lambda step: self.open_binds("keyboard")),
            ("Controller buttons", "press right to change them", lambda step: self.open_binds("controller")),
        ]

    # ---- the mod's keys and buttons (mod settings: Keyboard keys, Controller buttons)

    def open_binds(self, kind):
        self._modsub = (kind, 0)
        if kind == "keyboard":
            intro = ("Keyboard keys. Up and down to choose, right then press the new key, "
                     "left for its first key. ")
        else:
            intro = "Controller buttons. Up and down to choose, left and right to change the button. "
        self.say_bind(intro)
        return True

    def bind_rows(self):
        return [None] + [a for a, _, _ in keybinds.ACTIONS]

    def say_bind(self, prefix=""):
        kind, at = self._modsub
        action = self.bind_rows()[at]
        if action is None:
            text = "Back to mod settings, press right."
        elif kind == "keyboard":
            text = "%s, %s." % (keybinds.WORDS[action], keybinds.key_name(self.binds.keys.get(action)))
        else:
            text = "%s, %s." % (keybinds.WORDS[action], self.binds.pad_words(action))
        self.speech.say(prefix + text, interrupt=True)

    def binds_input(self, pressed):
        """Up, down, left and right in the keyboard or controller list."""
        kind, at = self._modsub
        rows = self.bind_rows()
        if pressed & (K_UP | K_DOWN):
            self._capture = None
            at = (at + (1 if pressed & K_DOWN else -1)) % len(rows)
            self._modsub = (kind, at)
            self.say_bind()
            return
        if not pressed & (K_LEFT | K_RIGHT):
            return
        action = rows[at]
        if action is None:
            self._modsub = None
            self._capture = None
            self.say_mod_setting()
            return
        if kind == "controller":
            words = self.binds.step_pad(action, 1 if pressed & K_RIGHT else -1)
            self.speech.say(words + ".", interrupt=True)
        elif pressed & K_RIGHT:
            self._capture = (action, time.monotonic() + 10, self._keys_down())
            self.speech.say("Press the new key for %s. Escape to leave it as it is."
                            % keybinds.WORDS[action].lower(), interrupt=True)
        else:
            self._capture = None
            other = self.binds.reset_key(action)
            self.keys.set_codes(self.binds.key_codes())
            words = "%s, %s." % (keybinds.WORDS[action], keybinds.key_name(self.binds.keys[action]))
            if other:
                words += " %s now has %s." % (keybinds.WORDS[other], keybinds.key_name(self.binds.keys[other]))
            self.speech.say(words, interrupt=True)

    @staticmethod
    def _keys_down():
        return {vk for vk in range(8, 0xFF) if user32.GetAsyncKeyState(vk) & 0x8000}

    def watch_key_capture(self):
        """Choosing a new key: the next key pressed (one the game doesn't use)."""
        if self._capture is None:
            return
        action, until, before = self._capture
        if time.monotonic() > until:
            self._capture = None
            self.speech.say("No key pressed: %s stays %s." % (
                keybinds.WORDS[action].lower(), keybinds.key_name(self.binds.keys.get(action))), interrupt=True)
            return
        down = self._keys_down()
        new = sorted(vk for vk in down - before if vk not in keybinds.NOT_KEYS)
        self._capture = (action, until, down)
        if not new:
            return
        new = [vk for vk in new if vk not in (0x25, 0x26, 0x27, 0x28)]   # (the menu's arrows)
        if not new:
            return
        vk = new[0]
        if vk == 0x1B:
            self._capture = None
            self.speech.say("Left as %s." % keybinds.key_name(self.binds.keys.get(action)), interrupt=True)
            return
        if vk in keybinds.GAME_KEYS:
            self.speech.say("%s is used by the game. Press another key, or Escape." % keybinds.key_name(vk),
                            interrupt=True)
            return
        self._capture = None
        other = self.binds.set_key(action, vk)
        self.keys.set_codes(self.binds.key_codes())
        words = "%s is now %s." % (keybinds.WORDS[action], keybinds.key_name(vk))
        if other:
            words += " %s, which had it, now has %s." % (
                keybinds.WORDS[other], keybinds.key_name(self.binds.keys.get(other)))
        self.speech.say(words, interrupt=True)

    def help_text(self):
        rest = HELP[HELP.index("On the controller"):]
        return ("Keys, while the game is the active window. " + self.binds.help_keys() +
                " The pause menu has a Mod settings row at the bottom: press right on it to open it. "
                "There you can change these keys and the controller buttons. " + rest)

    def change_volume(self, step):
        value = self.beacon.change_volume(step)
        self.space.volume = value / 100.0
        return value

    def guide_quiet(self):
        self.beacon.quiet()
        self.space.quiet()

    def guide_3d(self):
        """The knock all round you is in use (OpenAL running and 3D switched on)."""
        return self.space.available and self.beacon.use_3d

    def say_mod_setting(self, prefix=""):
        name, value, _ = self.mod_settings()[self._modset]
        self.speech.say("%s%s, %s." % (prefix, name, value), interrupt=True)

    def pause_last(self, win):
        """The pause menu's last row (Exit)."""
        if PAUSE_WRAPS:
            try:
                texts = self.game.window_texts(win["addr"])
            except Exception:
                texts = []
            if len(texts) >= 2:
                return len(texts) - 1
        # The PC port adds SETTINGS and QUIT (each can be switched off): the window knows its rows.
        try:
            n = self.mem.u8(win["addr"] + game_mod.PAUSE_COUNT_AT)
        except Exception:
            n = 0
        if 4 <= n <= 9:
            self._pause_labels(n)
            return n - 1
        return PAUSE_LAST

    def _pause_labels(self, n):
        """The pause menu's row names for n rows (they are pictures, so the mod names them)."""
        if getattr(self, "_pause_n", None) == n:
            return
        self._pause_n = n
        names = ["Pokémon", "PDA", "Items", "Save"]
        extra = ["Settings", "Quit"]
        if n == 6:
            try:
                env = process_env(self.mem.proc)
            except Exception:
                env = {}
            extra = ["Quit"] if env.get("COLO_SETTINGS_MENU") == "0" else ["Settings"]
        names = (names + extra)[:n - 1] + ["Exit"]
        PICTURE_MENUS[PAUSE_MENU] = names

    def watch_pause_menu(self):
        """An extra row at the bottom of the pause menu, "Mod settings", and the menu wrapping
        round: down from Exit goes to Mod settings and on to the top, up from the top to
        Mod settings. The game's menu has no such row, so the mod keeps the game's cursor on
        Exit while it is chosen. Right opens it; then up and down choose a setting and left
        and right switch it."""
        g = self.game
        win = None
        pm = g.active_window_id()
        if pm == PAUSE_MENU or pm in PAUSE_MENUS:
            win = next((w for w in g.windows() if w["menu"] == pm and w["state"] == 7
                        and not w["closing"]), None)
        if win is None:
            self._modrow, self._modset, self._pm_pending, self._pm_cursor = False, None, None, None
            self._modsub = None
            if self._capture is not None:
                self._capture = None
            self._pm_keys = g.m.u16(MENU_KEYS)
            return
        keys = g.m.u16(MENU_KEYS)
        pressed = keys & ~self._pm_keys
        self._pm_keys = keys
        cursor = win["cursor"]
        now = time.monotonic()

        last = self.pause_last(win)

        def put_cursor(value):
            off, size = CURSOR_AT
            self.mem.write(win["addr"] + off, value.to_bytes(size, "big"))
            self.seen_cursor[win["addr"]] = (pm, value)

        def exit_words():
            labels = PICTURE_MENUS.get(pm)
            if labels and last < len(labels):
                return labels[last]
            return g.menu_label(dict(win, top=0, cursor=last)) or "Exit"

        if self._modset is not None:
            # In the settings: the game's cursor stays on Exit underneath.
            if cursor != last:
                put_cursor(last)
            if self._modsub is not None:
                self.binds_input(pressed)
                self._pm_cursor = last
                return
            items = self.mod_settings()
            if pressed & (K_UP | K_DOWN):
                self._modset = (self._modset + (1 if pressed & K_DOWN else -1)) % len(items)
                self.say_mod_setting()
            elif pressed & (K_LEFT | K_RIGHT):
                name, value, change = items[self._modset]
                if change(1 if pressed & K_RIGHT else -1) is None:
                    self.speech.say("%s is not available." % name, interrupt=True)
                elif self._modsub is None:
                    self.say_mod_setting()
            self._pm_cursor = last
            return

        if PAUSE_WRAPS:
            # A menu that goes round by itself: watch the cursor jump from one end to the other.
            before = self._pm_cursor
            if before is not None and cursor != before:
                if self._modrow:
                    self._modrow = False
                    if cursor == 0:
                        self.seen_cursor.pop(win["addr"], None)   # on to the top: let it be read
                    else:
                        put_cursor(last)                           # back up to Exit
                        self.speech.say(exit_words(), interrupt=True)
                        cursor = last
                elif before == last and cursor == 0 and last >= 2:
                    put_cursor(last)
                    self._modrow = True
                    self.speech.say("Mod settings. Press right to open.", interrupt=True)
                elif before == 0 and cursor == last and last >= 2:
                    self.seen_cursor[win["addr"]] = (pm, last)
                    self._modrow = True
                    self.speech.say("Mod settings. Press right to open.", interrupt=True)
            if self._modrow:
                cursor = last
                if pressed & K_RIGHT:
                    self._modset = 0
                    self.say_mod_setting("Mod settings. Up and down to choose, left and right to "
                                         "switch, B to leave. ")
            self._pm_cursor = cursor
            return
        if self._pm_pending and now >= self._pm_pending[2]:
            direction, before, _ = self._pm_pending
            self._pm_pending = None
            if self._modrow:
                self._modrow = False
                if direction == "down":
                    put_cursor(0)               # round to the top
                    self.seen_cursor.pop(win["addr"], None)   # let the menu reading say it
                else:
                    put_cursor(last)            # back up to Exit (the game moved one too far)
                    self.speech.say(exit_words(), interrupt=True)
            elif direction == "down" and before == last and cursor == last:
                self._modrow = True
                self.speech.say("Mod settings. Press right to open.", interrupt=True)
            elif direction == "up" and before == 0 and cursor == 0:
                put_cursor(last)
                self._modrow = True
                self.speech.say("Mod settings. Press right to open.", interrupt=True)
            cursor = win["cursor"] if not self._modrow else last
        elif pressed & (K_UP | K_DOWN) and not self._pm_pending:
            before = self._pm_cursor if self._pm_cursor is not None else cursor
            if self._modrow or before in (0, last):
                # Look a moment later, once the game has moved its cursor (or not).
                self._pm_pending = ("down" if pressed & K_DOWN else "up", before, now + 0.12)
        elif pressed & K_RIGHT and self._modrow:
            self._modset = 0
            self.say_mod_setting("Mod settings. Up and down to choose, left and right to switch, "
                                 "B to leave. ")
        self._pm_cursor = cursor

    def watch_hud(self, active):
        """Say when a sign pops up that you can walk about with (XD's new e-mail)."""
        up = active in HUD_WINDOWS
        if up and not getattr(self, "_hud_up", False):
            words = self.game.hud_words(active)
            if words:
                self.say(words, interrupt=False)
        self._hud_up = up

    def watch_sort(self, active, windows):
        """A list sorted with L and R (XD's Shadow Monitor): which column it is sorted by.
        The game keeps that out of reach, so the presses are counted (it starts on the
        first column each time the list opens)."""
        menu = getattr(self.game, "SORT_MENU", None)
        if menu is None or active != menu:
            if active != menu and getattr(self.game, "sort_open", False) and \
                    active not in getattr(self.game, "SORT_KEEP", ()):
                self.game.sort_open = False
            return
        if not getattr(self.game, "sort_open", False):
            self.game.sort_open = True
            self.game.sort_column = 0
        keys = getattr(self, "_sort_keys", {})
        edges = {}
        for name, vk in (("L", 0x51), ("R", 0x45)):      # the keyboard's L and R: Q and E
            down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
            edges[name] = down and not keys.get(name)
            keys[name] = down
        self._sort_keys = keys
        pressed = getattr(self, "_pad_pressed", 0)
        self._pad_pressed = 0
        step = 0
        if edges["R"] or pressed & gpad.RT:
            step = 1
        elif edges["L"] or pressed & gpad.LT:
            step = -1
        if not step or not game_in_front():
            return
        columns = self.game.SORT_COLUMNS
        self.game.sort_column = (self.game.sort_column + step) % len(columns)
        words = "Sorted by %s." % columns[self.game.sort_column]
        w = next((w for w in windows if w["menu"] == menu), None)
        self.game._monitor_at = time.monotonic()     # (no list heading again, just the row)
        row = self.game.menu_label(w) if w else None
        self.say("%s %s" % (words, row) if row else words, interrupt=True)

    def watch_menus(self):
        windows = self.game.windows()
        active = self.game.active_window_id()
        # Whose turn it is to choose in a battle: back on the choices straight after the
        # moves (no battle text between) means the next of yours is choosing.
        prev = getattr(self, "_prev_active", None)
        self.watch_sort(active, windows)
        self.watch_hud(active)
        if active != prev and prev == TARGET_MENU:
            self._target_left_at = time.monotonic()
        # The moves come back for a moment after a target is chosen (the turn goes on):
        # said only if they stay up (B pressed in the target box).
        defer = getattr(self, "_move_defer", None)
        if defer and time.monotonic() >= defer[3]:
            self._move_defer = None
            if active == MOVE_MENU and self.seen_cursor.get(defer[0]) == defer[1]:
                self.say(defer[2], interrupt=True)
        if active != prev:
            if active == BATTLE_MENU and prev in (MOVE_MENU, TARGET_MENU) and \
                    getattr(self, "_page_at", 0) < getattr(self, "_move_at", 0):
                self.game.chooser_index = getattr(self.game, "chooser_index", 0) + 1
                self.seen_cursor.pop(next((w["addr"] for w in windows if w["menu"] == BATTLE_MENU), None), None)
                self._command_at = time.monotonic()
                self._chooser_bumped = True
            if active in (MOVE_MENU, TARGET_MENU):
                self._move_at = time.monotonic()     # (a move, or who a ball or move is aimed at)
            self._prev_active = active
        present = set()
        for w in windows:
            if w["state"] != 7 or w["closing"] or w["menu"] != active:
                continue
            present.add(w["addr"])
            # The target box (255) lists different Pokemon after a move and after an item.
            if w["menu"] == MOVE_MENU:
                self.game.target_mode = "move"
            elif w["menu"] in (BAG_MENU, BAG_ACTION_MENU):
                self.game.target_mode = "item"
            if (w["menu"] == PAUSE_MENU or w["menu"] in PAUSE_MENUS) and (self._pm_pending or self._modrow or self._modset is not None):
                continue      # the mod settings row has the pause menu (watch_pause_menu)
            if w["menu"] == BAG_ACTION_MENU:
                self._bag_use_at = time.monotonic()   # "What would you like to do?" (bag)
            key = (w["menu"], w["top"] + w["cursor"])
            if w["menu"] == PC_BOX_MENU:
                box = self.game.pc_box()     # changing box leaves the cursor where it is
                key = key + (box[0] if box else None,)
            elif w["menu"] == PC_ITEM_MENU:
                key = key + (self.game.pc_item_row(), len(self.game.pc_items()))
            elif w["menu"] in (MEMO_LIST_MENU, MEMO_DETAIL_MENU):
                entry = self.game.memo_entry()
                key = key + (entry[:2] if entry else None,)
            elif w["menu"] == SNAG_LIST_MENU:
                key = key + (self.game.snag_row(),)
            elif w["menu"] == SUMMARY_MENU and self.game.forgetting():
                key = key + (self.game.m.u8(FORGET_ROW),)
            elif w["menu"] == MAIL_MENU:
                key = key + (self.game.mail_reading(),)   # up and down change e-mail
            elif w["menu"] == PORT_LIST_MENU:             # the port's lists swap in place
                key = key + (self.game.list_menu_label(w["top"] + w["cursor"]),)
            extra = self.game.menu_key_extra(w)
            if extra is not None:
                key = key + (extra,)                      # a list that keeps its row elsewhere
            first = w["addr"] not in self.seen_cursor
            if self.seen_cursor.get(w["addr"]) == key:
                continue
            self.seen_cursor[w["addr"]] = key
            self._cursor_moved = time.monotonic()
            if w["menu"] == PARTY_MENU:
                self.game.party_position = w["top"] + w["cursor"]   # for the summary screen
                if self.game.RESULT_TEMPLATES:
                    self._use_snap = self.game.use_snapshot(w["top"] + w["cursor"])
            if w["menu"] == BATTLE_MENU:
                self.game.fighting = True            # a battle is on (its party screen too)
            elif w["menu"] == PAUSE_MENU or w["menu"] in PAUSE_MENUS:
                self.game.fighting = False
            label = self.game.menu_label(w)
            if w["menu"] == LEVEL_UP_MENU and first:
                label = self.levelup_box_label() or label
            if w["menu"] not in self._menu_labels:
                self._menu_labels[w["menu"]] = self.game.menu_labels(w)
            self._active_labels = self._menu_labels[w["menu"]]
            logging.debug("window %08X menu %d cursor %d label %r", w["addr"], w["menu"],
                          key[1], label)
            if label and w["menu"] == SHIFT_MENU and label == "SHIFT":
                label = "SHIFT, send it into battle"
            if label and w["menu"] == BATTLE_MENU:
                # The battle choices in full words, with where they are in the box.
                label = BATTLE_CHOICES.get(label, label)
                # The four are in a square: FIGHT and ITEMS on top, Pokemon and CALL below.
                corner = ("top left", "top right", "bottom left", "bottom right")
                if 0 <= key[1] < 4:
                    label = "%s, %s" % (label, corner[key[1]])
                me_now = self.game.choosing_mon()
                if not first and me_now and me_now["addr"] != getattr(self, "_said_chooser", None):
                    # Back to the one before (B): say whose choices these are now.
                    label = "%s, %d of %d HP: %s" % (me_now["nickname"] or me_now["species"],
                                                    me_now["hp"], me_now["max_hp"], label)
                    self._said_chooser = me_now["addr"]
                if first:
                    # Whose turn it is to choose: in a double battle the second of yours
                    # chooses right after the first, with no battle text in between.
                    now = time.monotonic()
                    if getattr(self, "_chooser_bumped", False):
                        self._chooser_bumped = False      # (counted as it came back)
                    elif getattr(self, "_page_at", 0) > getattr(self, "_command_at", 0) or \
                            now - getattr(self, "_command_at", 0) > 60:
                        self.game.chooser_index = 0
                    else:
                        self.game.chooser_index = getattr(self.game, "chooser_index", 0) + 1
                    self._command_at = now
                    me = self.game.choosing_mon()
                    if me:
                        self._said_chooser = me["addr"]
                        label = "%s, %d of %d HP: %s" % (me["nickname"] or me["species"],
                                                        me["hp"], me["max_hp"], label)
            if label and (w["menu"] == PAUSE_MENU or w["menu"] in PAUSE_MENUS) and self.scene_going():
                if first:
                    label = ("%s. Careful: a story scene may still be going. Saving now could "
                             "leave the game stuck when you load it." % label)
                elif key[1] == SAVE_ROW:
                    label = "%s. Careful, a scene may still be going." % label
            if label and first and w["menu"] == SHOP_LIST:
                money = self.game.money()
                if money is not None:
                    label = "You have %d Poke dollars. %s" % (money[0], label)
            if w["menu"] == PC_ACTION_MENU:
                self._pc_choice = label
            if label and first and w["menu"] == PC_ACTION_MENU:
                focus = getattr(self.game, "pc_focus", None)
                if focus:
                    label = "Do what with %s? %s" % (focus["nickname"] or focus["species"], label)
            if label and first and w["menu"] == PC_CONFIRM_MENU and self.game.pc_open():
                # The question is drawn by the game's own code, so it is put back together here.
                focus = getattr(self.game, "pc_focus", None)
                if getattr(self, "_pc_choice", None) == "Release" and focus:
                    label = "Release %s? %s" % (focus["nickname"] or focus["species"], label)
                else:
                    label = "Continue box operations? %s" % label
                self._pc_choice = None
            if label and first and w["menu"] == PDA_MENU:
                money = self.game.money()
                if money is not None:
                    label = "P D A. You have %d Poke dollars and %d Poke Coupons. %s" % (
                        money[0], money[1] if len(money) > 1 else 0, label)
            if label and first and w["menu"] == SUMMARY_MENU and self.game.forgetting():
                new = self.game.move_name(self.game.m.u16(FORGET_NEW_MOVE))
                label = "Pick a move to forget, to make room for %s. Up and down, then A. %s" % (new, label)
            if label and first and w["menu"] in PC_QUESTIONS:
                label = "%s %s" % (PC_QUESTIONS[w["menu"]], label)
            if label and first and w["menu"] in MENU_HEADINGS:
                heading = self.game.message(MENU_HEADINGS[w["menu"]])
                if heading:
                    label = "%s %s" % (heading, label)
            if label and first and w["menu"] == MOVE_MENU and \
                    time.monotonic() - getattr(self, "_target_left_at", 0) < 0.5:
                self._move_defer = (w["addr"], key, label, time.monotonic() + 0.4)
                continue
            if label:
                # A menu that has just opened (like YES and NO after a
                # question) waits for the question to be read out; moving
                # the cursor cuts in straight away. The battle boxes you open yourself
                # (what to do, which move, who at) are said at once, so you hear whose
                # turn it is and who is highlighted without waiting.
                if not first:
                    self.say(label, interrupt="user")     # scrolling: straight away
                elif w["menu"] in BATTLE_CHOICE_MENUS:
                    # "What will X do?" coming up after the turn's messages waits for them to
                    # be read; opening the moves or targets yourself is said at once.
                    after_text = time.monotonic() - getattr(self, "_battle_line_at", -99) < 6.0
                    self.say(label, interrupt=not (after_text and w["menu"] == BATTLE_MENU))
                elif self.question_showing(w["menu"]):
                    self.say(label, interrupt=False)     # after the question is read
                else:
                    self.say(label, interrupt=True)
        for addr in list(self.seen_cursor):
            if addr not in present:
                del self.seen_cursor[addr]

    def watch_screen(self):
        """Speak text that newly appears on screen (headings, help lines,
        labels) and is not a dialogue box or the highlighted entry."""
        visible = self.game.screen.current()
        keys = set()
        fresh = []
        for text, x, y, ptr in visible:
            key = (ptr, text)
            keys.add(key)
            if key in self._screen_known:
                continue
            fresh.append((text, ptr))
        self._screen_known = keys
        if self._screen_first:
            self._screen_first = False
            return
        if self.game.active_window_id() in QUIET_MENUS:
            return     # the battle command and move boxes: the cursor says it all
        worth = []
        for text, ptr in fresh:
            if ptr in self._dialogue_ptrs or text in self._active_labels:
                continue
            if len(text) < 2 or not any(ch.isalpha() for ch in text):
                continue
            if self.recently_said(text, 4.0):
                continue
            if text in worth:
                continue
            worth.append(text)
        limit = 5
        for text in worth[:limit]:
            item = self.game.item_for_description(text)
            if item and not self.recently_said(item[0], 1.0) and \
                    self.game.active_window_id() != 96:     # the shop list says the name
                text = "%s. %s" % (item[0], text)
            self.say(text)
        if len(worth) > limit:
            self.say("and %d more. Press T to hear everything." % (len(worth) - limit))

    def watch_battle(self):
        """Say a Pokemon's HP once it changes and the bar stops moving.

        Fainting is left to the game's own message.
        """
        now = time.monotonic()
        mons = self.game.battle_mons() if self.game.in_battle() else []
        team = self.game.battle_team() if any(m["side"] == 0 for m in mons) else []
        present = set()
        for mon in mons:
            key = mon["addr"]
            present.add(key)
            hp = mon["hp"]
            if mon["side"] == 0:
                # Your Pokemon's HP is also kept in your battle team's list: whichever of
                # the two changes last is the one followed (the bar on screen uses one).
                same = [t for t in team if t["species_id"] == mon["species_id"]
                        and t["max_hp"] == mon["max_hp"]]
                if same:
                    rec, other = mon["hp"], same[0]["hp"]
                    before = self._hp_other.get(key)
                    if before is None:
                        hp = rec
                    elif rec != before[0]:
                        hp = rec
                    elif other != before[1]:
                        hp = other
                    else:
                        hp = before[2]
                    self._hp_other[key] = (rec, other, hp)
            old_hp = self._hp.get(key)
            if old_hp is not None and old_hp[1] != hp:
                logging.debug("hp side %d %s %d -> %d (record %d)", mon["side"],
                              mon["species"], old_hp[1], hp, mon["hp"])
            ident = (mon["species_id"], mon["max_hp"])
            old = self._hp.get(key)
            if old is None or old[3] != ident:
                self._hp[key] = [hp, hp, now, ident]
                continue
            spoken, last, since, _ = old
            if hp != last:
                old[1], old[2] = hp, now
            elif hp != spoken and now - since > 0.6:
                old[0] = hp
                if hp == 0 or spoken == 0:
                    # Fainted (the game says so); or back from 0: a new one of the same kind
                    # sent out in its place, which the game's "sent out" line says (this
                    # would cut it off).
                    continue
                who = "Your" if mon["side"] == 0 else "Foe"
                name = mon["nickname"] or mon["species"]
                self.say("%s %s, %d of %d HP." % (who, name, hp, mon["max_hp"]))
        for key in list(self._hp):
            if key not in present:
                del self._hp[key]
                self._hp_other.pop(key, None)

    # ------------------------------------------------------------ getting about

    def screen_axes(self, hero):
        """Unit vectors, in the world, for pushing the stick up and right.
        The camera looks at the player, so 'up' is from the camera towards
        the player."""
        cam = self.game.camera()
        fx, fz = 0.0, -1.0
        if cam:
            dx, dz = hero[0] - cam[0], hero[2] - cam[2]
            length = math.hypot(dx, dz)
            if length > 1:
                fx, fz = dx / length, dz / length
        return (fx, fz), (-fz, fx)

    def stick_words(self, hero, dx, dz):
        up, right = self.screen_axes(hero)
        u = dx * up[0] + dz * up[1]
        r = dx * right[0] + dz * right[1]
        angle = math.degrees(math.atan2(r, u)) % 360
        names = ["up", "up and right", "right", "down and right",
                 "down", "down and left", "left", "up and left"]
        return names[int((angle + 22.5) // 45) % 8]

    def facing_words(self, hero):
        yaw = hero[3]
        return self.stick_words(hero, math.sin(yaw), math.cos(yaw))

    def targets(self):
        """Everything E and O step through, nearest first:
        [(label, position, how close counts as there, spots to stand at, kind)]."""
        g = self.game
        hero = g.hero()
        if not hero:
            return []
        def safely(fn):
            # One part failing should not empty the whole list.
            try:
                return fn()
            except NotReady:
                raise
            except Exception:
                logging.exception("listing %s", fn.__name__)
                return []

        exits = safely(g.exits)
        things = safely(g.things)
        if any(t[0] == "door" for t in things):
            # The doors and exits found from the area's triggers are the real
            # ones; the game's own list of "exit" places is only a fallback
            # (in towns it holds many spots that are not ways out at all).
            exits = []
        found = [("exit", None, p, None, None) for p in exits]
        if not any(t[0] == "door" for t in things):
            # No doors found in the collision data: use the places you
            # arrive at when you come into the room.
            found += [("door", None, p, None, None) for p in safely(g.entrances)
                      if all(math.hypot(p[0] - e[0], p[2] - e[2]) > 40 for e in exits)]
        for kind, label, pos, spots in things:
            # (a battle spot has to be stood right on)
            found.append((kind, label, pos, 2 if kind in ("spot", "plate") else None, spots))
        talk_from = getattr(g, "talk_spots", lambda p: None)
        found += [("someone", p[3], p, 16, talk_from(p)) for p in safely(g.people)]
        # Up on a roof or down below a drop, with no way there from where you stand.
        for i, t in enumerate(found):
            if t[1] is None:
                continue
            try:
                where = g.other_level(hero, t[2])
            except Exception:
                where = None
            if where:
                found[i] = (t[0], "%s, on a %s level" % (t[1], where)) + t[2:]
                continue
            try:
                note = g.height_note(hero, t[2])
            except Exception:
                note = None
            if note:
                found[i] = (t[0], "%s, %s" % (t[1], note)) + t[2:]
        # Nearest first, with what can't be walked to from here after all the rest.
        found.sort(key=lambda t: ((t[1] or "").endswith(", out of reach from here"),
                                  math.hypot(t[2][0] - hero[0], t[2][2] - hero[2])))
        # An area often has several trigger spots for the same way out (each edge of an open
        # area that leads to the world map, say): list each way out once, at its nearest spot.
        # A door's spots are only one way if they are close together: stairs at the far end of
        # an area that lead to another part of the same place are a way of their own.
        merged, ways = [], {}
        for t in found:
            if t[0] in ("door", "exit") and t[1]:     # named by where it leads
                way = t[1]
                kept = ways.setdefault(way, [])
                if kept and (t[0] == "exit" or any(
                        math.hypot(t[2][0] - k[0], t[2][2] - k[2]) < 60 for k in kept)):
                    continue
                kept.append(t[2])
            merged.append(t)
        found = merged
        # A thing that can't be reached from here keeps its name's number all the same:
        # count and number by the name, then say it's out of reach after the number.
        reach = ", out of reach from here"
        tails = [reach if (t[1] or "").endswith(reach) else "" for t in found]
        labels = [(t[1] or t[0])[:-len(reach)] if tail else (t[1] or t[0])
                  for t, tail in zip(found, tails)]
        counts, seen = {}, {}
        for label in labels:
            counts[label] = counts.get(label, 0) + 1
        # Same-named things get numbers that stay put as you move (by where they are in the
        # area, not by how near they are), so "door 2" is always the same door here.
        order = {}
        for (kind, label, pos, near, face), text in zip(found, labels):
            if counts[text] > 1 or label is None:
                order.setdefault(text, []).append((round(pos[2]), round(pos[0])))
        for text in order:
            order[text].sort()
        out = []
        for (kind, label, pos, near, face), text, tail in zip(found, labels, tails):
            if counts[text] > 1 or label is None:
                spots = order[text]
                key = (round(pos[2]), round(pos[0]))
                number = spots.index(key) + 1 if key in spots else seen.get(text, 0) + 1
                seen[text] = seen.get(text, 0) + 1
                text = "%s %d" % (text, number)
            out.append((text + tail, pos, near, face, kind))
        return out

    def describe_target(self, target):
        name, pos = target[0], target[1]
        hero = self.game.hero()
        if not hero:
            return name
        dx, dz = pos[0] - hero[0], pos[2] - hero[2]
        steps = int(round(math.hypot(dx, dz) / 10))
        if steps == 0:
            return "%s, right here." % name
        return "%s, %d step%s %s." % (name, steps, "" if steps == 1 else "s",
                                     self.stick_words(hero, dx, dz))

    def follow_highlight(self):
        """Start the beeps towards the thing highlighted in the list (nothing beeps until then)."""
        if self._highlight is None:
            self.speech.say("Nothing picked. Hold the left bumper and use the D-pad first.", interrupt=True)
            return
        sign = self.game.active_window_id()
        if sign in HUD_WINDOWS:
            self.speech.say(self.game.hud_words(sign) or "Press A first.", interrupt=True)
            return
        self._target = self._highlight
        self._beacon_done = None
        words = "Beeping to " + self.describe_target(self._target)
        hero = self.game.hero()
        self._no_way_for = None
        if hero and self.no_way(self._target, hero):
            self._no_way_for = self._target
            words += (" No way there was found from here: it may be through a building, behind a door "
                      "that only opens from the other side, or reached from another floor. The beeps "
                      "point straight at it.")
        self.speech.say(words, interrupt=True)

    def no_way(self, target, hero):
        """True if the way to the target can't be found from where you are (so the beeps can
        only point straight at it)."""
        pos = target[1]
        if math.hypot(pos[0] - hero[0], pos[2] - hero[2]) <= 12:
            return False
        try:
            path = self.plan_path(target, hero)
        except Exception:
            return False
        if path is None:
            return False
        if path == []:
            grid, _ = self.game.nav()
            if grid is None or not grid.through_wall((hero[0], hero[2]), (pos[0], pos[2])):
                return False          # (straight there)
        end = path[-1] if path else (hero[0], hero[2])
        short = math.hypot(end[0] - pos[0], end[1] - pos[2])
        stuck_here = math.hypot(end[0] - hero[0], end[1] - hero[2]) < 5
        kind = target[4] if len(target) > 4 else ""
        if kind in ("someone", "object") and short < 22:
            return False
        if kind == "door":
            short -= 25
        return short > 12 and stuck_here

    def note_dna(self, name):
        """Remember what a DNA sample was (the Lab's code lock wants the three)."""
        found = self._dna_found()
        if name not in found:
            found.append(name)
            try:
                with open(DNA_FILE, "w", encoding="utf-8") as fh:
                    json.dump(found[-3:], fh)
            except OSError:
                pass

    def _dna_found(self):
        if getattr(self, "_dna", None) is None:
            try:
                with open(DNA_FILE, encoding="utf-8") as fh:
                    self._dna = list(json.load(fh))
            except (OSError, ValueError):
                self._dna = []
        return self._dna

    def watch_lab_lock(self):
        """The Lab's code lock: say the picture under the cursor, and each one picked."""
        lock = self.game.lab_code_lock()
        old = getattr(self, "_lab_lock", None)
        if lock is None:
            if old is not None and old[2] >= 3:
                self.speech.say("The lock is open.", interrupt=False)
            self._lab_lock = None
            return
        row, col, count = lock
        grid = game_mod.LAB_LOCK_GRID
        name = grid[row][col]
        place = ("top", "middle", "bottom")[row] + " " + ("left", "middle", "right")[col]
        if place == "middle middle":
            place = "centre"
        if old is None:
            self._lab_picks = []
            dna = self._dna_found()[-3:]
            told = ("Your DNA samples were %s. " % (", ".join(dna[:-1]) + " and " + dna[-1])
                    if len(dna) > 1 else "")
            self.speech.say("Code lock: nine Pokémon pictures in three rows. Pick the three Pokémon "
                            "your DNA samples came from. %sArrows move, A picks, B takes the last "
                            "one back or leaves. %s, %s." % (told, name, place), interrupt=True)
        elif (row, col) != old[:2]:
            self.speech.say("%s, %s" % (name, place), interrupt=True)
        if old is not None and count != old[2]:
            picks = self._lab_picks
            if count > old[2]:
                picks.append(name)
                self.speech.say("Picked %s, %d of 3." % (name, count), interrupt=False)
            elif count == 0 and old[2] >= 3:
                self._lab_picks = []
                self.speech.say("That's not the code. The picks were cleared.", interrupt=False)
            else:
                gone = picks.pop() if picks else "one"
                self.speech.say("Took back %s." % gone, interrupt=False)
        self._lab_lock = lock

    def watch_ride(self):
        """Say when a ride (the Under's UFO) has carried you somewhere and stopped."""
        if self.game.note_hero() == "arrived":
            self.speech.say("The ride stopped. You can step off.", interrupt=False)

    def passage_towards(self, target):
        """A passage on your own level to take towards a thing on another level: one known to
        land on the thing's level, else the nearest one not yet tried. None if there is none."""
        g = self.game
        hero = g.hero()
        lv = g.levels()
        if not hero or lv is None:
            return None
        theirs = lv.level_under(target[1][0], target[1][1], target[1][2])
        mine = [t for t in self.targets() if t[0].startswith("passage")
                and not any(", on a %s level" % w in t[0] for w in ("higher", "lower", "separate"))]
        if not mine:
            return None
        here = g.room()
        known, untried = [], []
        for t in mine:
            hit = None
            for i, e in g.passage_entrances(here, t[1]):
                hit = g.passage_landing(here, e)
            if hit is None:
                untried.append(t)
            elif lv.level_under(hit[0], hit[1] + 1, hit[2]) == theirs:
                known.append(t)
        pick = known or untried
        if not pick:
            return None
        return min(pick, key=lambda t: math.hypot(t[1][0] - hero[0], t[1][2] - hero[2]))

    def start_auto_walk(self):
        """Walk to the thing highlighted in the list, round walls and people and past other
        doorways (the same way the knock leads)."""
        if self._highlight is None:
            self.speech.say("Nothing picked. Hold the left bumper and use the D-pad first.", interrupt=True)
            return
        sign = self.game.active_window_id()
        if sign in HUD_WINDOWS:
            # (a sign that holds you still: walking would do nothing)
            self.speech.say(self.game.hud_words(sign) or "Press A first.", interrupt=True)
            return
        if profile.XD and self.start_ride(self._highlight):
            return
        if profile.XD and self.start_crane(self._highlight):
            return
        if profile.XD and not getattr(self, "_skip_puzzle", False) and self.start_puzzle(self._highlight):
            return
        first_note = ""
        if profile.XD and hasattr(self.game, "block_first") and \
                (self._highlight[4] if len(self._highlight) > 4 else "") != "plate":
            # Something the lava cuts off (Citadark Isle): push the white block that cools
            # the way first, then go on to it.
            try:
                first = self.game.block_first(self._highlight[1])
            except Exception:
                logging.exception("block first")
                first = None
            plate = None
            if first:
                plate = next((t for t in self.targets() if len(t) > 4 and t[4] == "plate"
                              and abs(t[1][0] - first[0]) < 3 and abs(t[1][2] - first[1]) < 3), None)
            if plate:
                self._then = [self._highlight, None]
                self._highlight = plate
                first_note = ("The lava is in the way. First pushing a white block into it to "
                              "cool a path, then on to %s. " % self._then[0][0].split(",")[0])
            else:
                self._then = None
        else:
            self._then = None
        if any(", on a %s level" % w in (self._highlight[0] or "") for w in ("higher", "lower", "separate")):
            way = self.passage_towards(self._highlight)
            if way is not None:
                self._highlight = way
                prefix = "That's on another level. First, "
            elif (self._highlight[4] if len(self._highlight) > 4 else "") == "door":
                # A way out down (or up) a flight of stairs the map can't follow (the shop's
                # stairs down to the first floor): head for it all the same.
                prefix = ""
            elif hasattr(self.game, "way_round") and self.game.way_round(self._highlight[0]):
                # A part of the area reached through the next one (Citadark Isle's lava cave):
                # say the way, and head for its first door.
                first, words = self.game.way_round(self._highlight[0])
                door = next((t for t in self.targets() if (t[0] or "").startswith(first)
                             and "out of reach" not in (t[0] or "")), None)
                if door is None:
                    self.speech.say("Can't walk there from here. To get to it, %s." % words,
                                    interrupt=True)
                    return
                self._highlight = door
                prefix = "Can't walk straight there: %s. First, " % words
            else:
                self.speech.say("That's on another level, and there's no way there from here. "
                                "Look for stairs or a door that leads up or down.", interrupt=True)
                return
        else:
            prefix = ""
        if (self._highlight[0] or "").endswith(", behind a locked door"):
            self.speech.say("Can't get there yet: the way to it is through a locked door.", interrupt=True)
            return
        if (self._highlight[0] or "").endswith(", out of reach from here") and \
                hasattr(self.game, "way_round"):
            # Known to be reached round by another door (the Snagem Hideout's treasure box):
            # say the way, and head for its first door.
            way = self.game.way_round(self._highlight[0])
            if way:
                first, words = way
                door = next((t for t in self.targets() if (t[0] or "").startswith(first)
                             and "out of reach" not in (t[0] or "")), None)
                if door is None:
                    self.speech.say("Can't walk there from here. To get to it, %s." % words,
                                    interrupt=True)
                    return
                self._highlight = door
                prefix = "Can't walk straight there: %s. First, " % words
        # One of several ways out to the same place (a town's exits to the world map) that
        # can't be reached from here, behind a wall: take another of them that can be.
        hero = self.game.hero()
        target = self._highlight
        if hero and len(target) > 4 and target[4] == "door" and target[0][-1:].isdigit() \
                and target[0].startswith("exit to world map"):
            # (exits to the world map all go to the same place; other doors with one name
            # may not, so those are never swapped for another)
            base = target[0].rstrip("0123456789").rstrip()
            def way(t):
                try:
                    r = self.game.route((hero[0], hero[2]), (t[1][0], t[1][2]), partial=False,
                                        start_y=hero[1], goal_y=t[1][1])
                except Exception:
                    return None
                if r is None:
                    return None
                return sum(math.hypot(b[0] - a[0], b[1] - a[1])
                           for a, b in zip([(hero[0], hero[2])] + list(r), list(r)))
            if way(target) is None:
                others = [(way(t), t) for t in self.targets()
                          if t[0].rstrip("0123456789").rstrip() == base and t[0] != target[0]]
                others = [o for o in others if o[0] is not None]
                if others:
                    target = min(others, key=lambda o: o[0])[1]
                    self._highlight = target
        # No way there at all (shut in behind a door that opens from the other side, say):
        # say so instead of walking into the wall.
        if hero:
            pos = target[1]
            dist = math.hypot(pos[0] - hero[0], pos[2] - hero[2])
            try:
                path = self.plan_path(target, hero) or []
            except Exception:
                path = None
            straight = False
            if path == []:
                # [] can also mean the way is clear straight there
                grid, _ = self.game.nav()
                straight = grid is not None and not grid.through_wall((hero[0], hero[2]), (pos[0], pos[2]))
            if path is not None and dist > 12 and not straight:
                end = path[-1] if path else (hero[0], hero[2])
                short = math.hypot(end[0] - pos[0], end[1] - pos[2])
                stuck_here = math.hypot(end[0] - hero[0], end[1] - hero[2]) < 5
                talkable = target[4] in ("someone", "object") and short < 22
                if target[4] == "door":
                    short -= 25                  # the way stops at the doorway's front
                if short > 12 and stuck_here and not talkable:
                    self.speech.say("I can't find a way there from here. It may be behind a door that "
                                    "only opens from the other side, or reached from another floor.",
                                    interrupt=True)
                    return
        self._target = self._highlight
        self._beacon_done = None
        self._path_for = None
        # Some Pokémon run off if you run up to them (Bonsly on the S.S. Libra): creep up.
        self.walker.sneak = (self._target[4] if len(self._target) > 4 else "") == "someone" \
            and (self._target[0] or "").split(",")[0].strip().lower() in SNEAK_UP_ON
        self.walker.walking = True
        self._auto_bumps = []
        self._aw = {"pos": None, "since": time.monotonic(), "stuck": 0, "best": None,
                    "side": None, "start": time.monotonic(), "best_t": time.monotonic(),
                    "faces": []}
        first_note = getattr(self, "_done_note", "") + first_note
        self._done_note = ""
        self.speech.say(first_note + prefix + "Walking to " + self.describe_target(self._target),
                        interrupt=True)

    def start_ride(self, target):
        """Something on another ledge, with moving platforms between (see platforms.py): ride
        them there. False if no platforms are needed."""
        from . import platforms
        hero = self.game.hero()
        if not hero or not target or (len(target) > 4 and target[4] == "someone"
                                       and (target[0] or "").startswith("moving platform")):
            return False
        try:
            steps = platforms.plan_for(self.room, hero, target[1])
        except Exception:
            logging.exception("platform plan")
            steps = None
        if not steps:
            return False
        if isinstance(steps, tuple) and steps[0] == "door":
            # Out through a door and back in by another (the cave floor in two parts):
            # walk to the door, and carry on when back.
            _, (dx, dz), via_room, via_pos, words = steps
            door = min((t for t in self.targets() if len(t) > 4 and t[4] == "door"),
                       key=lambda t: math.hypot(t[1][0] - dx, t[1][2] - dz), default=None)
            if door is None or math.hypot(door[1][0] - dx, door[1][2] - dz) > 25:
                return False
            self._ride_resume = {"room": self.room, "pos": tuple(target[1]), "kind": target[4],
                                 "label": target[0], "via": via_room, "via_pos": via_pos,
                                 "at": None}
            self._highlight = door
            self._skip_puzzle = True
            try:
                self.start_auto_walk()
            finally:
                self._skip_puzzle = False
            self.speech.say(words, interrupt=False)
            return True
        run = platforms.PlatformRun(self, self.room, steps)
        self._puzzle = run
        self._puzzle_target = target
        self._target = None
        self.beacon.quiet()
        self.space.quiet()
        self.speech.say("Riding the moving platforms to %s. Walking to the platform first. "
                        "Press any button to stop." % (target[0] or "").split(",")[0], interrupt=True)
        return True

    def crane_hooks(self):
        """Where each crane's hook is on the fifth floor (see cranes.py): as they hang when
        you come in, then moved with each ride (and corrected when one isn't there)."""
        from . import cranes
        hooks = getattr(self, "_crane_hooks", None)
        if hooks is None or hooks.get("_room_visit") != getattr(self, "_room_visit", 0):
            hooks = dict(cranes.START)
            hooks["_room_visit"] = getattr(self, "_room_visit", 0)
            self._crane_hooks = hooks
        return hooks

    def start_crane(self, target):
        """Something on another walkway platform of the fifth floor: ride the cranes there.
        False if no cranes are needed."""
        from . import cranes
        if self.room != cranes.AREA or not target:
            return False
        hero = self.game.hero()
        if not hero:
            return False
        pos = target[1]
        try:
            goal = cranes.platform_of(self.game, pos[0], pos[2])
            here = cranes.platform_of(self.game, hero[0], hero[2])
        except Exception:
            logging.exception("crane plan")
            return False
        if goal is None or here is None or goal == here:
            return False
        if cranes.plan(here, goal, self.crane_hooks()) is None and goal in cranes.DROPS:
            # Only reached from the sixth floor, through a panel that drops you onto it: up
            # there (by crane to the lift), onto the panel, and back down here to it.
            door = next((t for t in self.targets() if len(t) > 4 and t[4] == "door"
                         and (t[0] or "").startswith("way up to fortress sixth floor")), None)
            if door is None:
                return False
            self._ride_resume = {"room": self.room, "pos": tuple(pos), "kind": target[4],
                                 "label": target[0], "via": cranes.UPSTAIRS,
                                 "via_pos": cranes.DROPS[goal], "at": None}
            self.speech.say("%s is only reached from the sixth floor, by a light blue panel "
                            "that drops you onto it. Going up there first." % cranes.PLATFORMS[goal][0].capitalize(),
                            interrupt=True)
            self._highlight = door
            self.start_auto_walk()
            return True
        run = cranes.CraneRun(self, self.room, goal, target)
        self._puzzle = run
        self._puzzle_target = target
        self._target = None
        self.beacon.quiet()
        self.space.quiet()
        self.speech.say("Riding the cranes to %s. Press any button to stop."
                        % (target[0] or "").split(",")[0], interrupt=True)
        return True

    def watch_scene_hold(self):
        """Auto walk let go because the game seemed to take hold of you for a scene. If
        nobody talks and no battle starts within a few seconds, it wasn't a scene: say that
        auto walk stopped, so you aren't left wondering."""
        hold = getattr(self, "_scene_hold", None)
        if hold is None:
            return
        t, at, room = hold
        g = self.game
        hero = g.hero()
        if (g.active_window_id() != 0 or g.in_battle() or self._scene is not None
                or self.walker.walking or self.room != room
                or (hero and math.hypot(hero[0] - at[0], hero[2] - at[1]) > 3.0)):
            self._scene_hold = None     # (talking, a battle, walking again, or moved: fine)
            return
        if time.monotonic() - t > 12.0:     # (someone can take ten seconds to walk up)
            self._scene_hold = None
            self.speech.say("Auto walk stopped. Something is in the way.", interrupt=True)

    def watch_ride_resume(self):
        """After going out of an area on the way to something (see start_ride): once in the
        area between, walk to the door back; once back, on to the thing."""
        res = getattr(self, "_ride_resume", None)
        if not res or self.walker.walking or getattr(self, "_puzzle", None) is not None:
            return
        now = time.monotonic()
        if self.room not in (res["room"], res["via"]):
            self._ride_resume = None
            return
        if res.get("left") is None:
            if self.room == res["room"]:
                return                     # (not gone out yet)
            res["left"] = True
        if res["at"] is None or res["at"][0] != self.room:
            res["at"] = (self.room, now)   # (wait a moment: the things here are being found)
            return
        wait = 3.5 if self.room == res["via"] else 1.5   # (out of the lift first)
        if now - res["at"][1] < wait or self.game.active_window_id() != 0:
            return
        if self.room == res["via"]:
            vx, vz = res["via_pos"]
            door = min((t for t in self.targets() if len(t) > 4 and t[4] in ("door", "plate")),
                       key=lambda t: math.hypot(t[1][0] - vx, t[1][2] - vz), default=None)
            if door is None or math.hypot(door[1][0] - vx, door[1][2] - vz) > 25 or res.get("via_done"):
                self._ride_resume = None
                return
            self._highlight = door
            self.start_auto_walk()
            if self._target is None and getattr(self, "_puzzle", None) is None:
                # (no way found yet: just out of the lift, say; try again in a moment)
                res["tries"] = res.get("tries", 0) + 1
                res["at"] = (self.room, now)
                if res["tries"] > 4:
                    self._ride_resume = None
                return
            res["via_done"] = True
            res["at"] = None
            return
        # back in the area: on to the thing
        self._ride_resume = None
        px, pz = res["pos"][0], res["pos"][2]
        want = min((t for t in self.targets() if len(t) > 4 and t[4] == res["kind"]),
                   key=lambda t: math.hypot(t[1][0] - px, t[1][2] - pz), default=None)
        if want is None or math.hypot(want[1][0] - px, want[1][2] - pz) > 6:
            return
        self._highlight = want
        self.start_auto_walk()

    def start_puzzle(self, target):
        """A door or item box with a crate puzzle in the way (see pushpuzzle.py): solve it and
        walk there. False if there is no puzzle for it here."""
        from . import pushpuzzle
        label = target[0] if target else ""
        puzzle = pushpuzzle.puzzle_for(self.room, label)
        if self.room not in pushpuzzle.NO_SOLVER:
            return self.solve_crates(target)
        if puzzle is None:
            return False
        if puzzle.get("open_when_reachable") and not label.endswith(", out of reach from here"):
            return False                  # (its doors are open already: plain auto walk)
        run = pushpuzzle.Run(self, puzzle, self.room)
        hero = self.game.hero()
        if not hero:
            return False
        try:
            crates = [(e[0], e[2]) for e in self.game._people_list() if e[4] == 4516]
        except Exception:
            crates = []
        steps, why = run.plan(hero, crates)
        if (steps is None and why is None) or steps == [("auto",)]:
            return False                  # nothing in the way from here: plain auto walk
        if steps is None:
            self.speech.say(why, interrupt=True)
            return True
        run.steps = steps
        self._puzzle = run
        self._puzzle_target = target
        self._target = None
        self.beacon.quiet()
        self.space.quiet()
        if "route_steps" in puzzle:
            self.speech.say("Walking to %s, over the crates. Press any button to stop."
                            % label.split(",")[0], interrupt=True)
        else:
            self.speech.say("Solving the crate puzzle and walking to %s. Press any button to stop."
                            % label.split(",")[0], interrupt=True)
        return True

    def solve_crates(self, target):
        """Any room with crates (but the few written out in pushpuzzle.py): work out which
        crates to push, and in which order, to walk to the target; then do it."""
        from . import pushpuzzle
        try:
            crates = [(e[0], e[2]) for e in self.game._people_list() if e[4] == pushpuzzle.CRATE]
        except Exception:
            crates = []
        hero = self.game.hero()
        if not crates or not hero or not target:
            return False
        label, pos = target[0] or "", target[1]
        near = target[2] if len(target) > 2 and isinstance(target[2], (int, float)) else 6.0
        spots = target[3] if len(target) > 3 else None
        goals = [(s[0], s[1]) for s in spots] if spots else []
        reach = 3.0
        if not goals:
            goals = [(pos[0], pos[2] if len(pos) > 2 else pos[1])]
            reach = 12.0 if (len(target) > 4 and target[4] in ("door", "exit")) else 8.0
        if label.startswith("crate you can push"):
            return False
        try:
            steps = pushpuzzle.solve(self.game, hero, crates, goals, near=reach)
        except Exception:
            logging.exception("crate solver")
            return False
        logging.info("crate solver for %s: %s", label, steps)
        if not steps:
            if steps is None and label.endswith(", out of reach from here"):
                return False
            if steps is None:
                self.speech.say("The crates can't be pushed out of the way from this side. It may "
                                "be reached by another staircase or door. If crates have been pushed "
                                "about, go out of the area and back in to put them back.",
                                interrupt=True)
                return True
            return False                  # nothing in the way: plain auto walk
        run = pushpuzzle.Run(self, {"goals": [label], "solver": True}, self.room)
        run.steps = steps
        self._puzzle = run
        self._puzzle_target = target
        self._target = None
        self.beacon.quiet()
        self.space.quiet()
        pushes = sum(1 for s in steps if s[0] == "push")
        self.speech.say("Pushing %d crate%s out of the way, then walking to %s. Press any button "
                        "to stop." % (pushes, "" if pushes == 1 else "s", label.split(",")[0]),
                        interrupt=True)
        return True

    def stop_puzzle(self, words=None):
        if words == "Stopped.":
            self._ride_resume = None
        if getattr(self, "_puzzle", None) is None:
            return
        self._puzzle = None
        self.walker.release()
        if words:
            self.speech.say(words, interrupt=True)

    def watch_puzzle(self):
        run = getattr(self, "_puzzle", None)
        if run is None:
            return
        if not game_really_in_front():
            self.stop_puzzle("Stopped solving the crate puzzle: the game window is not in front.")
            return
        g = self.game
        if g.active_window_id() != 0 or getattr(self, "_dialogue_ptrs", None):
            self.walker.release()           # (a message: wait for it)
            run.step_t = time.monotonic()
            return
        hero = g.hero()
        if not hero:
            return
        try:
            people = g._people_list()
        except Exception:
            people = []
        crates = [(e[0], e[2]) for e in people if e[4] == 4516]
        run.platforms = [(e[0], e[1], e[2]) for e in people if e[4] == 7992]
        result = run.tick(hero, crates)
        if result is None:
            return
        self._puzzle = None
        self.walker.release()
        if result == "auto":
            # The crates are out of the way: auto walk the rest, round corners as usual.
            self._highlight = self._puzzle_target
            self._skip_puzzle = True
            try:
                self.start_auto_walk()
            finally:
                self._skip_puzzle = False
            return
        if result != "done":
            self.speech.say(result, interrupt=True)

    def stop_auto_walk(self, words=None):
        if words == "Stopped.":
            self._ride_resume = None       # (stopped by you: don't carry on after a door)
        if not self.walker.walking:
            return
        self.walker.stop()
        self._beacon_done = self._target
        if words:
            self.speech.say(words, interrupt=True)

    def auto_steer(self, hero, ax, az, left):
        """Hold the walking keys towards (ax, az). Something in the way (no progress for a
        second): remember it, work the way out again and step aside; give up after a few."""
        now = time.monotonic()
        aw = self._aw
        if not game_really_in_front():
            self.stop_auto_walk("Auto walk stopped: the game window is not in front.")
            return
        if now - aw["start"] > 120:
            self.stop_auto_walk("Auto walk gave up: it is taking too long.")
            return
        pos = (hero[0], hero[2])
        if aw["pos"] is None or math.hypot(pos[0] - aw["pos"][0], pos[1] - aw["pos"][1]) > 2.0:
            aw["pos"], aw["since"] = pos, now
        if aw["best"] is None or left < aw["best"] - 10:
            aw["best"], aw["stuck"] = left, 0            # getting closer: start afresh
            aw["best_t"], aw["faces"] = now, []
        elif now - aw.get("best_t", now) > 20 and not (aw["side"] and now < aw["side"][1]):
            # Twenty seconds without getting any closer (going back and forth beside
            # something it can't get round): give up rather than keep trying for ever.
            self.stop_auto_walk("Auto walk can't get any closer. Something is in the way.")
            return
        up, right = self.screen_axes(hero)
        if aw["side"] and now < aw["side"][1]:
            self.walker.hold(WAYS[aw["side"][0]][1])    # stepping aside round something
            return
        if now - aw["since"] > 1.0:
            aw["stuck"] += 1
            # The game taking hold of you for a scene (someone about to come up and talk)
            # looks like being stuck, but you don't turn when the keys are pressed: the
            # steps aside, a quarter turn one way then the other, leave you facing the same
            # way. Then it's the scene, not a wall: let go and let it play.
            aw["faces"].append(hero[3])
            faces = aw["faces"][-3:]
            if len(faces) == 3 and max(abs((f - faces[0] + math.pi) % (2 * math.pi) - math.pi)
                                       for f in faces) < math.radians(8):
                logging.info("auto walk: you don't turn when stepping aside: a scene has hold of you")
                self.walker.stop()
                self._beacon_done = self._target
                self._ride_resume = None
                self._auto_bumps = []
                self._scene_hold = (now, pos, self.room)  # (if no scene comes after all, say so: below)
                return
            if aw["stuck"] > 5:
                # Someone standing right in the way (a Pokémon wandering at the top of the
                # stairs, say): say who, as they may move off.
                near = []
                try:
                    near = sorted((math.hypot(p[0] - hero[0], p[2] - hero[2]), p[3])
                                  for p in self.game.people()
                                  if p[3] and not 0x65 <= p[4] < 0x70)    # (not someone following you)
                except Exception:
                    pass
                if near and near[0][0] < 12:
                    self.stop_auto_walk("Auto walk can't get any further: %s is in the way. "
                                        "Wait a moment for them to move, then try again." % near[0][1])
                else:
                    self.stop_auto_walk("Auto walk can't get any further. Something is in the way.")
                return
            way = self.walker.way if self.walker.way is not None else 0
            angle = WAYS[way][0]
            wx = up[0] * math.cos(angle) + right[0] * math.sin(angle)
            wz = up[1] * math.cos(angle) + right[1] * math.sin(angle)
            self.add_bump(hero[0] + wx * 4.0, hero[2] + wz * 4.0, auto=True)
            turn = 2 if aw["stuck"] % 2 else 6           # a quarter turn, right then left
            aw["side"] = ((way + turn) % 8, now + 0.45)
            aw["pos"], aw["since"] = pos, now
            self.walker.hold(WAYS[aw["side"][0]][1])
            return
        dx, dz = ax - hero[0], az - hero[2]
        self.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])

    def auto_face(self, hero, pos):
        """At the end: turn to face the thing, with quick taps towards it, checking the way
        you face after each (up to three tries)."""
        for _ in range(3):
            if not game_really_in_front():
                return
            up, right = self.screen_axes(hero)
            dx, dz = pos[0] - hero[0], pos[2] - hero[2]
            self.walker.toward(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
            time.sleep(0.12)
            self.walker.release()
            time.sleep(0.1)
            now_hero = self.game.hero()
            if not now_hero:
                return
            hero = now_hero
            dx, dz = pos[0] - hero[0], pos[2] - hero[2]
            want = math.atan2(dx, dz)
            gap = abs((hero[3] - want + math.pi) % (2 * math.pi) - math.pi)
            if gap < math.radians(40):
                return
        logging.info("auto walk: could not quite face %s", pos[:3])

    def add_bump(self, bx, bz, auto=False):
        if self._near_inner_door(bx, bz):
            return       # a closed door inside the area: the locked notes deal with it
        bumps = self._auto_bumps if auto else self._bumps.setdefault(self.room, [])
        if any(math.hypot(bx - ox, bz - oz) < 2.5 for ox, oz in bumps):
            return
        bumps.append((bx, bz))
        del bumps[:-40]
        logging.info("remembered something in the way at %.1f %.1f (area %s)", bx, bz, self.room)
        self._path_at = 0.0
        if not auto:
            save_bumps(self._bumps)

    def cycle_target(self, step):
        found = self.targets()
        if not found:
            self.speech.say("Nothing found here.", interrupt=True)
            return
        if self._target_list_room != self.room or len(found) != len(self._target_names):
            self._target_index = -1 if step > 0 else 0
        self._target_list_room = self.room
        self._target_names = [f[0] for f in found]
        self._target_index = (self._target_index + step) % len(found)
        self._highlight = found[self._target_index]
        self.speech.say(self.describe_target(self._highlight), interrupt=True)

    def watch_cutscene(self):
        """Keeps track of when the game takes over for a scene (silently: the player
        asked for no sounds when scenes start and end).

        A scene is spotted as talking the game starts by itself: a text box
        that opens when A was not just pressed. It is over as soon as you
        push the stick and walk (not after a quiet spell: scenes can pause
        for a long time between lines)."""
        g = self.game
        now = time.monotonic()
        win = g.active_window_id()
        last, self._last_window = self._last_window, win
        if g.in_battle():
            self._battle_seen = now
            self._scene = None       # the battle takes over from the scene
            return
        hero = g.hero()
        pos = (hero[0], hero[2]) if hero else None
        s = self._scene
        if s is None:
            if (win == DIALOGUE_WINDOW and last == 0 and now - self._last_a > 1.5
                    and now - self._battle_seen > 5):
                self._scene = {"quiet": None, "pos": pos}
            return
        if win != 0 or pos is None:
            s["quiet"], s["pos"] = None, pos
            return
        if s["quiet"] is None:
            s["quiet"], s["pos"] = now, pos
            return
        lx, ly = self.pad.stick
        pushing = math.hypot(lx, ly) > 16000 or self.walker.walking
        moved = s["pos"] is not None and math.hypot(pos[0] - s["pos"][0], pos[1] - s["pos"][1]) > 1.5
        if moved and not pushing:
            s["quiet"], s["pos"] = now, pos     # the game is walking you somewhere
            s.pop("push", None)
        elif moved and pushing and now - s["quiet"] > 0.3:
            self._scene = None
        elif pushing and not moved:
            # Pushing the stick and not moving: the scene still has hold of you. (Scenes can
            # pause for many seconds between lines, so quiet alone doesn't end one.)
            s.setdefault("push", now)
            if now - s["push"] > 1.0 and not s.get("told"):
                s["told"] = True
                self.speech.say("A scene is still going.", interrupt=True)
        else:
            s.pop("push", None)

    def door_point(self, target):
        """Where a door's doorway itself is (the point to walk into), or None. A door's
        listed place is 22 units in front of its doorway, facing it."""
        pos = target[1]
        kind = target[4] if len(target) > 4 else ""
        if kind != "door" or len(pos) < 4:
            return None
        angle = math.radians(pos[3])
        # A door inside the area (a jail cell's) is walked through, to just past it.
        reach = 36 if len(pos) > 4 and pos[4] else DOOR_REACH
        return (pos[0] - math.sin(angle) * reach, pos[2] - math.cos(angle) * reach)

    def stand_goals(self, target, hero):
        """For people, things and items: where to stand, as [(x, z)] that can be walked to
        from here at the thing's own height (not a stairwell below it). Items: nearest the
        item first; others: their own spots that can be reached, nearest you first. None
        when there is nothing better than the target's own spots."""
        kind = target[4] if len(target) > 4 else ""
        if kind == "plate":
            # (a panel you step onto: walk to beside it, then straight on)
            g = self.game
            pos = target[1]
            try:
                walk = g.walk_map((hero[0], hero[2]), hero[1], 3.0)
                near = g.stand_spots(pos, reach=24.0, most=8, walk=walk) if walk else None
            except Exception:
                near = None
            return near or None
        if kind not in ("treasure", "someone", "object"):
            return None
        now = time.monotonic()
        cache = getattr(self, "_stand_cache", None)
        if cache and cache[0] is target and now - cache[1] < 2.0:
            return cache[2]
        g = self.game
        name, pos, near, spots = target[:4]
        goals = None
        try:
            for clearance in (3.0, 2.0):          # 2: through narrow places (a ramp between rails)
                walk = g.walk_map((hero[0], hero[2]), hero[1], clearance)
                if not walk:
                    break
                own = sorted(((sp[0], sp[1]) for sp in spots or []),
                             key=lambda p: math.hypot(p[0] - hero[0], p[1] - hero[2]))
                good = [p for p in own if g.can_walk(walk, p, pos[1] if len(pos) > 2 else None)]
                side = getattr(g, "talk_side", lambda n: None)(name) if kind == "someone" else None
                if side:
                    good = [p for p in good
                            if (p[0] - pos[0]) * side[0] + (p[1] - pos[2]) * side[1] > 4]
                if kind == "treasure" or not good:
                    near = g.stand_spots(pos, walk=walk) or []
                    if kind == "someone":
                        # Someone behind a desk or counter: the places in front of it count,
                        # a little further out (Krane at his desk), but not where someone
                        # else stands, and nearest them first.
                        others = [(p[0], p[2]) for p in g.people()
                                  if math.hypot(p[0] - pos[0], p[2] - pos[2]) > 2]
                        wide = g.stand_spots(pos, reach=28.0 if side else 20.0,
                                             most=60 if side else 8, walk=walk) or []
                        near = [p for p in near + [w for w in wide if w not in near]
                                if all(math.hypot(p[0] - o[0], p[1] - o[1]) > 6 for o in others)]
                        if side:
                            # (someone who only talks to you from the shop side of a counter)
                            near = [p for p in near
                                    if (p[0] - pos[0]) * side[0] + (p[1] - pos[2]) * side[1] > 4]
                    if kind == "object" and spots:
                        # Something on a wall (a note, a door's sign) is only checked from
                        # in front of it, a little way out: not from right up against it
                        # or from the side.
                        near = [p for p in near if any(in_front_of(p, sp) for sp in spots)]
                    good = near or good
                goals = good or None
                if goals:
                    break
        except Exception:
            logging.exception("stand goals")
        self._stand_cache = (target, now, goals)
        return goals

    def plan_path(self, target, hero):
        """Corners to pass on the way to the target, round walls, fences and people and
        away from every other door and exit: [(x, z)], or [] to go straight there.
        For a door, the way comes to the front of it and then goes straight in."""
        g = self.game
        name, pos, near, spots = target[:4]
        kind = target[4] if len(target) > 4 else ""
        x, z = pos[0], pos[2]
        door = self.door_point(target)
        after = []
        if door:
            front = (x, z)
            fx, fz = front[0] - door[0], front[1] - door[1]
            length = math.hypot(fx, fz) or 1.0
            fx, fz = fx / length, fz / length
            hx, hz = hero[0] - door[0], hero[2] - door[1]
            if 0 < hx * fx + hz * fz < 26 and abs(hx * fz - hz * fx) < 8:
                return [door]          # right in front of it: straight in
            approach = front
            after = [door]
        else:
            approach = None
        # Places to stand: the doorway's front, or the spots to face a thing from (the
        # nearest that can be reached), or the thing itself.
        if approach is not None:
            goals = [approach]
        else:
            goals = self.stand_goals(target, hero)
            if not goals and spots:
                goals = sorted(((sp[0], sp[1]) for sp in spots),
                               key=lambda p: math.hypot(p[0] - hero[0], p[1] - hero[2]))
            goals = (goals or [(x, z)])[:4]
        people = [(p[0], p[2]) for p in g.people()
                  if kind != "someone" or math.hypot(p[0] - pos[0], p[2] - pos[2]) > 2]
        blocks = [(bx, bz, BUMP_RADIUS) for bx, bz in self._bumps.get(self.room, []) + self._auto_bumps
                  if math.hypot(bx - x, bz - z) > 10]
        crates = []
        if profile.XD:
            # (crates you can push: walked round, not into, so they stay where they are)
            try:
                crates = [(e[0], e[2], 10.0) for e in g._people_list() if e[4] == 4516
                          and math.hypot(e[0] - x, e[2] - z) > 8]
            except Exception:
                crates = []
        route = None
        # The whole way to the nearest place that can be reached; failing all of them,
        # as near as can be got to the nearest.
        tries = [(goal, False, blocks + crates) for goal in goals]
        if blocks:
            # (something remembered in the way may have moved since: without them too)
            tries += [(goal, False, crates) for goal in goals]
        for goal, partial, blocks in tries + [(goals[0], True, blocks + crates)]:
            try:
                route = g.route((hero[0], hero[2]), goal, people=people, blocks=blocks,
                                own=door, partial=partial, start_y=hero[1],
                                goal_y=pos[1] if len(pos) > 2 else None)
            except Exception:
                logging.exception("route")
                route = None
            if route:
                break
        if not route:
            logging.debug("no way to %s (goals %s)", name, goals[:4])
            return after
        path = [tuple(p[:2]) for p in route]
        self.dump_nav(hero, path + after, door or (x, z), blocks)
        return path + after

    def watch_beacon(self):
        """Beep the way to the picked target: round walls, people and other doorways,
        towards the next corner of the way there; faster as you get closer, from the
        direction to go, higher when it is ahead of you."""
        g = self.game
        target = self._target
        # Someone talking (any text box up) counts the same as a menu: no walking, no beeps.
        busy = g.active_window_id() != 0 or bool(getattr(self, "_dialogue_ptrs", None))
        then = getattr(self, "_then", None)
        if then and not busy and target is not None and len(target) > 4 and target[4] == "plate":
            # Pushing a white block on the way to something past the lava: once it has gone
            # in (the lava there cools), go on to the thing itself.
            now = time.monotonic()
            if then[1] is None or now - then[1] > 1.0:
                then[1] = now
                try:
                    first = g.block_first(then[0][1])
                except Exception:
                    first = None
                if first is None or abs(first[0] - target[1][0]) > 3 or abs(first[1] - target[1][2]) > 3:
                    self._then = None
                    if self.walker.walking:
                        self.walker.stop()
                    want = then[0]
                    found = next((t for t in self.targets() if len(t) > 4 and t[4] == want[4]
                                  and abs(t[1][0] - want[1][0]) < 3 and abs(t[1][2] - want[1][2]) < 3),
                                 None)
                    self._target = None
                    if found:
                        self._done_note = "The block fell in and the lava cooled. "
                        self._highlight = found
                        self.start_auto_walk()
                    return
        if self.walker.walking and (target is None or target is self._beacon_done or busy):
            self.walker.stop()               # someone talking, a scene, a menu: stop walking
        if (target is None or target is self._beacon_done or self._list_open
                or busy
                or not game_in_front()):
            self.guide_quiet()
            if self.walker.walking:
                self.walker.release()        # (paused while you hold the left bumper)
            return
        hero = g.hero()
        if not hero:
            self.guide_quiet()
            self.walker.release()
            return
        name, pos, near, spots = target[:4]
        door = self.door_point(target)
        if door:
            # Lead right into the doorway: going through it changes the area, which ends
            # the beeps (with the arrival notes). Only if you stop right in it does it say so.
            gx, gz = door
            arrive = 4
            if self.walker.walking:
                # A door in a wall can only be walked up to; an open doorway (the top of the
                # stairs) is walked right through.
                grid = g.nav()[0]
                arrive = 2.5
                if grid is not None:
                    v = grid.variant(4.2)
                    c, r = v.cell(gx, gz)
                    if not v.free(c, r, v.blocked):
                        arrive = 5.5
        elif spots:
            kind = target[4] if len(target) > 4 else ""
            goals = self.stand_goals(target, hero)
            if goals and kind == "treasure":
                # the place nearest the item that can be walked to; or anywhere close to it
                gx, gz = goals[0]
                arrive = 4
                if math.hypot(pos[0] - hero[0], pos[2] - hero[2]) < 7:
                    gx, gz = hero[0], hero[2]
            else:
                gx, gz = min(goals or [(s[0], s[1]) for s in spots],
                             key=lambda p: math.hypot(p[0] - hero[0], p[1] - hero[2]))
                arrive = 8
                if self.walker.walking and kind == "object":
                    # Walking there: end in front of it, where pressing A checks it
                    # (near enough to the place but up against it doesn't).
                    arrive = 4
                    if any(in_front_of((hero[0], hero[2]), sp) for sp in spots):
                        arrive = 8
        else:
            gx, gz = pos[0], pos[2]
            arrive = near or 12
            if self.walker.walking:
                arrive = min(arrive, 10)      # close enough to talk to them or pick it up
            side = getattr(g, "talk_side", lambda n: None)(name) \
                if len(target) > 4 and target[4] == "someone" else None
            if side and (hero[0] - pos[0]) * side[0] + (hero[2] - pos[2]) * side[1] < 4:
                arrive = 0                    # behind their counter: go round to the front
        dist = math.hypot(gx - hero[0], gz - hero[2])
        if len(pos) > 1 and abs(hero[1] - pos[1]) > 25 and not (spots and not door):
            # Right under or over it (a stairwell's top landing): not there yet. (Not for
            # a big thing with places to stand at, like the Robo Kyogre, whose middle is
            # high above the dock you stand on.)
            dist = max(dist, abs(hero[1] - pos[1]))
        kind = target[4] if len(target) > 4 else ""
        # Someone you can't walk right up to, such as the nurse behind the counter: as
        # close as the way goes and near enough to talk across it counts as there.
        wide = kind == "someone" and getattr(g, "talk_side", lambda n: None)(name)
        across = (kind in ("someone", "object") and dist < (28 if wide else 22)
                  and self._path_for is target
                  and ", on a " not in (name or "")
                  and self._short_end is not None
                  and math.hypot(hero[0] - self._short_end[0], hero[2] - self._short_end[1]) < 5)
        push = getattr(self, "_push", None)
        if push and push[0] is target:
            # At a doorway: keep walking on through it for a moment (going through changes
            # the area, which ends all this). Still here after that: it didn't open.
            if self.walker.walking and time.monotonic() - push[1] < 4.0:
                up, right = self.screen_axes(hero)
                dx, dz = push[2][0] - hero[0], push[2][1] - hero[2]
                self.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
                return
            self._push = None
            self.beacon.chime()
            self._beacon_done = target
            self._path = None
            if self.walker.walking:
                self.walker.stop()
            if (name or "").startswith("UFO"):
                self.say("You're on the UFO. If it doesn't move, use a disk at the UFO controls first.")
            elif self.scene_going():
                pass                      # (it opened, and a scene goes on: the lift's ride)
            elif (name or "").startswith("lift"):
                self.say("You're at the lift. Wait a moment for it to move; if it doesn't, it isn't "
                         "working yet.")
            else:
                self.say("The door didn't open. It may be locked for now.")
            return
        if door and self.walker.walking and dist < arrive:
            fx, fz = door[0] - pos[0], door[1] - pos[2]
            length = math.hypot(fx, fz) or 1.0
            self._push = (target, time.monotonic(),
                          (door[0] + fx / length * 30, door[1] + fz / length * 30))
            return
        if dist < arrive or across:
            self.beacon.chime()
            self._beacon_done = target
            self._path = None
            walking = self.walker.walking
            if walking:
                self.walker.stop()
            if not walking:
                self.say("At %s%s." % (name, ", across the counter. Face it and press A" if across else ""))
            elif kind in ("someone", "object", "treasure"):
                face = pos
                if kind == "object" and spots:
                    # (a big thing, like a healing machine: face the side you stand at, as
                    # the game checks straight ahead of you, not its middle)
                    sp = min(spots, key=lambda s: math.hypot(s[0] - hero[0], s[1] - hero[2]))
                    face = (sp[2], pos[1] if len(pos) > 1 else 0.0, sp[3])
                self.auto_face(hero, face)
                self.say("Here, across the counter. Press A." if across else "Here. Press A.")
            else:
                self.say("Here.")
            return
        # The way there: worked out again now and then, as you (and people) move, and
        # straight away if you've wandered off it.
        now = time.monotonic()
        # (a way that took long to work out, over a big area, is worked out less often)
        every = max(2.0, getattr(self, "_plan_cost", 0.0) * 10)
        if self._path_for is not target or now - self._path_at > every:
            if self.walker.walking:
                self.walker.release()         # don't keep walking while the way is worked out
            started = time.monotonic()
            path = self.plan_path(target, hero) or []
            self._plan_cost = time.monotonic() - started
            now = time.monotonic()
            if self._path_for is not target:
                self._cued = []
            self._path_for, self._path_at = target, now
            # Where the way stops, when it can't reach (watched for "across the counter").
            end = path[-1] if path else (hero[0], hero[2])
            self._short_end = end if math.hypot(end[0] - gx, end[1] - gz) > arrive else None
            line = [(hero[0], hero[2])] + list(path)
            if math.hypot(line[-1][0] - gx, line[-1][1] - gz) > 1:
                line.append((gx, gz))
            self._line = line
            self._along = 0.0
        line = self._line
        # Follow the way like a guide walking just ahead of you: find where you are along
        # it, and beep from a point a little further on. Drifting to one side pulls you back
        # onto it, and corners are taken round, not cut through.
        cum = [0.0]
        for a, b in zip(line, line[1:]):
            cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        best = None
        for i, (a, b) in enumerate(zip(line, line[1:])):
            sx, sz = b[0] - a[0], b[1] - a[1]
            length2 = sx * sx + sz * sz or 1e-9
            t = max(0.0, min(1.0, ((hero[0] - a[0]) * sx + (hero[2] - a[1]) * sz) / length2))
            px, pz = a[0] + sx * t, a[1] + sz * t
            off = math.hypot(hero[0] - px, hero[2] - pz)
            along = cum[i] + t * (cum[i + 1] - cum[i])
            if along > getattr(self, "_along", 0.0) + 25 and best is not None:
                continue      # (a way that winds over itself, up a stairwell: not ahead yet)
            # prefer the furthest-along spot when two are about as close
            if best is None or off < best[0] - 0.5 or (abs(off - best[0]) <= 0.5 and along > best[1]):
                best = (off, along, (px, pz))
        off, along, onto = best
        self._along = max(getattr(self, "_along", 0.0), along)
        if off > 10 and now - self._path_at > 0.5:
            self._path_at = 0.0              # off the way: work it out again next time

        def point_at(s):
            s = max(0.0, min(s, cum[-1]))
            for i in range(len(line) - 1):
                if cum[i + 1] >= s:
                    seg = cum[i + 1] - cum[i] or 1e-9
                    t = (s - cum[i]) / seg
                    a, b = line[i], line[i + 1]
                    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            return line[-1]

        # Someone stepped onto the way ahead since it was worked out: work it out again.
        if now - getattr(self, "_people_check", 0) > 0.5 and now - self._path_at > 2.0:
            self._people_check = now
            ahead_pts = [(hero[0], hero[2])] + [line[k] for k in range(1, len(line))
                                                if along < cum[k] < along + 60]
            ahead_pts.append(point_at(along + 60))
            for p in g.people():
                if math.hypot(p[0] - pos[0], p[2] - pos[2]) < 3:
                    continue          # (the one you are going to)
                for a, b in zip(ahead_pts, ahead_pts[1:]):
                    sx, sz = b[0] - a[0], b[1] - a[1]
                    l2 = sx * sx + sz * sz or 1e-9
                    t = max(0.0, min(1.0, ((p[0] - a[0]) * sx + (p[2] - a[1]) * sz) / l2))
                    if math.hypot(p[0] - a[0] - sx * t, p[2] - a[1] - sz * t) < 4.0 \
                            and math.hypot(p[0] - hero[0], p[2] - hero[2]) > 3:
                        self._path_at = 0.0
                        break
        grid = g.nav()[0]
        if len(line) == 2 and grid is not None and grid.through_wall(line[0], line[1]):
            grid = None       # no way found there: point straight at it (no going back and forth)
        if self.walker.walking:
            ax, az = point_at(along + 10.0)
            if grid is not None and not grid.clear_between((hero[0], hero[2]), (ax, az), slack=3):
                ax, az = point_at(along + 5.0)
                if not grid.clear_between((hero[0], hero[2]), (ax, az), slack=3):
                    ax, az = onto if off > 2 else point_at(along + 3.0)
        else:
            # Walking yourself: the beeps come from the way's next corner (a waypoint), so
            # walking straight at them keeps you on a line the way has found clear of
            # walls, fences and people. Within a few steps of it (or past it), the one after.
            j = next((k for k in range(1, len(line)) if cum[k] > along + 4.0), len(line) - 1)
            ax, az = line[j]
            if grid is not None and not grid.clear_between((hero[0], hero[2]), (ax, az), slack=3):
                # Wandered off the way, with something between you and the waypoint: back
                # onto the way first.
                ax, az = point_at(along + 5.0)
                if not grid.clear_between((hero[0], hero[2]), (ax, az), slack=3):
                    ax, az = onto if off > 2 else point_at(along + 3.0)
        # A turn: passing one of the way's corners gives a quick soft double tick.
        for j in range(1, len(line) - 1):
            corner = line[j]
            if cum[j] - 3 <= along <= cum[j] + 8 and \
                    not any(math.hypot(corner[0] - c[0], corner[1] - c[1]) < 6 for c in self._cued):
                self._cued.append(corner)
                if now - self._corner_cue > 1.0:
                    self._corner_cue = now
                    if self.guide_3d():
                        self.space.chime()       # a turn of the way: two quick notes
                    else:
                        self.beacon.cue("corner")
        left = cum[-1] - along + off
        if os.path.exists(DEV_AIM_FLAG):
            # (dev: where the beeps are coming from, for testing the way as a player would)
            try:
                up, right = self.screen_axes(hero)
                with open(DEV_AIM_FILE, "w", encoding="utf-8") as fh:
                    json.dump({"aim": [ax, az], "hero": [hero[0], hero[2]], "left": left,
                               "up": list(up), "right": list(right), "t": now,
                               "line": [list(p) for p in line]}, fh)
            except Exception:
                pass
        dx, dz = ax - hero[0], az - hero[2]
        aim = math.hypot(dx, dz) or 1.0
        # From the way you are facing (as in Resident Access): in front, behind or to either
        # side of you. Turn until it is straight ahead (a second, higher knock) and walk.
        heading = self.heading(hero)
        fx, fz = math.sin(heading), math.cos(heading)
        rx, rz = -fz, fx
        ahead = (dx * fx + dz * fz) / aim
        side = (dx * rx + dz * rz) / aim
        if self.guide_3d():
            self.beacon.quiet()
            self.space.point(math.atan2(-side, ahead), left / 10.0)
        else:
            self.space.quiet()
            self.beacon.point(left, ahead, side)
        if self.walker.walking:
            self.auto_steer(hero, ax, az, left)

    def heading(self, hero):
        """The way you are facing, in radians (forward is (sin, cos) in x and z). Taken from
        the way you last walked: the game's own facing value lags behind and jumps in quarter
        turns. Until you have walked in an area, the game's value."""
        room = self.room
        last = getattr(self, "_heading_at", None)
        if last is None or last[0] != room:
            self._heading_at = (room, hero[0], hero[2])
            self._heading = (room, hero[3])
            return hero[3]
        dx, dz = hero[0] - last[1], hero[2] - last[2]
        if math.hypot(dx, dz) >= 2.0:
            self._heading = (room, math.atan2(dx, dz))
            self._heading_at = (room, hero[0], hero[2])
        return self._heading[1]

    def watch_walking(self):
        """A low tap when you push into something and do not move."""
        g = self.game
        if self.walker.walking:
            return
        if g.active_window_id() != 0 or getattr(self, "_dialogue_ptrs", None):
            self._walk = None
            return
        hero = g.hero()
        if not hero:
            return
        self.heading(hero)             # keep track of the way you face as you walk
        if self.walker.walking:
            # The mod's own walking counts as walking about too.
            wp = getattr(self, "_walker_pos", None)
            if wp and math.hypot(hero[0] - wp[0], hero[2] - wp[1]) > 0.8:
                self._scene_at = None
            self._walker_pos = (hero[0], hero[2])
        sx, sy = g.stick()
        now = time.monotonic()
        pushing = abs(sx) > 40 or abs(sy) > 40
        if not pushing:
            self._walk = None
            return
        if self._walk is None:
            self._walk = [hero[0], hero[2], now, 0.0]
            return
        moved = math.hypot(hero[0] - self._walk[0], hero[2] - self._walk[1])
        if moved > 0.8:
            self._walk = [hero[0], hero[2], now, self._walk[3]]
            self._scene_at = None       # walking about: no scene is holding you
            self._stepped = now
        elif now - self._walk[2] > 0.3 and now - self._walk[3] > 0.5:
            self._walk[3] = now
            logging.debug("bump at %.1f %.1f", hero[0], hero[2])
            self.learn_bump(hero, sx, sy)
            try:
                import winsound
                winsound.Beep(180, 60)
            except Exception:
                pass

    def learn_bump(self, hero, sx, sy):
        """While the beeps are leading you, something you walk into that the room's walls
        don't show (a statue, a crate, a fountain's rim) is remembered for this area, and
        the way is worked out again round it."""
        target = self._target
        if target is None or target is self._beacon_done or self.scene_going():
            return
        if target is getattr(self, "_no_way_for", None):
            return            # (heading straight at it through walls: nothing to learn)
        # Only when you were walking and came to a stop: pushing without moving at all can
        # just mean the game has taken over (a scene starting), not that something is there.
        if time.monotonic() - getattr(self, "_stepped", -99) > 1.2:
            return
        up, right = self.screen_axes(hero)
        length = math.hypot(sx, sy) or 1.0
        wx = (up[0] * sy + right[0] * sx) / length
        wz = (up[1] * sy + right[1] * sx) / length
        bx, bz = hero[0] + wx * 4.0, hero[2] + wz * 4.0
        # Not a doorway being walked into (the game takes over to go through it), and not
        # someone standing there (they move on): only what stays put is kept.
        door = self.door_point(target)
        if door and math.hypot(hero[0] - door[0], hero[2] - door[1]) < 15:
            return
        try:
            if any(math.hypot(p[0] - bx, p[2] - bz) < 7 for p in self.game.people()):
                self._path_at = 0.0
                return
        except Exception:
            pass
        bumps = self._bumps.setdefault(self.room, [])
        if any(math.hypot(bx - ox, bz - oz) < 2.5 for ox, oz in bumps):
            return
        bumps.append((bx, bz))
        del bumps[:-40]
        logging.info("remembered something in the way at %.1f %.1f (area %s)", bx, bz, self.room)
        self._path_at = 0.0              # work the way out again now
        save_bumps(self._bumps)

    def dump_nav(self, hero, path, goal, blocks):
        """A picture of the way (dev/results/nav_<area>.png) for checking the routes:
        walls dark, near walls grey, bumps red, the way blue, you green, the goal yellow."""
        now = time.monotonic()
        if now - getattr(self, "_nav_dumped", -99) < 15:
            return
        self._nav_dumped = now
        folder = os.path.join(profile.CODE_ROOT, "dev", "results")
        if not os.path.isdir(folder):
            return
        try:
            from PIL import Image, ImageDraw
            grid = self.game.nav()[0]
            if grid is None:
                return
            k = 3
            img = Image.new("RGB", (grid.w * k, grid.h * k), (255, 255, 255))
            px = img.load()
            for r in range(grid.h):
                for c in range(grid.w):
                    i = r * grid.w + c
                    col = (40, 40, 40) if grid.blocked[i] else (200, 200, 200) if grid.near_wall[i] else None
                    if col:
                        for y in range(k):
                            for x in range(k):
                                px[c * k + x, r * k + y] = col
            d = ImageDraw.Draw(img)

            def at(p):
                c = (p[0] - grid.x0) / 3.0 * k
                r = (p[1] - grid.z0) / 3.0 * k
                return c, r
            for bx, bz, rad in blocks:
                cx, cz = at((bx, bz))
                d.ellipse([cx - rad, cz - rad, cx + rad, cz + rad], outline=(220, 0, 0), width=2)
            pts = [at((hero[0], hero[2]))] + [at(p) for p in path]
            if len(pts) > 1:
                d.line(pts, fill=(0, 0, 255), width=2)
            hx, hz = pts[0]
            d.ellipse([hx - 5, hz - 5, hx + 5, hz + 5], fill=(0, 180, 0))
            gx_, gz_ = at(goal)
            d.ellipse([gx_ - 5, gz_ - 5, gx_ + 5, gz_ + 5], fill=(230, 200, 0))
            img.save(os.path.join(folder, "nav_%s.png" % self.room))
        except Exception:
            logging.exception("nav picture")

    def _near_inner_door(self, x, z, margin=6.0):
        try:
            planes = self.game.inner_door_planes()
        except Exception:
            return None
        for plane in planes:
            group, cx, cz, nx, nz, half = plane
            across = (x - cx) * nx + (z - cz) * nz
            along = abs((x - cx) * -nz + (z - cz) * nx)
            if abs(across) < margin and along < half + margin:
                return plane
        return None

    def doors_opened(self, regions=None):
        """Doors here (or just `regions`) are open now: forget them being locked and
        anything remembered in their way."""
        if not self.game.unlock(regions):
            return
        logging.info("doors open now in area %s: %s", self.room, regions or "all")
        bumps = self._bumps.get(self.room, [])
        bumps[:] = [b for b in bumps if not self._near_inner_door(b[0], b[1], 10.0)]
        save_bumps(self._bumps)
        self._auto_bumps = [b for b in self._auto_bumps
                            if not self._near_inner_door(b[0], b[1], 10.0)]
        self._path_at = 0.0

    def watch_doors(self):
        if not game_mod.LOCKED.get(self.room):
            return
        hero = self.game.hero()
        if hero:
            self.watch_inner_doors(hero)

    def watch_inner_doors(self, hero):
        """Walking through a door inside the area that was noted as locked: it's open."""
        sides = getattr(self, "_door_sides", None)
        if sides is None or sides[0] != self.room:
            sides = self._door_sides = (self.room, {})
        locked = game_mod.LOCKED.get(self.room) or set()
        if not locked:
            return
        for group, cx, cz, nx, nz, half in self.game.inner_door_planes():
            if not group & locked:
                continue
            across = (hero[0] - cx) * nx + (hero[2] - cz) * nz
            along = abs((hero[0] - cx) * -nz + (hero[2] - cz) * nx)
            key = min(group)
            if along > half + 4 or abs(across) > 20:
                sides[1].pop(key, None)
                continue
            side = 1 if across > 0 else -1
            before = sides[1].get(key)
            sides[1][key] = side
            if before is not None and before != side and abs(across) > 3:
                self.doors_opened(group)

    def door_locked(self):
        """Remember a locked door where you are, and stop walking or being led to it."""
        hero = self.game.hero()
        if not hero:
            return
        region = self.game.mark_locked(hero[0], hero[2])
        logging.info("locked door: region %s in area %s", region, self.room)
        self._path = None
        if self.walker.walking:
            self.walker.stop()
        target = self._target
        if target is not None and len(target) > 4 and target[4] == "door":
            self._target = None
            self.beacon.quiet()
            self.space.quiet()

    def learn_thing(self, text):
        """You pressed A at a thing to check that has no name yet: name it from what the game
        says about it ("There are some tips on Pokemon battles." -> tips on Pokemon battles)."""
        try:
            from .game import thing_name_from_text, learn_thing
            name = thing_name_from_text(text or "")
            hero = self.game.hero()
            if not name or not hero:
                return
            best = None
            for kind, label, pos, spots in self.game.things():
                if kind != "object":
                    continue
                d = min([math.hypot(s[0] - hero[0], s[1] - hero[2]) for s in spots or []] +
                        [math.hypot(pos[0] - hero[0], pos[2] - hero[2])])
                if best is None or d < best[0]:
                    best = (d, label, pos)
            if best is None or best[0] > 16 or best[1] not in ("object",):
                return
            people = [math.hypot(p[0] - hero[0], p[2] - hero[2]) for p in self.game.people()]
            if people and min(people) < best[0]:
                return               # more likely talking to someone
            if learn_thing(self.room, best[2][0], best[2][2], name):
                logging.info("learned the thing %r at %.0f %.0f in area %s", name,
                             best[2][0], best[2][2], self.room)
        except Exception:
            logging.exception("learn thing")

    def scene_going(self):
        """True while a story scene may not have finished: a text box opened by itself and you
        have not walked about since. Saving then can leave the game stuck when it is loaded."""
        if getattr(self, "_scene", None) is not None:
            return True
        at = getattr(self, "_scene_at", None)
        return at is not None and time.monotonic() - at < 900

    def add_companion(self, name):
        """Remember the name of someone who travels with you (and forget it for anyone else)."""
        key = name.strip().upper()
        if not key or key in self._companions:
            return
        self._companions.add(key)
        try:
            with open(COMPANIONS_FILE, "w", encoding="utf-8") as fh:
                json.dump(sorted(self._companions), fh)
        except OSError:
            pass
        try:
            from . import game as gmod
            wrong = [k for k, v in gmod.LEARNED.items() if v.upper() == key]
            for k in wrong:
                del gmod.LEARNED[k]
            if wrong:
                with open(gmod.LEARNED_FILE, "w", encoding="utf-8") as fh:
                    json.dump({"%d:%d" % k: v for k, v in gmod.LEARNED.items()}, fh,
                              ensure_ascii=False, indent=1)
        except Exception:
            logging.exception("companion")
        logging.info("%s travels with you", name)

    def learn_speaker(self, text, talking=False):
        """When someone's line starts with their name ("WILLIE: ..."), call the person you are
        talking to by that name from now on (instead of how they look)."""
        import re
        m = re.match(r"^([A-Z][A-Z.'\- ]{1,18}):\s", text)
        if not m:
            return
        name = m.group(1).strip()
        try:
            me = self.game.trainer_name()
        except Exception:
            me = ""
        if not name or (me and name.upper() == me.upper()):
            return
        # Someone travelling with you (the girl you rescue, say) talks in every area: their
        # name must not be given to whoever happens to be standing nearest.
        if name.upper() in self._companions:
            return
        # Someone seen on a screen (Venus's broadcasts) is not anyone standing here.
        if not talking and name.upper() in BROADCASTERS:
            return
        hero = self.game.hero()
        if not hero:
            return
        people = [p for p in self.game.people() if math.hypot(p[0] - hero[0], p[2] - hero[2]) < 30]
        if not people:
            return
        person = None
        # The person you just walked up to (auto walk or the guide) is the one talking.
        target = self._target or self._beacon_done
        if talking and target is not None and len(target) > 4 and target[4] == "someone":
            tpos = target[1]
            for p in people:
                if abs(p[0] - tpos[0]) < 3 and abs(p[2] - tpos[2]) < 3 and \
                        math.hypot(p[0] - hero[0], p[2] - hero[2]) < 25:
                    person = p
        if person is None:
            # Otherwise whoever is nearest, counting the one you face as nearer.
            heading = self.heading(hero)
            scored = []
            for p in people:
                dx, dz = p[0] - hero[0], p[2] - hero[2]
                dist = math.hypot(dx, dz)
                turn = abs((math.atan2(dx, dz) - heading + math.pi) % (2 * math.pi) - math.pi)
                scored.append((dist * (1 + turn / math.pi * 2), p))
            scored.sort(key=lambda t: t[0])
            # (in a scene, where anyone might be talking, only when it's very clear)
            if len(scored) > 1 and scored[1][0] < scored[0][0] * (1.3 if talking else 2.0):
                return            # two people about as likely: not sure which one is talking
            person = scored[0][1]
        pretty = " ".join(w.capitalize() for w in name.split())
        from .game import learn_name
        if len(person) > 5 and learn_name(self.room, person[5], pretty, person[4]):
            logging.info("learned the name %s for person %d (model %d) in area %s", pretty, person[4],
                         person[5], self.room)

    def describe_page(self, msg_id, start, page):
        """The audio description that goes before this page of a message, if any."""
        self._page_number = 1
        try:
            before = self.game.m.read(start, min(max(page - start, 0), 4000)) if page > start else b""
        except Exception:
            return None
        number = page_number(before)
        self._page_number = number
        if 30000 <= msg_id < 31000:
            self._battle_text_at = time.monotonic()    # the battle's own messages
        if msg_id in SAVED_MSGS or msg_id in NOT_SCENE_MSGS:
            self._scene_at = None        # saved already: warning again would only get in the way
        text = self.descriptions.for_page(msg_id, number)
        logging.debug("page msg %d page %d%s", msg_id, number, " described" if text else "")
        self._page_at = time.monotonic()      # (a battle's text: the next choice is a new turn)
        return text

    def watch_room(self):
        self.announce_room()
        room = self.game.room()
        if room == 0xFFFF or room == self.room:
            return
        prev = self.room
        # Screens that are areas of their own (the pause menu's screens, typing a name,
        # a battle): going back from them to where you were is not arriving somewhere new.
        if prev is not None and prev < 0x300 and (room >= 0x300 and room != WORLD_MAP_ROOM):
            self._room_before_screen = prev
        back = (prev is not None and room == getattr(self, "_room_before_screen", None)
                and ((prev >= 0x300 and prev != WORLD_MAP_ROOM) or prev in self._battle_rooms))
        if room == MENU_ROOM:
            self._room_before_menu = prev
        self.room = room
        self._room_visit = getattr(self, "_room_visit", 0) + 1
        logging.info("area %d (from %s)", room, prev)
        if prev is not None and prev < 0x300 and room < 0x300:
            try:
                if self.game.unlock_way(prev, room):
                    logging.info("a door noted as locked in area %s led here: open now", prev)
            except Exception:
                logging.exception("unlock_way")
        if room >= 0x300 and room != MENU_ROOM and not back:
            # (a movie, such as the opening, is an area of its own: its timed descriptions)
            self.descriptions.enter_room(room, time.monotonic())
        if back or room == MENU_ROOM or (room >= 0x300 and room != WORLD_MAP_ROOM):
            return
        led = self._target is not None and self._target is not self._beacon_done
        if led and len(self._target) > 4 and self._target[4] in ("door", "exit"):
            self.beacon.chime()            # through the door you were being led to
        self.walker.stop()
        self.game.fighting = False
        self._auto_bumps = []
        self._target = None
        self._highlight = None
        if room < 0x300 and room not in SCENE_ROOMS:
            # Said a moment later, once it's clear this isn't a battle starting (a battle
            # has an area of its own, named after the place you're in).
            self._room_say = (room, time.monotonic(), prev)
        self.descriptions.enter_room(room, time.monotonic())
        self._room_since = time.monotonic()

    def announce_room(self):
        pending = getattr(self, "_room_say", None)
        if not pending:
            return
        room, since, prev = pending
        if self.room != room:
            self._room_say = None
            return
        if self.game.in_battle() or getattr(self, "_battle_text_at", -99) >= since:
            self._room_say = None
            self._battle_rooms.add(room)
            if prev is not None and prev < 0x300:
                self._room_before_screen = prev
            return
        now = time.monotonic()
        if now - since < 1.5:
            return
        # Someone talking as you arrive: their lines first, the area's name after.
        if now - since < 120 and (now - getattr(self, "_page_time", -99) < 1.5 or any(
                w["menu"] in TEXT_BOX_MENUS and not w["closing"] for w in self.game.windows())):
            return
        self._room_say = None
        self.say(self.game.floor_name() or room_name(room), interrupt=False)

    def place_name(self):
        room = self.room
        if room is None or room >= 0x300:
            return ""
        try:
            return self.game.floor_name() or room_name(room)
        except Exception:
            return ""

    def watch_capture(self):
        """Pictures of scenes for writing audio descriptions later (see capture.py)."""
        if not self.capture.on:
            return
        g = self.game
        now = time.monotonic()
        scene = False
        if not g.in_battle() and g.active_window_id() == 0 and self.room not in NOT_SCENES:
            # a scene in the field, or a movie (an area with no one to move)
            # (a field scene only while it is still going: lines within the last few seconds)
            scene = (self._scene is not None and now - getattr(self, "_page_time", -99) < 8) or (
                self.room is not None and self.room >= 0x300 and not g.hero()) or (
                self.room in SCENE_ROOMS)
        self.capture.tick(now, GAME_PID[0], self._page_key, scene, self.room, self.place_name())
        # People whose looks are not written yet: a picture of them, once you can move about.
        if (self.room is not None and self.room < 0x300 and not scene and not g.in_battle()
                and g.active_window_id() == 0 and self._page_key is None
                and now - getattr(self, "_room_since", now) > 2.5
                and now - getattr(self, "_people_shot_at", 0.0) > 4.0):
            hero = g.hero()
            if hero:
                from .game import LOOKS
                if self.capture.people(GAME_PID[0], self.room, self.place_name(), g.people_models(),
                                       hero, g.camera(), LOOKS):
                    self._people_shot_at = now
                elif not self.descriptions.area_text(self.room):
                    if self.capture.area(GAME_PID[0], self.room, self.place_name(), hero, g.camera()):
                        self._people_shot_at = now

    def watch_descriptions(self):
        """Timed descriptions for the area you are in (such as a movie)."""
        if self.room is None:
            return
        for text in self.descriptions.due(self.room, time.monotonic()):
            logging.info("description for area %d", self.room)
            self.say(text, interrupt=False)     # never cut off the line before it

    def watch_levels(self):
        """When one of your Pokemon levels up, work out how its stats
        changed. It is said when the game shows its stat box (menu 81),
        in place of just "HP", or after a while if no box appears."""
        now = time.monotonic()
        for entry in list(self._levelups):
            if entry["shown"] == 0 and now - entry["time"] > 20:
                self.say(entry["up"], interrupt=False)
                self._levelups.remove(entry)
            elif now - entry["time"] > 60:
                self._levelups.remove(entry)
        if now - getattr(self, "_levels_at", 0) < 0.25:
            return
        self._levels_at = now
        g = self.game
        mons = g.battle_team() if g.in_battle() else g.party()
        for mon in mons:
            if mon["egg"] or not mon["pid"] or not any(mon["stats"]):
                continue
            key = (mon["pid"], mon["species_id"])
            old = self._levels.get(key)
            if old is not None and mon["level"] <= old[0]:
                continue      # the same, or an older copy (the party after a battle)
            self._levels[key] = (mon["level"], mon["stats"])
            if old is None:
                continue
            name = mon["nickname"] or mon["species"]
            ups, totals = [], []
            for label, before, after in zip(STAT_NAMES, old[1], mon["stats"]):
                change = after - before
                ups.append("%s %s %d" % (label, "up" if change >= 0 else "down", abs(change)))
                totals.append("%s %d" % (label, after))
            self._levelups.append({
                "time": now, "shown": 0,
                "up": "%s, level %d. %s." % (name, mon["level"], ", ".join(ups)),
                "totals": "%s now has %s." % (name, ", ".join(totals)),
            })

    def levelup_box_label(self):
        """What the game's level-up stat box says: first the increases,
        then (the second time it opens) the new totals."""
        if not self._levelups:
            return None
        entry = self._levelups[0]
        if entry["shown"] == 0:
            entry["shown"] = 1
            return entry["up"]
        self._levelups.pop(0)
        return entry["totals"]

    def watch_quantity(self):
        """Choosing how many to buy: say the number and what it costs. Choosing how many
        to put in or take out of the PC: say the number (and how many there are)."""
        q = self.game.shop_quantity()
        if q is None:
            self._quantity = None
        elif q != self._quantity:
            self._quantity = q
            self.say("%d, %d Poke dollars" % q)
        snack = getattr(self.game, "snack_quantity", None)
        sq = snack() if snack else None
        before = getattr(self, "_snack_quantity", None)
        self._snack_quantity = sq
        if sq and before and sq[0] != before[0]:
            self.say("%d of %d" % sq, interrupt="user")      # (the menu's own line says it first)
        p = self.game.pc_quantity()
        old = getattr(self, "_pc_quantity", None)
        self._pc_quantity = p
        if p is None or p == old:
            return
        if p[0] == "store":
            self.say("%d of %d" % (p[1], p[2]), interrupt="user")
        elif old is None or old[0] != "take":
            self.say("%d" % p[1], interrupt="user")
        else:
            # Which of the two numbers is the one being changed: the one that moved.
            count = p[1] if p[1] != old[1] else p[2]
            self.say("%d" % count, interrupt="user")

    def question_showing(self, menu=None):
        """A question is being asked: a YES/NO box, a text box still up, or a line of
        text read only a moment ago (the menu that opens with it answers it)."""
        if menu in YES_NO_MENUS:
            return True
        if time.monotonic() - getattr(self, "_page_time", 0.0) < 2.0:
            return True
        return any(w["menu"] in TEXT_BOX_MENUS and not w["closing"] for w in self.game.windows())

    def watch_bag(self):
        """The bag: the pocket when it changes, then the highlighted thing with how many
        you have and where it is in the list, then what it does."""
        bag = self.game.bag()
        if bag is None:
            # Still open under a box (such as Use or Toss): remember where you were.
            if not any(w["menu"] == BAG_MENU and not w["closing"] for w in self.game.windows()):
                self._bag_seen = None
            return
        pocket, entries, index = bag
        item, count = entries[index]
        key = (pocket, index, item, count)
        last = getattr(self, "_bag_seen", None)
        if key == last:
            return
        self._bag_seen = key
        things = len(entries) - 1
        words = "%s, %d of %d" % (self.game.bag_entry_name(item, count, pocket), index + 1, len(entries))
        if last is None or last[0] != pocket:
            amount = "empty" if not things else "%d %s" % (things, "thing" if things == 1 else "things")
            words = "%s%s pocket, %s. %s" % ("Bag. " if last is None else "", pocket, amount, words)
        self.say(words, interrupt="user" if last is not None else True)
        detail = self.game.item_description(item) if item else "Close the bag."
        if detail:
            self.say(detail, interrupt=False)

    def watch_world_map(self):
        """Read the highlighted place on the world map as it changes."""
        place = self.game.world_map_place()
        if place is None:
            self._map_place = None
            return
        if place and place != self._map_place:
            opening = self._map_place is None
            self._map_place = place
            self.say(("World map. " + place) if opening else place)

    # ------------------------------------------------------- typing a name

    def watch_name_entry(self):
        """Read the letter under the cursor when typing a name, and what
        gets typed or deleted."""
        state = self.game.name_entry()
        old = self._name_state
        self._name_state = state
        if state is None:
            return
        ch, lower, name, pos = state
        word = char_word(ch) if ch is not None else ""
        spoken_name = " ".join(char_word(c) if not c.isalnum() else c for c in name) or "empty"

        def typed(c):
            if c.isalpha():
                return ("capital " if c.isupper() else "small ") + c
            return char_word(c)

        if old is None:
            self.say(("Type your name. %s. " + NAME_HELP + " Name: %s.") % (
                         word, "small" if not lower else "capital", spoken_name),
                     capitalise=False)
            return
        _, old_lower, old_name, old_pos = old
        if name != old_name:
            if len(name) > len(old_name):
                self.say("%s. Name: %s" % (typed(name[-1]), spoken_name), capitalise=False)
            elif len(name) < len(old_name):
                self.say("Deleted %s. Name: %s" % (typed(old_name[-1]), spoken_name),
                         capitalise=False)
            elif name:
                self.say("%s. Name: %s" % (typed(name[-1]), spoken_name), capitalise=False)
            return
        if lower != old_lower:
            self.say("%s letters. %s" % ("Small" if lower else "Capital", word), capitalise=False)
        elif pos != old_pos:
            self.say(word, capitalise=False)

    # ---------------------------------------------------- controller list

    def _fill_group(self):
        kinds = GROUPS[self._group][1]
        self._group_items = [t for t in self.targets() if t[4] in kinds]
        self._group_index = 0

    def _say_group(self):
        name = GROUPS[self._group][0]
        if not self._group_items:
            self.speech.say("%s: none here." % name, interrupt=True)
            return
        self._highlight = self._group_items[0]
        self.speech.say("%s, %d. %s" % (name, len(self._group_items),
                                        self.describe_target(self._highlight)), interrupt=True)

    def _say_item(self):
        if not self._group_items:
            self.speech.say("%s: none here." % GROUPS[self._group][0], interrupt=True)
            return
        self._highlight = self._group_items[self._group_index]
        self.speech.say(self.describe_target(self._highlight), interrupt=True)

    def watch_port_settings(self):
        """The port's own Settings screen (from the field menu's SETTINGS), if the game
        knows how to read it (game.port_settings)."""
        if not hasattr(self, "host"):
            return
        state = self.game.port_settings(self.host)
        last = getattr(self, "_ps_seen", None)
        if state is None:
            self._ps_seen = None
            return
        page_name, row, rows, label, value, hint = state
        key = (page_name, row)
        if last is not None and last[0] == key:
            if len(last) > 1 and last[1] != value and value:
                self._ps_seen = (key, value)
                self.speech.say(value, interrupt=True)      # changed with left, right or A
            return
        words = "%s, %s." % (label, value) if value else "%s." % label
        if hint:
            words += " " + hint
        if last is None:
            words = ("Settings. Left and right change a setting, L and R change the page, B "
                     "to leave. %s page. " % page_name) + words
        elif last[0][0] != page_name:
            words = "%s page. %s" % (page_name, words)
        self._ps_seen = (key, value)
        self.speech.say(words, interrupt=True)

    def watch_port_quit(self):
        """The port's Quit pop-up, from the pause menu's QUIT."""
        if not hasattr(self, "host"):
            return
        state = self.game.port_quit(self.host)
        last = getattr(self, "_quit_seen", None)
        self._quit_seen = state
        if state is None or state == last:
            return
        stage, row, yes, option = state
        if stage == 0:
            label, hint = game_mod.QUIT_OPTIONS[row]
            words = "%s. %s" % (label, hint)
            if last is None:
                words = ("Quit. Choose how you want to leave this session. Up and down to choose, A to "
                         "pick, B to go back. " + words)
            elif last[0] == 1:
                words = "Back to the list. " + words
        else:
            choice = game_mod.QUIT_OPTIONS[option][0] if yes else "Cancel"
            if last is None or last[0] != 1:
                words = ("Are you sure? %s Left and right choose, A to confirm, B to go back. %s." % (
                    game_mod.QUIT_CONFIRM[option] if option < 3 else "", choice))
            else:
                words = choice + "."
        self.speech.say(words, interrupt=True)

    def watch_purify(self):
        """XD's Purify Chamber hologram: which SET is on show and what is on it."""
        if not profile.XD:
            return
        from . import xd as _xd
        g = self.game
        if g.room() != _xd.RELIVE_ROOM:
            self._holo = None
            return
        if not g.relive_hologram_open() or g.active_window_id() not in (0, _xd.PC_STORAGE_MENU_XD):
            self._holo_away = True
            return
        idx = g.relive_set_index()
        if idx is None:
            return
        last = getattr(self, "_holo", None)
        if last is None:
            self.speech.say("Purify Chamber hologram. L and R, or left and right, choose a SET; A to edit "
                            "or switch it, B to leave. " + g.relive_set_words(idx), interrupt=True)
        elif last != idx or getattr(self, "_holo_away", False):
            self.speech.say(g.relive_set_words(idx), interrupt=True)
        self._holo = idx
        self._holo_away = False
        g._relive_last_set = idx

    def watch_save_picker(self):
        """The port's own save list at the title's New Game and Continue (host/saveslots.c):
        which save a new game goes on, or which save to play."""
        if not hasattr(self, "host"):
            return
        sp = getattr(self, "_saves", None)
        if sp is None:
            sp = self._saves = SavePicker(self.mem.proc, self.host._writable_sections())
        sp.poll_log()
        if not sp.mode or not sp.rows:
            self._saves_seen = None
            return
        sel = sp.selected()
        if sel is None:
            # Not found in memory: follow up and down as they are pressed.
            guess = getattr(self, "_saves_guess", None)
            if guess is None or guess[0] != (sp.mode, len(sp.rows)) or self._saves_seen is None:
                start = 0
                if sp.mode == "continue":
                    start = next((i for i, r in enumerate(sp.rows) if r[1]), 0)
                guess = [(sp.mode, len(sp.rows)), start]
            pressed = getattr(self, "_pad_pressed", 0) or 0
            if pressed & gpad.UP:
                guess[1] = (guess[1] - 1) % len(sp.rows)
            elif pressed & gpad.DOWN:
                guess[1] = (guess[1] + 1) % len(sp.rows)
            self._saves_guess = guess
            sel = guess[1]
        key = (sp.mode, tuple(sp.rows), sel)
        last = getattr(self, "_saves_seen", None)
        if last == key:
            return
        words = sp.row_label(sel)
        if last is None or last[:2] != key[:2]:
            words = "%s Up and down choose, A picks, B goes back. %s" % (sp.title(), words)
        self._saves_seen = key
        self.speech.say(words, interrupt=True)

    def watch_picker(self):
        """The PC port's own "Who will you play as?" screen, before naming a new game."""
        if not hasattr(self, "host"):
            self.host = HostUI(self.mem.proc)
            self._picker = None
        state = self.host.picker_state()
        if state is None:
            # Only look for it on the title's menus, with nothing else open.
            g = self.game
            if g.room() in PICKER_ROOMS and g.active_window_id() == 0 and not g.message_works_dialogue():
                self.host.find_picker()
                state = self.host.picker_state()
        now = time.monotonic()
        if state is None:
            # Not found just now (it is looked for again): the screen may still be up, so
            # forget it only after a while.
            if now - getattr(self, "_picker_at", 0) > 20:
                self._picker = None
                self._picker_intro = False
            return
        if not state[0]:
            self._picker = None
            self._picker_intro = False
            return
        self._picker_at = now
        at = state[1]
        if self._picker == at:
            return
        name, game = HEROES[at]
        if not getattr(self, "_picker_intro", False):
            self.say("Who will you play as? Left and right to choose, A for OK. %s, from %s." % (name, game))
            self._picker_intro = True
        else:
            self.say("%s, from %s." % (name, game), interrupt=True)
        self._picker = at

    def say_area(self):
        """What the area you are in looks like (from descriptions.json)."""
        room = self.room
        place = self.place_name() or "Here"
        text = self.descriptions.area_text(room) if room is not None else None
        if text:
            self.speech.say("%s. %s" % (place, text), interrupt=True)
        else:
            self.speech.say("%s. No description of this area yet." % place, interrupt=True)

    def watch_title(self):
        """The title screen ("PRESS START"): say so each time it comes up."""
        g = self.game
        on_title = g.room() == 900 and g.active_window_id() == TITLE_WINDOW
        if profile.XD:
            # XD's "PRESS START" stays open under the menus and boxes opened over it, and is
            # alone a moment as one closes before another opens: only once it has been the
            # one window there for a little while.
            now = time.monotonic()
            if on_title and len(g.windows()) == 1:
                since = getattr(self, "_title_since", None)
                if since is None:
                    self._title_since = since = now
                on_title = now - since > 0.8
            else:
                self._title_since = None
                on_title = False
        if on_title and not getattr(self, "_on_title", False):
            self.say("%s. Press A to start." % profile.GAME_NAME.replace("Pokemon", "Pokémon"))
        self._on_title = on_title

    def watch_starters(self):
        """The PC port's own starter picker, after saying NO to Espeon and Umbreon."""
        if not hasattr(self, "host"):
            return
        state = self.host.starters_state()
        if state is None:
            g = self.game
            if g.room() in NAME_SCREEN_ROOMS and g.active_window_id() == 0 and not g.message_works_dialogue() \
                    and not (self.host.picker_state() or (False,))[0]:
                self.host.find_starters()
                state = self.host.starters_state()
        if not state or not state[0]:
            self._starter = None
            return
        if self.game.active_window_id() != 0:
            return            # its yes/no ("Begin with ...?") is read as a normal question
        _, step, at = state
        key = (step, at)
        now = time.monotonic()
        if key != getattr(self, "_starter_key", None):
            # The text for the new one is written when the picker next draws: read it a moment later.
            self._starter_key, self._starter_due = key, now + 0.12
            return
        if self._starter == key or now < self._starter_due:
            return
        info = self.game.message(STARTER_INFO)
        if not info:
            return
        import re
        m = re.match(r"No\.?\s*(\d+)\s+(.+)", info)
        name, national = (m.group(2).strip(), int(m.group(1))) if m else (info, 0)
        number = "number %d" % national if national else ""
        sid = self.starter_species(at, name, national)
        if sid:
            name = self.game.species_name(sid) or name     # a form's own name (Alola Geodude...)
        types = self.starter_types(sid)
        text = ", ".join(t for t in (name, types, number) if t) + "."
        if self._starter is None or self._starter[0] != step:
            heading = self.game.message(STARTER_HEADINGS[step])
            level = self.game.message(STARTER_LEVEL).replace("Lv", "level ")
            hint = "D-pad to look, L and R to jump a letter, A to choose, B to go back."
            text = "%s It will be %s. %s %s" % (heading, level, hint, text)
            self.say(text)
        else:
            self.say(text, interrupt=True)
        self._starter = key

    def starter_pool(self):
        """The starter picker's list, as host/starters.c makes it (make_pool): every species row with a
        national number, by its name (capitals, E for an accented E, no spaces or marks, 11 letters),
        then its number, then its row. Rows of a form keep their base's name, so where the picker shows
        two TORNADUS this tells which is which."""
        g = self.game
        from .game import SPECIES_TABLE
        try:
            count = g.m.u32(g.m.lptr(SPECIES_TABLE[0]))
        except Exception:
            return []
        cached = getattr(self, "_starter_pool", None)
        if cached and cached[0] == count:
            return cached[1]
        rows = []
        for sid in range(1, min(count, 4096)):
            national = g.species_national(sid)
            if not national:
                continue
            raw = g._table_name(SPECIES_TABLE, sid) or ""
            key = []
            for ch in raw:
                c = ord(ch)
                if ord("a") <= c <= ord("z"):
                    c -= 32
                if c in (0xE9, 0xC9):
                    c = ord("E")
                if ch in " .'-":
                    continue
                key.append(c)
                if len(key) == 11:
                    break
            rows.append((tuple(key), national, sid, raw))
        rows.sort(key=lambda r: (r[0], r[1]))
        pool = [(sid, national, raw) for _, national, sid, raw in rows]
        self._starter_pool = (count, pool)
        logging.info("starter pool: %d species", len(pool))
        return pool

    def starter_species(self, at, name, national):
        """The species row the starter picker's cursor is on: its place in the list, checked against
        the number and name it shows; else the first row with that name and number."""
        try:
            pool = self.starter_pool()
        except Exception as e:
            logging.info("starter pool: %s", e)
            pool = []
        up = name.upper()
        if 0 <= at < len(pool):
            sid, nat, raw = pool[at]
            if (not national or nat == national) and raw.upper() == up:
                return sid
        for sid, nat, raw in pool:
            if raw.upper() == up and (not national or nat == national):
                return sid
        return 0

    def starter_types(self, sid):
        """The types of a species row, for the starter picker: "dark type", "rock and ground type"."""
        if not sid:
            return ""
        try:
            types = self.game.species_types(sid)
        except Exception:
            return ""
        types = [t for i, t in enumerate(types) if t and t not in types[:i]]
        return " and ".join(types).lower() + " type" if types else ""

    def watch_pad(self):
        """Hold the left bumper for the list of things nearby."""
        held, pressed, released = self.pad.poll()
        self._pad_pressed = pressed
        if pressed & gpad.A:
            self._last_a = time.monotonic()
        # The keyboard's A (Space, or Enter on a text box) counts too, for keyboard players.
        try:
            keys = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x20,))
        except Exception:
            keys = False
        if keys and not getattr(self, "_key_a_down", False):
            self._last_a = time.monotonic()
        self._key_a_down = keys
        if self.walker.walking:
            # Touching the controller (other than the left bumper and stick-in that start it)
            # stops auto walk, as in Resident Access.
            lx, ly = self.pad.stick
            # (the stick tips a little as it is pressed in to start: not straight after starting)
            settled = not held & gpad.L3 and time.monotonic() - (getattr(self, "_aw", None) or {}).get("start", 0) > 0.7
            if pressed & ~(gpad.LB | gpad.L3) or (settled and math.hypot(lx, ly) > 16000):
                self.stop_auto_walk("Stopped.")
        if getattr(self, "_puzzle", None) is not None and (pressed or math.hypot(*self.pad.stick) > 16000):
            self.stop_puzzle("Stopped.")
        if not (held or released):
            return
        title = foreground_title()
        if pressed and not game_really_in_front() and not background_input_on():
            # The game only hears the controller while its window is in front.
            now = time.monotonic()
            if now - getattr(self, "_told_front", -99) > 30:
                self._told_front = now
                self.speech.say("The game window is not in front, so it can't hear the "
                                "controller. Press Alt and Tab to go back to it.", interrupt=True)
        if not game_in_front():
            self._list_open = False
            return
        # The mod's own actions on the controller (set in the mod settings: LB and the right stick...)
        hits = self.binds.pad_pressed(held, pressed)
        if hits:
            for name in hits:
                self.handle_key(name)
            return
        # Both bumpers held together: a description of how this area looks.
        both = gpad.LB | gpad.RB
        if held & both == both and pressed & both:
            self._list_open = False
            self.say_area()
            return
        if pressed & gpad.LB and self.game.in_battle():
            # In battle the D-pad tells you about the Pokemon on the field.
            self._list_open = "battle"
            return
        if self._list_open == "battle":
            if released & gpad.LB:
                self._list_open = False
            elif held & gpad.LB and pressed & (gpad.LEFT | gpad.UP | gpad.RIGHT | gpad.DOWN):
                self.say_battler(pressed)
            return
        if pressed & gpad.LB:
            if not self.game.hero():
                self.speech.say("Nothing to list here.", interrupt=True)
                return
            self._list_open = True
            self._fill_group()
            self._say_group()
            return
        if released & gpad.LB:
            self._list_open = False
            return
        if not (self._list_open and held & gpad.LB):
            return
        if pressed & (gpad.LEFT | gpad.RIGHT):
            step = 1 if pressed & gpad.RIGHT else -1
            self._group = (self._group + step) % len(GROUPS)
            self._fill_group()
            self._say_group()
        elif pressed & (gpad.UP | gpad.DOWN):
            if self._group_items:
                step = 1 if pressed & gpad.DOWN else -1
                self._group_index = (self._group_index + step) % len(self._group_items)
            self._say_item()
        elif pressed & gpad.B:
            beeping = self._target is not None and self._target is not self._beacon_done
            self._beacon_done = self._target
            if beeping:
                self.speech.say("Beeping off.", interrupt=True)
        elif pressed & gpad.R3:
            # Left bumper and the right stick pressed in: beep the way to the highlighted one.
            self.follow_highlight()
        elif pressed & gpad.L3:
            # Left bumper and the left stick pressed in: auto walk to the highlighted one.
            if self.walker.walking:
                self.stop_auto_walk("Stopped.")
            else:
                self.start_auto_walk()

    def say_battler(self, pressed):
        """LB and left: your first Pokemon, up: your second,
        right: the foe's first, down: the foe's second."""
        mons = self.game.battle_mons() if self.game.in_battle() else []
        side, index = {gpad.LEFT: (0, 0), gpad.UP: (0, 1),
                       gpad.RIGHT: (1, 0), gpad.DOWN: (1, 1)}[
            next(b for b in (gpad.LEFT, gpad.UP, gpad.RIGHT, gpad.DOWN) if pressed & b)]
        mine = sorted((m for m in mons if m["side"] == side), key=lambda m: m["slot"])
        if index < len(mine):
            self.speech.say(self.game.describe_battler(mine[index]), interrupt=True)
        else:
            which = "second" if index else "first"
            self.speech.say(("No %s foe." % which) if side else
                            ("You have no %s Pokemon out." % which), interrupt=True)

    # ---------------------------------------------------------------- keys

    def handle_key(self, name):
        g = self.game
        if name == "repeat":
            self.speech.say(self.last_text or self.speech.last, interrupt=True)
        elif name == "autowalk":
            if self.walker.walking:
                self.stop_auto_walk("Stopped.")
            else:
                self.start_auto_walk()
        elif name == "beeps3d":
            on = self.beacon.toggle_3d()
            if on is None:
                self.speech.say("3D beeps are not available.", interrupt=True)
            else:
                self.speech.say("3D beeps on." if on else "3D beeps off: left and right only.", interrupt=True)
        elif name == "pictures":
            on = self.capture.toggle()
            self.speech.say("Pictures for descriptions on." if on else "Pictures for descriptions off.",
                            interrupt=True)
        elif name == "describe":
            on = self.descriptions.toggle()
            self.speech.say("Descriptions on." if on else "Descriptions off.", interrupt=True)
        elif name == "screen":
            texts = [t for t, x, y, p in g.screen.current()]
            self.speech.say(". ".join(texts) if texts else "No text on screen.",
                            interrupt=True, remember=False)
        elif name == "battle":
            mons = g.battle_mons() if g.in_battle() else []
            if not mons:
                self.speech.say("Not in a battle.", interrupt=True)
                return
            parts = []
            for mon in sorted(mons, key=lambda x: x["side"]):
                who = "Your" if mon["side"] == 0 else "Foe"
                parts.append("%s %s" % (who, describe_pokemon(mon)))
            self.speech.say(". ".join(parts) + ".", interrupt=True)
        elif name in ("next", "prev"):
            self.cycle_target(1 if name == "next" else -1)
        elif name == "target":
            self.follow_highlight()
        elif name == "help":
            self.speech.say(self.help_text(), interrupt=True, remember=False)
        elif name == "where":
            room = g.room()
            if room == 0xFFFF:
                self.speech.say("Moving between areas.", interrupt=True)
                return
            words = [g.floor_name() or room_name(room)]
            hero = g.hero()
            if hero and g.active_window_id() == 0:
                words.append("facing " + self.facing_words(hero))
            self.speech.say(", ".join(words) + ".", interrupt=True)
        elif name == "money":
            money = g.money()
            if money is None:
                self.speech.say("No save loaded yet.", interrupt=True)
            else:
                self.speech.say("%d Poke dollars, %d Poke Coupons." % money, interrupt=True)
        elif name == "party":
            mons = g.party()
            if not mons:
                self.speech.say("No Pokemon in your party.", interrupt=True)
                return
            self.speech.say(". ".join("%d, %s" % (i, describe_pokemon(mon))
                                      for i, mon in enumerate(mons, 1)) + ".", interrupt=True)
        elif name.startswith("mon"):
            slot = int(name[3:]) - 1
            mons = g.party()
            if slot >= len(mons):
                self.speech.say("No Pokemon in slot %d." % (slot + 1), interrupt=True)
                return
            self.speech.say(describe_pokemon(mons[slot], detail=True) + ".", interrupt=True)

    # ----------------------------------------------------------------- loop

    def _safely(self, step):
        """Run one part of a tick; if it fails, log it and carry on with the rest."""
        try:
            step()
        except NotReady:
            raise
        except Exception as exc:
            # Log each kind of failure at most every ten seconds, so the log does not flood.
            key = repr(exc)
            now = time.monotonic()
            seen = getattr(self, "_failures", None)
            if seen is None:
                seen = self._failures = {}
            if now - seen.get(key, -99.0) > 10.0:
                seen[key] = now
                logging.exception("part of the tick failed")

    def tick(self):
        if not self.mem.connect():
            if self.connected:
                self.connected = False
                if not self.auto:
                    self.speech.say("Lost the game. Waiting for %s." % profile.GAME_NAME)
            return
        GAME_PID[0] = self.mem.proc.pid
        if not self.connected:
            self.connected = True
            self.speech.say("%s ready. Press 0 in the game for the keys." % profile.TITLE)
            if not profile.XD:
                try:
                    from . import updater
                    new_version = updater.take_note()
                    if new_version:
                        self.speech.say("Updated to version %s." % new_version)
                except Exception:
                    logging.exception("update note")
            self._safely(self.check_bindings)
            self.room = None
        for name in self.keys.pressed():
            if self._capture is None:
                self.handle_key(name)
        self._safely(lambda: self.watch_key_capture())
        self._safely(lambda: self.watch_pad())
        self._safely(lambda: self.watch_picker())
        self._safely(lambda: self.watch_starters())
        self._safely(lambda: self.watch_title())
        self._safely(lambda: self.game.screen.poll(time.monotonic()))
        self._safely(lambda: self.watch_room())
        self._safely(lambda: self.watch_descriptions())
        self._safely(lambda: self.watch_pause_menu())
        self._safely(lambda: self.watch_port_settings())
        self._safely(lambda: self.watch_port_quit())
        self._safely(lambda: self.watch_purify())
        self._safely(lambda: self.watch_save_picker())
        self._safely(lambda: self.watch_menus())
        self._safely(lambda: self.watch_name_entry())
        self._safely(lambda: self.watch_world_map())
        self._safely(lambda: self.watch_quantity())
        self._safely(lambda: self.watch_bag())
        self._safely(lambda: self.watch_levels())
        self._safely(lambda: self.watch_text())
        self._safely(lambda: self.watch_help())
        self._safely(lambda: self.watch_screen())
        self._safely(lambda: self.watch_battle())
        self._safely(lambda: self.watch_cutscene())
        self._safely(lambda: self.watch_doors())
        self._safely(lambda: self.watch_beacon())
        self._safely(lambda: self.watch_walking())
        self._safely(lambda: self.watch_puzzle())
        self._safely(lambda: self.watch_ride_resume())
        self._safely(lambda: self.watch_scene_hold())
        self._safely(self.watch_ride)
        self._safely(self.watch_lab_lock)
        self._safely(lambda: self.watch_capture())
        self.flush()

    def check_bindings(self):
        """Give the game's D-pad to the mod (see dpad.py); the game must start again once after."""
        if dpad.ensure_bindings(GAME_PID[0]):
            self.speech.say("The mod has changed the game's controller settings, so holding LB with "
                            "the D-pad will no longer move you. Close the game and start it again "
                            "once for this to work.")

    def run(self):
        if not self.auto:
            self.speech.say("%s started. Waiting for %s." % (profile.TITLE, profile.GAME_NAME))
        checked = 0.0
        was_connected = False
        while True:
            try:
                self.tick()
            except NotReady:
                self.mem.lost()
            except Exception:
                logging.exception("tick failed")
                time.sleep(0.5)
            if self.auto:
                if self.connected:
                    was_connected = True
                elif was_connected or not find_pid():
                    logging.info("the game closed: auto-started copy stops")
                    self.guide_quiet()
                    return
                now = time.monotonic()
                if now - checked > 2.0:
                    checked = now
                    if read_pid() not in (0, os.getpid()):
                        logging.info("a copy was started by hand: auto-started copy stops")
                        self.guide_quiet()
                        return
            time.sleep(TICK)


PID_FILE = profile.user(profile.PID_NAME)


def read_pid():
    try:
        with open(PID_FILE) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def pid_alive(pid):
    """True if that process is running and is Python."""
    if not pid:
        return False
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)      # query
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        name = ctypes.create_unicode_buffer(260)
        size = ctypes.c_ulong(260)
        kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))
        return code.value == 259 and "python" in os.path.basename(name.value).lower()
    finally:
        kernel32.CloseHandle(handle)


def run_auto():
    """Called by coloaccess_auto.pyw (started with Windows): run the mod while the game runs.
    Returns when the game closes, or when a copy is started by hand (that copy wins)."""
    if not logging.getLogger().handlers:
        logging.basicConfig(filename=LOG_FILE, level=logging.DEBUG, encoding="utf-8",
                            format="%(asctime)s %(name)s %(levelname)s %(message)s")
    other = read_pid()
    if other != os.getpid() and pid_alive(other):
        return          # a copy is already running (started by hand)
    try:
        with open(PID_FILE, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    logging.info("auto-started for the game")
    App(auto=True).run()


def _processes():
    """{pid: (parent pid, exe name)} for every process."""
    from .procmem import kernel32 as k32, PROCESSENTRY32W, TH32CS_SNAPPROCESS
    out = {}
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return out


def _command_lines():
    """{pid: command line} for cmd and Python processes (through PowerShell)."""
    import json
    import subprocess
    script = ("Get-CimInstance Win32_Process -Filter \"Name='cmd.exe' or Name like 'py%'\" | "
              "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True,
                             text=True, timeout=15, creationflags=0x08000000)   # no window
        data = json.loads(res.stdout or "[]")
    except Exception as exc:
        logging.warning("could not list processes: %s", exc)
        return {}
    if isinstance(data, dict):
        data = [data]
    return {d["ProcessId"]: d.get("CommandLine") or "" for d in data}


def only_one_running():
    """Close every other copy of the mod, and the windows they ran in, so two copies never
    answer the same button and no old windows are left open (the newest one started wins)."""
    if os.name != "nt":
        return
    me = os.getpid()
    procs = _processes()
    mine = set()                       # this copy and the windows/launchers it runs under
    pid = me
    while pid and pid not in mine:
        mine.add(pid)
        pid = procs.get(pid, (0, ""))[0]
    kernel32 = ctypes.windll.kernel32
    lines = _command_lines()
    bat = ("start %s.bat" % profile.TITLE).lower()
    try:
        with open(PID_FILE) as f:
            old = int(f.read().strip() or 0)
    except (OSError, ValueError):
        old = 0

    def from_our_bat(pid):
        seen = set()
        while pid and pid not in seen:
            seen.add(pid)
            if bat in lines.get(pid, "").lower():
                return True
            pid = procs.get(pid, (0, ""))[0]
        return False

    closed = []
    for pid, line in lines.items():
        low = line.lower()
        ours = bat in low or ("-m coloaccess" in low and (from_our_bat(pid) or pid == old))
        if ours and pid not in mine:
            handle = kernel32.OpenProcess(0x0001, False, pid)          # terminate
            if handle:
                # exit code 0, so its window closes rather than waiting for a key
                kernel32.TerminateProcess(handle, 0)
                kernel32.CloseHandle(handle)
                closed.append(pid)
    if closed:
        logging.info("closed the copies and windows that were already running: %s", closed)
    try:
        with open(PID_FILE, "w") as f:
            f.write(str(me))
    except OSError:
        pass


def main():
    logging.basicConfig(filename=LOG_FILE, level=logging.DEBUG, encoding="utf-8",
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    only_one_running()
    if os.name == "nt":
        ctypes.windll.kernel32.SetConsoleTitleW(profile.TITLE)
    try:
        App().run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()


# Pokemon XD: Gale of Darkness: the same code, with XD's menus.
if profile.XD:
    from . import xd as _xd
    _xd.apply_main(globals())

