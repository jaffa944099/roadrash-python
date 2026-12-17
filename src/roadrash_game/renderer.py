"""Pseudo-3D road projection, procedural bike/scenery art, rear-view mirrors, and HUD."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

import pygame

from .bike_renderer import draw_motorcycle
from .config import (
    BASE_FOV,
    BIKES,
    CAM_H,
    DRAW_D,
    HOR,
    NITRO_FOV,
    PLAYER_Z_OFFSET,
    ROAD_W,
    SEG_L,
    TRACKS,
    WEAPON_STATS,
    Color,
    TrackSpec,
)
from .entities import (
    ParticleSystem,
    Player,
    Rival,
    TrafficVehicle,
    compute_race_standings,
    speed_to_kmh,
)
from .track import Track

CURVE_STEP: float = 1.4


def _lerp_col(c1: Color, c2: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def project_point(
    wx: float,
    wy: float,
    wz_rel: float,
    cam_x: float,
    cam_y: float,
    cam_d: float,
    w: int,
    h: int,
    hor: int,
) -> tuple[float, float, float, float]:
    """Project world coordinate (wx, wy, wz_rel) to screen (sx, sy, sw, scale)."""
    dz = max(60.0, wz_rel)
    scale = cam_d / dz
    sx = w * 0.5 + scale * (wx - cam_x) * (w * 0.5)
    sy = hor - scale * (wy - cam_y) * (h * 0.5)
    sw = scale * ROAD_W * (w * 0.5)
    return sx, sy, sw, scale


@dataclass
class ProjectedSeg:
    index: int
    x0: float
    y0: float
    w0: float
    x1: float
    y1: float
    w1: float
    scale0: float
    fog: float
    clip_y: float
    curve_x: float


class Renderer:
    """Renders the pseudo-3D world, bikes, traffic, scenery, mirrors, and UI."""

    def __init__(self, screen: pygame.Surface) -> None:
        self.scr = screen
        self.w = screen.get_width()
        self.h = screen.get_height()

        self.f_xl = pygame.font.SysFont(None, 64, bold=True)
        self.f_lg = pygame.font.SysFont(None, 40, bold=True)
        self.f_md = pygame.font.SysFont(None, 26, bold=True)
        self.f_sm = pygame.font.SysFont(None, 20, bold=True)
        self.f_xs = pygame.font.SysFont(None, 17)

        self._cached_track_id: str | None = None
        self._sky_surf: pygame.Surface | None = None
        self._mtn_far_surf: pygame.Surface | None = None
        self._mtn_near_surf: pygame.Surface | None = None

        # Pre-allocated reusable overlays
        self._hud_top = pygame.Surface((self.w, 64), pygame.SRCALPHA)
        self._hud_top.fill((8, 12, 24, 185))
        self._dim_overlay = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        self._shadow_surf = pygame.Surface((160, 44), pygame.SRCALPHA)
        pygame.draw.ellipse(self._shadow_surf, (0, 0, 0, 80), self._shadow_surf.get_rect())

        # Mirror surfaces
        self._mirror_w = 186
        self._mirror_h = 62
        self._mirror_l = pygame.Surface((self._mirror_w, self._mirror_h))
        self._mirror_r = pygame.Surface((self._mirror_w, self._mirror_h))

    def ensure_track_cache(self, spec: TrackSpec) -> None:
        if self._cached_track_id == spec.id:
            return
        self._cached_track_id = spec.id
        self._build_sky_and_mountains(spec)

    def _build_sky_and_mountains(self, spec: TrackSpec) -> None:
        sky_h = HOR + 35
        sky = pygame.Surface((self.w, sky_h))
        for y in range(sky_h):
            t = y / max(1, sky_h - 1)
            col = _lerp_col(spec.sky_top, spec.sky_bot, t)
            pygame.draw.line(sky, col, (0, y), (self.w, y))

        rng = random.Random(hash(spec.id) & 0xFFFF)
        if spec.night_mode:
            # Stars
            for _ in range(95):
                sx = rng.randint(0, self.w - 1)
                sy = rng.randint(6, HOR - 28)
                br = rng.randint(150, 255)
                r = 2 if rng.random() > 0.85 else 1
                pygame.draw.circle(sky, (br, br, min(255, br + 20)), (sx, sy), r)
            # Synthwave horizon sun with scanline stripes
            sun_x, sun_y, sun_r = self.w // 2, HOR - 38, 66
            for dy in range(-sun_r, sun_r + 1):
                if dy > 10 and (dy // 7) % 2 == 0:
                    continue
                half_w = int(math.sqrt(max(0, sun_r * sun_r - dy * dy)))
                u = (dy + sun_r) / (2 * sun_r)
                scol = _lerp_col((255, 225, 70), spec.sun_col, u)
                pygame.draw.line(sky, scol, (sun_x - half_w, sun_y + dy), (sun_x + half_w, sun_y + dy))
        else:
            # Sun / Moon glow
            sun_x = int(self.w * 0.72) if spec.theme != "desert" else int(self.w * 0.50)
            sun_y = HOR - 62 if spec.theme != "desert" else HOR - 32
            glow = pygame.Surface((180, 180), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*spec.sun_col, 42), (90, 90), 82)
            pygame.draw.circle(glow, (*spec.sun_col, 85), (90, 90), 54)
            sky.blit(glow, (sun_x - 90, sun_y - 90))
            pygame.draw.circle(sky, spec.sun_col, (sun_x, sun_y), 32)
            # Fluffy clouds
            for _ in range(9):
                cx = rng.randint(40, self.w - 40)
                cy = rng.randint(18, HOR - 65)
                cw = rng.randint(85, 165)
                cs = pygame.Surface((cw, 36), pygame.SRCALPHA)
                alpha = 95 if spec.theme != "forest" else 55
                pygame.draw.ellipse(cs, (255, 255, 255, alpha), (0, 8, cw, 24))
                pygame.draw.ellipse(cs, (255, 255, 255, alpha), (cw // 5, 0, cw // 2, 26))
                sky.blit(cs, (cx - cw // 2, cy))

        self._sky_surf = sky

        # Parallax mountain/skyline tiles (2x width for seamless horizontal wrap)
        tw = self.w * 2
        mh = 140
        far = pygame.Surface((tw, mh), pygame.SRCALPHA)
        near = pygame.Surface((tw, mh), pygame.SRCALPHA)

        if spec.theme == "neon":
            # City skyline silhouettes
            x = 0
            while x < tw:
                bw = rng.randint(36, 72)
                bh = rng.randint(34, 118)
                pygame.draw.rect(far, spec.mtn_far, (x, mh - bh, bw - 3, bh))
                for wy in range(mh - bh + 8, mh - 10, 10):
                    for wx in range(x + 5, x + bw - 9, 9):
                        if rng.random() > 0.45:
                            wc = (255, 90, 190) if rng.random() > 0.5 else (80, 235, 255)
                            pygame.draw.rect(far, wc, (wx, wy, 4, 5))
                x += bw
            x = 0
            while x < tw:
                bw = rng.randint(44, 88)
                bh = rng.randint(24, 78)
                pygame.draw.rect(near, spec.mtn_near, (x, mh - bh, bw - 4, bh))
                x += bw
        else:
            pts_far: list[tuple[int, int]] = [(0, mh)]
            pts_near: list[tuple[int, int]] = [(0, mh)]
            steps = 48
            for i in range(steps + 1):
                u = i / steps
                px = int(u * tw)
                ang = u * 2.0 * math.pi
                yf = mh - int(45 + 32 * math.sin(ang * 2.0 + 0.5) + 18 * math.cos(ang * 5.0))
                yn = mh - int(25 + 22 * math.sin(ang * 3.0 + 1.4) + 12 * math.sin(ang * 7.0))
                if spec.theme == "desert":
                    # Flat-top mesas
                    yf = mh - (72 if int(u * 10) % 3 == 0 else 36)
                pts_far.append((px, yf))
                pts_near.append((px, yn))
            pts_far.append((tw, mh))
            pts_near.append((tw, mh))
            pygame.draw.polygon(far, spec.mtn_far, pts_far)
            pygame.draw.polygon(near, spec.mtn_near, pts_near)

        self._mtn_far_surf = far
        self._mtn_near_surf = near

    def compute_projection(
        self, track: Track, player: Player, fov: float
    ) -> tuple[list[ProjectedSeg], float, float, float]:
        """Compute Lou's Pseudo-3D projected road segments and camera coordinates."""
        n_seg = len(track.segments)
        cam_z = max(0.0, player.z - PLAYER_Z_OFFSET)
        base_idx = int(cam_z // SEG_L)
        base_pct = (cam_z % SEG_L) / SEG_L
        cam_y = CAM_H + track.elevation_at(cam_z)
        cam_d = 1.0 / math.tan(math.radians(fov * 0.5))

        # First determine curve X offset at the player's Z (~4.5 segments ahead of camera)
        player_seg_f = (player.z - cam_z) / SEG_L
        whole_n = int(player_seg_f)
        frac_n = player_seg_f - whole_n
        px_curve = 0.0
        pdx = -(track.segments[base_idx % n_seg].curve * CURVE_STEP * base_pct)
        for n in range(whole_n):
            seg = track.segments[(base_idx + n) % n_seg]
            px_curve += pdx
            pdx += seg.curve * CURVE_STEP
        px_curve += pdx * frac_n

        cam_x = player.x * ROAD_W + px_curve

        # Main front-to-back projection with maxy hill-crest occlusion
        x = 0.0
        dx = -(track.segments[base_idx % n_seg].curve * CURVE_STEP * base_pct)
        maxy = float(self.h)
        projected: list[ProjectedSeg] = []

        for n in range(DRAW_D):
            seg_idx = (base_idx + n) % n_seg
            seg = track.segments[seg_idx]
            z0 = (n - base_pct) * SEG_L
            z1 = (n + 1 - base_pct) * SEG_L
            if z1 <= 60.0:
                x += dx
                dx += seg.curve * CURVE_STEP
                continue

            x0, y0, w0, sc0 = project_point(x, seg.y0, max(60.0, z0), cam_x, cam_y, cam_d, self.w, self.h, HOR)
            x1, y1, w1, _ = project_point(x + dx, seg.y1, z1, cam_x, cam_y, cam_d, self.w, self.h, HOR)

            clip_y = maxy
            f = min(1.0, (n / (DRAW_D * 0.88)) ** 1.35)

            if y1 < maxy and y0 > y1:
                projected.append(
                    ProjectedSeg(
                        index=seg_idx,
                        x0=x0,
                        y0=min(y0, maxy),
                        w0=w0,
                        x1=x1,
                        y1=y1,
                        w1=w1,
                        scale0=sc0,
                        fog=f,
                        clip_y=clip_y,
                        curve_x=x,
                    )
                )
                maxy = y1
            else:
                # Store invisible slot if needed? No, occluded segments don't draw road or sprites
                pass

            x += dx
            dx += seg.curve * CURVE_STEP

        return projected, cam_x, cam_y, cam_d

    def render_world(
        self,
        track: Track,
        player: Player,
        rivals: list[Rival],
        traffic: list[TrafficVehicle],
        particles: ParticleSystem,
        shake_amount: float = 0.0,
        attract_mode: bool = False,
    ) -> None:
        spec = track.spec
        self.ensure_track_cache(spec)
        scr = self.scr

        fov = NITRO_FOV if player.nitro_active else BASE_FOV
        projected, cam_x, cam_y, cam_d = self.compute_projection(track, player, fov)

        # Parallax scroll proportional to camera curve & lateral position
        cur_seg = track.get_segment(player.z)
        parallax_shift = int((player.z * 0.015 + cur_seg.curve * 45 + player.x * 35)) % self.w

        # Sky + Parallax Mountains
        if self._sky_surf:
            scr.blit(self._sky_surf, (0, 0))
        if self._mtn_far_surf:
            scr.blit(self._mtn_far_surf, (-parallax_shift, HOR - 118))
        if self._mtn_near_surf:
            near_shift = (parallax_shift * 2) % self.w
            scr.blit(self._mtn_near_surf, (-near_shift, HOR - 102))

        # Ground fill below horizon
        pygame.draw.rect(scr, spec.grass_a, (0, HOR, self.w, self.h - HOR))

        # Map segment index -> projected segment for fast sprite lookup
        proj_by_idx: dict[int, ProjectedSeg] = {ps.index: ps for ps in projected}

        # Draw road back-to-front
        for ps in reversed(projected):
            seg = track.segments[ps.index]
            alt = (ps.index // 2) % 2 == 0
            f = ps.fog
            grass_c = _lerp_col(spec.grass_a if alt else spec.grass_b, spec.fog_col, f)
            road_c = _lerp_col(spec.road_a if alt else spec.road_b, spec.fog_col, f)
            kerb_c = _lerp_col(spec.kerb_a if alt else spec.kerb_b, spec.fog_col, f)

            y0, y1 = int(ps.y0), int(ps.y1)
            if y0 <= y1:
                continue

            # Grass band
            pygame.draw.rect(scr, grass_c, (0, y1, self.w, y0 - y1 + 1))

            # Road trapezoid
            pygame.draw.polygon(
                scr,
                road_c,
                [(ps.x0 - ps.w0, y0), (ps.x0 + ps.w0, y0), (ps.x1 + ps.w1, y1), (ps.x1 - ps.w1, y1)],
            )

            # Rumble kerbs
            kw0 = max(2.0, ps.w0 * 0.085)
            kw1 = max(1.0, ps.w1 * 0.085)
            pygame.draw.polygon(
                scr,
                kerb_c,
                [
                    (ps.x0 - ps.w0 - kw0, y0),
                    (ps.x0 - ps.w0, y0),
                    (ps.x1 - ps.w1, y1),
                    (ps.x1 - ps.w1 - kw1, y1),
                ],
            )
            pygame.draw.polygon(
                scr,
                kerb_c,
                [
                    (ps.x0 + ps.w0, y0),
                    (ps.x0 + ps.w0 + kw0, y0),
                    (ps.x1 + ps.w1 + kw1, y1),
                    (ps.x1 + ps.w1, y1),
                ],
            )

            # Start / Finish checkered strip
            if seg.is_start or seg.is_finish:
                n_checks = 12
                for ci in range(n_checks):
                    u0 = -1.0 + 2.0 * (ci / n_checks)
                    u1 = -1.0 + 2.0 * ((ci + 1) / n_checks)
                    c_col = (245, 245, 245) if (ci + ps.index) % 2 == 0 else (20, 20, 24)
                    pygame.draw.polygon(
                        scr,
                        _lerp_col(c_col, spec.fog_col, f),
                        [
                            (ps.x0 + u0 * ps.w0, y0),
                            (ps.x0 + u1 * ps.w0, y0),
                            (ps.x1 + u1 * ps.w1, y1),
                            (ps.x1 + u0 * ps.w1, y1),
                        ],
                    )
            else:
                # Double-yellow center line
                div0 = max(1.0, ps.w0 * 0.015)
                div1 = max(1.0, ps.w1 * 0.015)
                dc = _lerp_col(spec.divider_col, spec.fog_col, f)
                for side in (-1, 1):
                    off0 = side * div0 * 1.4
                    off1 = side * div1 * 1.4
                    pygame.draw.polygon(
                        scr,
                        dc,
                        [
                            (ps.x0 + off0 - div0 * 0.5, y0),
                            (ps.x0 + off0 + div0 * 0.5, y0),
                            (ps.x1 + off1 + div1 * 0.5, y1),
                            (ps.x1 + off1 - div1 * 0.5, y1),
                        ],
                    )

                # Dashed lane dividers at -0.5 and +0.5
                if alt and ps.w0 > 18:
                    lc = _lerp_col(spec.lane_col, spec.fog_col, f)
                    lw0 = max(1.0, ps.w0 * 0.016)
                    lw1 = max(1.0, ps.w1 * 0.016)
                    for lane_x in (-0.5, 0.5):
                        lx0 = ps.x0 + lane_x * ps.w0
                        lx1 = ps.x1 + lane_x * ps.w1
                        pygame.draw.polygon(
                            scr,
                            lc,
                            [(lx0 - lw0, y0), (lx0 + lw0, y0), (lx1 + lw1, y1), (lx1 - lw1, y1)],
                        )

            # Subtle guardrails on curves
            if abs(seg.curve) > 1.2 and ps.w0 > 14:
                rc = _lerp_col((170, 178, 192), spec.fog_col, f)
                rh0 = max(2.0, ps.w0 * 0.06)
                rh1 = max(1.0, ps.w1 * 0.06)
                for side in (-1, 1):
                    gx0 = ps.x0 + side * (ps.w0 + kw0 * 1.4)
                    gx1 = ps.x1 + side * (ps.w1 + kw1 * 1.4)
                    pygame.draw.line(scr, rc, (gx0, y0 - rh0), (gx1, y1 - rh1), max(1, int(ps.w0 * 0.012)))

        # Build back-to-front sprite queue split around player_z
        far_items: list[tuple[float, float, str, Any]] = []
        near_items: list[tuple[float, float, str, Any]] = []

        cam_z = max(0.0, player.z - PLAYER_Z_OFFSET)
        n_seg = len(track.segments)

        # Roadside props
        for ps in projected:
            seg = track.segments[ps.index]
            seg_z = seg.z0
            for side, offset, kind, variant, seed in seg.props:
                if kind in ("gantry", "neon_arch"):
                    sx = ps.x0
                    far_items.append((ps.y0, ps.clip_y, kind, (sx, ps.y0, ps.w0, ps.fog, variant)))
                else:
                    sx = ps.x0 + side * ps.w0 * offset
                    sc = ps.w0 / 480.0
                    far_items.append((ps.y0, ps.clip_y, kind, (sx, ps.y0, sc, ps.fog, variant, seed, side)))

        # Helper to map an entity's z into a visible ProjectedSeg
        def _project_entity(ez: float, ex_norm: float) -> tuple[float, float, float, float, float] | None:
            dz = ez - cam_z
            if dz < 90.0 or dz > DRAW_D * SEG_L:
                return None
            idx = int(ez // SEG_L) % n_seg
            ps = proj_by_idx.get(idx)
            if ps is None:
                return None
            pct = (ez % SEG_L) / SEG_L
            sx = ps.x0 + (ps.x1 - ps.x0) * pct + ex_norm * (ps.w0 + (ps.w1 - ps.w0) * pct)
            sy = ps.y0 + (ps.y1 - ps.y0) * pct
            sw = ps.w0 + (ps.w1 - ps.w0) * pct
            sc = sw / 420.0
            return sx, sy, sc, ps.clip_y, ps.fog

        # Traffic vehicles
        for car in traffic:
            res = _project_entity(car.z, car.x)
            if res is None:
                continue
            sx, sy, sc, clip_y, f = res
            if sc < 0.04:
                continue
            bucket = far_items if car.z >= player.z else near_items
            bucket.append((sy, clip_y, "car", (car, sx, sy, sc, f)))

        # Rival bikers
        for rival in rivals:
            res = _project_entity(rival.z, rival.x)
            if res is None:
                continue
            sx, sy, sc, clip_y, f = res
            if sc < 0.04:
                continue
            bucket = far_items if rival.z >= player.z else near_items
            bucket.append((sy, clip_y, "rival", (rival, sx, sy, sc, f)))

        # Sort back-to-front by screen Y (smaller Y = further away)
        far_items.sort(key=lambda it: it[0])
        near_items.sort(key=lambda it: it[0])

        self._draw_sprite_bucket(far_items, spec)

        # Player bike (hidden during attract mode if desired, or shown cruising!)
        if not attract_mode:
            self._draw_player_bike(player, shake_amount)

        self._draw_sprite_bucket(near_items, spec)
        scr.set_clip(None)

        # Particles & floating popups
        self._draw_particles(particles)

        # Speed lines when blazing fast
        sr = player.speed / max(1.0, player.bike.top_speed)
        if sr > 0.78 and player.wipeout_timer <= 0.0:
            n_lines = int((sr - 0.75) * 28)
            for i in range(n_lines):
                ang = (i * 2.399 + player.z * 0.01) % (2.0 * math.pi)
                r0 = 270 + (i % 4) * 35
                r1 = r0 + 55 + int(sr * 35)
                cx, cy = self.w * 0.5, self.h * 0.52
                col = (140, 230, 255) if player.nitro_active else (235, 240, 255)
                pygame.draw.line(
                    scr,
                    col,
                    (cx + math.cos(ang) * r0, cy + math.sin(ang) * r0),
                    (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                    2,
                )

    def _draw_sprite_bucket(self, items: list[tuple[float, float, str, Any]], spec: TrackSpec) -> None:
        scr = self.scr
        for _, clip_y, kind, data in items:
            if clip_y <= HOR - 40:
                continue
            scr.set_clip(pygame.Rect(0, 0, self.w, int(min(self.h, clip_y))))
            if kind == "palm":
                self._draw_palm(*data, spec)
            elif kind == "pine":
                self._draw_pine(*data, spec)
            elif kind == "cactus":
                self._draw_cactus(*data, spec)
            elif kind == "rock":
                self._draw_rock(*data, spec)
            elif kind == "lamp":
                self._draw_lamp(*data, spec)
            elif kind == "building":
                self._draw_building(*data, spec)
            elif kind == "billboard":
                self._draw_billboard(*data, spec)
            elif kind == "chevron":
                self._draw_chevron(*data, spec)
            elif kind == "gantry":
                self._draw_gantry(*data, spec)
            elif kind == "neon_arch":
                self._draw_neon_arch(*data, spec)
            elif kind == "car":
                self._draw_vehicle(*data, spec)
            elif kind == "rival":
                self._draw_rival_bike(*data, spec)
        scr.set_clip(None)

    def _draw_palm(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        th = max(6, int(185 * sc))
        tw = max(2, int(14 * sc))
        lean = side * int(18 * sc)
        trunk_c = _lerp_col((128, 84, 48), spec.fog_col, f)
        pygame.draw.polygon(
            scr,
            trunk_c,
            [(ix - tw // 2, iy), (ix + tw // 2, iy), (ix + lean + tw // 4, iy - th), (ix + lean - tw // 4, iy - th)],
        )
        tx, ty = ix + lean, iy - th
        leaf_c = _lerp_col((28, 152, 52), spec.fog_col, f)
        leaf_hi = _lerp_col((58, 188, 72), spec.fog_col, f)
        for ang in (-2.6, -1.9, -1.1, -0.4, 0.3):
            ex = tx + int(math.cos(ang) * 76 * sc)
            ey = ty + int(math.sin(ang) * 44 * sc) + int(18 * sc)
            pygame.draw.line(scr, leaf_c, (tx, ty), (ex, ey), max(2, int(8 * sc)))
            pygame.draw.line(scr, leaf_hi, (tx, ty), ((tx + ex) // 2, (ty + ey) // 2), max(1, int(4 * sc)))

    def _draw_pine(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        th = max(6, int(210 * sc))
        tw = max(2, int(16 * sc))
        pygame.draw.rect(scr, _lerp_col((86, 54, 30), spec.fog_col, f), (ix - tw // 2, iy - th // 3, tw, th // 3))
        c1 = _lerp_col((18, 84, 36), spec.fog_col, f)
        c2 = _lerp_col((28, 112, 46), spec.fog_col, f)
        for layer in range(3):
            ly = iy - int(th * (0.28 + layer * 0.24))
            lw = int((72 - layer * 16) * sc)
            lh = int(76 * sc)
            pygame.draw.polygon(scr, c1 if layer % 2 == 0 else c2, [(ix - lw, ly), (ix + lw, ly), (ix, ly - lh)])

    def _draw_cactus(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        ch = max(6, int(130 * sc))
        cw = max(2, int(16 * sc))
        col = _lerp_col((48, 142, 62), spec.fog_col, f)
        pygame.draw.rect(scr, col, (ix - cw // 2, iy - ch, cw, ch), border_radius=max(1, cw // 2))
        arm = max(2, int(28 * sc))
        aw = max(2, int(10 * sc))
        pygame.draw.rect(scr, col, (ix - cw // 2 - arm, iy - int(ch * 0.65), arm, aw))
        pygame.draw.rect(scr, col, (ix - cw // 2 - arm, iy - int(ch * 0.88), aw, int(ch * 0.28)))
        pygame.draw.rect(scr, col, (ix + cw // 2, iy - int(ch * 0.55), arm, aw))
        pygame.draw.rect(scr, col, (ix + cw // 2 + arm - aw, iy - int(ch * 0.82), aw, int(ch * 0.32)))

    def _draw_rock(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        ix, iy = int(x), int(y)
        rw, rh = max(6, int(140 * sc)), max(5, int(92 * sc))
        col = _lerp_col((145, 76, 54), spec.fog_col, f)
        hi = _lerp_col((178, 98, 66), spec.fog_col, f)
        pygame.draw.polygon(self.scr, col, [(ix - rw, iy), (ix + rw, iy), (ix + rw // 2, iy - rh), (ix - rw // 2, iy - rh)])
        pygame.draw.polygon(self.scr, hi, [(ix - rw // 2, iy - rh), (ix + rw // 2, iy - rh), (ix + rw // 4, iy - rh // 2), (ix - rw // 3, iy - rh // 2)])

    def _draw_lamp(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        ph = max(6, int(180 * sc))
        pw = max(1, int(7 * sc))
        arm = -side * int(34 * sc)
        pole_c = _lerp_col((130, 145, 175), spec.fog_col, f)
        pygame.draw.rect(scr, pole_c, (ix - pw // 2, iy - ph, pw, ph))
        pygame.draw.line(scr, pole_c, (ix, iy - ph), (ix + arm, iy - ph), max(1, pw))
        bulb_c = (90, 240, 255) if var % 2 == 0 else (255, 80, 195)
        pygame.draw.circle(scr, _lerp_col(bulb_c, spec.fog_col, f), (ix + arm, iy - ph + int(3 * sc)), max(2, int(8 * sc)))

    def _draw_building(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.04:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        bw = max(8, int((185 + (seed % 3) * 35) * sc))
        bh = max(10, int((290 + (seed % 4) * 55) * sc))
        pal = [(42, 34, 72), (56, 42, 88), (34, 52, 76), (68, 48, 66)]
        bcol = _lerp_col(pal[var % 4], spec.fog_col, f)
        pygame.draw.rect(scr, bcol, (ix - bw // 2, iy - bh, bw, bh))
        # Deterministic lit windows (zero flicker!)
        if bw > 20 and bh > 32:
            ww = max(2, int(12 * sc))
            wh = max(2, int(16 * sc))
            step_x = max(4, ww * 2)
            step_y = max(5, wh * 2)
            win_on = _lerp_col((255, 220, 130) if not spec.night_mode else (90, 235, 255), spec.fog_col, f)
            win_alt = _lerp_col((255, 80, 185), spec.fog_col, f)
            for row, wy in enumerate(range(iy - bh + step_y, iy - step_y, step_y)):
                for col_i, wx in enumerate(range(ix - bw // 2 + ww, ix + bw // 2 - ww, step_x)):
                    if ((seed * 31 + row * 17 + col_i * 13) % 5) != 0:
                        wc = win_alt if (spec.night_mode and (row + seed) % 3 == 0) else win_on
                        pygame.draw.rect(scr, wc, (wx, wy, ww, wh))

    def _draw_billboard(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.05:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        bw, bh = max(12, int(145 * sc)), max(8, int(68 * sc))
        by = iy - int(115 * sc)
        post_c = _lerp_col((95, 95, 105), spec.fog_col, f)
        for p in (-bw // 3, bw // 3):
            pygame.draw.rect(scr, post_c, (ix + p - max(1, int(3 * sc)), by + bh, max(2, int(6 * sc)), iy - (by + bh)))
        board_cols = [(210, 42, 42), (35, 115, 215), (225, 155, 25), (145, 45, 195)]
        bg = _lerp_col(board_cols[var % 4], spec.fog_col, f)
        pygame.draw.rect(scr, _lerp_col((240, 240, 245), spec.fog_col, f), (ix - bw // 2 - 2, by - 2, bw + 4, bh + 4))
        pygame.draw.rect(scr, bg, (ix - bw // 2, by, bw, bh))
        if bw > 45:
            labels = ["NITRO!", "TURBO", "RASH", "SPEED"]
            txt = self.f_xs.render(labels[var % 4], True, _lerp_col((255, 255, 255), spec.fog_col, f))
            scr.blit(txt, (ix - txt.get_width() // 2, by + bh // 2 - txt.get_height() // 2))

    def _draw_chevron(self, x: float, y: float, sc: float, f: float, var: int, seed: int, side: int, spec: TrackSpec) -> None:
        if sc < 0.05:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        bw, bh = max(8, int(52 * sc)), max(8, int(64 * sc))
        by = iy - int(95 * sc)
        pygame.draw.rect(scr, _lerp_col((90, 90, 95), spec.fog_col, f), (ix - max(1, int(3 * sc)), by + bh, max(2, int(6 * sc)), iy - (by + bh)))
        pygame.draw.rect(scr, _lerp_col((250, 200, 30), spec.fog_col, f), (ix - bw // 2, by, bw, bh))
        d = 1 if var > 0 else -1
        ac = _lerp_col((20, 20, 24), spec.fog_col, f)
        mid_y = by + bh // 2
        pygame.draw.lines(
            scr,
            ac,
            False,
            [(ix - d * bw // 4, by + bh // 4), (ix + d * bw // 4, mid_y), (ix - d * bw // 4, by + 3 * bh // 4)],
            max(2, int(5 * sc)),
        )

    def _draw_gantry(self, x: float, y: float, w0: float, f: float, var: int, spec: TrackSpec) -> None:
        if w0 < 24:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        gh = max(14, int(w0 * 0.42))
        pw = max(2, int(w0 * 0.045))
        steel = _lerp_col((195, 202, 215), spec.fog_col, f)
        pygame.draw.rect(scr, steel, (int(ix - w0 - pw), iy - gh, pw, gh))
        pygame.draw.rect(scr, steel, (int(ix + w0), iy - gh, pw, gh))
        banner_h = max(6, int(gh * 0.28))
        bcol = (35, 165, 70) if var == 0 else (225, 45, 45)
        pygame.draw.rect(scr, _lerp_col(bcol, spec.fog_col, f), (int(ix - w0 - pw), iy - gh, int(2 * (w0 + pw)), banner_h))
        if w0 > 90:
            label = "START" if var == 0 else "FINISH"
            txt = self.f_sm.render(label, True, (255, 255, 255))
            scr.blit(txt, (ix - txt.get_width() // 2, iy - gh + banner_h // 2 - txt.get_height() // 2))

    def _draw_neon_arch(self, x: float, y: float, w0: float, f: float, var: int, spec: TrackSpec) -> None:
        if w0 < 24:
            return
        scr = self.scr
        ix, iy = int(x), int(y)
        gh = max(14, int(w0 * 0.45))
        col = _lerp_col((255, 45, 175) if var % 2 == 0 else (40, 235, 255), spec.fog_col, f)
        thick = max(2, int(w0 * 0.025))
        pygame.draw.lines(
            scr,
            col,
            False,
            [(int(ix - w0), iy), (int(ix - w0), iy - gh), (int(ix + w0), iy - gh), (int(ix + w0), iy)],
            thick,
        )

    def _draw_vehicle(self, car: TrafficVehicle, x: float, y: float, sc: float, f: float, spec: TrackSpec) -> None:
        scr = self.scr
        ix, iy = int(x), int(y)
        if car.kind == "truck":
            vw, vh = max(12, int(138 * sc)), max(12, int(132 * sc))
        elif car.kind == "van":
            vw, vh = max(10, int(116 * sc)), max(10, int(92 * sc))
        else:
            vw, vh = max(10, int(112 * sc)), max(8, int(68 * sc))

        # Ground shadow
        sw = int(vw * 1.1)
        sh = max(4, int(18 * sc))
        pygame.draw.ellipse(scr, (15, 15, 20), (ix - sw // 2, iy - sh // 2, sw, sh))

        body_c = _lerp_col(car.color, spec.fog_col, f)
        dark_c = _lerp_col((max(0, car.color[0] - 55), max(0, car.color[1] - 55), max(0, car.color[2] - 55)), spec.fog_col, f)
        tyre_c = _lerp_col((24, 24, 28), spec.fog_col, f)

        # Wheels
        ww, wh = max(3, int(vw * 0.17)), max(3, int(vh * 0.25))
        pygame.draw.rect(scr, tyre_c, (ix - vw // 2 + 2, iy - wh // 2, ww, wh), border_radius=2)
        pygame.draw.rect(scr, tyre_c, (ix + vw // 2 - ww - 2, iy - wh // 2, ww, wh), border_radius=2)

        # Main chassis
        body_y = iy - int(vh * 0.62)
        pygame.draw.rect(scr, body_c, (ix - vw // 2, body_y, vw, int(vh * 0.56)), border_radius=max(2, int(8 * sc)))

        # Cabin / roof
        cab_w = int(vw * (0.86 if car.kind in ("truck", "van") else 0.72))
        cab_h = int(vh * (0.48 if car.kind in ("truck", "van") else 0.40))
        cab_y = iy - vh
        pygame.draw.rect(scr, dark_c, (ix - cab_w // 2, cab_y, cab_w, cab_h), border_radius=max(2, int(6 * sc)))

        # Rear/front windshield
        win_c = _lerp_col((125, 185, 230) if not spec.night_mode else (55, 95, 140), spec.fog_col, f)
        if cab_w > 12 and cab_h > 6:
            pygame.draw.rect(
                scr,
                win_c,
                (ix - cab_w // 2 + max(2, int(4 * sc)), cab_y + max(2, int(4 * sc)), cab_w - max(4, int(8 * sc)), max(2, int(cab_h * 0.58))),
                border_radius=max(1, int(3 * sc)),
            )

        # Police markings & flashing lightbar
        if car.kind == "police":
            stripe_w = int(vw * 0.44)
            pygame.draw.rect(scr, _lerp_col((245, 245, 250), spec.fog_col, f), (ix - stripe_w // 2, body_y + 1, stripe_w, int(vh * 0.54)))
            lb_w = max(6, int(vw * 0.48))
            lb_h = max(3, int(8 * sc))
            lb_y = cab_y - lb_h + 2
            left_on = math.sin(car.flash_phase) > 0
            c_l = (255, 35, 55) if left_on else (110, 20, 30)
            c_r = (40, 145, 255) if not left_on else (20, 45, 110)
            pygame.draw.rect(scr, c_l, (ix - lb_w // 2, lb_y, lb_w // 2, lb_h))
            pygame.draw.rect(scr, c_r, (ix, lb_y, lb_w // 2, lb_h))

        # Headlights (oncoming) vs Taillights (same direction)
        lamp_w = max(3, int(vw * 0.17))
        lamp_h = max(2, int(vh * 0.16))
        lamp_y = body_y + int(vh * 0.20)
        lamp_c = (255, 245, 185) if car.oncoming else (255, 35, 35)
        pygame.draw.rect(scr, lamp_c, (ix - vw // 2 + max(2, int(5 * sc)), lamp_y, lamp_w, lamp_h), border_radius=2)
        pygame.draw.rect(scr, lamp_c, (ix + vw // 2 - lamp_w - max(2, int(5 * sc)), lamp_y, lamp_w, lamp_h), border_radius=2)

    def _draw_rival_bike(self, rival: Rival, x: float, y: float, sc: float, f: float, spec: TrackSpec) -> None:
        if rival.wipeout_timer > 0.0:
            lean = math.sin(rival.wipeout_timer * 15.0) * 1.25
        else:
            lean = rival.lean
        body_c = _lerp_col(rival.body_color, spec.fog_col, f)
        accent_c = _lerp_col(rival.accent_color, spec.fog_col, f)
        rival_style = ("sport", "superbike", "streetfighter")[sum(ord(ch) for ch in rival.name) % 3]
        draw_motorcycle(
            self.scr,
            int(x),
            int(y),
            sc * 0.98,
            lean,
            rival.wheel_angle,
            0.75,
            body_col=body_c,
            accent_col=accent_c,
            is_player=False,
            braking=False,
            nitro=False,
            wheelie=0.0,
            attack_side=rival.attack_side if rival.attack_timer > 0.0 else 0,
            attack_type=rival.weapon if rival.attack_timer > 0.0 else "",
            telegraph=rival.telegraph_timer > 0.0,
            wipeout=rival.wipeout_timer > 0.0,
            style=rival_style,
            supersample=(sc >= 0.48),
        )
        # Nameplate + mini HP bar when reasonably close
        if sc > 0.28 and rival.wipeout_timer <= 0.0:
            ix, iy = int(x), int(y) - int(134 * sc)
            txt = self.f_xs.render(rival.name, True, (255, 255, 255))
            self.scr.blit(txt, (ix - txt.get_width() // 2, iy - 16))
            bw = max(24, int(48 * sc))
            pygame.draw.rect(self.scr, (25, 25, 30), (ix - bw // 2, iy, bw, 5))
            hp_w = int(bw * max(0.0, rival.health) / 100.0)
            hcol = (70, 235, 95) if rival.health > 50 else (245, 185, 45) if rival.health > 25 else (245, 55, 55)
            pygame.draw.rect(self.scr, hcol, (ix - bw // 2, iy, hp_w, 5))

    def _draw_player_bike(self, player: Player, shake_amount: float) -> None:
        sr = player.speed / max(1.0, player.bike.top_speed)
        bob_y = int(math.sin(player.bob) * 3.5 * min(1.0, sr))
        sx_off = int(random.uniform(-6, 6) * shake_amount) if shake_amount > 0.01 else 0
        sy_off = int(random.uniform(-4, 4) * shake_amount) if shake_amount > 0.01 else 0
        px = self.w // 2 + int(player.lean * 42) + sx_off
        py = self.h - 42 + bob_y + sy_off

        # Blink softly during post-wipeout invulnerability
        if player.invuln_timer > 0.0 and player.wipeout_timer <= 0.0 and int(player.invuln_timer * 14) % 2 == 0:
            return

        draw_motorcycle(
            self.scr,
            px,
            py,
            1.42,
            player.lean,
            player.wheel_angle,
            sr,
            body_col=player.bike.body_color,
            accent_col=player.bike.accent_color,
            is_player=True,
            braking=player.braking,
            nitro=player.nitro_active,
            wheelie=player.wheelie,
            attack_side=player.attack_side if player.attack_timer > 0.0 else 0,
            attack_type=player.attack_type if player.attack_timer > 0.0 else "",
            telegraph=False,
            wipeout=player.wipeout_timer > 0.0,
            style=player.bike.style,
            supersample=True,
        )

    def _draw_particles(self, particles: ParticleSystem) -> None:
        scr = self.scr
        for p in particles.particles:
            a = max(0.0, min(1.0, p.life / max(0.01, p.max_life)))
            col = (int(p.color[0] * a), int(p.color[1] * a), int(p.color[2] * a))
            r = max(1, int(p.radius * (0.4 + 0.6 * a)))
            pygame.draw.circle(scr, col, (int(p.x), int(p.y)), r)

        for pop in particles.popups:
            txt = self.f_md.render(pop.text, True, pop.color)
            sh = self.f_md.render(pop.text, True, (10, 10, 15))
            px = int(pop.x - txt.get_width() * 0.5)
            py = int(pop.y)
            scr.blit(sh, (px + 2, py + 2))
            scr.blit(txt, (px, py))

    def render_hud(
        self,
        track: Track,
        player: Player,
        rivals: list[Rival],
        traffic: list[TrafficVehicle],
        muted: bool,
    ) -> None:
        scr = self.scr
        scr.blit(self._hud_top, (0, 0))

        # 1. Dual Rear-View Mirrors (top-left & top-right)
        self._render_mirrors(player, rivals, traffic)

        # 2. Position & Progress (center-top)
        rank, total = compute_race_standings(player, rivals)
        suffix = {1: "ST", 2: "ND", 3: "RD"}.get(rank if rank < 20 else rank % 10, "TH")
        pos_str = f"{rank}{suffix} / {total}"
        pos_col = (255, 220, 60) if rank == 1 else (235, 240, 250)
        pos_surf = self.f_lg.render(pos_str, True, pos_col)
        scr.blit(pos_surf, (self.w // 2 - pos_surf.get_width() // 2, 6))

        # Track progress bar with rival dots
        bar_w, bar_h = 260, 10
        bx, by = self.w // 2 - bar_w // 2, 46
        pygame.draw.rect(scr, (32, 38, 56), (bx, by, bar_w, bar_h), border_radius=5)
        prog = max(0.0, min(1.0, player.z / max(1.0, track.finish_z)))
        pygame.draw.rect(scr, (60, 200, 255), (bx, by, int(bar_w * prog), bar_h), border_radius=5)
        for r in rivals:
            rp = max(0.0, min(1.0, r.z / max(1.0, track.finish_z)))
            pygame.draw.circle(scr, r.body_color, (bx + int(bar_w * rp), by + bar_h // 2), 3)
        pygame.draw.circle(scr, (255, 255, 255), (bx + int(bar_w * prog), by + bar_h // 2), 5)

        # Score & Combo (under center bar or top-center-right)
        sc_txt = self.f_sm.render(f"SCORE {int(player.score):,}", True, (255, 235, 130))
        scr.blit(sc_txt, (self.w // 2 + 150, 12))
        if player.combo > 1:
            cmb_txt = self.f_sm.render(f"x{player.combo} COMBO!", True, (90, 255, 175))
            scr.blit(cmb_txt, (self.w // 2 + 150, 34))

        # Weapon badge (center-left)
        wstat = WEAPON_STATS.get(player.weapon, WEAPON_STATS["fist"])
        wp_txt = self.f_sm.render(f"WPN: {wstat['label']}", True, wstat["color"])
        scr.blit(wp_txt, (self.w // 2 - 260, 12))
        ko_txt = self.f_xs.render(f"KO: {player.knockdowns}  NM: {player.near_misses}", True, (185, 200, 220))
        scr.blit(ko_txt, (self.w // 2 - 260, 36))

        # 3. Bottom-Left: Health, Armor, Nitro
        panel_l = pygame.Surface((224, 96), pygame.SRCALPHA)
        panel_l.fill((10, 14, 28, 190))
        scr.blit(panel_l, (14, self.h - 110))
        self._draw_bar(16 + 10, self.h - 100, 140, 13, player.health / 100.0, (70, 230, 95), "RIDER")
        self._draw_bar(16 + 10, self.h - 74, 140, 13, player.bike_hp / 100.0, (245, 185, 45), "BIKE")
        self._draw_bar(16 + 10, self.h - 48, 140, 13, player.nitro / 100.0, (55, 205, 255), "NITRO")

        # 4. Bottom-Right: Speedometer, Gear & RPM
        panel_r = pygame.Surface((224, 96), pygame.SRCALPHA)
        panel_r.fill((10, 14, 28, 190))
        scr.blit(panel_r, (self.w - 238, self.h - 110))
        kmh = speed_to_kmh(player.speed)
        spd_col = (80, 240, 255) if player.nitro_active else (255, 225, 65)
        kmh_surf = self.f_lg.render(f"{kmh:3d}", True, spd_col)
        scr.blit(kmh_surf, (self.w - 224, self.h - 102))
        scr.blit(self.f_sm.render("KM/H", True, (180, 195, 215)), (self.w - 152, self.h - 90))

        # Gear badge
        gear_box = pygame.Rect(self.w - 72, self.h - 100, 44, 38)
        pygame.draw.rect(scr, (32, 42, 68), gear_box, border_radius=6)
        pygame.draw.rect(scr, (110, 150, 220), gear_box, 2, border_radius=6)
        g_surf = self.f_md.render(f"G{player.gear}", True, (255, 255, 255))
        scr.blit(g_surf, (gear_box.centerx - g_surf.get_width() // 2, gear_box.centery - g_surf.get_height() // 2))

        # Segmented RPM bar
        rpm_x, rpm_y = self.w - 224, self.h - 46
        n_segs = 14
        lit = int(player.rpm * n_segs)
        for s in range(n_segs):
            scol = (60, 225, 95) if s < 8 else (250, 185, 40) if s < 12 else (255, 55, 55)
            if s >= lit:
                scol = (35, 40, 55)
            pygame.draw.rect(scr, scol, (rpm_x + s * 14, rpm_y, 11, 18), border_radius=2)

        # 5. Upcoming sharp curve warning
        ahead_seg = track.get_segment(player.z + 2400.0)
        if abs(ahead_seg.curve) >= 2.6:
            arrow = ">>> SHARP RIGHT >>>" if ahead_seg.curve > 0 else "<<< SHARP LEFT <<<"
            if int(pygame.time.get_ticks() / 220) % 2 == 0:
                wsurf = self.f_md.render(arrow, True, (255, 220, 45))
                scr.blit(wsurf, (self.w // 2 - wsurf.get_width() // 2, 74))

        # Police siren alert
        cop_near = any(c.kind == "police" and c.siren_active and abs(c.z - player.z) < 4000.0 for c in traffic)
        if cop_near:
            c_col = (255, 55, 75) if (pygame.time.get_ticks() // 180) % 2 == 0 else (65, 165, 255)
            csurf = self.f_sm.render("POLICE PURSUIT! DON'T WIPE OUT!", True, c_col)
            scr.blit(csurf, (self.w // 2 - csurf.get_width() // 2, 102))

        # Controls hint bar with subtle backdrop
        hint_bar = pygame.Surface((self.w, 22), pygame.SRCALPHA)
        hint_bar.fill((8, 12, 24, 175))
        scr.blit(hint_bar, (0, self.h - 22))
        mute_lbl = "AUDIO: OFF [M]" if muted else "AUDIO: ON [M]"
        hint = self.f_xs.render(
            f"ARROWS/WASD Drive   SPACE Nitro   Z/Q Left Hit   X/E Right Hit   C/F Kick   P Pause   {mute_lbl}",
            True,
            (195, 205, 225),
        )
        scr.blit(hint, (self.w // 2 - hint.get_width() // 2, self.h - 18))

    def _draw_bar(self, x: int, y: int, w: int, h: int, pct: float, col: Color, label: str) -> None:
        pct = max(0.0, min(1.0, pct))
        pygame.draw.rect(self.scr, (28, 34, 48), (x, y, w, h), border_radius=4)
        if pct > 0.0:
            pygame.draw.rect(self.scr, col, (x, y, max(3, int(w * pct)), h), border_radius=4)
        pygame.draw.rect(self.scr, (110, 125, 155), (x, y, w, h), 1, border_radius=4)
        lbl = self.f_xs.render(label, True, (220, 225, 235))
        self.scr.blit(lbl, (x + w + 8, y - 1))

    def _render_mirrors(self, player: Player, rivals: list[Rival], traffic: list[TrafficVehicle]) -> None:
        mw, mh = self._mirror_w, self._mirror_h
        for idx, (surf, mx) in enumerate(((self._mirror_l, 12), (self._mirror_r, self.w - mw - 12))):
            surf.fill((22, 32, 54))
            pygame.draw.rect(surf, (46, 52, 64), (0, mh // 2, mw, mh // 2))
            pygame.draw.polygon(surf, (70, 74, 84), [(mw * 0.35, mh // 2), (mw * 0.65, mh // 2), (mw * 0.9, mh), (mw * 0.1, mh)])

            # Draw entities behind player (-3200 <= dz < -60)
            behind: list[tuple[float, float, Color, bool]] = []
            for r in rivals:
                dz = r.z - player.z
                if -3400.0 <= dz < -80.0:
                    behind.append((dz, r.x - player.x, r.body_color, False))
            for c in traffic:
                dz = c.z - player.z
                if -3400.0 <= dz < -80.0:
                    behind.append((dz, c.x - player.x, c.color, c.kind == "police"))
            behind.sort(key=lambda b: b[0])

            for dz, dx_rel, col, is_cop in behind:
                t = 1.0 - abs(dz) / 3400.0
                by = int(mh * (0.52 + 0.42 * t))
                bx = int(mw * 0.5 + dx_rel * (mw * 0.38))
                rad = max(2, int(3 + 6 * t))
                pygame.draw.circle(surf, col, (bx, by), rad)
                if is_cop:
                    flash = (255, 40, 60) if (pygame.time.get_ticks() // 150) % 2 == 0 else (40, 150, 255)
                    pygame.draw.circle(surf, flash, (bx, by - rad), max(2, rad // 2))

            self.scr.blit(surf, (mx, 2))
            pygame.draw.rect(self.scr, (180, 195, 220), (mx, 2, mw, mh), 2, border_radius=4)
            lbl = self.f_xs.render("REAR L" if idx == 0 else "REAR R", True, (190, 210, 235))
            self.scr.blit(lbl, (mx + 6, 4))

    def render_title_overlay(self, save_data: dict[str, Any]) -> None:
        self._dim_overlay.fill((6, 10, 24, 125))
        self.scr.blit(self._dim_overlay, (0, 0))

        # Neon title banner
        title_s = self.f_xl.render("ROAD RASH 3D", True, (255, 72, 65))
        title_sh = self.f_xl.render("ROAD RASH 3D", True, (15, 15, 25))
        cx = self.w // 2
        self.scr.blit(title_sh, (cx - title_s.get_width() // 2 + 4, 134))
        self.scr.blit(title_s, (cx - title_s.get_width() // 2, 130))

        sub = self.f_md.render("HIGH-SPEED HIGHWAY BRAWLER  •  4 SCENIC TRACKS  •  3 SUPERBIKES", True, (230, 235, 250))
        self.scr.blit(sub, (cx - sub.get_width() // 2, 198))

        # Best track records summary
        tracks_rec = save_data.get("tracks", {})
        best_score = max([int(v.get("best_score", 0)) for v in tracks_rec.values()] or [0])
        if best_score > 0:
            rec_s = self.f_sm.render(f"ALL-TIME HIGH SCORE: {best_score:,}", True, (95, 255, 175))
            self.scr.blit(rec_s, (cx - rec_s.get_width() // 2, 238))

        # Feature card
        card = pygame.Surface((640, 158), pygame.SRCALPHA)
        card.fill((12, 18, 38, 200))
        pygame.draw.rect(card, (90, 145, 230), card.get_rect(), 2, border_radius=12)
        self.scr.blit(card, (cx - 320, 278))

        lines = [
            ("STEER & SPEED:", "Arrow Keys or W A S D", (255, 220, 80)),
            ("NITRO BOOST:", "SPACE or Left Shift  (refills on near misses & KOs)", (85, 225, 255)),
            ("COMBAT:", "Z / Q Left Hit   •   X / E Right Hit   •   C / F Kick", (255, 120, 100)),
            ("LOOT WEAPONS:", "Knock out rivals carrying CLUBS & CHAINS to steal them!", (120, 255, 165)),
        ]
        for idx, (k, v, col) in enumerate(lines):
            y = 296 + idx * 33
            ks = self.f_sm.render(k, True, col)
            vs = self.f_sm.render(v, True, (225, 230, 240))
            self.scr.blit(ks, (cx - 295, y))
            self.scr.blit(vs, (cx - 125, y))

        if (pygame.time.get_ticks() // 420) % 2 == 0:
            cta = self.f_lg.render("PRESS ENTER OR SPACE TO SELECT TRACK & BIKE", True, (255, 225, 65))
            self.scr.blit(cta, (cx - cta.get_width() // 2, 474))

        ft = self.f_sm.render("M: Toggle Audio   •   ESC: Quit", True, (175, 185, 205))
        self.scr.blit(ft, (cx - ft.get_width() // 2, 534))

    def render_select_screen(
        self, track_idx: int, bike_idx: int, focus_row: int, save_data: dict[str, Any]
    ) -> None:
        self._dim_overlay.fill((8, 12, 26, 215))
        self.scr.blit(self._dim_overlay, (0, 0))
        cx = self.w // 2

        hdr = self.f_lg.render("RACE SETUP", True, (255, 225, 65))
        self.scr.blit(hdr, (cx - hdr.get_width() // 2, 26))

        # Section 1: Track selection
        t_lbl = self.f_md.render(
            "1. SELECT TRACK  (LEFT / RIGHT)" + ("  [ACTIVE]" if focus_row == 0 else ""),
            True,
            (90, 225, 255) if focus_row == 0 else (160, 170, 190),
        )
        self.scr.blit(t_lbl, (54, 78))

        card_w, gap = 218, 16
        start_x = (self.w - (len(TRACKS) * card_w + (len(TRACKS) - 1) * gap)) // 2
        tracks_rec = save_data.get("tracks", {})

        for i, spec in enumerate(TRACKS):
            x = start_x + i * (card_w + gap)
            y = 112
            sel = (i == track_idx)
            rect = pygame.Rect(x, y, card_w, 168)
            bg = (28, 42, 76) if sel else (18, 24, 42)
            border = (255, 220, 65) if (sel and focus_row == 0) else (95, 195, 255) if sel else (55, 65, 92)
            pygame.draw.rect(self.scr, bg, rect, border_radius=10)
            pygame.draw.rect(self.scr, border, rect, 3 if sel else 1, border_radius=10)

            # Mini sky/road swatch
            pygame.draw.rect(self.scr, spec.sky_bot, (x + 10, y + 10, card_w - 20, 24), border_radius=4)
            pygame.draw.rect(self.scr, spec.grass_a, (x + 10, y + 24, card_w - 20, 14), border_radius=2)
            pygame.draw.rect(self.scr, spec.road_a, (x + 56, y + 24, card_w - 112, 14))

            self.scr.blit(self.f_md.render(spec.name, True, (255, 255, 255)), (x + 12, y + 48))
            d_col = {"Easy": (90, 235, 115), "Medium": (255, 200, 60), "Hard": (255, 120, 50), "Extreme": (255, 65, 125)}[spec.difficulty]
            self.scr.blit(self.f_xs.render(f"{spec.difficulty.upper()}  •  {spec.length_km:.1f} KM  •  {spec.n_rivals} RIVALS", True, d_col), (x + 12, y + 78))

            # Wrap subtitle cleanly in 2 short lines
            words = spec.subtitle.split()
            l1 = " ".join(words[:4])
            l2 = " ".join(words[4:])
            self.scr.blit(self.f_xs.render(l1, True, (190, 200, 220)), (x + 12, y + 102))
            self.scr.blit(self.f_xs.render(l2, True, (190, 200, 220)), (x + 12, y + 120))

            rec = tracks_rec.get(spec.id, {})
            if "best_score" in rec:
                self.scr.blit(self.f_xs.render(f"BEST: {rec['best_score']:,}", True, (110, 255, 175)), (x + 12, y + 144))

        # Section 2: Bike selection
        b_lbl = self.f_md.render(
            "2. SELECT SUPERBIKE  (UP / DOWN to switch row)" + ("  [ACTIVE]" if focus_row == 1 else ""),
            True,
            (90, 225, 255) if focus_row == 1 else (160, 170, 190),
        )
        self.scr.blit(b_lbl, (54, 302))

        b_w, b_gap = 290, 22
        b_start = (self.w - (len(BIKES) * b_w + (len(BIKES) - 1) * b_gap)) // 2
        for i, bike in enumerate(BIKES):
            x = b_start + i * (b_w + b_gap)
            y = 336
            sel = (i == bike_idx)
            rect = pygame.Rect(x, y, b_w, 205)
            bg = (28, 42, 76) if sel else (18, 24, 42)
            border = (255, 220, 65) if (sel and focus_row == 1) else (95, 195, 255) if sel else (55, 65, 92)
            pygame.draw.rect(self.scr, bg, rect, border_radius=10)
            pygame.draw.rect(self.scr, border, rect, 3 if sel else 1, border_radius=10)

            # Live preview icon of the bike
            draw_motorcycle(
                self.scr,
                x + 56,
                y + 128,
                0.88,
                0.22 if sel else 0.0,
                pygame.time.get_ticks() * 0.01 if sel else 0.0,
                0.8 if sel else 0.0,
                body_col=bike.body_color,
                accent_col=bike.accent_color,
                is_player=True,
                braking=False,
                nitro=False,
                wheelie=0.0,
                attack_side=0,
                attack_type="",
                telegraph=False,
                wipeout=False,
                style=bike.style,
                supersample=True,
            )

            self.scr.blit(self.f_md.render(bike.name, True, (255, 255, 255)), (x + 108, y + 14))
            self._draw_bar(x + 112, y + 54, 108, 10, (bike.top_speed - 2500) / 1100.0, (255, 95, 75), "SPD")
            self._draw_bar(x + 112, y + 76, 108, 10, (bike.accel - 800) / 650.0, (255, 200, 60), "ACC")
            self._draw_bar(x + 112, y + 98, 108, 10, (bike.handling - 0.7) / 0.65, (85, 225, 255), "HND")
            self._draw_bar(x + 112, y + 120, 108, 10, (bike.armor - 0.7) / 0.7, (95, 235, 115), "ARM")

            t_words = bike.tagline.split()
            self.scr.blit(self.f_xs.render(" ".join(t_words[:5]), True, (195, 205, 220)), (x + 14, y + 158))
            self.scr.blit(self.f_xs.render(" ".join(t_words[5:]), True, (195, 205, 220)), (x + 14, y + 176))

        cta = self.f_lg.render("PRESS ENTER OR SPACE TO START RACE", True, (255, 225, 65))
        self.scr.blit(cta, (cx - cta.get_width() // 2, 566))
        bk = self.f_xs.render("ESC: Back to Title", True, (170, 180, 200))
        self.scr.blit(bk, (cx - bk.get_width() // 2, 610))

    def render_countdown(self, timer: float, track_name: str) -> None:
        cx, cy = self.w // 2, self.h // 2 - 40
        banner = self.f_md.render(track_name.upper(), True, (235, 240, 255))
        self.scr.blit(banner, (cx - banner.get_width() // 2, cy - 86))

        if timer > 2.0:
            txt, col = "3", (255, 70, 70)
        elif timer > 1.0:
            txt, col = "2", (255, 185, 50)
        elif timer > 0.0:
            txt, col = "1", (255, 235, 60)
        else:
            txt, col = "GO!", (80, 255, 120)

        surf = self.f_xl.render(txt, True, col)
        sh = self.f_xl.render(txt, True, (10, 10, 18))
        self.scr.blit(sh, (cx - surf.get_width() // 2 + 3, cy + 3))
        self.scr.blit(surf, (cx - surf.get_width() // 2, cy))

    def render_pause_overlay(self) -> None:
        self._dim_overlay.fill((6, 10, 24, 155))
        self.scr.blit(self._dim_overlay, (0, 0))
        cx, cy = self.w // 2, self.h // 2
        for txt, y, col, fn in [
            ("PAUSED", cy - 75, (255, 225, 65), self.f_xl),
            ("Press P or ESC to Resume", cy - 10, (235, 240, 250), self.f_md),
            ("Press R to Restart  •  Q for Race Setup", cy + 30, (175, 195, 225), self.f_md),
        ]:
            s = fn.render(txt, True, col)
            self.scr.blit(s, (cx - s.get_width() // 2, y))

    def render_end_overlay(self, player: Player, rivals: list[Rival], track: Track) -> None:
        self._dim_overlay.fill((60, 10, 14, 145) if player.wrecked else (8, 22, 42, 155))
        self.scr.blit(self._dim_overlay, (0, 0))
        cx, cy = self.w // 2, self.h // 2
        rank, total = compute_race_standings(player, rivals)

        if player.busted:
            title, tcol = "BUSTED BY POLICE!", (255, 75, 95)
        elif player.wrecked:
            title, tcol = "BIKE WRECKED!", (255, 95, 70)
        elif rank <= 3:
            title, tcol = f"PODIUM FINISH — #{rank}!", (95, 255, 155)
        else:
            title, tcol = f"FINISHED #{rank} / {total}", (255, 220, 70)

        t_surf = self.f_xl.render(title, True, tcol)
        self.scr.blit(t_surf, (cx - t_surf.get_width() // 2, cy - 155))

        box = pygame.Surface((480, 188), pygame.SRCALPHA)
        box.fill((12, 16, 32, 215))
        pygame.draw.rect(box, tcol, box.get_rect(), 2, border_radius=12)
        self.scr.blit(box, (cx - 240, cy - 82))

        stats = [
            ("Track", track.spec.name),
            ("Final Score", f"{int(player.score):,}"),
            ("Race Time", f"{player.finish_time:.2f} s"),
            ("Top Speed", f"{player.top_kmh} km/h"),
            ("Knockdowns / Near Misses", f"{player.knockdowns} / {player.near_misses}"),
        ]
        for idx, (k, v) in enumerate(stats):
            y = cy - 64 + idx * 32
            self.scr.blit(self.f_sm.render(k, True, (175, 190, 215)), (cx - 210, y))
            vs = self.f_md.render(v, True, (255, 255, 255))
            self.scr.blit(vs, (cx + 210 - vs.get_width(), y - 2))

        cta = self.f_md.render("ENTER / SPACE: Race Again   •   ESC: Track & Bike Setup", True, (255, 225, 65))
        self.scr.blit(cta, (cx - cta.get_width() // 2, cy + 132))

