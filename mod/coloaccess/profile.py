"""Which game the mod is for, and where its files are.

The same code serves Pokemon Colosseum and Pokemon XD: Gale of Darkness (both native PC
ports from the Colosseum Launcher). The XD mod ("XD PC Access") sets COLOACCESS_GAME=xd and
points COLOACCESS_ROOT at its own folder (settings, log, what it learns, captures) and
COLOACCESS_DATA at its data (names and descriptions); otherwise it's Colosseum, with
everything in and beside this folder.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_ROOT = os.path.dirname(HERE)          # the Colosseum mod's folder: shared DLLs in lib

GAME = os.environ.get("COLOACCESS_GAME", "colosseum").lower()
XD = GAME == "xd"
ROOT = os.environ.get("COLOACCESS_ROOT") or CODE_ROOT
DATA = os.environ.get("COLOACCESS_DATA") or HERE
LIB = os.path.join(CODE_ROOT, "lib")

EXE = "xd.exe" if XD else "colosseum.exe"
GAME_ID = b"GXXE01" if XD else b"GC6E01"
TITLE = "XD PC Access" if XD else "Colosseum PC Access"
GAME_NAME = "Pokemon XD" if XD else "Pokemon Colosseum"
LOG_NAME = "xdaccess.log" if XD else "coloaccess.log"
PID_NAME = "xdaccess.pid" if XD else "coloaccess.pid"


def data(name):
    return os.path.join(DATA, name)


def user(name):
    return os.path.join(ROOT, name)
