"""Pictures of story scenes, so Claude can write audio descriptions for them later.

While you play, this saves a small picture of the game at each new line of dialogue,
and every couple of seconds while a scene or movie plays with no text. Each picture is
listed in captures/index.jsonl with where you were and the line that was showing.
Lines already pictured (in this or an earlier session) are not pictured again.
Press 8 to turn it off or on; the mod remembers.
"""
import ctypes
import json
import math
import logging
import os
import queue
import threading
import time
from ctypes import wintypes

from . import profile
ROOT = profile.ROOT
FOLDER = os.path.join(ROOT, "captures")
INDEX = os.path.join(FOLDER, "index.jsonl")
SETTINGS = os.path.join(ROOT, "settings.json")

log = logging.getLogger("capture")
user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")

SCALE = 0.5
FRAME_EVERY = 2.0       # seconds between pictures of a scene with no text
PAGE_DELAY = 0.9        # wait for a page's text to finish appearing
AREA_SHOTS = 4          # pictures of each area without a description, for writing one
AREA_APART = 45.0       # how far apart (world units) you stand for each of them

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class BIH(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("a", wintypes.LONG), ("b", wintypes.LONG), ("c", wintypes.DWORD), ("d", wintypes.DWORD)]


def window_of(pid):
    found = []

    def cb(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            found.append(hwnd)
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found[0] if found else None


def grab(hwnd, path):
    """Save a picture of the game window (PrintWindow: windows on top don't hide it)."""
    from PIL import Image
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    if w <= 0 or h <= 0:
        return False
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    try:
        user32.PrintWindow(hwnd, mdc, 3)
        bih = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)
    img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    img = img.resize((int(w * SCALE), int(h * SCALE)))
    img.save(path, quality=80)
    return True


class Capturer:
    def __init__(self):
        self.on = True
        try:
            with open(SETTINGS, encoding="utf-8") as fh:
                self.on = json.load(fh).get("captures", True)
        except (OSError, ValueError):
            pass
        self.done = set()           # (msg, page) already pictured
        self.count = 0
        try:
            with open(INDEX, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if e.get("msg") is not None:
                        self.done.add((e["msg"], e.get("page", 1)))
                    self.count += 1
        except OSError:
            pass
        self.people_done = set()    # people's models already pictured
        self.areas_done = {}        # area -> where you stood for each picture of it
        try:
            with open(INDEX, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    for person in e.get("people", []):
                        self.people_done.add(person["model"])
                    if e.get("kind") == "area":
                        self.areas_done.setdefault(e.get("room"), []).append(e.get("hero") or [0, 0, 0])
        except OSError:
            pass
        self.pending = None         # (due, key, meta) for a page waiting to finish typing
        self.last_frame = 0.0
        self.jobs = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    def toggle(self):
        self.on = not self.on
        try:
            settings = {}
            if os.path.exists(SETTINGS):
                with open(SETTINGS, encoding="utf-8") as fh:
                    settings = json.load(fh)
            settings["captures"] = self.on
            with open(SETTINGS, "w", encoding="utf-8") as fh:
                json.dump(settings, fh)
        except (OSError, ValueError):
            pass
        return self.on

    def _work(self):
        while True:
            pid, meta = self.jobs.get()
            try:
                hwnd = window_of(pid)
                if not hwnd:
                    continue
                os.makedirs(FOLDER, exist_ok=True)
                self.count += 1
                name = time.strftime("%Y%m%d-%H%M%S") + "-%05d.jpg" % self.count
                if grab(hwnd, os.path.join(FOLDER, name)):
                    meta["shot"] = name
                    meta["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    with open(INDEX, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
            except Exception:
                log.exception("picture failed")

    def people(self, pid, room, place, people, hero, camera, looks):
        """A picture of an area with people in it whose looks are not written yet."""
        if not self.on:
            return False
        new = [p for p in people if p[0] not in looks and p[0] not in self.people_done]
        if not new:
            return False
        for p in people:
            self.people_done.add(p[0])
        self.jobs.put((pid, {"kind": "people", "room": room, "place": place,
                             "hero": [round(v, 1) for v in hero[:3]],
                             "camera": [round(v, 1) for v in camera] if camera else None,
                             "people": [{"model": m, "pos": [round(x, 1), round(y, 1), round(z, 1)]}
                                        for m, x, y, z in people]}))
        return True

    def area(self, pid, room, place, hero, camera):
        """A picture of an area that has no description yet: up to AREA_SHOTS of each,
        from places well apart, so the whole area can be described."""
        if not self.on:
            return False
        spots = self.areas_done.setdefault(room, [])
        if len(spots) >= AREA_SHOTS or any(
                math.hypot(hero[0] - s[0], hero[2] - s[2]) < AREA_APART for s in spots):
            return False
        spots.append([round(v, 1) for v in hero[:3]])
        self.jobs.put((pid, {"kind": "area", "room": room, "place": place,
                             "hero": [round(v, 1) for v in hero[:3]],
                             "camera": [round(v, 1) for v in camera] if camera else None}))
        return True

    def page(self, now, msg, page, text, room, place):
        """A new page of dialogue appeared."""
        if not self.on or (msg, page) in self.done:
            self.pending = None
            return
        self.pending = (now + PAGE_DELAY, (msg, page),
                        {"kind": "page", "msg": msg, "page": page, "text": text,
                         "room": room, "place": place})

    def tick(self, now, pid, current_key, scene, room, place):
        """current_key: the (msg, page) showing now, or None. scene: a scene or movie is
        playing with nothing to read."""
        if not self.on or not pid:
            return
        if self.pending and now >= self.pending[0]:
            due, key, meta = self.pending
            self.pending = None
            if key == current_key:
                self.done.add(key)
                self.jobs.put((pid, meta))
                self.last_frame = now
        if room != getattr(self, "_room", None):
            self._room, self._room_at = room, now
        if scene and current_key is None and now - self.last_frame >= FRAME_EVERY:
            self.last_frame = now
            self.jobs.put((pid, {"kind": "frame", "room": room, "place": place,
                                 "at": round(now - self._room_at, 1)}))
