"""Main game controller, state machine, input handling, and loop."""
from __future__ import annotations

import math
import random
from typing import Any

import pygame

from .audio import SoundEngine
from .config import BIKES, FPS, TRACKS, H, W, load_save_data, save_record
from .entities import (
    ParticleSystem,
    Player,
    Rival,
    TrafficVehicle,
    compute_race_standings,
    resolve_combat_and_collisions,
    spawn_rivals_and_traffic,
)
from .renderer import Renderer
from .track import Track

STATE_TITLE = "TITLE"
STATE_SELECT = "SELECT"
STATE_COUNTDOWN = "COUNTDOWN"
STATE_RACING = "RACING"
STATE_PAUSED = "PAUSED"
STATE_FINISHED = "FINISHED"
STATE_WRECKED = "WRECKED"


class Game:
    """Road Rash 3D game engine and state machine."""

    def __init__(self, audio_enabled: bool = True) -> None:
        if not pygame.get_init():
            pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Road Rash 3D")
        self.clock = pygame.time.Clock()
        self.running = True

        self.audio = SoundEngine(enabled=audio_enabled)
        self.renderer = Renderer(self.screen)
        self.particles = ParticleSystem()
        self.save_data: dict[str, Any] = load_save_data()

        self.track_idx: int = 0
        self.bike_idx: int = 0
        self.select_row: int = 0  # 0: track, 1: bike

        self.state: str = STATE_TITLE
        self.countdown_timer: float = 3.0
        self._last_beep: int = 4
        self.race_elapsed: float = 0.0
        self.shake: list[float] = [0.0]
        self._siren_timer: float = 0.0

        self.track: Track = Track(TRACKS[self.track_idx])
        self.player: Player = Player(BIKES[self.bike_idx])
        self.rivals: list[Rival] = []
        self.traffic: list[TrafficVehicle] = []
        self._setup_attract_world()

    def _setup_attract_world(self) -> None:
        self.track = Track(TRACKS[self.track_idx])
        self.player = Player(BIKES[self.bike_idx])
        self.rivals, self.traffic = spawn_rivals_and_traffic(self.track)
        self.particles.clear()
        self.player.speed = 1650.0

    def start_race(self) -> None:
        self.track = Track(TRACKS[self.track_idx])
        self.player.reset(BIKES[self.bike_idx])
        self.rivals, self.traffic = spawn_rivals_and_traffic(self.track)
        self.particles.clear()
        self.countdown_timer = 3.0
        self._last_beep = 4
        self.race_elapsed = 0.0
        self.shake[0] = 0.0
        self.player.last_position = len(self.rivals) + 1
        self.state = STATE_COUNTDOWN
        self.audio.start_music()

    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
            return

        if ev.type != pygame.KEYDOWN:
            return

        key = ev.key
        if key == pygame.K_m:
            self.audio.toggle_mute()
            return

        if self.state == STATE_TITLE:
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self.audio.play("menu_select")
                self.state = STATE_SELECT
            elif key == pygame.K_ESCAPE:
                self.running = False

        elif self.state == STATE_SELECT:
            if key in (pygame.K_UP, pygame.K_w):
                self.select_row = (self.select_row - 1) % 2
                self.audio.play("menu_move")
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.select_row = (self.select_row + 1) % 2
                self.audio.play("menu_move")
            elif key in (pygame.K_LEFT, pygame.K_a):
                if self.select_row == 0:
                    self.track_idx = (self.track_idx - 1) % len(TRACKS)
                    self._setup_attract_world()
                else:
                    self.bike_idx = (self.bike_idx - 1) % len(BIKES)
                self.audio.play("menu_move")
            elif key in (pygame.K_RIGHT, pygame.K_d):
                if self.select_row == 0:
                    self.track_idx = (self.track_idx + 1) % len(TRACKS)
                    self._setup_attract_world()
                else:
                    self.bike_idx = (self.bike_idx + 1) % len(BIKES)
                self.audio.play("menu_move")
            elif key in (pygame.K_RETURN, pygame.K_SPACE):
                self.audio.play("menu_select")
                self.start_race()
            elif key == pygame.K_ESCAPE:
                self.audio.play("menu_move")
                self.state = STATE_TITLE

        elif self.state in (STATE_COUNTDOWN, STATE_RACING):
            if key in (pygame.K_p, pygame.K_ESCAPE):
                self.state = STATE_PAUSED
                self.audio.stop_engine()
            elif self.state == STATE_RACING:
                if key in (pygame.K_z, pygame.K_q):
                    self.player.start_attack(-1, "punch")
                elif key in (pygame.K_x, pygame.K_e):
                    self.player.start_attack(1, "punch")
                elif key in (pygame.K_c, pygame.K_f):
                    side = -1 if self.player.lean < 0 else 1
                    # Kick toward nearest close rival if one is beside player
                    for r in self.rivals:
                        if abs(r.z - self.player.z) < 250.0 and abs(r.x - self.player.x) < 0.35:
                            side = -1 if r.x < self.player.x else 1
                            break
                    self.player.start_attack(side, "kick")

        elif self.state == STATE_PAUSED:
            if key in (pygame.K_p, pygame.K_ESCAPE):
                self.state = STATE_RACING if self.countdown_timer <= 0.0 else STATE_COUNTDOWN
            elif key == pygame.K_r:
                self.start_race()
            elif key == pygame.K_q:
                self._setup_attract_world()
                self.state = STATE_SELECT

        elif self.state in (STATE_FINISHED, STATE_WRECKED):
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self.audio.play("menu_select")
                self.start_race()
            elif key == pygame.K_ESCAPE:
                self.audio.play("menu_move")
                self._setup_attract_world()
                self.state = STATE_SELECT

    def step(self, dt: float, keys: Any | None = None) -> None:
        dt = min(0.05, max(0.0, dt))
        if self.shake[0] > 0.0:
            self.shake[0] = max(0.0, self.shake[0] - dt * 1.4)

        if self.state in (STATE_TITLE, STATE_SELECT):
            # Live attract-mode cruise in the background
            self.player.z = (self.player.z + 1500.0 * dt) % (self.track.finish_z - 4000.0)
            seg = self.track.get_segment(self.player.z)
            self.player.lean += (max(-0.5, min(0.5, seg.curve * 0.14)) - self.player.lean) * min(1.0, dt * 4.0)
            self.player.wheel_angle = (self.player.wheel_angle + 22.0 * dt) % (2.0 * math.pi)
            for r in self.rivals:
                r.z = (r.z + r.base_top_speed * 0.55 * dt) % (self.track.finish_z - 4000.0)
                r.wheel_angle = (r.wheel_angle + 18.0 * dt) % (2.0 * math.pi)
            self.audio.update_engine(False, 0.0)
            return

        if self.state == STATE_PAUSED:
            self.audio.update_engine(False, 0.0)
            return

        if self.state == STATE_COUNTDOWN:
            self.countdown_timer -= dt
            cur_sec = int(math.ceil(self.countdown_timer))
            if cur_sec < self._last_beep and cur_sec >= 1:
                self._last_beep = cur_sec
                self.audio.play("beep", 0.7)
            if self.countdown_timer <= 0.0:
                self.audio.play("go", 0.85)
                self.state = STATE_RACING
            self.audio.update_engine(True, 0.15)
            return

        if self.state in (STATE_FINISHED, STATE_WRECKED):
            # Slow cruise after finish
            self.player.speed = max(0.0, self.player.speed - 900.0 * dt)
            self.player.z += self.player.speed * dt
            self.particles.step(dt)
            self.audio.update_engine(False, 0.0)
            return

        # STATE_RACING
        self.race_elapsed += dt
        if keys is None:
            keys = pygame.key.get_pressed()

        accel_in = bool(keys[pygame.K_UP] or keys[pygame.K_w])
        brake_in = bool(keys[pygame.K_DOWN] or keys[pygame.K_s])
        steer_in = (-1 if (keys[pygame.K_LEFT] or keys[pygame.K_a]) else 0) + (
            1 if (keys[pygame.K_RIGHT] or keys[pygame.K_d]) else 0
        )
        nitro_in = bool(keys[pygame.K_SPACE] or keys[pygame.K_LSHIFT])

        was_nitro = self.player.nitro_active
        self.player.update(dt, self.track, accel_in, brake_in, steer_in, nitro_in)
        if self.player.nitro_active and not was_nitro:
            self.audio.play("nitro", 0.7)

        for rival in self.rivals:
            rival.update(dt, self.track, self.player, self.traffic, self.particles, self.audio)

        for car in self.traffic:
            car.update(dt, self.track, self.player, self.track.spec.cop_aggressiveness)

        resolve_combat_and_collisions(
            self.player,
            self.rivals,
            self.traffic,
            self.track,
            self.particles,
            self.audio,
            self.shake,
        )

        # Particle trails
        sr = self.player.speed / max(1.0, self.player.bike.top_speed)
        px_scr = W // 2 + int(self.player.lean * 42)
        if self.player.offroad and self.player.speed > 400.0 and random.random() < 0.7:
            self.particles.emit_dust(px_scr, H - 36, count=2)
        if self.player.nitro_active and random.random() < 0.85:
            bstyle = self.player.bike.style
            if bstyle == "superbike":
                ex_dx, ex_y = 14, H - 114
            elif bstyle == "streetfighter":
                ex_dx, ex_y = 30, H - 104
            else:
                ex_dx, ex_y = 26, H - 68
            self.particles.emit_nitro(px_scr - ex_dx, ex_y, count=2)
            self.particles.emit_nitro(px_scr + ex_dx, ex_y, count=2)
        elif abs(self.player.lean) > 0.65 and sr > 0.65 and random.random() < 0.45:
            knee_x = px_scr + (36 if self.player.lean > 0 else -36)
            self.particles.emit_sparks(knee_x, H - 46, count=2, spread=90.0)
        elif sr > 0.85 and random.random() < 0.25:
            self.particles.emit_sparks(px_scr, H - 38, count=1, spread=60.0)

        # Police siren sound loop
        cop_near = any(c.kind == "police" and c.siren_active and abs(c.z - self.player.z) < 4200.0 for c in self.traffic)
        if cop_near:
            self._siren_timer -= dt
            if self._siren_timer <= 0.0:
                self._siren_timer = 1.25
                self.audio.play("siren", 0.45)

        # Overtake notifications
        rank, _ = compute_race_standings(self.player, self.rivals)
        if rank < self.player.last_position and self.race_elapsed > 2.5:
            self.player.overtakes += 1
            self.player.score += 100
            self.particles.add_popup(f"POSITION #{rank}! +100", W // 2, 145, (120, 240, 255), 0.9)
            self.audio.play("overtake", 0.5)
        self.player.last_position = rank

        self.particles.step(dt)
        self.audio.update_engine(True, sr, self.player.nitro_active)

        if self.player.wrecked:
            self.player.finish_time = self.race_elapsed
            self.state = STATE_WRECKED
            self.save_data = save_record(self.track.spec.id, int(self.player.score))
        elif self.player.finished:
            self.player.finish_time = self.race_elapsed
            # Position bonus
            pos_bonus = max(0, (len(self.rivals) + 2 - rank) * 500)
            self.player.score += pos_bonus
            self.state = STATE_FINISHED
            self.save_data = save_record(
                self.track.spec.id,
                int(self.player.score),
                race_time=self.race_elapsed,
                position=rank,
            )

    def draw(self) -> None:
        attract = self.state in (STATE_TITLE, STATE_SELECT)
        self.renderer.render_world(
            self.track,
            self.player,
            self.rivals,
            self.traffic,
            self.particles,
            shake_amount=self.shake[0],
            attract_mode=attract,
        )

        if self.state == STATE_TITLE:
            self.renderer.render_title_overlay(self.save_data)
        elif self.state == STATE_SELECT:
            self.renderer.render_select_screen(self.track_idx, self.bike_idx, self.select_row, self.save_data)
        elif self.state == STATE_COUNTDOWN:
            self.renderer.render_hud(self.track, self.player, self.rivals, self.traffic, self.audio.muted)
            self.renderer.render_countdown(self.countdown_timer, self.track.spec.name)
        elif self.state == STATE_RACING:
            self.renderer.render_hud(self.track, self.player, self.rivals, self.traffic, self.audio.muted)
        elif self.state == STATE_PAUSED:
            self.renderer.render_hud(self.track, self.player, self.rivals, self.traffic, self.audio.muted)
            self.renderer.render_pause_overlay()
        elif self.state in (STATE_FINISHED, STATE_WRECKED):
            self.renderer.render_hud(self.track, self.player, self.rivals, self.traffic, self.audio.muted)
            self.renderer.render_end_overlay(self.player, self.rivals, self.track)

    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            for ev in pygame.event.get():
                self.handle_event(ev)
            self.step(dt)
            self.draw()
            pygame.display.flip()

        self.audio.stop_engine()
        self.audio.stop_music()
        pygame.quit()


def main() -> None:
    Game().run()
