"""Reading the GameCube memory of the native PC port (colosseum.exe).

The port keeps the game's memory laid out as on the GameCube: big-endian, at the
game's own addresses (0x80000000 and up). This finds where that memory sits in
the colosseum.exe process and reads it with ReadProcessMemory.
"""
import ctypes
import os
import struct
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
PROCESS_QUERY_INFORMATION = 0x0400
TH32CS_SNAPPROCESS = 0x2
MEM_COMMIT = 0x1000

from . import profile
GAME_EXE = profile.EXE
GAME_ID = profile.GAME_ID
RAM_START = 0x80000000
RAM_SIZE = 0x01800000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_uint64), ("AllocationBase", ctypes.c_uint64),
                ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                ("RegionSize", ctypes.c_uint64), ("State", wintypes.DWORD),
                ("Protect", wintypes.DWORD), ("Type", wintypes.DWORD)]


kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_uint64, ctypes.c_void_p,
                                       ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_uint64, ctypes.c_void_p,
                                        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_uint64,
                                    ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]


def find_pid(name=GAME_EXE):
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    found = None
    try:
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == name:
                found = entry.th32ProcessID
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return found


class Process:
    """An open colosseum.exe, with the host address of the game's RAM."""

    def __init__(self):
        self.pid = None
        self.handle = None
        self.base = None          # host address of guest 0x80000000
        self.writable = False

    def close(self):
        if self.handle:
            kernel32.CloseHandle(self.handle)
        self.handle = None
        self.pid = None
        self.base = None

    def alive(self):
        if not self.handle:
            return False
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code)):
            return False
        return code.value == 259  # STILL_ACTIVE

    def raw(self, host_addr, size):
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if not kernel32.ReadProcessMemory(self.handle, host_addr, buf, size, ctypes.byref(got)):
            raise OSError("ReadProcessMemory failed at %X (error %d)" % (host_addr, ctypes.get_last_error()))
        return buf.raw[:got.value]

    def regions(self):
        mbi = MEMORY_BASIC_INFORMATION()
        addr = 0
        while addr < 0x7FFFFFFF0000:
            if not kernel32.VirtualQueryEx(self.handle, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            yield mbi.BaseAddress, mbi.RegionSize, mbi.State, mbi.Protect, mbi.Type
            addr = mbi.BaseAddress + mbi.RegionSize

    def _looks_like_ram(self, host):
        try:
            return self.raw(host, 6) == GAME_ID
        except OSError:
            return False

    def find_base(self):
        # Most likely the port maps the game's memory at its own address.
        for guess in (RAM_START, 0x100000000 + RAM_START):
            if self._looks_like_ram(guess):
                return guess
        # Otherwise look for a committed block that starts with the game's ID.
        for base, size, state, prot, typ in self.regions():
            if state == MEM_COMMIT and size >= 0x10000 and self._looks_like_ram(base):
                return base
        return None

    def attach(self):
        if self.handle and self.alive() and self.base is not None:
            return True
        self.close()
        pid = find_pid()
        if not pid:
            return False
        access = PROCESS_VM_READ | PROCESS_QUERY_INFORMATION
        h = kernel32.OpenProcess(access | PROCESS_VM_WRITE | PROCESS_VM_OPERATION, False, pid)
        self.writable = bool(h)
        if not h:
            h = kernel32.OpenProcess(access, False, pid)
        if not h:
            return False
        self.pid, self.handle = pid, h
        self.base = self.find_base()
        if self.base is None:
            return False
        return True

    def read(self, addr, size):
        return self.raw(self.base + (addr - RAM_START), size)

    def write(self, addr, data):
        got = ctypes.c_size_t()
        buf = ctypes.create_string_buffer(bytes(data), len(data))
        if not kernel32.WriteProcessMemory(self.handle, self.base + (addr - RAM_START), buf,
                                           len(data), ctypes.byref(got)):
            raise OSError("WriteProcessMemory failed (error %d)" % ctypes.get_last_error())
        return got.value
