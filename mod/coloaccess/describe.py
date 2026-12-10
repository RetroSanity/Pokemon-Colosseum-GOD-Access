"""Audio descriptions: short written descriptions of what happens on screen in story scenes.

They live in descriptions.json next to this file:

    {"pages": [{"msg": 1234, "page": 1, "text": "Wes climbs off the motorbike."}, ...],
     "rooms": [{"room": 12, "text": "..."}, ...]}

A page entry's "text" is spoken just before that page of that message (pages count from 1),
and its "after" when the text box closes on that page.
A room entry with "look": true says how that area looks; it is only read when you hold
LB + RB (never by itself on arriving). Other room entries are spoken that many seconds ("at")
after arriving (for movies, which are areas of their own); with "once": true only on the
first visit each time the mod is started. Descriptions can be switched off with the 9 key.
"""
import json
import logging
import os

HERE = os.path.dirname(os.path.abspath(__file__))
from . import profile
FILE = profile.data("descriptions.json")
SETTINGS = profile.user("settings.json")

log = logging.getLogger("describe")


def page_number(raw_before):
    """Which page a text box is on: one more than the page breaks before it."""
    n = 1
    i = 0
    data = raw_before
    while i + 2 < len(data):
        if data[i] == 0xFF and data[i + 1] == 0xFF:
            code = data[i + 2]
            if code == 0x03:
                n += 1
            from .text import code_length
            i += 3 + code_length(code)
            continue
        i += 2
    return n


class Descriptions:
    def __init__(self):
        self.pages = {}
        self.afters = {}
        self.rooms = {}
        self.looks = {}
        self.on = True
        self.rooms_said = set()
        self.load()
        try:
            with open(SETTINGS, encoding="utf-8") as fh:
                self.on = json.load(fh).get("descriptions", True)
        except (OSError, ValueError):
            pass

    def load(self):
        try:
            with open(FILE, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            log.warning("no descriptions: %s", exc)
            return
        self.pages = {(e["msg"], e.get("page", 1)): e["text"] for e in data.get("pages", []) if e.get("text")}
        self.afters = {(e["msg"], e.get("page", 1)): e["after"] for e in data.get("pages", []) if e.get("after")}
        self.rooms = {}
        self.looks = {}
        for e in data.get("rooms", []):
            if e.get("look"):
                self.looks.setdefault(e["room"], []).append(e["text"])
                continue
            self.rooms.setdefault(e["room"], []).append((e.get("at", 0), e["text"], bool(e.get("once"))))
        for lines in self.rooms.values():
            lines.sort()
        log.info("%d page descriptions, %d timed area descriptions, %d area looks",
                 len(self.pages), len(self.rooms), len(self.looks))

    def toggle(self):
        self.on = not self.on
        try:
            settings = {}
            if os.path.exists(SETTINGS):
                with open(SETTINGS, encoding="utf-8") as fh:
                    settings = json.load(fh)
            settings["descriptions"] = self.on
            with open(SETTINGS, "w", encoding="utf-8") as fh:
                json.dump(settings, fh)
        except (OSError, ValueError):
            pass
        return self.on

    def after_page(self, msg_id, page):
        """Said when that page's text box closes (what happens once the talking stops)."""
        if not self.on:
            return None
        return self.afters.get((msg_id, page))

    def for_page(self, msg_id, page):
        if not self.on:
            return None
        return self.pages.get((msg_id, page))

    def area_text(self, room):
        """How an area looks (read when you hold LB + RB)."""
        lines = self.looks.get(room, [])
        return " ".join(lines) if lines else None

    def enter_room(self, room, now):
        """Arriving in an area: its timed lines start counting from now."""
        self.room = room
        self.room_since = now
        self.room_next = 0

    def due(self, room, now):
        """The area's lines whose time has come (each said once per visit)."""
        if not self.on or getattr(self, "room", None) != room:
            return []
        lines = self.rooms.get(room, [])
        out = []
        while self.room_next < len(lines) and now - self.room_since >= lines[self.room_next][0]:
            at, text, once = lines[self.room_next]
            self.room_next += 1
            if once:
                if (room, text) in self.rooms_said:
                    continue
                self.rooms_said.add((room, text))
            out.append(text)
        return out
