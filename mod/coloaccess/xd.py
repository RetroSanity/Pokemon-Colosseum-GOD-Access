"""Pokemon XD: Gale of Darkness: what differs from Colosseum.

XD runs on the same engine as Colosseum and the PC port keeps its memory the same way
(big-endian, at the retail addresses), so most of the mod works as it is. What differs is
where things are kept, and a few layouts. Addresses are XD's (GXXE01) from the XD
decompilation's symbol map, checked against the running game.

apply_game() is run at the end of game.py and apply_main() at the end of main.py when the
mod is set up for XD (profile.XD).
"""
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
BATTLE_WINDOWS = {55, 56, 57, 58, 66, 68}
BATTLE_FLOOR_KIND = 2         # a battle's floor (floordata +0x01)
# Your battle team: side 0's first trainer's fightPokemon[6] (0x300 each, the Pokemon at +4).
BATTLE_TEAM = FIGHT_FLOOR + 0x14 + 0x64 + 0x97C
BATTLE_TEAM_STEP = 0x300
PARTY_MENU = 76               # the party screen (in battle: "Choose a POKeMON.")
PARTY_ACTION_MENU = 80        # SHIFT, SUMMARY, CANCEL
SUMMARY_MENU = 94             # a Pokemon's summary: four pages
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
    if species == 0 or species > 500:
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
        "moves": moves,
        "shadow_id": dark,
        "heart": -1,
        "shadow": False,
        "egg": bool(raw[0x1D] & 0x80),
        "pid": struct.unpack(">I", raw[0x28:0x2C])[0],
        "stats": struct.unpack(">6H", raw[0x90:0x9C]),
    }


_G = {}


def _game_methods(G):
    Game = G["Game"]
    global _colo_room_name, _colo_object_name
    _colo_room_name = G["room_name"]
    _colo_object_name = Game.object_name
    global _colo_things
    _colo_things = Game.things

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
        return G["gtext"].decode(raw, stop_at_page=True, resolver=resolver)[0]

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
        base = self.m.ptr(MOVE_TABLE[1])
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
            mon["addr"] = addr
            mon["obj"] = obj
            mons.append(mon)
        mons.sort(key=lambda m: (m["side"], m["addr"]))
        for n, mon in enumerate(mons):
            mon["slot"] = n
        return mons

    def fill_moves(self, mon):
        mon["moves"] = [(self.move_name(mv), pp) for mv, pp in mon["move_ids"]]

    def choosing_mon(self):
        mine = [m for m in self.battle_mons() if m["side"] == 0]
        alive = [m for m in mine if m["hp"]]
        return (alive or mine or [None])[0]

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
        if self.in_battle() or self.room() in BATTLE_SCREEN_ROOMS:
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

    def script_functions(self, group):
        """The names of a script's functions ("use_pcbox"...), from its FTBL in memory:
        the shared script (0x0596) and the area's own (0x0100)."""
        key = (self.room(), group)
        cache = getattr(self, "_script_names", {})
        if key in cache:
            return cache[key]
        import re
        tables = []
        try:
            ram = b"".join(self.m.read(a, 0x100000) for a in range(0x80000000, 0x81800000, 0x100000))
            for hit in re.finditer(b"FTBL", ram):
                at = 0x80000000 + hit.start()
                count = struct.unpack(">I", ram[hit.start() + 0x10:hit.start() + 0x14])[0]
                if not 0 < count < 400:
                    continue
                names = []
                for i in range(count):
                    off = hit.start() + 0x20 + i * 8
                    ptr = struct.unpack(">I", ram[off + 4:off + 8])[0]
                    if not 0x80000000 <= ptr < 0x81800000:
                        break
                    p = ptr - 0x80000000
                    names.append(ram[p:p + 48].split(b"\0")[0].decode("latin-1"))
                if len(names) == count:
                    tables.append(names)
        except Exception:
            tables = []
        common = next((t for t in tables if "floor_link" in t and "use_pcbox" in t), [])
        own = [t for t in tables if t is not common and t and t != common]
        cache = {k: v for k, v in cache.items() if k[0] == self.room()}
        cache[(self.room(), COMMON_SCRIPT)] = common
        cache[(self.room(), AREA_SCRIPT)] = own[-1] if own else []
        self._script_names = cache
        return cache.get(key, [])

    def object_name(self, room, region, point):
        fn, param = point
        group = getattr(self, "_ev_groups", {}).get((3, region))
        if group in (COMMON_SCRIPT, AREA_SCRIPT) and room == self.room():
            names = self.script_functions(group)
            index = fn & 0xFF
            if 0 <= index < len(names):
                name = script_thing_name(names[index], room == 141)
                if name:
                    return name
        return _colo_object_name(self, room, region, (fn & 0xFF, param))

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
        words = "%s. %s" % (place, text) if text else place
        return "%s, %d of %d" % (words, now + 1, shown) if shown > 1 else words

    def _save(self):
        save = self.m.u32(SAVEDATA_NOW)
        return save if valid(save) else 0

    def pda_label(self, position):
        """The PDA's menu; on opening, your trainer card first (shown beside it)."""
        names = ["Strategy Memo. Data on all the Pokémon you have met.",
                 "Mailbox. Your e-mail.", "Cancel"]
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

    def mail_list_label(self, position):
        save = self._save()
        if not save:
            return None
        box = save + MAILBOX_OFFSET
        count = self.m.u16(box + 0x40)
        if not 0 <= position < count:
            return "Cancel" if position == count else None
        mail = self.m.u16(box + position * 2)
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

    def menu_key_extra(self, window):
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
            return words
        if position == len(mons) or position == 6:
            return "Cancel"
        return None

    def summary_mon(self):
        return None

    def summary_label(self, page):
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

    def bag_list_label(self, position):
        return ""          # the bag is read by watch_bag (pocket, highlighted thing, its text)

    def bag(self):
        """While the bag is open: (pocket name, [(item, count)] ending with Cancel (0, 0),
        highlighted index). The window's cursor is the pocket; the row is in cursorBios'
        table, at the pocket's slot (TabTbl +0x10)."""
        if self.active_window_id() != BAG_LIST_MENU:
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
        for e in self._people_rows():
            if not e[0] or not e[0x0C] or not e[0x0D]:
                continue
            group, pid, obj = struct.unpack(">III", e[0x14:0x20])
            if group == 0:
                continue                      # you and your partners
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
        return out

    def people(self):
        room = self.room()
        return [(x, y, z, G["learned_name"](room, pid, model) or G["LOOKS"].get(model)
                 or G["MODELS"].get(model), pid, model)
                for x, y, z, pid, model in self._people_list() if model != SPARKLE_MODEL]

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

    def things(self):
        out = _colo_things(self)
        for x, y, z, name in self.sparkles():
            out.append(("treasure", name, (x, y, z),
                        [(x + dx * 14, z + dz * 14, x, z) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]))
        return out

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
    """The launcher's saved settings (what the game started with), read now and then."""
    import json, os, time
    if time.monotonic() - _PREFS[0] > 10:
        _PREFS[0] = time.monotonic()
        try:
            path = os.path.join(os.environ.get("APPDATA", ""), "colosseum-launcher", "preferences.json")
            with open(path, encoding="utf-8") as fh:
                _PREFS[1] = json.load(fh).get("settings", {})
        except (OSError, ValueError):
            pass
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
}
SCRIPT_WORDS = {"klein": "Professor Krane's", "kakureon": "Kecleon", "door": "door",
                "tv": "TV", "pc": "PC", "box": "box", "lilya": "Lily's", "mana": "Jovi's",
                "apart": "apartment", "labo": "lab", "bed": "bed", "hero": "your"}


