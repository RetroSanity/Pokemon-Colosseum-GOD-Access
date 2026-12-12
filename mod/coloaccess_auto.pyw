"""Colosseum PC Access, started with Windows: it waits, with no window, and runs the mod
whenever Pokemon Colosseum (colosseum.exe) or Pokemon XD: Gale of Darkness (xd.exe), the
PC ports from the Colosseum Launcher, is running. It picks the game by itself.

Each time a game starts, the mod is run fresh for it, and it stops when the game closes.
When the mod's files are updated while you play, it restarts by itself to pick the update
up. Each time Colosseum starts, it first looks for an update on GitHub
(coloaccess/updater.py).

XD runs the same code set up for XD (XD PC Access): its data, settings, log and what it
learns are in the "XD PC Access" folder next to this one, or in an "xd" folder inside this
one. Without either, XD is left alone.

This helper is started by "Colosseum PC Access (auto start).vbs" in the Windows Startup
folder (the installer puts it there); to stop it starting with Windows, delete that file.
"""
import ctypes
import logging
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

# Only one of these at a time.
_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "ColosseumPCAccessAutoStart")
if ctypes.windll.kernel32.GetLastError() == 183:      # already exists
    sys.exit(0)

from coloaccess.procmem import find_pid                 # noqa: E402

LOG_FILE = os.path.join(HERE, "coloaccess.log")
logging.basicConfig(filename=LOG_FILE, level=logging.DEBUG, encoding="utf-8",
                    format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.info("auto start waiting for a game")

PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(PYTHONW):
    PYTHONW = sys.executable


def xd_folder():
    """Where XD PC Access keeps its data, settings and log, or None."""
    for folder in (os.path.join(os.path.dirname(HERE), "XD PC Access"), os.path.join(HERE, "xd")):
        if os.path.isdir(os.path.join(folder, "xddata")):
            return folder
    return None


def game_running():
    """("colosseum" or "xd", the folder the mod runs in, its environment), or None."""
    if find_pid("colosseum.exe"):
        env = os.environ.copy()
        for name in ("COLOACCESS_GAME", "COLOACCESS_ROOT", "COLOACCESS_DATA"):
            env.pop(name, None)
        return "colosseum", HERE, env
    if find_pid("xd.exe"):
        folder = xd_folder()
        if folder:
            env = os.environ.copy()
            env.update({"COLOACCESS_GAME": "xd", "COLOACCESS_ROOT": folder,
                        "COLOACCESS_DATA": os.path.join(folder, "xddata"), "PYTHONPATH": HERE})
            return "xd", folder, env
    return None


def mod_files_time(game, folder):
    """When the mod's files last changed, so an update restarts it by itself."""
    newest = 0.0
    folders = [os.path.join(HERE, "coloaccess")]
    if game == "xd":
        folders.append(os.path.join(folder, "xddata"))
    for path in folders:
        try:
            names = os.listdir(path)
        except OSError:
            continue
        for name in names:
            if name.endswith((".py", ".json")):
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(path, name)))
                except OSError:
                    pass
    return newest


while True:
    try:
        found = game_running()
        if found:
            game, folder, env = found
            if game == "colosseum":
                try:
                    from coloaccess import updater
                    updater.check(say=logging.info)
                except Exception:
                    logging.exception("update check")
            logging.info("running the mod for %s", game)
            # The mod, fresh, for as long as the game runs (it returns when the game closes,
            # or straight away if a copy started by hand is already running).
            started = mod_files_time(game, folder)
            began = time.time()
            child = subprocess.Popen([PYTHONW, "-c", "from coloaccess import main; main.run_auto()"],
                                     cwd=folder, env=env)
            while child.poll() is None:
                time.sleep(2)
                if mod_files_time(game, folder) != started:
                    time.sleep(2)            # let the rest of an update finish arriving
                    logging.info("the mod was updated: restarting it")
                    child.terminate()
                    child.wait(10)
                    break
            else:
                if time.time() - began < 10 and game_running():
                    time.sleep(15)       # (another copy has the game: don't keep starting new ones)
    except Exception:
        logging.exception("auto start")
    time.sleep(3)
