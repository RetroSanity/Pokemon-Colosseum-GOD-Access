"""Crate puzzles solved for you: auto walk to a door (or item box) that a crate puzzle stands
between you and, and the mod pushes the crates and walks you the whole way.

Each puzzle room has a written-down solution, worked out in the game: where the crates start,
where they end up, and the way to walk. Steps:
  ("to", x, z)          walk straight to (x, z) (each leg along one line, so narrow walkways
                        on top of the crates' platforms are kept to)
  ("push", dx, dz)      walk into the crate in front from the other side, so it slides one
                        place (15 units) in direction (dx, dz)
  ("through", dx, dz)   keep walking that way until the area changes (a doorway, stairs)
  ("path", x, z)        walk to (x, z) the way auto walk would, round corners
  ("auto",)             the crates are out of the way: hand over to plain auto walk to the goal
Coordinates are the game's own (x, z); pushing "up" on the stick is -z in these rooms.
"""
import logging
import math
import time

CRATE_STEP = 15.0
STAND_BACK = 17.0         # where to stand behind a crate to push it

# room: [puzzle, ...]
PUZZLES = {
    # S.S. Libra, the lowest deck (D3_ship_B2_1): push the crate up into the gap between the
    # two middle platforms, climb the bottom-left stairs, cross on the crate, up the right
    # side and the stairs to the upper deck.
    39: [{
        "goals": ["way up to ship basement 1"],
        "start": [(0.0, 45.0)],
        "solved": [(0.0, 30.0)],
        "floor": (-52, 55, 38, 100, -5, 3),           # x0, x1, z0, z1, lowest, highest
        "push": [("to", 0.0, 72.0), ("push", 0, -1)],
        "walk": [("to", 0.0, 82.0), ("to", -49.0, 82.0), ("to", -49.0, 52.0),
                 ("to", -48.0, 31.0), ("to", 48.5, 31.0), ("to", 48.0, -34.0),
                 ("to", 0.0, -34.0), ("through", 0, -1)],
        "top": (-40, 25, -60, -25, 18),              # already up on the deck (min height)
        "top_walk": [("to", 0.0, -34.0), ("through", 0, -1)],
    }],
    # S.S. Libra, second basement 2 (D3_ship_B2_2): push the crate up the middle lane to bridge
    # the middle row of platforms, climb the left stairs, along the middle row over the crate,
    # up the right side, along the back row and through the door.
    40: [{
        "goals": ["door to ship second basement 3"],
        "start": [(0.0, -22.5)],
        "solved": [(0.0, -37.5)],
        "floor": (-50, 48, 5, 62, -5, 3),
        "push": [("to", 0.0, 22.0), ("to", 0.0, -4.5), ("push", 0, -1), ("to", 0.0, 22.0)],
        "walk": [("to", 0.0, 29.0), ("to", -46.5, 29.0), ("to", -46.5, -8.0),
                 ("to", -46.5, -36.5), ("to", 43.5, -36.5), ("to", 43.5, -66.5),
                 ("to", -3.0, -66.5), ("through", 0, -1)],
        "landing": (-20, 25, 62, 90),                 # the landing by the stairs in
        "from_landing": [("to", -9.0, 70.0), ("to", -9.0, 45.0)],
    }],
    # S.S. Libra, second basement 3 (D3_ship_B2_3): from the walkway in, down the stairs on the
    # right to the sunken floor; push the left crate up into the trench; back up and across the
    # right crate onto the middle platform; drop into the trench and go round it to the far
    # side of that crate; push it right, so it bridges the middle platform and the big one
    # with the stairs up; back out by the left lane and the stairs, across the right crate,
    # over the pushed crate and up the stairs.
    41: [{
        "goals": ["way up to ship basement 3"],
        "start": [(-30.0, 15.0), (15.0, 15.0)],
        "solved": [(-15.0, 0.0), (15.0, 15.0)],
        "floor": (-50, 50, 68, 82, 8, 12),            # the walkway you come in on
        "push": [("to", 46.5, 76.0), ("to", 46.5, 45.0), ("to", 22.0, 45.0), ("to", -28.5, 45.0),
                 ("to", -30.0, 33.0), ("push", 0, -1),
                 ("to", -28.5, 45.0), ("to", 22.0, 45.0), ("to", 46.5, 45.0), ("to", 46.5, 21.0),
                 ("to", 39.0, 15.0), ("to", -13.5, 15.0), ("to", -13.5, 1.5),
                 ("to", 16.5, 1.5), ("to", 16.5, -58.5), ("to", -43.5, -58.5), ("to", -43.5, 0.0),
                 ("push", 1, 0),
                 ("to", -28.5, 1.5), ("to", -28.5, 45.0), ("to", 22.0, 45.0)],
        "walk": [("to", 46.5, 45.0), ("to", 46.5, 21.0), ("to", 39.0, 15.0), ("to", -13.5, 15.0),
                 ("to", -13.5, -13.0), ("through", 0, -1)],
        "walk_solved": [("to", 46.5, 76.0), ("to", 46.5, 21.0), ("to", 39.0, 15.0),
                        ("to", -13.5, 15.0), ("to", -13.5, -13.0), ("through", 0, -1)],
    }],
    # Cipher Key Lair, factory second floor: the corridors are a grid, and a
    # crate stands where the right-hand corridor down meets the bottom corridor, shutting the
    # way to the middle room with the stairs up. From the north side push it down (south) out
    # of the crossing; from the middle room's side push it right (east). Then auto walk.
    65: [{
        "goals": ["way up to factory third floor"],
        "start": [(127.5, -23.0)],
        "solved": [(127.5, -8.0)],
        "else_plain": True,                          # crate anywhere else: the way is open
        "floor": (95, 200, -190, -36, -3, 3),         # the north-east side, above the crate
        "push": [("path", 127.5, -40.5), ("push", 0, 1)],
        "walk": [("auto",)],
    }],
    # Cipher Key Lair, factory third floor: two doors open when crates sit on the emblem tiles.
    # From the bottom corridor, push the left crate up (north) four places onto the moon tile
    # in the left-hand corridor: the moon door at its top opens. Through it, round the top to
    # the north side of the right crate and push it down (south) six places onto the sun tile
    # at the bottom corridor's east end: the sun door to the room with the stairs up opens.
    66: [{
        "goals": ["way up to factory fourth floor"],
        "crates": [
            {"start": (-45.0, 45.0), "goal": (-45.0, -15.0),
             "steps": [('path', -45.0, 62.0), ('push', 0, -1), ('to', -45.0, 47.0), ('push', 0, -1), ('to', -45.0, 32.0), ('push', 0, -1), ('to', -45.0, 17.0), ('push', 0, -1)]},
            {"start": (45.0, -30.0), "goal": (45.0, 60.0), "also": [(45.0, 45.0)],
             "steps": [('path', 45.0, -47.0), ('push', 0, 1), ('to', 45.0, -32.0), ('push', 0, 1), ('to', 45.0, -17.0), ('push', 0, 1), ('to', 45.0, -2.0), ('push', 0, 1), ('to', 45.0, 13.0), ('push', 0, 1), ('to', 45.0, 28.0), ('push', 0, 1)]},
        ],
        "floor": (-130, 130, -130, 70, -3, 3),
        "open_when_reachable": True,      # (the doors are walls to the map until opened)
        "walk": [("auto",)],
    }],
}

