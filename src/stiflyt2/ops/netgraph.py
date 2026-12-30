"""A trail network to walk in (`ops/networks.py`): how far it is by the trails from any spot to any other, and which way one
leaves. What the signs near a town are reckoned with."""
from __future__ import annotations

import heapq
import math
from collections import defaultdict
from itertools import pairwise

from stiflyt2.ops.signs.common import BEARING_OVER_M, bearing

AT_M = 40           # a spot this near a junction is the junction


class Graph:
    """The network to walk in: how far it is from a spot to every junction and end, by the trails."""

    def __init__(self, net: dict) -> None:
        self.junctions = {j["id"]: j for j in net["junctions"]}
        self.wide = 111320 * math.cos(math.radians(net["junctions"][0]["lat"])) if net["junctions"] else 1.0
        self.lines = [(s["ends"][0], s["ends"][1], s["length_m"], [self.flat(*c) for c in s["geometry"]["coordinates"]]) for s in net["stretches"]]
        self.on: dict[int, list[tuple[int, float]]] = defaultdict(list)
        for a, b, metres, _ in self.lines:
            self.on[a].append((b, metres))
            self.on[b].append((a, metres))
        self.meeting = {j["id"]: self.flat(j["lon"], j["lat"]) for j in net["junctions"] if len(j["stretches"]) > 2}
        self._from: dict[int, dict[int, float]] = {}

    def flat(self, lon: float, lat: float) -> tuple[float, float]:
        return lon * self.wide, lat * 111400

    def far(self, start: list[tuple[int, float]]) -> dict[int, float]:
        """How far it is to every junction and end, starting so far from each of these."""
        known: dict[int, float] = {}
        queue = [(m, j) for j, m in start]
        heapq.heapify(queue)
        while queue:
            metres, here = heapq.heappop(queue)
            if here in known:
                continue
            known[here] = metres
            for there, step in self.on[here]:
                if there not in known:
                    heapq.heappush(queue, (metres + step, there))
        return known

    def between(self, junction: int) -> dict[int, float]:
        if junction not in self._from:
            self._from[junction] = self.far([(junction, 0.0)])
        return self._from[junction]

    def nearest(self, spot: tuple[float, float]) -> tuple[float, list[tuple[int, float]]]:
        """How far a spot is from the nearest trail, and from there to that stretch's two ends."""
        best = (math.inf, 0.0, None)
        for line in self.lines:
            walked, points = 0.0, line[3]
            for (ax, ay), (bx, by) in pairwise(points):
                step = math.hypot(bx - ax, by - ay)
                share = max(0.0, min(1.0, ((spot[0] - ax) * (bx - ax) + (spot[1] - ay) * (by - ay)) / step**2)) if step else 0.0
                off = math.hypot(spot[0] - ax - share * (bx - ax), spot[1] - ay - share * (by - ay))
                if off < best[0]:
                    best = (off, walked + share * step, line)
                walked += step
        if best[2] is None:
            return math.inf, []
        a, b, metres, points = best[2]
        whole = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in pairwise(points)) or 1.0
        return best[0], [(a, metres * best[1] / whole), (b, metres * (1 - best[1] / whole))]

    def ways(self, lon: float, lat: float) -> tuple[tuple[float, float], list[dict]]:
        """The ways out of a spot: of the junction it is at, or both ways along the trail it is on. Each with the junction
        or end it leads to first (`to`), how far that is, and which way it leaves (`leaves`, a compass bearing). And where
        on the trails the spot is, in metres."""
        spot = self.flat(lon, lat)
        near = min(((math.dist(spot, p), j) for j, p in self.meeting.items()), default=(math.inf, None))
        out = []
        if near[0] <= AT_M:
            for i, (a, b, metres, points) in enumerate(self.lines):
                if a == near[1]:
                    out.append({"to": b, "metres": metres, "leaves": _leaves(points), "line": i})
                if b == near[1]:
                    out.append({"to": a, "metres": metres, "leaves": _leaves(points[::-1]), "line": i})
            return self.meeting[near[1]], out
        _, at, line, before, after = self._on(spot)
        if line is None:
            return spot, []
        a, b, metres, points = self.lines[line]
        whole = _length(points) or 1.0
        for to, part in ((a, before[::-1]), (b, after)):
            if _length(part) > 1:
                out.append({"to": to, "metres": metres * _length(part) / whole, "leaves": _leaves(part), "line": line})
        return at, out

    def _on(self, spot: tuple[float, float]) -> tuple:
        """The nearest point of a trail to a spot: how far off, where, on which line, and the line before and after it."""
        best = (math.inf, spot, None, [], [])
        for n, line in enumerate(self.lines):
            points = line[3]
            for i, ((ax, ay), (bx, by)) in enumerate(pairwise(points)):
                step = math.hypot(bx - ax, by - ay)
                share = max(0.0, min(1.0, ((spot[0] - ax) * (bx - ax) + (spot[1] - ay) * (by - ay)) / step**2)) if step else 0.0
                at = (ax + share * (bx - ax), ay + share * (by - ay))
                if (off := math.dist(spot, at)) < best[0]:
                    best = (off, at, n, [*points[:i + 1], at], [at, *points[i + 1:]])
        return best

    def on_line(self, spot: tuple[float, float]) -> tuple | None:
        """Where on which trail a spot is: the line, how far it is from there to each of its ends, and what those are."""
        _, _, line, before, after = self._on(spot)
        if line is None:
            return None
        a, b, metres, points = self.lines[line]
        whole = _length(points) or 1.0
        return line, metres * _length(before) / whole, metres * _length(after) / whole, a, b

    def lonlat(self, at: tuple[float, float]) -> tuple[float, float]:
        return round(at[0] / self.wide, 6), round(at[1] / 111400, 6)


def _length(points: list) -> float:
    return sum(math.dist(a, b) for a, b in pairwise(points))


def _leaves(points: list) -> float:
    """Which way a line leaves its first point, taken over its first metres."""
    left, end = BEARING_OVER_M, points[-1]
    for a, b in pairwise(points):
        step = math.dist(a, b)
        if step >= left and step:
            end = (a[0] + (b[0] - a[0]) * left / step, a[1] + (b[1] - a[1]) * left / step)
            break
        left -= step
    return bearing(points[0], end)
