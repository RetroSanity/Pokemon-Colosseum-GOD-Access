"""What the game is doing, read from its memory.

Addresses are for Pokemon Colosseum, USA version (GC6E01). Each one was
checked against the running game; see NOTES.txt for how they were found.
"""
import json
import math
import logging
import os
import re
import string
import struct
import time

from .mem import valid, readable
from . import text as gtext
from . import nav as gnav
from .levels import Levels
from . import levels

log = logging.getLogger("game")

HERE = os.path.dirname(os.path.abspath(__file__))
from . import profile
with open(profile.data("names.json"), encoding="utf-8") as fh:
    _names = json.load(fh)
SPECIES = {int(k): v for k, v in _names["species"].items()}
MOVES = {int(k): v for k, v in _names["moves"].items()}
ITEMS = {int(k): v for k, v in _names["items"].items()}
ROOMS = {int(k): v for k, v in _names["rooms"].items()}
TYPES = _names["types"]
ABILITIES = _names["abilities"]
NATURES = _names["natures"]
# What each person's model looks like (from the model file names on the disc).
MODELS = {int(k): v for k, v in _names.get("models", {}).items()}
# Short descriptions of how people look, written from pictures (looks.json): used first.
try:
    with open(profile.data("looks.json"), encoding="utf-8") as _fh:
        LOOKS = {int(k): v for k, v in json.load(_fh).items() if v}
except (OSError, ValueError):
    LOOKS = {}
# Names the game has given people (learned from "NAME: ..." in what they say), by area and
# the person's model ("15:m801"), since who stands in which slot changes with the story.
# Older entries are by area and slot ("15:0") and are moved to the model the first time
# that person is seen.
LEARNED_FILE = profile.user("learned_names.json")
try:
    with open(LEARNED_FILE, encoding="utf-8") as _fh:
        LEARNED = dict(json.load(_fh))
except (OSError, ValueError):
    LEARNED = {}


def _save_learned():
    try:
        with open(LEARNED_FILE, "w", encoding="utf-8") as fh:
            json.dump(LEARNED, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass


RECURRING = {"Silva", "Duking", "Vander", "Nett", "Perr", "Folly", "Es Cade", "Fateen",
             "Miror B.", "Dakim", "Beluh", "Johnson", "Sherles", "Secc", "Marcia", "Trudly",
             "Senilor", "Ein", "Venus", "Gonzap", "Nascour", "Evice", "Skrub"}


def learned_name(room, index, model):
    name = LEARNED.get("%d:m%d" % (room, model))
    if name:
        return name
    # Someone met in another area: their own look (one name for it everywhere) follows them.
    # (Only the story's own people: a trainer's look is shared by many trainers.)
    names = {v for k, v in LEARNED.items() if k.endswith(":m%d" % model)}
    if len(names) == 1 and next(iter(names)) in RECURRING:
        return names.pop()
    old = LEARNED.pop("%d:%d" % (room, index), None)
    if old:
        if not any(k.startswith("%d:m" % room) and v == old for k, v in LEARNED.items()):
            LEARNED["%d:m%d" % (room, model)] = old
            _save_learned()
            return old
        _save_learned()
    return None


def _full_area_name(name):
    """The game's shortened area names written out ("Realgamtwr Dome" -> "Realgam Tower")."""
    for short, full in (("Realgamtwr Dome", "Realgam Tower"), ("Realgamtwr Lobby", "Realgam Tower"),
                        ("Realgamtwr", "Realgam Tower")):
        if name.startswith(short):
            return full + name[len(short):]
    return name


def learn_name(room, model, name, index=None):
    """Remember that the person with this model in area `room` is called `name`. Not when
    someone else here already has that name, or this person already has a name. Their slot
    is kept too ("68:m269#"), for when others here look the same (two researchers)."""
    key = "%d:m%d" % (room, model)
    if LEARNED.get(key):
        return False
    if any(k.startswith("%d:m" % room) and v == name for k, v in LEARNED.items()):
        return False
    LEARNED[key] = name
    if index is not None:
        LEARNED[key + "#"] = str(index)
    _save_learned()
    return True

# What things to check turned out to be (learned from what the game says when you check
# them, such as "There are some tips on Pokemon battles."), by (area, x, z).
THINGS_FILE = profile.user("learned_things.json")
try:
    with open(THINGS_FILE, encoding="utf-8") as _fh:
        LEARNED_THINGS = {tuple(int(x) for x in k.split(":")): v for k, v in json.load(_fh).items()}
except (OSError, ValueError):
    LEARNED_THINGS = {}


def learn_thing(room, x, z, name):
    """Remember what the thing to check at (x, z) in area `room` is."""
    key = (room, int(round(x)), int(round(z)))
    if LEARNED_THINGS.get(key) == name:
        return False
    LEARNED_THINGS[key] = name
    try:
        with open(THINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump({"%d:%d:%d" % k: v for k, v in LEARNED_THINGS.items()}, fh,
                      ensure_ascii=False, indent=1)
    except OSError:
        pass
    return True


def learned_thing(room, x, z):
    for (r, lx, lz), name in LEARNED_THINGS.items():
        if r == room and abs(lx - x) <= 2 and abs(lz - z) <= 2:
            if name == "bed" and profile.GAME == "xd":
                return "bed, rest in it to heal your Pokémon"   # "It's a bed. Want to rest?"
            return name
    return None


# Doors (and cell doors) that turned out to be locked, by area: {area: {trigger region}}.
LOCKED_FILE = profile.user("locked_doors.json")
try:
    with open(LOCKED_FILE, encoding="utf-8") as _fh:
        LOCKED = {int(k): set(v) for k, v in json.load(_fh).items()}
except (OSError, ValueError):
    LOCKED = {}

# Passages inside one area (the Under's lifts and stairs: its script moves you to
# another of the area's own entrances), and where each entrance turned out to put you:
# {area: {entrance: [x, y, z]}}, learned as you use them.
# Doors on the far side of something you can never cross (the Shadow Lab garage's
# caved-in floor): {"area:region"}, left out of the list.
OUT_OF_REACH = set()       # (the Lab garage's stairs: reachable from their own side after all)
# The collision system's head: a pointer to the area's collision file, then 0x28 bytes for
# each of its sections, with a flag at +0x24 (1: switched off, as an opened door is).
COLSYS_HEAD = 0x80404C68
PASSAGE_FN = -2
PASSAGE_NAMES = {"47:11": "UFO stop at the end of the walkway, step on to ride",
                 "47:12": "UFO stop by the Under Colosseum, step on to ride",
                 "47:13": "UFO stop by the TV studio, step on to ride",
                 "47:14": "UFO stop by the herb shop, step on to ride"}
PASSAGES_FILE = profile.user("learned_passages.json")
try:
    with open(PASSAGES_FILE, encoding="utf-8") as _fh:
        PASSAGES = {int(k): {int(e): p for e, p in v.items()} for k, v in json.load(_fh).items()}
except (OSError, ValueError):
    PASSAGES = {}


def _seg_distance(px, pz, seg):
    ax, az, bx, bz = seg
    dx, dz = bx - ax, bz - az
    length = dx * dx + dz * dz
    t = 0.0 if not length else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / length))
    return math.hypot(px - (ax + dx * t), pz - (az + dz * t))


# Names for the things you can check, for the whole game: by the message they show,
# and for the ones a script handles, by area and spot ("area:region").
try:
    with open(profile.data("object_names.json"),
              encoding="utf-8") as _fh:
        _objects = json.load(_fh)
    OBJECT_BY_MESSAGE = {int(k): v for k, v in _objects["messages"].items()}
    OBJECT_BY_PLACE = _objects["places"]
except (OSError, ValueError, KeyError):
    OBJECT_BY_MESSAGE, OBJECT_BY_PLACE = {}, {}


def _soft_caps(text):
    """Words the game writes in capitals ("JUSTY's", "ELEVATOR KEY") written as names."""
    import re
    return re.sub(r"\b([A-Z][A-Z\u00c9\u00e9]{2,})\b", lambda m: m.group(1).capitalize(), text)


def thing_name_from_text(text):
    """A short name for a thing from what the game says when you check it, or None:
    "There are some tips on Pokemon battles." gives "tips on Pokemon battles"."""
    import re
    m = re.match(r"^\s*(?:there\s+(?:is|are|was|were)|there's|it's|it\s+is|this\s+is|that's|"
                 r"it\s+(?:appears|seems|looks)\s+to\s+be)\s+"
                 r"(?:a\s+|an\s+|some\s+|the\s+|lots\s+of\s+|many\s+)?([^.!?,]+)", text, re.I)
    if not m:
        # "The city's streets are displayed." -> screen showing the city's streets
        shown = re.match(r"^\s*(?:the\s+)?([^.!?]+?)\s+(?:is|are)\s+(?:displayed|shown)\b", text, re.I)
        if shown and len(shown.group(1).split()) <= 8:
            return "screen showing the " + _soft_caps(shown.group(1).replace('"', ""))
        # "JUSTY's winning-streak records are listed." -> list of Justy's winning-streak records
        listed = re.match(r"^\s*(?:the\s+)?([^.!?]+?)\s+(?:is|are)\s+(?:listed|posted|written)\b", text, re.I)
        if listed and len(listed.group(1).split()) <= 8:
            return "list of " + _soft_caps(listed.group(1).replace('"', ""))
        # "The ELEVATOR KEY is missing from its slot." -> slot for the Elevator Key
        slot = re.match(r"^\s*(?:the\s+)?([^.!?]+?)\s+(?:is|are)\s+missing\s+from\s+its\s+(\w+)", text, re.I)
        if slot and len(slot.group(1).split()) <= 5:
            return "%s for the %s" % (slot.group(2), _soft_caps(slot.group(1)))
        return None
    words = m.group(1).replace('"', "").split()
    if words and words[0].lower() in ("lined", "filled", "stuffed", "packed", "crammed", "full",
                                      "stacked", "covered"):
        # "It's lined with books on Pokemon." names what holds them.
        holder = "bookshelf" if "book" in text.lower() else "shelf"
        words = [holder] + words
    most = 16 if words[:1] == ["book"] or "titled" in words[:3] else 10   # (a title in full)
    if not words or len(words) > most:
        words = words[:most]
        while len(words) > 2 and words[-1].lower() in ("and", "of", "the", "a", "an", "to", "on", "in"):
            words.pop()
    while words and words[-1].lower() in ("here", "there"):
        words.pop()
    words = [w.capitalize() if w.upper() == w and len(w) > 4 else w for w in words]   # (ONBS stays)
    name = " ".join(words).strip(" ,;:")
    if name and re.search(r"want to (?:rest|take a rest)", text, re.I):
        name += ", rest in it to heal your Pokémon"      # "It's a bed. Want to rest?"
    return name or None

# ---------------------------------------------------------------- addresses

MSG_MANAGER_PTR = 0x80478B08     # -> manager: u16 work count, +0x08 text banks, +0x20 works
MSG_WORK_SIZE = 0x68
EXTRA_MSG_WORKS = (0x80402418,)  # the help line under menus lives outside the pool
MAIN_TEXT_BANK = 0x802CF810      # text built into the game; other banks chain from it

WINDOW_SYSTEM = 0x80404ACC       # +0x04: id of the window with focus, +0x0C: first open window
MENU_DATA = 0x802E2DB8           # 0x1C bytes per menu
MENU_DATA_COUNT = 0x80478848
MENU_ITEMS = 0x802EF0A8          # 0x1C bytes per item
MENU_ITEM_COUNT = 0x80478968

PLAYER_DATA_PTR = 0x8047ADB8     # -> player's save data in memory
PARTY_OFFSET = 0xA0
POKEMON_SIZE = 0x138
MONEY_OFFSET = 0xAF4
COUPONS_OFFSET = 0xAF8
TRAINER_NAME_OFFSET = 0x70

ROOM_ID = 0x80478B1A             # u16, reads 0xFFFF while changing rooms

# The world. Positions are (x, y, z) floats; y is height. With the usual
# camera, pushing the stick up walks towards -z.
HERO_INDEX = 0x80426BD0           # s32, which of the two hero handles is in use
HERO_HANDLES = 0x8047D030         # u32 handle per index
RESOURCES = 0x8047AC5C            # -> table of 0x14-byte entries: +4 ptr, +8 0, +0xC handle
RESOURCE_COUNT = 0x8047AC60
MODEL_POS = 0x18                  # in a model: position, then rotation (radians) at +0x24
CAMERA_PTR = 0x8047AA74           # -> active camera; eye position at +0x70
FLOOR_CONTEXT = 0x8047ACC8        # -> -> the current room's row in the room table
# A room's row: +0x0C id, +0x18 entrances, +0x24 name.
PEOPLE_COUNT = 0x8047B1F8
PEOPLE = 0x8047B200               # -> 0xDC per person: +0 in use, +0x2C index, +0x9C x, +0xA4 z
PAD_STICK = 0x80401C2A
# Tables in common.rel, reached through the game's own (count, data) pointers.
INTERACTION_TABLE = (0x80478EC0, 0x80478EC4, 0x1C)   # things you walk into or press A at
TREASURE_TABLE = (0x80478EB8, 0x80478EBC, 0x1C)      # item boxes and items lying about
ROOM_TABLE = (0x80478FB8, 0x80478FBC, 0x4C)
COLLISION_FILE = 0x06            # resource type of a room's collision file
LOOK_NAMES = {0x13: "TV", 0x0D: "PC"}
# Where to stand to start a battle, found by trying: the room's script watches for you
# there (the walk-in trigger by the big Poke Ball is not it).
BATTLE_SPOTS = {11: [(-12.0, 8.0, 0.0)]}     # Pre Gym: the left-hand side of the battle area
# Areas whose game name is already the whole name (the Tower Colosseum, not
# "Tower Colosseum, casino colosseum" from its file name).
NAME_ONLY_ROOMS = {118, 227}
# Places that matter to the story but have nothing the game marks there:
# {room: [(kind, label, (x, y, z), [(stand x, stand z, face x, face z)])]}.
# Plates you stand on, by the area's file name (XD's): [(x, z, name)], found as round raised
# parts of the floor.
PLATES = {
    "M5_labo_1F": [(50.0, -125.0, "Purify Chamber plate, stand on it to work the Purify Chamber")],
}
# People only reached across a desk, by the area's file name: [((their x, z), (stand x, z))]
# for whoever stands at that place.
TALK_SPOTS = {}
EXTRA_THINGS = {
    # Realgam Tower 2F: walking up to the right-hand lift (the one Nascour rode up) has Rui
    # see he's gone; only after that does the left-hand lift bring Gonzap down.
    117: [("object", "right-hand elevator, the one Nascour took; walk up to it to move the story on",
           (55.0, 43.0, -10.0), [(40.0, -6.0, 55.0, -10.0)])],
}
# Walk-in scripts that take you to another area (the parameter is the area): 4 is an
# ordinary door; 31 is the way into somewhere special, such as Pyrite's Colosseum; 12 is
# Realgam Tower's doors between its domes, and its lifts.
DOOR_FNS = (4, 31, 12)
TOWER_DOOR_FN = 12
BATTLE_SPOT_FN = -1               # (the shared script's 6 is a lift, not a battle)
# The Shadow Pokémon Lab's code lock: a screen of nine Pokémon pictures (area 903 while shown).
LAB_LOCK_ROOM = 903
LAB_LOCK_CURSOR = 0x804FF54C       # f32 x (-0.9, 0, 0.9) then f32 y (1, 0, -1) of the cursor
LAB_LOCK_COUNT = 0x804FF883        # u8 pictures picked so far (the red lights)
LAB_LOCK_GRID = (("Sudowoodo", "Misdreavus", "Entei"),
                 ("Mightyena", "Quilava", "Raikou"),
                 ("Bayleef", "Suicune", "Croconaw"))
# Where doors and lifts lead, when several in one room have the same name (the Shadow
# Pokémon Lab's lifts): {room: [(x, z of the door as listed, words added to its name)]}.
DOOR_NOTES = {
    67: [(-134, -33, "west end, by the lift room on B3 near Odlow"),
         (85, 78, "in the DNA analyzer room, to the side-by-side lifts on B3"),
         (-85, 237, "far south-west, to B3's east side"),
         (135, -207, "north-east, to Ein's room on B3")],
    68: [(-59, -2, "stairs down to B3's west end"),
         (-5, -108, "north end past the code lock, down to Ein's room"),
         (99, 134, "east side, down to the side-by-side lifts on B3")],
    69: [(-114, -78, "west end"),
         (135, -210, "in Ein's room, north-east"),
         (90, 71, "left of the side-by-side pair, to the second basement's east side"),
         (120, 71, "right of the side-by-side pair, to the DNA analyzer room"),
         (-40, 191, "east side, to the lab basement's far south-west"),
         (-61, -63, "stairs up to Coren's room"),
         (61, -215, "in Ein's room, up to the second basement's north end")],
}
AUTO_DOOR_FN = 5                  # the shared script's door that opens as you walk up
MACHINE_ROOMS = (47,)           # areas with a machine listed as a person at 0 0 0 (the Under's UFO)
LIFT_FN = 6                       # the shared script's lift: (?, area it goes to, ?, 1 if down)
LIFTS = {}                        # {(area, region): "up" or "down"}, as found  # what some press-A script functions are
FLAG_DEFS = 0x80478F9C           # -> 8 bytes per story flag: +0 group/width, +4 bit number
FLAG_STORES = 0x80478EEC         # -> 4 stores of (size, -> bits)            # s8 x, s8 y of controller 1's main stick

# The game's own data tables (name fields are message numbers).
SPECIES_TABLE = (0x80478F90, 0x80478F94, 0x11C, 0x18)   # count ptr, base ptr, size, name
MOVE_TABLE = (0x80478DF8, 0x80478DFC, 0x38, 0x20)
ITEM_REMAP = 0x803681E8          # u16 per item number -> row in the item table
ITEM_MAX_ID = 0x80478BD8
ITEM_ROWS = 0x80478BB0
ITEM_TABLE = 0x80363CE8          # 0x28 bytes a row: +0x06 price, +0x10 name, +0x14 description
ITEM_ROW_SIZE = 0x28

# Text box variables: where the game keeps what each control code stands for.
# Found by reading the game's own handlers for each code (table at 0x80363778).
STRING_VARS = {
    0x0D: 0x8047ADC8, 0x0E: 0x8047ADCC, 0x41: 0x8047ADD0, 0x13: 0x8047ADE4,
    0x14: 0x8047ADE8, 0x15: 0x8047ADEC, 0x16: 0x8047ADF0, 0x17: 0x8047ADF4,
    0x18: 0x8047ADF8, 0x19: 0x8047ADFC, 0x1A: 0x8047AE00, 0x1B: 0x8047AE04,
    0x1C: 0x8047AE08, 0x1D: 0x8047AE0C, 0x22: 0x8047AE20, 0x23: 0x8047AE24,
    0x24: 0x8047AE28, 0x25: 0x8047AE2C, 0x26: 0x8047AE30, 0x27: 0x8047AE34,
    0x28: 0x8047AE38, 0x29: 0x8047AE3C, 0x2A: 0x8047AE40, 0x32: 0x8047AE60,
    0x33: 0x8047AE64, 0x36: 0x8047AE70, 0x37: 0x8047AE74, 0x4D: 0x8047AE88,
    0x51: 0x8047AE78, 0x57: 0x8047AE8C,
}
MSGID_VARS = {0x31: 0x8047AE5C, 0x55: 0x8047AE98, 0x56: 0x8047AE9C}
NUMBER_VARS = {
    0x2F: 0x8047AE54, 0x30: 0x8047AE58, 0x34: 0x8047AE68, 0x35: 0x8047AE6C,
    0x45: 0x8047AE68, 0x46: 0x8047AE6C, 0x49: 0x8047AE68, 0x4A: 0x8047AE6C,
    0x4B: 0x8047AE80, 0x4F: 0x8047AE68, 0x50: 0x8047AE94,
}
ITEM_VARS = {0x2D: 0x8047AE50, 0x2E: 0x8047AE52}
# In battle messages these hold the Pokemon on the field that is attacking,
# being hit, and so on (pointers to the game's on-field records).
BATTLE_MON_VARS = {0x0F: 0x8047ADD4, 0x10: 0x8047ADD8, 0x11: 0x8047ADDC,
                   0x12: 0x8047ADE0, 0x1E: 0x8047AE10}
