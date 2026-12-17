"""Realistic rear-view motorcycle and MotoGP rider procedural renderer."""
from __future__ import annotations

import math
import random

import pygame

from .config import Color

# Reusable SRCALPHA surface cache for 2x supersampling: (w2, h2) -> Surface
_SS_CACHE: dict[tuple[int, int], pygame.Surface] = {}


def _get_ss_surface(w2: int, h2: int) -> pygame.Surface:
    key = (w2, h2)
    surf = _SS_CACHE.get(key)
    if surf is None:
        if len(_SS_CACHE) > 24:
            _SS_CACHE.clear()
        surf = pygame.Surface(key, pygame.SRCALPHA)
        _SS_CACHE[key] = surf
    else:
        surf.fill((0, 0, 0, 0))
    return surf


def _shade(col: Color, factor: float) -> Color:
    return (
        max(0, min(255, int(col[0] * factor))),
        max(0, min(255, int(col[1] * factor))),
        max(0, min(255, int(col[2] * factor))),
    )


def _mix(c1: Color, c2: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def draw_motorcycle(
    surf: pygame.Surface,
    cx: int,
    by: int,
    scale: float,
    lean: float,
    wheel_angle: float,
    speed_ratio: float,
    body_col: Color = (28, 112, 235),
    accent_col: Color = (120, 215, 255),
    is_player: bool = True,
    braking: bool = False,
    nitro: bool = False,
    wheelie: float = 0.0,
    attack_side: int = 0,
    attack_type: str = "",
    telegraph: bool = False,
    wipeout: bool = False,
    style: str = "sport",
    supersample: bool = False,
) -> None:
    """Draw a realistic, banking rear-view superbike and tucked rider."""
    if scale < 0.05:
        return

    # Draw feathered asphalt ground shadow directly in screen space (does not tilt off ground)
    _draw_ground_shadow(surf, cx, by, scale, lean, wheelie)

    use_ss = supersample and scale >= 0.42
    if use_ss:
        s = scale * 2.0
        pad_x = max(16, int(84 * scale))
        pad_top = max(24, int(146 * scale))
        pad_bot = max(8, int(36 * scale))
        w1 = pad_x * 2
        h1 = pad_top + pad_bot
        canvas = _get_ss_surface(w1 * 2, h1 * 2)
        ox, oy = float(pad_x * 2), float(pad_top * 2)
        _draw_bike_layers(
            canvas,
            ox,
            oy,
            s,
            lean,
            wheel_angle,
            speed_ratio,
            body_col,
            accent_col,
            is_player,
            braking,
            nitro,
            wheelie,
            attack_side,
            attack_type,
            telegraph,
            wipeout,
            style,
        )
        down = pygame.transform.smoothscale(canvas, (w1, h1))
        surf.blit(down, (cx - pad_x, by - pad_top))
    else:
        _draw_bike_layers(
            surf,
            float(cx),
            float(by),
            scale,
            lean,
            wheel_angle,
            speed_ratio,
            body_col,
            accent_col,
            is_player,
            braking,
            nitro,
            wheelie,
            attack_side,
            attack_type,
            telegraph,
            wipeout,
            style,
        )


def _draw_ground_shadow(
    surf: pygame.Surface, cx: int, by: int, s: float, lean: float, wheelie: float
) -> None:
    if s < 0.14:
        sw = max(5, int(34 * s))
        sh = max(2, int(9 * s))
        pygame.draw.ellipse(surf, (16, 18, 22), (cx - sw // 2, by - sh // 2, sw, sh))
        return

    sw = max(14, int((66 + abs(lean) * 16) * s * (1.0 - wheelie * 0.14)))
    sh = max(6, int(19 * s))
    sh_x = cx + int(lean * 18 * s)
    sh_s = pygame.Surface((sw + 8, sh + 8), pygame.SRCALPHA)
    pygame.draw.ellipse(sh_s, (0, 0, 0, 58), (0, 0, sw + 8, sh + 8))
    pygame.draw.ellipse(sh_s, (0, 0, 0, 105), (4, 3, sw, sh))
    surf.blit(sh_s, (sh_x - (sw + 8) // 2, by - sh // 2 - 2))


def _draw_bike_layers(
    surf: pygame.Surface,
    ox: float,
    oy: float,
    s: float,
    lean: float,
    wheel_angle: float,
    speed_ratio: float,
    body_col: Color,
    accent_col: Color,
    is_player: bool,
    braking: bool,
    nitro: bool,
    wheelie: float,
    attack_side: int,
    attack_type: str,
    telegraph: bool,
    wipeout: bool,
    style: str,
) -> None:
    # Rotational banking around rear tire contact patch (0, 0)
    tilt = max(-1.35, min(1.35, lean * (0.62 if wipeout else 0.44)))
    cos_t = math.cos(tilt)
    sin_t = math.sin(tilt)

    def pt(lx: float, ly: float) -> tuple[int, int]:
        rx = (lx * cos_t - ly * sin_t) * s
        ry = (lx * sin_t + ly * cos_t) * s
        return int(round(ox + rx)), int(round(oy + ry))

    def pts(poly: list[tuple[float, float]]) -> list[tuple[int, int]]:
        return [pt(x, y) for x, y in poly]

    def thick(px: float) -> int:
        return max(1, int(round(px * s)))

    # Lighting factor from lean so one flank reads shadowed and the other catches sky highlight
    left_light = 0.88 - lean * 0.14
    right_light = 0.88 + lean * 0.14
    wy_lift = wheelie * 10.0

    # ── 1. Front fairing / double-bubble windscreen / clip-on bars / mirrors ──
    if style == "streetfighter":
        bar_w, bar_y = 30.0, -84.0 - wy_lift
        # Compact flyscreen
        ws_pts = pts([(-10, -84 - wy_lift), (10, -84 - wy_lift), (7, -96 - wy_lift), (-7, -96 - wy_lift)])
        _draw_tinted_poly(surf, ws_pts, (55, 85, 120, 170), (140, 190, 235), thick(1.5))
    else:
        bar_w, bar_y = 26.5, -81.0 - wy_lift
        # Upper front cowl ears
        cowl_col = _shade(body_col, 0.78)
        pygame.draw.polygon(
            surf,
            cowl_col,
            pts([(-21, -76 - wy_lift), (21, -76 - wy_lift), (16, -93 - wy_lift), (-16, -93 - wy_lift)]),
        )
        # Tinted double-bubble windscreen
        ws_pts = pts([(-13, -86 - wy_lift), (13, -86 - wy_lift), (9, -104 - wy_lift), (-9, -104 - wy_lift)])
        _draw_tinted_poly(surf, ws_pts, (35, 55, 85, 175), (150, 200, 245), thick(1.5))
        # Subtle cockpit dash glow
        pygame.draw.line(surf, (70, 215, 255), pt(-5, -87 - wy_lift), pt(5, -87 - wy_lift), thick(2.0))

    # Handlebars, grips, levers & mirrors
    pygame.draw.line(surf, (135, 142, 156), pt(-bar_w, bar_y), pt(bar_w, bar_y), thick(3.2))
    for side in (-1, 1):
        pygame.draw.line(surf, (24, 24, 28), pt(side * (bar_w - 6), bar_y), pt(side * bar_w, bar_y), thick(4.5))
        # Brake/clutch lever
        pygame.draw.line(
            surf,
            (185, 192, 205),
            pt(side * (bar_w - 3), bar_y + 2),
            pt(side * (bar_w + 2), bar_y + 4.5),
            thick(1.6),
        )
        # Stalk mirrors
        m_base = pt(side * 16, -88 - wy_lift)
        m_tip = pt(side * (bar_w + 4), -95 - wy_lift)
        pygame.draw.line(surf, (45, 48, 56), m_base, m_tip, thick(2.0))
        m_poly = pts(
            [
                (side * (bar_w + 1), -98 - wy_lift),
                (side * (bar_w + 10), -97 - wy_lift),
                (side * (bar_w + 9), -92 - wy_lift),
                (side * (bar_w + 1), -93 - wy_lift),
            ]
        )
        pygame.draw.polygon(surf, (35, 38, 45), m_poly)
        pygame.draw.line(
            surf,
            (165, 205, 235),
            pt(side * (bar_w + 2), -95 - wy_lift),
            pt(side * (bar_w + 8), -94.5 - wy_lift),
            thick(1.6),
        )

    # ── 2. Side fairings / trellis frame / engine block / fuel tank ──
    if style == "streetfighter":
        # Exposed metallic engine block + cooling fins + steel trellis frame
        pygame.draw.polygon(
            surf,
            (58, 62, 72),
            pts([(-15, -36 - wy_lift), (15, -36 - wy_lift), (17, -64 - wy_lift), (-17, -64 - wy_lift)]),
        )
        for fy in (-42, -48, -54):
            pygame.draw.line(surf, (95, 100, 112), pt(-14, fy - wy_lift), pt(14, fy - wy_lift), thick(1.6))
        # Trellis frame struts
        for side in (-1, 1):
            pygame.draw.line(surf, accent_col, pt(side * 12, -40 - wy_lift), pt(side * 17, -66 - wy_lift), thick(2.4))
            pygame.draw.line(surf, accent_col, pt(side * 17, -66 - wy_lift), pt(side * 10, -76 - wy_lift), thick(2.2))
    else:
        # Sculpted 3D side fairings
        fair_w = 24.5 if style == "superbike" else 22.5
        # Left flank
        pygame.draw.polygon(
            surf,
            _shade(body_col, left_light),
            pts([(-11, -36 - wy_lift), (-fair_w, -54 - wy_lift), (-19, -76 - wy_lift), (-6, -72 - wy_lift)]),
        )
        # Right flank
        pygame.draw.polygon(
            surf,
            _shade(body_col, right_light),
            pts([(11, -36 - wy_lift), (fair_w, -54 - wy_lift), (19, -76 - wy_lift), (6, -72 - wy_lift)]),
        )
        # Recessed dark intake vents & fairing accent stripes
        for side in (-1, 1):
            pygame.draw.polygon(
                surf,
                (18, 20, 26),
                pts(
                    [
                        (side * 15, -50 - wy_lift),
                        (side * (fair_w - 2), -55 - wy_lift),
                        (side * (fair_w - 4), -64 - wy_lift),
                        (side * 14, -60 - wy_lift),
                    ]
                ),
            )
            pygame.draw.line(
                surf,
                accent_col,
                pt(side * 13, -44 - wy_lift),
                pt(side * (fair_w - 2), -58 - wy_lift),
                thick(2.2),
            )

    # Belly pan
    pygame.draw.polygon(
        surf,
        (28, 30, 36),
        pts([(-13, -24 - wy_lift), (13, -24 - wy_lift), (15, -39 - wy_lift), (-15, -39 - wy_lift)]),
    )

    # Sculpted fuel tank crest
    pygame.draw.polygon(
        surf,
        _shade(body_col, 1.05),
        pts([(-14, -63 - wy_lift), (14, -63 - wy_lift), (11, -80 - wy_lift), (-11, -80 - wy_lift)]),
    )
    pygame.draw.polygon(
        surf,
        _mix(body_col, (255, 255, 255), 0.25),
        pts([(-5, -66 - wy_lift), (5, -66 - wy_lift), (4, -78 - wy_lift), (-4, -78 - wy_lift)]),
    )

    # ── 3. Realistic Rear Racing Slick Tire, Rim Peek, Swingarm & Mono-shock ──
    tire_w = 27.0 if style == "superbike" else 24.5
    tire_h = 46.0
    half_tw = tire_w * 0.5

    # Exposed inside rim & brake disc sliver when leaning!
    if abs(lean) > 0.14:
        in_side = -1 if lean > 0 else 1
        rim_off = in_side * (half_tw - 1.0 + min(5.0, abs(lean) * 5.0))
        # Brake rotor sliver
        pygame.draw.line(surf, (175, 182, 195), pt(rim_off, -34), pt(rim_off, -12), thick(2.5))
        # Alloy wheel rim arc
        pygame.draw.line(surf, _shade(accent_col, 0.85), pt(rim_off - in_side * 1.5, -37), pt(rim_off - in_side * 1.5, -9), thick(3.0))

    # Rear tire profile (rounded racing slick capsule)
    tire_poly = pts(
        [
            (-half_tw * 0.72, -1),
            (half_tw * 0.72, -1),
            (half_tw, -10),
            (half_tw, -36),
            (half_tw * 0.72, -tire_h),
            (-half_tw * 0.72, -tire_h),
            (-half_tw, -36),
            (-half_tw, -10),
        ]
    )
    pygame.draw.polygon(surf, (22, 23, 27), tire_poly)

    # Cylindrical tire sidewall & center rubber sheen
    sheen_poly = pts(
        [
            (-half_tw * 0.45, -2),
            (half_tw * 0.45, -2),
            (half_tw * 0.58, -12),
            (half_tw * 0.58, -34),
            (half_tw * 0.45, -tire_h + 2),
            (-half_tw * 0.45, -tire_h + 2),
            (-half_tw * 0.58, -34),
            (-half_tw * 0.58, -12),
        ]
    )
    pygame.draw.polygon(surf, (36, 38, 44), sheen_poly)
    pygame.draw.line(surf, (54, 56, 64), pt(0, -3), pt(0, -tire_h + 3), thick(4.5))

    # Animated V-shaped rain tread grooves scrolling with wheel_angle
    if s >= 0.35:
        scroll = (wheel_angle / (2.0 * math.pi)) % 1.0
        for ti in range(4):
            u = (ti * 0.25 + scroll) % 1.0
            ty = -4.0 - u * (tire_h - 10.0)
            # Perspective squash near top/bottom of tire
            edge_fade = math.sin(u * math.pi)
            if edge_fade > 0.22:
                gw = half_tw * 0.68 * (0.6 + 0.4 * edge_fade)
                pygame.draw.lines(
                    surf,
                    (15, 16, 19),
                    False,
                    pts([(-gw, ty - 2.5), (0, ty + 1.5), (gw, ty - 2.5)]),
                    thick(1.6),
                )

    # Carbon rear tire hugger + coil-over mono-shock
    pygame.draw.polygon(
        surf,
        (32, 34, 40),
        pts([(-half_tw - 1, -38), (half_tw + 1, -38), (half_tw * 0.8, -48), (-half_tw * 0.8, -48)]),
    )
    # Mono-shock spring coils
    pygame.draw.line(surf, (230, 55, 50), pt(0, -40 - wy_lift * 0.4), pt(0, -55 - wy_lift * 0.8), thick(4.2))
    for cy in (-43, -47, -51):
        pygame.draw.line(surf, (255, 215, 80), pt(-3, cy - wy_lift * 0.6), pt(3, cy - wy_lift * 0.6), thick(1.4))

    # Dual cast-aluminum swingarm struts
    for side in (-1, 1):
        pygame.draw.polygon(
            surf,
            (132, 138, 150),
            pts(
                [
                    (side * (half_tw + 0.5), -20),
                    (side * (half_tw + 3.5), -20),
                    (side * 14, -40 - wy_lift * 0.5),
                    (side * 10, -40 - wy_lift * 0.5),
                ]
            ),
        )
        # Rear axle nut
        pygame.draw.circle(surf, (195, 200, 210), pt(side * (half_tw + 2.0), -22), thick(2.2))

    # ── 4. Style-Specific Exhaust Pipes & Afterburner Flames ──
    flame_ports: list[tuple[float, float]] = []
    if style == "superbike":
        # Twin under-seat exhaust barrels
        for side in (-1, 1):
            px_ex = side * 7.2
            py_ex = -54.5 - wy_lift
            pygame.draw.circle(surf, (150, 156, 168), pt(px_ex, py_ex), thick(4.6))
            pygame.draw.circle(surf, (24, 24, 28), pt(px_ex, py_ex), thick(2.9))
            flame_ports.append((px_ex, py_ex))
    elif style == "streetfighter":
        # Stubby upswept GP cans
        for side in (-1, 1):
            pygame.draw.polygon(
                surf,
                (148, 154, 166),
                pts(
                    [
                        (side * 12, -37 - wy_lift),
                        (side * 15, -35 - wy_lift),
                        (side * 22, -47 - wy_lift),
                        (side * 17, -49 - wy_lift),
                    ]
                ),
            )
            pygame.draw.circle(surf, (26, 26, 30), pt(side * 19.5, -48 - wy_lift), thick(3.0))
            flame_ports.append((side * 19.5, -48 - wy_lift))
    else:
        # Side-slung brushed titanium mufflers
        for side in (-1, 1):
            pygame.draw.polygon(
                surf,
                (155, 162, 174),
                pts(
                    [
                        (side * 11.5, -34 - wy_lift * 0.7),
                        (side * 14.5, -36 - wy_lift * 0.7),
                        (side * 20.5, -24 - wy_lift * 0.4),
                        (side * 15.5, -22 - wy_lift * 0.4),
                    ]
                ),
            )
            pygame.draw.circle(surf, (38, 40, 46), pt(side * 18.0, -23.5 - wy_lift * 0.4), thick(3.4))
            pygame.draw.circle(surf, (18, 18, 22), pt(side * 18.0, -23.5 - wy_lift * 0.4), thick(2.0))
            flame_ports.append((side * 18.0, -23.5 - wy_lift * 0.4))

    # Translucent afterburner / high-RPM exhaust flame cones
    if (nitro or (is_player and speed_ratio > 0.76)) and not wipeout:
        flen = (21.0 if nitro else 10.0) + random.uniform(0.0, 5.0)
        outer_c = (45, 185, 255, 150) if nitro else (255, 105, 25, 150)
        inner_c = (210, 250, 255, 215) if nitro else (255, 225, 95, 215)
        for ex_x, ex_y in flame_ports:
            _draw_tinted_poly(
                surf,
                pts([(ex_x - 3.2, ex_y), (ex_x + 3.2, ex_y), (ex_x + random.uniform(-1.5, 1.5), ex_y + flen)]),
                outer_c,
                None,
                0,
            )
            _draw_tinted_poly(
                surf,
                pts([(ex_x - 1.6, ex_y), (ex_x + 1.6, ex_y), (ex_x, ex_y + flen * 0.58)]),
                inner_c,
                None,
                0,
            )

    # ── 5. Aerodynamic Tail Cowl, Tail-Tidy Plate & LED Brake Light Cluster ──
    # License plate bracket
    pygame.draw.polygon(
        surf,
        (225, 228, 232),
        pts([(-5, -39 - wy_lift), (5, -39 - wy_lift), (4.5, -47 - wy_lift), (-4.5, -47 - wy_lift)]),
    )
    pygame.draw.line(surf, (40, 48, 70), pt(-3, -43 - wy_lift), pt(3, -43 - wy_lift), thick(1.2))

    # Multi-faceted tail cowl
    tail_left_pts = pts([(-2, -49 - wy_lift), (-11, -50 - wy_lift), (-19.5, -60 - wy_lift), (-13, -70 - wy_lift), (-2, -68 - wy_lift)])
    tail_right_pts = pts([(2, -49 - wy_lift), (11, -50 - wy_lift), (19.5, -60 - wy_lift), (13, -70 - wy_lift), (2, -68 - wy_lift)])
    pygame.draw.polygon(surf, _shade(body_col, left_light), tail_left_pts)
    pygame.draw.polygon(surf, _shade(body_col, right_light), tail_right_pts)
    # Center tail spine & accent stripe
    pygame.draw.polygon(
        surf,
        accent_col,
        pts([(-3.5, -50 - wy_lift), (3.5, -50 - wy_lift), (5, -68 - wy_lift), (-5, -68 - wy_lift)]),
    )
    # Superbike aero tail winglets
    if style == "superbike":
        for side in (-1, 1):
            pygame.draw.polygon(
                surf,
                (28, 30, 36),
                pts([(side * 16, -61 - wy_lift), (side * 24, -64 - wy_lift), (side * 18, -68 - wy_lift)]),
            )

    # Angled dual LED taillight cluster + braking glow
    tl_col = (255, 55, 45) if braking else (175, 22, 26)
    for side in (-1, 1):
        pygame.draw.polygon(
            surf,
            tl_col,
            pts(
                [
                    (side * 4.5, -54 - wy_lift),
                    (side * 13.5, -56.5 - wy_lift),
                    (side * 12.5, -60.5 - wy_lift),
                    (side * 4.5, -58.5 - wy_lift),
                ]
            ),
        )
    if braking:
        glow_pos = pt(0, -57 - wy_lift)
        gr = max(4, int(18 * s))
        gs = pygame.Surface((gr * 2, gr * 2), pygame.SRCALPHA)
        pygame.draw.circle(gs, (255, 40, 35, 95), (gr, gr), gr)
        pygame.draw.circle(gs, (255, 165, 120, 145), (gr, gr), max(2, gr // 2))
        surf.blit(gs, (glow_pos[0] - gr, glow_pos[1] - gr))

    # ── 6. Tucked-In MotoGP Rider (Dynamic Knee-Drag, Speed Hump & Rear Helmet) ──
    hang_x = lean * 8.5
    hip_y = -66.0 - wy_lift
    lean_abs = abs(lean)
    knee_drag = max(0.0, min(1.0, (lean_abs - 0.32) / 0.55))

    # Rider legs (thigh -> armored knee puck -> shin -> racing boot)
    for side in (-1, 1):
        is_inside = (lean < -0.1 and side == -1) or (lean > 0.1 and side == 1)
        peg = (side * 13.0, -34.0 - wy_lift)
        hip = (hang_x + side * 8.0, hip_y)

        if attack_type == "kick" and attack_side == side:
            # Extended armored combat kick + motion arc
            kick_knee = (hang_x + side * 26.0, hip_y + 4.0)
            kick_foot = (hang_x + side * 48.0, hip_y + 11.0)
            _draw_limb_seg(surf, pt(*hip), pt(*kick_knee), thick(10.5), (32, 34, 42))
            _draw_limb_seg(surf, pt(*kick_knee), pt(*kick_foot), thick(8.5), (28, 30, 36))
            pygame.draw.circle(surf, accent_col, pt(*kick_knee), thick(4.2))
            # Armored racing boot
            pygame.draw.polygon(
                surf,
                (22, 24, 28),
                pts(
                    [
                        (kick_foot[0] - side * 2, kick_foot[1] - 4),
                        (kick_foot[0] + side * 9, kick_foot[1] - 1),
                        (kick_foot[0] + side * 8, kick_foot[1] + 5),
                        (kick_foot[0] - side * 2, kick_foot[1] + 4),
                    ]
                ),
            )
            pygame.draw.circle(surf, (215, 55, 45), pt(kick_foot[0] + side * 5, kick_foot[1] + 1), thick(2.5))
            _draw_swoosh(surf, pt(hang_x + side * 22, hip_y + 20), pt(kick_foot[0], kick_foot[1]), thick(4.0), (255, 220, 120, 110))
        else:
            out_knee = 17.5 + (knee_drag * 13.5 if is_inside else -2.5 * lean_abs)
            knee_y = -48.0 - wy_lift + (knee_drag * 6.5 if is_inside else 0.0)
            knee = (hang_x + side * out_knee, knee_y)
            # Thigh
            _draw_limb_seg(surf, pt(*hip), pt(*knee), thick(10.5), (34, 36, 44))
            # Shin down to rear-set footpeg
            _draw_limb_seg(surf, pt(*knee), pt(*peg), thick(7.5), (28, 30, 38))
            # Knee slider puck
            puck_col = (240, 240, 245) if (is_inside and knee_drag > 0.3) else accent_col
            pygame.draw.circle(surf, puck_col, pt(knee[0] + side * 1.5, knee[1]), thick(3.6))
            # Racing boot on peg
            pygame.draw.polygon(
                surf,
                (20, 22, 26),
                pts([(peg[0] - 3, peg[1] - 2), (peg[0] + side * 7, peg[1] + 2), (peg[0] + side * 5, peg[1] + 6), (peg[0] - 3, peg[1] + 4)]),
            )

    # Rider saddle & torso (armored leather jacket)
    sh_y = -95.0 - wy_lift + min(4.0, speed_ratio * 3.5)
    torso_pts = pts(
        [
            (hang_x - 11.5, hip_y + 2),
            (hang_x + 11.5, hip_y + 2),
            (hang_x + 17.5, sh_y),
            (hang_x + 9.0, sh_y - 5.0),
            (hang_x - 9.0, sh_y - 5.0),
            (hang_x - 17.5, sh_y),
        ]
    )
    pygame.draw.polygon(surf, (34, 36, 44), torso_pts)

    # Racing leather chest/back accent panels
    pygame.draw.polygon(
        surf,
        _shade(body_col, 0.92),
        pts(
            [
                (hang_x - 8, hip_y - 3),
                (hang_x + 8, hip_y - 3),
                (hang_x + 13, sh_y + 2),
                (hang_x - 13, sh_y + 2),
            ]
        ),
    )

    # Aerodynamic MotoGP speed hump on upper spine
    hump_pts = pts(
        [
            (hang_x - 6.5, sh_y - 3),
            (hang_x + 6.5, sh_y - 3),
            (hang_x + 4.5, hip_y - 8),
            (hang_x - 4.5, hip_y - 8),
        ]
    )
    pygame.draw.polygon(surf, (44, 47, 56), hump_pts)
    pygame.draw.polygon(
        surf,
        accent_col,
        pts([(hang_x - 2.2, sh_y - 1), (hang_x + 2.2, sh_y - 1), (hang_x + 1.5, hip_y - 11), (hang_x - 1.5, hip_y - 11)]),
    )

    # Arms (shoulder -> elbow -> forearm -> glove) & melee weapons
    for side in (-1, 1):
        sh_p = (hang_x + side * 14.5, sh_y + 2.0)
        # Shoulder armor cap
        pygame.draw.circle(surf, _shade(accent_col, 0.9), pt(*sh_p), thick(5.0))

        if attack_side == side and attack_type in ("fist", "punch", "club", "chain"):
            elbow_p = (hang_x + side * 26.0, sh_y + 6.0)
            hand_p = (hang_x + side * (46.0 if attack_type == "chain" else 39.0), sh_y + 2.0)
            _draw_limb_seg(surf, pt(*sh_p), pt(*elbow_p), thick(7.2), (38, 40, 48))
            _draw_limb_seg(surf, pt(*elbow_p), pt(*hand_p), thick(6.2), (32, 34, 42))
            pygame.draw.circle(surf, (22, 24, 28), pt(*hand_p), thick(4.4))
            pygame.draw.circle(surf, (210, 215, 225), pt(*hand_p), thick(2.0))

            if attack_type == "club":
                tip = (hand_p[0] + side * 21.0, hand_p[1] - 13.0)
                _draw_limb_seg(surf, pt(*hand_p), pt(*tip), thick(4.6), (175, 112, 48))
                pygame.draw.circle(surf, (215, 155, 80), pt(*tip), thick(3.5))
                _draw_swoosh(surf, pt(hand_p[0] + side * 8, hand_p[1] + 14), pt(*tip), thick(4.5), (255, 230, 140, 120))
            elif attack_type == "chain":
                prev_c = pt(*hand_p)
                for ci in range(1, 6):
                    cx_c = hand_p[0] + side * (ci * 6.5)
                    cy_c = hand_p[1] + math.sin(ci * 0.9) * 5.0 - ci * 1.4
                    cur_c = pt(cx_c, cy_c)
                    pygame.draw.line(surf, (195, 208, 226), prev_c, cur_c, thick(2.6))
                    pygame.draw.circle(surf, (240, 246, 255), cur_c, thick(2.2))
                    prev_c = cur_c
                _draw_swoosh(surf, pt(hand_p[0] + side * 6, hand_p[1] + 10), prev_c, thick(3.8), (180, 225, 255, 110))
            else:
                _draw_swoosh(surf, pt(hang_x + side * 24, sh_y + 18), pt(*hand_p), thick(4.5), (255, 210, 120, 115))
        else:
            grip_p = (side * (bar_w - 2.5), bar_y)
            elbow_p = (hang_x + side * 21.5, (sh_y + bar_y) * 0.5 + 4.0)
            _draw_limb_seg(surf, pt(*sh_p), pt(*elbow_p), thick(7.2), (38, 40, 48))
            _draw_limb_seg(surf, pt(*elbow_p), pt(*grip_p), thick(6.0), (32, 34, 42))
            pygame.draw.circle(surf, (22, 24, 28), pt(*grip_p), thick(4.0))

    # ── 7. Rear-3/4 Full-Face Racing Helmet (NO front smiley visor!) ──
    hx = hang_x + lean * 2.2
    hy = sh_y - 12.5
    h_rad = 14.2

    # Dark padded neck roll
    pygame.draw.ellipse(
        surf,
        (22, 24, 28),
        (pt(hx, hy + 10)[0] - thick(10.5), pt(hx, hy + 10)[1] - thick(5), thick(21), thick(10)),
    )

    # Helmet teardrop dome
    shell_col = (250, 210, 45) if telegraph else _shade(body_col, 1.02)
    helm_pts = pts(
        [
            (hx - h_rad * 0.78, hy + h_rad * 0.75),
            (hx + h_rad * 0.78, hy + h_rad * 0.75),
            (hx + h_rad * 1.02, hy + h_rad * 0.05),
            (hx + h_rad * 0.86, hy - h_rad * 0.72),
            (hx, hy - h_rad * 1.04),
            (hx - h_rad * 0.86, hy - h_rad * 0.72),
            (hx - h_rad * 1.02, hy + h_rad * 0.05),
        ]
    )
    pygame.draw.polygon(surf, shell_col, helm_pts)

    # Helmet base curved collar & rear exhaust diffuser vents (distinctly rear-facing)
    pygame.draw.polygon(
        surf,
        (26, 28, 34),
        pts([(hx - 9.5, hy + 11.5), (hx + 9.5, hy + 11.5), (hx + 11.5, hy + 7.5), (hx, hy + 9.0), (hx - 11.5, hy + 7.5)]),
    )
    pygame.draw.polygon(
        surf,
        (22, 24, 30),
        pts([(hx - 7, hy - 9), (hx + 7, hy - 9), (hx + 5, hy - 15), (hx - 5, hy - 15)]),
    )
    # Center racing stripe & twin rear helmet vents
    pygame.draw.polygon(
        surf,
        accent_col,
        pts([(hx - 2.6, hy + 8.5), (hx + 2.6, hy + 8.5), (hx + 2.0, hy - 13), (hx - 2.0, hy - 13)]),
    )
    for vs in (-1, 1):
        pygame.draw.line(surf, (24, 26, 32), pt(hx + vs * 5.2, hy + 2.0), pt(hx + vs * 8.2, hy + 0.5), thick(1.8))
    pygame.draw.circle(surf, _mix(shell_col, (255, 255, 255), 0.45), pt(hx - 4.5, hy - 5.5), thick(3.6))

    # Wrap-around side visor sliver peeking ONLY at the temple edge when looking/leaning into a turn
    if abs(lean) > 0.16:
        v_side = 1 if lean > 0 else -1
        pygame.draw.polygon(
            surf,
            (18, 28, 42),
            pts(
                [
                    (hx + v_side * 10.5, hy - 3.5),
                    (hx + v_side * 14.2, hy - 1.5),
                    (hx + v_side * 13.8, hy + 4.0),
                    (hx + v_side * 10.2, hy + 3.0),
                ]
            ),
        )


def _draw_limb_seg(
    surf: pygame.Surface, p1: tuple[int, int], p2: tuple[int, int], width: int, col: Color
) -> None:
    pygame.draw.line(surf, col, p1, p2, max(1, width))
    r = max(1, width // 2)
    pygame.draw.circle(surf, col, p1, r)
    pygame.draw.circle(surf, col, p2, r)


def _draw_tinted_poly(
    surf: pygame.Surface,
    poly: list[tuple[int, int]],
    fill_rgba: tuple[int, int, int, int],
    edge_col: Color | None,
    edge_w: int,
) -> None:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    bw = max(2, max_x - min_x + 4)
    bh = max(2, max_y - min_y + 4)
    tmp = pygame.Surface((bw, bh), pygame.SRCALPHA)
    shifted = [(x - min_x + 2, y - min_y + 2) for x, y in poly]
    pygame.draw.polygon(tmp, fill_rgba, shifted)
    surf.blit(tmp, (min_x - 2, min_y - 2))
    if edge_col is not None and edge_w > 0:
        pygame.draw.polygon(surf, edge_col, poly, edge_w)


def _draw_swoosh(
    surf: pygame.Surface,
    p1: tuple[int, int],
    p2: tuple[int, int],
    width: int,
    rgba: tuple[int, int, int, int],
) -> None:
    min_x = min(p1[0], p2[0]) - width
    max_x = max(p1[0], p2[0]) + width
    min_y = min(p1[1], p2[1]) - width
    max_y = max(p1[1], p2[1]) + width
    bw = max(4, max_x - min_x + 4)
    bh = max(4, max_y - min_y + 4)
    tmp = pygame.Surface((bw, bh), pygame.SRCALPHA)
    pygame.draw.line(
        tmp,
        rgba,
        (p1[0] - min_x + 2, p1[1] - min_y + 2),
        (p2[0] - min_x + 2, p2[1] - min_y + 2),
        max(1, width),
    )
    surf.blit(tmp, (min_x - 2, min_y - 2))
