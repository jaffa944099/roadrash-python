"""Automated unit & headless integration tests for Road Rash 3D."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pygame  # noqa: E402
from roadrash_game.audio import SoundEngine  # noqa: E402
from roadrash_game.bike_renderer import draw_motorcycle  # noqa: E402
from roadrash_game.config import BIKES, SEG_L, TRACKS, W, load_save_data, save_record  # noqa: E402
from roadrash_game.entities import (  # noqa: E402
    ParticleSystem,
    Player,
    Rival,
    TrafficVehicle,
    resolve_combat_and_collisions,
    speed_to_kmh,
)
from roadrash_game.game import (  # noqa: E402
    STATE_COUNTDOWN,
    STATE_PAUSED,
    STATE_RACING,
    STATE_SELECT,
    STATE_TITLE,
    Game,
)
from roadrash_game.renderer import Renderer, project_point  # noqa: E402
from roadrash_game.track import Track  # noqa: E402


def test_all_tracks_smooth_and_continuous():
    for spec in TRACKS:
        track = Track(spec)
        assert len(track.segments) > 300
        assert track.finish_z > 0.0
        assert track.total_z > track.finish_z
        for idx in range(1, len(track.segments)):
            prev_seg = track.segments[idx - 1]
            cur_seg = track.segments[idx]
            assert abs(cur_seg.y0 - prev_seg.y1) < 1e-6
            assert abs(cur_seg.y1 - cur_seg.y0) < 250.0
        # Interpolation at mid-segment
        mid_z = 10.5 * SEG_L
        s10 = track.get_segment(mid_z)
        assert abs(track.elevation_at(mid_z) - 0.5 * (s10.y0 + s10.y1)) < 1e-6


def test_projection_sign_consistency_and_hill_clipping():
    pygame.init()
    surf = pygame.Surface((W, 640))
    renderer = Renderer(surf)
    track = Track(TRACKS[0])

    # 1. Rival at same lateral x as player should project to screen center W/2
    player = Player(BIKES[0])
    player.z = 3000.0
    player.x = 0.55
    projected, cam_x, cam_y, cam_d = renderer.compute_projection(track, player, 100.0)
    assert len(projected) > 20
    sx_center, _, _, _ = project_point(cam_x, 0.0, 2000.0, cam_x, cam_y, cam_d, W, 640, 290)
    assert abs(sx_center - W * 0.5) < 1e-4

    # 2. Point to the right of player projects right of center
    sx_right, _, _, _ = project_point(cam_x + 300.0, 0.0, 2000.0, cam_x, cam_y, cam_d, W, 640, 290)
    assert sx_right > W * 0.5

    # 3. maxy hill clipping ensures projected segments stay strictly monotonic upward (y1 < prev y1)
    prev_y1 = 640.0
    for ps in projected:
        assert ps.y1 < prev_y1
        prev_y1 = ps.y1


def test_player_physics_and_monotonic_score():
    track = Track(TRACKS[0])
    player = Player(BIKES[0])
    prev_score = player.score

    # Accelerate
    for _ in range(60):
        player.update(1 / 60, track, accel_in=True, brake_in=False, steer_in=0, nitro_in=False)
        assert player.score >= prev_score
        prev_score = player.score
    cruise_speed = player.speed
    assert cruise_speed > 500.0

    # Nitro boosts beyond normal top speed
    player.speed = player.bike.top_speed * 0.95
    for _ in range(45):
        player.update(1 / 60, track, accel_in=True, brake_in=False, steer_in=0, nitro_in=True)
    assert player.speed > player.bike.top_speed
    assert player.nitro < 100.0

    # Braking drops speed while score never decreases
    before_brake_speed = player.speed
    before_brake_score = player.score
    for _ in range(40):
        player.update(1 / 60, track, accel_in=False, brake_in=True, steer_in=0, nitro_in=False)
    assert player.speed < before_brake_speed - 1000.0
    assert player.score >= before_brake_score

    # Off-road drag slows high-speed bike
    player.speed = 2400.0
    player.x = 1.35
    player.update(0.1, track, accel_in=False, brake_in=False, steer_in=0, nitro_in=False)
    assert player.offroad
    assert player.speed < 2400.0


def test_combat_ko_and_weapon_steal():
    track = Track(TRACKS[0])
    player = Player(BIKES[0])
    player.z = 4000.0
    player.x = 0.0
    player.speed = 2200.0
    player.weapon = "fist"

    rival = Rival(
        name="Razor",
        z=4050.0,
        x=0.18,
        body_color=(200, 40, 40),
        accent_color=(255, 220, 60),
        skill=0.9,
        aggression=0.7,
        weapon="chain",
        base_top_speed=2900.0,
    )
    rival.health = 15.0  # One punch away from KO

    particles = ParticleSystem()
    audio = SoundEngine(enabled=False)
    shake = [0.0]

    assert player.start_attack(1, "punch")
    # Advance attack timer into hit window (< 0.16)
    player.attack_timer = 0.12
    resolve_combat_and_collisions(player, [rival], [], track, particles, audio, shake)

    assert rival.wipeout_timer > 0.0
    assert player.knockdowns == 1
    assert player.weapon == "chain"


def test_traffic_near_miss_and_wipeout():
    track = Track(TRACKS[0])
    player = Player(BIKES[0])
    player.z = 5000.0
    player.x = 0.0
    player.speed = 2500.0
    player.nitro = 40.0
    assert speed_to_kmh(player.speed) >= 130

    car = TrafficVehicle("sedan", z=4950.0, x=0.28, speed=1100.0, color=(200, 50, 50))
    particles = ParticleSystem()
    audio = SoundEngine(enabled=False)
    shake = [0.0]

    resolve_combat_and_collisions(player, [], [car], track, particles, audio, shake)
    assert player.near_misses == 1
    assert player.nitro > 40.0

    # Direct collision triggers wipeout
    car2 = TrafficVehicle("police", z=5020.0, x=0.02, speed=1400.0, color=(30, 35, 50))
    car2.siren_active = True
    resolve_combat_and_collisions(player, [], [car2], track, particles, audio, shake)
    assert player.wipeout_timer > 0.0
    assert player.busted


def test_audio_engine_dummy_synthesis():
    audio = SoundEngine(enabled=True)
    # Under SDL_AUDIODRIVER=dummy, pygame.mixer initializes cleanly
    assert audio.available
    audio.start_music()
    audio.update_engine(True, 0.75, nitro=True)
    audio.play("punch")
    audio.play("crash")
    muted = audio.toggle_mute()
    assert muted is True
    audio.stop_engine()
    audio.stop_music()


def test_save_persistence(tmp_path):
    save_file = tmp_path / "scores.json"
    save_record("pacific", score=4200, race_time=54.32, position=1, path=save_file)
    save_record("pacific", score=3000, race_time=61.0, position=3, path=save_file)
    loaded = load_save_data(save_file)
    rec = loaded["tracks"]["pacific"]
    assert rec["best_score"] == 4200
    assert rec["best_time"] == 54.32
    assert rec["best_pos"] == 1


def test_headless_full_simulation_all_tracks():
    class FakeKeys:
        def __init__(self, active):
            self.active = set(active)

        def __getitem__(self, item):
            return item in self.active

    game = Game(audio_enabled=True)
    assert game.state == STATE_TITLE
    game.step(1 / 60)
    game.draw()

    # Transition Title -> Select -> Countdown -> Racing -> Pause -> Racing
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert game.state == STATE_SELECT
    game.draw()

    for idx in range(len(TRACKS)):
        game.track_idx = idx
        game.bike_idx = idx % len(BIKES)
        game.start_race()
        assert game.state == STATE_COUNTDOWN
        for _ in range(190):
            game.step(1 / 60)
        assert game.state == STATE_RACING

        keys = FakeKeys([pygame.K_UP, pygame.K_SPACE])
        for frame in range(120):
            if frame == 30:
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z))
            if frame == 60:
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
            game.step(1 / 60, keys=keys)
            game.draw()

        assert game.player.z > 2000.0
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
        assert game.state == STATE_PAUSED
        game.draw()
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
        assert game.state == STATE_RACING

    pygame.quit()


def test_realistic_bike_renderer_all_styles_and_poses():
    pygame.init()
    surf = pygame.Surface((640, 360))
    for bike in BIKES:
        for ss in (True, False):
            draw_motorcycle(
                surf,
                320,
                300,
                1.42,
                lean=0.0,
                wheel_angle=0.5,
                speed_ratio=0.6,
                body_col=bike.body_color,
                accent_col=bike.accent_color,
                style=bike.style,
                supersample=ss,
            )
            draw_motorcycle(
                surf,
                320,
                300,
                1.42,
                lean=0.85,
                wheel_angle=2.1,
                speed_ratio=1.0,
                body_col=bike.body_color,
                accent_col=bike.accent_color,
                braking=True,
                nitro=True,
                wheelie=0.8,
                attack_side=1,
                attack_type="chain",
                style=bike.style,
                supersample=ss,
            )
            draw_motorcycle(
                surf,
                320,
                300,
                1.42,
                lean=-0.75,
                wheel_angle=3.8,
                speed_ratio=0.4,
                body_col=bike.body_color,
                accent_col=bike.accent_color,
                attack_side=-1,
                attack_type="kick",
                wipeout=True,
                style=bike.style,
                supersample=ss,
            )
    pygame.quit()