BATTLE_SIDE_VARS = {0x1F: 0x8047AE14, 0x20: 0x8047AE18, 0x21: 0x8047AE1C,
                    0x42: 0x8047AE44, 0x43: 0x8047AE48, 0x44: 0x8047AE4C}
MOVE_VAR = 0x8047AE7C            # code 0x39
STABLE_VARS = {0x13, 0x2B, 0x2C, 0x00, 0x01, 0x07, 0x08, 0x09, 0x38, 0x52, 0x53,
               0x5A, 0x5B, 0x5C, 0x3D, 0x3E, 0x54, 0x5D, 0x5E, 0x04, 0x05, 0x06}
SPECIES_VAR = 0x8047AE90         # code 0x4E

AREA_NAMES = {
    "S1": "Outskirt Stand", "M1": "Phenac City", "M2": "Pyrite Town",
    "M3": "Agate Village", "M4": "The Under", "D1": "Shadow Pokémon Lab",
    "D2": "Mt. Battle", "D3": "Snagem Hideout", "D4": "Realgam Tower",
    "D5": "Deep Colosseum", "D6": "Pyrite Cave", "S2": "Team Snagem Hideout",
    "S3": "Mayor's House", "T1": "Ancient Colosseum",
}
ROOM_WORDS = {
    "out": "outside", "pc": "Pokémon Center", "shop": "shop", "house": "house",
    "gym": "gym", "stadium": "stadium", "colo": "colosseum", "police": "police station",
    "hotel": "hotel", "uranai": "fortune teller", "guild": "guild",
    "windmill": "windmill", "building": "building", "cave": "cave", "lab": "lab", "labo": "lab", "M4_houseA": "TV studio", "S2_2": "", "M4_enter": "lobby", "kanpo": "herb shop",
    "hall": "hall", "room": "room", "rest": "rest area", "tower": "tower",
    "dome": "dome", "casino": "casino", "bf": "", "1F": "first floor",
    "2F": "second floor", "3F": "third floor", "4F": "fourth floor", "5F": "fifth floor", "B1": "basement", "B2": "second basement",
}

# Every text the game lays out is noted by a small patch (see patches.ini):
# a counter, then 64 entries of (string address, x, y) in screen coordinates.
TEXT_LOG = 0x80001000
TEXT_LOG_ENTRIES = 0x80001010
TEXT_LOG_SLOTS = 64

# Menus whose entries are pictures rather than text: labels in cursor order.
PICTURE_MENUS = {
    170: ["New Game", "Continue", "Colosseum Battle", "Battle Now", "Options", "Quit"],
    # The pause menu (Start in the field). The PC port adds SETTINGS before EXIT.
    65: ["Pokémon", "PDA", "Items", "Save", "Settings", "Quit", "Exit"],
}
PAUSE_COUNT_AT = 0x19      # the pause menu window's u8 count of rows (7 with the port's SETTINGS and QUIT)


def _half_float(bits):
    return struct.unpack(">f", struct.pack(">HH", bits, 0))[0]


