"""3D sound for the beeps, with Steam Audio (Valve's spatial audio, Apache 2.0 licence).

Steam Audio's HRTF makes a mono beep sound as if it comes from a direction around your
head: in front, behind, to the side. It works best with headphones. The beeps are made
once for each direction (every 10 degrees) and kept, so playing them costs nothing.

lib/phonon.dll is Steam Audio itself. It ships compressed (lib/phonon.dll.xz) and is
unpacked the first time it is needed.
"""
import ctypes
import io
import logging
import lzma
import math
import os
import struct
import wave
from ctypes import POINTER, c_float, c_int, c_uint, c_void_p, c_char_p

log = logging.getLogger("spatial")

from . import profile
ROOT = profile.ROOT
LIB = profile.LIB
DLL = os.path.join(LIB, "phonon.dll")

RATE = 44100
FRAME = 512
VERSION = (4 << 16) | (8 << 8) | 1          # the Steam Audio this was written for (4.8.1)


class IPLContextSettings(ctypes.Structure):
    _fields_ = [("version", c_uint), ("logCallback", c_void_p), ("allocateCallback", c_void_p),
                ("freeCallback", c_void_p), ("simdLevel", c_int), ("flags", c_int)]


class IPLAudioSettings(ctypes.Structure):
    _fields_ = [("samplingRate", c_int), ("frameSize", c_int)]


class IPLHRTFSettings(ctypes.Structure):
    _fields_ = [("type", c_int), ("sofaFileName", c_char_p), ("sofaData", c_void_p),
                ("sofaDataSize", c_int), ("volume", c_float), ("normType", c_int)]


class IPLBinauralEffectSettings(ctypes.Structure):
    _fields_ = [("hrtf", c_void_p)]


class IPLVector3(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float), ("z", c_float)]


class IPLBinauralEffectParams(ctypes.Structure):
    _fields_ = [("direction", IPLVector3), ("interpolation", c_int), ("spatialBlend", c_float),
                ("hrtf", c_void_p), ("peakDelays", POINTER(c_float))]


class IPLAudioBuffer(ctypes.Structure):
    _fields_ = [("numChannels", c_int), ("numSamples", c_int), ("data", POINTER(POINTER(c_float)))]


def _unpack():
    packed = DLL + ".xz"
    if os.path.exists(DLL) or not os.path.exists(packed):
        return
    log.info("unpacking Steam Audio")
    tmp = DLL + ".part"
    with lzma.open(packed, "rb") as src, open(tmp, "wb") as dst:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            dst.write(chunk)
    os.replace(tmp, DLL)


class Binaural:
    """Turns a mono sound into a stereo one that seems to come from a direction."""

    def __init__(self):
        _unpack()
        self.lib = ctypes.CDLL(DLL)
        L = self.lib
        L.iplContextCreate.argtypes = [POINTER(IPLContextSettings), POINTER(c_void_p)]
        L.iplHRTFCreate.argtypes = [c_void_p, POINTER(IPLAudioSettings), POINTER(IPLHRTFSettings),
                                    POINTER(c_void_p)]
        L.iplBinauralEffectCreate.argtypes = [c_void_p, POINTER(IPLAudioSettings),
                                              POINTER(IPLBinauralEffectSettings), POINTER(c_void_p)]
        L.iplBinauralEffectApply.argtypes = [c_void_p, POINTER(IPLBinauralEffectParams),
                                             POINTER(IPLAudioBuffer), POINTER(IPLAudioBuffer)]
        L.iplBinauralEffectReset.argtypes = [c_void_p]
        self.context = c_void_p()
        settings = IPLContextSettings(VERSION, None, None, None, 0, 0)
        self._check(L.iplContextCreate(ctypes.byref(settings), ctypes.byref(self.context)), "context")
        self.audio = IPLAudioSettings(RATE, FRAME)
        hrtf_settings = IPLHRTFSettings(0, None, None, 0, 1.0, 0)
        self.hrtf = c_void_p()
        self._check(L.iplHRTFCreate(self.context, ctypes.byref(self.audio), ctypes.byref(hrtf_settings),
                                    ctypes.byref(self.hrtf)), "HRTF")
        self.effect = c_void_p()
        eff = IPLBinauralEffectSettings(self.hrtf)
        self._check(L.iplBinauralEffectCreate(self.context, ctypes.byref(self.audio), ctypes.byref(eff),
                                              ctypes.byref(self.effect)), "binaural effect")
        self.inp = (c_float * FRAME)()
        self.left = (c_float * FRAME)()
        self.right = (c_float * FRAME)()
        self.in_ptrs = (POINTER(c_float) * 1)(ctypes.cast(self.inp, POINTER(c_float)))
        self.out_ptrs = (POINTER(c_float) * 2)(ctypes.cast(self.left, POINTER(c_float)),
                                               ctypes.cast(self.right, POINTER(c_float)))
        self.in_buf = IPLAudioBuffer(1, FRAME, self.in_ptrs)
        self.out_buf = IPLAudioBuffer(2, FRAME, self.out_ptrs)

    @staticmethod
    def _check(err, what):
        if err != 0:
            raise OSError("Steam Audio could not make its %s (error %d)" % (what, err))

    def render(self, mono, right, ahead):
        """mono: list of floats (-1 to 1) at 44100 Hz. right/ahead: where it comes from,
        relative to the way you face. Returns stereo 16-bit WAV bytes."""
        length = math.hypot(right, ahead) or 1.0
        # Steam Audio: x to the right, y up, -z ahead.
        params = IPLBinauralEffectParams(IPLVector3(right / length, 0.0, -ahead / length), 1, 1.0,
                                         self.hrtf, None)
        self.lib.iplBinauralEffectReset(self.effect)
        frames = (len(mono) + FRAME - 1) // FRAME + 1       # one more for the filter's tail
        data = bytearray()
        for f in range(frames):
            chunk = mono[f * FRAME:(f + 1) * FRAME]
            for i in range(FRAME):
                self.inp[i] = chunk[i] if i < len(chunk) else 0.0
            self.lib.iplBinauralEffectApply(self.effect, ctypes.byref(params),
                                            ctypes.byref(self.in_buf), ctypes.byref(self.out_buf))
            for i in range(FRAME):
                left = max(-1.0, min(1.0, self.left[i]))
                rgt = max(-1.0, min(1.0, self.right[i]))
                data += struct.pack("<hh", int(left * 32767), int(rgt * 32767))
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(bytes(data))
        return out.getvalue()


def beep(freq, length=0.06, volume=0.5):
    """A short mono sine beep with soft ends, as floats at 44100 Hz."""
    frames = int(RATE * length)
    fade = int(RATE * 0.008)
    return [math.sin(2 * math.pi * freq * i / RATE) * volume * min(1.0, i / fade, (frames - i) / fade)
            for i in range(frames)]
