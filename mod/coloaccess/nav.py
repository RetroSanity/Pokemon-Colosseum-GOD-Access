"""Finding a way round things, from the room's collision walls.

The collision file holds the upright walls of a room (floors are not in it),
so the room is treated as a flat map seen from above: walls become lines, a
grid of small squares is marked blocked near any line, and the shortest way
through the free squares is found. Terraces are fine this way, because the
steps up to them are gaps in their walls. The way keeps well away from walls
where there is room (squares near a wall cost more), so it goes round corners
widely instead of scraping along them.
"""
import heapq
import math

CELL = 3.0          # size of a grid square, in world units
CLEARANCE = 5.0     # how far from a wall the player's middle has to stay
ROOMY = 10.0        # the way keeps this far from walls too, where there is room
ROOMY_COST = 3.0    # extra cost of a square closer to a wall than ROOMY
STEP3 = 5.0         # most height between neighbouring squares on a way over floors (levels.STEP)
BUCKET = 15.0       # size of the squares walls are filed under, for quick crossing tests


def _crosses(a, b, c, d):
    """True if line a-b crosses line c-d (points as (x, z))."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2 = side(c, d, a), side(c, d, b)
    d3, d4 = side(a, b, c), side(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def wall_segment(verts):
    """The line an upright triangle makes when seen from above."""
    pts = [(verts[0], verts[2]), (verts[3], verts[5]), (verts[6], verts[8])]
    best = None
    for i in range(3):
        for j in range(i + 1, 3):
            d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
            if best is None or d > best[0]:
                best = (d, pts[i], pts[j])
    return best[1] + best[2]


BODY = 12.0         # a wall only stands in the way if it rises past this far above your feet...
LOW = STEP3         # ...and higher than a step


class NavGrid:
    def __init__(self, segments, margin=40.0, clearance=CLEARANCE, spans=None):
        """spans: the (lowest, highest) height of each wall, if known: a way over floors
        then goes over the top of walls below its floor (a tunnel's under a terrace)."""
        self.spans = list(spans) if spans is not None and len(spans) == len(segments) else None
        self.wall_spans = {} if self.spans else None   # square -> [(low, high)] of walls on it
        self._span = None
        xs = [s[0] for s in segments] + [s[2] for s in segments] or [0.0]
        zs = [s[1] for s in segments] + [s[3] for s in segments] or [0.0]
        self.x0 = min(xs) - margin
        self.z0 = min(zs) - margin
        self.w = int((max(xs) + margin - self.x0) / CELL) + 1
        self.h = int((max(zs) + margin - self.z0) / CELL) + 1
        self.segments = list(segments)
        self._buckets = {}                            # coarse squares -> walls in them
        for i, (x1, z1, x2, z2) in enumerate(self.segments):
            for bx in range(int(min(x1, x2) // BUCKET), int(max(x1, x2) // BUCKET) + 1):
                for bz in range(int(min(z1, z2) // BUCKET), int(max(z1, z2) // BUCKET) + 1):
                    self._buckets.setdefault((bx, bz), []).append(i)
        self.blocked = bytearray(self.w * self.h)
        self.near_wall = bytearray(self.w * self.h)   # close to a wall, but passable
        self.clearance = clearance
        self._variants = {}
        for i, seg in enumerate(segments):
            self._span = self.spans[i] if self.spans else None
            self._block_segment(seg, clearance, 1)
        self._span = None
        saved = self.blocked
        self.blocked = self.near_wall
        for seg in segments:
            self._block_segment(seg, ROOMY, 1)
        self.blocked = saved

    def variant(self, clearance):
        """The same room with the way allowed closer to walls (for narrow corridors)."""
        if clearance == self.clearance:
            return self
        if clearance not in self._variants:
            self._variants[clearance] = NavGrid(self.segments, clearance=clearance, spans=self.spans)
        return self._variants[clearance]

    def _block_segment(self, seg, radius, value):
        x1, z1, x2, z2 = seg
        c0, r0 = self.cell(min(x1, x2) - radius, min(z1, z2) - radius)
        c1, r1 = self.cell(max(x1, x2) + radius, max(z1, z2) + radius)
        dx, dz = x2 - x1, z2 - z1
        length2 = dx * dx + dz * dz
        for r in range(max(r0, 0), min(r1, self.h - 1) + 1):
            cz = self.z0 + (r + 0.5) * CELL
            row = r * self.w
            for c in range(max(c0, 0), min(c1, self.w - 1) + 1):
                cx = self.x0 + (c + 0.5) * CELL
                if length2 > 0:
                    t = max(0.0, min(1.0, ((cx - x1) * dx + (cz - z1) * dz) / length2))
                else:
                    t = 0.0
                px, pz = x1 + t * dx, z1 + t * dz
                if (cx - px) ** 2 + (cz - pz) ** 2 <= radius * radius:
                    if self.blocked[row + c] < value:
                        self.blocked[row + c] = value
                    if self._span is not None:
                        self.wall_spans.setdefault(row + c, []).append(self._span)

    def block_circle(self, x, z, radius, value=2):
        self._block_segment((x, z, x, z), radius, value)

    def cell(self, x, z):
        return int((x - self.x0) // CELL), int((z - self.z0) // CELL)

    def centre(self, c, r):
        return self.x0 + (c + 0.5) * CELL, self.z0 + (r + 0.5) * CELL

    def free(self, c, r, blocked):
        return 0 <= c < self.w and 0 <= r < self.h and not blocked[r * self.w + c]

    def through_wall(self, a, b):
        """True if walking straight from a to b (world points) goes through a wall."""
        seen = set()
        for bx in range(int(min(a[0], b[0]) // BUCKET), int(max(a[0], b[0]) // BUCKET) + 1):
            for bz in range(int(min(a[1], b[1]) // BUCKET), int(max(a[1], b[1]) // BUCKET) + 1):
                for i in self._buckets.get((bx, bz), ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    x1, z1, x2, z2 = self.segments[i]
                    if _crosses(a, b, (x1, z1), (x2, z2)):
                        return True
        return False

    def nearest_free(self, c, r, blocked, limit=12, origin=None):
        """The nearest open square to (c, r). With `origin` (the world point you are
        at), only squares you can reach from there without going through a wall: when you
        are squeezed into a tight spot, the way must not start on the far side of a wall."""
        if self.free(c, r, blocked):
            return c, r
        for d in range(1, limit + 1):
            ring = []
            for dc in range(-d, d + 1):
                for dr in (-d, d) if abs(dc) != d else range(-d, d + 1):
                    if self.free(c + dc, r + dr, blocked):
                        ring.append((dc * dc + dr * dr, c + dc, r + dr))
            for _, nc, nr in sorted(ring):
                if origin is None or not self.through_wall(origin, self.centre(nc, nr)):
                    return nc, nr
        return None

    def _line_cells(self, a, b):
        (c0, r0), (c1, r1) = a, b
        steps = max(abs(c1 - c0), abs(r1 - r0)) * 2
        seen = []
        for i in range(steps + 1):
            t = i / steps if steps else 0
            cell = (int(round(c0 + (c1 - c0) * t)), int(round(r0 + (r1 - r0) * t)))
            if not seen or seen[-1] != cell:
                seen.append(cell)
        return seen

    def line_free(self, a, b, blocked, near_allowed=None):
        """True if the straight line between two cells crosses no blocked cell (and, when
        near_allowed is given, no more squares close to a wall than that)."""
        near = 0
        if not self._floor_ok(a, b):
            return False
        fl = getattr(self, "_floors3", None)
        ya = yb = None
        if fl and self.wall_spans is not None:
            ya, yb = fl[1].get(a), fl[1].get(b)
        cells = list(self._line_cells(a, b))
        n = max(len(cells) - 1, 1)
        for i, (c, r) in enumerate(cells):
            if ya is not None and yb is not None:
                if not (0 <= c < self.w and 0 <= r < self.h) or \
                        self._wall_at(blocked, r * self.w + c, ya + (yb - ya) * i / n):
                    return False
            elif not self.free(c, r, blocked):
                return False
            if near_allowed is not None and self.near_wall[r * self.w + c]:
                near += 1
                if near > near_allowed:
                    return False
        return True

    def clear_between(self, start, goal, slack=2, blocked=None):
        """True if you can walk straight from start to goal (world points) without
        touching a wall or hugging one for more than a couple of squares."""
        blocked = self.blocked if blocked is None else blocked
        return self.line_free(self.cell(*start), self.cell(*goal), blocked, near_allowed=slack)

    def _floor_ok(self, a, b):
        """While a way over several floors is being smoothed: True unless going straight from
        a to b would leave the floor (step off a terrace, or cut across under one)."""
        fl = getattr(self, "_floors3", None)
        if not fl:
            return True
        floors, heights = fl
        ya, yb = heights.get(a), heights.get(b)
        if ya is None or yb is None:
            return True
        cells = list(self._line_cells(a, b))
        n = max(len(cells) - 1, 1)
        for i, (c, r) in enumerate(cells):
            y = ya + (yb - ya) * i / n
            here = floors.nodes.get(r * self.w + c)
            if here and not any(abs(fy - y) <= 8.0 for fy, _ in here):
                return False
        return True

    @staticmethod
    def _floor_pick(floors, idx, y):
        """The floor height in square idx you can step onto from height y: None at a cliff
        or drop; y itself where no floor is known there."""
        here = floors.nodes.get(idx)
        if not here:
            return y
        best = None
        for fy, _ in here:
            d = abs(fy - y)
            if d <= STEP3 and (best is None or d < best[0]):
                best = (d, fy)
        return best[1] if best else None

    @staticmethod
    def _floor_picks(floors, idx, y):
        """Every floor height in square idx you can step onto from height y (the ground
        and the foot of a stair over it, say): [] at a cliff or drop; [y] where no floor
        is known there."""
        here = floors.nodes.get(idx)
        if not here:
            return [y]
        return [fy for fy, _ in here if abs(fy - y) <= STEP3]

    def _start_height(self, floors, s, start_y):
        here = floors.nodes.get(s[1] * self.w + s[0])
        if not here:
            return start_y
        return min(here, key=lambda n: abs(n[0] - start_y))[0]

    def _wall_at(self, blocked, i, y):
        """True if square i is in the way for feet at height y."""
        v = blocked[i]
        if not v:
            return False
        if v != 1 or self.wall_spans is None:
            return True
        here = self.wall_spans.get(i)
        if not here:
            return True
        return any(lo < y + BODY and hi > y + LOW for lo, hi in here)

    def _nearest3(self, c, r, y, blocked, limit, origin=None):
        """nearest_free, for feet at height y."""
        def ok(nc, nr):
            return 0 <= nc < self.w and 0 <= nr < self.h and not self._wall_at(blocked, nr * self.w + nc, y)
        if ok(c, r):
            return c, r
        for d in range(1, limit + 1):
            ring = []
            for dc in range(-d, d + 1):
                for dr in (-d, d) if abs(dc) != d else range(-d, d + 1):
                    if ok(c + dc, r + dr):
                        ring.append((dc * dc + dr * dr, c + dc, r + dr))
            if ring:
                return min(ring)[1:]
        return None

    def _search3(self, start, s, g, blocked, partial, floors, start_y, goal_y):
        """The same search, but over floors: from one square to the next only where the
        floors are within a step of each other, so a way never runs off a terrace or under
        one to a door down below; the goal must be reached on its own floor."""
        if s is None or g is None:
            return None
        w = self.w
        gc, gr = g
        gidx = gr * w + gc
        targets = None
        if goal_y is not None and floors.nodes.get(gidx):
            ok = [fy for fy, _ in floors.nodes[gidx] if fy <= goal_y + 3 and goal_y - fy <= 30]
            if ok:
                targets = ok
        sy = self._start_height(floors, s, start_y)
        skey = (s[0], s[1], round(sy * 2))
        dist = {skey: 0.0}
        came = {}
        height = {skey: sy}
        heap = [(0.0, skey)]
        steps = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                 (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        found = None
        visited = 0
        closest = (math.hypot(gc - s[0], gr - s[1]), skey)
        while heap:
            _, cur = heapq.heappop(heap)
            c, r, _ = cur
            y = height[cur]
            if (c, r) == g and (targets is None or any(abs(y - t) <= STEP3 for t in targets)):
                found = cur
                break
            left = math.hypot(gc - c, gr - r)
            if left < closest[0]:
                closest = (left, cur)
            visited += 1
            if visited > 300000:
                break
            base = dist[cur]
            for dc, dr, cost in steps:
                nc, nr = c + dc, r + dr
                if not (0 <= nc < w and 0 <= nr < self.h):
                    continue
                if dc and dr and (self._wall_at(blocked, r * w + nc, y) or
                                  self._wall_at(blocked, nr * w + c, y)):
                    continue
                for ny in self._floor_picks(floors, nr * w + nc, y):
                    if self._wall_at(blocked, nr * w + nc, ny):
                        continue
                    nd = base + cost
                    if self.near_wall[nr * w + nc]:
                        nd += ROOMY_COST * cost
                    nxt = (nc, nr, round(ny * 2))
                    if nd < dist.get(nxt, 1e18):
                        dist[nxt] = nd
                        came[nxt] = cur
                        height[nxt] = ny
                        # (a little greedy: far fewer squares looked at on long ways)
                        heapq.heappush(heap, (nd + 1.5 * math.hypot(gc - nc, gr - nr), nxt))
        if found is None:
            if not partial or closest[0] * CELL > 45 or closest[1] == skey:
                return None
            found = closest[1]
        keys = [found]
        while keys[-1] != skey:
            keys.append(came[keys[-1]])
        keys.reverse()
        path = [(k[0], k[1]) for k in keys]
        heights = {}
        for k in keys:
            heights.setdefault((k[0], k[1]), height[k])
        self._floors3 = (floors, heights)
        try:
            return self._finish(start, s, path, blocked)
        finally:
            self._floors3 = None

    def route(self, start, goal, extra=(), avoid=(), partial=True, mask=None,
              floors=None, start_y=None, goal_y=None):
        """Waypoints [(x, z)] from start to goal, or None if there is no way.
        `extra` are circles (x, z, radius) that block the way (people);
        `avoid` are lines (x1, z1, x2, z2) not to walk through (other doors);
        `mask` marks squares that are floor of other levels only (see levels.py)."""
        if floors is not None and start_y is not None:
            blocked = self._blocked_for(start, extra, avoid, None)
            sc, sr = self.cell(*start)
            sy = self._start_height(floors, (sc, sr), start_y) if 0 <= sc < self.w and 0 <= sr < self.h else start_y
            s = self._nearest3(sc, sr, sy, blocked, 14)
            gy = goal_y
            gc, gr = self.cell(*goal)
            if goal_y is not None and 0 <= gc < self.w and 0 <= gr < self.h:
                ok = [fy for fy, _ in floors.nodes.get(gr * self.w + gc, ()) if fy <= goal_y + 3 and goal_y - fy <= 30]
                if ok:
                    gy = max(ok)
            g = self._nearest3(gc, gr, gy if gy is not None else sy, blocked, 8)
            return self._search3(start, s, g, blocked, partial, floors, start_y, goal_y)
        blocked = self._blocked_for(start, extra, avoid, mask)
        s = self.nearest_free(*self.cell(*start), blocked, limit=14, origin=start)
        g = (self.nearest_free(*self.cell(*goal), blocked, limit=8, origin=goal)
             or self.nearest_free(*self.cell(*goal), blocked, limit=8))
        return self._search(start, s, g, blocked, partial)

    def reach(self, start, extra=(), avoid=(), mask=None, floors=None, start_y=None):
        """Every square that can be walked to from start (a bytearray, 1 = reachable).
        With floors: also self.reach_heights, {square: [floor heights reached there]}."""
        out = bytearray(self.w * self.h)
        self.reach_heights = None
        if floors is not None and start_y is not None:
            blocked = self._blocked_for(start, extra, avoid, None)
            sc, sr = self.cell(*start)
            if not (0 <= sc < self.w and 0 <= sr < self.h):
                return out
            sy = self._start_height(floors, (sc, sr), start_y)
            s = self._nearest3(sc, sr, sy, blocked, 14)
            if s is None:
                return out
            return self._reach3(s, blocked, floors, start_y, out)
        blocked = self._blocked_for(start, extra, avoid, mask)
        s = self.nearest_free(*self.cell(*start), blocked, limit=14, origin=start)
        if s is None:
            return out
        w, h = self.w, self.h
        out[s[1] * w + s[0]] = 1
        todo = [s]
        while todo:
            c, r = todo.pop()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nc, nr = c + dc, r + dr
                if not (0 <= nc < w and 0 <= nr < h):
                    continue
                i = nr * w + nc
                if out[i] or blocked[i]:
                    continue
                if dc and dr and (blocked[r * w + nc] or blocked[nr * w + c]):
                    continue
                out[i] = 1
                todo.append((nc, nr))
        return out

    def _reach3(self, s, blocked, floors, start_y, out):
        w, h = self.w, self.h
        sy = self._start_height(floors, s, start_y)
        seen = {(s[0], s[1], round(sy * 2))}
        heights = {}
        todo = [(s[0], s[1], sy)]
        out[s[1] * w + s[0]] = 1
        heights.setdefault(s[1] * w + s[0], []).append(sy)
        while todo:
            c, r, y = todo.pop()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nc, nr = c + dc, r + dr
                if not (0 <= nc < w and 0 <= nr < h):
                    continue
                i = nr * w + nc
                if dc and dr and (self._wall_at(blocked, r * w + nc, y) or
                                  self._wall_at(blocked, nr * w + c, y)):
                    continue
                for ny in self._floor_picks(floors, i, y):
                    if self._wall_at(blocked, i, ny):
                        continue
                    key = (nc, nr, round(ny * 2))
                    if key in seen:
                        continue
                    seen.add(key)
                    out[i] = 1
                    heights.setdefault(i, []).append(ny)
                    todo.append((nc, nr, ny))
        self.reach_heights = heights
        return out

    def _blocked_for(self, start, extra, avoid, mask):
        blocked = self.blocked
        if mask is not None:
            blocked = bytearray(a | b for a, b in zip(self.blocked, mask))
        if extra or avoid:
            blocked = bytearray(blocked)
            saved = self.blocked
            self.blocked = blocked
            for x, z, rad in extra:
                self.block_circle(x, z, rad)
            for seg in avoid:
                self._block_segment(seg, self.clearance + 1, 2)
            self.blocked = saved
            # Standing right by a person or another doorway: free the squares around you
            # (never the walls, and never across that doorway) so the way can start.
            sc, sr = self.cell(*start)
            if 0 <= sc < self.w and 0 <= sr < self.h and blocked[sr * self.w + sc] == 2:
                reach = int(7 / CELL) + 1
                for r in range(sr - reach, sr + reach + 1):
                    for c in range(sc - reach, sc + reach + 1):
                        if not (0 <= c < self.w and 0 <= r < self.h) or blocked[r * self.w + c] != 2:
                            continue
                        cx, cz = self.centre(c, r)
                        if math.hypot(cx - start[0], cz - start[1]) > 7:
                            continue
                        if any(_crosses(start, (cx, cz), (a[0], a[1]), (a[2], a[3])) for a in avoid):
                            continue
                        blocked[r * self.w + c] = 0
        return blocked

    def _search(self, start, s, g, blocked, partial):
        if s is None or g is None:
            return None
        w = self.w
        dist = {s: 0.0}
        came = {}
        heap = [(0.0, s)]
        gc, gr = g
        steps = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                 (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        found = False
        visited = 0
        closest = (math.hypot(gc - s[0], gr - s[1]), s)
        while heap:
            _, cur = heapq.heappop(heap)
            if cur == g:
                found = True
                break
            left = math.hypot(gc - cur[0], gr - cur[1])
            if left < closest[0]:
                closest = (left, cur)
            visited += 1
            if visited > 200000:
                break
            c, r = cur
            base = dist[cur]
            for dc, dr, cost in steps:
                nc, nr = c + dc, r + dr
                if not (0 <= nc < w and 0 <= nr < self.h) or blocked[nr * w + nc]:
                    continue
                if dc and dr and (blocked[r * w + nc] or blocked[nr * w + c]):
                    continue           # no cutting corners
                nd = base + cost
                if self.near_wall[nr * w + nc]:
                    nd += ROOMY_COST * cost      # keep off the walls where there is room
                nxt = (nc, nr)
                if nd < dist.get(nxt, 1e18):
                    dist[nxt] = nd
                    came[nxt] = cur
                    heapq.heappush(heap, (nd + 1.5 * math.hypot(gc - nc, gr - nr), nxt))
        if not found:
            # Cannot get all the way (it may be behind a door's trigger, or
            # up somewhere the walls hide the way to): get as near as we can.
            if not partial or closest[0] * CELL > 45 or closest[1] == s:
                return None
            g = closest[1]
        path = [g]
        while path[-1] != s:
            path.append(came[path[-1]])
        path.reverse()
        return self._finish(start, s, path, blocked)

    def _finish(self, start, s, path, blocked):
        w = self.w
        # Keep only the corners: go straight wherever nothing is in the way, as long as the
        # straight line doesn't run closer to the walls than the way it replaces.
        near = [self.near_wall[r * w + c] for c, r in path]
        points = [path[0]]
        i = 0
        while i < len(path) - 1:
            # (looking at most 50 squares ahead: a long way would otherwise take seconds)
            j = min(len(path) - 1, i + 50)
            while j > i + 1 and not self.line_free(path[i], path[j], blocked,
                                                    near_allowed=sum(near[i:j + 1]) + 1):
                j -= 1
            points.append(path[j])
            i = j
        self.last_blocked = blocked
        pts = [self.centre(c, r) for c, r in points]
        # Squeezed into a tight spot (the way starts a little away from you): go to that
        # first, rather than straight on past whatever is beside you.
        snapped = (s != self.cell(*start)) and math.hypot(pts[0][0] - start[0], pts[0][1] - start[1]) > 2
        # Smooth out little zigzags: drop a corner that barely turns or is very close to
        # the one before, when going straight past it touches no wall.
        i = 1
        while i < len(pts) - 1:
            a, b, c = pts[i - 1], pts[i], pts[i + 1]
            v1 = (b[0] - a[0], b[1] - a[1])
            v2 = (c[0] - b[0], c[1] - b[1])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            turn = 0.0
            if l1 > 0 and l2 > 0:
                cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
                turn = math.degrees(math.acos(cos))
            if (turn < 25 or l1 < 8) and self.line_free(self.cell(*a), self.cell(*c), blocked):
                del pts[i]
            else:
                i += 1
        return pts if snapped else pts[1:]
