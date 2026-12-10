"""A beeping sound that leads you to the thing you picked.

It beeps faster as you get closer and is higher when the thing is ahead of you
(push up) and lower when it is behind you (push down). With Steam Audio (spatial.py)
it sounds as if it comes from the thing's direction around your head (best with
headphones); without it, it comes from the left or right speaker.
"""
import json
import logging
import os
import io
import math
import struct
import threading
import time
import wave

try:
    import winsound
except ImportError:          # not on Windows: stay silent
    winsound = None

RATE = 22050


def _tone(freq, pan, length=0.05, volume=0.35):
    """A short stereo sine beep as WAV bytes. pan -1 is left, 1 is right."""
    frames = int(RATE * length)
    left = volume * math.sqrt((1 - pan) / 2)
    right = volume * math.sqrt((1 + pan) / 2)
    data = bytearray()
    for i in range(frames):
        # A quick fade in and out stops clicks.
        env = min(1.0, i / 200, (frames - i) / 200)
        v = math.sin(2 * math.pi * freq * i / RATE) * env
        data += struct.pack("<hh", int(v * left * 32767), int(v * right * 32767))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(data))
    return out.getvalue()


def _melody(notes, length=0.09, volume=0.3):
    """Several notes, one after another, as one WAV (no gaps between them)."""
    frames = int(RATE * length)
    data = bytearray()
    for freq in notes:
        for i in range(frames):
            env = min(1.0, i / 200, (frames - i) / 200)
            v = int(math.sin(2 * math.pi * freq * i / RATE) * env * volume * 32767)
            data += struct.pack("<hh", v, v)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(data))
    return out.getvalue()


from . import profile
SETTINGS = profile.user("settings.json")


class Beacon:
    def __init__(self):
        self.binaural = None
        self.use_3d = True
        self.volume = 100             # percent, for the beeps that lead you and the arrival notes
        try:
            with open(SETTINGS, encoding="utf-8") as fh:
                saved = json.load(fh)
            self.use_3d = saved.get("beeps_3d", True)
            self.volume = int(saved.get("beep_volume", 100))
        except (OSError, ValueError, TypeError):
            pass
        try:
            from .spatial import Binaural
            self.binaural = Binaural()
            logging.info("3D beeps ready (Steam Audio)")
        except Exception as exc:
            logging.warning("3D beeps not available, using left and right: %s", exc)
        self._sound = None
        self._interval = 1.0
        self._cache = {}
        self._lock = threading.Lock()
        self._chime = None
        self._pending_chime = False
        self._tunes = {}
        self._pending_tunes = []
        if winsound:
            threading.Thread(target=self._run, daemon=True).start()

    def _save(self, key, value):
        try:
            settings = {}
            if os.path.exists(SETTINGS):
                with open(SETTINGS, encoding="utf-8") as fh:
                    settings = json.load(fh)
            settings[key] = value
            with open(SETTINGS, "w", encoding="utf-8") as fh:
                json.dump(settings, fh)
        except (OSError, ValueError):
            pass

    def change_volume(self, step):
        """Louder (step 1) or quieter (-1) by ten percent, from 10 to 100. Returns the new volume."""
        self.volume = max(10, min(100, self.volume + 10 * step))
        self._cache = {}
        self._chime = None
        self._tunes.pop("corner", None)
        self._save("beep_volume", self.volume)
        return self.volume

    def toggle_3d(self):
        """Switch between 3D beeps and plain left/right ones. Returns the new state,
        or None when 3D sound is not available."""
        if self.binaural is None:
            return None
        self.use_3d = not self.use_3d
        try:
            settings = {}
            if os.path.exists(SETTINGS):
                with open(SETTINGS, encoding="utf-8") as fh:
                    settings = json.load(fh)
            settings["beeps_3d"] = self.use_3d
            with open(SETTINGS, "w", encoding="utf-8") as fh:
                json.dump(settings, fh)
        except (OSError, ValueError):
            pass
        return self.use_3d

    def sound_for(self, ahead, right):
        """ahead and right are -1 to 1: where the thing is, stick-wise."""
        pitch = int(round((ahead + 1) * 2))          # 0 (behind) to 4 (ahead)
        if self.binaural is not None and self.use_3d:
            angle = int(round(math.degrees(math.atan2(right, ahead)) / 10.0)) * 10   # 0 ahead, 90 right
            key = ("3d", pitch, angle, self.volume)
            if key not in self._cache:
                from .spatial import beep
                try:
                    a = math.radians(angle)
                    self._cache[key] = self.binaural.render(beep(440 + pitch * 110, volume=0.5 * self.volume / 100),
                                                           math.sin(a), math.cos(a))
                except Exception:
                    logging.exception("3D beep failed")
                    self.binaural = None
            if key in self._cache:
                return self._cache[key]
        pan = int(round(max(-1.0, min(1.0, right)) * 4))  # -4 to 4
        key = (pitch, pan, self.volume)
        if key not in self._cache:
            self._cache[key] = _tone(440 + pitch * 110, pan / 4 * 0.9, volume=0.35 * self.volume / 100)
        return self._cache[key]

    def point(self, distance, ahead, right):
        """Beep towards something `distance` world units away."""
        with self._lock:
            self._sound = self.sound_for(ahead, right)
            self._interval = max(0.09, min(1.4, 0.06 + distance * 0.006))

    def quiet(self):
        with self._lock:
            self._sound = None

    def chime(self):
        """Two quick high notes: you have arrived."""
        if self._chime is None:
            v = 0.35 * self.volume / 100
            self._chime = (_tone(1175, 0, 0.07, v), _tone(1568, 0, 0.1, v))
        with self._lock:
            self._sound = None
            self._pending_chime = True

    def cue(self, name):
        """A short tune: "scene start" rises, "scene end" falls."""
        tunes = {"scene start": (523, 659, 784, 1047), "scene end": (1047, 784, 659, 523),
                 "corner": (880, 1175)}
        if name not in self._tunes:
            notes = tunes[name]
            if name == "corner":      # a quick soft double tick: turn towards the beep
                self._tunes[name] = [_melody(notes, length=0.04, volume=0.2 * self.volume / 100)]
            else:
                self._tunes[name] = [_melody(notes)]
        with self._lock:
            self._pending_tunes.append(self._tunes[name])

    def _run(self):
        last = 0.0
        while True:
            with self._lock:
                sound, interval = self._sound, self._interval
                chime, self._pending_chime = self._pending_chime, False
                tunes, self._pending_tunes = self._pending_tunes, []
            now = time.monotonic()
            try:
                for tune in tunes:
                    for part in tune:
                        winsound.PlaySound(part, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
                if chime and self._chime:
                    for part in self._chime:
                        winsound.PlaySound(part, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
                elif sound and now - last >= interval:
                    last = now
                    winsound.PlaySound(sound, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            except Exception:
                pass
            time.sleep(0.02)
