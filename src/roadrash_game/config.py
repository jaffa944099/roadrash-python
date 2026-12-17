"""Configuration, palettes, track presets, bike specs, and score persistence."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Display & Timing
W: int = 1024
H: int = 640
FPS: int = 60

# Pseudo-3D Road Geometry
ROAD_W: int = 1050
SEG_L: int = 200
DRAW_D: int = 160
CAM_H: int = 1000
PLAYER_Z_OFFSET: int = 900
HOR: int = 290
BASE_FOV: float = 100.0
NITRO_FOV: float = 114.0

# Gameplay & Physics Constants
MAX_TRAFFIC: int = 75
SAVE_PATH: Path = Path.home() / ".config" / "roadrash_python" / "scores.json"

Color = tuple[int, int, int]


@dataclass(frozen=True)
class TrackSpec:
    id: str
    name: str
    subtitle: str
    theme: str
    difficulty: str
    length_km: float
    n_rivals: int
    traffic_density: float
    cop_aggressiveness: float
    sky_top: Color
    sky_bot: Color
    fog_col: Color
    sun_col: Color
    mtn_far: Color
    mtn_near: Color
    grass_a: Color
    grass_b: Color
    road_a: Color
    road_b: Color
    kerb_a: Color
    kerb_b: Color
    lane_col: Color
    divider_col: Color
    night_mode: bool = False


TRACKS: list[TrackSpec] = [
    TrackSpec(
        id="pacific",
        name="Pacific Coast",
        subtitle="Sunlit coastal highway with palm trees & ocean breeze",
        theme="coast",
        difficulty="Easy",
        length_km=4.5,
        n_rivals=9,
        traffic_density=0.55,
        cop_aggressiveness=0.45,
        sky_top=(24, 110, 210),
        sky_bot=(145, 222, 245),
        fog_col=(165, 218, 235),
        sun_col=(255, 242, 165),
        mtn_far=(58, 130, 155),
        mtn_near=(38, 108, 115),
        grass_a=(32, 132, 52),
        grass_b=(42, 150, 62),
        road_a=(56, 58, 66),
        road_b=(68, 70, 78),
        kerb_a=(220, 42, 42),
        kerb_b=(240, 240, 240),
        lane_col=(220, 225, 230),
        divider_col=(245, 195, 45),
        night_mode=False,
    ),
    TrackSpec(
        id="sierra",
        name="Sierra Canyon",
        subtitle="Golden sunset desert, red mesas & sweeping canyon bends",
        theme="desert",
        difficulty="Medium",
        length_km=5.5,
        n_rivals=11,
        traffic_density=0.72,
        cop_aggressiveness=0.68,
        sky_top=(72, 34, 92),
        sky_bot=(248, 145, 70),
        fog_col=(235, 150, 95),
        sun_col=(255, 185, 80),
        mtn_far=(138, 64, 58),
        mtn_near=(108, 46, 38),
        grass_a=(186, 128, 64),
        grass_b=(168, 112, 54),
        road_a=(54, 50, 52),
        road_b=(66, 62, 64),
        kerb_a=(235, 145, 35),
        kerb_b=(242, 235, 215),
        lane_col=(235, 225, 200),
        divider_col=(250, 190, 40),
        night_mode=False,
    ),
    TrackSpec(
        id="redwood",
        name="Redwood Run",
        subtitle="Misty twilight pines, technical S-curves & steep crests",
        theme="forest",
        difficulty="Hard",
        length_km=6.0,
        n_rivals=12,
        traffic_density=0.85,
        cop_aggressiveness=0.82,
        sky_top=(18, 30, 58),
        sky_bot=(105, 138, 165),
        fog_col=(108, 135, 152),
        sun_col=(225, 232, 245),
        mtn_far=(35, 58, 62),
        mtn_near=(24, 46, 42),
        grass_a=(22, 82, 36),
        grass_b=(30, 98, 44),
        road_a=(46, 48, 54),
        road_b=(58, 60, 68),
        kerb_a=(210, 45, 45),
        kerb_b=(225, 225, 225),
        lane_col=(210, 218, 222),
        divider_col=(240, 185, 40),
        night_mode=False,
    ),
    TrackSpec(
        id="neon",
        name="Neon Expressway",
        subtitle="Midnight synthwave city, neon arches & ruthless highway cops",
        theme="neon",
        difficulty="Extreme",
        length_km=7.0,
        n_rivals=14,
        traffic_density=1.0,
        cop_aggressiveness=1.0,
        sky_top=(8, 6, 26),
        sky_bot=(62, 16, 88),
        fog_col=(48, 18, 72),
        sun_col=(255, 65, 150),
        mtn_far=(28, 14, 54),
        mtn_near=(18, 10, 38),
        grass_a=(18, 16, 42),
        grass_b=(26, 22, 56),
        road_a=(30, 30, 44),
        road_b=(40, 40, 58),
        kerb_a=(255, 40, 165),
        kerb_b=(40, 235, 255),
        lane_col=(90, 225, 255),
        divider_col=(255, 210, 55),
        night_mode=True,
    ),
]


@dataclass(frozen=True)
class BikeSpec:
    id: str
    name: str
    tagline: str
    top_speed: float      # world units / sec (200 units ~ 14.5 km/h)
    nitro_speed: float
    accel: float
    handling: float
    armor: float
    body_color: Color
    accent_color: Color
    style: str = "sport"


BIKES: list[BikeSpec] = [
    BikeSpec(
        id="interceptor",
        name="Interceptor 600",
        tagline="Balanced street superbike with crisp cornering",
        top_speed=3100.0,
        nitro_speed=4000.0,
        accel=1150.0,
        handling=1.05,
        armor=1.0,
        body_color=(28, 112, 235),
        accent_color=(120, 215, 255),
        style="sport",
    ),
    BikeSpec(
        id="diablo",
        name="Diablo 1000",
        tagline="Brutal top-end speed & blazing nitro surge",
        top_speed=3450.0,
        nitro_speed=4420.0,
        accel=1050.0,
        handling=0.90,
        armor=0.92,
        body_color=(220, 36, 42),
        accent_color=(255, 195, 45),
        style="superbike",
    ),
    BikeSpec(
        id="viper",
        name="Viper Streetfighter",
        tagline="Razor-sharp agility & reinforced combat frame",
        top_speed=2980.0,
        nitro_speed=3880.0,
        accel=1320.0,
        handling=1.24,
        armor=1.30,
        body_color=(42, 195, 72),
        accent_color=(245, 228, 55),
        style="streetfighter",
    ),
]


@dataclass(frozen=True)
class RivalProfile:
    name: str
    body_color: Color
    accent_color: Color
    skill: float
    aggression: float
    weapon: str


RIVAL_ROSTER: list[RivalProfile] = [
    RivalProfile("Viper", (215, 42, 42), (255, 210, 60), 0.94, 0.72, "chain"),
    RivalProfile("Cobra", (42, 185, 62), (220, 255, 120), 0.89, 0.58, "club"),
    RivalProfile("Razor", (235, 140, 28), (255, 235, 160), 0.96, 0.82, "chain"),
    RivalProfile("Mantis", (180, 48, 215), (255, 140, 250), 0.86, 0.50, "fist"),
    RivalProfile("Diesel", (225, 200, 40), (70, 70, 80), 0.92, 0.78, "club"),
    RivalProfile("Kira", (35, 195, 205), (255, 255, 255), 0.95, 0.62, "fist"),
    RivalProfile("Blaze", (245, 82, 32), (255, 225, 90), 0.91, 0.74, "club"),
    RivalProfile("Ghost", (205, 215, 228), (95, 155, 255), 0.98, 0.66, "chain"),
    RivalProfile("Tornado", (135, 78, 240), (110, 240, 255), 0.84, 0.44, "fist"),
    RivalProfile("Brawler", (168, 86, 48), (235, 185, 90), 0.88, 0.86, "club"),
    RivalProfile("Jinx", (235, 52, 145), (255, 210, 235), 0.90, 0.60, "fist"),
    RivalProfile("Axle", (90, 160, 215), (240, 240, 245), 0.85, 0.54, "fist"),
    RivalProfile("Nitrous", (240, 60, 95), (75, 245, 215), 0.97, 0.75, "chain"),
    RivalProfile("Shredder", (115, 215, 45), (255, 95, 40), 0.93, 0.80, "club"),
]


WEAPON_STATS: dict[str, dict[str, Any]] = {
    "fist": {"label": "FIST", "damage": 18, "reach": 0.24, "push": 0.22, "color": (230, 230, 240)},
    "club": {"label": "CLUB", "damage": 28, "reach": 0.28, "push": 0.30, "color": (210, 145, 65)},
    "chain": {"label": "CHAIN", "damage": 38, "reach": 0.33, "push": 0.36, "color": (195, 215, 235)},
}


def load_save_data(path: Path = SAVE_PATH) -> dict[str, Any]:
    """Load persisted track records safely."""
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"tracks": {}}


def save_record(
    track_id: str,
    score: int,
    race_time: float | None = None,
    position: int | None = None,
    path: Path = SAVE_PATH,
) -> dict[str, Any]:
    """Update and persist best score / best finish time for a track."""
    data = load_save_data(path)
    tracks = data.setdefault("tracks", {})
    rec = tracks.setdefault(track_id, {})

    if score > int(rec.get("best_score", 0)):
        rec["best_score"] = int(score)
    if race_time is not None:
        prev_time = rec.get("best_time")
        if prev_time is None or race_time < float(prev_time):
            rec["best_time"] = round(float(race_time), 2)
    if position is not None:
        prev_pos = rec.get("best_pos")
        if prev_pos is None or position < int(prev_pos):
            rec["best_pos"] = int(position)

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass
    return data