# The way back, once the crates are in place: {room: [(goal, from area, crates, steps)]}. The area
# is (x0, x1, z0, z1, lowest, highest) for where you stand; crates "solved" means they must be
# where the puzzle leaves them.
ROUTES = {
    # Cipher Key Lair, factory second floor: from the middle room (or the bottom corridor west
    # of the crate) back to the north-east stairs or the healing machine: push the crate right.
    65: [(goal, (45, 118, -100, -5, -3, 3), "start",
          [("path", 110.5, -23.0), ("push", 1, 0), ("auto",)])
         for goal in ("way down to factory first floor, north-east", "Pokémon Healing Machine",
                      "way down to factory first floor, south-east")],
    # lowest deck: from the upper deck (down from ship basement 1) out through the hull
    39: [("door to outside", (-40, 25, -60, -25, 18, 30), "solved",
          [("to", 17.0, -34.0), ("to", 48.0, -34.0), ("to", 48.5, 31.0), ("to", -48.0, 31.0),
           ("to", -49.0, 52.0), ("to", -49.0, 88.0), ("to", 30.0, 80.0), ("to", 36.0, 67.5),
           ("through", 1, 0)])],
    # second basement 2: from the back row (in from second basement 3) to the stairs up
    40: [("way up to ship basement 2", (-25, 50, -80, -55, 8, 14), "solved",
          [("to", -3.0, -66.5), ("to", 43.5, -66.5), ("to", 43.5, -36.5), ("to", -46.5, -36.5),
           ("to", -46.5, -8.0), ("to", -46.5, 29.0), ("to", -9.0, 45.0), ("to", -9.0, 70.0),
           ("to", 2.0, 83.0), ("through", 1, 0)])],
    # second basement 3: from the top of the stairs (down from ship basement 3) to the door out
    41: [("door to ship second basement 2", (-36, 12, -55, -8, 8, 40), "solved",
          [("to", -13.5, -13.0), ("to", -13.5, 15.0), ("to", 39.0, 15.0), ("to", 46.5, 21.0),
           ("to", 46.5, 76.0), ("to", 0.0, 76.0), ("through", 0, 1)])],
}