def script_thing_name(fname, tips=False):
    """A short name for a thing from its script function's name, or None for "check" (the
    thing says what it is when checked) and for talking."""
    if fname in SCRIPT_THINGS:
        name = SCRIPT_THINGS[fname]
        return "TV with Pokémon tips" if tips and name == "TV" else name
    words = fname.split("_")
    if not words or words[0] in ("check",) and len(words) == 1 or words[0] == "talk":
        return None
    if words[0] in ("check", "watch", "open", "use", "look"):
        words = words[1:]
    while words and words[-1] in ("check", "look", "watch"):
        words = words[:-1]
    out = [SCRIPT_WORDS.get(w, w) for w in words if w]
    return " ".join(out) if out else None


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
    PARTY_MENU: "party_slot_label",
    SUMMARY_MENU: "summary_label",
    BAG_LIST_MENU: "bag_list_label",
    QUESTION_MENU: "question_label",
    PAUSE_MENU: "pause_label",
    PAUSE_MENU_PDA: "pause_label",
    PDA_MENU: "pda_label",
    MAIL_LIST_MENU_XD: "mail_list_label",
    MEMO_LIST_MENU_XD: "memo_list_label",
    MEMO_DETAIL_MENU_XD: "memo_detail_label",
    MEMO_VIEW_MENU_XD: "memo_view_label",
    MEMO_MATCHUP_MENU_XD: "memo_matchup_label",
    TIPS_MENU: "msg_list_label",
}

PICTURE_MENUS = {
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
    G["BATTLE_SPOT_FN"] = -1
    G["BATTLE_SPOTS"].clear()
    G["WORLD_MAP_ROOM"] = 910
    G["WORLD_MAP_MENU"] = WORLD_MAP_MENU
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
    M["NAME_SCREEN_ROOMS"] = {912, 900}
    M["PICKER_ROOMS"] = {912}
    M["YES_NO_MENUS"] = {53}
    M["TEXT_BOX_MENUS"] = {51}
    M["HEROES"][:] = XD_HEROES
    M["BATTLE_MENU"] = BATTLE_MENU
    M["MOVE_MENU"] = MOVE_MENU
    M["BATTLE_CHOICE_MENUS"] = {BATTLE_MENU, MOVE_MENU}
    for name in ("SHIFT_MENU", "BAG_ACTION_MENU", "PORT_LIST_MENU"):
        M[name] = -1000
    M["PARTY_MENU"] = PARTY_MENU
    M["BAG_MENU"] = BAG_LIST_MENU
    M["BATTLE_CHOICES"].update({"GIVE IN": "Give in, to give up the battle",
                                "Pokémon": "Pokémon, to switch", "ITEM": "Items"})
    M["MENU_KEYS"] = WIN_SYS + 0x14
    M["PAUSE_MENU"] = PAUSE_MENU
    M["DOOR_REACH"] = 28        # walk right through the doorway: XD's trigger is in its face
    M["DIALOGUE_WINDOW"] = DIALOGUE_MENU      # a scene starts when this opens by itself
    M["SCENE_ROOMS"].update({182, 183, 928, 937})   # opening, ending and the demos
    M["PAUSE_WRAPS"] = True
    M["PAUSE_MENUS"].update(PAUSE_MENU_IDS)
    M["CURSOR_AT"] = (0x9E, 2)
    M["NAME_HELP"] = ("Stick to choose, A to type, X for %s letters, B to delete. "
                      "Done is at the bottom right.")
