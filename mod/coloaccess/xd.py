"""Pokemon XD: Gale of Darkness: what differs from Colosseum.

XD runs on the same engine as Colosseum and the PC port keeps its memory the same way
(big-endian, at the retail addresses), so most of the mod works as it is. What differs is
where things are kept, and a few layouts. Addresses are XD's (GXXE01) from the XD
decompilation's symbol map, checked against the running game.

apply_game() is run at the end of game.py and apply_main() at the end of main.py when the
mod is set up for XD (profile.XD).
"""
import json
import math
import os
import re
import struct

from .mem import valid, readable

# ---------------------------------------------------------------- messages
MSG_SYS = 0x80444D08          # _MsgSysWork: u16 task count, +0x04 first text bank, +0x1C tasks
MSG_TASK_SIZE = 0x6C          # each: +0 in use, +0x1C message, +0x28 start, +0x2C page, +0x30 now

# ----------------------------------------------------------------- windows
WIN_SYS = 0x80445A68          # winSysWork: +0x08 menu with focus, +0x10 first open window
MENU_DATA = 0x802FC8F0        # _menu_data: 0x1C a menu, its item table in the top 3 bits
MENU_DATA_NUMBER = 0x804E7E48
MENU_ITEM_SIZE = 0x1C
MENU_ITEM_TABLES = {          # by the menu's type
    0: (0x803CD2F0, 0x0E0),   # _menu_item
    1: (0x803123B0, 0xFA28),  # _menu_itemmx
    2: (0x80322CE8, 0xB7F8),  # _menu_item_tool
    3: (0x803CE7B0, 0x2010),  # _menu_item_debug
    4: (0x803C25E0, 0x32C0),  # _menu_item_pda
    5: (0x803C8198, 0x4F50),  # _menu_itembt
    6: (0x803CD508, 0x1228),  # _menu_item_xd
}

# ------------------------------------------------------------------ floors
FLOOR_MANAGER = 0x804EB150    # -> FloorManager (a host vtable first): +0x08 -> stack list
FLOOR_STACK_SIZE = 0x224      # each: +0x04 floor number
FLOOR_TABLE = (0x804E8A30, 0x804E8A34, 0x40)   # floordata: +0x02 floor number, +0x18 name

# ------------------------------------------------------------- naming
NAME_LIST_MENU = 101          # "Your name?": NEW NAME, the names it offers, EXIT
NAME_GRID_MENU = 102          # the letters
NAME_SHEET = 0x804EA7A0       # s32: 0 capital letters, 1 small
NAME_COLUMN = 0x804EA7A4      # s32 cursor column, 0 to 10
NAME_ROW = 0x804EA7A8         # s32 cursor row, 0 to 7
NAME_BUFFER = 0x80429794      # NameEntryWork.name: u16 letters typed so far
SHEET_DATA = 0x802EA980       # per sheet 0x2C bytes: +0x08 a message per row of letters
DEFAULT_NAMES = (0x3B20, 0x3B21, 0x3B22)   # MICHAEL, DAVID, ADAM
NAME_CHARS = {0x2642: "male sign", 0x2640: "female sign", 0x2030: "two dots",
              0x201C: "open quote", 0x201D: "close quote", 0x2018: "open single quote"}

# --------------------------------------------- text box words (msgctrl.cpp)
VAR_STRINGS = {0x0D: 0x804EB1F0, 0x0E: 0x804EB1F4, 0x41: 0x804EB1F8, 0x13: 0x804EB20C,
               0x14: 0x804EB210, 0x15: 0x804EB214, 0x16: 0x804EB218, 0x17: 0x804EB21C,
               0x18: 0x804EB220, 0x19: 0x804EB224, 0x1A: 0x804EB228, 0x1B: 0x804EB22C,
               0x1C: 0x804EB230, 0x1D: 0x804EB234, 0x1E: 0x804EB238, 0x22: 0x804EB248,
               0x23: 0x804EB24C, 0x24: 0x804EB250, 0x25: 0x804EB254, 0x26: 0x804EB258,
               0x27: 0x804EB25C, 0x28: 0x804EB260, 0x29: 0x804EB264, 0x2A: 0x804EB268,
               0x32: 0x804EB288, 0x33: 0x804EB28C, 0x36: 0x804EB298,
               0x37: 0x804EB29C, 0x51: 0x804EB2A0, 0x4D: 0x804EB2B0, 0x57: 0x804EB2B4}
VAR_MESSAGES = {0x31: 0x804EB284, 0x55: 0x804EB2C0, 0x56: 0x804EB2C4}
VAR_NUMBERS = {0x2F: 0x804EB27C, 0x30: 0x804EB280, 0x34: 0x804EB290, 0x35: 0x804EB294,
               0x4B: 0x804EB2A8, 0x50: 0x804EB2BC}
VAR_ITEMS = {0x2D: 0x804EB278, 0x2E: 0x804EB27A}
VAR_MOVE = 0x804EB2A4         # u16 (code 0x39)
VAR_SPECIES = 0x804EB2B8      # u16 (code 0x4E)

# ------------------------------------------------------------------ tables
SPECIES_TABLE = (0x804EA634, 0x804EA638, 0x124, 0x18)   # pokemon_data: name +0x18, types +0x30
MOVE_TABLE = (0x804E87F0, 0x804E87F4, 0x38, 0x20)       # waza_data: power +0x18

# ----------------------------------------------------------------- battles
FIGHT_FLOOR = 0x804A1730      # fight_floor: sides from +0x14, then the Pokemon out on the field
FIGHT_FLOOR_SIZE = 0xE318
FIGHT_SIDE_SIZE = 0x6EF0      # side 0 (you), then side 1 (the foe)
ON_FIELD = FIGHT_FLOOR + 0xDE44   # fightOutPokemon[8]: -> FightPokemon (+0x04 the Pokemon)
POKEMON_SIZE = 0xC4
BATTLE_MENU = 58              # FIGHT, ITEM, POKeMON, GIVE IN
MOVE_MENU = 57                # the moves
TARGET_MENU = 92              # who a move is aimed at (double battles)
ITEM_ACTION_MENU_XD = 45      # USE, GIVE, TOSS, CANCEL for a thing in the bag
PC_STORAGE_MENU_XD = 218      # the PC's Pokemon Storage: a box of 30 (6 by 5)
PC_MENU_XD = 122              # the PC's first menu
PC_MENU4_XD = 123             # the same once the Purify Chamber is built (four rows)
PC_ROOMS_XD = {913}           # the PC's screens
# The Purify Chamber (host/.. pkmn-xd menuHologram.cpp, menuReliveHall.cpp, reliveHall.cpp).
RELIVE_ROOM = 934             # its hologram and edit screens
RELIVE_OFFSET = 0x1D690       # in the save data: 9 SETS of 0x3D8 (4 regular Pokemon, then the Shadow one)
RELIVE_SET = 0x3D8
HOLOGRAM_PTR = 0x804EA748     # -> the hologram menu (CMenuHologram): its SET as an int followed by
                              # a pointer to that SET (the edit screen's object keeps them so too)
# The edit screen's circle (menuReliveHall.cpp): centre 320, 280, radius 90, a direction 0 at the
# top going clockwise; where the regular Pokemon stand for each number of them, and the empty
# place a new one would go.
RELIVE_CENTRE = (320, 280)
RELIVE_DANCER_DIRS = [[], [0.0], [0.0, 3.1415927], [0.0, 2.0943952, 4.1887903],
                      [5.497787, 0.7853982, 2.3561945, 3.9269907]]
RELIVE_EMPTY_DIRS = [[0.0], [3.1415927], [1.5707964, 4.712389], [1.0471976, 3.1415927, 5.235988], []]
RELIVE_PC_BUTTON = (198, 428)
RELIVE_BACK_BUTTON = (539, 428)
PC_CURSOR_XY = 0x804EB054     # f32 x, y of the storage cursor on screen (64 apart)
PC_BOX_NOW = 0x804EB2E8       # u8: the box the storage screen shows (0 = BOX 1)
PC_BOXES = 0xAD0              # in the save data: boxes of 0x170C (name 0x14, then 30 Pokemon)
MAIL_SIGN = 151               # the new e-mail sign: holds you until A reads the mail
RADAR_SIGN = 193              # the Miror Radar flashing: holds you until A says where Miror B. is
SUB_ITEM_MENU = 50            # a list inside a key item (the COLOGNE CASE's scents)
SCENTS = (513, 514, 515)      # JOY, EXCITE and VIVID SCENT
SHADOW_MONITOR_MENU = 116     # the PDA's Shadow Monitor: your Shadow Pokemon, their hearts
LOCKED_MOVE = -1            # a Shadow Pokemon's own move, not yet back (shown as ????)
SHADOW_INFO_OFFSET = 0xE380   # in the save data: 0x48 bytes per Shadow Pokemon (by its number):
                              # +0 flags (0x40 snagged), +0x1A species, +0x1C PID, +0x24 heart gauge
# The game's Shadow Pokemon table (0x18 each, +8 the full heart gauge), found by its first
# entry (Teddiursa: catch rate 120, level 11, trainer Pokemon 0x1C, gauge 3000).
SHADOW_TABLE_MARK = bytes.fromhex("80780b800000001c0bb8")
# Things whose checked text is a sentence: a short name from what it says.
TEXT_THINGS = [(r"code of some sort", "note with a code"), (r"is written|are written", "writing"),
               (r"\bposter\b", "poster"), (r"\bmonitor\b|\bscreen\b", "screen"),
               (r"\bmachine\b", "machine"), (r"\bbook", "books"), (r"\bdocument|\bpapers?\b", "papers")]
RESULT_TEMPLATES = (0x4289,)  # the box after using a thing on a Pokemon (the port fills it in)
PDA_HELP = {"Shadow Monitor": "Data on the Shadow Pokémon you have snagged.",
            "Strategy Memo": "Data on all the Pokémon you have met.",
            "Mailbox": "Your e-mail.",
            "Spot Monitor": "Shows whether a wild Pokémon has come to your Poké Spots, and how many Poké Snacks are left there."}
NOT_ON_SHADOW = ("CANDY", "PROTEIN", "IRON", "CARBOS", "CALCIUM", "HP UP", "ZINC", "PP UP", "PP MAX")
BATTLE_WINDOWS = {55, 56, 57, 58, 66, 68}
BATTLE_FLOOR_KIND = 2         # a battle's floor (floordata +0x01)
# Your battle team: side 0's first trainer's fightPokemon[6] (0x300 each, the Pokemon at +4).
BATTLE_TEAM = FIGHT_FLOOR + 0x14 + 0x64 + 0x97C
BATTLE_TEAM_STEP = 0x300
PARTY_MENU = 76               # the party screen (in battle: "Choose a POKeMON.")
PARTY_ACTION_MENU = 80        # SHIFT, SUMMARY, CANCEL
SUMMARY_MENU = 94             # a Pokemon's summary: four pages
FORGET_ROW_XD = 0x804297CA    # u8 while picking a move to forget: 0 to 3 its moves, 4 the new one
FORGET_MON_XD = 0x804297D4    # -> the Pokemon learning it
FORGET_NEW_XD = 0x804297E0    # u16: the move it wants to learn
BAG_LIST_MENU = 44            # the bag's list (in battle)
WORLD_MAP_MENU = 84           # the Orre map (area 910)
WORLD_MAP = 0x804EA6F8        # -> the WorldMap: +8 -> state (+0 from an area, +0x30 highlighted)
WORLD_MAP_INDEX = 0x80428080  # s16 per place shown: its row in worldmapXD_data
WORLD_MAP_SHOWN = 0x804EA700  # s16: how many places are shown
WORLD_MAP_DATA = (0x804E87D8, 0x804E87DC)    # 0x24 a row: +0x1C area, +0x20 hint text
WORLD_MAP_TEXTS = (0x804E87D0, 0x804E87D4)   # 0x4C a row: story step, 18 descriptions
FLAG_ETC = 0x804E893C         # -> 0x20-byte rows: +8 the story value a step needs
STORY_FLAG = 0x3C4            # how far the story has gone
PDA_MENU = 107                # the PDA: Strategy Memo, Mailbox, Cancel
# Its entries (menuPda.cpp pdaitemtable): menu item -> name, shown only while selectable.
PDA_ITEMS = {2: "Shadow Monitor", 3: "Strategy Memo", 4: "Mailbox", 5: "Spot Monitor", 6: "Cancel"}
SPOT_MONITOR_MENU = 109       # the PDA's Spot Monitor (menuPdaSearcher.cpp, menu 0x6D)
ESABA_DATA = (0x804E8988, 0x804E898C)   # -> count; -> per Poké Spot 0x1C: flags for how many
                                         # snacks (+0), the Pokémon there (+0x0C)
SPOT_NAME_MSGS = (0x3C17, 0x3C18, 0x3C19)   # Rock, Oasis, Cave
UNDERTAKER_DATA = 0x804E87FC  # -> Miror B.'s wanderings (undertaker.cpp): at +0x18 the flag
                              # holding the area he is in now (0: nowhere)
MIROR_B_MSG = 16004           # "Oh! MIROR B. may have appeared!"
MAIL_SORT = 0x804EA810        # -> u16 mail numbers in the order the Mailbox lists them
SHOP_CHOICE_MENU = 89         # a Poké Mart's BUY, SELL, QUIT
EEVEE_ITEM_MENU = 175         # the Gateon Port sailor's gift: one of Eevee's five evolution items
SHOP_LIST_MENU_XD = 60        # its list of things to buy: data (port memory) at the window +0x68:
                              # +0x04 the item picked, +0x08 -> the stock (u16 items), +0x0C how many
MOVE_LIMIT = 1000              # moves go past 354 in the port (ELECTRO BALL is 506)
SNACK_QUANTITY_MENU = 185      # how many Poké Snacks to leave at a Poké Spot: data at the
                               # window +0x68: +0x00 how many, +0x04 how many in the bag
SHOP_QUANTITY_MENU_XD = 61    # how many: data at the window +0x68: +0x04 price each, +0x08 -> count
SELL_QUANTITY_MENU = 49       # how many to sell: data at the window +0x68: +0x08 price each,
                              # +0x0C how many you have
SELL_COUNT = 0x80428318       # u32: the number being chosen there (number input, msg at -0x0C)
MAIL_LIST_MENU_XD = 110       # the Mailbox's list
MEMO_VIEW_MENU_XD = 125       # its View and Size tabs
MEMO_MATCHUP_MENU_XD = 126    # its Matchup tab
MEMO_DETAIL_MENU_XD = 124     # a Pokémon's page there: Details, View, Size, Matchup
MEMO_LIST_MENU_XD = 120       # the Strategy Memo's list
MAILBOX_OFFSET = 0xC730       # in the save data: u16 mail numbers x32, u16 count at +0x40
MAIL_DATA = (0x804E88D0, 0x804E88D4)   # mailData: 0x14 a row: sender, subject, text
MEMO_OFFSET = 0xC870          # in the save data: u16 count, then 12-byte entries (u16 species)
MEMO_CURSOR = 0x0D            # the Strategy Memo's slot in cursorBios (top, row)
MEMO_LIST = 0x804EA868        # -> pdaMemoList: +0x3C -> u16 species in list order
TIPS_MENU = 174               # the TV's list of tips (a list of message numbers)
DIALOGUE_MENU = 82            # the story's text box
PAUSE_MENU_PDA = 87           # the same, once you have the PDA (a row more)
PAUSE_MENU_IDS = {87, 88}
PAUSE_MENU = 88               # the Start menu in the field (the port adds SETTINGS to it)
QUESTION_MENU = 143           # a battle question with NO and YES side by side ("GIVE IN?")
BATTLE_SCREEN_ROOMS = {911, 933}   # the battle bag and the battle party screen

# ---- the field
PEOPLE_NUM = 0x804EBBB8       # u32: how many people slots
PEOPLE_TOP = 0x804EBBBC       # -> 0x1B0 per person
PEOPLE_SIZE = 0x1B0           # +0 used, +8 model, +0x0C active, +0x0D shown, +0x14 group, +0x18 id
HERO_ID = 100                 # group 0: you (101 on are your partners)
MODEL_POS = 0x18              # in a model: x, y, z, then rotation (radians) at +0x24
COLLISION_HEAD = 0x80445C20   # GScolsys2.head -> the room's collision file (as Colosseum's)
ACTIVE_CAMERA = 0x804EAEE0    # -> camera; eye position at +0x6C
CAMERA_EYE = 0x6C
PAD_STICK = 0x80444AF8 + 0x36 # controller 1's main stick (s8 x, s8 y) in GSinput's device
EVENT_TABLE = (0x804E8900, 0x804E8904, 0x1C)     # floor_event_list: same rows as Colosseum's
TREASURE_TABLE = (0x804E88F0, 0x804E88F4, 0x1C)  # floor_tresure_list
FLAG_DATA = 0x804E8A14        # -> 6 bytes per flag: level<<6 | length, ?, u16 bit, s16 next
FLAG_LEVEL = 0x804E892C       # -> (u32 words, -> bits) per level
ITEM_INDEX = (0x804E8A00, 0x804E8A04)   # item_data_index: count ptr, -> u16 row per item
ITEM_PRIME = (0x804E8A08, 0x804E8A0C)   # item_data_prime: count ptr, -> 0x28-byte rows
# The bag's pockets in the order its arrows go round: (name, offset in the Hero, slots).
POCKET_TABS = 0x802EA5E8      # the bag's 5 tabs, 0x20 each: +0x10 their cursorBios slot
CURSOR_TABLE = 0x80445BE0     # cursorBios: (s16 top, s16 row) per slot
BAG_POCKETS = [("Items", 0x4C8, 30), ("Poké Balls", 0x5EC, 16), ("TMs", 0x62C, 64),
               ("Berries", 0x72C, 46), ("Key Items", 0x540, 43)]
