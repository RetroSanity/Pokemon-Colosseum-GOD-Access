"""Colosseum PC Access, started with Windows: it waits, with no window, and runs the mod
whenever Pokemon Colosseum (the PC port, colosseum.exe) is running.

Each time the game starts, the mod is run fresh, and it stops when the game closes. When
the mod's files are updated while you play, it restarts by itself to pick the update up.
Each time the game starts, it first looks for an update on GitHub (coloaccess/updater.py).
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
logging.info("auto start waiting for the game")

PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(PYTHONW):
    PYTHONW = sys.executable

def mod_files_time():
    """When the mod's files last changed, so an update restarts it by itself."""
    newest = 0.0
    folder = os.path.join(HERE, "coloaccess")
    for name in os.listdir(folder):
        if name.endswith((".py", ".json")):
            try:
                newest = max(newest, os.path.getmtime(os.path.join(folder, name)))
            except OSError:
                pass
    return newest


while True:
    try:
        if find_pid():
            try:
                from coloaccess import updater
                updater.check(say=logging.info)
            except Exception:
                logging.exception("update check")
            # The mod, fresh, for as long as the game runs (it returns when the game closes,
            # or straight away if a copy started by hand is already running).
            started = mod_files_time()
            child = subprocess.Popen([PYTHONW, "-c", "from coloaccess import main; main.run_auto()"], cwd=HERE)
            while child.poll() is None:
                time.sleep(2)
                if mod_files_time() != started:
                    time.sleep(2)            # let the rest of an update finish arriving
                    logging.info("the mod was updated: restarting it")
                    child.terminate()
                    child.wait(10)
                    break
    except Exception:
        logging.exception("auto start")
    time.sleep(3)
