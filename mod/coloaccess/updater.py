"""Keeps the mod up to date from its GitHub page (Pokemon Colosseum GOD Access).

The mod's files are kept on the page's main branch, in the "mod" folder, with a list of
them (mod/manifest.txt): the version, then each file with its SHA-256 and size. This
compares that list with the files here and downloads the ones that differ. It runs when
the game starts (from coloaccess_auto.pyw) and from "Start Colosseum PC Access.bat";
the mod itself then says "Updated to version ...". Your own files (settings, logs,
pictures, what the mod has learned) are never replaced: the names it has learned are
merged with the ones that come with the update.

A copy with a "dev" folder (the mod's own development copy) or a file called
no_updates.txt is never updated.

Run "python -m coloaccess.updater" to check now.
"""
import hashlib
import json
import logging
import os
import sys
import tempfile
import time
import urllib.parse
import urllib.request

from . import profile
from .version import VERSION

REPO = "RetroSanity/Pokemon-Colosseum-GOD-Access"
RAW = "https://raw.githubusercontent.com/%s/main/mod/" % REPO
ROOT = profile.CODE_ROOT
NOTE = os.path.join(ROOT, "update_note.txt")        # what to say when the mod next starts
LAST = os.path.join(ROOT, "update_check.txt")       # when it last looked
EVERY = 10 * 60                                     # seconds between looks
MERGE = ("learned_names.json", "learned_things.json")

log = logging.getLogger("update")


def is_dev_copy():
    return (os.path.isdir(os.path.join(ROOT, "dev"))
            or os.path.exists(os.path.join(ROOT, "no_updates.txt")))


def _get(path, timeout=30):
    url = RAW + urllib.parse.quote(path) + "?t=%d" % int(time.time())
    req = urllib.request.Request(url, headers={"User-Agent": "ColosseumPCAccess/" + VERSION,
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def _sha(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


def parse_manifest(text):
    version, files = None, []
    for line in text.splitlines():
        parts = line.split(" ", 3)
        if parts[0] == "version" and len(parts) > 1:
            version = parts[1]
        elif parts[0] == "file" and len(parts) == 4:
            files.append((parts[1], int(parts[2]), parts[3]))
    return version, files


def merge_json(shipped_path, local_path):
    """Add what's in the shipped file to the local one, keeping everything already there."""
    with open(shipped_path, encoding="utf-8") as fh:
        new = json.load(fh)
    try:
        with open(local_path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    if not isinstance(old, dict) or not isinstance(new, dict):
        return
    for key, value in new.items():
        old.setdefault(key, value)
    with open(local_path, "w", encoding="utf-8") as fh:
        json.dump(old, fh, indent=1, ensure_ascii=False)


def check(force=False, say=print):
    """Look for an update and put it in. Returns the new version, or None."""
    if is_dev_copy():
        say("This is a development copy, so it is not updated.")
        return None
    if not force:
        try:
            if time.time() - os.path.getmtime(LAST) < EVERY:
                return None
        except OSError:
            pass
    try:
        with open(LAST, "w") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S"))
    except OSError:
        pass
    try:
        version, files = parse_manifest(_get("manifest.txt").decode("utf-8"))
    except Exception as exc:
        log.info("no update check: %s", exc)
        say("Could not check for updates: %s" % exc)
        return None
    if not files:
        return None
    changed = 0
    failed = []
    for sha, size, rel in files:
        local = os.path.join(ROOT, *rel.split("/"))
        merge = rel in MERGE and os.path.exists(local)
        tmp = None
        if not merge and _sha(local) == sha:
            continue
        try:
            data = _get(rel, timeout=120)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("download did not match")
            os.makedirs(os.path.dirname(local), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(local), suffix=".new")
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            if merge:
                before = _sha(local)
                merge_json(tmp, local)
                os.remove(tmp)
                if _sha(local) == before:
                    continue
            else:
                os.replace(tmp, local)
            changed += 1
            log.info("updated %s", rel)
        except Exception as exc:
            failed.append(rel)
            log.warning("could not update %s: %s", rel, exc)
            if tmp and os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    if changed and version and version != VERSION:
        try:
            with open(NOTE, "w", encoding="utf-8") as fh:
                fh.write(version)
        except OSError:
            pass
        say("Updated to version %s." % version)
        return version
    if failed:
        say("Some files could not be updated: %s" % ", ".join(failed))
    elif not changed:
        say("Colosseum PC Access %s is up to date." % VERSION)
    return None


def take_note():
    """The version just updated to, once (for the mod to say), or None."""
    try:
        with open(NOTE, encoding="utf-8") as fh:
            version = fh.read().strip()
        os.remove(NOTE)
        return version or None
    except OSError:
        return None


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "merge":
        merge_json(sys.argv[2], sys.argv[3])
    else:
        check(force=True)
