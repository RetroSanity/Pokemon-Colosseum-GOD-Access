"""The crane puzzle on Citadark Isle's fifth floor (Pokemon XD, area 83).

The floor is a set of separate walkway platforms over a drop. Six cranes join them, each
between two crane stops (round signs on the railings, named crane_move_aa ... crane_move_fb
in the game). Face a stop and press A, and if that crane's hook is there, it picks you up
and carries you to its other stop; if the hook is at the other stop, nothing happens. So
which way each crane can take you depends on where its hook is, and it moves with you.

When you auto walk to something on another platform, the mod works out which cranes to
take (and in which order) from where the hooks are, walks you to each stop, faces it,
presses A, waits for the ride, and goes on. If a hook isn't where it was thought to be, it
notes that and works the way out again.

Two platforms (the north one and the south-east one) can't be reached from here with the
hooks where they start: you get to them from the sixth floor, by stepping on a light blue
platform there that drops you down; their cranes then bring you back.
"""

import logging
import math
import time
from collections import deque

from .pushpuzzle import Run

AREA = 83

# Platforms: (spoken name, a point well inside it)
PLATFORMS = {
    "east": ("the east platform, with the lift down", (89.8, -54.2)),
    "middle": ("the middle walkways", (16.2, -19.8)),
    "north": ("the north platform", (8.8, -73.8)),
    "north-west": ("the north-west platform", (-81.2, -72.2)),
    "west": ("the west platform, with the lift up", (-85.8, 49.2)),
    "south-east": ("the south-east platform", (64.2, 29.8)),
}

# Crane stops: name -> (crane, platform, (x, z) of the sign's middle, "x" or "z": the line
# the sign lies along)
STOPS = {
    "aa": ("a", "east", (58.5, -82.0), "z"),
    "ab": ("a", "middle", (31.5, -39.0), "z"),
    "ba": ("b", "north", (-3.0, -66.0), "x"),
    "bb": ("b", "middle", (-3.0, -37.0), "x"),
    "ca": ("c", "middle", (-31.5, -59.0), "z"),
    "cb": ("c", "north-west", (-62.0, -59.0), "z"),
    "da": ("d", "north-west", (-86.0, -48.0), "x"),
    "db": ("d", "west", (-86.0, -22.0), "x"),
    "ea": ("e", "west", (-67.5, -7.0), "z"),
    "eb": ("e", "east", (75.5, -7.0), "z"),
    "fa": ("f", "south-east", (58.0, 71.0), "z"),
    "fb": ("f", "middle", (12.0, 71.0), "z"),
}
# Which side of each sign you stand on to use it (the walkway side), as (x, z) out from it.
SIDES = {"aa": (0, 1), "ab": (0, 1), "ba": (1, 0), "bb": (1, 0), "ca": (0, 1), "cb": (0, 1),
         "da": (1, 0), "db": (1, 0), "ea": (0, -1), "eb": (0, -1), "fa": (0, 1), "fb": (0, 1)}
CRANES = "abcdef"
UPSTAIRS = 84                         # the sixth floor
# Platforms only reached by dropping through a light blue panel on the sixth floor: (x, z)
# of the panel
DROPS = {"north": (5.0, -70.0), "south-east": (77.0, 84.0)}
START = {c: c + "a" for c in CRANES}      # where the hooks hang when you come in


def stop_label(stop):
    """What a crane stop is called in the list: where it takes you."""
    crane, here, _, _ = STOPS[stop]
    other = crane + ("b" if stop.endswith("a") else "a")
    return "crane stop to %s" % PLATFORMS[STOPS[other][1]][0]


def platform_of(game, x, z, y=None):
    """Which platform (x, z) is on: the one you can walk to it from."""
    best = None
    for name, (_, (px, pz)) in PLATFORMS.items():
        d = math.hypot(px - x, pz - z)
        try:
            way = game.route((px, pz), (x, z), partial=False, start_y=0.0)
        except Exception:
            way = None
        if way is not None and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else None