class ScreenText:
    """What text is on screen right now, and where.

    The patched game writes each text it draws into a ring of 64 slots and
    bumps a counter. Texts are redrawn every frame while they are visible, so
    anything written in the last moment is on screen.
    """

    KEEP = 0.35   # seconds a text counts as visible after it was last drawn

    def __init__(self, game):
        self.game = game
        self.m = game.m
        self.last_count = None
        self.seen = {}       # (ptr, x, y) -> [text, last seen]
        self.patched = None

    def poll(self, now):
        count = self.m.u32(TEXT_LOG)
        raw = self.m.read(TEXT_LOG_ENTRIES, TEXT_LOG_SLOTS * 8)
        if self.patched is None:
            code = self.m.u32(0x800FC7E0)
            self.patched = (code >> 26) == 18
        if not self.patched:
            # The PC port runs native code, so the Dolphin text-log patch is not there.
            return
        prev = self.last_count
        self.last_count = count
        if prev is None or count == prev:
            fresh = [] if prev is not None else range(TEXT_LOG_SLOTS)
        elif count > prev and count - prev < TEXT_LOG_SLOTS:
            fresh = [i % TEXT_LOG_SLOTS for i in range(prev, count)]
        elif count < prev and count < TEXT_LOG_SLOTS:
            fresh = range(count)
        else:
            fresh = range(TEXT_LOG_SLOTS)
        texts = {}
        for slot in fresh:
            ptr, xh, yh = struct.unpack(">IHH", raw[slot * 8:slot * 8 + 8])
            if not valid(ptr):
                continue
            key = (ptr, round(_half_float(xh)), round(_half_float(yh)))
            if key not in texts:
                try:
                    texts[key] = self.game.screen_string(ptr)
                except Exception:
                    continue
        for key, text in texts.items():
            if text:
                self.seen[key] = [text, now]
        for key in [k for k, v in self.seen.items() if now - v[1] > self.KEEP]:
            del self.seen[key]

    def current(self):
        """[(text, x, y, ptr)] sorted top to bottom, left to right."""
        items = [(v[0], k[1], k[2], k[0]) for k, v in self.seen.items()
                 if v[0] and gtext.looks_like_text(v[0])]
        items.sort(key=lambda t: (t[2] // 12, t[1]))
        return items

    def near(self, x, y, w, h):
        """The text drawn in or just right of a rectangle (a menu entry)."""
        if h <= 0:
            h = 24
        best = None
        for text, tx, ty, _ in self.current():
            if y - 12 <= ty < y + h and tx >= x - 12:
                score = abs(tx - x) + abs(ty - y) * 2
                if best is None or score < best[0]:
                    best = (score, text)
        return best[1] if best else ""


# Menus that are better described from game data than from their text.
SPECIAL_MENUS = {
    231: "list_menu_label",      # the PC port's own text lists (Move Deleter, move reminder)
    99: "party_slot_label",      # the party screen (from the pause menu)
    83: "summary_label",         # a Pokemon's summary: info, moves, ribbons
    76: "move_slot_label",       # choosing a move in battle
    255: "target_slot_label",    # choosing who a move is aimed at (double battles)
    96: "shop_slot_label",       # a shop's list of things to buy
    90: "item_action_label",     # what to do with a thing from the bag (USE, GIVE, TOSS...)
    97: "quantity_digit_label",  # how many to buy: which digit is being changed
    66: "party_move_label",      # picking one of a Pokemon's moves (an ETHER, a PP UP...)
    147: "pc_box_label",         # the PC's Pokemon storage: a box of 30
    148: "pc_party_label",       # the PC's Pokemon storage: your party beside the box
    156: "pc_action_label",      # what to do with a Pokemon in the PC (Move, Summary...)
    113: "silent_label",         # the P★DA's title bar (never chosen)
    115: "mail_list_label",      # the P★DA's e-mail list
    50: "snag_list_label",       # the P★DA's Snag List
    58: "memo_list_label",       # the P★DA's Strategy Memo: the Pokemon met
    162: "memo_detail_label",    # one Pokemon in the Strategy Memo
    52: "snag_entry_label",      # one Shadow Pokemon on the Snag List
    116: "mail_label",           # an e-mail being read
    37: "pc_item_label",         # the PC's item storage: the list to withdraw (or toss) from
    91: "quantity_digit_label",  # how many to put in the PC: which digit is being changed
    38: "digit3_label",          # how many to take out of the PC: which digit
    112: "name_choice_label",    # the name screen's NEW NAME and the names it offers
}
# The name screen's kinds (lbl_80266DD8, 0x10 each): heading, longest name, the names offered and
# how many. 0 the player's (the port puts a GBA hero's own name there), 1 your partner's (Rui's),
# 2 a Pokemon's nickname, 3 a box's.
NAME_KINDS = 0x80266DD8
NAME_NEW = 0x2EFD                     # "NEW NAME"
TITLE_NAME_ROOM = 929                 # a new game's name screen, on the title
# The P★DA's e-mail.
MAIL_LIST_MENU = 115
MAIL_MENU = 116
MAIL_SIZE = 0x2C
MAIL_FIRST = (16101, 16151, 16029)   # the first e-mail's sender, subject and text (Duking's)
INBOX_OFFSET = 0x7D20                # e-mails received, in the player's save data: u16 numbers
INBOX_SLOTS = 256
# The P★DA's Snag List: every Shadow Pokemon seen, as (species u16, shadow number u16).
SNAG_LIST_MENU = 50
SNAG_ENTRY_MENU = 52
SNAG_HIGHLIGHT_MENU = 46             # the bar over the highlighted row (its text piece's y)
SNAG_LIST_PTR = 0x8047A4D4
SNAG_COUNT = 0x8047A4DC
SNAG_TOP = 0x804A72B3                # u8: the first row shown
SNAG_ROW_Y, SNAG_ROW_STEP = 180, 23.9
# The P★DA's Strategy Memo.
MEMO_LIST_MENU = 58
MEMO_DETAIL_MENU = 162
MEMO_SPECIES = 0x803A689C            # u16: the Pokemon highlighted (or on show)
MEMO_INDEX = 0x803A6818              # u32: where it is in the list
MEMO_COUNT = 0x803A6828              # u32: how many Pokemon met
# Choosing a move to forget (the summary's moves page, with the new move under them).
SUMMARY_MENU = 83
FORGET_LIST_MENU = 86
FORGET_ROW = 0x803FB382              # u8: the move highlighted, 0 to 4 (4 is the new one)
FORGET_NEW_MOVE = 0x803FB398         # u16: the move being learned
PORT_SET_SEL = 0x7229E0              # colosseum.exe .bss: the Settings screen's int sel[4],
                                     # then page (+0x10) and open_ (+0x2C)
PORT_QUIT_AT = 0x6C1ED0              # colosseum.exe .bss: the Quit pop-up's (host/quitmenu.c) result_,
                                     # then confirm_yes, pending_opt, sel, stage (+0x10), open_ (+0x1C)
QUIT_OPTIONS = [("Close Game", "Exit the game and close the window."),
                ("Main Menu", "Return to the title screen and main menu."),
                ("Reload Save", "Reload your last saved game from the memory card."),
                ("Cancel", "Return to the pause menu.")]
QUIT_CONFIRM = ["Close the game? Any unsaved progress will be lost.",
                "Return to the main menu? Any unsaved progress will be lost.",
                "Reload your last save? Any unsaved progress will be lost."]
SUMMARY_MON_PTR = 0x803FB38C         # -> the Pokemon the summary screen is showing
SUMMARY_MODE = 0x803FB381            # u8 on the summary's moves page: 2 the page, 3 a move picked
                                     # out (A: its battle effect shown), 4 moving it (A again)
SUMMARY_MOVE_FROM = 0x803FB383       # u8: the move being moved (mode 4)
PC_ITEM_MENU = 37
PC_ITEM_OFFSET = 0x7974              # the PC's items in the player's save data: (item, count) u16s
PC_ITEM_SLOTS = 235
PC_ITEM_ROW = 0x8047A4AF             # u8: the highlighted row of the PC's item list
PC_STORE_QUANTITY_MENU = 91          # how many to put in: (.., .., most, count) u32s in its data
PC_TAKE_QUANTITY_MENU = 38           # how many to take out or toss: two u32s in its data
# The PC's Pokemon storage.
PC_BOX_MENU = 147
PC_PARTY_MENU = 148
PC_ACTION_MENU = 156
PC_CONFIRM_MENU = 167                # Yes and No in the PC
PC_BOX_PTR = 0x8047AE74              # the box on show (when it isn't pointing at something else)
PC_BOX_OFFSET = 0xB88                # first box in the player's save data (more in the port's memory)
PC_BOX_SIZE = 0x24A4                 # name (0x14 bytes) then 30 Pokemon
PC_BOX_NAME = 0x14
PC_BOX_SLOTS = 30
PC_COLUMNS = 6
SHOP_LIST_MENU = 96
ITEM_ACTION_MENU = 90

# The bag (Items on the pause menu). The window's cursor is the pocket; the list in
# each pocket keeps (first row shown, row highlighted) as two bytes, Items first.
BAG_MENU = 89
BAG_OFFSET = 0x7F0                   # in the player's save data: (item u16, count u16) slots
BAG_ROWS = 0x80404A9E                # + (5 - pocket) * 2: top row, highlighted row
POCKETS = {                          # window cursor: (name, offset in the bag, slots)
    5: ("Items", 0x000, 20),
    4: ("Poke Balls", 0x0FC, 16),
    3: ("TMs", 0x13C, 64),
    2: ("Berries", 0x23C, 46),
    1: ("Key items", 0x050, 43),
}
FIRST_TM = 289
TM_MOVES = (
    "Focus Punch", "Dragon Claw", "Water Pulse", "Calm Mind", "Roar", "Toxic", "Hail",
    "Bulk Up", "Bullet Seed", "Hidden Power", "Sunny Day", "Taunt", "Ice Beam", "Blizzard",
    "Hyper Beam", "Light Screen", "Protect", "Rain Dance", "Giga Drain", "Safeguard",
    "Frustration", "Solar Beam", "Iron Tail", "Thunderbolt", "Thunder", "Earthquake",
    "Return", "Dig", "Psychic", "Shadow Ball", "Brick Break", "Double Team", "Reflect",
    "Shock Wave", "Flamethrower", "Sludge Bomb", "Sandstorm", "Fire Blast", "Rock Tomb",
    "Aerial Ace", "Torment", "Facade", "Secret Power", "Rest", "Attract", "Thief",
    "Steel Wing", "Skill Swap", "Snatch", "Overheat")
SHOP_QUANTITY_MENU = 97

# Battles. The battle ("fight floor") lives at a fixed place in memory.
FIGHT_FLOOR = 0x8046DD90
FIGHT_SIDE_SIZE = 0x5230          # side 0 (you) then side 1 (the foe), from FLOOR+0x14
ON_FIELD = 0x80478254             # 8 pointers to the Pokemon out on the field
BATTLE_WINDOWS = {70, 71, 75, 76, 80, 241, 243, 255, 264}
SHADOW_TABLE = 0x80478F6C        # pointer to the Shadow Pokemon table, 0x38 a row
SHADOW_ROW = 0x38                 # +0x02 species, +0x08 full heart gauge in hundreds
SHADOW_RUSH = 0x164
HIDDEN_MOVE = 0x165               # shown as ???? for a Shadow Pokemon's locked moves
ACTION_CHOSEN = 0x62D             # in an on-field object: nonzero once its action is picked
MOVE_ROW = 0x38                   # +0x01 PP, +0x02 type, +0x04 accuracy, +0x16 power
STAT_NAMES = ["HP", "Attack", "Defense", "Special Attack", "Special Defense", "Speed"]
TYPE_NAMES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost",
              "Steel", "Mystery", "Fire", "Water", "Grass", "Electric", "Psychic", "Ice",
              "Dragon", "Dark", "Fairy"]      # Fairy (18): the port's Fairy type setting


# How well each type hits each other type (generation 3), where it isn't normal:
# {attacking type: {defending type: multiplier}}, by the names above.
_CHART = {
    "Normal": {"Rock": .5, "Ghost": 0, "Steel": .5},
    "Fighting": {"Normal": 2, "Flying": .5, "Poison": .5, "Rock": 2, "Bug": .5, "Ghost": 0,
                 "Steel": 2, "Psychic": .5, "Ice": 2, "Dark": 2},
    "Flying": {"Fighting": 2, "Rock": .5, "Bug": 2, "Steel": .5, "Grass": 2, "Electric": .5},
    "Poison": {"Poison": .5, "Ground": .5, "Rock": .5, "Ghost": .5, "Steel": 0, "Grass": 2},
    "Ground": {"Flying": 0, "Poison": 2, "Rock": 2, "Bug": .5, "Steel": 2, "Fire": 2,
               "Grass": .5, "Electric": 2},
    "Rock": {"Fighting": .5, "Flying": 2, "Ground": .5, "Bug": 2, "Steel": .5, "Fire": 2, "Ice": 2},
    "Bug": {"Fighting": .5, "Flying": .5, "Poison": .5, "Ghost": .5, "Steel": .5, "Fire": .5,
            "Grass": 2, "Psychic": 2, "Dark": 2},
    "Ghost": {"Normal": 0, "Ghost": 2, "Steel": .5, "Psychic": 2, "Dark": .5},
    "Steel": {"Rock": 2, "Steel": .5, "Fire": .5, "Water": .5, "Electric": .5, "Ice": 2},
    "Fire": {"Rock": .5, "Bug": 2, "Steel": 2, "Fire": .5, "Water": .5, "Grass": 2, "Ice": 2,
             "Dragon": .5},
    "Water": {"Ground": 2, "Rock": 2, "Fire": 2, "Water": .5, "Grass": .5, "Dragon": .5},
    "Grass": {"Flying": .5, "Poison": .5, "Ground": 2, "Rock": 2, "Bug": .5, "Steel": .5,
              "Fire": .5, "Water": 2, "Grass": .5, "Dragon": .5},
    "Electric": {"Flying": 2, "Ground": 0, "Water": 2, "Grass": .5, "Electric": .5, "Dragon": .5},
    "Psychic": {"Fighting": 2, "Poison": 2, "Steel": .5, "Psychic": .5, "Dark": 0},
    "Ice": {"Flying": 2, "Ground": 2, "Steel": .5, "Fire": .5, "Water": .5, "Grass": 2,
            "Ice": .5, "Dragon": 2},
    "Dragon": {"Steel": .5, "Dragon": 2},
    "Dark": {"Fighting": .5, "Ghost": 2, "Steel": .5, "Psychic": 2, "Dark": .5},
}

# The port's Fairy type (host/types.c) plays by generation 6's chart: a Fairy move hits Fighting,
# Dragon and Dark hard and Fire, Poison and Steel softly; Poison and Steel moves hit a Fairy hard,
# Fighting, Bug and Dark softly and Dragon not at all; and Steel no longer resists Ghost and Dark.
_CHART_FAIRY = {k: dict(v) for k, v in _CHART.items()}
_CHART_FAIRY["Fairy"] = {"Fighting": 2, "Dragon": 2, "Dark": 2, "Fire": .5, "Poison": .5, "Steel": .5}
for _att, _mult in (("Poison", 2), ("Steel", 2), ("Fighting", .5), ("Bug", .5), ("Dark", .5), ("Dragon", 0)):
    _CHART_FAIRY[_att]["Fairy"] = _mult
del _CHART_FAIRY["Ghost"]["Steel"], _CHART_FAIRY["Dark"]["Steel"]


class PortPacks:
    """What the launcher's expansion file (the game's COLO_POKEMON_PACKS, host/pokemonpacks.c) says
    that the game's own tables don't: the names of forms that are rows of their own (Tornadus'
    Therian Forme, Alolan Geodude...: their rows keep the base's name) and whether the Fairy type
    is on. Read once (only its small chunks), again if the launcher writes it anew."""

    # Forms with no name in the file: (national number, form) -> words after the name
    FORM_WORDS = {(710, 1): "small size", (710, 2): "large size", (710, 3): "super size",
                  (711, 1): "small size", (711, 2): "large size", (711, 3): "super size",
                  (678, 1): "female", (550, 1): "blue striped", (386, 1): "attack forme",
                  (386, 2): "defense forme", (386, 3): "speed forme"}

    def __init__(self):
        self.key = None
        self.names = {}         # row -> its form's name
        self.rows = {}          # row -> (base row, form)
        self.fairy = False
        self.checked = 0.0

    def refresh(self, proc):
        now = time.monotonic()
        if now - self.checked < 10:
            return
        self.checked = now
        try:
            from .hostui import process_env
            path = process_env(proc).get("COLO_POKEMON_PACKS") if proc else None
            st = os.stat(path) if path else None
        except Exception:
            return
        key = (path, st.st_mtime, st.st_size) if st else None
        if key == self.key:
            return
        self.key, self.names, self.rows, self.fairy = key, {}, {}, False
        if not key:
            return
        try:
            with open(path, "rb") as f:
                head = f.read(16)
                if head[:4] != b"CPKM":
                    return
                for _ in range(struct.unpack(">I", head[8:12])[0]):
                    h = f.read(8)
                    if len(h) < 8:
                        break
                    tag, size = h[:4], struct.unpack(">I", h[4:])[0]
                    if tag in (b"FROW", b"FFAC", b"TYPE"):
                        self._chunk(tag, f.read(size))
                        f.seek((-size) % 4, 1)
                    else:
                        f.seek((size + 3) & ~3, 1)
        except Exception as e:
            logging.info("packs file: %s", e)
        logging.info("packs file: %d form rows, %d form names, fairy %s",
                     len(self.rows), len(self.names), self.fairy)

    def _chunk(self, tag, d):
        if tag == b"TYPE":
            self.fairy = len(d) > 1 and d[1] > 18
        elif tag == b"FROW":
            for i in range(struct.unpack(">I", d[:4])[0]):
                row, base, form = struct.unpack(">HHB", d[4 + i * 8:9 + i * 8])
                self.rows[row] = (base, form)
        elif tag == b"FFAC":
            at, by_form = 4, {}
            for _ in range(struct.unpack(">I", d[:4])[0]):
                species, form, n = struct.unpack(">HHH", d[at:at + 6])
                at += 8
                name = d[at:at + n * 2].decode("utf-16-be", "replace").strip()
                at = (at + n * 2 + 3) & ~3
                face = struct.unpack(">I", d[at:at + 4])[0]
                at = (at + 4 + face + 3) & ~3
                if name:
                    by_form[(species, form & 0x7F)] = name
            for (species, form), name in by_form.items():
                if form == 0:
                    self.names[species] = name
            self._by_form = by_form

    def form_name(self, row, base_name, national_of):
        """The name of the form a row is, or "" for a species' own row."""
        if row in self.names:
            return self.names[row].replace("-", " ")
        if row not in self.rows:
            return ""
        base, form = self.rows[row]
        name = getattr(self, "_by_form", {}).get((base, form))
        if name:
            return name.replace("-", " ")
        words = self.FORM_WORDS.get((national_of(base), form))
        return "%s %s" % (base_name, words) if words else ""


def _effect_words(mult):
    if mult == 0:
        return "no effect"
    if mult >= 4:
        return "super effective, 4 times"
    if mult >= 2:
        return "super effective"
    if mult <= 0.25:
        return "not very effective, a quarter"
    if mult < 1:
        return "not very effective"
    return "normal effect"


def _bars_words(bars):
    """The heart gauge in words, for example "heart gauge 4 and a half of 5 bars"."""
    if bars <= 0:
        return "heart gauge empty, ready to be purified"
    whole = int(bars)
    if bars - whole >= 0.5:
        amount = "%d and a half" % whole if whole else "half a bar"
    else:
        amount = str(whole)
    return "heart gauge %s of 5 bars" % amount


def describe_name(mon):
    nick = mon["nickname"]
    name = mon["species"]
    return "%s, %s" % (nick, name) if nick and nick.lower() != name.lower() else name


def describe_pokemon(mon, detail=False):
    nick = mon["nickname"]
    name = mon["species"]
    if nick and nick.lower() != name.lower():
        name = "%s, %s" % (nick, name)
    words = ["%s, level %d, %d of %d HP" % (name, mon["level"], mon["hp"], mon["max_hp"])]
    if mon["shadow"]:
        bars = mon.get("heart_bars")
        if bars is None:
            words.append("Shadow Pokemon")
        else:
            words.append("Shadow Pokemon, " + _bars_words(bars))
    if mon["hp"] == 0:
        words.append("fainted")
    if detail:
        if mon["item"] and mon["item"] != "(None)":
            words.append("holding " + mon["item"])
        moves = ", ".join(name if pp is None else "%s %d PP" % (name, pp)
                          for name, pp in mon["moves"])
        if moves:
            words.append("moves: " + moves)
    return ". ".join(words)


class Game:
    def __init__(self, mem):
        self.m = mem
        self.screen = ScreenText(self)
        self._item_descriptions = None
        self._item_descriptions_at = 0.0

    # ------------------------------------------------------------ text banks

    def _banks(self):
        manager = self.m.ptr(MSG_MANAGER_PTR)
        bank = self.m.ptr(manager + 0x08) if manager else MAIN_TEXT_BANK
        seen = set()
        while bank and bank not in seen and len(seen) < 64:
            seen.add(bank)
            yield bank
            # The PC port joins text banks of its own, kept below the game's memory.
            bank = self.m.u32(bank + 0x08)
            if not readable(bank):
                break

    def _names_only(self, code):
        """Fills in only the player's and partner's names (they never change)."""
        if code == 0x2B:
            return self.trainer_name() or None
        if code == 0x2C:
            return self.partner_name() or None
        return None

    def message(self, msg_id, resolver=None, keep_lines=False):
        """Look up one of the game's own strings by its message number."""
        if not msg_id:
            return ""
        if resolver is None:
            resolver = self._names_only
        group = (msg_id >> 20) & 0xFFF
        wanted = msg_id & 0xFFFFF
        for bank in self._banks():
            header = self.m.read(bank, 8)
            if struct.unpack(">H", header[0:2])[0] != group:
                continue
            count = struct.unpack(">H", header[4:6])[0]
            if not 0 < count < 10000:
                continue
            table = self.m.read(bank + 0x10, count * 8)
            lo, hi = 0, count
            while lo < hi:
                mid = (lo + hi) // 2
                ident, offset = struct.unpack(">II", table[mid * 8:mid * 8 + 8])
                ident &= 0xFFFFF
                if ident == wanted:
                    raw = self.m.read(bank + offset, 1200)
                    return gtext.decode(raw, stop_at_page=False, resolver=resolver,
                                        keep_lines=keep_lines)[0]
                if ident < wanted:
                    lo = mid + 1
                else:
                    hi = mid
            # Some banks (the world map's) are not in order: look through all.
            for k in range(count):
                ident, offset = struct.unpack(">II", table[k * 8:k * 8 + 8])
                if ident & 0xFFFFF == wanted:
                    raw = self.m.read(bank + offset, 1200)
                    return gtext.decode(raw, stop_at_page=False, resolver=resolver,
                                        keep_lines=keep_lines)[0]
        return ""

    # ------------------------------------------------------- names and words

    def _table_name(self, table, index):
        count_ptr, base_ptr, size, name_off = table
        counter = self.m.lptr(count_ptr)
        base = self.m.lptr(base_ptr)
        if not counter or not base or not 0 <= index < self.m.u32(counter):
            return ""
        return self.message(self.m.u32(base + index * size + name_off))

    def species_name(self, index):
        name = self._table_name(SPECIES_TABLE, index) or SPECIES.get(index, "Pokemon %d" % index)
        form = self.form_name(index, name)
        return form or name

    def species_national(self, index):
        base = self.m.lptr(SPECIES_TABLE[1])
        return self.m.u16(base + index * SPECIES_TABLE[2] + 0x12) if base else 0

    def packs(self):
        """The launcher's expansion file's forms and Fairy type (Colosseum's numbers: not for XD)."""
        p = getattr(self, "_packs", None)
        if p is None:
            p = self._packs = PortPacks()
        if not profile.XD:
            p.refresh(getattr(self.m, "proc", None))
        return p

    def form_name(self, index, base_name):
        if profile.XD or index < 400:
            return ""
        try:
            return self.packs().form_name(index, base_name, self.species_national)
        except Exception:
            return ""

    def type_chart(self):
        try:
            fairy = self.packs().fairy if not profile.XD else False
        except Exception:
            fairy = False
        return _CHART_FAIRY if fairy else _CHART

    def move_name(self, move):
        return self._table_name(MOVE_TABLE, move) or MOVES.get(move, "move %d" % move)

    def _item_row(self, item):
        if not 0 <= item <= self.m.u32(ITEM_MAX_ID):
            return 0
        row = self.m.u16(ITEM_REMAP + item * 2)
        if row >= self.m.u32(ITEM_ROWS):
            return 0
        return ITEM_TABLE + row * ITEM_ROW_SIZE

    def item_name(self, item):
        row = self._item_row(item)
        name = self.message(self.m.u32(row + 0x10)) if row else ""
        return name or ITEMS.get(item, "item %d" % item)

    def item_price(self, item):
        row = self._item_row(item)
        return self.m.u16(row + 6) if row else 0

    def shop_slot_label(self, position):
        """A shop's list of things to buy (menu 96): name and price."""
        w = self._active_window(SHOP_LIST_MENU)
        obj = self.m.lptr(w + 0x60) if w else 0      # in the port's own memory
        stock = self.m.lptr(obj + 4) if obj else 0
        count = min(self.m.u32(obj + 8), 64) if obj else 0
        if not stock or not count:
            return None
        if position >= count:
            return "Cancel, %d of %d" % (count + 1, count + 1)
        item = self.m.u16(stock + position * 2)
        words = "%s, %d Poke dollars, %d of %d" % (self.item_name(item), self.item_price(item),
                                                   position + 1, count + 1)
        held = self.bag_count(item)
        words += ". You have %d" % held if held else ". You have none"
        desc = self.item_description(item)
        return "%s. %s" % (words, desc) if desc else words

    def item_description(self, item):
        row = self._item_row(item)
        return self.message(self.m.u32(row + 0x14)) if row else ""

    def bag(self):
        """While the bag is open: (pocket name, [(item, count)], highlighted index).
        The list ends with Cancel, shown as item 0."""
        if self.active_window_id() != BAG_MENU:
            return None
        w = next((w for w in self.windows() if w["menu"] == BAG_MENU and w["state"] == 7), None)
        if not w or w["cursor"] not in POCKETS:
            return None
        name, offset, slots = POCKETS[w["cursor"]]
        data = self.player_data()
        if not data:
            return None
        raw = self.m.read(data + BAG_OFFSET + offset, slots * 4)
        entries = []
        for i in range(slots):
            item, count = struct.unpack(">HH", raw[i * 4:i * 4 + 4])
            if not item:
                break
            entries.append((item, count))
        entries.append((0, 0))
        top, row = self.m.read(BAG_ROWS + (5 - w["cursor"]) * 2, 2)
        index = min(top + row, len(entries) - 1)
        return name, entries, index

    def bag_count(self, item):
        """How many of this item are in the bag (any pocket)."""
        data = self.player_data()
        if not data or not item:
            return 0
        total = 0
        for name, offset, slots in POCKETS.values():
            raw = self.m.read(data + BAG_OFFSET + offset, slots * 4)
            for i in range(slots):
                got, count = struct.unpack(">HH", raw[i * 4:i * 4 + 4])
                if not got:
                    break
                if got == item:
                    total += count
        return total

    def bag_entry_name(self, item, count, pocket=""):
        if not item:
            return "Cancel"
        name = self.item_name(item)
        if FIRST_TM <= item < FIRST_TM + len(TM_MOVES):
            name = "TM%02d, %s" % (item - FIRST_TM + 1, TM_MOVES[item - FIRST_TM])
        if pocket != "Key items" and count:
            name = "%s, %d held" % (name, count)
        return name

    def item_action_label(self, position):
        """The box after picking something in the bag: its list of choices lives in the
        port's own memory, (message id, ...) 12 bytes each."""
        w = self._active_window(ITEM_ACTION_MENU)
        obj = self.m.lptr(w + 0x60) if w else 0
        choices = self.m.lptr(obj + 4) if obj else 0
        count = self.m.u32(obj + 8) if obj else 0
        if not choices or not 0 <= position < min(count, 8):
            return None
        msg = self.m.u32(choices + position * 0x0C)
        return self.message(msg) if 0 < msg < 0x100000 else None

    def quantity_digit_label(self, position):
        return ["Tens", "Ones"][position] if position in (0, 1) else None

    def shop_quantity(self):
        """(how many, total cost) while choosing how many to buy, or None."""
        w = self._active_window(SHOP_QUANTITY_MENU)
        obj = self.m.lptr(w + 0x60) if w else 0
        count_at = self.m.lptr(obj + 0x0C) if obj else 0
        if not count_at:
            return None
        count = self.m.u32(count_at)
        unit = self.m.u32(obj + 8)
        if not 0 < count < 1000:
            return None
        return count, count * unit

    def _active_window(self, menu):
        if self.active_window_id() != menu:
            return 0
        for w in self.windows():
            if w["menu"] == menu and w["state"] == 7:
                return w["addr"]
        return 0

    def item_for_description(self, text):
        """The item whose description this is, as (name, price), or None."""
        # The table is built from the game's text, which reads differently
        # depending on which texts are loaded; if a description-like text is
        # not found, build it again (at most every few seconds).
        now = time.monotonic()
        if (self._item_descriptions is not None and text not in self._item_descriptions
                and len(text) > 12 and text.rstrip().endswith(".")
                and now - self._item_descriptions_at > 3.0):
            self._item_descriptions = None
        if self._item_descriptions is None:
            self._item_descriptions_at = now
            table = {}
            for item in range(1, self.m.u32(ITEM_MAX_ID) + 1):
                row = self._item_row(item)
                if not row:
                    continue
                desc = self.message(self.m.u32(row + 0x14))
                name = self.message(self.m.u32(row + 0x10))
                if desc and name:
                    table.setdefault(desc, (name, self.m.u16(row + 0x06)))
            self._item_descriptions = table
        return self._item_descriptions.get(text)

    def string_at(self, addr, depth=0):
        if not readable(addr):        # (the port keeps some, such as later moves' names, below)
            return ""
        raw = self.m.read(addr, 400)
        resolver = (lambda c: self.variable(c, depth + 1)) if depth < 2 else None
        return gtext.decode(raw, stop_at_page=False, resolver=resolver)[0]

    def world_map_place(self):
        """On the world map (menu 189): the highlighted place's name and
        description, which the map keeps in text variable 0x37."""
        if self.active_window_id() != WORLD_MAP_MENU:
            return None
        addr = self.m.ptr(STRING_VARS[0x37])
        if not valid(addr):
            return ""
        text = gtext.decode(self.m.read(addr, 600), stop_at_page=False, keep_lines=True)[0]
        lines = [l for l in text.split("\n") if l]
        if len(lines) < 2:
            return ""         # the Select and Cancel labels use the same variable

        name = string.capwords(lines[0]) if lines[0].isupper() else lines[0]
        rest = " ".join(lines[1:])
        return "%s. %s" % (name, rest) if rest else name

    def screen_string(self, addr):
        """A string drawn on screen, or None if it has blanks filled in from
        values that change while the screen is drawn (so what we would read
        now need not be what was drawn)."""
        if not readable(addr):
            return None
        raw = self.m.read(addr, 400)
        shaky = []

        def resolver(code):
            if code not in STABLE_VARS:
                shaky.append(code)
            return self.variable(code, 1)
        text = gtext.decode(raw, stop_at_page=False, resolver=resolver)[0]
        return None if shaky else text

    def variable(self, code, depth=0):
        """The words a text box control code stands for, or None."""
        if code in STRING_VARS:
            return self.string_at(self.m.lptr(STRING_VARS[code]), depth)
        if code in MSGID_VARS:
            return self.message(self.m.u32(MSGID_VARS[code]))
        if code in NUMBER_VARS:
            return str(self.m.u32(NUMBER_VARS[code]))
        if code in ITEM_VARS:
            return self.item_name(self.m.u16(ITEM_VARS[code]))
        if code == 0x39:
            return self.move_name(self.m.u16(MOVE_VAR))
        if code == 0x4E:
            return self.species_name(self.m.u16(SPECIES_VAR))
        if code in BATTLE_MON_VARS or code in BATTLE_SIDE_VARS:
            table = BATTLE_MON_VARS if code in BATTLE_MON_VARS else BATTLE_SIDE_VARS
            addr = self._field_mon(self.m.ptr(table[code]))
            if not addr:
                return None
            foe = addr >= FIGHT_FLOOR + 0x14 + FIGHT_SIDE_SIZE
            if code in BATTLE_SIDE_VARS:
                return "the foe's team" if foe else "your team"
            name = gtext.utf16_name(self.m.read(addr + 0x2E, 22))
            return ("the foe's " + name) if foe else name
        if code == 0x2B:
            return self.trainer_name() or "Wes"
        if code == 0x2C:
            return self.partner_name() or "Rui"
        return None

    # -------------------------------------------------------- message boxes

    def message_works(self):
        """Every text box the game is drawing: (address, id, start, page)."""
        works = []
        manager = self.m.ptr(MSG_MANAGER_PTR)
        addresses = list(EXTRA_MSG_WORKS)
        if manager:
            count = self.m.u16(manager)
            pool = self.m.ptr(manager + 0x20)
            if pool and count < 32:
                addresses += [pool + i * MSG_WORK_SIZE for i in range(count)]
        for addr in addresses:
            raw = self.m.read(addr, 0x34)
            if raw[0] == 0:
                continue
            msg_id, = struct.unpack(">I", raw[0x1C:0x20])
            start, page, cur = struct.unpack(">III", raw[0x28:0x34])
            if not readable(start) or not readable(page):
                continue
            works.append((addr, msg_id, start, page, cur, addr in EXTRA_MSG_WORKS))
        return works

    def message_works_dialogue(self):
        return [w for w in self.message_works() if not w[5]]

    def page_text(self, page, resolver=None):
        raw = self.m.read(page, 1600)
        return gtext.decode(raw, stop_at_page=True, resolver=resolver)[0]

    # --------------------------------------------------------------- windows

    def windows(self):
        """Open menu windows, oldest first: dicts with id, cursor, item."""
        result = []
        addr = self.m.ptr(WINDOW_SYSTEM + 0x0C)
        seen = set()
        while addr and addr not in seen and len(seen) < 48:
            seen.add(addr)
            raw = self.m.read(addr, 0xB4)
            menu = struct.unpack(">i", raw[4:8])[0]
            result.append({
                "addr": addr, "state": raw[0], "menu": menu,
                "top": struct.unpack(">b", raw[0x94:0x95])[0],
                "cursor": struct.unpack(">b", raw[0x95:0x96])[0],
                "closing": raw[0x98] or raw[0x99],
            })
            addr = struct.unpack(">I", raw[0x10:0x14])[0]
            if not valid(addr):
                break
        return result

    def active_window_id(self):
        return self.m.s32(WINDOW_SYSTEM + 0x04)

    def menu_items(self, menu):
        """The selectable entries of a menu: list of (item index, raw bytes)."""
        if not 0 <= menu < self.m.u32(MENU_DATA_COUNT):
            return []
        data = self.m.read(MENU_DATA + menu * 0x1C, 0x1C)
        idx = struct.unpack(">h", data[4:6])[0]
        limit = self.m.u32(MENU_ITEM_COUNT)
        items = []
        for _ in range(64):
            if not 0 <= idx < limit:
                break
            raw = self.m.read(MENU_ITEMS + idx * 0x1C, 0x1C)
            if raw[0] & 0x80:
                items.append((idx, raw))
            if raw[0] & 0x40:
                break
            idx = struct.unpack(">h", raw[0x18:0x1A])[0]
        return items

    def port_quit(self, host):
        """The port's Quit pop-up (from the field menu's QUIT, host/quitmenu.c) while it is up:
        (stage, row, yes, option): stage 0 the list of ways to leave, 1 "Are you sure?" with
        yes 0 on Cancel and 1 on the option chosen. Its statics are in colosseum.exe's .bss."""
        try:
            secs = host._writable_sections()
            bss = max(secs, key=lambda s: s[1])[0] if secs else 0
            if not bss:
                return None
            raw = host.proc.raw(bss + PORT_QUIT_AT, 0x20)
        except Exception:
            return None
        _, yes, option, row, stage = struct.unpack_from("<5i", raw, 0)
        is_open = struct.unpack_from("<i", raw, 0x1C)[0]
        if is_open != 1 or stage not in (0, 1) or not 0 <= row < 4 or yes not in (0, 1) \
                or not 0 <= option < 4:
            return None
        return stage, row, yes, option

    def port_settings(self, host):
        """The port's Settings screen (host/settingsmenu.c), from the field menu's SETTINGS:
        (page, row, rows, label, value, hint) while open. Its statics are in colosseum.exe's
        .bss: sel[4] (each page's row), then page, and open_ (found by watching them change).
        The rows are the port's own (host/settings.c, kept in xd.py for both games); their
        values are what the game wrote to its settings file as they changed, or else what
        the launcher started it with."""
        from . import xd as _xd
        try:
            secs = host._writable_sections()
            bss = max(secs, key=lambda s: s[1])[0] if secs else 0
            if not bss:
                return None
            raw = host.proc.raw(bss + PORT_SET_SEL, 0x30)
        except Exception:
            return None
        page = struct.unpack_from("<i", raw, 0x10)[0]
        is_open = struct.unpack_from("<i", raw, 0x2C)[0]
        if is_open != 1 or not 0 <= page < len(_xd.PORT_PAGES):
            return None
        row = struct.unpack_from("<i", raw, page * 4)[0]
        prefs = dict(_xd._launcher_settings())
        live = self._live_settings(host)
        prefs.update(live)
        rows = [r for r in _xd.PORT_ROWS[page] if not r[3] or r[3](prefs)]
        if not 0 <= row < len(rows):
            return _xd.PORT_PAGES[page], row, len(rows), "row %d" % (row + 1), "", ""
        sid, label, hint, _ = rows[row]
        if sid in live:
            v = live[sid]
            value = ("On" if v else "Off") if isinstance(v, bool) else (
                "%s percent" % v if sid.startswith("volume") else str(v))
        else:
            value = _xd._setting_value(sid, prefs)
        if not value:
            value = {"coopRoom": "Open room, press A", "coopPublic": "Off"}.get(sid, "")
        return _xd.PORT_PAGES[page], row, len(rows), label, value, hint

    def _live_settings(self, host):
        """The settings changed on the Settings screen so far (the file the game writes them
        to as they change, named in its COLO_SETTINGS_SAVE)."""
        import json, os
        from .hostui import process_env
        path = getattr(self, "_settings_file", None)
        if path is None:
            path = self._settings_file = process_env(host.proc).get("COLO_SETTINGS_SAVE", "")
        if not path:
            return {}
        cache = getattr(self, "_live_cache", (None, {}))
        try:
            stamp = os.path.getmtime(path), os.path.getsize(path)
        except OSError:
            return cache[1]
        if stamp == cache[0]:
            return cache[1]
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return cache[1]          # (caught while being written: the last good one)
        out = {}
        for k, v in data.items():
            # (the file has the values as the screen names them: "4x", "60", "On")
            if isinstance(v, str) and v in ("On", "Off"):
                v = v == "On"
            out[k] = v
        self._live_cache = (stamp, out)
        return out

    def menu_key_extra(self, window):
        """Something else that changes what a menu shows (a row kept outside the window)."""
        if window.get("menu") == SUMMARY_MENU:
            # the moves page's own cursor: looking at the moves one at a time, or moving one
            # (and up and down show the next Pokemon: the one shown, by its personality value)
            mon = self.m.ptr(SUMMARY_MON_PTR)
            pid = self.m.u32(mon + 4) if mon else 0
            return (self.m.u8(SUMMARY_MODE), self.m.u8(FORGET_ROW), self.m.u8(SUMMARY_MOVE_FROM), mon, pid)
        return None

    def move_text(self, move):
        """A move's description, as the summary shows it (its battle effect)."""
        base = self.m.lptr(MOVE_TABLE[1])
        if not base or not move:
            return ""
        return self.message(self.m.u32(base + move * MOVE_ROW + 0x2C))

    def name_choice_label(self, position):
        """The name screen: NEW NAME, then the names it offers. The player's own name screen is on
        the title; anywhere else "Your name?" is your partner's (WES, SETH, THOMAS for you, RUI,
        ANCA, YUKI for her: the menu's texts hold only the first list)."""
        if position == 0:
            return self.message(NAME_NEW)
        kind = 0 if self.room() == TITLE_NAME_ROOM else 1
        try:
            ptr, count = struct.unpack(">II", self.m.read(NAME_KINDS + kind * 0x10 + 8, 8))
            if readable(ptr) and 0 < position <= count <= 8:
                return self.message(self.m.u32(ptr + (position - 1) * 4))
        except Exception:
            pass
        return None

    def menu_labels(self, window):
        """All the entries' labels of a window's menu (for filtering)."""
        labels = set(self.message(i) for i in self.menu_text_blocks(window["menu"]))
        labels.discard("")
        count = len(self.menu_items(window["menu"]))
        for pos in range(count):
            probe = dict(window, top=0, cursor=pos)
            label = self.menu_label(probe)
            if label:
                labels.add(label)
        return labels

    def menu_label(self, window):
        """Best description of the highlighted entry of a window, or ''."""
        position = window["top"] + window["cursor"]
        special = SPECIAL_MENUS.get(window["menu"])
        if special:
            label = getattr(self, special)(position)
            if label is not None:
                return label
        labels = PICTURE_MENUS.get(window["menu"])
        if labels and 0 <= position < len(labels):
            return labels[position]
        items = self.menu_items(window["menu"])
        if not 0 <= position < len(items):
            return ""
        _, raw = items[position]
        msg_id = struct.unpack(">I", raw[0x10:0x14])[0]
        if msg_id:
            return self.message(msg_id)
        # Otherwise, whatever text the game drew on that entry's row.
        x, y, w, h = struct.unpack(">hhhh", raw[2:10])
        drawn = self.screen.near(x, y, w, h)
        if drawn:
            return drawn
        # The window's own texts (the PC port: the game's text pieces that are switched on),
        # one per entry, top to bottom.
        try:
            texts = self.window_texts(window["addr"]) if window.get("addr") else []
        except Exception:
            texts = []
        if texts and len(texts) == len(items):
            return texts[position][0]
        if texts:
            near = [t for t in texts if abs(t[2] - y) <= 12]
            if near:
                return min(near, key=lambda t: abs(t[2] - y) * 2 + abs(t[1] - x))[0]
        # Some menus draw all their entries as one block of text, one line
        # per entry, attached to an entry you cannot select.
        # Others number their entries' texts one after another from the id
        # attached to that entry.
        for text_id in self.menu_text_blocks(window["menu"]):
            lines = [l for l in self.message(text_id, keep_lines=True).split("\n") if l]
            if len(lines) == len(items):
                return lines[position]
            if len(lines) == 1:
                run = [self.message(text_id + i) for i in range(len(items))]
                if all(run) and all(len(t) <= 20 for t in run):
                    return run[position]
        return ""

    def menu_text_blocks(self, menu):
        data = self.m.read(MENU_DATA + menu * 0x1C, 0x1C)
        idx = struct.unpack(">h", data[4:6])[0]
        limit = self.m.u32(MENU_ITEM_COUNT)
        found = []
        for _ in range(64):
            if not 0 <= idx < limit:
                break
            raw = self.m.read(MENU_ITEMS + idx * 0x1C, 0x1C)
            msg_id = struct.unpack(">I", raw[0x10:0x14])[0]
            if msg_id and not raw[0] & 0x80:
                found.append(msg_id)
            if raw[0] & 0x40:
                break
            idx = struct.unpack(">h", raw[0x18:0x1A])[0]
        return found

    # ------------------------------------------------------------ the player

    def player_data(self):
        return self.m.ptr(PLAYER_DATA_PTR)

    def trainer_name(self):
        base = self.player_data()
        if not base:
            return ""
        return gtext.utf16_name(self.m.read(base + TRAINER_NAME_OFFSET, 22))

    def partner_name(self):
        base = self.player_data()
        if not base:
            return ""
        name = gtext.utf16_name(self.m.read(base + TRAINER_NAME_OFFSET + 0xAC2, 22))
        return name if gtext.looks_like_text(name) else ""

    def money(self):
        base = self.player_data()
        if not base:
            return None
        return self.m.u32(base + MONEY_OFFSET), self.m.u32(base + COUPONS_OFFSET)

    def party(self):
        base = self.player_data()
        if not base:
            return []
        mons = []
        for slot in range(6):
            raw = self.m.read(base + PARTY_OFFSET + slot * POKEMON_SIZE, POKEMON_SIZE)
            mon = parse_pokemon(raw)
            if mon:
                mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
                self.fill_moves(mon)
                mons.append(mon)
        return mons

    def battle_team(self):
        """Your Pokemon in the current battle, in the order the game lists them."""
        mons = []
        for j in range(6):
            addr = FIGHT_FLOOR + 0xAC + 0xAEC + j * 0x154
            mon = parse_pokemon(self.m.read(addr, POKEMON_SIZE))
            if not mon:
                break
            mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
            self.fill_moves(mon)
            mons.append(mon)
        return mons

    def in_battle(self):
        """True while a battle is on screen (its windows are open). The list
        of Pokemon on the field is left over after a battle ends, so it
        cannot tell us this on its own."""
        return any(w["menu"] in BATTLE_WINDOWS for w in self.windows())

    def battle_on(self):
        """True during a battle, its own party screen too (where the battle's windows are
        closed): then HP and order come from the battle, not the saved party."""
        # (the battle's list is left over afterwards, so not that on its own; the pause
        # menu and going back to the field clear `fighting`)
        if self.in_battle():
            self.fighting = True
            return True
        return getattr(self, "fighting", False)

    def party_slot_label(self, position):
        battle = self.battle_on()
        mons = self.battle_team() if battle else self.party()
        if 0 <= position < 6:
            if position < len(mons):
                words = describe_pokemon(mons[position])
                if battle:
                    out = {m["pid"] for m in self.own_on_field() if m["hp"]}
                    if mons[position]["pid"] in out:
                        words += ". In battle"
                return words
            return "empty"
        if position == 6:
            return "Exit"
        return None

    def species_abilities(self, species):
        base = self.m.lptr(SPECIES_TABLE[1])
        if not base:
            return []
        a1, a2 = self.m.read(base + species * SPECIES_TABLE[2] + 0x32, 2)
        return [a for a in (a1, a2) if a]

    def party_move_label(self, position):
        """One of the moves of the Pokemon picked on the party screen just before (to put
        PP back with an ETHER, say): its name, PP and type."""
        mons = self.battle_team() if self.battle_on() else self.party()
        pos = getattr(self, "party_position", 0)
        if not 0 <= pos < len(mons):
            return None
        moves = [(m, pp) for m, pp in mons[pos].get("move_ids", []) if m]
        if not 0 <= position < len(moves):
            return None
        move, pp = moves[position]
        return "%s, %d of %d" % (self.describe_move(move, pp), position + 1, len(moves))

    # ------------------------------------------------------------- the PC

    def window_texts(self, window_addr):
        """[(text, x, y)] the texts a window shows (its text pieces that are switched on),
        from the game's own list of them, top to bottom."""
        out = []
        node = self.m.ptr(window_addr + 0x1C)
        seen = set()
        while node and node not in seen and len(seen) < 200:
            seen.add(node)
            try:
                raw = self.m.read(node, 0x58)
            except Exception:
                break
            flag = raw[4]
            msg = struct.unpack(">H", raw[0x4E:0x50])[0]
            x, y = struct.unpack(">hh", raw[0x50:0x54])
            if flag == 7 and msg:
                text = self.message(msg)
                if text:
                    out.append((text, x, y, msg))
            node = struct.unpack(">I", raw[0:4])[0]
            if not valid(node):
                break
        out.sort(key=lambda t: (t[2], t[1]))
        return out

    def pc_box(self):
        """(address, name, number) of the box the PC is showing, or None."""
        p = self.m.u32(PC_BOX_PTR)
        ok = False
        if readable(p) and p % 4 == 0:
            base = self.player_data()
            if valid(p):
                first = base + PC_BOX_OFFSET if base else 0
                ok = bool(first) and p >= first and (p - first) % PC_BOX_SIZE == 0 and \
                    (p - first) // PC_BOX_SIZE < 3
            else:
                ok = True                       # the port's extra boxes
            if ok:
                try:
                    name = self.m.read(p, PC_BOX_NAME).decode("utf-16-be", "ignore").split("\0")[0]
                except Exception:
                    name = ""
                ok = 0 < len(name) <= 10 and all(32 <= ord(ch) < 0x3000 for ch in name)
                if ok:
                    digits = "".join(ch for ch in name if ch.isdigit())
                    self._pc_box = (p, name, int(digits) if digits else None)
        if getattr(self, "_pc_box", None) is None:
            base = self.player_data()            # not known yet: the first box
            if base:
                return (base + PC_BOX_OFFSET, "BOX1", 1)
        return getattr(self, "_pc_box", None)

    def pc_box_mons(self, box_addr):
        mons = []
        for i in range(PC_BOX_SLOTS):
            try:
                mon = parse_pokemon(self.m.read(box_addr + PC_BOX_NAME + i * POKEMON_SIZE, POKEMON_SIZE))
            except Exception:
                mon = None
            if mon:
                mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
                self.fill_moves(mon)
            mons.append(mon)
        return mons

    def pc_box_label(self, position):
        box = self.pc_box()
        if not box:
            return None
        mons = self.pc_box_mons(box[0])
        if 0 <= position < PC_BOX_SLOTS:
            row, column = position // PC_COLUMNS + 1, position % PC_COLUMNS + 1
            mon = mons[position]
            self.pc_focus = mon
            if not mon:
                return "Empty, row %d, column %d" % (row, column)
            return "%s. Row %d, column %d" % (describe_pokemon(mon), row, column)
        if position == PC_BOX_SLOTS:
            count = sum(1 for m in mons if m)
            return "%s, %d Pokemon. Left and right change box" % (box[1], count)
        if position == PC_BOX_SLOTS + 1:
            return "Party Pokemon"
        return None

    def pc_party_label(self, position):
        mons = self.party()
        if 0 <= position < len(mons):
            self.pc_focus = mons[position]
            return "%s, %d of %d" % (describe_pokemon(mons[position]), position + 1, len(mons))
        if 0 <= position <= 6:
            return "Exit"
        return None

    def pc_action_label(self, position):
        w = self._active_window(PC_ACTION_MENU)
        if not w:
            return None
        texts = [t for t in self.window_texts(w)]
        if 0 <= position < len(texts):
            return texts[position][0]
        return ""

    def pc_items(self):
        base = self.player_data()
        if not base:
            return []
        raw = self.m.read(base + PC_ITEM_OFFSET, PC_ITEM_SLOTS * 4)
        out = []
        for i in range(PC_ITEM_SLOTS):
            item, count = struct.unpack(">HH", raw[i * 4:i * 4 + 4])
            if not item:
                break
            out.append((item, count))
        return out

    def pc_item_row(self):
        return self.m.u8(PC_ITEM_ROW)

    def pc_item_label(self, position):
        items = self.pc_items()
        row = self.pc_item_row()
        if 0 <= row < len(items):
            item, count = items[row]
            name = self.bag_entry_name(item, 0)
            words = "%s, %d stored, %d of %d" % (name, count, row + 1, len(items) + 1)
            about = self.item_description(item)
            return "%s. %s" % (words, about) if about else words
        if row == len(items):
            return "Cancel" if items else "Cancel. Nothing is stored"
        return None

    def digit3_label(self, position):
        return ["Hundreds", "Tens", "Ones"][position] if position in (0, 1, 2) else None

    def pc_quantity(self):
        """('store', how many, most) or ('take', a, b) while choosing how many items to
        put in or take out of the PC, or None."""
        w = self._active_window(PC_STORE_QUANTITY_MENU)
        obj = self.m.lptr(w + 0x60) if w else 0
        if obj:
            most, count = self.m.u32(obj + 8), self.m.u32(obj + 0x0C)
            if 0 < count < 1000 and 0 < most < 1000:
                return ("store", count, most)
        w = self._active_window(PC_TAKE_QUANTITY_MENU)
        obj = self.m.lptr(w + 0x60) if w else 0
        if obj:
            a, b = self.m.u32(obj), self.m.u32(obj + 4)
            if 0 < a < 1000 and 0 < b < 1000:
                return ("take", a, b)
        return None

    # ------------------------------------------------------------- the P★DA

    def silent_label(self, position):
        return ""

    def mail_table(self):
        """Address of the game's table of e-mails (0x2C bytes each: +0x0C sender, +0x10
        subject, +0x14 text, as message numbers), found by its first e-mail, or 0."""
        base = getattr(self, "_mail_table", 0)
        if base and self.m.u32(base + 0x10) == MAIL_FIRST[1]:
            return base
        self._mail_table = 0
        now = time.monotonic()
        if now - getattr(self, "_mail_search", 0.0) < 30:
            return 0
        self._mail_search = now
        needle = struct.pack(">III", *MAIL_FIRST)
        for off in range(0, 0x1800000, 0x100000):
            try:
                chunk = self.m.read(0x80000000 + off, 0x100000 + 16)
            except Exception:
                continue
            i = chunk.find(needle)
            if i >= 0:
                self._mail_table = 0x80000000 + off + i - 0x0C
                return self._mail_table
        return 0

    def mail(self, index):
        """(sender, subject, text message numbers) of e-mail number index, or None."""
        base = self.mail_table()
        if not base or not 0 <= index < 200:
            return None
        sender, subject, text = struct.unpack(">III", self.m.read(base + index * MAIL_SIZE + 0x0C, 12))
        if not (0 < sender < 0x100000 and 0 < subject < 0x100000):
            return None
        return sender, subject, text

    def inbox(self):
        """The e-mails received, as numbers, in the order the save keeps them."""
        base = self.player_data()
        if not base:
            return []
        # A list of u16 e-mail numbers, 0xFF where there's none.
        raw = self.m.read(base + INBOX_OFFSET, INBOX_SLOTS * 2)
        out = []
        for i in range(INBOX_SLOTS):
            index = struct.unpack(">H", raw[i * 2:i * 2 + 2])[0]
            if index >= 0xFF:
                break           # the list is filled in order: the rest is empty
            if index not in out:
                out.append(index)
        return out

    def mail_list_label(self, position):
        w = self._active_window(MAIL_LIST_MENU)
        if position >= 10:
            texts = sorted(self.window_texts(w), key=lambda t: t[1]) if w else []
            k = position - 10
            return texts[k][0] if 0 <= k < len(texts) else None
        mails = self.inbox()
        if len(mails) > 1 and getattr(self, "mail_newest_first", True):
            mails = mails[::-1]
        if not 0 <= position < len(mails):
            return None
        info = self.mail(mails[position])
        if not info:
            return None
        sender, subject, _ = info
        return "%s, from %s, %d of %d" % (self.message(subject), self.message(sender),
                                          position + 1, len(mails))

    def mail_reading(self):
        """The message number of the e-mail text on show, or 0."""
        w = self._active_window(MAIL_MENU)
        texts = self.window_texts(w) if w else []
        longest = max(texts, key=lambda t: len(t[0]), default=None)
        return longest[3] if longest else 0

    def mail_label(self, position):
        body = self.mail_reading()
        if not body:
            return None
        text = self.message(body)
        base = self.mail_table()
        if base:
            for index in self.inbox() or range(200):
                info = self.mail(index)
                if info and info[2] == body:
                    return "Subject: %s. From: %s. %s Up and down for the other e-mails." % (
                        self.message(info[1]), self.message(info[0]), text)
        return text

    def snag_row(self):
        """Which row of the Snag List is highlighted, or None."""
        bar = next((w for w in self.windows() if w["menu"] == SNAG_HIGHLIGHT_MENU and w["state"] == 7), None)
        node = self.m.ptr(bar["addr"] + 0x1C) if bar else 0
        if not node:
            return None
        y = struct.unpack(">h", self.m.read(node + 0x52, 2))[0]
        shown = int(round((y - SNAG_ROW_Y) / SNAG_ROW_STEP))
        if not 0 <= shown < 10:
            return None
        return self.m.u8(SNAG_TOP) + shown

    def snag_entries(self):
        lst = self.m.ptr(SNAG_LIST_PTR)
        count = self.m.u32(SNAG_COUNT)
        if not lst or not 0 < count <= 100:
            return []
        raw = self.m.read(lst, count * 4)
        return [struct.unpack(">HH", raw[i * 4:i * 4 + 4]) for i in range(count)]

    def owned_mons(self):
        """Your party and the PC's first boxes."""
        mons = list(self.party())
        base = self.player_data()
        if base:
            for b in range(3):
                mons += [m for m in self.pc_box_mons(base + PC_BOX_OFFSET + b * PC_BOX_SIZE) if m]
        return mons

    def _snag_words(self, species, shadow, detail=False):
        name = self.species_name(species)
        mine = next((m for m in self.owned_mons() if m["shadow_id"] == shadow), None)
        if not mine:
            return "%s, not snagged" % name if detail else name
        if mine["heart"] < 0:
            state = "snagged and purified"
        elif mine["heart"] == 0:
            state = "snagged, heart gauge empty, ready to be purified"
        else:
            state = "snagged, still a Shadow Pokemon"
        return "%s, %s" % (name, state)

    def snag_list_label(self, position):
        entries = self.snag_entries()
        row = self.snag_row()
        if row is None or not 0 <= row < len(entries):
            return None
        species, shadow = entries[row]
        self.snag_focus = row
        return "%s, %d of %d" % (self._snag_words(species, shadow), row + 1, len(entries))

    def snag_entry_label(self, position):
        entries = self.snag_entries()
        row = getattr(self, "snag_focus", None)
        if row is None or not 0 <= row < len(entries):
            return None
        species, shadow = entries[row]
        return self._snag_words(species, shadow, detail=True)

    def memo_entry(self):
        """(species, place in the list, how many) in the Strategy Memo, or None."""
        species = self.m.u16(MEMO_SPECIES)
        index, count = self.m.u32(MEMO_INDEX), self.m.u32(MEMO_COUNT)
        if not 0 < species <= 1200 or not 0 <= index < count <= 1200:
            return None
        return species, index, count

    def _owned_species(self):
        return {m["species_id"] for m in self.owned_mons()}

    def memo_list_label(self, position):
        entry = self.memo_entry()
        if not entry:
            return None
        species, index, count = entry
        caught = ", caught" if species in self._owned_species() else ""
        return "%s%s, %d of %d" % (self.species_name(species), caught, index + 1, count)

    def memo_detail_label(self, position):
        entry = self.memo_entry()
        if not entry:
            return None
        species, index, count = entry
        words = [self.species_name(species)]
        if species in self._owned_species():
            types = self.species_types(species)
            if types:
                words.append(" and ".join(types) + " type")
            abilities = [ABILITIES[a] for a in self.species_abilities(species) or [] if 0 < a < len(ABILITIES)]
            if abilities:
                words.append("Ability " + " or ".join(abilities))
        else:
            words.append("Not caught yet, so its details are not known")
        words.append("%d of %d. Up and down for the others" % (index + 1, count))
        return ". ".join(words)

    def pc_open(self):
        return any(w["menu"] in (PC_BOX_MENU, PC_PARTY_MENU) for w in self.windows())

    def forgetting(self):
        """True while choosing a move to forget to make room for a new one."""
        return any(w["menu"] == FORGET_LIST_MENU and w["state"] == 7 for w in self.windows())

    def summary_mon(self):
        """The Pokemon the summary screen is showing, or None."""
        p = self.m.ptr(SUMMARY_MON_PTR)
        if not p:
            return None
        try:
            mon = parse_pokemon(self.m.read(p, POKEMON_SIZE))
        except Exception:
            return None
        if mon:
            mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
            self.fill_moves(mon)
        return mon

    def forget_label(self):
        new = self.m.u16(FORGET_NEW_MOVE)
        row = self.m.u8(FORGET_ROW)
        name = getattr(self, "learning", None)
        mons = self.battle_team() if self.battle_on() else self.party()
        mon = self.summary_mon()
        if mon is None and name:
            mon = next((m for m in mons if name.upper() in ((m["nickname"] or "").upper(), m["species"].upper())), None)
        if mon is None:
            # whoever doesn't know the new move and has four moves
            mon = next((m for m in mons if len(m["move_ids"]) == 4 and all(mv != new for mv, _ in m["move_ids"])), None)
        if not mon or not 0 <= row <= 4:
            return None
        if row < len(mon["move_ids"]):
            move, pp = mon["move_ids"][row]
            words = self.describe_move(move, pp)
        else:
            info = self.move_info(new)
            words = "New move: " + self.describe_move(new, info["pp"] if info else None)
        return "%s. %d of 5" % (words, row + 1)

    def summary_label(self, page):
        """The Pokemon summary screen: page 0 its profile, 1 its moves, 2 its ribbons.
        It shows the Pokemon picked on the party screen just before (or in the PC)."""
        if self.forgetting():
            label = self.forget_label()
            if label:
                return label
        mons = self.battle_team() if self.battle_on() else self.party()
        pos = getattr(self, "party_position", 0)
        mon = self.summary_mon()
        if mon:
            pass
        elif getattr(self, "pc_focus", None) and self.pc_open():
            mon = self.pc_focus
        elif 0 <= pos < len(mons):
            mon = mons[pos]
        if not mon:
            return None
        name = mon["nickname"] or mon["species"]
        if page == 0:
            words = ["Info. %s, level %d" % (describe_name(mon), mon["level"])]
            types = self.species_types(mon["species_id"])
            if types:
                words.append(" and ".join(types) + " type")
            abilities = self.species_abilities(mon["species_id"])
            if abilities:
                ability = abilities[mon.get("ability_bit", mon["pid"] & 1)] if len(abilities) > 1 else abilities[0]
                if ability < len(ABILITIES):
                    words.append("Ability " + ABILITIES[ability])
            stats = mon["stats"]
            words.append("HP %d of %d. Attack %d, Defense %d, Special Attack %d, "
                         "Special Defense %d, Speed %d" % ((mon["hp"],) + tuple(stats)))
            if mon["shadow"] and mon.get("heart_bars") is not None:
                words.append("Shadow Pokemon, " + _bars_words(mon["heart_bars"]))
            words.append("%s nature" % NATURES[mon["pid"] % 25])
            words.append("Holding " + mon["item"] if mon["item"] and mon["item"] != "(None)"
                         else "Holding nothing")
            return ". ".join(words) + "."
        if page == 1:
            mode, row = self.m.u8(SUMMARY_MODE), self.m.u8(FORGET_ROW)
            count = len(mon["move_ids"])
            if mode in (3, 4) and 0 <= row < count:
                move, pp = mon["move_ids"][row]
                words = self.describe_move(move, pp)
                text = self.move_text(move)
                if text and text != "Message is not set":
                    words += ". " + text.strip().rstrip(".")
                words += ". %d of %d" % (row + 1, count)
                if mode == 4:
                    start = self.m.u8(SUMMARY_MOVE_FROM)
                    if start == row:
                        words = "Moving %s. Up and down to choose its new place, A to put it there, B to stop. %s" % (
                            self.move_name(move), words)
                    elif 0 <= start < count:
                        words = "Swap with %s: %s" % (self.move_name(mon["move_ids"][start][0]), words)
                prev = getattr(self, "_summary_move_mode", None)
                if prev != mode and mode == 3 and prev != 4:
                    words = "Up and down to look at each move, A to move one, B to go back. " + words
                self._summary_move_mode = mode
                return words
            self._summary_move_mode = mode
            moves = [self.describe_move(mv, pp) for mv, pp in mon["move_ids"]]
            return "Moves. " + ". ".join(moves) + "." if moves else "Moves. None."
        if page == 2:
            return "Ribbons. %s has none yet." % name
        return None

    # ------------------------------------------------------------- battles

    def _field_mon(self, obj):
        """Address of the Pokemon record behind an on-field object, or 0."""
        if not obj:
            return 0
        ref = self.m.ptr(obj)
        if not ref:
            return 0
        addr = ref + 4
        return addr if FIGHT_FLOOR <= addr < FIGHT_FLOOR + 0xB000 else 0

    def battle_mons(self):
        """Pokemon out on the field: dicts from parse_pokemon plus side/addr."""
        mons = []
        seen = set()
        for i in range(8):
            obj = self.m.ptr(ON_FIELD + 4 * i)
            if not obj:
                continue
            ref = self.m.ptr(obj)
            if not ref:
                continue
            addr = ref + 4
            if addr in seen or not FIGHT_FLOOR <= addr < FIGHT_FLOOR + 0xB000:
                continue
            seen.add(addr)
            mon = parse_pokemon(self.m.read(addr, POKEMON_SIZE))
            if not mon:
                continue
            mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
            self.fill_moves(mon)
            mon["side"] = 0 if addr < FIGHT_FLOOR + 0x14 + FIGHT_SIDE_SIZE else 1
            mon["addr"] = addr
            mon["obj"] = obj
            mons.append(mon)
        # Each side in team order: the order the game asks you for moves
        # (its list of Pokemon on the field is not always in that order).
        mons.sort(key=lambda m: (m["side"], m["addr"]))
        for n, mon in enumerate(mons):
            mon["slot"] = n
        return mons

    def species_types(self, species):
        """The type names of a species, from the game's own table."""
        base = self.m.lptr(SPECIES_TABLE[1])
        if not base:
            return []
        t1, t2 = self.m.read(base + species * SPECIES_TABLE[2] + 0x30, 2)
        names = [TYPE_NAMES[t] for t in (t1, t2) if t < len(TYPE_NAMES)]
        return names[:1] if len(names) == 2 and names[0] == names[1] else names

    def heart_max(self, shadow_id):
        """The full heart gauge of a Shadow Pokemon (the game keeps it in
        hundreds in its table of Shadow Pokemon)."""
        if not 0 < shadow_id <= 0x60:
            return 0
        table = self.m.ptr(SHADOW_TABLE)
        if not table:
            return 0
        return self.m.u16(table + shadow_id * SHADOW_ROW + 8) * 100

    def fill_moves(self, mon):
        """Set mon["moves"] (and, for a Shadow Pokemon, mon["move_ids"]) to
        what the game shows: a Shadow Pokemon knows Shadow Rush, and its own
        moves show as ???? until its heart gauge opens far enough (below 4,
        2 and 1 bars of 5)."""
        if mon["shadow"]:
            full = self.heart_max(mon["shadow_id"])
            if full > 0:
                heart = max(0, mon["heart"])
                mon["heart_bars"] = math.floor(heart * 10.0 / full) / 2
                opened = sum(1 for part in (0.8, 0.4, 0.2) if heart < full * part)
                shown = [(SHADOW_RUSH, None)]
                for i, (move, pp) in enumerate(mon["move_ids"][:3]):
                    shown.append((move, pp) if i < opened else (HIDDEN_MOVE, None))
                mon["move_ids"] = shown
        mon["moves"] = [(self.move_name(mv), pp) for mv, pp in mon["move_ids"]]

    def describe_battler(self, mon):
        """What LB and the D-pad say about a Pokemon in battle."""
        who = "Your" if mon["side"] == 0 else "Foe"
        words = ["%s %s" % (who, describe_pokemon(mon))]
        types = self.species_types(mon["species_id"])
        if types:
            words.append(" and ".join(types) + " type")
        if mon["side"] == 0 and mon["item"] and mon["item"] != "(None)":
            words.append("Holding " + mon["item"])
        return ". ".join(words) + "."

    def list_menu_label(self, position):
        """The PC port's own list menu (the Move Deleter's choice, the moves a Pokemon can
        remember): the window keeps a pointer to its entries' message numbers at +0x64 and
        how many there are at +0x68."""
        win = None
        for w in self.windows():
            if w["menu"] == 231:
                win = w
        if not win:
            return None
        ptr = self.m.u32(win["addr"] + 0x64)
        count = self.m.u32(win["addr"] + 0x68)
        if not readable(ptr) or not 0 < count <= 64 or not 0 <= position <= count:
            return None
        try:
            msg = self.m.u32(ptr + position * 4)
        except Exception:
            return None
        text = self.message(msg) if msg else ""
        if not text:
            return None
        move = self._move_for_name(msg)
        if move:
            words = [text]
            info = self.move_info(move)
            if info:
                if info["type"] < len(TYPE_NAMES):
                    words.append(TYPE_NAMES[info["type"]] + " type")
                words.append("%d PP" % info["pp"])
                if info["power"] > 1:
                    words.append("power %d" % info["power"])
                if 0 < info["accuracy"] <= 100:
                    words.append("accuracy %d" % info["accuracy"])
            if position < count:
                words.append("%d of %d" % (position + 1, count))
            text = ", ".join(words)
        else:
            text = text[:1] + text[1:].lower() if text.isupper() else text
        return text

    def _move_for_name(self, msg):
        """The move whose name is message number msg, or 0."""
        names = getattr(self, "_move_names", None)
        if not names:
            names = {}
            count_ptr, base_ptr, size, name_off = MOVE_TABLE
            counter = self.m.lptr(count_ptr)
            base = self.m.lptr(base_ptr)
            if counter and base:
                n = min(self.m.u32(counter), 1000)
                raw = self.m.read(base, n * size)
                for i in range(1, n):
                    names.setdefault(struct.unpack(">I", raw[i*size+name_off:i*size+name_off+4])[0], i)
                self._move_names = names
        return names.get(msg, 0)

    def move_info(self, move):
        base = self.m.lptr(MOVE_TABLE[1])
        if not base:
            return None
        row = self.m.read(base + move * MOVE_ROW, MOVE_ROW)
        return {"pp": row[1], "type": row[2], "accuracy": row[4],
                "power": struct.unpack(">H", row[0x16:0x18])[0]}

    def describe_move(self, move, pp):
        if move == HIDDEN_MOVE:
            return "????, a hidden move. It comes back as the heart gauge opens"
        words = [self.move_name(move)]
        info = self.move_info(move)
        if info and pp is None:
            if move == SHADOW_RUSH:
                words.append("Shadow move")
            if info["power"] > 1:
                words.append("power %d" % info["power"])
            if 0 < info["accuracy"] <= 100:
                words.append("accuracy %d" % info["accuracy"])
            return ", ".join(words)
        if info:
            if info["type"] < len(TYPE_NAMES):
                words.append(TYPE_NAMES[info["type"]] + " type")
            words.append("%d of %d PP" % (pp, info["pp"]))
            if info["power"] > 1:
                words.append("power %d" % info["power"])
            elif info["power"] == 1:
                words.append("power varies")
            if 0 < info["accuracy"] <= 100:
                words.append("accuracy %d" % info["accuracy"])
        else:
            words.append("%d PP" % pp)
        return ", ".join(words)

    def choosing_mon(self):
        """Your Pokemon whose turn it is to pick an action (in a double
        battle, the first in team order that has not picked yet)."""
        mine = [m for m in self.battle_mons() if m["side"] == 0]
        for mon in mine:
            if mon["hp"] and self.m.u8(mon["obj"] + ACTION_CHOSEN) == 0:
                return mon
        return mine[0] if mine else None

    def own_on_field(self):
        return [m for m in self.battle_mons() if m["side"] == 0]

    def move_effect(self, move, target):
        """'super effective', 'not very effective', 'no effect' or None: how a damaging
        move hits a Pokemon in battle."""
        if move == HIDDEN_MOVE:
            return None
        if move == SHADOW_RUSH:
            # Shadow moves hit every Pokemon that isn't a Shadow Pokemon hard.
            return None if target.get("shadow") else "super effective"
        info = self.move_info(move)
        if not info or info["power"] < 1 or info["type"] >= len(TYPE_NAMES):
            return None                  # (power 1: it varies, like ELECTRO BALL; still a hit)
        hits = self.type_chart().get(TYPE_NAMES[info["type"]], {})
        mult = 1.0
        for t in self.species_types(target["species_id"]):
            mult *= hits.get(t, 1)
        return _effect_words(mult)

    def move_slot_label(self, position):
        mon = self.choosing_mon()
        if not mon:
            return None
        if 0 <= position < len(mon["move_ids"]):
            move, pp = mon["move_ids"][position]
            self.picked_move = move        # for the target box that comes next
            words = self.describe_move(move, pp)
            # How it hits each foe out there; foes it hits the same way are said together.
            effects = {}
            for foe in self.battle_mons():
                if foe["side"] != 1 or not foe["hp"]:
                    continue
                effect = self.move_effect(move, foe)
                if effect:
                    effects.setdefault(effect, []).append(foe["nickname"] or foe["species"])
            for effect, names in effects.items():
                words += ". %s on %s" % (effect.capitalize(), " and ".join(names))
            return words
        return None

    def target_slot_label(self, position):
        """Target cursor: 0 your other Pokemon, 1 and 2 the foes, 3 itself."""
        mons = self.battle_mons()
        me = self.choosing_mon()
        mine = [m for m in mons if m["side"] == 0]
        foes = [m for m in mons if m["side"] == 1]
        mon = None
        others = [m for m in mine if (me is None or m["addr"] != me["addr"]) and m["hp"]]
        if getattr(self, "target_mode", "move") == "item" or \
                (not others and position < len(foes) and len(foes) == 2):
            # Throwing a Poke Ball (or using another item on a foe), or a move with no partner
            # of yours standing beside you: just the foes, in order (the game leaves out the
            # partner's place, so the foes are the first two).
            if position < len(foes):
                mon = foes[position]
                position += 1            # for "one" and "two" below
        elif position == 0:
            others = [m for m in mine if me is None or m["addr"] != me["addr"]]
            mon = others[0] if others else None
        elif position in (1, 2) and position - 1 < len(foes):
            mon = foes[position - 1]
        elif position == 3:
            mon = me
        if not mon:
            return None
        who = "Foe" if mon["side"] == 1 else ("Itself," if mon is me else "Your")
        name = mon["nickname"] or mon["species"]
        if mon["side"] == 1 and len(foes) == 2:
            names = [f["nickname"] or f["species"] for f in foes]
            if names[0] == names[1]:
                # Two foes with the same name: say which of them.
                name += " " + ("one" if position == 1 else "two")
        if mon["hp"] == 0:
            return "%s %s, fainted" % (who, name)
        words = "%s %s, %d of %d HP" % (who, name, mon["hp"], mon["max_hp"])
        if getattr(self, "target_mode", "move") == "move" and getattr(self, "picked_move", None):
            effect = self.move_effect(self.picked_move, mon)
            if effect:
                words += ", " + effect
        if getattr(self, "target_mode", "move") == "item" and mon["side"] == 1:
            # When throwing a ball: which one is a Shadow Pokemon (the one to snag).
            words += ", Shadow Pokemon" if mon["shadow"] else ", not a Shadow Pokemon"
        return words

    def room(self):
        """The current room's number. The game's own room number is not
        always kept up to date (it can stay at 0xFFFF after a scene), so
        the room table row in use is asked first."""
        row = self.floor_row()
        if row:
            number = self.m.u32(row + 0x0C)
            if 0 < number < 0x400:
                return number
        return self.m.u16(ROOM_ID)

    # ------------------------------------------------------------ the world

    def _hero_model(self):
        idx = self.m.s32(HERO_INDEX)
        if idx not in (0, 1):
            return 0
        handle = self.m.u32(HERO_HANDLES + 4 * idx)
        base = self.m.ptr(RESOURCES)
        count = min(self.m.u32(RESOURCE_COUNT), 4000)
        if not base or not count:
            return 0
        cached = getattr(self, "_model_cache", None)
        if cached and cached[0] == (base, handle):
            entry = self.m.read(cached[1], 0x14)
            if struct.unpack(">III", entry[4:16])[1:] == (0, handle):
                return struct.unpack(">I", entry[4:8])[0]
        table = self.m.read(base, count * 0x14)
        for i in range(count):
            ptr, zero, h = struct.unpack(">III", table[i * 0x14 + 4:i * 0x14 + 16])
            if ptr and zero == 0 and h == handle and valid(ptr):
                self._model_cache = ((base, handle), base + i * 0x14)
                return ptr
        return 0

    def _hero_entry(self):
        """The player's entry in the people table (index 100), or None."""
        count = min(self.m.u32(PEOPLE_COUNT), 64)
        base = self.m.ptr(PEOPLE)
        if not base or not count:
            return None
        cached = getattr(self, "_hero_slot", None)
        order = ([cached] if cached is not None and cached < count else []) + list(range(count))
        for i in order:
            e = self.m.read(base + i * 0xDC, 0xDC)
            if e[0] and struct.unpack(">I", e[0x2C:0x30])[0] == 100:
                self._hero_slot = i
                return e
        return None

    def hero(self):
        """(x, y, z, facing radians) of the player, or None.

        The people table always knows where the player is; the player's
        model (when it can be found) gives the way they are facing as they
        turn, which the table only updates once they stop."""
        e = self._hero_entry()
        model = self._hero_model()
        if model:
            x, y, z, rx, ry, rz = struct.unpack(">ffffff", self.m.read(model + MODEL_POS, 24))
            if e is None:
                return x, y, z, ry
        else:
            ry = None
        if e is None:
            return None
        x, y, z = struct.unpack(">fff", e[0x9C:0xA8])
        if ry is None:
            ry = struct.unpack(">f", e[0x40:0x44])[0]
        return x, y, z, ry

    def camera(self):
        cam = self.m.ptr(CAMERA_PTR)
        if not cam:
            return None
        return struct.unpack(">fff", self.m.read(cam + 0x70, 12))

    def stick(self):
        return struct.unpack(">bb", self.m.read(PAD_STICK, 2))

    def floor_row(self):
        holder = self.m.ptr(FLOOR_CONTEXT)
        return self.m.ptr(holder) if holder else 0

    def floor_name(self):
        """The area's own name from the game, plus which building or floor
        this part of it is (the game gives every part of a town one name)."""
        row = self.floor_row()
        name = _full_area_name(string.capwords(self.message(self.m.u32(row + 0x24)))) if row else ""
        if not name:
            return ""
        detail = room_name(self.room()).split(", ", 1)
        if len(detail) == 2 and detail[1] not in ("outside", "") \
                and (profile.XD or self.room() not in NAME_ONLY_ROOMS):
            name += ", " + detail[1]
        return name

    def _floor_list(self, row, offset, size):
        holder = self.m.ptr(row + offset)
        lst = self.m.ptr(holder) if holder else 0
        if not lst:
            return []
        counter = self.m.ptr(lst)
        base = self.m.ptr(lst + 4)
        if not counter or not base:
            return []
        count = min(self.m.u32(counter), 64)
        return [self.m.read(base + i * size, size) for i in range(count)]

    def entrances(self):
        """Places you arrive at when you come into this room: its doors."""
        row = self.floor_row()
        if not row:
            return []
        out = []
        for raw in self._floor_list(row, 0x18, 0x10):
            angle = struct.unpack(">H", raw[0:2])[0]
            x, y, z = struct.unpack(">fff", raw[4:16])
            out.append((x, y, z, angle))
        return out

    def exits(self):
        """Areas that take you out of this room, as their centres."""
        row = self.floor_row()
        if not row:
            return []
        out = []
        for raw in self._floor_list(row, 0x1C, 0x18):
            x, y, z = struct.unpack(">fff", raw[0:12])
            out.append((x, y, z))
        return out

    def talk_spots(self, person):
        """Where to stand to talk to someone only reached across a desk: [(x, z)] or None."""
        code = ROOMS.get(self.room(), "")
        for (px, pz), stand in TALK_SPOTS.get(code, ()):
            if math.hypot(person[0] - px, person[2] - pz) < 5:
                return [stand]
        return None

    def people(self):
        """Everyone standing in the room except you: [(x, y, z, description, index)].
        The game does not name most people, so the description is what they
        look like (for example "old woman"), or None if not known."""
        count = min(self.m.u32(PEOPLE_COUNT), 64)
        base = self.m.ptr(PEOPLE)
        if not base or not count:
            return []
        data = self.m.read(base, count * 0xDC)
        hero = self.hero()
        room = self.room()
        out = []
        for i in range(count):
            e = data[i * 0xDC:(i + 1) * 0xDC]
            if e[0] == 0 or e[0x21] == 0:    # not in use, or not shown
                continue
            index = struct.unpack(">I", e[0x2C:0x30])[0]
            if index >= 100:          # the player and their partner
                continue
            x, y, z = struct.unpack(">fff", e[0x9C:0xA8])
            if hero and abs(x - hero[0]) < 1 and abs(z - hero[2]) < 1:
                continue
            if x == 0 and y == 0 and z == 0 and room in MACHINE_ROOMS:
                continue              # a moving machine (the Under's UFO), not a person
                                      # (Realgam Tower's admins stand at the middle, 0 0 0)
            model = struct.unpack(">H", e[0x30:0x32])[0]
            out.append([x, y, z, None, index, model])
        # A learned name goes to everyone with that look, unless several here look the same:
        # then only to the one it was learned from (by slot), the rest are described.
        looks = [p[5] for p in out]
        for p in out:
            index, model = p[4], p[5]
            name = None
            slot = LEARNED.get("%d:m%d#" % (room, model))
            if looks.count(model) < 2 or slot == str(index):
                name = learned_name(room, index, model)
            p[3] = name or LOOKS.get(model) or MODELS.get(model)
        return [tuple(p) for p in out]

    def people_models(self):
        """Everyone in the room with their model number: [(model, x, y, z)], for pictures."""
        count = min(self.m.u32(PEOPLE_COUNT), 64)
        base = self.m.ptr(PEOPLE)
        if not base or not count:
            return []
        data = self.m.read(base, count * 0xDC)
        out = []
        for i in range(count):
            e = data[i * 0xDC:(i + 1) * 0xDC]
            if e[0] == 0 or e[0x21] == 0:
                continue
            if struct.unpack(">I", e[0x2C:0x30])[0] >= 100:
                continue
            x, y, z = struct.unpack(">fff", e[0x9C:0xA8])
            out.append((struct.unpack(">H", e[0x30:0x32])[0], x, y, z))
        return out

    # ------------------------------------------------------ typing a name

    def name_entry(self):
        """(highlighted character, lower case?, name so far) on the
        name-typing screen, or None when it is not showing."""
        if self.active_window_id() != NAME_ENTRY_MENU:
            return None
        row = self.m.u32(NAME_ROW)
        col = self.m.u32(NAME_COLUMN)
        lower = self.m.u32(NAME_LOWER) == 1
        length = min(self.m.u32(NAME_LENGTH), 16)
        codes = struct.unpack(">%dH" % length, self.m.read(NAME_BUFFER, length * 2)) if length else ()
        name = "".join(chr(c) for c in codes if c)
        ch = None
        if col == 15:
            # The buttons down the right-hand side.
            ch = ["capital letters button" if lower else "small letters button",
                  "back button", "done button", "done button"][min(row, 3)]
        elif 0 <= row < len(NAME_GRID) and 0 <= col < len(NAME_GRID[row]):
            ch = NAME_GRID[row][col]
            if lower:
                ch = ch.lower()
        return ch, lower, name, (row, col)

    # ------------------------------------------------ things in the room

    def _common_table(self, spec):
        count_ptr, data_ptr, size = spec
        counter = self.m.lptr(count_ptr)
        base = self.m.ptr(data_ptr)
        if not counter or not base:
            return []
        count = min(self.m.u32(counter), 4000)
        raw = self.m.read(base, count * size)
        return [raw[i * size:(i + 1) * size] for i in range(count)]

    def room_row(self, room_id):
        rows = getattr(self, "_room_rows", None)
        if rows is None:
            rows = {}
            counter = self.m.ptr(ROOM_TABLE[0])
            base = self.m.ptr(ROOM_TABLE[1])
            if counter and base:
                for i in range(min(self.m.u32(counter), 400)):
                    rows.setdefault(self.m.u32(base + i * 0x4C + 0x0C), base + i * 0x4C)
                self._room_rows = rows
        return rows.get(room_id, 0)

    def place_name(self, room_id):
        """A room's name as the game gives it, plus which building or floor."""
        row = self.room_row(room_id)
        name = _full_area_name(string.capwords(self.message(self.m.u32(row + 0x24)))) if row else ""
        detail = room_name(room_id).split(", ", 1)
        if not name:
            return room_name(room_id)
        if len(detail) == 2 and detail[1] not in ("outside", "") \
                and (profile.XD or room_id not in NAME_ONLY_ROOMS):
            name += ", " + detail[1]
        return name

    def _collision_file(self):
        base = self.m.ptr(RESOURCES)
        count = min(self.m.u32(RESOURCE_COUNT), 4000)
        if not base or not count:
            return 0
        table = self.m.read(base, count * 0x14)
        found = 0
        for i in range(count):
            entry = table[i * 0x14:(i + 1) * 0x14]
            ptr = struct.unpack(">I", entry[4:8])[0]
            if entry[0x0E] == COLLISION_FILE and valid(ptr):
                found = ptr
        return found

    def regions(self):
        """The room's special areas from its collision file:
        {("walk" or "look", region number): [(vertices, normal), ...]}.
        "walk" areas do something when you walk into them (doors);
        "look" areas are things you can press A at."""
        ccd = self._collision_file()
        key = (self.room(), ccd)
        cached = getattr(self, "_regions", None)
        if cached and cached[0] == key:
            return cached[1]
        out = {}
        if ccd:
            sections = self.m.ptr(ccd)
            count = min(self.m.u32(ccd + 4), 256)
            for s in range(count if sections else 0):
                raw = self.m.read(sections + s * 0x40, 0x40)
                walk_ptr, look_ptr = struct.unpack(">II", raw[0x2C:0x34])
                for ptr, kind in ((walk_ptr, "walk"), (look_ptr, "look")):
                    if not valid(ptr):
                        continue
                    tris = self.m.ptr(ptr)
                    n = min(self.m.u32(ptr + 4), 2000)
                    if not tris or not n:
                        continue
                    data = self.m.read(tris, n * 0x34)
                    for t in range(n):
                        tri = data[t * 0x34:(t + 1) * 0x34]
                        verts = struct.unpack(">9f", tri[:36])
                        normal = struct.unpack(">3f", tri[36:48])
                        a, b = struct.unpack(">HH", tri[48:52])
                        region = b if kind == "walk" else a
                        out.setdefault((kind, region), []).append((verts, normal))
        self._regions = (key, out)
        return out

    def _section_flags(self, ccd, count):
        """Each collision section's 'switched off' flag (a door the story or you opened
        stops being a wall): [bool], or all False if the table isn't found."""
        try:
            if COLSYS_HEAD and self.m.u32(COLSYS_HEAD) == ccd:
                raw = self.m.read(COLSYS_HEAD + 4, count * 0x28)
                return tuple(bool(struct.unpack(">H", raw[i * 0x28 + 0x24:i * 0x28 + 0x26])[0] & 1)
                             for i in range(count))
        except Exception:
            pass
        return (False,) * count

    def script_door_label(self, region, points):
        """XD: a door opened by the area's own script as you walk in, or None."""
        return None

    def hud_words(self, window):
        return None

    # XD: what using a thing from the bag on a Pokemon did (the port draws that box itself).
    RESULT_TEMPLATES = ()

    def use_snapshot(self, position):
        return None

    def use_result(self, snap):
        return None

    def door_check_of_listed_door(self, region, points):
        """XD: a door's "check" spot whose doorway is listed already (as "door to lab")."""
        return False

    def _on_a_doorway(self, x, y, z, points):
        """A spot to check sitting right on a doorway that takes you somewhere (the Cipher
        Key Lair roof's door to the office): it is the door, listed already."""
        for (kind, region), tris in self.regions().items():
            if kind != "walk" or (points.get((1, region)) or (None,))[0] not in DOOR_FNS:
                continue
            xs = [v for verts, _ in tris for v in verts[0::3]]
            ys = [v for verts, _ in tris for v in verts[1::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            if math.hypot(sum(xs) / len(xs) - x, sum(zs) / len(zs) - z) < 4 and \
                    abs(sum(ys) / len(ys) - y) < 6:
                return True
        return False

    def nav(self):
        """(NavGrid of the room's walls, [door and exit trigger lines])."""
        ccd = self._collision_file()
        count = min(self.m.u32(ccd + 4), 256) if ccd else 0
        off = self._section_flags(ccd, count) if ccd else ()
        key = (self.room(), ccd, off)
        cached = getattr(self, "_nav", None)
        if cached and cached[0] == key:
            return cached[1]
        walls, triggers, floors = [], [], []
        trigger_tris = []
        span_of = {}                        # id(wall line) -> (lowest, highest) of the wall
        auto = self._auto_door_boxes()
        if ccd:
            sections = self.m.ptr(ccd)
            for s in range(count if sections else 0):
                if off[s]:
                    continue                # switched off: an opened door, say
                raw = self.m.read(sections + s * 0x40, 0x40)
                floor_ptr, wall_ptr, walk_ptr, look_ptr = struct.unpack(">IIII", raw[0x24:0x34])
                if auto and valid(wall_ptr) and not valid(walk_ptr) and not valid(look_ptr) \
                        and not valid(floor_ptr) and self._is_auto_door(wall_ptr, auto):
                    continue                # an automatic door: it slides open as you come
                for ptr, into in ((floor_ptr, floors), (wall_ptr, walls), (walk_ptr, triggers)):
                    is_walls = into is walls
                    if not valid(ptr):
                        continue
                    tris = self.m.ptr(ptr)
                    n = min(self.m.u32(ptr + 4), 4000)
                    if not tris or not n:
                        continue
                    data = self.m.read(tris, n * 0x34)
                    for t in range(n):
                        v = struct.unpack(">12f", data[t * 0x34:t * 0x34 + 48])
                        if into is floors:
                            if v[10] > 0.5:         # flat enough to walk on
                                floors.append(v[:9])
                            continue
                        if is_walls:
                            if abs(v[10]) > 0.3:
                                continue    # not upright: a slope or a ceiling
                            seg = gnav.wall_segment(v[:9])
                            span_of[id(seg)] = (min(v[1], v[4], v[7]), max(v[1], v[4], v[7]))
                            walls.append(seg)
                        else:
                            region = struct.unpack(">H", data[t * 0x34 + 50:t * 0x34 + 52])[0]
                            triggers.append((region, gnav.wall_segment(v[:9])))
                            trigger_tris.append((region, v[:9]))
        walls = drop_trigger_walls(walls, triggers, self._door_regions_safe())
        try:
            keep_out = self.keep_out_regions() if hasattr(self, "keep_out_regions") else ()
        except Exception:
            log.exception("keep-out areas")
            keep_out = ()
        for region, v in trigger_tris:
            if region in keep_out:
                # (an area that only turns you back, like the lava's edge: walled in)
                pts = [(v[0], v[2]), (v[3], v[5]), (v[6], v[8])]
                for i in range(3):
                    a, b = pts[i], pts[(i + 1) % 3]
                    seg = a + b
                    span_of[id(seg)] = (-10000.0, 10000.0)
                    walls.append(seg)
        spans = [span_of.get(id(w)) for w in walls]
        if any(sp is None for sp in spans):
            spans = None
        result = (gnav.NavGrid(walls, spans=spans), triggers) if walls else (None, triggers)
        self._nav = (key, result)
        self._floors = floors
        self._levels = None
        return result

    def lab_code_lock(self):
        """The Shadow Pokémon Lab's code lock (pick three Pokémon from the DNA samples), while it
        is on screen: (row, column, number picked), or None."""
        if profile.XD or self.room() != LAB_LOCK_ROOM:
            return None
        head = self.m.read(LAB_LOCK_CURSOR - 0x4C, 0x10)
        if head[0x0B] != 0x25 or head[0x0F] != 0x1D:
            return None
        x, y = struct.unpack(">ff", self.m.read(LAB_LOCK_CURSOR, 8))
        col = max(0, min(2, int(round(x / 0.9)) + 1))
        row = max(0, min(2, 1 - int(round(y))))
        return row, col, self.m.u8(LAB_LOCK_COUNT)

    def _auto_door_boxes(self):
        """[(min x, max x, min z, max z)] of the doors here that open by themselves when you
        walk up to them (the Lab's glass tube doors): a walk-near trigger with the shared
        script's door-opening function."""
        try:
            pts = self.interaction_points()
            regs = self.regions()
        except Exception:
            return []
        out = []
        for (kind, region), tris in regs.items():
            p = pts.get((2, region))
            if kind != "walk" or not p or p[0] != AUTO_DOOR_FN or (1, region) in pts:
                continue
            xs = [v for verts, _ in tris for v in verts[0::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            out.append((min(xs), max(xs), min(zs), max(zs)))
        return out

    def _is_auto_door(self, wall_ptr, boxes):
        """Whether a block of walls is exactly where an automatic door's trigger is."""
        tris = self.m.ptr(wall_ptr)
        n = min(self.m.u32(wall_ptr + 4), 64)
        if not tris or not n:
            return False
        data = self.m.read(tris, n * 0x34)
        xs, zs = [], []
        for t in range(n):
            v = struct.unpack(">9f", data[t * 0x34:t * 0x34 + 36])
            xs += v[0::3]
            zs += v[2::3]
        box = (min(xs), max(xs), min(zs), max(zs))
        return any(all(abs(a - b) < 2.0 for a, b in zip(box, d)) for d in boxes)

    def levels(self):
        """Which floors of this room join up (see levels.py), or None."""
        grid, _ = self.nav()
        if grid is None or not getattr(self, "_floors", None):
            return None
        if self._levels is None or self._levels[0] is not grid:
            try:
                self._levels = (grid, Levels(self._floors, grid.x0, grid.z0, grid.w, grid.h))
            except Exception:
                log.exception("levels")
                self._levels = (grid, None)
        return self._levels[1]

    def walk_map(self, start, start_y=None, clearance=3.0):
        """(grid, squares) where squares[r * grid.w + c] is 1 for every square that can be
        walked to from start (x, z), keeping off doorways and to the floors you are on."""
        grid, triggers = self.nav()
        if grid is None:
            return None
        v = grid.variant(clearance)
        try:
            doors = self.door_regions() | LOCKED.get(self.room(), set())
            avoid = [seg for region, seg in triggers if region in doors]
        except Exception:
            avoid = []
        mask = None
        lv = self.levels()
        if lv is not None and start_y is not None:
            level = lv.level_at(start[0], start_y, start[1])
            if level is not None:
                mask = lv.mask(level)
        storeys = lv is not None and getattr(lv, "multi_storey", True)
        squares = v.reach(start, avoid=avoid, mask=None if storeys else mask,
                          floors=lv if storeys else None, start_y=start_y)
        return v, squares, v.reach_heights

    @staticmethod
    def can_walk(walk, point, y=None):
        """True if point (x, z) can be walked to; with y (the height of a thing there),
        only on a floor at most 30 below it (not the street under a terrace)."""
        v, squares = walk[0], walk[1]
        c, r = v.cell(point[0], point[1])
        if not (0 <= c < v.w and 0 <= r < v.h and squares[r * v.w + c]):
            return False
        heights = walk[2] if len(walk) > 2 else None
        if y is None or not heights:
            return True
        here = heights.get(r * v.w + c)
        return not here or any(fy <= y + 3 and y - fy <= 30 for fy in here)

    def stand_spots(self, pos, reach=15.0, most=4, start=None, start_y=None, walk=None):
        """Places to stand to reach a thing (to pick it up, check it or talk to it): open
        floor at about the thing's own height, nearest it first. A thing on a desk behind a
        low wall can then be reached from the room in front, not from a stairwell below.
        With `start` (x, z), or a walk_map, only places that can be walked to count."""
        grid, _ = self.nav()
        lv = self.levels()
        if grid is None or lv is None:
            return None
        floor = lv.floor_under(pos[0], pos[1], pos[2])
        if floor is None:
            return None
        height = floor[0]
        if walk is None and start is not None:
            walk = self.walk_map(start, start_y)
        v = walk[0] if walk else grid.variant(3.0)
        walkable = walk[1] if walk else None
        cell = gnav.CELL
        c0, r0 = v.cell(pos[0], pos[2])
        span = int(reach // cell) + 1
        found = []
        for dr in range(-span, span + 1):
            for dc in range(-span, span + 1):
                c, r = c0 + dc, r0 + dr
                if not v.free(c, r, v.blocked):
                    continue
                if walkable is not None and not walkable[r * v.w + c]:
                    continue
                reached = walk[2].get(r * v.w + c) if walk and len(walk) > 2 and walk[2] else None
                if reached and not any(abs(fy - height) < 6 for fy in reached):
                    continue        # reached here only on another floor (over or under it)
                cx, cz = v.x0 + (c + 0.5) * cell, v.z0 + (r + 0.5) * cell
                dist = math.hypot(cx - pos[0], cz - pos[2])
                if dist > reach:
                    continue
                if not any(abs(fy - height) < 6 for fy, _ in lv.nodes.get(r * v.w + c, ())):
                    continue
                found.append((dist, cx, cz))
        found.sort()
        spots = []
        for dist, cx, cz in found:
            if all(math.hypot(cx - sx, cz - sz) > 4 for sx, sz in spots):
                spots.append((cx, cz))
            if len(spots) >= most:
                break
        return spots

    def other_level(self, hero, pos):
        """'higher' or 'lower' when pos is on floor you can't walk to from where you
        stand in this area (up on a roof, down below a drop), else None."""
        lv = self.levels()
        if lv is None or not hero:
            return None
        mine = lv.level_at(hero[0], hero[1], hero[2])
        theirs = lv.level_under(pos[0], pos[1], pos[2])
        if mine is None or theirs is None or mine == theirs:
            return None
        floor = lv.floor_under(pos[0], pos[1], pos[2])
        if floor and abs(floor[0] - hero[1]) < 10:
            return "separate"            # as high as you, but not joined to where you are
        return "higher" if pos[1] > hero[1] else "lower"

    def _floor_near(self, x, z, y, fallback):
        """The floor's height at x, z nearest to y (where you stand in front of a doorway,
        not its middle; the bottom of a stair that leads up to it, say)."""
        try:
            lv = self.levels()
        except Exception:
            lv = None
        if lv is None:
            return fallback
        c, r = int((x - lv.x0) // levels.CELL), int((z - lv.z0) // levels.CELL)
        here = lv.nodes.get(r * lv.w + c) if 0 <= c < lv.w and 0 <= r < lv.h else None
        if not here:
            return fallback
        return min((fy for fy, _ in here), key=lambda fy: abs(fy - y)) + 1.0

    def _place_same_doors(self, here, out, grid):
        """XD: things with the same name (the Cipher Lab's floors joined in several places, its
        items lying about) get where they are in the area (north-west...), rather than only a
        number; a door to another floor of the same building says if it goes up or down."""
        reach = ", out of reach from here"
        doors = [i for i, t in enumerate(out) if t[0] in ("door", "object", "treasure")]
        base = {i: out[i][1][:-len(reach)] if out[i][1].endswith(reach) else out[i][1] for i in doors}
        counts = {}
        for i in doors:
            counts[base[i]] = counts.get(base[i], 0) + 1
        same = [i for i in doors if counts[base[i]] > 1]
        here_floor = _floor_level(ROOMS.get(here))
        if not doors or (not same and not here_floor):
            return
        if grid is not None:
            x0, z0 = grid.x0 + 40, grid.z0 + 40
            x1, z1 = grid.x0 + grid.w * gnav.CELL - 40, grid.z0 + grid.h * gnav.CELL - 40
        else:
            xs = [out[i][2][0] for i in doors]
            zs = [out[i][2][2] for i in doors]
            x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
        dests = {}
        for (k, r), (fn, d) in self.interaction_points(here).items():
            if k == 1 and isinstance(d, int) and d not in dests.values():
                dests[self.place_name(d)] = d
        for i in doors:
            kind, label, pos, spots = out[i]
            text = base[i]
            if kind == "door" and text.startswith("door to ") and here_floor:
                # Up or down: by the floor in the name of the area it goes to.
                name = text[len("door to "):]
                dest = next((d for n, d in dests.items() if n.endswith(name)), None)
                there = _floor_level(ROOMS.get(dest)) if dest is not None else None
                if there and there[0] == here_floor[0] and there[1] != here_floor[1]:
                    text = "way %s to %s" % ("up" if there[1] > here_floor[1] else "down", name)
            if i in same:
                fx = (pos[0] - x0) / max(x1 - x0, 1)
                fz = (pos[2] - z0) / max(z1 - z0, 1)
                col = 0 if fx < 1 / 3 else (2 if fx > 2 / 3 else 1)
                row = 0 if fz < 1 / 3 else (2 if fz > 2 / 3 else 1)
                text += ", " + _COMPASS[row][col]
            if text != base[i]:
                out[i] = (kind, text + (reach if label.endswith(reach) else ""), pos, spots)
        # Still the same name (both in the middle, say): tell them apart by which is further
        # west or north.
        names = {}
        for i in same:
            t = out[i][1][:-len(reach)] if out[i][1].endswith(reach) else out[i][1]
            names.setdefault(t, []).append(i)
        for t, group in names.items():
            if len(group) < 2:
                continue
            xs = [out[i][2][0] for i in group]
            zs = [out[i][2][2] for i in group]
            by_x = max(xs) - min(xs) >= max(zs) - min(zs)
            group.sort(key=lambda i: out[i][2][0] if by_x else out[i][2][2])
            words = (("west", "east") if by_x else ("north", "south")) if len(group) == 2 else None
            head = t.rsplit(", ", 1)[0] if ", " in t else t
            for n, i in enumerate(group):
                kind, label, pos, spots = out[i]
                word = words[n] if words else "%d" % (n + 1)
                out[i] = (kind, "%s, %s" % (head, word) + (reach if label.endswith(reach) else ""),
                          pos, spots)

    def _name_passages(self, here, out, passages):
        doors = [t for i, t in enumerate(out) if t[0] == "door" and i not in {j for j, _ in passages}]
        for i, entrance in passages:
            t = out[i]
            out[i] = (t[0], _passage_label(here, t[2], entrance, doors)) + t[2:]

    def _machine_place(self):
        """Where the moving machine is (the Under's UFO: a 'person' kept at 0, 0, 0 whose
        model is moved), as (x, y, z), or None."""
        count = min(self.m.u32(PEOPLE_COUNT), 64)
        base = self.m.ptr(PEOPLE)
        if not base or not count:
            return None
        data = self.m.read(base, count * 0xDC)
        for i in range(count):
            e = data[i * 0xDC:(i + 1) * 0xDC]
            if e[0] == 0 or struct.unpack(">fff", e[0x9C:0xA8]) != (0.0, 0.0, 0.0):
                continue
            model = struct.unpack(">I", e[8:12])[0]
            if 0x80000000 <= model < 0x81800000:
                x, y, z = struct.unpack(">fff", self.m.read(model + 0x3C, 12))
                if abs(x) + abs(z) > 0.01:
                    return x, y, z
        return None

    def _watch_ride(self, room, hero):
        """'arrived' once a ride (the Under's UFO, with you on it) has moved and stopped."""
        now = time.monotonic()
        if now < getattr(self, "_ride_check", 0):
            return None
        self._ride_check = now + 0.25
        place = self._machine_place()
        ride = getattr(self, "_ride", None)
        if place is None or not hero:
            self._ride = None
            return None
        if ride is None or ride["room"] != room:
            self._ride = {"room": room, "from": place, "pos": place, "still": now}
            return None
        if math.hypot(place[0] - ride["pos"][0], place[2] - ride["pos"][2]) > 0.3:
            ride["pos"], ride["still"] = place, now
            return None
        moved = math.hypot(place[0] - ride["from"][0], place[2] - ride["from"][2])
        if now - ride["still"] > 1.0:
            self._ride = {"room": room, "from": place, "pos": place, "still": now}
            if moved > 40 and math.hypot(hero[0] - place[0], hero[2] - place[2]) < 30:
                return "arrived"
        return None

    def passage_entrances(self, here, pos):
        """[(region, entrance)] of the passages whose trigger is at pos."""
        regs = self.regions()
        out = []
        for (kind, region), (fn, entrance) in self.interaction_points(here).items():
            tris = regs.get(("walk", region)) if fn == PASSAGE_FN else None
            if tris and any(math.hypot(sum(v[0::3]) / 3 - pos[0], sum(v[2::3]) / 3 - pos[2]) < 40
                            for v, _ in tris):
                out.append((region, entrance))
        return out

    def passage_landing(self, here, entrance):
        return PASSAGES.get(here, {}).get(entrance)

    def note_hero(self):
        """Learn where a passage puts you: the hero jumps across the area just after being
        at one."""
        hero = self.hero()
        room = self.room()
        last = getattr(self, "_hero_last", None)
        if hero and (abs(hero[0]) + abs(hero[2])) > 0.01:
            self._hero_last = (room, hero)
        event = self._watch_ride(room, hero)
        if event:
            return event
        if not last or not hero or last[0] != room or (abs(hero[0]) + abs(hero[2])) < 0.01:
            return
        if math.hypot(hero[0] - last[1][0], hero[2] - last[1][2]) < 45:
            return
        best = None
        regs = self.regions()
        for (kind, region), (fn, entrance) in self.interaction_points(room).items():
            tris = regs.get(("walk", region)) if fn == PASSAGE_FN else None
            if not tris:
                continue
            for verts, _ in tris:
                d = math.hypot(sum(verts[0::3]) / 3 - last[1][0], sum(verts[2::3]) / 3 - last[1][2])
                if best is None or d < best[0]:
                    best = (d, entrance)
        if best and best[0] < 40:
            PASSAGES.setdefault(room, {})[best[1]] = [round(hero[0], 1), round(hero[1], 1), round(hero[2], 1)]
            log.info("learned passage to entrance %d of area %d: %s", best[1], room, hero[:3])
            try:
                with open(PASSAGES_FILE, "w", encoding="utf-8") as fh:
                    json.dump({str(k): {str(e): p for e, p in v.items()} for k, v in PASSAGES.items()}, fh)
            except OSError:
                pass

    def height_note(self, hero, pos):
        """'up above' or 'down below' for a thing you can walk to that is on a floor well
        above or below yours (a door at the foot of a terrace you stand on), else None."""
        lv = self.levels()
        if lv is None or not hero:
            return None
        mine = lv.floor_under(hero[0], hero[1] + 1, hero[2])
        theirs = lv.floor_under(pos[0], pos[1], pos[2])
        if not mine or not theirs:
            return None
        if theirs[0] > mine[0] + 25:
            return "up above"
        if theirs[0] < mine[0] - 25:
            return "down below"
        return None

    def _door_regions_safe(self):
        try:
            return self.door_regions() | LOCKED.get(self.room(), set())
        except Exception:
            return None

    def object_name(self, room, region, point):
        """What a thing you can check is, or None."""
        fn, param = point
        name = OBJECT_BY_PLACE.get("%d:%d" % (room, region)) or OBJECT_BY_MESSAGE.get(param)
        if name:
            return name
        if fn == 13 and param == room:
            return "PC"                      # the PC's script is told which area it's in
        if fn == 19 and not param:
            return "TV"
        if param > 1000:
            # Anything else that shows a message: name it from what it says.
            try:
                text = self.message(param)
            except Exception:
                text = ""
            if text:
                return thing_name_from_text(text)
        return None

    def _inner_door_things(self, here, points):
        """The doors inside this room, as list entries on your side of each: walking to one
        goes through it (unless it's known to be locked: then up to it)."""
        regs = self.regions()
        hero = self.hero()
        groups = sorted(self.inner_doors().items(), key=lambda kv: min(kv[1]))
        names = []
        for key, group in groups:
            name = None
            if not isinstance(key, tuple) and (3, key) in points:
                name = self.object_name(here, key, points[(3, key)])
            if name and "door" not in name:
                name += " door"
            names.append(name or "door")
        out = []
        for i, (key, group) in enumerate(groups):
            label = names[i]
            if names.count(label) > 1:
                label += " %d" % (names[:i].count(label) + 1)
            locked = bool(group & LOCKED.get(here, set()))
            if locked:
                label += ", locked"
            best = None
            for region in sorted(group):
                tris = regs.get(("walk", region), [])
                if not tris:
                    continue
                xs = [v for verts, _ in tris for v in verts[0::3]]
                ys = [v for verts, _ in tris for v in verts[1::3]]
                zs = [v for verts, _ in tris for v in verts[2::3]]
                cx, cy, cz = sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs)
                nx = sum(n[0] for _, n in tris)
                nz = sum(n[2] for _, n in tris)
                length = math.hypot(nx, nz) or 1.0
                nx, nz = nx / length, nz / length
                side = ((hero[0] - cx) * nx + (hero[2] - cz) * nz) if hero else 1.0
                if best is None or side > best[0]:
                    best = (side, cx, cy, cz, nx, nz)
            if best is None:
                continue
            _, cx, cy, cz, nx, nz = best
            angle = math.degrees(math.atan2(nx, nz)) % 360
            out.append(("door", label, (cx + nx * 22, cy, cz + nz * 22, angle,
                                        0 if locked else 1), None))
        return out

    def mark_locked(self, x, z):
        """The game said a door is locked with you at (x, z): remember the door (the nearest
        walk-in trigger) so the way round avoids it and the list says it's locked."""
        here = self.room()
        _, triggers = self.nav()
        near = [(_seg_distance(x, z, seg), region) for region, seg in triggers]
        near = [n for n in near if n[0] < 14]
        if not near:
            return None
        region = min(near)[1]
        group = {region}
        for regions in self.inner_doors().values():
            if region in regions:
                group = set(regions)
        if group <= LOCKED.get(here, set()):
            return region
        LOCKED.setdefault(here, set()).update(group)
        self._nav = None
        try:
            with open(LOCKED_FILE, "w", encoding="utf-8") as fh:
                json.dump({str(k): sorted(v) for k, v in LOCKED.items()}, fh)
        except OSError:
            pass
        return region

    def route(self, start, goal, target=None, people=(), blocks=(), own=None, partial=True,
              start_y=None, goal_y=None):
        """Waypoints [(x, z)] from start to goal that keep clear of walls,
        people, `blocks` (x, z, radius: things you bumped into that the walls don't show)
        and every door or exit trigger, except the one at `own` (the point of the doorway
        being gone to). Narrow corridors are tried closer to the walls if need be.
        None if no way is known."""
        grid, triggers = self.nav()
        if grid is None:
            return None
        # Only doorways are kept clear of: other trigger areas (where a scene starts, say)
        # are walked through as normal.
        try:
            doors = self.door_regions() | LOCKED.get(self.room(), set())
            triggers = [(region, seg) for region, seg in triggers if region in doors]
        except Exception:
            pass
        mine = set()
        if own is not None:
            ox, oz = own
            near = [(math.hypot((seg[0] + seg[2]) / 2 - ox, (seg[1] + seg[3]) / 2 - oz), region)
                    for region, seg in triggers]
            near = [n for n in near if n[0] < 12]
            if near:
                mine = {min(near)[1]}
        avoid = [seg for region, seg in triggers if region not in mine]
        # Keep to the floors you can walk to from where you are.
        mask = None
        lv = None
        if start_y is not None:
            lv = self.levels()
            level = lv.level_at(start[0], start_y, start[1]) if lv else None
            if level is not None:
                mask = lv.mask(level)
        # and over the floors themselves: never off a terrace or under one (see nav._search3)
        floors = dict(floors=lv, start_y=start_y, goal_y=goal_y) \
            if lv is not None and getattr(lv, "multi_storey", True) else {}
        if floors:
            mask = None        # the floors themselves keep the way to where it can go
        # The whole way if there is one: keeping well off the walls, then closer to them in
        # narrow places, then squeezing past people. Failing that, as near as can be got.
        def length(way):
            pts = [start] + list(way)
            return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))

        # (narrow passages, like the way up to Phenac's north-east terrace, need about 3)
        # (and the narrowest, 2: ramps between rails, like the steps off Miror B.'s stage)
        tries = [(grid.clearance, True), (4.2, True), (3.0, True), (3.0, False), (2.0, False)]
        found = None
        loose = None
        for clearance, with_people in tries:
            extra = list(blocks)
            if with_people:
                extra += [(x, z, 3.0 + clearance) for x, z in people]
            route = grid.variant(clearance).route(start, goal, extra=extra, avoid=avoid,
                                                  partial=False, mask=mask, **floors)
            if route is None:
                continue
            if clearance > 3.0 and (not route or math.hypot(route[-1][0] - goal[0], route[-1][1] - goal[1]) > 3):
                # stops short of the place (too narrow there for this much room): try closer
                loose = loose or route
                continue
            if found is None:
                found = route
                if clearance == grid.clearance:
                    continue       # see if a tighter way is much shorter
                return route
            # A roomy way that is far longer than a slightly tighter one isn't worth it.
            if length(route) < 0.6 * length(found) and length(found) - length(route) > 30:
                return route
            return found
        found = found or loose
        if found is not None or not partial:
            return found
        extra = [(x, z, 8.0) for x, z in people] + list(blocks)
        return grid.variant(4.2).route(start, goal, extra=extra, avoid=avoid, mask=mask, **floors)

    def door_regions(self):
        """Trigger areas of this room that take you somewhere else when walked into."""
        inner = self.inner_door_regions()
        return {region for (kind, region), (fn, _) in self.interaction_points().items()
                if kind == 1 and fn in DOOR_FNS and region not in inner}

    def inner_doors(self):
        """Doors inside this room that open when walked into, such as the police station's
        jail cells: {key: set of walk-in regions}. They are walk-in triggers on an upright
        face that either open "somewhere special" with no area given, or sit on the face of
        something you can press A at (where a key is used). The key is that look region, or
        ("walk", region) when there is none."""
        here = self.room()
        try:
            regs = self.regions()
        except Exception:
            return {}
        cache = getattr(self, "_inner", None)
        if cache and cache[0] == here and cache[1] is regs:
            return cache[2]
        out = {}
        try:
            pts = self.interaction_points(here)
        except Exception:
            return {}

        def centre(tris):
            xs = [v for verts, _ in tris for v in verts[0::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            return sum(xs) / len(xs), sum(zs) / len(zs)

        looks = {r: centre(t) for (k, r), t in regs.items() if k == "look" and (3, r) in pts}
        for (k, r), tris in sorted(regs.items()):
            if k != "walk" or (1, r) not in pts or not tris:
                continue
            fn, param = pts[(1, r)]
            nowhere = fn == 31 and param == 0
            if fn == 4 or (fn in DOOR_FNS and not nowhere):
                continue                          # takes you to another area
            if any(abs(n[1]) > 0.3 for _, n in tris):
                continue                          # not on an upright face
            c = centre(tris)
            home = None
            for lr, lc in looks.items():
                if math.hypot(c[0] - lc[0], c[1] - lc[1]) < 3:
                    home = lr
                    break
            if home is None and not nowhere:
                continue
            out.setdefault(home if home is not None else ("walk", r), set()).add(r)
        self._inner = (here, regs, out)
        return out

    def inner_door_regions(self):
        regions = set()
        for group in self.inner_doors().values():
            regions |= group
        return regions

    def inner_door_planes(self):
        """[(regions, centre x, centre z, normal x, normal z, half width)] of the doors
        inside this room."""
        regs = self.regions()
        out = []
        for group in self.inner_doors().values():
            tris = regs.get(("walk", min(group)), [])
            if not tris:
                continue
            xs = [v for verts, _ in tris for v in verts[0::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
            nx = sum(n[0] for _, n in tris)
            nz = sum(n[2] for _, n in tris)
            length = math.hypot(nx, nz) or 1.0
            half = math.hypot(max(xs) - min(xs), max(zs) - min(zs)) / 2
            out.append((group, cx, cz, nx / length, nz / length, half))
        return out

    def unlock(self, regions=None):
        """Forget that doors here are locked (all of this area's, or just `regions`)."""
        here = self.room()
        have = LOCKED.get(here)
        if not have:
            return False
        gone = set(have) if regions is None else have & set(regions)
        if not gone:
            return False
        have -= gone
        if not have:
            LOCKED.pop(here, None)
        self._nav = None
        try:
            with open(LOCKED_FILE, "w", encoding="utf-8") as fh:
                json.dump({str(k): sorted(v) for k, v in LOCKED.items()}, fh)
        except OSError:
            pass
        return True

    def unlock_way(self, came_from, here):
        """You've just come through from came_from: any door there noted as locked that leads
        here is open after all (the story opened it). True if one was."""
        have = LOCKED.get(came_from)
        if not have:
            return False
        try:
            pts = self.interaction_points(came_from)
        except Exception:
            return False
        gone = {r for r in have if (pts.get((1, r)) or (None, None))[1] == here}
        if not gone:
            return False
        have -= gone
        if not have:
            LOCKED.pop(came_from, None)
        self._nav = None
        try:
            with open(LOCKED_FILE, "w", encoding="utf-8") as fh:
                json.dump({str(k): sorted(v) for k, v in LOCKED.items()}, fh)
        except OSError:
            pass
        return True

    def interaction_points(self, room_id=None):
        """{(kind, region): (script function, first parameter)} for a room.
        Kind 1 happens when you walk in, 3 when you press A."""
        room_id = self.room() if room_id is None else room_id
        rows = getattr(self, "_interactions", None)
        if rows is None:
            rows = self._common_table(INTERACTION_TABLE)
            if rows:
                self._interactions = rows
        out = {}
        for raw in rows:
            if struct.unpack(">H", raw[2:4])[0] != room_id:
                continue
            region = struct.unpack(">I", raw[4:8])[0]
            fn = struct.unpack(">H", raw[0x0A:0x0C])[0]
            param = struct.unpack(">I", raw[0x0C:0x10])[0]
            if raw[0] == 2 and raw[8:10] == b"\x05\x96" and fn == LIFT_FN:
                # The shared script's lift (the Pyrite Bldg's to the Under, the Lab's): its
                # second parameter is the area it takes you to, its fourth 1 going down.
                lift_to, down = struct.unpack(">I", raw[0x10:0x14])[0], struct.unpack(">I", raw[0x18:0x1C])[0]
                if lift_to in ROOMS and lift_to != room_id and (1, region) not in out:
                    out[(1, region)] = (DOOR_FNS[0], lift_to)
                    LIFTS[(room_id, region)] = "down" if down else "up"
            if raw[0] == 2 and raw[8:10] == b"\x05\x96" and fn == TOWER_DOOR_FN \
                    and param in ROOMS and param != room_id and (1, region) not in out:
                # Realgam Tower's lifts: step on and they go (walk-near, not walk-in).
                out[(1, region)] = (TOWER_DOOR_FN, param)
            if raw[0] in (1, 2) and raw[8:10] == b"\x01\x00" and param in ROOMS \
                    and struct.unpack(">I", raw[0x14:0x18])[0] == 1:
                if param == room_id:
                    # To another entrance of this same area: a passage (lift, stairs).
                    fn, param = PASSAGE_FN, struct.unpack(">I", raw[0x10:0x14])[0]
                elif raw[0] == 1:
                    # The area's own script taking you to another area, with a door's
                    # parameters (area, entrance, 1): a way out the same as a door.
                    fn = DOOR_FNS[0]
            out[(raw[0], region)] = (fn, param)
        return out

    def flag(self, number):
        """A story flag, read the way the game does (0x801902E0)."""
        defs = self.m.ptr(FLAG_DEFS)
        stores = self.m.ptr(FLAG_STORES)
        if not defs or not stores:
            return None
        desc = self.m.read(defs + number * 8, 8)
        bits = self.m.ptr(stores + ((desc[0] >> 3) & 0x18) + 4)
        if not bits:
            return None
        width = desc[0] & 0x3F
        pos = struct.unpack(">H", desc[4:6])[0]
        lo, hi = struct.unpack(">II", self.m.read(bits + (pos >> 5) * 4, 8))
        value = ((hi << 32) | lo) >> (pos & 31)
        return value & ((1 << max(width, 1)) - 1)

    def treasures(self):
        """Unopened item boxes and items lying about in this room:
        [(x, y, z, item, model)]; model 1 is a box."""
        room = self.room()
        out = []
        for raw in self._common_table(TREASURE_TABLE):
            if raw[0] == 0 or struct.unpack(">H", raw[4:6])[0] != room:
                continue
            taken, shown = struct.unpack(">HH", raw[6:10])
            if taken and self.flag(taken):
                continue
            if shown and not self.flag(shown):
                continue
            item = struct.unpack(">H", raw[0x0E:0x10])[0]
            x, y, z = struct.unpack(">fff", raw[0x10:0x1C])
            out.append((x, y, z, item, raw[0] >> 5))
        return out

    @staticmethod
    def _walk_through(grid, spots):
        """True when a thing to check stands where you can walk straight through it from
        front to back (a door shown open now): checked at the middle of each of its faces."""
        for sx, sz, fx, fz in spots:
            nx, nz = sx - fx, sz - fz
            length = math.hypot(nx, nz)
            if length < 1:
                return False
            nx, nz = nx / length, nz / length
            try:
                for k in range(-8, 9, 2):
                    c, r = grid.cell(fx + nx * k, fz + nz * k)
                    if not grid.free(c, r, grid.blocked):
                        return False
            except Exception:
                return False
        return True

    def things(self):
        """What can be walked to in this room besides exits and people:
        [(kind, label, (x, y, z[, facing degrees]), spots)].
        Doors are placed just in front of the door, facing into it. For
        things to look at, spots are [(stand x, stand z, face x, face z)]."""
        here = self.room()
        area = self.place_name(here).split(", ")[0]
        points = self.interaction_points(here)
        out = []
        for spot in BATTLE_SPOTS.get(here, ()):
            out.append(("spot", "battle spot", spot, None))
        if not profile.XD:
            out.extend(EXTRA_THINGS.get(here, ()))
        for x, z, label in PLATES.get(ROOMS.get(here, ""), ()):
            # Places that do something when you stand on them, with nothing in the area's
            # triggers to show it (the area's own script watches where you are).
            out.append(("plate", label, (x, self._floor_near(x, z, 0.0, 0.0), z), None))
        inner = self.inner_door_regions()
        out.extend(self._inner_door_things(here, points))
        passages = []
        try:
            grid = self.nav()[0]
        except Exception:
            grid = None
        for (kind, region), tris in sorted(self.regions().items()):
            xs = [v for verts, _ in tris for v in verts[0::3]]
            ys = [v for verts, _ in tris for v in verts[1::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            cx, cy, cz = sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs)
            if kind == "look":
                if (3, region) not in points:
                    continue      # only does something at certain points in the story
                # Places to stand to press A: in front of each upright face.
                spots = []
                for verts, (nx, ny, nz) in tris:
                    flat = math.hypot(nx, nz)
                    if flat < 0.5:
                        continue
                    tx, tz = sum(verts[0::3]) / 3, sum(verts[2::3]) / 3
                    # (in front: the side its face looks to, as the game checks from there)
                    spots.append((tx + nx / flat * 11, tz + nz / flat * 11, tx, tz))
                if not spots:
                    spots = [(cx, cz, cx, cz)]
                elif profile.XD and grid is not None and self._walk_through(grid, spots):
                    continue      # a door standing open (you walk right through it): nothing to check
                if profile.XD and self.door_check_of_listed_door(region, points):
                    continue      # the same door is listed as a way in
                if profile.XD and self._on_a_doorway(cx, cy, cz, points):
                    continue      # what a doorway says when checked: the door itself is listed
                label = self.object_name(here, region, points[(3, region)]) \
                    or learned_thing(here, cx, cz) or "object"
                out.append(("object", label, (cx, cy, cz), spots))
                continue
            if (2, region) in points and points[(2, region)][0] == BATTLE_SPOT_FN \
                    and here not in BATTLE_SPOTS:
                # A place to stand that starts a battle.
                out.append(("spot", "battle spot", (cx, cy, cz), None))
            fn, dest = points.get((1, region), (None, None))
            passage = next((p[1] for p in (points.get((1, region)), points.get((2, region)))
                            if p and p[0] == PASSAGE_FN), None)
            if "%d:%d" % (here, region) in OUT_OF_REACH:
                continue             # (a way you can't get to: the Lab garage's caved-in floor)
            if passage is not None:
                # Lifts and stairs inside the area are not listed, only ones with a name
                # (the Under's UFO, which you step onto to ride it).
                label = PASSAGE_NAMES.get("%d:%d" % (here, region))
                if not label:
                    continue
                passage = None
            elif fn not in DOOR_FNS and profile.XD and self.script_door_label(region, points):
                # A door the area's own script opens as you walk in ("labo_door_open"):
                # the HQ Lab's front door.
                label = self.script_door_label(region, points)
            elif fn not in DOOR_FNS or region in inner:
                continue
            elif dest == WORLD_MAP_ROOM or (profile.XD and (dest == 0 or dest >= 0x300)):
                label = "exit to world map"
            else:
                name = self.place_name(dest)
                if name.startswith(area + ", "):
                    name = name[len(area) + 2:]
                elif name == area:
                    name = ("another room" if profile.XD and "_out" not in ROOMS.get(dest, "_out")
                            else "outside")
                if name.endswith(", enter"):        # "Pyrite Colosseum, enter"
                    name = name[:-len(", enter")]
                label = "door to " + name
                if (here, region) in LIFTS:
                    label = "lift %s to %s" % (LIFTS[(here, region)], name)
            first = len(out)
            if region in LOCKED.get(here, set()):
                # (XD: listed still, as the story can open it later, like the Cipher Key
                # Lair's door to Gorigan's office; walking through it forgets the lock)
                label += ", locked last time you tried" if profile.XD else ", locked"
            # One trigger can be in several places (a town's edges all lead
            # to the world map): one door for each place.
            for group in _clusters(tris, 30.0):
                gx = [v for verts, _ in group for v in verts[0::3]]
                gy = [v for verts, _ in group for v in verts[1::3]]
                gz = [v for verts, _ in group for v in verts[2::3]]
                cx, cy, cz = sum(gx) / len(gx), sum(gy) / len(gy), sum(gz) / len(gz)
                nx = sum(n[0] for _, n in group)
                nz = sum(n[2] for _, n in group)
                length = math.hypot(nx, nz)
                front = 22
                if length > 0.5 * len(group) and grid is not None:
                    # Nearer the doorway when a wall stands between it and 22 in front (a
                    # doorway at the end of a short passage): the place must be reachable.
                    ux, uz = nx / length, nz / length
                    roomy = grid.variant(3.0)
                    for d in (22, 18, 14, 11, 8, 6):
                        px, pz = cx + ux * d, cz + uz * d
                        if not grid.through_wall((cx + ux * 1.5, cz + uz * 1.5), (px, pz)) and \
                                roomy.free(*roomy.cell(px, pz), roomy.blocked):
                            front = d
                            break
                    nx, nz = nx / length, nz / length
                    angle = math.degrees(math.atan2(nx, nz)) % 360
                    fx, fz = cx + nx * front, cz + nz * front
                    out.append(("door", label, (fx, self._floor_near(fx, fz, min(gy), cy), fz, angle), None))
                else:
                    out.append(("door", label, (cx, cy, cz), None))
            if passage is not None:
                passages.extend((i, passage) for i in range(first, len(out)))
        self._name_passages(here, out, passages)
        inner_ways = any(v and v[0] == PASSAGE_FN for v in points.values())
        if profile.XD and (LOCKED.get(here) or not inner_ways):
            # A door you can only get to through a door noted as locked: say so, rather than
            # leading you to the locked door (Kaminko's upper basement, on the first visit).
            # So too a floor in parts joined only through other floors (the Cipher Lab's): what
            # can't be walked to from where you are is said to be out of reach. (Not where a
            # lift or stairs inside the area joins its parts: those look the same.)
            try:
                hero = self.hero()
                walk = self.walk_map((hero[0], hero[2]), hero[1]) if hero else None
            except Exception:
                walk = None
            if walk:
                near = [(dx, dz) for dx in (0, -3, 3, -6, 6) for dz in (0, -3, 3, -6, 6)]
                far = []
                for i, (kind, label, pos, spots) in enumerate(out):
                    if kind not in ("door", "object"):
                        continue
                    places = [(sp[0], sp[1]) for sp in spots] if kind == "object" and spots \
                        else [(pos[0], pos[2])]
                    if kind == "door" and len(pos) > 3:
                        # (and where auto walk goes to: a little way out in front of it)
                        a = math.radians(pos[3])
                        places += [(pos[0] - math.sin(a) * d, pos[2] - math.cos(a) * d)
                                   for d in (8, 16, 22, 28)]
                    elif kind == "door":
                        # (no facing known: a doorway up steps, as onto Phenac Stadium's field)
                        places += [(pos[0] + dx * d, pos[2] + dz * d) for d in (10, 16)
                                   for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                    if not any(self.can_walk(walk, (px + dx, pz + dz))
                               for px, pz in places for dx, dz in near):
                        far.append(i)
                doors = [i for i, t in enumerate(out) if t[0] == "door"]
                # (if no door at all can be reached, the walk map is wrong here: say nothing)
                if LOCKED.get(here) or any(i not in far for i in doors):
                    for i in far:
                        kind, label, pos, spots = out[i]
                        out[i] = (kind, label + ", out of reach from here", pos, spots)
        for i, (kind, label, pos, spots) in enumerate(out):
            if kind == "door":
                for nx, nz, note in DOOR_NOTES.get(here, ()):
                    if math.hypot(pos[0] - nx, pos[2] - nz) < 10:
                        out[i] = (kind, label + ", " + note, pos, spots)
                        break
        for x, y, z, item, model in self.treasures():
            if model == 1:
                label = "item box"
            else:
                name = self.item_name(item) if item else ""
                label = ("item, %s" % name) if name and not name.startswith("item ") else "item"
            out.append(("treasure", label, (x, y, z),
                        [(x + dx * 14, z + dz * 14, x, z)
                         for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]))
        if profile.XD:
            self._place_same_doors(here, out, grid)
        return out


def _floor_level(code):
    """(building, floor) from a room file's name: D1_labo_B3 is ("D1_labo", -3), M5_labo_2F
    ("M5_labo", 2); None without a floor."""
    parts = str(code or "").split("_")
    for i, part in enumerate(parts):
        m = re.match(r"^(\d)F$", part) or re.match(r"^B(\d)", part)
        if m:
            n = int(m.group(1))
            return "_".join(parts[:i]), (n if part.endswith("F") else -n)
    return None


_COMPASS = [["north-west", "north", "north-east"], ["west", "middle", "east"],
            ["south-west", "south", "south-east"]]


def _passage_label(here, pos, entrance, doors):
    """'passage up, near house': where a passage goes, once it has been used."""
    landing = PASSAGES.get(here, {}).get(entrance)
    if not landing:
        return "passage"
    label = "passage"
    if landing[1] > pos[1] + 12:
        label += " up"
    elif landing[1] < pos[1] - 12:
        label += " down"
    near = [(math.hypot(d[2][0] - landing[0], d[2][2] - landing[2]), d[1]) for d in doors]
    near = [n for n in near if n[0] < 150]
    if near:
        name = min(near)[1]
        label += ", near " + (name[len("door to "):] if name.startswith("door to ") else name)
    return label


def drop_trigger_walls(walls, triggers, doors):
    """The room's walls without the see-through ones that only mark a trigger area (where a
    scene or the camera changes): those are walked through. Walls on a doorway stay, as the
    door is solid. With `doors` unknown, every wall stays."""
    if doors is None:
        return walls
    marks = [seg for region, seg in triggers if region not in doors]
    if not marks:
        return walls

    def same(a, b):
        return (max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]), abs(a[3] - b[3])) < 0.5
                or max(abs(a[0] - b[2]), abs(a[1] - b[3]), abs(a[2] - b[0]), abs(a[3] - b[1])) < 0.5)
    return [w for w in walls if not any(same(w, m) for m in marks)]


WORLD_MAP_MENU = 189

# The screen for typing a new name (menu window 110).
NAME_ENTRY_MENU = 110
NAME_LENGTH = 0x8047A3C4          # u32 letters typed so far
NAME_ROW = 0x8047A3CC             # u32 cursor row, 0 to 3
NAME_COLUMN = 0x8047A3D0          # u32 cursor column, 0 to 14
NAME_LOWER = 0x8047A3D4           # u32 1 while showing small letters
NAME_BUFFER = 0x803A2068          # the name typed so far
NAME_GRID = ["ABCDE FGHIJ 789", "KLMNO PQRST 456", "UVWXY Z     123",
             "!?\u2642\u2640/-\u2030\u201c\u201d\u2018' 0.,"]
CHAR_WORDS = {" ": "space", "!": "exclamation mark", "?": "question mark",
              "\u2642": "male sign", "\u2640": "female sign", "/": "slash", "-": "dash",
              "\u2025": "two dots", "\u2030": "two dots", "'": "apostrophe", "\u201c": "open quote", "\u201d": "close quote",
              "\u2018": "open single quote", "\u2019": "apostrophe", ".": "full stop",
              ",": "comma", "\u2026": "dots"}


def char_word(ch):
    return CHAR_WORDS.get(ch, ch)


WORLD_MAP_ROOM = 910


def _clusters(tris, gap):
    """Split triangles into groups that are near each other."""
    groups = []
    for tri in tris:
        verts = tri[0]
        c = (sum(verts[0::3]) / 3, sum(verts[2::3]) / 3)
        home = None
        for g in groups:
            if any(math.hypot(c[0] - o[0], c[1] - o[1]) < gap for o in g[1]):
                if home is None:
                    home = g
                    g[0].append(tri)
                    g[1].append(c)
                else:          # it joins two groups together
                    home[0].extend(g[0])
                    home[1].extend(g[1])
                    g[0].clear()
                    g[1].clear()
        groups = [g for g in groups if g[0]]
        if home is None:
            groups.append(([tri], [c]))
    return [g[0] for g in groups]


def parse_pokemon(raw):
    species = struct.unpack(">H", raw[0:2])[0]
    if species == 0 or species > 1200:      # (the PC port adds later generations past 411)
        return None
    moves = []
    move_ids = []
    for i in range(4):
        move, pp = struct.unpack(">HB", raw[0x78 + i * 4:0x78 + i * 4 + 3])
        if move:
            moves.append((MOVES.get(move, "move %d" % move), pp))
            move_ids.append((move, pp))
    return {
        "species_id": species,
        "move_ids": move_ids,
        "species": SPECIES.get(species, "Pokemon %d" % species),
        "nickname": gtext.utf16_name(raw[0x44:0x5A]),
        "level": raw[0x60],
        "hp": struct.unpack(">H", raw[0x8A:0x8C])[0],
        "max_hp": struct.unpack(">H", raw[0x8C:0x8E])[0],
        "item": ITEMS.get(struct.unpack(">H", raw[0x88:0x8A])[0], "") if raw[0x88:0x8A] != b"\0\0" else "",
        "moves": moves,
        # A Shadow Pokemon has a shadow number and a heart gauge of 0 or
        # more; once purified the gauge is below 0.
        "shadow_id": struct.unpack(">H", raw[0xD8:0xDA])[0],
        "heart": struct.unpack(">i", raw[0xDC:0xE0])[0],
        "shadow": (struct.unpack(">H", raw[0xD8:0xDA])[0] != 0
                   and struct.unpack(">i", raw[0xDC:0xE0])[0] >= 0),
        "egg": raw[0xCB] != 0,
        "ability_bit": raw[0xCC] & 1,     # which of its species' two abilities (not the PID's bit)
        "pid": struct.unpack(">I", raw[4:8])[0],
        # Max HP, Attack, Defense, Sp. Atk, Sp. Def, Speed
        "stats": struct.unpack(">6H", raw[0x8C:0x98]),
    }


def room_name(room_id):
    code = ROOMS.get(room_id)
    if not code:
        return "unknown place %d" % room_id
    parts = code.split("_")
    area = AREA_NAMES.get(parts[0], parts[0])
    words = []
    for i, part in enumerate(parts[1:], 1):
        if part == "1F":
            # Only worth saying when the building has other floors.
            prefix = "_".join(parts[:i]) + "_"
            if not any(c.startswith(prefix) and c.split("_")[i] != "1F"
                       for c in ROOMS.values() if len(c.split("_")) > i):
                continue
        base = part.rstrip("ABCDEFGH") if part not in ROOM_WORDS else part
        word = ROOM_WORDS.get(parts[0] + "_" + part,         # a word that means something else in this area
                              ROOM_WORDS.get(part, ROOM_WORDS.get(base, part)))
        if word:
            words.append(word)
    return (area + (", " + " ".join(words) if words else "")).strip()


# Pokemon XD: Gale of Darkness: the same code, with XD's addresses and layouts.
if profile.XD:
    from . import xd as _xd
    _xd.apply_game(globals())