NPC_SPEAKING = 0x804EB2CA     # u16 (msgctrl _Npc): who says the text with code 0x59
CHAR_NAMES = (0x804E89E8, 0x804E89EC)   # char_name: (u16 heard flag, u16, u32 name) each
SAVEDATA_NOW = 0x804EB6F8     # -> the save data in use
HERO_OFFSET = 0x140           # the Hero in it: name (11 u16), +0x30 6 Pokemon, +0x8E4 money
PARTY_OFFSET = 0x30
SPARKLE_MODEL = 0x02F9        # "kirari": the sparkle on something to pick up
CRATE_MODEL = 4516               # a wooden crate you push (S.S. Libra): listed with the things to check
CHEST_MODEL = 760                # a big red treasure box the story opens with a key (Snagem Hideout)
# Where a way in a maze of a place leads, said after its name:
# by its name {room: {name without its number: note}}, or by where it is {room: [(x, z, note)]}.
WAY_NOTES = {
    166: {"way down to building first floor, north": "to the main hall",
          "way down to building first floor, north-east": "to the ground floor's east side, the way on to Gonzap's office",
          "way down to building first floor, north-west": "to the west room with the treasure box",
          "way down to building first floor, east": "between Gonzap's office and the ground floor's east side",
          "way up to building third floor, south": "to the middle of the third floor",
          "way up to building third floor, south-west": "to the west side of the third floor"},
    168: {"door to building first floor, north": "to the main hall",
          "door to building first floor, middle": "to the west room with the treasure box"},
    167: {"way down to building second floor, middle": "to the second floor's main hall",
          "way down to building second floor, west": "to the west side of the second floor, by the cell"},
}
WAY_PLACES = {
    165: [(-11.5, -104.9, "to the second floor's top landing"),
          (95.7, -86.5, "between the east side and the second floor's top landing"),
          (95.7, 79.9, "up to Gonzap's office"),
          (-31.9, -130.6, "between the west room and the west side of the second floor"),
          (-1.5, 24.0, "the main way in and out"),
          (-79.8, 76.5, "between the west room and outside")],
}


def _way_note(room, label, pos):
    reach = ", out of reach from here"
    core = label[:-len(reach)] if label.endswith(reach) else label
    note = WAY_NOTES.get(room, {}).get(core.rstrip("0123456789").rstrip())
    if not note:
        for x, z, words in WAY_PLACES.get(room, ()):
            if math.hypot(pos[0] - x, pos[2] - z) < 10:
                note = words
                break
    if not note:
        return label
    return core + ", " + note + (reach if label.endswith(reach) else "")


# How to get to a treasure box that can't be walked to from where you are:
# {room: (the first door to take, the whole way in words)}
CHEST_WAYS = {
    165: ("door to outside, west",
          "go out by the door to outside, west, then come back in by the door to building "
          "first floor, middle"),
}
COMMON_SCRIPT = 0x0596        # the scripts every area shares (floor_link, elevator, use_pcbox...)
AREA_SCRIPT = 0x0100          # the area's own script
DOOR_OPEN_FN = 5                # common script that opens a door as you walk up to it
DOOR_LIST = (0x804E8908, 0x804E890C)    # floor_door_list: 0x18 a row: +0x0A collision, +0x0C area, +0x0E open flag
STAIRS_FN = 6                 # walk-in (kind 2) script for stairs and lifts: 2nd parameter the area
DOOR_FNS = (4,)               # walk-in script that takes you to another area (param: the area)
# Text box words that name a Pokemon on the field (a FightOutPokemon).
VAR_FIGHTERS = {0x0F: 0x804EB1FC, 0x10: 0x804EB200, 0x11: 0x804EB204, 0x12: 0x804EB208}
VAR_SIDES = {0x1F: 0x804EB23C, 0x20: 0x804EB240, 0x21: 0x804EB244,
             0x42: 0x804EB26C, 0x43: 0x804EB270, 0x44: 0x804EB274}

# ------------------------------------------------------------------ people
PEOPLE_NUM = 0x804EBBB8
PEOPLE_TOP = 0x804EBBBC
PEOPLE_SIZE = 0x1B0


def parse_pokemon(raw):
    """XD's Pokemon (pokemon.hpp): 0xC4 bytes."""
    species = struct.unpack(">H", raw[0:2])[0]
    if species == 0 or species > 1200:      # (the PC port adds later generations)
        return None
    moves, move_ids = [], []
    for i in range(4):
        move, pp = struct.unpack(">HB", raw[0x80 + i * 4:0x80 + i * 4 + 3])
        if move:
            moves.append((_G["MOVES"].get(move, "move %d" % move), pp))
            move_ids.append((move, pp))
    item = struct.unpack(">H", raw[2:4])[0]
    dark = struct.unpack(">H", raw[0xBA:0xBC])[0]
    return {
        "species_id": species,
        "move_ids": move_ids,
        "species": _G["SPECIES"].get(species, "Pokemon %d" % species),
        "nickname": _G["gtext"].utf16_name(raw[0x4E:0x64]),
        "level": raw[0x11],
        "hp": struct.unpack(">H", raw[4:6])[0],
        "max_hp": struct.unpack(">H", raw[0x90:0x92])[0],
        "item": _G["ITEMS"].get(item, "") if item else "",
        "item_id": item,
        "moves": moves,
        "shadow_id": dark,
        "heart": -1,
        "shadow": False,
        "egg": bool(raw[0x1D] & 0x80),
        "ability_bit": 1 if raw[0x1D] & 0x40 else 0,
        "pid": struct.unpack(">I", raw[0x28:0x2C])[0],
        "stats": struct.unpack(">6H", raw[0x90:0x9C]),
    }


_G = {}