def route_for(room, label):
    for goal, area, crates, steps in ROUTES.get(room, ()):
        if (label or "").startswith(goal):
            return {"goals": [goal], "route_area": area, "route_crates": crates,
                    "route_steps": steps, "solved": _solved_of(room),
                    "route_start": _start_of(room)}
    return None


def _solved_of(room):
    for p in PUZZLES.get(room, ()):
        return p.get("solved") or [j["goal"] for j in p.get("crates", ())]
    return []


def _start_of(room):
    for p in PUZZLES.get(room, ()):
        return p.get("start") or [j["start"] for j in p.get("crates", ())]
    return []


def puzzle_for(room, label):
    for p in PUZZLES.get(room, ()):
        if any((label or "").startswith(g) for g in p["goals"]):
            return p
    return route_for(room, label)


def _near(a, b, slack=4.0):
    return math.hypot(a[0] - b[0], a[1] - b[1]) < slack


def _inside(rect, x, z):
    return rect[0] <= x <= rect[1] and rect[2] <= z <= rect[3]


class Run:
    """One go at a puzzle, stepped by the mod's tick (about 20 a second)."""

    def __init__(self, main, puzzle, room):
        self.main, self.p, self.room = main, puzzle, room
        self.steps = None
        self.i = 0
        self.t0 = time.monotonic()
        self.step_t = self.t0
        self.best = None
        self.push = None
        self.legs = None

    # -- the plan, from where the crates are and where you stand
    def plan(self, hero, crates):
        p = self.p
        hx, hz, hy = hero[0], hero[2], hero[1]
        if "route_steps" in p:
            a = p["route_area"]
            if not (_inside(a, hx, hz) and a[4] <= hy <= a[5]):
                return None, None          # (not from here: plain auto walk)
            if p["route_crates"] == "solved" and not all(any(_near(c, s) for c in crates) for s in p["solved"]):
                return None, ("A crate has been moved, so I can't get you there this way. Go out "
                              "of the room and back in to put the crates back.")
            if p["route_crates"] == "start" and not all(any(_near(c, s) for c in crates)
                                                        for s in p.get("route_start", [])):
                return None, None          # (the crate is out of the way already)
            return list(p["route_steps"]), None
        top = p.get("top")
        if top and _inside(top, hx, hz) and hy >= top[4]:
            return list(p["top_walk"]), None
        fl = p["floor"]
        on_floor = _inside(fl, hx, hz) and fl[4] <= hy <= fl[5]
        if "crates" in p:
            # Each crate on its own: skipped when already in place, pushed when where it starts.
            if not on_floor:
                return None, None
            steps = []
            for job in p["crates"]:
                if any(_near(c, g) for c in crates for g in [job["goal"]] + job.get("also", [])):
                    continue          # (in place; the game puts it back here when you return)
                if not any(_near(c, job["start"]) for c in crates):
                    return None, ("A crate has been pushed out of place. Go out of the room and "
                                  "back in to put the crates back, then try again.")
                steps += list(job["steps"])
            if not steps:
                return None, None          # (all in place: plain auto walk)
            return steps + list(p["walk"]), None
        lead = []
        if not on_floor and p.get("landing") and _inside(p["landing"], hx, hz):
            lead = list(p["from_landing"])
            on_floor = True
        if not on_floor:
            return None, None              # (somewhere else in the room: plain auto walk)
        solved = all(any(_near(c, s) for c in crates) for s in p["solved"])
        start = all(any(_near(c, s) for c in crates) for s in p["start"])
        if solved:
            return lead + list(p.get("walk_solved", p["walk"])), None
        if start:
            return lead + list(p["push"]) + list(p["walk"]), None
        if p.get("else_plain"):
            return None, None
        return None, ("The crate has been moved out of place. Go out of the room and back in "
                      "to put it back, then try again.")

    def tick(self, hero, crates):
        """None while going, else 'done' or the words for why it stopped."""
        main = self.main
        now = time.monotonic()
        if self.steps is None:
            steps, why = self.plan(hero, crates)
            if steps is None:
                return why or "plain"
            self.steps = steps
            self.step_t = now
        if self.room != main.room:
            main.walker.release()
            if self.i < len(self.steps) and self.steps[self.i][0] == "through":
                return "done"
            return "The area changed before the puzzle was done."
        if self.i >= len(self.steps):
            main.walker.release()
            return "done"
        if now - self.t0 > getattr(self, "limit", 150):
            main.walker.release()
            return "The crate puzzle is taking too long, so I've stopped."
        step = self.steps[self.i]
        kind = step[0]
        up, right = main.screen_axes(hero)
        if kind == "to":
            x, z = step[1], step[2]
            dx, dz = x - hero[0], z - hero[2]
            dist = math.hypot(dx, dz)
            if dist < 2.5:
                main.walker.release()
                self._next(now)
                return None
            if self.best is None or dist < self.best - 0.5:
                self.best = dist
                self.step_t = now
            elif now - self.step_t > 2.5:
                main.walker.release()
                return "Something is in the way, so I've stopped solving the crate puzzle."
            main.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
            return None
        if kind == "auto":
            main.walker.release()
            return "auto"
        if kind == "path":
            if self.legs is None:
                x, z = step[1], step[2]
                # (crates as obstacles, but not one you're standing against)
                blocks = [(c[0], c[1], 9.0) for c in crates
                          if math.hypot(c[0] - hero[0], c[1] - hero[2]) > 10.0]
                try:
                    way = main.game.route((hero[0], hero[2]), (x, z), partial=False, start_y=hero[1],
                                          blocks=blocks)
                except Exception:
                    way = None
                if way is None and math.hypot(x - hero[0], z - hero[2]) > 20:
                    # (no way round the crates known: don't just walk at it and shove them;
                    # a crate may still be sliding, or a door opening: try again for a moment)
                    main.walker.release()
                    if now - self.step_t < 3.0:
                        return None
                    return "I can't find the way to the crate from here."
                self.legs = [tuple(w[:2]) for w in (way or [])] + [(x, z)]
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
                    main.walker.release()
                    self._next(now)
                return None
            if self.best is None or dist < self.best - 0.5:
                self.best = dist
                self.step_t = now
            elif now - self.step_t > 3.0:
                main.walker.release()
                return "Something is in the way, so I've stopped solving the crate puzzle."
            main.walker.steer(dx * up[0] + dz * up[1], dx * right[0] + dz * right[1])
            return None
        if kind == "push":
            ddx, ddz = step[1], step[2]
            if self.push is None:
                # the crate in front, along the push
                best = None
                for c in crates:
                    ox, oz = c[0] - hero[0], c[1] - hero[2]
                    along = ox * ddx + oz * ddz
                    if 5 < along < 30 and abs(ox * ddz - oz * ddx) < 6 and (best is None or along < best[0]):
                        best = (along, c)
                if best is None:
                    main.walker.release()
                    return "I couldn't find the crate to push."
                self.push = {"from": best[1], "t": now, "moved": None}
            c0 = self.push["from"]
            moved = next((c for c in crates if math.hypot(c[0] - c0[0], c[1] - c0[1]) > 3.0
                          and math.hypot(c[0] - (c0[0] + ddx * CRATE_STEP), c[1] - (c0[1] + ddz * CRATE_STEP)) < 14), None)
            if moved is not None and self.push["moved"] is None:
                self.push["moved"] = now
                main.walker.release()          # one push only: let go once it slides
            if self.push["moved"] is not None:
                if now - self.push["moved"] > 1.2:
                    self.push = None
                    self._next(now)
                return None
            if now - self.push["t"] > 3.0:
                main.walker.release()
                return "The crate wouldn't move."
            # walk into it, keeping in line with it
            off = (c0[0] - hero[0]) * ddz - (c0[1] - hero[2]) * ddx
            wx, wz = ddx - ddz * off * 0.15, ddz + ddx * off * 0.15
            main.walker.steer(wx * up[0] + wz * up[1], wx * right[0] + wz * right[1])
            return None
        if kind == "through":
            ddx, ddz = step[1], step[2]
            if now - self.step_t > 6.0:
                main.walker.release()
                return "I couldn't get through the door."
            main.walker.steer(ddx * up[0] + ddz * up[1], ddx * right[0] + ddz * right[1])
            return None
        self._next(now)
        return None

    def _next(self, now):
        logging.info("crate puzzle: step %d done %r", self.i, self.steps[self.i] if self.i < len(self.steps) else None)
        self.i += 1
        self.step_t = now
        self.best = None


