"""Riding moving platforms with auto walk (Pokemon XD, Citadark Isle's fourth floor).

The platforms on the fourth floor move on their own: lifts that rise and sink between the
cave floor and the high ledges, and one that slides along the east side to the lift up to
the fifth floor. When you auto walk to something on another ledge (or down on the floor),
the mod walks you to where a platform stops, waits for it to stop beside you, steps on,
rides it, and steps off at the right stop, then walks the rest of the way.

Each area here is a list of named parts (where you can stand) and plans: the steps to get
from one part to another. The steps run on pushpuzzle.Run (see there for "path", "to" and
"auto"), plus:
    ("wait", x, y, z, words)   wait for a platform to stop at (x, y, z)
    ("board", x, y, z)         step onto the platform stopped at (x, y, z)
    ("ride", x, y, z, words)   stay on it until you've come to (x, y, z) and it has stopped
    ("off", x, z)              step off it, to (x, z)
"""

import logging
import math
import time

from .pushpuzzle import Run

PLATFORM = 7992            # the moving platforms' model

# Citadark Isle, fourth floor (area 82).
#   A: lift in the north-west: cave floor (y 0) to the north-west ledge (y 90), at (-125, -125)
#   B: lift in the south-east: cave floor to the east ledge, at (95, 25)
#   D: slides along the east side at y 90, from z -5 (by B's top) to z -96 (by the lift up)
FLOOR_A = (-125.0, -95.0)      # stand here on the cave floor to get on A
LEDGE_A = (-98.0, -123.0)      # ... and here on the north-west ledge
FLOOR_B = (95.0, 50.0)         # stand here on the cave floor to get on B
LANDING = (98.0, -120.0)       # the ledge with the lift up to the fifth floor


def _part82(x, y, z):
    if y < 40:
        # the cave floor is in two parts, joined only by the ledge outside (area 88): the
        # spiral, under the north-west lift, and the passage up to the south-east lift
        return "east floor" if x > 27 else "spiral floor"
    if x < -30:
        return "north-west ledge"
    if x > 60 and z < -100:
        return "lift ledge"
    return None                # (on a platform, or somewhere else up high)


_A_UP = [("path",) + FLOOR_A,
         ("wait", -125.0, 0.0, -125.0, "Waiting for the lift platform to come down."),
         ("board", -125.0, 0.0, -125.0),
         ("ride", -125.0, 90.0, -125.0, "On the platform. Going up."),
         ("off",) + LEDGE_A]
_A_DOWN = [("path",) + LEDGE_A,
           ("wait", -125.0, 90.0, -125.0, "Waiting for the lift platform to come up."),
           ("board", -125.0, 90.0, -125.0),
           ("ride", -125.0, 0.0, -125.0, "On the platform. Going down."),
           ("off",) + FLOOR_A]
_B_UP = [("path",) + FLOOR_B,
         ("wait", 95.0, 0.0, 25.0, "Waiting for the lift platform to come down."),
         ("board", 95.0, 0.0, 25.0),
         ("ride", 95.0, 90.0, 25.0, "On the platform. Going up."),
         ("wait", 95.0, 90.0, -5.0, "At the top. Waiting for the next platform."),
         ("board", 95.0, 90.0, -5.0),
         ("ride", 95.0, 90.0, -96.0, "On the next platform. Going north."),
         ("off",) + LANDING]
_B_DOWN = [("path",) + LANDING,
           ("wait", 95.0, 90.0, -96.0, "Waiting for the platform to come to the ledge."),
           ("board", 95.0, 90.0, -96.0),
           ("ride", 95.0, 90.0, -5.0, "On the platform. Going south."),
           ("wait", 95.0, 90.0, 25.0, "Waiting for the lift platform."),
           ("board", 95.0, 90.0, 25.0),
           ("ride", 95.0, 0.0, 25.0, "On the lift platform. Going down."),
           ("off",) + FLOOR_B]
# (out by one door to the ledge outside, area 88, and back in by the other)
_TO_EAST = ("door", (-20.0, 140.0), 88, (-5.0, -78.0),
            "The cave floor here doesn't join the other lift, so first out onto the ledge "
            "outside and back in by the other door.")
_TO_WEST = ("door", (40.0, 140.0), 88, (-64.0, -78.0),
            "The cave floor here doesn't join the other lift, so first out onto the ledge "
            "outside and back in by the other door.")

AREAS = {
    82: {
        "part": _part82,
        # (where you are, where it is) -> the next leg; after each leg it plans again
        "hops": {
            ("spiral floor", "north-west ledge"): _A_UP,
            ("north-west ledge", "spiral floor"): _A_DOWN,
            ("east floor", "lift ledge"): _B_UP,
            ("lift ledge", "east floor"): _B_DOWN,
            ("spiral floor", "east floor"): _TO_EAST,
            ("spiral floor", "lift ledge"): _TO_EAST,
            ("east floor", "spiral floor"): _TO_WEST,
            ("east floor", "north-west ledge"): _TO_WEST,
            ("north-west ledge", "east floor"): _A_DOWN,
            ("north-west ledge", "lift ledge"): _A_DOWN,
            ("lift ledge", "spiral floor"): _B_DOWN,
            ("lift ledge", "north-west ledge"): _B_DOWN,
        },
    },
}