def _game_methods(G):
    Game = G["Game"]
    global _colo_room_name, _colo_object_name
    _colo_room_name = G["room_name"]
    _colo_object_name = Game.object_name
    global _colo_things, _colo_describe_move, _colo_move_effect, _colo_treasures
    _colo_things = Game.things
    _colo_treasures = Game.treasures
    _colo_describe_move = Game.describe_move
    _colo_move_effect = Game.move_effect

    def room_name(room_id):
        if G["ROOMS"].get(room_id):
            return _colo_room_name(room_id)
        return "area %d" % room_id if room_id and room_id < 0x300 else ""
    G["room_name"] = room_name

    # ---- text banks and text boxes
    def _raw(self, addr, size):
        """Read anywhere in the game's 32-bit space: the port keeps some text banks in its
        own memory there (outside the GameCube's), linked into the game's list."""
        if 0x10000 <= addr < 0x80000000:
            return self.m.proc.read(addr, size)
        return self.m.read(addr, size)

    def _banks(self):
        bank = self.m.ptr(MSG_SYS + 0x04)
        seen = set()
        while bank and bank not in seen and len(seen) < 64:
            seen.add(bank)
            yield bank
            try:
                bank = struct.unpack(">I", self._raw(bank + 0x08, 4))[0]
            except Exception:
                break
            if not 0x10000 <= bank < 0x82000000:
                break

    def message(self, msg_id, resolver=None, keep_lines=False):
        if not msg_id:
            return ""
        if resolver is None:
            resolver = self._names_only
        raw = self.message_raw(msg_id)
        if not raw:
            return ""
        return G["gtext"].decode(raw, stop_at_page=False, resolver=resolver,
                                 keep_lines=keep_lines)[0]

    def message_raw(self, msg_id, size=1200):
        """The bytes of one of the game's texts, or b''."""
        group = (msg_id >> 20) & 0xFFF
        wanted = msg_id & 0xFFFFF
        for bank in self._banks():
            try:
                header = self._raw(bank, 8)
                if struct.unpack(">H", header[0:2])[0] != group:
                    continue
                count = struct.unpack(">H", header[4:6])[0]
                if not 0 < count < 10000:
                    continue
                index = getattr(self, "_msg_index", None)
                if index is None:
                    index = self._msg_index = {}
                known = index.get(bank)
                if not known or known[0] != count:
                    table = self._raw(bank + 0x10, count * 8)
                    known = index[bank] = (count, {
                        struct.unpack(">I", table[k * 8:k * 8 + 4])[0] & 0xFFFFF:
                        struct.unpack(">I", table[k * 8 + 4:k * 8 + 8])[0] for k in range(count)})
            except Exception:
                continue
            offset = known[1].get(wanted)
            if offset is not None:
                for n in (size, 200, 40):
                    try:
                        return self._raw(bank + offset, n)
                    except Exception:
                        pass
                return b""
        return b""

    def message_chars(self, msg_id):
        """A text's characters one by one (as the name screen counts them), as codes."""
        raw = self.message_raw(msg_id, 200)
        codes = [struct.unpack(">H", raw[i:i + 2])[0] for i in range(0, len(raw) - 1, 2)]
        if codes and codes[0] == 0xFFFF:
            codes = codes[2:]
        out = []
        for c in codes:
            if c in (0, 0xFFFF):
                break
            out.append(c)
        return out

    def message_works(self):
        works = []
        count = self.m.u16(MSG_SYS)
        pool = self.m.ptr(MSG_SYS + 0x1C)
        if not pool or not 0 < count <= 32:
            return works
        raw_all = self.m.read(pool, count * MSG_TASK_SIZE)
        for i in range(count):
            raw = raw_all[i * MSG_TASK_SIZE:(i + 1) * MSG_TASK_SIZE]
            if raw[0] == 0:
                continue
            msg_id, = struct.unpack(">I", raw[0x1C:0x20])
            start, page, cur = struct.unpack(">III", raw[0x28:0x34])
            if not (0x10000 <= start < 0x82000000 and 0x10000 <= page < 0x82000000):
                continue
            works.append((pool + i * MSG_TASK_SIZE, msg_id, start, page, cur, False))
        return works

    def page_text(self, page, resolver=None):
        try:
            raw = self._raw(page, 1600)
        except Exception:
            raw = self._raw(page, 300)
        return self._pointer_names(G["gtext"].decode(raw, stop_at_page=True, resolver=resolver)[0])

    def _pointer_names(self, text):
        """Some battle lines ("X's STATIC paralyzed...") carry the Pokémon as a pointer to it
        in the text, which reads as two odd characters (0x80xx xxxx): put its name there."""
        if not any(0x8000 <= ord(c) < 0x8180 for c in text):
            return text
        out, last, i = [], None, 0
        while i < len(text):
            c = text[i]
            if 0x8000 <= ord(c) < 0x8180 and i + 1 < len(text):
                ptr = (ord(c) << 16) | ord(text[i + 1])
                i += 2
                if ptr == last:
                    continue                     # (the same one twice over)
                last = ptr
                name = ""
                try:
                    for mon in self.battle_mons():
                        if abs(mon["addr"] - ptr) <= 8:
                            name = mon["nickname"] or mon["species"]
                            if mon["side"] != 0 and not name.lower().startswith("the foe"):
                                name = "the foe's " + name
                            break
                except Exception:
                    pass
                out.append(name or "the Pokémon")
                continue
            last = None
            out.append(c)
            i += 1
        text = "".join(out)
        return text[:1].upper() + text[1:]

    # ---- windows and menus
    def windows(self):
        result = []
        addr = self.m.ptr(WIN_SYS + 0x10)
        seen = set()
        while addr and addr not in seen and len(seen) < 48:
            seen.add(addr)
            raw = self.m.read(addr, 0xB8)
            menu = struct.unpack(">i", raw[4:8])[0]
            result.append({
                # Colosseum's open windows read 7; XD's 2 (3 while closing).
                "addr": addr, "state": 7 if raw[1] == 2 else raw[1], "menu": menu,
                "top": struct.unpack(">h", raw[0x9C:0x9E])[0],
                "cursor": struct.unpack(">h", raw[0x9E:0xA0])[0],
                "closing": raw[1] == 3 or raw[0x0A],
            })
            addr = struct.unpack(">I", raw[0x10:0x14])[0]
            if not valid(addr):
                break
        return result

    def active_window_id(self):
        return self.m.s32(WIN_SYS + 0x08)

    def _menu_row(self, menu):
        if not 0 <= menu < self.m.u32(MENU_DATA_NUMBER):
            return None
        data = self.m.read(MENU_DATA + menu * 0x1C, 0x1C)
        table = MENU_ITEM_TABLES.get(data[0] >> 5)
        if not table:
            return None
        return data, table

    def _menu_walk(self, menu):
        row = self._menu_row(menu)
        if not row:
            return []
        data, (base, size) = row
        limit = size // MENU_ITEM_SIZE
        idx = struct.unpack(">h", data[6:8])[0]
        out = []
        for _ in range(64):
            if not 0 <= idx < limit:
                break
            raw = self.m.read(base + idx * MENU_ITEM_SIZE, MENU_ITEM_SIZE)
            out.append((idx, raw))
            if raw[0] & 0x40:
                break
            idx = struct.unpack(">h", raw[0x18:0x1A])[0]
        return out

    def menu_items(self, menu):
        return [(i, raw) for i, raw in self._menu_walk(menu) if raw[0] & 0x80]

    def menu_text_blocks(self, menu):
        found = []
        for _, raw in self._menu_walk(menu):
            msg_id = struct.unpack(">I", raw[0x10:0x14])[0]
            if msg_id and not raw[0] & 0x80 and msg_id < 0x1000000:
                found.append(msg_id)
        return found

    def window_texts(self, window_addr):
        """[(text, x, y, message)] of a window's text pieces that are switched on."""
        out = []
        node = self.m.ptr(window_addr + 0x24)
        seen = set()
        while node and node not in seen and len(seen) < 200:
            seen.add(node)
            try:
                raw = self.m.read(node, 0x58)
            except Exception:
                break
            msg = struct.unpack(">i", raw[0x4C:0x50])[0]
            x, y = struct.unpack(">hh", raw[0x50:0x54])
            if msg > 0:
                text = self.message(msg)
                if text:
                    out.append((text, x, y, msg))
            node = struct.unpack(">I", raw[0:4])[0]
            if not valid(node):
                break
        out.sort(key=lambda t: (t[2], t[1]))
        return out

    # ---- floors (rooms)
    def room(self):
        mgr = self.m.ptr(FLOOR_MANAGER)
        if not mgr:
            return 0
        stacks = self.m.ptr(mgr + 0x08)
        if not stacks:
            return 0
        base = self.m.ptr(stacks)
        depth = self.m.s32(stacks + 4)
        if not base or not 0 <= depth < 8:
            return 0
        return self.m.u32(base + depth * FLOOR_STACK_SIZE + 4)

    def room_row(self, room_id):
        rows = getattr(self, "_room_rows", None)
        if rows is None:
            rows = {}
            counter = self.m.ptr(FLOOR_TABLE[0])
            base = self.m.ptr(FLOOR_TABLE[1])
            if counter and base:
                n = min(self.m.u32(counter), 1000)
                raw = self.m.read(base, n * FLOOR_TABLE[2])
                for i in range(n):
                    number = struct.unpack(">H", raw[i * 0x40 + 2:i * 0x40 + 4])[0]
                    rows.setdefault(number, base + i * FLOOR_TABLE[2])
                self._room_rows = rows
        return rows.get(room_id, 0)

    def floor_row(self):
        return self.room_row(self.room())

    def place_name(self, room_id):
        row = self.room_row(room_id)
        name = title_words(self.message(self.m.u32(row + 0x18))) if row else ""
        code = G["ROOMS"].get(room_id)
        if code:
            detail = _colo_room_name(room_id).split(", ", 1)
            if not name:
                return _colo_room_name(room_id)
            if len(detail) == 2 and detail[1] not in ("outside", ""):
                name += ", " + detail[1]
        return name or room_name(room_id)

    def floor_name(self):
        row = self.floor_row()
        if row and self.m.u8(row + 1) == BATTLE_FLOOR_KIND and not self.m.u32(row + 0x18):
            return "Battle"
        return self.place_name(self.room())

    # ---- words in text boxes
    def _string_at(self, ptr):
        if not 0x10000 <= ptr < 0x82000000:
            return None
        try:
            return G["gtext"].utf16_name(self._raw(ptr, 64)) or None
        except Exception:
            return None

    def speaker(self):
        """Who is talking (text code 0x59: the script sets it to the text of their name, or
        to a speech bubble when you don't know them yet), or None."""
        npc = self.m.u16(NPC_SPEAKING)
        name = self.message(npc) if npc else ""
        name = name.replace("\u2031", "").strip(" :")
        return title_words(name) if name else None

    def variable(self, code, depth=0):
        if code == 0x2B:
            return self.trainer_name() or None
        if code == 0x59:
            return self.speaker()
        if code in VAR_FIGHTERS:
            return self._fighter_name(self.m.u32(VAR_FIGHTERS[code]))
        if code in VAR_SIDES:
            obj = self.m.u32(VAR_SIDES[code])
            if not valid(obj):
                return None
            fp = self.m.ptr(obj + 4) or self.m.ptr(obj)
            return "the foe's team" if fp >= FIGHT_FLOOR + 0x14 + FIGHT_SIDE_SIZE else "your team"
        if code in VAR_STRINGS:
            value = self.m.u32(VAR_STRINGS[code])
            if 0x10000 <= value:
                return self._string_at(value)
            return self.message(value) or None if value else None
        if code in VAR_MESSAGES:
            value = self.m.u32(VAR_MESSAGES[code])
            return self.message(value) or None if value else None
        if code in VAR_NUMBERS:
            return str(self.m.u32(VAR_NUMBERS[code]))
        if code in VAR_ITEMS:
            return self.item_name(self.m.u16(VAR_ITEMS[code]))
        if code == 0x39:
            return self.move_name(self.m.u16(VAR_MOVE))
        if code == 0x4E:
            return self.species_name(self.m.u16(VAR_SPECIES))
        return None

    def _fighter_name(self, obj):
        """The name of a Pokemon on the field (a FightOutPokemon), "the foe's" for theirs."""
        if not valid(obj):
            return None
        fp = self.m.ptr(obj + 4) or self.m.ptr(obj)
        if not fp:
            return None
        name = G["gtext"].utf16_name(self.m.read(fp + 4 + 0x4E, 22))
        if not name:
            return None
        foe = fp >= FIGHT_FLOOR + 0x14 + FIGHT_SIDE_SIZE
        return ("the foe's " + name) if foe else name

    def _names_only(self, code):
        if code == 0x2B:
            return self.trainer_name() or None
        if code == 0x59:
            return self.speaker()
        return None

    # ---- the player (not mapped yet in XD: nothing rather than Colosseum's addresses)
    def player_data(self):
        """The Hero in the save data in use: name, then 6 Pokemon, items, money."""
        save = self.m.u32(SAVEDATA_NOW)
        return save + HERO_OFFSET if valid(save) else 0

    def trainer_name(self):
        base = self.player_data()
        name = G["gtext"].utf16_name(self.m.read(base, 22)) if base else ""
        return name or G["gtext"].utf16_name(self.m.read(NAME_BUFFER, 24))

    def partner_name(self):
        return ""

    def _item_row(self, item):
        """The item's row in item_data_prime (0x28 bytes: +6 price, +0x10 name, +0x14 text)."""
        counter = self.m.u32(ITEM_INDEX[0])
        index = self.m.u32(ITEM_INDEX[1])
        if not valid(counter) or not valid(index) or not 0 <= item < self.m.u32(counter):
            return 0
        slot = self.m.u16(index + item * 2)
        counter = self.m.u32(ITEM_PRIME[0])
        base = self.m.u32(ITEM_PRIME[1])
        if not valid(counter) or not valid(base) or slot >= self.m.u32(counter):
            return 0
        return base + slot * 0x28

    def item_name(self, item):
        row = self._item_row(item)
        name = self.message(self.m.u32(row + 0x10)) if row else ""
        return name or G["ITEMS"].get(item, "item %d" % item)

    def item_for_description(self, text):
        table = getattr(self, "_xd_item_texts", None)
        if table is None or (text not in table and len(text) > 12 and text.endswith(".")
                             and G["time"].monotonic() - self._xd_item_texts_at > 5):
            table = {}
            counter = self.m.u32(ITEM_INDEX[0])
            for item in range(1, min(self.m.u32(counter), 600) if valid(counter) else 0):
                row = self._item_row(item)
                if not row:
                    continue
                desc = self.message(self.m.u32(row + 0x14))
                name = self.message(self.m.u32(row + 0x10))
                if desc and name:
                    table.setdefault(desc, (name, self.m.u16(row + 6)))
            self._xd_item_texts = table
            self._xd_item_texts_at = G["time"].monotonic()
        return table.get(text)

    def pocket(self, index):
        """(name, [(item, count)]) of a bag pocket, in the order the bag shows them."""
        name, offset, slots = BAG_POCKETS[index % len(BAG_POCKETS)]
        base = self.player_data()
        out = []
        if base:
            raw = self.m.read(base + offset, slots * 4)
            for i in range(slots):
                item, count = struct.unpack(">HH", raw[i * 4:i * 4 + 4])
                if item:
                    out.append((item, count))
        return name, out

    def move_info(self, move):
        base = self.m.lptr(MOVE_TABLE[1])
        if not base:
            return None
        row = self.m.read(base + move * 0x38, 0x38)
        return {"pp": row[1], "type": row[2], "accuracy": row[4],
                "power": struct.unpack(">h", row[0x18:0x1A])[0]}

    # ---- battles
    def _field_mon(self, obj):
        if not obj:
            return 0
        ref = self.m.ptr(obj)
        if not ref:
            return 0
        addr = ref + 4
        return addr if FIGHT_FLOOR <= addr < FIGHT_FLOOR + FIGHT_FLOOR_SIZE else 0

    def battle_mons(self):
        mons = []
        seen = set()
        for i in range(8):
            obj = self.m.ptr(ON_FIELD + 4 * i)
            addr = self._field_mon(obj)
            if not addr or addr in seen:
                continue
            seen.add(addr)
            mon = parse_pokemon(self.m.read(addr, POKEMON_SIZE))
            if not mon:
                continue
            mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
            self.fill_moves(mon)
            mon["side"] = 0 if addr < FIGHT_FLOOR + 0x14 + FIGHT_SIDE_SIZE else 1
            if mon["side"] == 1:
                mon["shadow"] = bool(mon.get("shadow_id"))   # a trainer's Shadow Pokemon (to snag)
            mon["addr"] = addr
            mon["obj"] = obj
            mons.append(mon)
        mons.sort(key=lambda m: (m["side"], m["addr"]))
        for n, mon in enumerate(mons):
            mon["slot"] = n
        return mons

    def fill_moves(self, mon):
        """What the game shows: one of your Shadow Pokemon knows its Shadow moves in the
        first slots, and its own moves after them show as ???? until its heart opens
        (the first below 4 bars of 5, the next below 2, the next below 1)."""
        shadow = self.shadow_moveset(mon)
        if shadow:
            mon["move_ids"] = shadow
        mon["moves"] = [("????" if mv == LOCKED_MOVE else self.move_name(mv), pp)
                        for mv, pp in mon["move_ids"]]

    def shadow_moveset(self, mon):
        number = mon.get("shadow_id") or 0
        if not 0 < number < 128 or not mon.get("move_ids"):
            return None
        save = self.m.u32(SAVEDATA_NOW)
        if not valid(save):
            return None
        try:
            raw = self.m.read(save + SHADOW_INFO_OFFSET + number * 0x48, 0x28)
        except Exception:
            return None
        pid = struct.unpack(">I", raw[0x1C:0x20])[0]
        if not raw[0] & 0x40 or pid != mon.get("pid"):
            return None                       # not yours: a trainer's
        self.shadow_full_gauge(number)
        base = getattr(self, "_shadow_table", 0)
        if not base:
            return None
        try:
            full = self.m.u16(base + number * 0x18 + 8)
            moves = [m for m in struct.unpack(">4H", self.m.read(base + number * 0x18 + 0xC, 8)) if m]
        except Exception:
            return None
        if not moves:
            return None
        gauge = max(struct.unpack(">i", raw[0x24:0x28])[0], 0)
        mon["heart"] = gauge
        mon["shadow"] = True
        opened = sum(1 for part in (0.8, 0.4, 0.2) if full and gauge < full * part)
        out = [(m, None) for m in moves]
        own = mon["move_ids"]
        for i in range(len(moves), 4):
            if i >= len(own):
                break
            out.append(own[i] if i - len(moves) < opened else (LOCKED_MOVE, None))
        return out

    def is_shadow_move(self, move):
        return move >= 0x163 and self.move_name(move).upper().startswith("SHADOW ")

    def describe_move(self, move, pp):
        if move == LOCKED_MOVE:
            return "????, locked. It comes back as the heart's door opens"
        if move > 0 and self.is_shadow_move(move):
            words = [self.move_name(move), "Shadow move"]
            info = self.move_info(move)
            if info and info["power"] > 1:
                words.append("power %d" % info["power"])
            if info and 0 < info["accuracy"] <= 100:
                words.append("accuracy %d" % info["accuracy"])
            return ", ".join(words)
        return _colo_describe_move(self, move, pp)

    def move_effect(self, move, target):
        if move == LOCKED_MOVE:
            return None
        if move > 0 and self.is_shadow_move(move):
            info = self.move_info(move)
            if info and info["power"] <= 1:
                return None
            return "not very effective" if target.get("shadow") else "super effective"
        return _colo_move_effect(self, move, target)

    def _chooser_from_windows(self, mine):
        """Whose choice boxes are up, from the boxes themselves (menuFight.cpp): the moves'
        data (window +0x68) starts with a pointer to the Pokémon's nickname (its +0x4E);
        FIGHT/ITEM/POKéMON's starts with that nickname itself. None if neither is up."""
        for w in self.windows():
            if w["state"] != 7 or w["closing"] or w["menu"] not in (MOVE_MENU, BATTLE_MENU):
                continue
            obj = self.m.lptr(w["addr"] + 0x68)
            if not obj:
                continue
            try:
                if w["menu"] == MOVE_MENU:
                    ptr = struct.unpack(">I", self._raw(obj, 4))[0]
                    for mon in mine:
                        if ptr == mon["addr"] + 0x4E:
                            return mon
                else:
                    name = _G["gtext"].utf16_name(self._raw(obj, 0x16))
                    same = [mon for mon in mine if name and (mon["nickname"] or "").upper() == name.upper()]
                    if len(same) == 1:
                        return same[0]
            except Exception:
                continue
        return None

    def choosing_mon(self):
        """Yours whose turn it is to choose: read from the choice boxes on screen; failing
        that, the mod's count of the choice boxes in a turn (chooser_index)."""
        mine = [m for m in self.battle_mons() if m["side"] == 0]
        found = self._chooser_from_windows(mine)
        if found:
            self._last_chooser = found["addr"]
            return found
        alive = [m for m in mine if m["hp"]]
        pick = alive or mine
        if not pick:
            return None
        last = getattr(self, "_last_chooser", None)
        for mon in pick:
            if mon["addr"] == last and self.active_window_id() == TARGET_MENU:
                return mon            # (aiming the move just picked)
        return pick[min(getattr(self, "chooser_index", 0), len(pick) - 1)]

    def in_battle(self):
        if any(w["menu"] in BATTLE_WINDOWS for w in self.windows()):
            return True
        row = self.floor_row()
        return bool(row) and self.m.u8(row + 1) == BATTLE_FLOOR_KIND

    def battle_team(self):
        out = []
        for i in range(6):
            addr = BATTLE_TEAM + i * BATTLE_TEAM_STEP + 4
            mon = parse_pokemon(self.m.read(addr, POKEMON_SIZE))
            if not mon:
                break
            mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
            self.fill_moves(mon)
            mon["addr"] = addr
            out.append(mon)
        return out

    def party(self):
        # The bag and party screens are their own room (911) in battles and outside them
        # alike: the battle's copy of the team only counts while a battle is on.
        if self.in_battle() or (self.room() in BATTLE_SCREEN_ROOMS and getattr(self, "fighting", False)):
            team = self.battle_team()
            if team:
                return team
        base = self.player_data()
        mons = []
        for slot in range(6):
            addr = base + PARTY_OFFSET + slot * POKEMON_SIZE
            mon = parse_pokemon(self.m.read(addr, POKEMON_SIZE)) if base else None
            if mon:
                mon["species"] = self.species_name(mon["species_id"]) or mon["species"]
                self.fill_moves(mon)
                mon["addr"] = addr
                mons.append(mon)
        return mons

    def msg_list_label(self, position):
        """A list the port draws from message numbers (the TV's tips): -> u32 ids at
        window+0x6C, how many at +0x70."""
        for w in self.windows():
            if w["menu"] == self.active_window_id() and w["state"] == 7:
                try:
                    lst, count = struct.unpack(">II", self.m.read(w["addr"] + 0x6C, 8))
                    if not 0 < count <= 400 or not 0 <= position < count:
                        return None
                    msg = struct.unpack(">I", self._raw(lst + position * 4, 4))[0]
                except Exception:
                    return None
                text = self.message(msg) if msg else ""
                if not text:
                    return None
                return "%s, %d of %d" % (text, position + 1, count)
        return None

    def inner_doors(self):
        return {}                # only doors that lead to another area

    def interaction_points(self, room_id=None):
        """As Colosseum's, plus XD's stairs and lifts: a walk-in script 6 ("elevator") whose
        second parameter is the area it takes you to, listed as doors to there. Only the
        shared script's functions (group 0x0596) can be doors; the area's own script's
        numbers are moved out of the way (+0x100)."""
        room_id = self.room() if room_id is None else room_id
        rows = getattr(self, "_interactions", None)
        if rows is None:
            rows = self._common_table(G["INTERACTION_TABLE"])
            if rows:
                self._interactions = rows
        out = {}
        groups = {}
        for raw in rows:
            if struct.unpack(">H", raw[2:4])[0] != room_id:
                continue
            region = struct.unpack(">I", raw[4:8])[0]
            group, fn = struct.unpack(">HH", raw[8:12])
            args = struct.unpack(">4I", raw[0x0C:0x1C])
            groups[(raw[0], region)] = group
            if group != COMMON_SCRIPT:
                fn |= 0x100
            out[(raw[0], region)] = (fn, args[0])
            if raw[0] == 2 and fn == STAIRS_FN and 0 < args[1] < 0x300 and (1, region) not in out:
                out[(1, region)] = (DOOR_FNS[0], args[1])
        self._ev_groups = groups
        # Doors the story hasn't opened yet (a door model whose open flag is still off):
        # their way through doesn't go anywhere, so they are left out.
        try:
            shut = self.shut_door_places(room_id)
        except Exception:
            shut = []
        if shut:
            regs = self.regions() if room_id == self.room() else {}

            def centre(region):
                tris = regs.get(("walk", region))
                if not tris:
                    return None
                xs = [v for verts, _ in tris for v in verts[0::3]]
                zs = [v for verts, _ in tris for v in verts[2::3]]
                return sum(xs) / len(xs), sum(zs) / len(zs)

            # A door that opens by itself as you walk up to it (door_open) is shut only
            # until you get there, so it stays.
            opens = [centre(k[1]) for k, v in out.items() if k[0] == 2 and v[0] == DOOR_OPEN_FN]
            shut = [(x, z) for x, z in shut
                    if not any(c and abs(c[0] - x) < 15 and abs(c[1] - z) < 15 for c in opens)]
            for key in [k for k, v in out.items() if k[0] == 1 and v[0] in DOOR_FNS]:
                tris = regs.get(("walk", key[1]))
                if not tris:
                    continue
                xs = [v for verts, _ in tris for v in verts[0::3]]
                zs = [v for verts, _ in tris for v in verts[2::3]]
                cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
                if any(abs(cx - x) < 15 and abs(cz - z) < 15 for x, z in shut):
                    del out[key]
        return out

    def shut_door_places(self, room_id):
        """Where this area's doors are that are still shut: [(x, z)] of their collision."""
        if room_id != self.room():
            return []
        counter = self.m.u32(DOOR_LIST[0])
        base = self.m.u32(DOOR_LIST[1])
        if not valid(counter) or not valid(base):
            return []
        shut = []
        for i in range(min(self.m.u32(counter), 2000)):
            raw = self.m.read(base + i * 0x18, 0x18)
            if struct.unpack(">H", raw[0x0C:0x0E])[0] != room_id:
                continue
            coll = struct.unpack(">h", raw[0x0A:0x0C])[0]
            open_flag = struct.unpack(">H", raw[0x0E:0x10])[0]
            if coll >= 0 and open_flag and not self.flag(open_flag):
                shut.append(coll)
        if not shut:
            return []
        cache = getattr(self, "_rec_centres", None)
        head = self._collision_file()
        if not cache or cache[0] != (room_id, head):
            centres = {}
            recs, count = struct.unpack(">II", self.m.read(head, 8)) if head else (0, 0)
            for i in range(min(count, 512)):
                ptr = struct.unpack(">I", self.m.read(recs + i * 0x40 + 0x28, 4))[0]
                if not valid(ptr):
                    continue
                tris, n = struct.unpack(">II", self.m.read(ptr, 8))
                if not valid(tris) or not n:
                    continue
                pts = [struct.unpack(">9f", self.m.read(tris + t * 0x34, 36)) for t in range(min(n, 16))]
                xs = [v for p in pts for v in p[0::3]]
                zs = [v for p in pts for v in p[2::3]]
                centres[i] = (sum(xs) / len(xs), sum(zs) / len(zs))
            cache = ((room_id, head), centres)
            self._rec_centres = cache
        return [cache[1][c] for c in shut if c in cache[1]]

    def _room_scripts(self):
        """What this area's scripts hold, read once per area from memory:
        {"names": {group: [function names]}, "code": {function index: [the whole numbers
        it loads]} for the area's own script, "people": {home position bytes: (character
        name number, script group, function)}}. The scripts' function tables (FTBL) name
        what each thing and person does; the area's character list gives each person's
        place, their name in the game's list of names (char_name) and their talk script."""
        key = (self.room(), self._collision_file())
        cached = getattr(self, "_room_scan", None)
        if cached and cached[0] == key:
            return cached[1]
        import re
        info = {"names": {COMMON_SCRIPT: [], AREA_SCRIPT: []}, "code": {}, "people": {}}
        try:
            ram = b"".join(self.m.read(a, 0x100000) for a in range(0x80000000, 0x81800000, 0x100000))
        except Exception:
            ram = b""
        tables = []
        for hit in re.finditer(b"FTBL", ram):
            off = hit.start()
            count = struct.unpack(">I", ram[off + 0x10:off + 0x14])[0]
            if not 0 < count < 400:
                continue
            names = []
            for i in range(count):
                entry = off + 0x20 + i * 8
                ptr = struct.unpack(">I", ram[entry + 4:entry + 8])[0]
                if not 0x80000000 <= ptr < 0x81800000:
                    break
                p = ptr - 0x80000000
                names.append(ram[p:p + 48].split(b"\0")[0].decode("latin-1"))
            if len(names) == count:
                tables.append((off, names))
        common = next((t for t in tables if "floor_link" in t[1] and "use_pcbox" in t[1]), None)
        own = [t for t in tables if t is not common and t[1] != (common[1] if common else None)]
        if common:
            info["names"][COMMON_SCRIPT] = common[1]
        if own:
            off, names = own[-1]
            info["names"][AREA_SCRIPT] = names
            # FTBL, then HEAD (each function's first instruction), then CODE.
            try:
                head = off + struct.unpack(">I", ram[off + 4:off + 8])[0]
                code = head + struct.unpack(">I", ram[head + 4:head + 8])[0]
                if ram[head:head + 4] == b"HEAD" and ram[code:code + 4] == b"CODE":
                    words = (struct.unpack(">I", ram[code + 4:code + 8])[0] - 0x20) // 4
                    starts = [struct.unpack(">I", ram[head + 0x20 + 4 * i:head + 0x24 + 4 * i])[0]
                              for i in range(len(names))]
                    ends = sorted(set(starts + [words]))
                    for i, first in enumerate(starts):
                        last = min([e for e in ends if e > first] or [words])
                        body = struct.unpack(">%dI" % (last - first),
                                             ram[code + 0x20 + 4 * first:code + 0x20 + 4 * last])
                        info["code"][i] = [body[j + 1] for j in range(len(body) - 1)
                                           if body[j] >> 16 == 0x0201]
            except Exception:
                pass
        # The area's character list: 0x24 bytes each, the place at +0x18.
        for hit in re.finditer(rb"\xf8.\x00\x03", ram, re.S):
            r = hit.start()
            if r & 3 or ram[r + 0x0C:r + 0x10] != b"\0\0\0\x01":
                continue
            group, fn = struct.unpack(">HH", ram[r + 0x14:r + 0x18])
            if group not in (AREA_SCRIPT, COMMON_SCRIPT):
                continue
            who = struct.unpack(">H", ram[r + 8:r + 10])[0]
            info["people"][ram[r + 0x18:r + 0x24]] = (who, group, fn)
            info.setdefault("order", []).append((who, group, fn))
        self._room_scan = (key, info)
        return info

    def walk_in_things(self):
        """Places that do something when you walk onto them (pushing a white block into the
        lava on Citadark Isle): [("plate", label, (x, y, z), None)]."""
        out = []
        pts = self.interaction_points()
        groups = getattr(self, "_ev_groups", {})
        regs = None
        active = self.active_walk_regions() if FALL_LINKS.get(self.room()) else set()
        for (kind, region), (fn, _param) in pts.items():
            if kind not in (1, 2):
                continue
            grp = groups.get((kind, region))
            names = self.script_functions(grp) if grp is not None else []
            index = fn & 0xFF
            label = WALK_THINGS.get(names[index]) if 0 <= index < len(names) else None
            if not label:
                continue
            if regs is None:
                regs = self.regions()
            tris = regs.get(("walk", region))
            if not tris:
                continue
            xs = [v for verts, _ in tris for v in verts[0::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            ys = [v for verts, _ in tris for v in verts[1::3]]
            x, z = sum(xs) / len(xs), sum(zs) / len(zs)
            try:
                y = self._floor_near(x, z, min(ys), 0.0)
            except Exception:
                y = min(ys)
            if label == "hero_fall":
                # Citadark Isle's sixth floor: a light blue panel you drop through, onto one
                # of the fifth floor's walkway platforms (the one right below)
                from . import cranes
                below = min(cranes.PLATFORMS.values(), key=lambda p: math.hypot(p[1][0] - x, p[1][1] - z))
                out.append(("plate", "light blue panel, drops you onto %s on the fifth floor"
                            % below[0].split(",")[0], (x, y if y is not None else 0.0, z), None))
                continue
            # Where in the area it is (there are several): north-west...
            grid = self.nav()[0]
            if grid is not None:
                x0, z0 = grid.x0 + 40, grid.z0 + 40
                x1, z1 = grid.x0 + grid.w * 3.0 - 40, grid.z0 + grid.h * 3.0 - 40
                fx, fz = (x - x0) / max(x1 - x0, 1), (z - z0) / max(z1 - z0, 1)
                col = 0 if fx < 1 / 3 else (2 if fx > 2 / 3 else 1)
                row = 0 if fz < 1 / 3 else (2 if fz > 2 / 3 else 1)
                label = "%s, %s" % (label, G["_COMPASS"][row][col])
            cools = FALL_LINKS.get(self.room(), {}).get(region)
            if cools is not None:
                if cools not in active:
                    label += ", already pushed"
                else:
                    label += ", " + cools_what(self.room(), region)
            out.append(("plate", label, (x, y, z), None))
        return out

    def block_first(self, pos):
        """For something the lava cuts off: (x, z) of the push spot of the white block that
        cools the way to it, if that block hasn't been pushed yet; else None."""
        links = FALL_LINKS.get(self.room())
        if not links or not pos:
            return None
        opens = [r for r in links if any(math.hypot(pos[0] - x, pos[2] - z) < 25
                                         for x, z in FALL_OPENS_AT.get((self.room(), r), ()))]
        if not opens:
            return None
        active = self.active_walk_regions()
        regs = self.regions()
        for r in opens:
            if links[r] not in active:
                continue                      # pushed already: the way is open
            tris = regs.get(("walk", r))
            if not tris:
                continue
            xs = [v for verts, _ in tris for v in verts[0::3]]
            zs = [v for verts, _ in tris for v in verts[2::3]]
            return sum(xs) / len(xs), sum(zs) / len(zs)
        return None

    def active_walk_regions(self):
        """Walk-in region numbers in collision sections that are switched on now."""
        ccd = self._collision_file()
        count = min(self.m.u32(ccd + 4), 256) if ccd else 0
        if not count:
            return set()
        off = self._section_flags(ccd, count)
        sections = self.m.ptr(ccd)
        out = set()
        for s in range(count):
            if off[s]:
                continue
            raw = self.m.read(sections + s * 0x40, 0x40)
            walk_ptr = struct.unpack(">I", raw[0x2C:0x30])[0]
            if not valid(walk_ptr):
                continue
            n = min(self.m.u32(walk_ptr + 4), 200)
            tris = self.m.ptr(walk_ptr)
            if not tris or not n:
                continue
            data = self.m.read(tris, n * 0x34)
            for t in range(n):
                out.add(struct.unpack(">H", data[t * 0x34 + 50:t * 0x34 + 52])[0])
        return out

    def keep_out_regions(self):
        """Region numbers of walk-in areas that only push you back ("It's too hot to
        approach!" by the lava on Citadark Isle): auto walk goes round them, as walls."""
        out = set()
        pts = self.interaction_points()
        groups = getattr(self, "_ev_groups", {})
        for (kind, region), (fn, _param) in pts.items():
            grp = groups.get((kind, region))
            if grp is None:
                continue
            names = self.script_functions(grp)
            index = fn & 0xFF
            if 0 <= index < len(names) and names[index] in KEEP_OUT_FNS:
                out.add(region)
        return out

    def script_functions(self, group):
        """The names of a script's functions ("use_pcbox"...), from its FTBL in memory:
        the shared script (0x0596) and the area's own (0x0100)."""
        return self._room_scripts()["names"].get(group, [])

    def character_name(self, number):
        """A name from the game's list of character names (char_name), or None."""
        counter = self.m.u32(CHAR_NAMES[0])
        base = self.m.u32(CHAR_NAMES[1])
        if not number or not valid(counter) or not valid(base) or number >= self.m.u32(counter):
            return None
        msg = struct.unpack(">I", self.m.read(base + number * 8 + 4, 4))[0]
        name = self.message(msg).replace("\u2031", "").strip(" :") if msg else ""
        return title_words(name) if name and any(c.isalpha() for c in name) else None

    def talk_side(self, name):
        """The side to talk to this person from, as (x, z), or None for any side."""
        return TALK_SIDES.get((self.room(), (name or "").split(",")[0]))

    def person_name(self, row):
        """A person's name from the area's character list, or from what their talk script
        is called, or None."""
        info = self._room_scripts()
        found = info["people"].get(bytes(row[0x80:0x8C]))
        if not found:
            # Moved by a scene since the area began (its place no longer matches): the
            # character list is in the same order as the people (Chobin after the inventions).
            # Only when that list holds everyone in the area, one each.
            group, pid = struct.unpack(">II", bytes(row[0x14:0x1C]))
            order = info.get("order", [])
            if group and pid < len(order) and len(order) == getattr(self, "_group_counts", {}).get(group):
                found = order[pid]
        if not found:
            return None
        who, group, fn = found
        name = self.character_name(who)
        if name:
            return name
        names = info["names"].get(group, [])
        if 0 <= fn < len(names):
            return talk_script_name(names[fn])
        return None

    def script_door_label(self, region, points):
        """A doorway the area's own script handles ("labo_door_open", "apart_door_open"):
        "door to lab", or None."""
        for kind in (2, 1):
            point = points.get((kind, region))
            if not point:
                continue
            if getattr(self, "_ev_groups", {}).get((kind, region)) != AREA_SCRIPT:
                continue
            names = self.script_functions(AREA_SCRIPT)
            index = point[0] & 0xFF
            if not 0 <= index < len(names):
                continue
            lift = re.match(r"(\w*?)_?elevator_open$", names[index])
            if lift and kind == 2:
                where = {"center": "middle", "leftup": "upper left", "rightup": "upper right",
                         "leftdown": "lower left", "rightdown": "lower right", "left": "left",
                         "right": "right", "up": "far", "down": "near"}.get(lift.group(1), "")
                return ("lift, %s" % where) if where else "lift"
            hit = re.match(r"(\w+?)_door(?:_open)?$", names[index])
            if hit and kind == 2 and hit.group(1) == "auto":
                return "automatic door"
            if hit and kind == 2:
                parts = [w for w in hit.group(1).split("_") if w not in ("open", "check")]
                if parts == ["under"]:
                    return "door to basement"
                words = [SCRIPT_WORDS.get(w, w) for w in parts]
                words = [w for w in words if w.strip()]
                if not words:
                    return None
                if words and words[-1].endswith("'s"):
                    words.append("room")          # "klein" -> "Professor Krane's room"
                return "door to " + " ".join(words)
        return None

    def door_check_of_listed_door(self, region, points):
        point = points.get((3, region))
        if not point or getattr(self, "_ev_groups", {}).get((3, region)) != AREA_SCRIPT:
            return False
        names = self.script_functions(AREA_SCRIPT)
        index = point[0] & 0xFF
        if not 0 <= index < len(names) or not names[index].endswith("_door_check"):
            return False
        base = names[index][:-len("_check")]
        return base + "_open" in names or base in names

    def thing_text_name(self, fn):
        """A thing's name from what it says when checked (its script's messages), or None."""
        values = [v for v in self._room_scripts()["code"].get(fn, []) if 0x100 <= v < 0x100000]
        for value in values:
            # A key's slot ("The ELEVATOR KEY is missing from its slot.") says so before "locked".
            try:
                text = self.message(value) or ""
            except Exception:
                text = ""
            if "missing from its" in text:
                name = G["thing_name_from_text"](text)
                if name:
                    return name
        for value in values:
            if not 0x100 <= value < 0x100000:
                continue
            try:
                text = self.message(value)
            except Exception:
                text = ""
            if (text or "").startswith("The door is locked") or "locked from" in (text or "") \
                    or (text or "").startswith("It's locked"):
                return "locked door"
            name = G["thing_name_from_text"](text) if text else None
            if name and ("," in name or re.search(
                    r"\b(I|I'm|you|your|one|then|very|can|can't|do|nothing|that|is|are|was|"
                    r"basically|there|it|it's|we|they)\b", name, re.I)):
                name = None        # a bit of a sentence, not a thing ("nothing I can do, then")
            if name:
                return name
            hit = re.match(r"(?:Ride|Use|Board) the (.+?)\?$", text or "")
            if hit:
                return hit.group(1).title()          # "Ride the ROBO KYOGRE?"
            if (text or "").startswith("The door is locked") or "locked from" in (text or "") \
                    or (text or "").startswith("It's locked"):
                return "locked door"
        return None

    def object_name(self, room, region, point):
        fn, param = point
        group = getattr(self, "_ev_groups", {}).get((3, region))
        if group in (COMMON_SCRIPT, AREA_SCRIPT) and room == self.room():
            names = self.script_functions(group)
            index = fn & 0xFF
            if 0 <= index < len(names):
                if names[index] in SCRIPT_THINGS:
                    return script_thing_name(names[index], room == 141)
                if names[index].startswith("talk_"):
                    # Someone you talk to across a counter (the Lab's receptionist).
                    who = talk_script_name(names[index])
                    if who:
                        return who + ", across the counter"
                if group == AREA_SCRIPT:
                    name = self.thing_text_name(index)
                    if names[index].startswith("key_"):
                        # A door that needs a key ("key_101_dr_fad"): what's on it, or locked.
                        if name == "locked door" or (name or "").startswith("slot for"):
                            return name
                        return "door with a %s" % name if name else "locked door"
                    if name:
                        return name
                name = script_thing_name(names[index], room == 141)
                if name:
                    return name
        name = _colo_object_name(self, room, region, (fn & 0xFF, param))
        if (not name or name.startswith("object")) and 0x100 <= param < 0x100000:
            text = self.message(param) or ""
            for pattern, words in TEXT_THINGS:
                if re.search(pattern, text, re.I):
                    return words
        return name

    def world_map_place(self):
        """On the world map: the highlighted place's name and what the map says of it."""
        if self.active_window_id() != WORLD_MAP_MENU:
            return None
        obj = self.m.u32(WORLD_MAP)
        try:
            st = struct.unpack(">I", self._raw(obj + 8, 4))[0] if obj else 0
            sr = self._raw(st, 0x38) if st else b""
        except Exception:
            return ""
        if len(sr) < 0x38:
            return ""
        push, now = sr[0], struct.unpack(">i", sr[0x30:0x34])[0]
        shown = struct.unpack(">h", self.m.read(WORLD_MAP_SHOWN, 2))[0]
        if not 0 <= now < max(shown, 1) <= 30:
            return ""
        idx = struct.unpack(">h", self.m.read(WORLD_MAP_INDEX + now * 2, 2))[0]
        base = self.m.u32(WORLD_MAP_DATA[1])
        if not valid(base):
            return ""
        row = self.m.read(base + idx * 0x24, 0x24)
        floor, msg = struct.unpack(">II", row[0x1C:0x24])
        place = self.place_name(floor).split(", ")[0]
        if push:
            text = self.message(msg) if msg else ""
        else:
            # Which description: one more for each part of the story passed (GetInfoLevel).
            mbase = self.m.u32(WORLD_MAP_TEXTS[1])
            mcount = self.m.u32(self.m.u32(WORLD_MAP_TEXTS[0]))
            etc = self.m.u32(FLAG_ETC)
            story = self.flag(STORY_FLAG) or 0
            level = 0
            for i in range(min(mcount, 64)):
                need_at = struct.unpack(">i", self.m.read(mbase + i * 0x4C, 4))[0]
                if need_at and story >= self.m.u32(etc + need_at * 0x20 + 8):
                    level += 1
            level = max(level - 1, 0)
            text = self.message(self.m.u32(mbase + level * 0x4C + 4 + idx * 4))
            if text and text.upper().startswith(place.upper()):
                text = text[len(place):].strip()
            if text and re.match(r"^[A-Z][\w.' ]{1,20}: ", text):
                # In a scene the map's text box holds someone's line: the place, then the line.
                return "%s. %s." % (place, text.rstrip(". "))
        if text and text.upper().startswith("POKé SPOT".upper()) and "SPOT" not in place.upper():
            # ("ROCK Poké SPOT" with the line break after it: the name goes on to there)
            place, text = place + " " + text[:9], text[9:].strip()
        words = "%s. %s" % (place, text.rstrip(". ")) if text else place
        try:
            data = self.m.u32(UNDERTAKER_DATA)
            if valid(data) and floor and self.flag(self.m.u32(data + 0x18)) == floor:
                words += ". Miror B. is here"
        except Exception:
            pass
        return "%s, %d of %d" % (words, now + 1, shown) if shown > 1 else words

    def _save(self):
        save = self.m.u32(SAVEDATA_NOW)
        return save if valid(save) else 0

    def screen_texts(self, lo=0x80930000, size=0x20000):
        """The game's own text labels on screen: (message, x, y), from its text sprites
        (each: the draw routine 0x80038FAC, then the message, then x, y, width, height)."""
        try:
            data = self.m.read(lo, size)
        except Exception:
            return []
        out = []
        mark = struct.pack(">I", 0x80038FAC)
        i = data.find(mark)
        while 0 <= i < len(data) - 12:
            if i % 4 == 0:
                msg, x, y = struct.unpack(">IHH", data[i + 4:i + 12])
                if 0 < msg < 0x100000:
                    out.append((msg, x, y))
            i = data.find(mark, i + 1)
        return out

    def pda_entries(self):
        """The PDA menu's entries in order, as the game draws them (Shadow Monitor joins the
        list part way through the story)."""
        known = {}
        for msg, x, y in self.screen_texts():
            text = self.message(msg)
            if text in PDA_HELP and 0x140 <= x < 0x200:
                known[y] = text
        return [known[y] for y in sorted(known)]

    def pda_label(self, position):
        """The PDA's menu; on opening, your trainer card first (shown beside it)."""
        names = []
        try:
            for item, raw in self._menu_walk(PDA_MENU):
                if item in PDA_ITEMS and raw[0] & 0x80:
                    name = PDA_ITEMS[item]
                    names.append("%s. %s" % (name, PDA_HELP[name]) if name in PDA_HELP else name)
        except Exception:
            names = []
        if not names:
            entries = self.pda_entries()
            names = ["%s. %s" % (n, PDA_HELP[n]) for n in entries] + ["Cancel"]
        now = G["time"].monotonic()
        fresh = now - getattr(self, "_pda_at", -99) > 3
        self._pda_at = now
        words = names[position] if 0 <= position < len(names) else None
        if fresh and words:
            base = self.player_data()
            if base:
                money, coupons = struct.unpack(">ii", self.m.read(base + 0x8E4, 8))
                tid = self.m.u32(base + 0x2C) & 0xFFFF
                words = ("PDA. %s, ID number %d, %d Pokémon Dollars, %d Poké Coupons. %s"
                         % (self.trainer_name(), tid, money, coupons, words))
        return words

    def spot_monitor_words(self):
        """What the Spot Monitor shows: for each Poké Spot found, whether a wild Pokémon has
        come (the game doesn't show which) and how many Poké Snacks are left."""
        count_at, data = self.m.u32(ESABA_DATA[0]), self.m.u32(ESABA_DATA[1])
        if not valid(count_at) or not valid(data):
            return None
        count = min(self.m.u32(count_at), 3)
        base = self.m.u32(WORLD_MAP_DATA[1])
        out = []
        for place in range(count):
            if valid(base):
                found = self.flag(self.m.u32(base + (0xF + place) * 0x24 + 4))
                if not found:
                    continue
            flag_num, _, _, flag_id = struct.unpack(">4I", self.m.read(data + place * 0x1C, 16))
            snacks, mon = self.flag(flag_num) or 0, self.flag(flag_id) or 0
            name = (self.message(SPOT_NAME_MSGS[place]) or ("Poké Spot %d" % (place + 1))).strip()
            if "SPOT" not in name.upper():
                name += " Poké Spot"
            left = "%d Poké Snack%s left" % (snacks, "" if snacks == 1 else "s")
            if mon:
                state = "a wild Pokémon is there, " + left
            elif snacks:
                state = "nothing there yet, " + left
            else:
                state = "no Poké Snacks, nothing will come"
            out.append("%s: %s" % (title_words(name) if name.isupper() else name, state))
        miror = self.miror_b_words()
        if not out:
            return "Spot Monitor. No Poké Spots found yet.%s" % (" " + miror if miror else "")
        return "Spot Monitor. %s.%s B to go back." % (". ".join(out), " " + miror if miror else "")

    def spot_monitor_label(self, position):
        return self.spot_monitor_words()

    def miror_b_place(self):
        """Where Miror B. is waiting now (an area's name), or None."""
        data = self.m.u32(UNDERTAKER_DATA)
        if not valid(data):
            return None
        area = self.flag(self.m.u32(data + 0x18))
        if not area:
            return None
        name = self.place_name(area).split(", ")[0] or "somewhere"
        if area in (90, 91, 92) and "SPOT" not in name.upper():
            name += " Poké Spot"
        return name

    def miror_b_words(self):
        place = self.miror_b_place()
        if not place:
            return None
        return ("Miror B. is at the %s." if "Spot" in place else "Miror B. is in %s.") % place

    def page_after(self, msg_id):
        """Words to say after a page of a message: where Miror B. turned up."""
        if msg_id == MIROR_B_MSG:
            return self.miror_b_words()
        return None

    def mail_list_label(self, position):
        save = self._save()
        if not save:
            return None
        box = save + MAILBOX_OFFSET
        count = self.m.u16(box + 0x40)
        if not 0 <= position < count:
            return "Cancel" if position == count else None
        # The Mailbox lists them sorted (newest first), from its own list while it is open.
        order = []
        sort = self.m.u32(MAIL_SORT)
        if valid(sort):
            order = list(struct.unpack(">%dH" % count, self.m.read(sort, count * 2)))
        mine = [self.m.u16(box + i * 2) for i in range(count)]
        if sorted(order) != sorted(mine):
            order = mine[::-1]
        mail = order[position]
        base = self.m.u32(MAIL_DATA[1])
        if not valid(base):
            return None
        sender, subject = struct.unpack(">II", self.m.read(base + mail * 0x14, 8))
        return "%s, from %s, %d of %d" % (self.message(subject), title_words(self.message(sender)),
                                         position + 1, count)

    def _memo_species(self):
        save = self._save()
        if not save:
            return 0, 0, 0
        count = self.m.u16(save + MEMO_OFFSET)
        top, pos = struct.unpack(">hh", self.m.read(CURSOR_TABLE + MEMO_CURSOR * 4, 4))
        index = top + pos
        if not 0 <= index < count:
            return 0, index, count
        species = 0
        obj = self.m.u32(MEMO_LIST)
        try:
            sort = struct.unpack(">I", self._raw(obj + 0x3C, 4))[0] if obj else 0
            if sort:
                species = struct.unpack(">H", self._raw(sort + index * 2, 2))[0]
        except Exception:
            species = 0
        if not species:
            species = self.m.u16(save + MEMO_OFFSET + 4 + index * 12)
        return species & 0x3FFF, index, count

    def memo_view_label(self, position):
        return self.memo_detail_label(2)

    def memo_matchup_label(self, position):
        return self.memo_detail_label(3)

    def memo_detail_label(self, position):
        """A Pokémon's page in the Strategy Memo: its tabs Details, View, Size, Matchup."""
        species, index, count = self._memo_species()
        if not species:
            return None
        name = self.species_name(species)
        types = self.species_types(species)
        if position == 0:
            row = self.m.u32(SPECIES_TABLE[1]) + species * SPECIES_TABLE[2]
            height, weight = struct.unpack(">HH", self.m.read(row + 8, 4))
            kind = title_words(self.message(self.m.u32(row + 0x1C)))
            inches = round(height * 3.937)
            words = ["Details. %s, the %s Pokémon." % (name, kind) if kind else "Details. %s." % name]
            if types:
                words.append(" and ".join(types) + " type.")
            abilities = self.species_abilities(species)
            if abilities and abilities[0] < len(G["ABILITIES"]):
                words.append("Ability %s." % " or ".join(G["ABILITIES"][a] for a in abilities
                                                       if a < len(G["ABILITIES"])))
            words.append("Height %d feet %d inches, weight %.1f pounds." % (
                inches // 12, inches % 12, weight * 0.220462))
            return " ".join(words)
        if position in (1, 2):
            row = self.m.u32(SPECIES_TABLE[1]) + species * SPECIES_TABLE[2]
            height, weight = struct.unpack(">HH", self.m.read(row + 8, 4))
            inches = round(height * 3.937)
            return ("View and size. %s shown beside you, to turn, zoom and compare. Height %d feet "
                    "%d inches, weight %.1f pounds." % (name, inches // 12, inches % 12,
                                                        weight * 0.220462))
        if position == 3:
            weak, resist, immune = [], [], []
            for attack, hits in G["_CHART"].items():
                mult = 1.0
                for t in types:
                    mult *= hits.get(t, 1)
                if mult == 0:
                    immune.append(attack)
                elif mult > 1:
                    weak.append(attack + (" (four times)" if mult >= 4 else ""))
                elif mult < 1:
                    resist.append(attack)
            words = ["Matchup."]
            if weak:
                words.append("Weak to %s." % ", ".join(weak))
            if resist:
                words.append("Resists %s." % ", ".join(resist))
            if immune:
                words.append("No effect from %s." % ", ".join(immune))
            return " ".join(words)
        return None

    def forgetting(self):
        """Picking a move to forget for a new one (the summary's moves, with a highlight)."""
        if self.active_window_id() != SUMMARY_MENU:
            return False
        if G["time"].monotonic() - getattr(self, "learning_at", -999) < 600:
            return True
        # Opened by the game itself, not from the party screen (which stays open under it).
        return not any(w["menu"] == PARTY_MENU for w in self.windows())

    def forget_label(self):
        try:
            mon = parse_pokemon(self.m.read(self.m.u32(FORGET_MON_XD), POKEMON_SIZE))
        except Exception:
            mon = None
        if not mon:
            return None
        row = self.m.u8(FORGET_ROW_XD)
        moves = mon["move_ids"]
        new_id = self.m.u16(FORGET_NEW_XD)
        new = self.move_name(new_id) if 0 < new_id < MOVE_LIMIT else getattr(self, "learning_move", "")
        if 0 <= row < len(moves):
            move, pp = moves[row]
            words = self.describe_move(move, pp)
        elif row == len(moves) and new:
            move = new_id if 0 < new_id < MOVE_LIMIT else self.move_by_name(new)
            words = "%s, the new move" % new
            info = self.move_info(move) if move else None
            if info:
                words = ("The new move, %s. Pick it to not learn it and keep your old moves"
                         % self.describe_move(move, info["pp"]))
        else:
            return None
        text = self.move_text(move)
        if text:
            words += ". " + text
        words += ", %d of %d" % (row + 1, len(moves) + 1)
        if getattr(self, "_forget_told", None) != getattr(self, "learning_at", None):
            self._forget_told = getattr(self, "learning_at", None)
            words = ("Pick a move to forget, to make room for %s. Up and down, then A. %s"
                     % (new or "the new move", words))
        return words

    def move_text(self, move):
        base = self.m.lptr(MOVE_TABLE[1])
        if not base or not move:
            return ""
        return self.message(self.m.u32(base + move * 0x38 + 0x2C))

    def move_by_name(self, name):
        names = getattr(self, "_move_names", None)
        if names is None:
            names = self._move_names = {}
            for mv in range(1, MOVE_LIMIT):
                n = self.move_name(mv)
                if n:
                    names.setdefault(n.upper(), mv)
        return names.get(name.upper(), 0)

    def menu_key_extra(self, window):
        if window["menu"] in (BATTLE_MENU, MOVE_MENU):
            # B goes back to the one before's choices in the same box: say them again.
            mine = [m for m in self.battle_mons() if m["side"] == 0]
            found = self._chooser_from_windows(mine)
            return found["addr"] if found else None
        if window["menu"] == PC_STORAGE_MENU_XD:
            # The cursor slides from square to square: only once it has stopped.
            raw = self.m.read(PC_CURSOR_XY, 8) + bytes([self.m.u8(PC_BOX_NOW)])
            if self.relive_edit_open():
                raw += bytes([(self.relive_set_index() or 0) & 0xFF])
            else:
                self._relive_said_set = None
            if raw == getattr(self, "_pc_raw", None):
                self._pc_still = raw
            self._pc_raw = raw
            return getattr(self, "_pc_still", raw)
        if window["menu"] == SUMMARY_MENU and self.forgetting():
            return self.m.u8(FORGET_ROW_XD)
        if window["menu"] in (MEMO_LIST_MENU_XD, MEMO_DETAIL_MENU_XD, MEMO_VIEW_MENU_XD,
                              MEMO_MATCHUP_MENU_XD):
            return self.m.read(CURSOR_TABLE + MEMO_CURSOR * 4, 4)
        return None

    def memo_list_label(self, position):
        """The Strategy Memo's list: the Pokémon met, in the order the list shows them."""
        save = self._save()
        if not save:
            return None
        count = self.m.u16(save + MEMO_OFFSET)
        top, pos = struct.unpack(">hh", self.m.read(CURSOR_TABLE + MEMO_CURSOR * 4, 4))
        index = top + pos
        if not 0 <= index < count:
            return None
        species = 0
        obj = self.m.u32(MEMO_LIST)
        try:
            sort = struct.unpack(">I", self._raw(obj + 0x3C, 4))[0] if obj else 0
            if sort:
                species = struct.unpack(">H", self._raw(sort + index * 2, 2))[0]
        except Exception:
            species = 0
        if not species:
            species = self.m.u16(save + MEMO_OFFSET + 4 + index * 12)
        species &= 0x3FFF
        name = self.species_name(species) or "Pokémon %d" % species
        types = self.species_types(species)
        kind = (", " + " and ".join(types) + " type") if types else ""
        return "%s%s, %d of %d" % (name, kind, index + 1, count)

    def port_settings(self, host):
        """The port's Settings screen (host/settingsmenu.c): its statics in xd.exe's .bss
        (found by watching them change): open_, page and sel[page]. The rows are the
        port's own (host/settings.c); their values as the launcher started the game."""
        try:
            secs = host._writable_sections()
            bss = max(secs, key=lambda s: s[1])[0] if secs else 0
            if not bss:
                return None
            is_open = struct.unpack("<i", host.proc.raw(bss + PORT_SET_OPEN, 4))[0]
            if is_open != 1:
                return None
            page = struct.unpack("<i", host.proc.raw(bss + PORT_SET_PAGE, 4))[0]
            if not 0 <= page < len(PORT_PAGES):
                return None
            row = struct.unpack("<i", host.proc.raw(bss + PORT_SET_SEL + page * 4, 4))[0]
        except Exception:
            return None
        prefs = _launcher_settings()
        rows = [r for r in PORT_ROWS[page] if not r[3] or r[3](prefs)]
        if not 0 <= row < len(rows):
            return PORT_PAGES[page], row, len(rows), "row %d" % (row + 1), "", ""
        sid, label, hint, _ = rows[row]
        value = _setting_value(sid, prefs)
        return PORT_PAGES[page], row, len(rows), label, value, hint

    def pause_label(self, position):
        """The Start menu: its rows as drawn (the port adds one the menu data doesn't have)."""
        act = self.active_window_id()
        win = self._active_window(act) if act in PAUSE_MENU_IDS else 0
        texts = self.window_texts(win) if win else []
        rows = sorted(texts, key=lambda t: (t[2], t[1]))
        if 0 <= position < len(rows):
            return rows[position][0]
        return None

    def question_label(self, position):
        win = self._active_window(QUESTION_MENU)
        question = ""
        if win:
            for text in self.window_texts(win):
                if text[0].rstrip().endswith("?"):
                    question = text[0].strip()
                    break
        answer = {0: "No", 1: "Yes"}.get(position)
        if answer is None:
            return None
        if question and question.upper() == "GIVE IN?":
            question = "Give in?"
        return "%s %s" % (question, answer) if question and position == 0 else answer

    def party_slot_label(self, position):
        mons = self.party()
        if 0 <= position < len(mons):
            mon = mons[position]
            words = "%s, level %d, %d of %d HP" % (mon["nickname"] or mon["species"],
                                                   mon["level"], mon["hp"], mon["max_hp"])
            if mon["hp"] == 0:
                words += ", fainted"
            if mon.get("item_id"):
                words += ", holding " + self.item_name(mon["item_id"])
            return words
        if position == len(mons) or position == 6:
            return "Cancel"
        return None

    def summary_mon(self):
        return None

    def summary_label(self, page):
        if self.forgetting():
            words = self.forget_label()
            if words:
                return words
        mons = self.party()
        pos = getattr(self, "party_position", 0)
        if not 0 <= pos < len(mons):
            return None
        mon = mons[pos]
        raw = self.m.read(mon["addr"], POKEMON_SIZE)
        name = mon["nickname"] or mon["species"]
        if page == 0:
            words = ["Info. %s, level %d" % (name, mon["level"])]
            types = self.species_types(mon["species_id"])
            if types:
                words.append(" and ".join(types) + " type")
            ot = G["gtext"].utf16_name(raw[0x38:0x4E])
            if ot:
                words.append("Original trainer %s, ID number %d" % (
                    ot, struct.unpack(">I", raw[0x24:0x28])[0] & 0xFFFF))
            words.append("Holding " + mon["item"] if mon["item"] else "Holding nothing")
            words.append("%s nature" % G["NATURES"][mon["pid"] % 25])
            abilities = self.species_abilities(mon["species_id"])
            if abilities:
                ability = abilities[1 if (raw[0x1D] & 0x40 and len(abilities) > 1) else 0]
                if ability < len(G["ABILITIES"]):
                    words.append("Ability " + G["ABILITIES"][ability])
            return ". ".join(words) + "."
        if page == 1:
            stats = mon["stats"]
            return ("Stats. HP %d of %d. Attack %d, Defense %d, Special Attack %d, "
                    "Special Defense %d, Speed %d." % ((mon["hp"],) + tuple(stats)))
        if page == 2:
            moves = [self.describe_move(mv, pp) for mv, pp in mon["move_ids"]]
            return "Moves. " + ". ".join(moves) + "." if moves else "Moves. None."
        if page == 3:
            return "Ribbons."
        return None

    def text_list_label(self, position):
        """A small list box whose entries are the game's own text: the box's object (+0x68)
        points to (entries, count), each entry 0xC bytes starting with its message id."""
        act = self.active_window_id()
        win = self._active_window(act)
        addr = win["addr"] if isinstance(win, dict) else win
        obj = self.m.u32(addr + 0x68) if addr else 0
        if not obj:
            return None
        entries, count = self.m.u32(obj), self.m.u32(obj + 4)
        if not entries or not 0 < count <= 12 or not 0 <= position < count:
            return None
        text = self.message(self.m.u32(entries + position * 0xC))
        if not text:
            return None
        return "%s, %d of %d" % (text.strip().capitalize() if text.isupper() else text.strip(),
                                 position + 1, count)

    # ---- using a thing from the bag on a Pokemon
    # The box that says what happened is drawn by the port itself from a template (its
    # text task holds message 0x4289, a layout, not the words), so it is worked out here.

    def use_snapshot(self, position):
        """The highlighted Pokemon (party screen) and the thing being used, before A."""
        mons = self.party()
        if not 0 <= position < len(mons):
            return None
        mon = mons[position]
        bag = self.bag(under=True)
        item = bag[1][bag[2]][0] if bag else 0
        return {"pos": position, "name": mon["nickname"] or mon["species"], "hp": mon["hp"],
                "max_hp": mon["max_hp"], "level": mon["level"],
                "pp": [pp for _, pp in mon["move_ids"]], "raw": self.m.read(mon["addr"], POKEMON_SIZE),
                "shadow": bool(mon.get("shadow")), "item": item, "pid": mon["pid"]}

    def use_result(self, snap):
        mons = [m for m in self.party() if m["pid"] == snap["pid"]]
        if not mons:
            return None
        mon = mons[0]
        name = snap["name"]
        if mon["hp"] > snap["hp"]:
            return "%s's HP was restored by %d points. %d of %d HP." % (
                name, mon["hp"] - snap["hp"], mon["hp"], mon["max_hp"])
        if mon["level"] > snap["level"]:
            return "%s grew to level %d." % (name, mon["level"])
        pp = [p for _, p in mon["move_ids"]]
        if any((a or 0) > (b or 0) for a, b in zip(pp, snap["pp"])):
            return "%s's PP was restored." % name
        if self.m.read(mon["addr"], POKEMON_SIZE) != snap["raw"]:
            what = self.item_name(snap["item"]) if snap["item"] else "It"
            return "%s worked on %s." % (what, name)
        item = self.item_name(snap["item"]).upper() if snap["item"] else ""
        if snap["shadow"] and any(w in item for w in NOT_ON_SHADOW):
            return "It can't be used on a SHADOW Pokémon!"
        return "It's meaningless to use that item."

    def shadow_full_gauge(self, number):
        base = getattr(self, "_shadow_table", None)
        if base is None:
            base = 0
            for lo in range(0x80800000, 0x80C00000, 0x100000):
                try:
                    data = self.m.read(lo, 0x100000)
                except Exception:
                    continue
                i = data.find(SHADOW_TABLE_MARK)
                if i >= 0:
                    base = lo + i - 0x18
                    break
            self._shadow_table = base
        if not base:
            return 0
        try:
            return self.m.u16(base + number * 0x18 + 8)
        except Exception:
            return 0

    def shadow_rows(self):
        """Your Shadow Pokemon (snagged, not yet purified): name, heart gauge, where."""
        save = self.m.u32(SAVEDATA_NOW)
        if not valid(save):
            return []
        party = {m["pid"]: m for m in self.party()}
        boxed = {}
        boxes = self.m.read(save + PC_BOXES, 0x170C * 8)
        for b in range(8):
            for i in range(30):
                at = b * 0x170C + 0x14 + i * POKEMON_SIZE
                mon = parse_pokemon(boxes[at:at + POKEMON_SIZE])
                if mon:
                    boxed[mon["pid"]] = (b, mon)
        chamber = {}
        try:
            for i, st in enumerate(self.relive_sets()):
                for mon in ([st["shadow"]] if st["shadow"] else []) + st["regular"]:
                    chamber[mon["pid"]] = ("Purify Chamber SET %d" % (i + 1), mon)
        except Exception:
            pass
        rows = []
        raw_all = self.m.read(save + SHADOW_INFO_OFFSET, 0x48 * 128)
        for number in range(1, 128):
            raw = raw_all[number * 0x48:number * 0x48 + 0x28]
            species, pid = struct.unpack(">HI", raw[0x1A:0x20])
            if not raw[0] & 0x40 or not species or not pid:
                continue
            mon = party.get(pid)
            box = boxed.get(pid)
            if box is None and pid in chamber:
                box = chamber[pid]
            if mon is None and box is None:
                continue             # not yours (it fled, or was never snagged)
            if not (mon if mon is not None else box[1]).get("shadow_id"):
                continue             # purified
            gauge = struct.unpack(">i", raw[0x24:0x28])[0]
            who = mon if mon is not None else box[1]
            name = who["nickname"] or self.species_name(species) or who["species"]
            rows.append({"number": number, "name": name, "gauge": max(gauge, 0),
                         "full": self.shadow_full_gauge(number),
                         "where": "Party" if mon is not None else (
                             box[0] if isinstance(box[0], str) else "PC box %d" % (box[0] + 1))})
        column = getattr(self, "sort_column", 0)
        if column == 1:
            rows.sort(key=lambda r: (r["gauge"] / r["full"]) if r["full"] else r["gauge"])
        elif column == 2:
            rows.sort(key=lambda r: r["where"] != "Party")
        else:
            rows.sort(key=lambda r: r["name"])
        return rows

    def shadow_monitor_label(self, position):
        rows = self.shadow_rows()
        if not 0 <= position < len(rows):
            return None
        r = rows[position]
        if r["gauge"] <= 0:
            heart = "heart open, ready to purify at the Relic Stone"
        elif r["full"]:
            left = -(-r["gauge"] * 5 // r["full"])
            heart = "heart gauge %d of 5 bars left, %d percent" % (
                left, max(1, round(r["gauge"] * 100 / r["full"])))
        else:
            heart = "heart gauge %d left" % r["gauge"]
        where = "in your party" if r["where"] == "Party" else "in " + r["where"]
        words = "%s, %s, %s, %d of %d" % (r["name"], heart, where, position + 1, len(rows))
        now = G["time"].monotonic()
        if now - getattr(self, "_monitor_at", -99) > 3:
            words = ("Shadow Monitor, %d Shadow Pokémon, sorted by %s. L and R change the sort. %s"
                     % (len(rows), self.SORT_COLUMNS[getattr(self, "sort_column", 0)], words))
        self._monitor_at = now
        return words

    def hud_words(self, window):
        if window == MAIL_SIGN:
            return "New e-mail. Press A to read it; you can't move until you do."
        if window == RADAR_SIGN:
            return ("The Miror Radar is flashing. Press A to hear where Miror B. is; "
                    "you can't move until you do.")
        return None

    def pc_menu_label(self, position):
        entries = ["Pokémon Storage", "Item Storage", "Exit"]
        # Once the Purify Chamber is built the PC has a fourth row (a menu of its own, 123):
        # take the rows as drawn.
        for menu in (PC_MENU_XD, PC_MENU4_XD):
            addr = self._active_window(menu)
            if addr:
                try:
                    texts = [t[0] for t in self.window_texts(addr) if not t[0].rstrip().endswith("?")]
                except Exception:
                    texts = []
                if len(texts) >= 3:
                    names = {"POKéMON STORAGE": "Pokémon Storage", "POKÉMON STORAGE": "Pokémon Storage"}
                    entries = [names.get(t.upper(), t.title().replace("Pokémon", "Pokémon")) for t in texts]
                break
        if not 0 <= position < len(entries):
            return None
        words = "%s, %d of %d" % (entries[position], position + 1, len(entries))
        if G["time"].monotonic() - getattr(self, "_pc_menu_at", -99) > 3 and position == 0:
            words = "PC. Access which system? " + words
        self._pc_menu_at = G["time"].monotonic()
        return words

    # ---- the Purify Chamber

    def relive_sets(self):
        """The nine SETS: [{"shadow": Pokemon or None, "regular": [Pokemon...]}]."""
        save = self.m.u32(SAVEDATA_NOW)
        if not valid(save):
            return []
        data = self.m.read(save + RELIVE_OFFSET, RELIVE_SET * 9)
        out = []
        for i in range(9):
            raw = data[i * RELIVE_SET:(i + 1) * RELIVE_SET]
            regular = []
            for k in range(4):
                mon = parse_pokemon(raw[k * POKEMON_SIZE:(k + 1) * POKEMON_SIZE])
                if not mon:
                    break
                regular.append(mon)
            out.append({"shadow": parse_pokemon(raw[4 * POKEMON_SIZE:5 * POKEMON_SIZE]),
                        "regular": regular})
        return out

    def relive_mon_words(self, mon):
        species = self.species_name(mon["species_id"]) or mon["species"]
        name = mon["nickname"] or species
        words = name if name.upper() == species.upper() else "%s the %s" % (name, species)
        words += ", level %d" % mon["level"]
        types = self.species_types(mon["species_id"])
        if types:
            words += ", " + " and ".join(types) + " type"
        heart = self.relive_heart_words(mon)
        if heart:
            words += ", " + heart
        return words

    def relive_heart_words(self, mon):
        number = mon.get("shadow_id")
        save = self.m.u32(SAVEDATA_NOW)
        if not number or not valid(save):
            return ""
        try:
            raw = self.m.read(save + SHADOW_INFO_OFFSET + number * 0x48, 0x28)
        except Exception:
            return ""
        if not raw[0] & 0x40 or struct.unpack(">I", raw[0x1C:0x20])[0] != mon["pid"]:
            return ""                   # (purified: 0x80 instead of 0x40)
        gauge = max(struct.unpack(">i", raw[0x24:0x28])[0], 0)
        full = self.shadow_full_gauge(number)
        if gauge <= 0:
            return "Shadow Pokémon, heart open, ready for its purification ceremony"
        if full:
            return "Shadow Pokémon, heart gauge %d of 5 bars left" % -(-gauge * 5 // full)
        return "Shadow Pokémon"

    def relive_set_words(self, index, sets=None):
        sets = sets if sets is not None else self.relive_sets()
        if not 0 <= index < len(sets):
            return ""
        st = sets[index]
        words = ["SET %d of 9" % (index + 1)]
        if not st["shadow"] and not st["regular"]:
            return words[0] + ", empty"
        words.append("Shadow Pokémon in the middle: %s" % (
            self.relive_mon_words(st["shadow"]) if st["shadow"] else "none"))
        if st["regular"]:
            words.append("Round it: " + "; ".join(self.relive_mon_words(m) for m in st["regular"]))
        else:
            words.append("no regular Pokémon round it, so it isn't purifying")
        return ". ".join(words)

    def relive_set_index(self):
        """The SET chosen: the hologram's (stageNo, the SET it shows, then stageCur, the one
        picked with L and R, then a pointer to the shown one) or the edit screen's (stageIndex,
        then a pointer to it). None when neither is up."""
        obj = self.m.u32(HOLOGRAM_PTR)
        save = self.m.u32(SAVEDATA_NOW)
        if not valid(obj) or not valid(save):
            return None
        hall = save + RELIVE_OFFSET
        try:
            shown, cur, ptr = struct.unpack(">iII", self.m.read(obj + 0x338, 12))
        except Exception:
            return None
        if self.relive_hologram_open():
            if 0 <= shown < 9 and 0 <= cur < 9 and ptr == hall + shown * RELIVE_SET:
                return cur
            return None
        if 0 <= shown < 9 and cur == hall + shown * RELIVE_SET:
            return shown
        return None

    def relive_hologram_open(self):
        """The hologram is up: its own window 0xD0 (menuHologram.cpp's localWindowTable)."""
        try:
            return any(w["menu"] == 0xD0 for w in self.windows())
        except Exception:
            return False

    def relive_edit_open(self):
        """The edit screen is up: its own windows (menuReliveHall.cpp's localWindowTable: 0x67,
        0x71, 0x72, 0x88, 0x76, 0xCF, 0xE3) are open; the PC's screen from it has none of them."""
        try:
            return any(w["menu"] == 0xCF for w in self.windows())
        except Exception:
            return False

    def relive_edit_label(self, x, y):
        words = self._relive_edit_label(x, y)
        if not words:
            return words
        index = self.relive_set_index()
        if index is not None and index != getattr(self, "_relive_said_set", None):
            # The SET is said as the edit screen opens and as L and R change it.
            self._relive_said_set = index
            words = "Editing %s. %s" % (self.relive_set_words(index), words)
        return words

    def _relive_edit_label(self, x, y):
        """The edit screen's cursor (it shares the PC's cursor): the buttons at the bottom, the
        Shadow Pokemon's place in the middle and the places round it. None when the PC's own
        screen is up (from PC/PARTY Pokemon)."""
        x += 28                         # (the cursor's picture sits 28 left of the place it marks)
        def near(p, d=8):
            return abs(x - p[0]) <= d and abs(y - p[1]) <= d
        cx, cy = RELIVE_CENTRE
        if not self.relive_edit_open():
            return None                 # the PC's own screen (from PC/PARTY Pokemon)
        if near(RELIVE_PC_BUTTON):
            return "PC/PARTY Pokémon: A to pick a Pokémon from your PC or party to place on this SET"
        if near(RELIVE_BACK_BUTTON):
            return "BACK: back to the hologram" if self.room() == RELIVE_ROOM else "BACK: back to the PC"
        index = self.relive_set_index()
        if index is None:
            index = getattr(self, "_relive_last_set", 0)
        sets = self.relive_sets()
        st = sets[index] if 0 <= index < len(sets) else {"shadow": None, "regular": []}
        if near(RELIVE_CENTRE):
            if st["shadow"]:
                return "Middle, the Shadow Pokémon: %s" % self.relive_mon_words(st["shadow"])
            return "Middle, the place for a Shadow Pokémon, empty"
        if not 75 <= math.hypot(x - cx, y - cy) <= 105:
            return ""                   # (moving between places)
        angle = math.atan2(x - cx, cy - y) % (2 * math.pi)
        def close(a):
            d = abs(angle - a) % (2 * math.pi)
            return min(d, 2 * math.pi - d) < 0.2
        n = len(st["regular"])
        where = ["top", "top right", "right", "bottom right", "bottom", "bottom left", "left",
                 "top left"][int(round(angle / (math.pi / 4))) % 8]
        for i, a in enumerate(RELIVE_DANCER_DIRS[n] if n < len(RELIVE_DANCER_DIRS) else []):
            if close(a):
                return "%s, regular Pokémon %d of %d: %s" % (where.capitalize(), i + 1, n,
                                                             self.relive_mon_words(st["regular"][i]))
        return "%s, an empty place for a regular Pokémon" % where.capitalize()

    def pc_storage_label(self, position):
        """Pokemon Storage: where the cursor is (a box slot, the box name, the buttons)."""
        x, y = struct.unpack(">ff", self.m.read(PC_CURSOR_XY, 8))
        if self.room() == RELIVE_ROOM or self.relive_edit_open():   # (also from the PC)
            if self.relive_hologram_open() and not self.relive_edit_open():
                return ""               # (the hologram: watch_purify says its SETS)
            words = self.relive_edit_label(x, y)
            if words is not None:
                return words
        save = self.m.u32(SAVEDATA_NOW)
        if not valid(save):
            return None
        box = self.m.u8(PC_BOX_NOW) % 8     # (it counts on round past BOX 8: 31 is BOX 8)
        base = save + PC_BOXES + box * 0x170C
        name = G["gtext"].utf16_name(self.m.read(base, 0x14)) or "Box %d" % (box + 1)
        now = G["time"].monotonic()
        fresh = now - getattr(self, "_pc_at", -99) > 3
        last_y = getattr(self, "_pc_last_y", 0)
        self._pc_last_y = y
        if y > 400 and x >= 330 and (fresh or last_y < 300):
            # The game puts the cursor on Cancel as the screen opens and closes: only when
            # you move there yourself (from the bottom row or the party button) is it said.
            return None
        def count():
            return sum(1 for i in range(30)
                       if parse_pokemon(self.m.read(base + 0x14 + i * POKEMON_SIZE, POKEMON_SIZE)))
        # Your party beside the box (Z, or Party Pokémon): two places on the left, four on the right.
        party_slots = [(305, 156), (305, 240), (389, 113), (389, 197), (389, 281), (389, 365)]
        for i, (px, py) in enumerate(party_slots):
            if abs(x - px) <= 2 and abs(y - py) <= 2:
                mons = self.party()
                if i < len(mons):
                    mon = mons[i]
                    species = self.species_name(mon["species_id"]) or mon["species"]
                    words = "%s, level %d" % (mon["nickname"] or species, mon["level"])
                    if mon["nickname"] and mon["nickname"].upper() != species.upper():
                        words += ", %s" % species
                    if mon.get("shadow_id"):
                        heart = self.relive_heart_words(mon)
                        if heart:
                            words += ", " + heart
                    if mon.get("item"):
                        words += ", holding %s" % mon["item"]
                else:
                    words = "Empty"
                words += ", party %d of 6" % (i + 1)
                if now - getattr(self, "_pc_party_at", -99) > 3:
                    words = "Your party. " + words
                self._pc_party_at = now
                self._pc_at = now
                return words
        if abs(x - 326) <= 3 and abs(y - 429) <= 3:
            self._pc_at = now
            return "Cancel: put your party away"
        if y < 85:
            self._pc_at = now
            return "%s, %d of 8, %d Pokémon. The box's name: left and right change the box." % (
                name, box + 1, count())
        if y > 400:
            self._pc_at = now
            return "Party Pokémon, Z: your party beside the box" if x < 330 else "Cancel"
        col = int(round((x - 237) / 64.0))
        row = int(round((y - 111) / 64.0))
        if not (0 <= col < 6 and 0 <= row < 5):
            return None
        slot = row * 6 + col
        mon = parse_pokemon(self.m.read(base + 0x14 + slot * POKEMON_SIZE, POKEMON_SIZE))
        where = "row %d, column %d" % (row + 1, col + 1)
        if not mon:
            words = "Empty, %s" % where
        else:
            species = self.species_name(mon["species_id"]) or mon["species"]
            words = "%s, level %d, %s" % (mon["nickname"] or species, mon["level"], where)
        if fresh:
            words = "Pokémon Storage, %s, %d Pokémon. %s" % (name, count(), words)
        self._pc_at = now
        return words

    def scent_label(self, position):
        """The COLOGNE CASE's list: a scent, how many you have and what it does."""
        win = self._active_window(SUB_ITEM_MENU)
        addr = win["addr"] if isinstance(win, dict) else win
        obj = self.m.u32(addr + 0x68) if addr else 0
        if not obj or self.m.u16(obj + 4) != SCENTS[0]:
            return None
        if position == len(SCENTS):
            return "Cancel, %d of %d" % (position + 1, len(SCENTS) + 1)
        if not 0 <= position < len(SCENTS):
            return None
        item = SCENTS[position]
        words = "%s, %d held, %d of %d" % (self.item_name(item), self.bag_count(item),
                                           position + 1, len(SCENTS) + 1)
        row = self._item_row(item)
        text = self.message(self.m.u32(row + 0x14)) if row else ""
        if text:
            words += ". " + text
        return words

    def eevee_item_label(self, position):
        items = [("Water Stone", "Vaporeon, Water type"), ("Thunderstone", "Jolteon, Electric type"),
                 ("Fire Stone", "Flareon, Fire type"), ("Moon Shard", "Umbreon, Dark type"),
                 ("Sun Shard", "Espeon, Psychic type")]
        if not 0 <= position < len(items):
            return None
        name, what = items[position]
        return "%s, evolves Eevee into %s, %d of %d" % (name, what, position + 1, len(items))

    # ---- a Poké Mart
    def window_entries(self, menu):
        """The words of a small choice box (+0x6C a list of message ids, +0x70 how many)."""
        win = self._active_window(menu)
        addr = win["addr"] if isinstance(win, dict) else win
        if not addr:
            return []
        try:
            ptr, count = self.m.u32(addr + 0x6C), self.m.u32(addr + 0x70)
            if not 0 < count <= 8:
                return []
            # (the port's own menus, such as the Purify Chamber's, keep the list in its memory)
            ids = struct.unpack(">%dI" % count, self._raw(ptr, 4 * count))
        except Exception:
            return []
        words = [self.message(i) if 0 < i < 0x100000 else "" for i in ids]
        return words if all(words) else []

    def shop_choice_label(self, position):
        entries = self.window_entries(SHOP_CHOICE_MENU)
        if entries and 0 <= position < len(entries):
            words = entries[position]
            upper = [e.upper() for e in entries]
            if upper == ["NAME", "CANCEL"]:
                words = {0: "Name: give this box a new name", 1: "Cancel"}[position]
            elif upper == ["YES", "NO"] and (self.room() == RELIVE_ROOM or self.relive_edit_open()):
                if self.relive_edit_open():
                    words = {0: "Continue editing SETS? Yes, stay here",
                             1: "No, stop editing"}[position]
                else:
                    words = {0: "Continue viewing holograms? Yes, stay",
                             1: "No, leave the Purify Chamber"}[position]
            elif upper == ["EDIT", "SWITCH", "CANCEL"]:
                words = {0: "Edit: put Pokémon on this SET or move them",
                         1: "Switch: show this SET's hologram", 2: "Cancel"}[position]
            elif upper == ["YES", "NO"] and self.room() in PC_ROOMS_XD:
                words = {0: "Yes, continue box operations", 1: "No, leave the box"}[position]
            return "%s, %d of %d" % (words, position + 1, len(entries))
        if self.room() in PC_ROOMS_XD:
            # The PC uses the same box for "Continue BOX operations?"
            return {0: "Yes, continue box operations", 1: "No, leave the box"}.get(position)
        words = {0: "Buy", 1: "Sell", 2: "Quit"}.get(position)
        if words is None:
            return None
        return words

    def shop_slot_label(self, position):
        """The list of things to buy: name, price, how many you have and what it does."""
        w = self._active_window(SHOP_LIST_MENU_XD)
        obj = self.m.lptr(w + 0x68) if w else 0
        stock = self.m.ptr(obj + 8) if obj else 0
        count = min(self.m.u32(obj + 0x0C), 64) if obj else 0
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

    def shop_quantity(self):
        """(how many, total cost) while choosing how many to buy or sell, or None."""
        w = self._active_window(SELL_QUANTITY_MENU)
        if w:
            obj = self.m.lptr(w + 0x68)
            count = self.m.u32(SELL_COUNT)
            unit = self.m.u32(obj + 8) if obj else 0
            if not 0 < count < 1000 or not 0 <= unit < 1000000:
                return None
            return count, count * unit
        self._sell_asked = None
        w = self._active_window(SHOP_QUANTITY_MENU_XD)
        obj = self.m.lptr(w + 0x68) if w else 0
        count_at = self.m.lptr(obj + 8) if obj else 0
        if not count_at:
            return None
        count = self.m.u32(count_at)
        unit = self.m.u32(obj + 4)
        if not 0 < count < 1000 or not 0 <= unit < 1000000:
            return None
        return count, count * unit

    def snack_quantity(self):
        """(how many to leave, how many in the bag) while choosing how many Poké Snacks to
        leave at a Poké Spot, or None."""
        w = self._active_window(SNACK_QUANTITY_MENU)
        obj = self.m.lptr(w + 0x68) if w else 0
        if not obj:
            return None
        count, have = struct.unpack(">II", self._raw(obj, 8))
        if not 0 <= count <= have < 1000:
            return None
        return count, have

    def snack_quantity_label(self, position):
        q = self.snack_quantity()
        if not q:
            return "Poké Snacks to leave"
        return ("Leave how many Poké Snacks? %d. You have %d in your bag. Up and down change "
                "the number, A to leave them, B not to." % q)

    def shop_quantity_label(self, position):
        """Which digit the stick changes (the number and the cost are said by watch_quantity)."""
        return {0: "Tens", 1: "Ones"}.get(position, "")

    def sell_quantity_label(self, position):
        """How many to sell: what is being sold the first time, then which digit."""
        digit = {0: "Hundreds", 1: "Tens", 2: "Ones"}.get(position, "")
        w = self._active_window(SELL_QUANTITY_MENU)
        obj = self.m.lptr(w + 0x68) if w else 0
        bag = self.bag(under=True)
        item = bag[1][bag[2]][0] if bag else 0
        key = (w, item)
        if not obj or not item or getattr(self, "_sell_asked", None) == key:
            return digit
        self._sell_asked = key
        return ("Sell how many %s? %d Poke dollars each. You have %d. Up and down change the "
                "number, left and right pick the digit. %s" % (
                    self.item_name(item), self.m.u32(obj + 8), self.m.u32(obj + 0x0C), digit))

    def bag_count(self, item):
        """How many of this item are in the bag (any pocket)."""
        if not item:
            return 0
        total = 0
        for i in range(len(BAG_POCKETS)):
            total += sum(n for it, n in self.pocket(i)[1] if it == item)
        return total

    def bag_list_label(self, position):
        return ""          # the bag is read by watch_bag (pocket, highlighted thing, its text)

    def bag(self, under=False):
        """While the bag is open (or, with under, still open under another box): (pocket name, [(item, count)] ending with Cancel (0, 0),
        highlighted index). The window's cursor is the pocket; the row is in cursorBios'
        table, at the pocket's slot (TabTbl +0x10)."""
        if self.active_window_id() != BAG_LIST_MENU and not under:
            return None
        w = next((w for w in self.windows() if w["menu"] == BAG_LIST_MENU and w["state"] == 7), None)
        if not w or not 0 <= w["cursor"] < len(BAG_POCKETS):
            return None
        name, items = self.pocket(w["cursor"])
        entries = items + [(0, 0)]
        slot = self.m.u16(POCKET_TABS + w["cursor"] * 0x20 + 0x10)
        if slot >= 16:
            return None
        x, y = struct.unpack(">hh", self.m.read(CURSOR_TABLE + slot * 4, 4))
        index = max(0, min(x + y, len(entries) - 1))
        return name, entries, index

    # ---- a new game's name
    def name_list_label(self, position):
        win = self._active_window(NAME_LIST_MENU)
        names = []
        try:
            arg = self.m.lptr(win["addr"] + 0x68) if win else 0
            lst = self.m.lptr(arg) if arg else 0
            count = self.m.s32(arg + 4) if arg else 0
            if lst and 0 < count <= 8:
                names = [self.message(self.m.u32(lst + 4 * i)) for i in range(count)]
        except Exception:
            names = []
        if not names or not all(names):
            names = [self.message(m) for m in DEFAULT_NAMES]
        entries = ["New name: type one yourself"] + names + ["Exit"]
        if 0 <= position < len(entries):
            return entries[position]
        return None

    def name_entry(self):
        if self.active_window_id() != NAME_GRID_MENU:
            return None
        sheet = self.m.s32(NAME_SHEET)
        col = self.m.s32(NAME_COLUMN)
        row = self.m.s32(NAME_ROW)
        lower = sheet == 1
        raw = self.m.read(NAME_BUFFER, 24)
        name = ""
        for i in range(12):
            c = struct.unpack(">H", raw[i * 2:i * 2 + 2])[0]
            if not c:
                break
            name += chr(c)
        if row > 5 and col > 6:
            ch = "back button, delete a letter" if row == 6 else "done button"
        else:
            ch = "space"
            if 0 <= sheet < 2 and 0 <= row < 8:
                msg = self.m.u32(SHEET_DATA + sheet * 0x2C + 8 + row * 4)
                codes = self.message_chars(msg) if msg else []
                if 0 <= col < len(codes) and codes[col] != 0x20:
                    ch = NAME_CHARS.get(codes[col], chr(codes[col]))
        return ch, lower, name, (row, col)

    # ---- the field: you, people, the room's collision, things in it
    def _people_rows(self):
        n = min(self.m.u32(PEOPLE_NUM), 96)
        top = self.m.u32(PEOPLE_TOP)
        if not n or not valid(top):
            return []
        data = self.m.read(top, n * PEOPLE_SIZE)
        return [data[i * PEOPLE_SIZE:(i + 1) * PEOPLE_SIZE] for i in range(n)]

    def _model_place(self, model):
        if not valid(model):
            return None
        x, y, z, rx, ry, rz = struct.unpack(">6f", self.m.read(model + MODEL_POS, 24))
        return x, y, z, ry

    def hero(self):
        cached = getattr(self, "_hero_row", None)
        rows = self._people_rows()
        order = ([cached] if cached is not None and cached < len(rows) else []) + list(range(len(rows)))
        for i in order:
            e = rows[i]
            if e[0] and struct.unpack(">II", e[0x14:0x1C]) == (0, HERO_ID):
                self._hero_row = i
                return self._model_place(struct.unpack(">I", e[8:12])[0])
        return None

    def _people_list(self):
        hero = self.hero()
        out = []
        rows = {}
        for e in self._people_rows():
            if not e[0] or not e[0x0C] or not e[0x0D]:
                continue
            group, pid, obj = struct.unpack(">III", e[0x14:0x20])
            if group == 0 and pid == 0x64:
                continue                      # you (others in your group, such as Jovi, are listed)
            if pid >= 0x7FFF0000:
                continue                      # an item box (listed with the items)
            place = self._model_place(struct.unpack(">I", e[8:12])[0])
            if not place:
                continue
            x, y, z, _ = place
            if hero and abs(x - hero[0]) < 1 and abs(z - hero[2]) < 1:
                continue
            if any(abs(x - o[0]) < 1 and abs(z - o[2]) < 1 for o in out):
                continue                      # the same person twice (a scene's copy)
            out.append((x, y, z, pid, obj >> 16))
            rows[pid] = e
        self._people_by_pid = rows
        counts = {}
        for e in rows.values():
            g = struct.unpack(">I", bytes(e[0x14:0x18]))[0]
            counts[g] = counts.get(g, 0) + 1
        self._group_counts = counts
        return out

    def people(self):
        room = self.room()
        out = []
        for x, y, z, pid, model in self._people_list():
            if model in (SPARKLE_MODEL, CRATE_MODEL, CHEST_MODEL, ROBO_KYOGRE_MODEL, PLATFORM_MODEL):
                continue
            looks = G["LOOKS"].get(model) or G["MODELS"].get(model)
            name = MODEL_NAMES.get(model) or MODEL_NAMES.get((room, model)) \
                or G["learned_name"](room, pid, model)
            if not name:
                row = getattr(self, "_people_by_pid", {}).get(pid)
                try:
                    name = self.person_name(row) if row else None
                except Exception:
                    name = None
                if name and looks and looks in G["SPECIES"].values() and looks.lower() not in name.lower():
                    name = "%s, %s" % (name, looks)          # a Pokémon with a name ("Mimi, Minun")
                elif name in GENERIC_TALK_NAMES and looks and len(looks) > len(name):
                    name = looks       # "man" from a talk script: how they look says more
            out.append((x, y, z, name or looks, pid, model))
        return out

    def sparkles(self):
        """Something shiny to pick up (the game marks it with a sparkle): [(x, y, z, name)]."""
        out = []
        for x, y, z, pid, model in self._people_list():
            if model != SPARKLE_MODEL:
                continue
            fns = self.script_functions(AREA_SCRIPT)
            name = "something shiny to pick up"
            for f in fns:
                if f.startswith("get_") and f != "get_item":
                    what = f[4:]
                    name = {"pda": "PDA"}.get(what, what.replace("_", " "))
                    break
            out.append((x, y, z, name))
        return out

    def forget_locks_on_new_keys(self):
        """A door found locked may open once you carry a new key item (the Cipher Lab's
        ID CARD opens its lift): when the Key Items pocket changes, forget the locked doors."""
        now = G["time"].monotonic()
        if now - getattr(self, "_keys_checked", -99) < 5:
            return
        self._keys_checked = now
        try:
            keys = sorted(item for item, _ in self.pocket(4)[1])
        except Exception:
            return
        if not keys:
            return
        path = os.path.join(os.path.dirname(G["LOCKED_FILE"]), "locked_keys.json")
        before = getattr(self, "_keys_known", None)
        if before is None:
            try:
                with open(path, encoding="utf-8") as fh:
                    before = json.load(fh)
            except (OSError, ValueError):
                before = None
        self._keys_known = keys
        if before == keys:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(keys, fh)
        except OSError:
            pass
        if before is not None and any(k not in before for k in keys) and G["LOCKED"]:
            G["LOCKED"].clear()
            self._nav = None
            try:
                with open(G["LOCKED_FILE"], "w", encoding="utf-8") as fh:
                    json.dump({}, fh)
            except OSError:
                pass

    def treasures(self):
        """Items and boxes, less those the game isn't showing yet (BATTLE CD 44 on Phenac
        Stadium's field waits for the end of the story; the ELEVATOR KEY for SNATTLE to drop
        it): each has a row with the people (number 0x7FFF0000 and up) whose +0x0D is 0 then."""
        out = _colo_treasures(self)
        try:
            hidden = []
            for e in self._people_rows():
                e = bytes(e)
                pid = struct.unpack(">I", e[0x18:0x1C])[0]
                if not e[0] or pid < 0x7FFF0000 or e[0x0D]:
                    continue
                place = self._model_place(struct.unpack(">I", e[8:12])[0])
                if place:
                    hidden.append(place)
            if hidden:
                out = [t for t in out
                       if not any(abs(t[0] - h[0]) < 1 and abs(t[2] - h[2]) < 1 for h in hidden)]
        except Exception:
            pass
        return out

    def things(self):
        self.forget_locks_on_new_keys()
        out = _colo_things(self)
        if WAY_NOTES.get(self.room()) or WAY_PLACES.get(self.room()):
            here = self.room()
            out = [(k, _way_note(here, lab, pos), pos, sp) if k == "door" else (k, lab, pos, sp)
                   for k, lab, pos, sp in out]
        try:
            out += self.walk_in_things()
        except Exception:
            pass
        if self.room() == 83:
            # the fifth floor's crane stops, named by where they take you; things on other
            # walkway platforms are reached by crane (auto walk rides them)
            from . import cranes
            reach = ", out of reach from here"
            named = []
            for k, lab, pos, sp in out:
                if lab.startswith("crane move ") and lab[11:13] in cranes.STOPS:
                    lab = cranes.stop_label(lab[11:13]) + lab[13:]
                if lab.endswith(reach):
                    lab = lab[:-len(reach)] + ", by crane"
                named.append((k, lab, pos, sp))
            out = named
        try:
            from . import platforms
            area = platforms.AREAS.get(self.room())
        except Exception:
            area = None
        if area:
            # (somewhere the moving platforms take you: auto walk rides them there)
            reach = ", out of reach from here"
            out = [(k, lab[:-len(reach)] + ", by moving platform", pos, sp)
                   if lab.endswith(reach) and area["part"](pos[0], pos[1], pos[2]) else (k, lab, pos, sp)
                   for k, lab, pos, sp in out]
        for x, y, z, name in self.sparkles():
            out.append(("treasure", name, (x, y, z),
                        [(x + dx * 14, z + dz * 14, x, z) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]))
        try:
            crates = [(x, y, z) for x, y, z, pid, model in self._people_list() if model == CRATE_MODEL]
        except Exception:
            crates = []
        for x, y, z in crates:
            # (walk into it from one side and it slides a step the other way)
            out.append(("object", "crate you can push", (x, y, z),
                        [(x + dx * 14, z + dz * 14, x, z) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]))
        try:
            chests = [(x, y, z) for x, y, z, pid, model in self._people_list() if model == CHEST_MODEL]
        except Exception:
            chests = []
        for x, y, z in chests:
            # A treasure box in the people table: a thing to check, said to be out of reach
            # (and how to get there) when it is in a part of the floor you can't walk to.
            spots = [(x + dx * 12, z + dz * 12, x, z) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            label = "treasure box"
            try:
                hero = self.hero()
                walk = self.walk_map((hero[0], hero[2]), hero[1]) if hero else None
                near = [(dx, dz) for dx in (0, -3, 3) for dz in (0, -3, 3)]
                if walk and not any(self.can_walk(walk, (sx + dx, sz + dz))
                                    for sx, sz, _, _ in spots for dx, dz in near):
                    label += ", out of reach from here"
            except Exception:
                pass
            out.append(("object", label, (x, y, z), spots))
        return out

    def way_round(self, label):
        """(first door, the way in words) to a thing out of reach from here, or None."""
        if (label or "").startswith("treasure box"):
            return CHEST_WAYS.get(self.room())
        if (label or "").startswith("item box"):
            return ITEM_WAYS.get(self.room())
        return None

    def people_models(self):
        return [(model, x, y, z) for x, y, z, pid, model in self._people_list()]

    def camera(self):
        cam = self.m.u32(ACTIVE_CAMERA)
        if not valid(cam):
            return None
        return struct.unpack(">fff", self.m.read(cam + CAMERA_EYE, 12))

    def stick(self):
        return struct.unpack(">bb", self.m.read(PAD_STICK, 2))

    def _collision_file(self):
        head = self.m.u32(COLLISION_HEAD)
        return head if valid(head) else 0

    def entrances(self):
        row = self.floor_row()
        holder = self.m.u32(row + 0x10) if row else 0
        lst = self.m.u32(holder) if valid(holder) else 0
        if not valid(lst):
            return []
        counter, base = struct.unpack(">II", self.m.read(lst, 8))
        if not valid(counter) or not valid(base):
            return []
        out = []
        for i in range(min(self.m.u32(counter), 64)):
            angle, _, x, y, z = struct.unpack(">hhfff", self.m.read(base + i * 16, 16))
            out.append((x, y, z, angle))
        return out

    def exits(self):
        return []

    def flag(self, number):
        data = self.m.u32(FLAG_DATA)
        levels = self.m.u32(FLAG_LEVEL)
        if not valid(data) or not valid(levels):
            return None
        desc = self.m.read(data + number * 6, 6)
        level, length = desc[0] >> 6, desc[0] & 0x3F
        pos = struct.unpack(">H", desc[2:4])[0]
        bits = self.m.u32(levels + level * 8 + 4)
        if not valid(bits):
            return None
        lo, hi = struct.unpack(">II", self.m.read(bits + (pos >> 5) * 4, 8))
        value = ((hi << 32) | lo) >> (pos & 31)
        return value & ((1 << max(length, 1)) - 1)

    for name, fn in list(locals().items()):
        if callable(fn) and name not in ("G", "Game", "room_name"):
            setattr(Game, name, fn)
    Game.RESULT_TEMPLATES = RESULT_TEMPLATES
    Game.SORT_MENU = SHADOW_MONITOR_MENU
    Game.SORT_COLUMNS = ("Pokémon", "heart gauge", "location")

    # Colosseum's text log patch (Dolphin only) is not in XD.
    G["ScreenText"].poll = lambda self, now: None


# Colosseum's menu numbers mean other menus in XD: switch them off until XD's are known.
_GAME_MENU_NAMES = ("MAIL_LIST_MENU", "MAIL_MENU", "SNAG_LIST_MENU", "SNAG_ENTRY_MENU",
                    "SNAG_HIGHLIGHT_MENU", "MEMO_LIST_MENU", "MEMO_DETAIL_MENU", "SUMMARY_MENU",
                    "FORGET_LIST_MENU", "PC_ITEM_MENU", "PC_STORE_QUANTITY_MENU",
                    "PC_TAKE_QUANTITY_MENU", "PC_BOX_MENU", "PC_PARTY_MENU", "PC_ACTION_MENU",
                    "PC_CONFIRM_MENU", "SHOP_LIST_MENU", "ITEM_ACTION_MENU", "BAG_MENU",
                    "SHOP_QUANTITY_MENU", "WORLD_MAP_MENU", "NAME_ENTRY_MENU")
_MAIN_MENU_NAMES = ("DIALOGUE_WINDOW", "PAUSE_MENU", "TITLE_WINDOW", "LEVEL_UP_MENU",
                    "BAG_MENU", "PDA_MENU")
_MAIN_MENU_SETS = ("BATTLE_CHOICE_MENUS", "QUIET_MENUS", "TEXT_BOX_MENUS", "YES_NO_MENUS")


# The game's own area names, by the start of its room files' names (from the disc).
XD_AREAS = {
    "S1": "Outskirt Stand", "M1": "Phenac City", "M2": "Pyrite Town", "M3": "Agate Village",
    "M5": "Pokémon HQ Lab", "M6": "Gateon Port", "D1": "Cipher Lab", "D2": "Mt. Battle",
    "D3": "S.S. Libra", "D4": "Realgam Tower", "D5": "Cipher Key Lair", "D6": "Citadark Isle",
    "D7": "Citadark Isle", "S2": "Snagem Hideout", "S3": "Kaminko's House",
    "T1": "Orre Colosseum", "esaba": "Poké Spot", "B1": "battle area",
}
# Words in the room files' names (M5_labo_2F: the lab's second floor).
XD_ROOM_WORDS = {
    "D5_top": "roof", "D5_hat": "office at the top",
    "labo": "lab", "S3_labo": "manor", "apart": "apartment", "garage": "garage", "cloud": "cloud",
    "crater": "crater", "magma": "magma", "valley": "valley", "ship": "ship",
    "bridge": "bridge", "cabine": "cabin", "deck": "deck", "bingo": "Battle Bingo",
    "factory": "factory", "hat": "hat", "top": "top", "cruiser": "cruiser",
    "fort": "fortress", "all": "", "foot": "foot", "carde": "card room", "water": "water",
    "earth": "earth", "enter": "entrance", "shrine": "shrine", "crab": "Krabby Club",
    "junk": "junk shop", "bossroom": "boss's room", "hallway": "hallway",
    "snatchroom": "snag room", "ancient": "ancient", "B1low": "lower basement",
    "B1up": "upper basement", "B3": "third basement", "6F": "sixth floor", "EH": "",
    "ev": "", "rl": "", "A": "", "B": "", "C": "", "1F": "first floor",
    "2F": "second floor", "3F": "third floor", "4F": "fourth floor", "5F": "fifth floor",
}


# ---- the port's Settings screen (host/settings.c), for XD's xd.exe
PORT_SET_SEL = 0x564CE0       # in .bss: int sel[4] (the row on each page)
PORT_SET_PAGE = 0x564CF0      # int page
PORT_SET_OPEN = 0x564D0C      # int open_
PORT_PAGES = ["Display", "Graphics", "Sound", "Co-op"]
PORT_ROWS = [
    [("fullscreen", "Fullscreen", "Fills the whole screen.", None),
     ("fullscreenMode", "Fullscreen type", "Borderless covers the desktop. Exclusive switches the display to "
      "the fullscreen resolution.", None),
     ("exclusiveResolution", "Fullscreen resolution", "The display's resolution in exclusive fullscreen.",
      lambda p: p.get("fullscreenMode") == "exclusive"),
     ("aspect", "Aspect ratio", "Keep the picture's shape, stretch it to fill the window, or scale it in "
      "whole steps.", None),
     ("brightness", "Brightness", "100 shows the picture as the game draws it.", None),
     ("frameRate", "Frame rate", "30 fps is the GameCube's own, 60 is the default, and 120 is smoother on a "
      "fast display.", None),
     ("vsync", "V-Sync", "Waits for the display before showing each frame.", None),
     ("overlay", "Performance overlay", "Shows the frame rate.", None)],
    [("resolution", "Resolution", "How sharp the game is drawn. Higher costs speed.", None),
     ("msaa", "Anti-aliasing", "Smooths the edges of models.", None),
     ("fxaa", "FXAA", "Smooths the jagged edges anti-aliasing leaves.", None),
     ("anisotropic", "Anisotropic filtering", "Keeps the ground and walls sharp when seen at a slant.", None),
     ("sharpen", "Sharpening", "Sharpens the picture as it is scaled to the window.", None),
     ("presentFilter", "Upscaler", "How the picture is scaled to the window.", None),
     ("fsrMode", "Upscaling quality", "The resolution FSR 1 or NIS draws at.",
      lambda p: p.get("presentFilter") in ("fsr", "fsr1", "nis")),
     ("textures", "HD textures", "The HD texture pack in place of the game's own textures.", None),
     ("shaderWarmup", "Shader warm-up", "Prepares each area's shaders while it loads.", None)],
    [("volumeMaster", "Master volume", "Everything the game plays.", None),
     ("volumeMusic", "Music", "The game's music.", None),
     ("volumeEffects", "Sound effects", "Moves, Pokémon cries, menus, footsteps and the sounds around you.", None)],
    [("coopRoom", "Online co-op", "Open your save as an online co-op room so a friend can join with a code.",
      None),
     ("coopPublic", "Public lobby", "List your co-op room in the launcher's public lobby.", None),
     ("coopCode", "Co-op code", "Press A to copy this code to send to a friend.", None)],
]
_PREFS = [0.0, {}]


def _launcher_settings():
    """The launcher's saved settings: what the game started with, and what is changed on the
    game's Settings screen (the launcher takes each change into them as it is made)."""
    import json, os
    path = os.path.join(os.environ.get("APPDATA", ""), "colosseum-launcher", "preferences.json")
    try:
        stamp = (os.path.getmtime(path), os.path.getsize(path))
    except OSError:
        return _PREFS[1]
    if stamp != _PREFS[0]:
        try:
            with open(path, encoding="utf-8") as fh:
                _PREFS[1] = json.load(fh).get("settings", {})
            _PREFS[0] = stamp
        except (OSError, ValueError):
            pass               # (caught while being written: the last good one)
    return _PREFS[1]


def _setting_value(sid, prefs):
    v = prefs.get(sid)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "On" if v else "Off"
    named = {"fullscreenMode": {"desktop": "Borderless", "exclusive": "Exclusive"},
             "vsync": {"off": "Off", "on": "On", "adaptive": "Adaptive"},
             "presentFilter": {"bilinear": "Bilinear", "nearest": "Nearest", "fsr": "FSR 1", "nis": "NIS"}}
    if sid in named:
        return named[sid].get(v, str(v).capitalize())
    if sid == "frameRate":
        return "%s fps" % v
    if sid == "resolution":
        return "Native" if v in (1, "1") else "%sx" % v
    if sid in ("msaa", "sharpen"):
        return "Off" if not v else ("%sx" % v if sid == "msaa" else str(v))
    if sid == "anisotropic":
        return "Off" if not v else "%sx" % v
    if sid.startswith("volume"):
        return "%s percent" % v
    return str(v).capitalize() if isinstance(v, str) else str(v)


# What a press-A script function is, by its name's words ("check_klein_door").
SCRIPT_THINGS = {
    "use_pcbox": "PC", "watch_common_tv": "TV", "watch_tv": "TV", "with_watch_tv": "TV",
    "watch_common_news": "TV news", "watch_tv_news": "TV news", "cologn_use": "cologne machine",
    "flagshop": "shop counter", "tresure_move": "treasure box",
    "esa_set": "Poké Spot, the place to leave Poké Snacks",
    "ev_factory_stop_1": "control panel, where the System Lever goes",
    "floor_link_m6_out": "Robo Kyogre, to ride back to Gateon Port",
}
SCRIPT_WORDS = {"klein": "Professor Krane's", "kakureon": "Kecleon", "door": "door",
                "tv": "TV", "pc": "PC", "box": "box", "lilya": "Lily's", "mana": "Jovi's",
                "apart": "apartment", "labo": "lab", "bed": "bed", "hero": "your",
                "snatchmachine": "Snag Machine", "snatch": "Snag"}


def script_thing_name(fname, tips=False):
    """A short name for a thing from its script function's name, or None for "check" (the
    thing says what it is when checked) and for talking."""
    if fname in SCRIPT_THINGS:
        name = SCRIPT_THINGS[fname]
        if name == "bed":
            return "bed, rest in it to heal your Pokémon"     # "It's a bed. Want to rest?"
        return "TV with Pokémon tips" if tips and name == "TV" else name
    words = fname.split("_")
    if not words or words[0] in ("check",) and len(words) == 1 or words[0] == "talk":
        return None
    if words[0] in ("check", "watch", "open", "use", "look"):
        words = words[1:]
    while words and words[-1] in ("check", "look", "watch"):
        words = words[:-1]
    if len(words) > 1 and words[-1] in ("l", "r", "a", "b", "c", "1", "2", "3"):
        words = words[:-1]         # which of a pair ("tv_r", "tv_l"): both are just a TV
    if "esa" in words:            # "esa" is bait: the Poké Spot's place for Poké Snacks
        return "Poké Spot, the place to leave Poké Snacks"
    out = [SCRIPT_WORDS.get(w, w) for w in words if w and w != "ev"]   # (ev_: an event's)
    if "bed" in out and out[-1] in ("recovery", "kaifuku", "heal"):
        out = out[:-1]               # ("bed_recovery": the S.S. Libra's bed you rest in)
    if out and out[-1] == "bed":
        out[-1] = "bed, rest in it to heal your Pokémon"     # "It's a bed. Want to rest?"
    return " ".join(out) if out else None


# Words in the game's own talk script names ("talk_163_jiji1"), for people it gives no name.
TALK_WORDS = {"jiji": "old man", "baba": "old woman", "oba": "woman", "obasan": "woman",
              "oji": "man", "ojisan": "man", "oyaji": "man", "musume": "girl", "shonen": "boy",
              "shoujo": "girl", "kodomo": "child", "onna": "woman", "otoko": "man",
              "boy": "boy", "girl": "girl", "man": "man", "woman": "woman", "dr": "doctor",
              "guard": "guard", "staff": "staff member", "clerk": "clerk", "nurse": "nurse",
              "info": "receptionist"}


# Item boxes in a part of an area you only reach through the next area: (the first door
# to go through, the way in words).
ITEM_WAYS = {80: ("door to fortress third floor 2",
                  "it's in the east part of this cave, which you get to through the next area. "
                  "Go through a door to fortress third floor 2, come back into this cave through "
                  "the door at its north-east corner, and follow that path south to the item box")}

# Walk-in areas that do something when you step on them: listed with the things to check.
WALK_THINGS = {"fall_box": "white block to push into the lava", "hero_fall": "hero_fall"}

# Citadark Isle's lava room (2F): which hot lava edge (walk-in region) each white block
# (its push spot's region) cools when it falls in, and what that opens.
FALL_LINKS = {77: {0: 6, 1: 7, 3: 8}}
FALL_OPENS_AT = {(77, 0): [(-15.0, -110.0)], (77, 1): [(115.0, -143.0), (150.0, -114.0)]}
FALL_OPENS = {(77, 0): "it opens the way to the item box in the lava, north-west",
              (77, 1): "it opens the way to the item box in the lava, north-east, and to the "
                       "door to fortress second floor 2",
              (77, 3): "it cools the lava flowing through the middle of the area"}


def cools_what(room, region):
    return FALL_OPENS.get((room, region), "it cools the lava into a path")

# Walk-in areas that just turn you back (lava you can't go near): treated as walls.
KEEP_OUT_FNS = {"hot_not_approach", "hero_fall"}   # (and the sixth floor's drop panels)

# The Robo Kyogre itself (it was listed among the people as "Kyogre"): the spot to
# board it is listed as a thing instead.
ROBO_KYOGRE_MODEL = 8526
# The moving platforms on Citadark Isle's fourth floor: not listed (auto walk rides them).
PLATFORM_MODEL = 7992

# People the area's character list names wrongly: Makan, back at his counter in the junk
# shop, has the slot Perr had there before (so he was called Perr, and Perr had no name).
MODEL_NAMES = {8535: "Makan", (151, 6022): "Perr", 7992: "moving platform"}
# People who only talk to you from one side of their counter: (area, name) -> the way
# out from them to stand at, as (x, z). Makan sends you round to the shop side.
TALK_SIDES = {(151, "Makan"): (-0.7, 0.7)}

GENERIC_TALK_NAMES = {"man", "woman", "boy", "girl", "old man", "old woman", "child"}


def talk_script_name(fname):
    """A plain name for someone from their talk script's name, or None:
    "talk_163_jiji1" gives "old man"."""
    words = [w.rstrip("0123456789") for w in fname.split("_")]
    if not words or words[0] != "talk":
        return None
    words = [w for w in words[1:] if w and not w.isdigit()]
    if len(words) == 1 and words[0] in TALK_WORDS:
        return TALK_WORDS[words[0]]
    return None


def title_words(text):
    """The game's capitals made readable: "Pokémon HQ LAB" -> "Pokémon HQ Lab"."""
    out = []
    for w in text.split():
        if w.upper() in ("HQ", "PC", "TV") or "." in w.rstrip("."):
            out.append(w.upper() if w.upper() in ("HQ", "PC", "TV") else w.title())
        else:
            out.append(w[:1].upper() + w[1:].lower())
    return " ".join(out)


# Menus drawn as pictures (no text the mod can read): their entries in cursor order.
SPECIAL_MENUS = {
    NAME_LIST_MENU: "name_list_label",
    MOVE_MENU: "move_slot_label",
    TARGET_MENU: "target_slot_label",
    SUB_ITEM_MENU: "scent_label",
    SHADOW_MONITOR_MENU: "shadow_monitor_label",
    PC_STORAGE_MENU_XD: "pc_storage_label",
    PC_MENU_XD: "pc_menu_label",
    PC_MENU4_XD: "pc_menu_label",
    ITEM_ACTION_MENU_XD: "text_list_label",
    PARTY_MENU: "party_slot_label",
    SUMMARY_MENU: "summary_label",
    BAG_LIST_MENU: "bag_list_label",
    QUESTION_MENU: "question_label",
    PAUSE_MENU: "pause_label",
    PAUSE_MENU_PDA: "pause_label",
    PDA_MENU: "pda_label",
    SPOT_MONITOR_MENU: "spot_monitor_label",
    MAIL_LIST_MENU_XD: "mail_list_label",
    MEMO_LIST_MENU_XD: "memo_list_label",
    MEMO_DETAIL_MENU_XD: "memo_detail_label",
    MEMO_VIEW_MENU_XD: "memo_view_label",
    MEMO_MATCHUP_MENU_XD: "memo_matchup_label",
    TIPS_MENU: "msg_list_label",
    SHOP_CHOICE_MENU: "shop_choice_label",
    EEVEE_ITEM_MENU: "eevee_item_label",
    SHOP_LIST_MENU_XD: "shop_slot_label",
    SHOP_QUANTITY_MENU_XD: "shop_quantity_label",
    SNACK_QUANTITY_MENU: "snack_quantity_label",
    SELL_QUANTITY_MENU: "sell_quantity_label",
}

PICTURE_MENUS = {
    # The photo of BONSLY the old man's granddaughter shows you (ONBS, top floor).
    217: ["Photo of Bonsly: a small brown Pokémon shaped like a little tree in a pot, with "
          "three round green balls of leaves on top and big round eyes. Press B to put it away."],
    # The main menu after the title screen.
    278: ["New Game. Start the Story Mode from the beginning.",
          "Continue. Carry on the story from the last time you saved.",
          "VS Mode. Battles outside the story.",
          "Options. Adjust the sound and the Rumble Feature.",
          "Exit."],
}


def apply_game(G):
    _G.update(G)
    for name in _GAME_MENU_NAMES:
        if name in G:
            G[name] = -1000
    G["SPECIAL_MENUS"].clear()
    G["SPECIAL_MENUS"].update(SPECIAL_MENUS)
    G["PICTURE_MENUS"].clear()
    G["PICTURE_MENUS"].update(PICTURE_MENUS)
    G["AREA_NAMES"].clear()
    G["AREA_NAMES"].update(XD_AREAS)
    G["ROOM_WORDS"].update(XD_ROOM_WORDS)
    G["SPECIES_TABLE"] = SPECIES_TABLE
    G["COLSYS_HEAD"] = 0x80445C20
    G["MOVE_TABLE"] = MOVE_TABLE
    G["parse_pokemon"] = parse_pokemon
    G["POKEMON_SIZE"] = POKEMON_SIZE
    G["FIGHT_FLOOR"] = FIGHT_FLOOR
    G["FIGHT_SIDE_SIZE"] = FIGHT_SIDE_SIZE
    G["ON_FIELD"] = ON_FIELD
    G["BATTLE_WINDOWS"] = set(BATTLE_WINDOWS)
    G["MONEY_OFFSET"] = 0x8E4
    G["BAG_MENU"] = BAG_LIST_MENU
    G["COUPONS_OFFSET"] = 0x8E8
    G["INTERACTION_TABLE"] = EVENT_TABLE
    G["TREASURE_TABLE"] = TREASURE_TABLE
    G["DOOR_FNS"] = DOOR_FNS
    G["DOOR_NOTES"].clear()
    G["PORT_QUIT_AT"] = 0x5B5310   # xd.exe .bss: the Quit pop-up's statics (host/quitmenu.c)        # (Colosseum's: its Shadow Pokémon Lab's room numbers, not XD's)
    G["BATTLE_SPOT_FN"] = -1
    G["BATTLE_SPOTS"].clear()
    G["WORLD_MAP_ROOM"] = 910
    G["WORLD_MAP_MENU"] = WORLD_MAP_MENU
    G["SHOP_LIST_MENU"] = SHOP_LIST_MENU_XD
    G["SHOP_QUANTITY_MENU"] = SHOP_QUANTITY_MENU_XD
    _game_methods(G)


# The PC port's "Who will you play as?" in XD (host/xd/player.c), in its order.
XD_HEROES = [("MICHAEL", "Pokémon XD: Gale of Darkness"), ("WES", "Pokémon Colosseum"),
             ("BRENDAN", "Pokémon Ruby and Sapphire"), ("MAY", "Pokémon Ruby and Sapphire"),
             ("RED", "Pokémon FireRed and LeafGreen"), ("LEAF", "Pokémon FireRed and LeafGreen")]


def apply_main(M):
    for name in _MAIN_MENU_NAMES:
        if name in M:
            M[name] = -1000
    for name in _MAIN_MENU_SETS:
        if name in M:
            M[name] = set()
    M["TITLE_WINDOW"] = 17          # "PRESS START" (it stays open under the menus after)
    M["SAVED_MSGS"] = {145}         # "Your progress has been saved!"
    M["NOT_SCENE_MSGS"] = {16003, MIROR_B_MSG}   # the Spot Monitor responding; Miror B.
    M["LEVEL_UP_MENU"] = 20         # the stat box after "grew to" / "was elevated to"
    M["NAME_SCREEN_ROOMS"] = {912, 900}
    M["PICKER_ROOMS"] = {912}
    M["YES_NO_MENUS"] = {53}
    M["TEXT_BOX_MENUS"] = {51}
    M["HEROES"][:] = XD_HEROES
    M["BATTLE_MENU"] = BATTLE_MENU
    M["MOVE_MENU"] = MOVE_MENU
    M["BATTLE_CHOICE_MENUS"] = {BATTLE_MENU, MOVE_MENU, TARGET_MENU}
    M["TARGET_MENU"] = TARGET_MENU
    for name in ("SHIFT_MENU", "BAG_ACTION_MENU", "PORT_LIST_MENU"):
        M[name] = -1000
    M["PARTY_MENU"] = PARTY_MENU
    M["BAG_MENU"] = BAG_LIST_MENU
    M["BATTLE_CHOICES"].update({"GIVE IN": "Give in, to give up the battle",
                                "Pokémon": "Pokémon, to switch", "ITEM": "Items"})
    M["MENU_KEYS"] = WIN_SYS + 0x14
    M["HUD_WINDOWS"].clear()
    M["HUD_WINDOWS"].update({MAIL_SIGN, RADAR_SIGN})
    M["PAUSE_MENU"] = PAUSE_MENU
    M["DOOR_REACH"] = 28        # walk right through the doorway: XD's trigger is in its face
    M["DIALOGUE_WINDOW"] = DIALOGUE_MENU      # a scene starts when this opens by itself
    M["SCENE_ROOMS"].update({182, 183, 928, 937})   # opening, ending and the demos
    M["PAUSE_WRAPS"] = True
    M["PAUSE_MENUS"].update(PAUSE_MENU_IDS)
    M["CURSOR_AT"] = (0x9E, 2)
    M["NAME_HELP"] = ("Stick to choose, A to type, X for %s letters, B to delete. "
                      "Done is at the bottom right.")