def plan(start, goal, hooks):
    """The stops to use, in order, to get from platform start to platform goal with the
    hooks where they are ({crane: stop}); None if there's no way."""
    if start == goal:
        return []
    seen = {(start, tuple(sorted(hooks.items())))}
    q = deque([(start, dict(hooks), [])])
    while q:
        where, hk, used = q.popleft()
        for stop, (crane, plat, _, _) in STOPS.items():
            if plat != where or hk[crane] != stop:
                continue
            other = crane + ("b" if stop.endswith("a") else "a")
            there = STOPS[other][1]
            h2 = dict(hk)
            h2[crane] = other
            if there == goal:
                return used + [stop]
            key = (there, tuple(sorted(h2.items())))
            if key not in seen:
                seen.add(key)
                q.append((there, h2, used + [stop]))
    return None


class CraneRun(Run):
    """Riding the cranes to a platform, stepped by the mod's tick like a crate puzzle."""

    def __init__(self, main, room, goal, target):
        super().__init__(main, {}, room)
        self.goal = goal
        self.target = target
        self.steps = []
        self.limit = 300
        self.stage = None          # None: plan; "walk"; "face"; "ride"
        self.stop = None
        self.t = 0.0
        self.h0 = None
        self.said = None
        self.presses = 0
        self.blocks = []
        self.stuck = 0
        self.aside = (0.0, 0.0)
        self.aside_until = 0.0

    def _say(self, words, interrupt=False):
        if words and words != self.said:
            self.said = words
            self.main.speech.say(words, interrupt=interrupt)

    def _stand(self, stop, hero):
        """Where to stand to use a stop: the side of the sign you can walk to."""
        _, _, (cx, cz), line = STOPS[stop]
        sides = [(0, 1), (0, -1)] if line == "z" else [(1, 0), (-1, 0)]
        if stop in SIDES:
            sides = [SIDES[stop]] + [s for s in sides if s != SIDES[stop]]
            nx, nz = SIDES[stop]
            return cx + nx * 3.5, cz + nz * 3.5
        best = None
        for nx, nz in sides:
            sx, sz = cx + nx * 3.5, cz + nz * 3.5
            try:
                way = self.main.game.route((hero[0], hero[2]), (sx, sz), partial=False, start_y=hero[1])
            except Exception:
                way = None
            if way is not None:
                d = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(way, way[1:])) if len(way) > 1 else 0
                if best is None or d < best[0]:
                    best = (d, sx, sz)
        return best[1:] if best else None

    def _walk(self, hero, sx, sz, now):
        """Walk to (sx, sz) round walls; when stuck on a railing post, note it as in the
        way, step aside and find the way again."""
        main = self.main
        if self.legs is None:
            try:
                way = main.game.route((hero[0], hero[2]), (sx, sz), partial=False,
                                      start_y=hero[1], blocks=list(self.blocks))
            except Exception:
                way = None
            if way is None:
                main.walker.release()
                return "I can't find the way to the crane stop."
            self.legs = [tuple(w[:2]) for w in way[1:]] + [(sx, sz)]
            self.best = None
            self.step_t = now
        tx, tz = self.legs[0]
        dx, dz = tx - hero[0], tz - hero[2]
        dist = math.hypot(dx, dz)
        if dist < (2.5 if len(self.legs) == 1 else 4.0):
            self.legs.pop(0)
            self.best = None
            self.step_t = now
            if not self.legs:
                self.legs = None
            return None
        up, right = main.screen_axes(hero)
        if self.aside_until and now < self.aside_until:
            ax, az = self.aside
            main.walker.steer(ax * up[0] + az * up[1], ax * right[0] + az * right[1])
            return None
        if self.best is None or dist < self.best - 0.5:
            self.best = dist
            self.step_t = now
        elif now - self.step_t > 1.2:
            # stuck: something in the way just ahead
            self.stuck += 1
            if self.stuck > 6:
                main.walker.release()
                return "Something is in the way, so I've stopped the crane ride."
            n = math.hypot(dx, dz) or 1.0
            self.blocks.append((hero[0] + dx / n * 3.0, hero[2] + dz / n * 3.0, 2.5))
            side = 1 if self.stuck % 2 else -1
            self.aside = (-dz / n * side - dx / n * 0.5, dx / n * side - dz / n * 0.5)
            self.aside_until = now + 0.4
            self.legs = None
            self.best = None
            self.step_t = now
            return None
        main.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
        return None

    def tick(self, hero, crates):
        main = self.main
        now = time.monotonic()
        if self.room != main.room:
            main.walker.release()
            return "The area changed before the crane ride was done."
        if now - self.t0 > self.limit:
            main.walker.release()
            return "The crane puzzle is taking too long, so I've stopped."
        hooks = main.crane_hooks()
        if self.stage is None:
            here = platform_of(main.game, hero[0], hero[2])
            if here is None:
                return "I can't tell which platform you're on."
            if here == self.goal:
                return "auto"
            way = plan(here, self.goal, hooks)
            if way is None:
                if self.goal in ("north", "south-east"):
                    return ("You can't get to %s from here with the cranes as they are. You get "
                            "there from the sixth floor: step on the light blue platform there "
                            "that drops you down onto it." % PLATFORMS[self.goal][0])
                return "There's no way to %s with the cranes as they are." % PLATFORMS[self.goal][0]
            self.stop = way[0]
            spot = self._stand(self.stop, hero)
            if spot is None:
                return "I can't find the way to the crane stop."
            self.steps = [("path", spot[0], spot[1])]
            self.i = 0
            self.stage = "walk"
            self.presses = 0
            self.legs = None
            self.stuck = 0
            crane, _, _, _ = STOPS[self.stop]
            other = crane + ("b" if self.stop.endswith("a") else "a")
            self._say("Taking the crane to %s." % PLATFORMS[STOPS[other][1]][0])
            return None
        if self.stage == "walk":
            sx, sz = self.steps[0][1], self.steps[0][2]
            if math.hypot(hero[0] - sx, hero[2] - sz) < 3.0:
                main.walker.release()
                self.stage = "face"
                self.t = now
                return None
            return self._walk(hero, sx, sz, now)
        if self.stage == "face":
            _, _, (cx, cz), _ = STOPS[self.stop]
            main.walker.release()
            main.auto_face(hero, (cx, 0.0, cz))
            from .walker import press_a
            press_a()
            self.presses += 1
            self.h0 = main.game.hero() or hero
            self.stage = "ride"
            self.t = time.monotonic()
            return None
        if self.stage == "ride":
            h0 = self.h0
            moved = abs(hero[1] - h0[1]) > 2 or math.hypot(hero[0] - h0[0], hero[2] - h0[2]) > 6
            if moved:
                self.stage = "riding"
                self.t = now
                self._say("On the crane.")
                return None
            if now - self.t > 3.5:
                if self.presses < 2:
                    self.stage = "face"          # (perhaps not quite facing it: once more)
                    return None
                # the hook isn't here: it must be at the other stop
                crane = STOPS[self.stop][0]
                other = crane + ("b" if self.stop.endswith("a") else "a")
                hooks[crane] = other
                logging.info("crane %s: hook not at %s, so at %s", crane, self.stop, other)
                self._say("That crane's hook is at its other stop. Finding another way.")
                self.stage = None
            return None
        if self.stage == "riding":
            if abs(hero[1]) < 0.5 and now - self.t > 1.5:
                last = getattr(self, "_last", None)
                self._last = tuple(hero[:3])
                if last and math.hypot(last[0] - hero[0], last[2] - hero[2]) < 0.05:
                    crane = STOPS[self.stop][0]
                    other = crane + ("b" if self.stop.endswith("a") else "a")
                    hooks[crane] = other
                    self._last = None
                    self.stage = None             # (plan the next crane, or walk on)
            if now - self.t > 25:
                return "The crane ride is taking too long, so I've stopped."
            return None
        return None