def plan_for(room, hero, pos):
    """The next leg from where you are towards pos: a list of steps (ending in ("auto",),
    which plans again), or a ("door", ...) detour through another area; None when no
    platforms are needed."""
    area = AREAS.get(room)
    if not area or not hero or not pos:
        return None
    here = area["part"](hero[0], hero[1], hero[2])
    there = area["part"](pos[0], pos[1] if len(pos) > 2 else 0.0, pos[2] if len(pos) > 2 else pos[1])
    if here is None or there is None or here == there:
        return None
    hop = area["hops"].get((here, there))
    if hop is None:
        return None
    if isinstance(hop, tuple):
        return hop
    return list(hop) + [("auto",)]


class PlatformRun(Run):
    """A ride, stepped by the mod's tick like a crate puzzle."""

    WHAT = "the platform ride"

    def __init__(self, main, room, steps):
        super().__init__(main, {}, room)
        self.steps = steps
        self.platforms = []          # [(x, y, z)] of the moving platforms now
        self.seen = {}               # where each stop's platform was last tick
        self.said = None
        self.tries = 0
        self.limit = 240

    def _say(self, words):
        if words and words != self.said:
            self.said = words
            self.main.speech.say(words, interrupt=False)

    def _platform_at(self, x, y, z, tol=4.0):
        best = None
        for p in self.platforms:
            d = math.hypot(p[0] - x, p[2] - z) + abs(p[1] - y)
            if d < tol and (best is None or d < best[0]):
                best = (d, p)
        return best[1] if best else None

    def tick(self, hero, crates):
        main = self.main
        now = time.monotonic()
        if self.room != main.room:
            main.walker.release()
            return "The area changed before the ride was done."
        if self.i >= len(self.steps):
            main.walker.release()
            return "done"
        if now - self.t0 > 240:
            main.walker.release()
            return "The platform ride is taking too long, so I've stopped."
        step = self.steps[self.i]
        kind = step[0]
        up, right = main.screen_axes(hero)
        if kind == "wait":
            x, y, z = step[1:4]
            main.walker.release()
            self._say(step[4])
            p = self._platform_at(x, y, z)
            last = self.seen.get(self.i)
            self.seen[self.i] = p
            if p is not None and last is not None and \
                    abs(p[0] - last[0]) + abs(p[1] - last[1]) + abs(p[2] - last[2]) < 0.2:
                self._next(now)                       # there, and stopped
                return None
            if now - self.step_t > 60:
                return "The platform didn't come, so I've stopped."
            return None
        if kind == "board":
            x, y, z = step[1:4]
            p = self._platform_at(x, y, z, tol=8.0)
            if p is None:
                # (the platform you stand on drops out of the list of things: you're on it)
                if abs(hero[1] - y) < 3 and math.hypot(hero[0] - x, hero[2] - z) < 9:
                    main.walker.release()
                    self._next(now)
                    return None
            elif abs(hero[1] - p[1]) < 3 and math.hypot(hero[0] - p[0], hero[2] - p[2]) < 3:
                main.walker.release()
                self._next(now)
                return None
            if p is None or now - self.step_t > 3.0:
                # it went without you: wait for it to come back
                main.walker.release()
                self.tries += 1
                if self.tries > 3:
                    return "I couldn't get onto the platform, so I've stopped."
                self._say("Missed it. Waiting for it to come back.")
                self.i -= 1
                self.seen.pop(self.i, None)
                self.step_t = now
                return None
            dx, dz = p[0] - hero[0], p[2] - hero[2]
            main.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
            return None
        if kind == "ride":
            x, y, z = step[1:4]
            main.walker.release()
            self._say(step[4])
            if math.hypot(hero[0] - x, hero[2] - z) < 8 and abs(hero[1] - y) < 3:
                last = self.seen.get(self.i)
                self.seen[self.i] = tuple(hero[:3])
                if last is not None and abs(last[0] - hero[0]) + abs(last[1] - hero[1]) + abs(last[2] - hero[2]) < 0.2:
                    self._next(now)
                return None
            if now - self.step_t > 60:
                return "The platform didn't get there, so I've stopped."
            return None
        if kind == "off":
            x, z = step[1], step[2]
            dx, dz = x - hero[0], z - hero[2]
            if math.hypot(dx, dz) < 4:
                main.walker.release()
                self._say("Off the platform.")
                self._next(now)
                return None
            if now - self.step_t > 3.0:
                main.walker.release()
                return "I couldn't step off the platform, so I've stopped."
            main.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
            return None
        result = super().tick(hero, crates)
        if isinstance(result, str):
            result = result.replace("solving the crate puzzle", "the platform ride") \
                .replace("the way to the crate", "the way to the platform")
        return result

    def _next(self, now):
        logging.info("platform ride: step %d done %r", self.i, self.steps[self.i] if self.i < len(self.steps) else None)
        self.i += 1
        self.step_t = now
        self.best = None
