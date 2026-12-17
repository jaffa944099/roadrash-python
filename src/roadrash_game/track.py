"""Track geometry, smooth cosine road builder, and multi-track layouts."""
from __future__ import annotations

import math
import random

from .config import SEG_L, TrackSpec


class Segment:
    """Single pseudo-3D road slice."""

    __slots__ = ("index", "z0", "z1", "y0", "y1", "curve", "props", "is_start", "is_finish", "curve_warn")

    def __init__(self, index: int, y0: float, y1: float, curve: float) -> None:
        self.index = index
        self.z0 = index * SEG_L
        self.z1 = (index + 1) * SEG_L
        self.y0 = y0
        self.y1 = y1
        self.curve = curve
        # Tuple format: (side: -1|1|0, offset_factor: float, kind: str, variant: int, seed: int)
        self.props: list[tuple[int, float, str, int, int]] = []
        self.is_start = False
        self.is_finish = False
        self.curve_warn = 0  # -1 left, +1 right, 0 none


def _ease_in(a: float, b: float, pct: float) -> float:
    return a + (b - a) * (pct * pct)


def _ease_out(a: float, b: float, pct: float) -> float:
    return a + (b - a) * (1.0 - (1.0 - pct) * (1.0 - pct))


def _ease_in_out(a: float, b: float, pct: float) -> float:
    return a + (b - a) * (-math.cos(pct * math.pi) / 2.0 + 0.5)


