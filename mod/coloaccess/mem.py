"""Reading the game's memory from the running PC port (colosseum.exe)."""
import logging
import struct
import time

from .procmem import Process, GAME_ID

log = logging.getLogger("mem")

RAM_START = 0x80000000
RAM_END = 0x81800000
# The port gives REL modules fixed homes just above the 24 MB of main memory.
REL_END = 0x82000000


class NotReady(Exception):
    """Pokemon Colosseum (the PC port) is not running right now."""


# The port keeps some data of its own (such as its added screens' texts) in game-addressable
# memory below the game's: 0x70000000 up to main memory.
LOW_START = 0x70000000


def valid(addr):
    return RAM_START <= addr < REL_END


def readable(addr):
    return LOW_START <= addr < REL_END


class Memory:
    def __init__(self):
        self._next_try = 0.0
        self.ready = False
        self.proc = Process()

    def connect(self):
        """Make sure we are attached to colosseum.exe with the game's memory found."""
        if self.ready and self.proc.alive():
            return True
        now = time.monotonic()
        if now < self._next_try:
            return False
        self._next_try = now + 2.0
        try:
            if self.proc.attach() and self.proc.read(RAM_START, 6) == GAME_ID:
                self.ready = True
                return True
        except Exception as exc:  # the game closed or is still starting
            log.debug("attach failed: %s", exc)
            self.proc.close()
        self.ready = False
        return False

    def lost(self):
        self.ready = False
        self.proc.close()

    # -- raw reads. All of these raise NotReady when the game has gone away.

    def read(self, addr, size):
        if not readable(addr) or not readable(addr + size - 1):
            raise ValueError("address out of range: %08X" % addr)
        try:
            return self.proc.read(addr, size)
        except Exception as exc:
            if not self.proc.alive():
                self.ready = False
                raise NotReady(str(exc))
            raise ValueError("unreadable address %08X: %s" % (addr, exc))

    def write(self, addr, data):
        return self.proc.write(addr, data)

    def u8(self, addr):
        return self.read(addr, 1)[0]

    def s8(self, addr):
        return struct.unpack(">b", self.read(addr, 1))[0]

    def u16(self, addr):
        return struct.unpack(">H", self.read(addr, 2))[0]

    def u32(self, addr):
        return struct.unpack(">I", self.read(addr, 4))[0]

    def s32(self, addr):
        return struct.unpack(">i", self.read(addr, 4))[0]

    def f32(self, addr):
        return struct.unpack(">f", self.read(addr, 4))[0]

    def lptr(self, addr):
        """A pointer that may also point at the port's own memory below the game's (such as
        some menus' data), or 0."""
        p = self.u32(addr)
        return p if readable(p) else 0

    def ptr(self, addr):
        """Read a pointer, returning 0 if it does not point into game memory."""
        p = self.u32(addr)
        return p if valid(p) else 0
