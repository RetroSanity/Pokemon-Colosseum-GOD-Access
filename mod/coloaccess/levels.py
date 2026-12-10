"""Which floors join up: the room's floor triangles laid on the same grid as the walls.

The walls alone make a flat map, so somewhere up on a roof or a high walkway looks just as
reachable as the street below it. Here each grid square gets the heights of the floors
over it, and squares next to each other are joined where their floors are within a step
of each other (ramps and stairs join; cliffs and drops don't). Floors that join up make
one level. A way can then keep to the level you are on.
"""
CELL = 3.0
STEP = 5.0          # most height between neighbouring squares that can still be walked
SAME = 1.5          # heights in one square closer than this are the same floor


class Levels:
    def __init__(self, floors, x0, z0, w, h):
        """floors: [(ax, ay, az, bx, by, bz, cx, cy, cz)] walkable triangles."""
        self.x0, self.z0, self.w, self.h = x0, z0, w, h
        heights = {}
        for v in floors:
            ax, ay, az, bx, by, bz, cx, cy, cz = v
            den = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
            if abs(den) < 1e-6:
                continue
            c0 = max(int((min(ax, bx, cx) - x0) // CELL), 0)
            c1 = min(int((max(ax, bx, cx) - x0) // CELL), w - 1)
            r0 = max(int((min(az, bz, cz) - z0) // CELL), 0)
            r1 = min(int((max(az, bz, cz) - z0) // CELL), h - 1)
            for r in range(r0, r1 + 1):
                pz = z0 + (r + 0.5) * CELL
                for c in range(c0, c1 + 1):
                    px = x0 + (c + 0.5) * CELL
                    l1 = ((bz - cz) * (px - cx) + (cx - bx) * (pz - cz)) / den
                    l2 = ((cz - az) * (px - cx) + (ax - cx) * (pz - cz)) / den
                    l3 = 1.0 - l1 - l2
                    if l1 < -0.02 or l2 < -0.02 or l3 < -0.02:
                        continue
                    y = l1 * ay + l2 * by + l3 * cy
                    got = heights.setdefault(r * w + c, [])
                    if not any(abs(y - o) < SAME for o in got):
                        got.append(y)
        # Join floors square by square (union-find over (square, height)).
        nodes = {}
        parent = []
        for idx, ys in heights.items():
            nodes[idx] = []
            for y in ys:
                nodes[idx].append((y, len(parent)))
                parent.append(len(parent))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for idx, here in nodes.items():
            c, r = idx % w, idx // w
            # right, down, and both diagonals below: a ramp can meet a platform corner to
            # corner only, with a hairline gap along the seam (Mt. Battle's bridges)
            for nidx in ((idx + 1) if c + 1 < w else None, (idx + w) if r + 1 < h else None,
                         (idx + w + 1) if c + 1 < w and r + 1 < h else None,
                         (idx + w - 1) if c > 0 and r + 1 < h else None):
                there = nodes.get(nidx) if nidx is not None else None
                if not there:
                    continue
                for y1, a in here:
                    for y2, b in there:
                        if abs(y1 - y2) <= STEP:
                            ra, rb = find(a), find(b)
                            if ra != rb:
                                parent[ra] = rb
        self.nodes = {idx: [(y, find(n)) for y, n in here] for idx, here in nodes.items()}
        self._masks = {}
        # Floors over floors somewhere (a terrace over a tunnel, a walkway over a street):
        # then a way has to be worked out floor by floor, not on the flat map.
        self.multi_storey = any(len(here) > 1 and max(y for y, _ in here) - min(y for y, _ in here) > 20
                                for here in self.nodes.values())

    def level_at(self, x, y, z, slack=8.0):
        """The level of the floor at (x, z) nearest height y, or None."""
        c, r = int((x - self.x0) // CELL), int((z - self.z0) // CELL)
        best = None
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            if not (0 <= c + dc < self.w and 0 <= r + dr < self.h):
                continue
            for fy, level in self.nodes.get((r + dr) * self.w + c + dc, ()):
                gap = abs(fy - y)
                if gap <= slack and (best is None or gap < best[0]):
                    best = (gap, level)
            if best is not None and (dc, dr) == (0, 0):
                break
        return best[1] if best else None

    def floor_under(self, x, y, z):
        """(height, level) of the floor a thing at (x, y, z) stands on, or None."""
        c, r = int((x - self.x0) // CELL), int((z - self.z0) // CELL)
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            if not (0 <= c + dc < self.w and 0 <= r + dr < self.h):
                continue
            under = [(fy, level) for fy, level in self.nodes.get((r + dr) * self.w + c + dc, ())
                     if fy <= y + 3]
            if under:
                return max(under)
        return None

    def level_under(self, x, y, z):
        """The level of the floor a thing at (x, y, z) stands on or hangs over (the highest
        floor not above it: a doorway's middle is well above its floor), or None."""
        c, r = int((x - self.x0) // CELL), int((z - self.z0) // CELL)
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            if not (0 <= c + dc < self.w and 0 <= r + dr < self.h):
                continue
            under = [(fy, level) for fy, level in self.nodes.get((r + dr) * self.w + c + dc, ())
                     if fy <= y + 3]
            if under:
                return max(under)[1]
        return None

    def mask(self, level):
        """Squares that are only floor of other levels (1), to keep the way off them.
        Squares with no floor known at all are left alone."""
        if level not in self._masks:
            out = bytearray(self.w * self.h)
            for idx, here in self.nodes.items():
                if all(lv != level for _, lv in here):
                    out[idx] = 1
            self._masks[level] = out
        return self._masks[level]