class Track:
    """Continuous pseudo-3D road built from smooth curved & sloped sections."""

    def __init__(self, spec: TrackSpec) -> None:
        self.spec = spec
        self.segments: list[Segment] = []
        self.finish_index: int = 0
        self.finish_z: float = 0.0
        self.total_z: float = 0.0
        self._build()

    def _last_y(self) -> float:
        return self.segments[-1].y1 if self.segments else 0.0

    def _add_segment(self, curve: float, y1: float) -> Segment:
        idx = len(self.segments)
        y0 = self._last_y()
        seg = Segment(idx, y0, y1, curve)
        self.segments.append(seg)
        return seg

    def add_road(self, enter: int, hold: int, leave: int, curve: float, hill_y: float = 0.0) -> None:
        """Append a smoothly eased curve + elevation section."""
        start_y = self._last_y()
        end_y = start_y + hill_y
        total = max(1, enter + hold + leave)
        for n in range(enter):
            pct_c = n / max(1, enter)
            pct_y = len(self.segments)
            _ = pct_y
            c = _ease_in(0.0, curve, pct_c)
            y = _ease_in_out(start_y, end_y, (n + 1) / total)
            self._add_segment(c, y)
        for n in range(hold):
            y = _ease_in_out(start_y, end_y, (enter + n + 1) / total)
            self._add_segment(curve, y)
        for n in range(leave):
            pct_c = n / max(1, leave)
            c = _ease_out(curve, 0.0, pct_c)
            y = _ease_in_out(start_y, end_y, (enter + hold + n + 1) / total)
            self._add_segment(c, y)

    def add_straight(self, length: int = 25) -> None:
        self.add_road(0, length, 0, 0.0, 0.0)

    def add_curve(self, enter: int, hold: int, leave: int, curve: float, hill_y: float = 0.0) -> None:
        self.add_road(enter, hold, leave, curve, hill_y)

    def add_hill(self, enter: int, hold: int, leave: int, hill_y: float) -> None:
        self.add_road(enter, hold, leave, 0.0, hill_y)

    def add_scurve(self, seg_len: int, curve: float, hill_y: float = 0.0) -> None:
        self.add_road(seg_len // 2, seg_len, seg_len // 2, curve, hill_y * 0.5)
        self.add_road(seg_len // 2, seg_len, seg_len // 2, -curve, -hill_y * 0.5)

    def _build(self) -> None:
        tid = self.spec.id
        # Start grid straight
        self.add_straight(36)

        if tid == "pacific":
            self.add_curve(20, 45, 20, 2.2, 600)
            self.add_straight(20)
            self.add_hill(20, 30, 20, 1400)
            self.add_curve(20, 50, 20, -2.6, -1200)
            self.add_scurve(32, 2.0, 900)
            self.add_straight(30)
            self.add_curve(25, 65, 25, 3.0, -700)
            self.add_hill(20, 35, 20, 1600)
            self.add_curve(20, 45, 20, -2.4, -1500)
            self.add_straight(45)
        elif tid == "sierra":
            self.add_curve(18, 55, 18, -2.8, 1100)
            self.add_hill(22, 35, 22, -1600)
            self.add_curve(20, 60, 20, 3.4, 1500)
            self.add_scurve(36, 2.7, -900)
            self.add_straight(25)
            self.add_curve(22, 55, 22, -3.5, 1800)
            self.add_hill(20, 30, 20, -2200)
            self.add_curve(25, 65, 25, 3.1, 1200)
            self.add_scurve(30, -2.5, -600)
            self.add_straight(45)
        elif tid == "redwood":
            self.add_hill(18, 28, 18, 1900)
            self.add_curve(18, 50, 18, 3.6, -1600)
            self.add_scurve(34, -3.2, 1400)
            self.add_curve(18, 45, 18, -3.8, -1400)
            self.add_hill(20, 30, 20, 2200)
            self.add_curve(20, 55, 20, 3.4, -1800)
            self.add_scurve(38, 3.1, 1000)
            self.add_curve(18, 50, 18, -3.6, -1200)
            self.add_straight(48)
        else:  # neon
            self.add_curve(18, 55, 18, 3.2, 900)
            self.add_scurve(36, -3.4, 1300)
            self.add_hill(20, 30, 20, -2100)
            self.add_curve(20, 65, 20, -3.8, 1600)
            self.add_straight(32)
            self.add_curve(20, 60, 20, 4.0, -1700)
            self.add_scurve(38, 3.3, 1200)
            self.add_curve(18, 50, 18, -3.5, -1000)
            self.add_straight(30)
            self.add_curve(20, 50, 20, 2.8, 600)
            self.add_straight(52)

        # Mark start & finish, then add post-finish runout so camera never runs off end
        self.segments[10].is_start = True
        self.finish_index = len(self.segments) - 20
        self.segments[self.finish_index].is_finish = True
        self.finish_z = self.finish_index * SEG_L

        # Runout straight
        self.add_straight(190)
        self.total_z = len(self.segments) * SEG_L

        self._populate_scenery()

    def _populate_scenery(self) -> None:
        rng = random.Random(hash(self.spec.id) & 0xFFFFFFFF)
        theme = self.spec.theme
        n_seg = len(self.segments)

        # Start & finish gantries
        self.segments[10].props.append((0, 0.0, "gantry", 0, 1))
        self.segments[self.finish_index].props.append((0, 0.0, "gantry", 1, 2))

        for i in range(n_seg):
            seg = self.segments[i]
            # Curve warning chevrons before sharp bends
            if i + 12 < n_seg:
                ahead = self.segments[i + 12]
                if abs(ahead.curve) >= 2.6 and abs(seg.curve) < 1.0 and i % 6 == 0:
                    side = -1 if ahead.curve > 0 else 1
                    seg.curve_warn = 1 if ahead.curve > 0 else -1
                    seg.props.append((side, 1.32, "chevron", seg.curve_warn, i))

            if theme == "coast":
                if i % 4 == 0:
                    seg.props.append((-1, 1.45 + rng.uniform(0.0, 0.8), "palm", rng.randint(0, 2), i))
                    seg.props.append((1, 1.45 + rng.uniform(0.0, 0.8), "palm", rng.randint(0, 2), i + 100))
                if i % 15 == 5:
                    side = 1 if (i // 15) % 2 == 0 else -1
                    seg.props.append((side, 1.65, "billboard", rng.randint(0, 3), i))
                if i % 22 == 10:
                    seg.props.append((-1, 2.5, "building", rng.randint(0, 3), i))

            elif theme == "desert":
                if i % 5 == 0:
                    side = -1 if i % 10 == 0 else 1
                    seg.props.append((side, 1.45 + rng.uniform(0.0, 1.1), "cactus", rng.randint(0, 2), i))
                if i % 9 == 2:
                    side = 1 if i % 18 == 2 else -1
                    seg.props.append((side, 2.2 + rng.uniform(0.0, 1.2), "rock", rng.randint(0, 2), i))
                if i % 18 == 7:
                    seg.props.append((-1 if (i % 36 == 7) else 1, 1.6, "billboard", rng.randint(0, 3), i))

            elif theme == "forest":
                if i % 3 == 0:
                    seg.props.append((-1, 1.38 + rng.uniform(0.0, 0.9), "pine", rng.randint(0, 2), i))
                    seg.props.append((1, 1.38 + rng.uniform(0.0, 0.9), "pine", rng.randint(0, 2), i + 500))
                if i % 11 == 4:
                    seg.props.append((-1, 2.4 + rng.uniform(0.0, 1.3), "pine", rng.randint(0, 2), i + 900))
                    seg.props.append((1, 2.4 + rng.uniform(0.0, 1.3), "pine", rng.randint(0, 2), i + 1200))
                if i % 20 == 9:
                    seg.props.append((1, 1.55, "billboard", rng.randint(0, 3), i))

            else:  # neon
                if i % 5 == 0:
                    seg.props.append((-1, 1.28, "lamp", 0, i))
                    seg.props.append((1, 1.28, "lamp", 1, i + 1))
                if i % 10 == 2:
                    seg.props.append((-1, 2.15 + rng.uniform(0.0, 0.6), "building", rng.randint(0, 3), i))
                    seg.props.append((1, 2.15 + rng.uniform(0.0, 0.6), "building", rng.randint(0, 3), i + 300))
                if i % 24 == 12:
                    seg.props.append((0, 0.0, "neon_arch", rng.randint(0, 2), i))

    def get_segment(self, z: float) -> Segment:
        idx = int(z // SEG_L) % len(self.segments)
        return self.segments[idx]

    def get_segment_clamped(self, idx: int) -> Segment:
        idx = max(0, min(len(self.segments) - 1, idx))
        return self.segments[idx]

    def elevation_at(self, z: float) -> float:
        idx = int(z // SEG_L)
        if idx < 0:
            return self.segments[0].y0
        if idx >= len(self.segments):
            return self.segments[-1].y1
        seg = self.segments[idx]
        pct = (z - seg.z0) / SEG_L
        return seg.y0 + (seg.y1 - seg.y0) * pct