# --------------------------------------------------------------------------------------------
# A general solver, for rooms without a puzzle written out above (and for crates left
# anywhere): a search over where the crates stand, as on a Sokoban board. Each crate moves a
# whole place (15 units) at a time; you can push one only from the side opposite where it
# goes, and only if you can walk to that side round the other crates. The first way found
# that lets you walk to the target is used: the fewest pushes.
# Only flat floors: rooms where a crate climbs or drops (the S.S. Libra's holds) or where a
# crate opens a door (the Cipher Key Lair's third floor) are written out above.

NO_SOLVER = {39, 40, 41, 66}
CRATE = 4516                        # the crate model
STEP = 15.0
CRATE_HALF = 7.5
HERO_GAP = 3.0                      # how far you keep from a crate's side when walking round


def solve(game, hero, crates, goals, near=6.0, budget=2.0, most=1500, debug=None):
    """Steps for Run (paths and pushes, then plain auto walk), [] if nothing is in the way,
    or None if no way was found. goals: places (x, z) where being is enough."""
    t_end = time.monotonic() + budget
    try:
        walk = game.walk_map((hero[0], hero[2]), hero[1])
    except Exception:
        return None
    if not walk:
        return None
    v, base = walk[0], walk[1]
    w, h = v.w, v.h
    cell = v.cell

    def free_at(x, z):
        c, r = cell(x, z)
        return 0 <= c < w and 0 <= r < h and base[r * w + c]

    def crate_ok(x, z):
        return all(free_at(x + dx, z + dz) for dx, dz in ((0, 0), (3, 0), (-3, 0), (0, 3), (0, -3)))

    pad = CRATE_HALF + HERO_GAP

    def covered(cs):
        out = set()
        for cx, cz in cs:
            c0, r0 = cell(cx - pad, cz - pad)
            c1, r1 = cell(cx + pad, cz + pad)
            for r in range(max(r0, 0), min(r1, h - 1) + 1):
                for c in range(max(c0, 0), min(c1, w - 1) + 1):
                    out.add(r * w + c)
        return out

    def flood(start, cs):
        cover = covered(cs)
        c, r = cell(*start)
        if not (0 <= c < w and 0 <= r < h):
            return set()
        s = r * w + c
        if not base[s] or s in cover:
            # (standing right against a crate: start from the nearest free square)
            best = None
            for dr in range(-3, 4):
                for dc in range(-3, 4):
                    i = (r + dr) * w + (c + dc)
                    if 0 <= r + dr < h and 0 <= c + dc < w and base[i] and i not in cover:
                        d = dr * dr + dc * dc
                        if best is None or d < best[0]:
                            best = (d, i)
            if best is None:
                return set()
            s = best[1]
        seen = {s}
        todo = [s]
        while todo:
            i = todo.pop()
            r, c = divmod(i, w)
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = c + dc, r + dr
                if 0 <= nc < w and 0 <= nr < h:
                    j = nr * w + nc
                    if j not in seen and base[j] and j not in cover:
                        seen.add(j)
                        todo.append(j)
        return seen

    def reaches(area, x, z, radius=0.0):
        pts = [(x, z)]
        if radius:
            k = max(1, int(radius // 3))
            pts += [(x + i * radius / k, z + j * radius / k)
                    for i in range(-k, k + 1) for j in range(-k, k + 1)]
        for px, pz in pts:
            c, r = cell(px, pz)
            if 0 <= c < w and 0 <= r < h and r * w + c in area:
                return True
        return False

    def at_goal(area):
        return any(reaches(area, gx, gz, near) for gx, gz in goals)

    start_crates = tuple(sorted((round(x, 1), round(z, 1)) for x, z in crates))
    area = flood((hero[0], hero[2]), start_crates)
    if debug is not None:
        debug.append(("base", sum(base), "area", len(area), "hero cell", cell(hero[0], hero[2])))
    if at_goal(area):
        return []
    # (if not even with every crate gone could you get there, no pushing will help)
    if not any(reaches(set(i for i in range(w * h) if base[i]), gx, gz, near) for gx, gz in goals):
        return None
    from collections import deque
    key0 = (start_crates, min(area) if area else -1)
    seen = {key0}
    todo = deque([(start_crates, (hero[0], hero[2]), area, [])])
    n = 0
    while todo:
        if time.monotonic() > t_end or n > most:
            return None
        cs, spot, area, moves = todo.popleft()
        n += 1
        if debug is not None and n < 60:
            debug.append(("state", cs, len(area)))
        for k, (cx, cz) in enumerate(cs):
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                sx, sz = cx - dx * (CRATE_HALF + 4.5), cz - dz * (CRATE_HALF + 4.5)
                if not reaches(area, sx, sz, 1.5):
                    continue
                nx, nz = round(cx + dx * STEP, 1), round(cz + dz * STEP, 1)
                if not (crate_ok(nx, nz) and crate_ok((cx + nx) / 2, (cz + nz) / 2)):
                    if debug is not None and n < 60:
                        debug.append(("blocked", (cx, cz), (dx, dz)))
                    continue
                if any(abs(ox - nx) < STEP - 1 and abs(oz - nz) < STEP - 1
                       for j, (ox, oz) in enumerate(cs) if j != k):
                    continue
                new = tuple(sorted(cs[:k] + ((nx, nz),) + cs[k + 1:]))
                after = (cx - dx * 5.0, cz - dz * 5.0)
                a2 = flood(after, new)
                key = (new, min(a2) if a2 else -1)
                if key in seen:
                    continue
                seen.add(key)
                plan = moves + [(sx - dx * 1.5, sz - dz * 1.5, dx, dz)]
                if at_goal(a2):
                    steps = []
                    for px, pz, ddx, ddz in plan:
                        steps += [("path", px, pz), ("push", ddx, ddz)]
                    return steps + [("auto",)]
                todo.append((new, after, a2, plan))
    return None
