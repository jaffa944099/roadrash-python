"""Player, rival bikers, traffic & police AI, combat, and particle/popup systems."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .audio import SoundEngine
from .config import (
    BIKES,
    RIVAL_ROSTER,
    SEG_L,
    WEAPON_STATS,
    BikeSpec,
    Color,
)
from .track import Track

SPEED_TO_KMH: float = 220.0 / 3100.0
CENTRIFUGAL: float = 0.24


def speed_to_kmh(speed: float) -> int:
    return max(0, int(speed * SPEED_TO_KMH))


@dataclass
class Popup:
    text: str
    x: float
    y: float
    vy: float
    color: Color
    life: float
    max_life: float


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    color: Color
    life: float
    max_life: float
    gravity: float = 160.0


class ParticleSystem:
    """Manages sparks, flames, dirt, crash debris, and floating text popups."""

    def __init__(self) -> None:
        self.particles: list[Particle] = []
        self.popups: list[Popup] = []

    def clear(self) -> None:
        self.particles.clear()
        self.popups.clear()

    def emit_sparks(self, x: float, y: float, count: int = 8, spread: float = 180.0) -> None:
        for _ in range(count):
            col = random.choice([(255, 225, 90), (255, 165, 40), (255, 100, 30), (240, 240, 255)])
            life = random.uniform(0.18, 0.42)
            self.particles.append(
                Particle(
                    x=x + random.uniform(-10, 10),
                    y=y + random.uniform(-6, 6),
                    vx=random.uniform(-spread, spread),
                    vy=random.uniform(-spread * 1.1, -30.0),
                    radius=random.uniform(2.0, 4.2),
                    color=col,
                    life=life,
                    max_life=life,
                    gravity=340.0,
                )
            )

    def emit_dust(self, x: float, y: float, count: int = 4) -> None:
        for _ in range(count):
            col = random.choice([(135, 105, 65), (110, 88, 52), (155, 125, 80)])
            life = random.uniform(0.22, 0.48)
            self.particles.append(
                Particle(
                    x=x + random.uniform(-18, 18),
                    y=y + random.uniform(-4, 6),
                    vx=random.uniform(-75, 75),
                    vy=random.uniform(-85, -20),
                    radius=random.uniform(4.0, 8.5),
                    color=col,
                    life=life,
                    max_life=life,
                    gravity=80.0,
                )
            )

    def emit_nitro(self, x: float, y: float, count: int = 4) -> None:
        for _ in range(count):
            col = random.choice([(80, 220, 255), (160, 245, 255), (255, 255, 255), (45, 140, 255)])
            life = random.uniform(0.10, 0.22)
            self.particles.append(
                Particle(
                    x=x + random.uniform(-6, 6),
                    y=y + random.uniform(-3, 5),
                    vx=random.uniform(-35, 35),
                    vy=random.uniform(40, 140),
                    radius=random.uniform(2.5, 5.5),
                    color=col,
                    life=life,
                    max_life=life,
                    gravity=0.0,
                )
            )

    def emit_crash(self, x: float, y: float) -> None:
        self.emit_sparks(x, y, count=22, spread=280.0)
        for _ in range(14):
            col = random.choice([(70, 70, 80), (115, 115, 125), (235, 85, 30)])
            life = random.uniform(0.35, 0.75)
            self.particles.append(
                Particle(
                    x=x + random.uniform(-16, 16),
                    y=y + random.uniform(-12, 8),
                    vx=random.uniform(-220, 220),
                    vy=random.uniform(-260, -40),
                    radius=random.uniform(4.5, 9.5),
                    color=col,
                    life=life,
                    max_life=life,
                    gravity=220.0,
                )
            )

    def add_popup(self, text: str, x: float, y: float, color: Color = (255, 235, 80), life: float = 1.15) -> None:
        self.popups.append(Popup(text=text, x=x, y=y, vy=-58.0, color=color, life=life, max_life=life))

    def step(self, dt: float) -> None:
        alive_p: list[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life > 0:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vy += p.gravity * dt
                alive_p.append(p)
        self.particles = alive_p[-240:]

        alive_pop: list[Popup] = []
        for pop in self.popups:
            pop.life -= dt
            if pop.life > 0:
                pop.y += pop.vy * dt
                alive_pop.append(pop)
        self.popups = alive_pop[-18:]


class Player:
    """Player motorcycle state, physics, combat, and race stats."""

    def __init__(self, bike: BikeSpec | None = None) -> None:
        self.bike: BikeSpec = bike or BIKES[0]
        self.reset()

    def reset(self, bike: BikeSpec | None = None) -> None:
        if bike is not None:
            self.bike = bike
        self.z: float = 2000.0
        self.x: float = 0.28
        self.speed: float = 0.0
        self.rpm: float = 0.12
        self.gear: int = 1
        self.lean: float = 0.0
        self.bob: float = 0.0
        self.wheel_angle: float = 0.0

        self.nitro: float = 100.0
        self.nitro_active: bool = False
        self.wheelie: float = 0.0
        self.braking: bool = False
        self.offroad: bool = False

        self.health: float = 100.0
        self.bike_hp: float = 100.0
        self.weapon: str = "fist"

        # Combat
        self.attack_side: int = 0  # -1 left, +1 right
        self.attack_type: str = ""  # "punch", "kick", "club", "chain"
        self.attack_timer: float = 0.0
        self.attack_cooldown: float = 0.0
        self.hit_applied: bool = False

        # Recovery / outcome
        self.wipeout_timer: float = 0.0
        self.invuln_timer: float = 0.0
        self.score: float = 0.0
        self.knockdowns: int = 0
        self.near_misses: int = 0
        self.top_kmh: int = 0
        self.combo: int = 0
        self.combo_timer: float = 0.0

        self.finished: bool = False
        self.finish_time: float = 0.0
        self.busted: bool = False
        self.wrecked: bool = False

        self.last_position: int = 1
        self.overtakes: int = 0

    def start_attack(self, side: int, kind: str) -> bool:
        if self.wipeout_timer > 0.0 or self.attack_cooldown > 0.0 or self.attack_timer > 0.0:
            return False
        self.attack_side = -1 if side < 0 else 1
        if kind == "kick":
            self.attack_type = "kick"
        else:
            self.attack_type = self.weapon if self.weapon in WEAPON_STATS else "fist"
        self.attack_timer = 0.24
        self.attack_cooldown = 0.34
        self.hit_applied = False
        return True

    def trigger_wipeout(self, duration: float = 1.6, bike_dmg: float = 18.0, hp_dmg: float = 14.0) -> None:
        if self.invuln_timer > 0.0 or self.wipeout_timer > 0.0:
            return
        self.wipeout_timer = duration
        self.invuln_timer = duration + 1.4
        self.speed *= 0.22
        self.nitro_active = False
        self.attack_timer = 0.0
        armor = max(0.5, self.bike.armor)
        self.bike_hp = max(0.0, self.bike_hp - bike_dmg / armor)
        self.health = max(0.0, self.health - hp_dmg / armor)
        self.combo = 0
        self.combo_timer = 0.0
        if self.health <= 0.0 or self.bike_hp <= 0.0:
            self.wrecked = True

    def update(
        self,
        dt: float,
        track: Track,
        accel_in: bool,
        brake_in: bool,
        steer_in: int,
        nitro_in: bool,
    ) -> None:
        # Decay timers
        if self.attack_cooldown > 0.0:
            self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        if self.attack_timer > 0.0:
            self.attack_timer = max(0.0, self.attack_timer - dt)
        if self.invuln_timer > 0.0:
            self.invuln_timer = max(0.0, self.invuln_timer - dt)
        if self.combo_timer > 0.0:
            self.combo_timer = max(0.0, self.combo_timer - dt)
            if self.combo_timer == 0.0:
                self.combo = 0

        seg = track.get_segment(self.z)

        # Wipeout slide & recovery
        if self.wipeout_timer > 0.0:
            self.wipeout_timer = max(0.0, self.wipeout_timer - dt)
            self.speed = max(0.0, self.speed - 950.0 * dt)
            self.z += self.speed * dt
            self.x += (0.0 - self.x) * min(1.0, dt * 1.8)
            self.lean = math.sin(self.wipeout_timer * 14.0) * 1.3
            self.braking = False
            self.nitro_active = False
            self.wheelie = max(0.0, self.wheelie - dt * 5.0)
            return

        # Nitro state
        self.nitro_active = bool(nitro_in and accel_in and self.nitro > 2.0 and self.speed > 450.0)
        if self.nitro_active:
            self.nitro = max(0.0, self.nitro - 26.0 * dt)
        else:
            self.nitro = min(100.0, self.nitro + 3.2 * dt)

        top = self.bike.nitro_speed if self.nitro_active else self.bike.top_speed
        accel = self.bike.accel * (1.55 if self.nitro_active else 1.0)
        self.braking = bool(brake_in and self.speed > 20.0)

        if accel_in:
            # Stronger low-end torque, tapering smoothly near top speed
            torque = 1.15 - 0.45 * min(1.0, self.speed / max(1.0, top))
            self.speed = min(top, self.speed + accel * torque * dt)
        elif brake_in:
            self.speed = max(0.0, self.speed - 2400.0 * dt)
        else:
            self.speed = max(0.0, self.speed - 520.0 * dt)

        # Smooth excess speed back down after nitro ends
        if not self.nitro_active and self.speed > self.bike.top_speed:
            self.speed = max(self.bike.top_speed, self.speed - 780.0 * dt)

        sr = self.speed / max(1.0, self.bike.top_speed)

        # Steering & centrifugal drift
        steer_rate = 1.75 * self.bike.handling * (0.25 + 0.85 * min(1.15, sr))
        self.x += steer_in * steer_rate * dt
        self.x -= seg.curve * sr * sr * CENTRIFUGAL * dt
        self.x = max(-1.55, min(1.55, self.x))

        # Off-road drag when outside asphalt (|x| > 1.0)
        self.offroad = abs(self.x) > 1.02
        if self.offroad and self.speed > 900.0:
            self.speed = max(900.0, self.speed - 1450.0 * dt)

        # Visual lean, suspension bob, wheelie, wheel rotation
        target_lean = steer_in * min(1.0, 0.35 + sr * 0.65)
        self.lean += (target_lean - self.lean) * min(1.0, dt * 11.0)

        target_wheelie = 1.0 if (self.nitro_active and sr > 0.7) else 0.0
        self.wheelie += (target_wheelie - self.wheelie) * min(1.0, dt * 8.0)

        self.bob += self.speed * dt * 0.025
        self.wheel_angle = (self.wheel_angle + self.speed * dt * 0.015) % (2.0 * math.pi)

        # Gear & RPM calculation (6 gears)
        norm_spd = min(1.2, self.speed / max(1.0, self.bike.top_speed))
        self.gear = max(1, min(6, int(norm_spd * 5.2) + 1))
        gear_low = (self.gear - 1) / 6.0
        gear_span = 1.0 / 6.0
        local_rpm = (norm_spd - gear_low) / gear_span
        self.rpm = max(0.18, min(1.0, 0.25 + local_rpm * 0.72 + (0.12 if self.nitro_active else 0.0)))

        # Advance along track & award monotonic distance score
        dz = self.speed * dt
        self.z += dz
        if not self.finished:
            self.score += (dz / 100.0) * (1.0 + sr * 1.4 + (0.6 if self.nitro_active else 0.0))

        kmh = speed_to_kmh(self.speed)
        if kmh > self.top_kmh:
            self.top_kmh = kmh


class Rival:
    """AI rival biker with lane weaving, cornering, and melee combat."""

    def __init__(
        self,
        name: str,
        z: float,
        x: float,
        body_color: Color,
        accent_color: Color,
        skill: float,
        aggression: float,
        weapon: str,
        base_top_speed: float,
    ) -> None:
        self.name = name
        self.z = z
        self.x = x
        self.body_color = body_color
        self.accent_color = accent_color
        self.skill = skill
        self.aggression = aggression
        self.weapon = weapon
        self.base_top_speed = base_top_speed

        self.speed: float = base_top_speed * 0.65
        self.target_x: float = x
        self.lean: float = 0.0
        self.wheel_angle: float = random.uniform(0.0, 6.28)
        self.health: float = 100.0
        self.wipeout_timer: float = 0.0
        self.attack_timer: float = 0.0
        self.attack_side: int = 0
        self.attack_cooldown: float = random.uniform(0.6, 1.8)
        self.telegraph_timer: float = 0.0
        self.hit_applied: bool = False
        self.lane_timer: float = random.uniform(0.6, 2.2)

    def update(
        self,
        dt: float,
        track: Track,
        player: Player,
        traffic: list[TrafficVehicle],
        particles: ParticleSystem,
        audio: SoundEngine,
    ) -> None:
        if self.attack_cooldown > 0.0:
            self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        if self.attack_timer > 0.0:
            self.attack_timer = max(0.0, self.attack_timer - dt)

        if self.wipeout_timer > 0.0:
            self.wipeout_timer = max(0.0, self.wipeout_timer - dt)
            self.speed = max(0.0, self.speed - 950.0 * dt)
            self.z += self.speed * dt
            self.lean = math.sin(self.wipeout_timer * 15.0) * 1.4
            if self.wipeout_timer == 0.0:
                self.health = 100.0
            return

        # Rubber-band gently so pack stays competitive
        dz_player = self.z - player.z
        desired = self.base_top_speed * self.skill
        if dz_player > 16000.0:
            desired *= 0.86
        elif dz_player < -12000.0:
            desired *= 1.14
        elif abs(dz_player) < 2500.0 and player.speed > 1200.0:
            desired = max(desired, player.speed * (0.91 + 0.08 * self.skill))

        # Avoid traffic ahead
        seg = track.get_segment(self.z)
        avoid_x = 0.0
        for car in traffic:
            dz = car.z - self.z
            if 0.0 < dz < 1600.0 and abs(car.x - self.x) < 0.42:
                desired *= 0.78
                avoid_x = -0.55 if car.x >= self.x else 0.55
                break

        self.lane_timer -= dt
        if self.lane_timer <= 0.0:
            self.lane_timer = random.uniform(1.0, 2.8)
            self.target_x = random.uniform(-0.78, 0.78)

        # If close alongside player and aggressive, drift in to brawl
        close_to_player = abs(dz_player) < 240.0 and player.wipeout_timer <= 0.0
        if close_to_player and self.aggression > 0.55 and abs(player.x - self.x) < 0.55:
            side_offset = -0.22 if self.x < player.x else 0.22
            self.target_x = max(-0.85, min(0.85, player.x + side_offset))

        goal_x = max(-0.85, min(0.85, self.target_x + avoid_x))
        self.speed += (desired - self.speed) * min(1.0, dt * 1.8)
        prev_x = self.x
        self.x += (goal_x - self.x) * min(1.0, dt * 2.4)
        self.x = max(-0.92, min(0.92, self.x - seg.curve * 0.05 * dt))

        vx = (self.x - prev_x) / max(0.001, dt)
        self.lean += (max(-0.9, min(0.9, vx * 0.55)) - self.lean) * min(1.0, dt * 9.0)
        self.z += self.speed * dt
        self.wheel_angle = (self.wheel_angle + self.speed * dt * 0.015) % (2.0 * math.pi)

        # Telegraph and strike player when riding side-by-side
        if close_to_player and abs(player.x - self.x) < 0.28 and player.invuln_timer <= 0.0:
            if self.telegraph_timer > 0.0:
                self.telegraph_timer -= dt
                if self.telegraph_timer <= 0.0:
                    self.attack_side = 1 if player.x >= self.x else -1
                    self.attack_timer = 0.24
                    self.attack_cooldown = random.uniform(1.1, 2.2)
                    self.hit_applied = False
            elif self.attack_cooldown <= 0.0 and self.attack_timer <= 0.0:
                if random.random() < self.aggression * 0.8:
                    self.telegraph_timer = 0.30
                else:
                    self.attack_cooldown = 0.9

        if self.attack_timer > 0.0 and not self.hit_applied and self.attack_timer < 0.14:
            self.hit_applied = True
            if abs(self.z - player.z) < 220.0 and abs(self.x - player.x) < 0.30 and player.invuln_timer <= 0.0:
                wstat = WEAPON_STATS.get(self.weapon, WEAPON_STATS["fist"])
                dmg = float(wstat["damage"]) * 0.55 / max(0.6, player.bike.armor)
                player.health = max(0.0, player.health - dmg)
                push = -0.22 if self.x >= player.x else 0.22
                player.x = max(-1.35, min(1.35, player.x + push))
                particles.emit_sparks(512 + player.lean * 45, 520, count=7)
                audio.play("punch" if self.weapon == "fist" else f"{self.weapon}_hit", 0.65)
                if player.health <= 0.0:
                    player.trigger_wipeout(1.8, bike_dmg=10.0, hp_dmg=0.0)
                    particles.add_popup("KNOCKED DOWN!", 512, 410, (255, 80, 80))


class TrafficVehicle:
    """Oncoming, same-direction traffic cars/trucks and police interceptors."""

    def __init__(
        self,
        kind: str,
        z: float,
        x: float,
        speed: float,
        color: Color,
        oncoming: bool = False,
    ) -> None:
        self.kind = kind  # sedan, sports, van, truck, police
        self.z = z
        self.x = x
        self.speed = speed
        self.color = color
        self.oncoming = oncoming
        self.near_missed = False
        self.siren_active = False
        self.flash_phase = random.uniform(0.0, 6.28)
        self.width_norm = 0.26 if kind == "truck" else 0.22

    def update(self, dt: float, track: Track, player: Player, cop_aggr: float) -> None:
        self.flash_phase = (self.flash_phase + dt * 11.0) % (2.0 * math.pi)
        if self.kind == "police":
            dist = abs(self.z - player.z)
            speeding = speed_to_kmh(player.speed) > 155 or player.attack_timer > 0.0
            if dist < 8500.0 and speeding and not player.finished:
                self.siren_active = True
                # Police cruiser accelerates to match & intercept player
                target_spd = min(player.bike.top_speed * (0.90 + 0.14 * cop_aggr), player.speed + 240.0)
                self.speed += (target_spd - self.speed) * min(1.0, dt * 1.6)
                if abs(self.z - player.z) < 2600.0:
                    self.x += (player.x - self.x) * min(1.0, dt * (0.45 + 0.5 * cop_aggr))
                    self.x = max(-0.85, min(0.85, self.x))
            else:
                self.siren_active = False
                self.speed += (1450.0 - self.speed) * min(1.0, dt * 1.2)
            self.z += self.speed * dt
            if self.z > track.total_z - SEG_L * 20:
                self.z = 3000.0
            return

        if self.oncoming:
            self.z -= self.speed * dt
            if self.z < 1200.0:
                self.z = track.finish_z - random.uniform(1000.0, 8000.0)
                self.near_missed = False
        else:
            self.z += self.speed * dt
            if self.z > track.finish_z - 600.0:
                self.z = random.uniform(2200.0, 9000.0)
                self.near_missed = False


def resolve_combat_and_collisions(
    player: Player,
    rivals: list[Rival],
    traffic: list[TrafficVehicle],
    track: Track,
    particles: ParticleSystem,
    audio: SoundEngine,
    screen_shake: list[float],
) -> None:
    """Resolve player melee hits, biker-to-biker bumps, traffic crashes, and near misses."""
    # 1. Player attack window
    if player.attack_timer > 0.0 and not player.hit_applied and player.attack_timer < 0.16:
        player.hit_applied = True
        is_kick = player.attack_type == "kick"
        wstat = WEAPON_STATS.get(player.weapon, WEAPON_STATS["fist"])
        reach = 0.29 if is_kick else float(wstat["reach"])
        dmg = 22.0 if is_kick else float(wstat["damage"])
        push = 0.36 if is_kick else float(wstat["push"])

        hit_any = False
        for rival in rivals:
            if rival.wipeout_timer > 0.0:
                continue
            dz = rival.z - player.z
            dx = rival.x - player.x
            if abs(dz) < 250.0 and (dx * player.attack_side) > -0.04 and abs(dx) < reach:
                hit_any = True
                rival.health -= dmg
                rival.x = max(-0.92, min(0.92, rival.x + player.attack_side * push))
                rival.speed *= 0.88
                particles.emit_sparks(512 + dx * 220, 505, count=11)
                if rival.health <= 0.0:
                    rival.wipeout_timer = 2.6
                    rival.health = 0.0
                    player.knockdowns += 1
                    player.combo += 1
                    player.combo_timer = 4.5
                    bonus = 500 * player.combo
                    player.score += bonus
                    player.nitro = min(100.0, player.nitro + 28.0)
                    # Steal superior weapon
                    rank = {"fist": 0, "club": 1, "chain": 2}
                    if rank.get(rival.weapon, 0) > rank.get(player.weapon, 0):
                        player.weapon = rival.weapon
                        particles.add_popup(
                            f"KO {rival.name}! +{bonus} [{WEAPON_STATS[rival.weapon]['label']}]",
                            512,
                            370,
                            (95, 255, 160),
                            1.5,
                        )
                        audio.play("pickup", 0.85)
                    else:
                        particles.add_popup(f"KO {rival.name}! +{bonus}", 512, 370, (255, 220, 60), 1.4)
                    audio.play("crash", 0.7)
                    screen_shake[0] = max(screen_shake[0], 0.25)
                else:
                    player.score += 120
                    particles.add_popup(f"SMASH! -{int(dmg)}", 512 + dx * 180, 420, (255, 190, 60), 0.9)
                break

        if hit_any:
            snd = "kick" if is_kick else ("punch" if player.attack_type == "fist" else f"{player.attack_type}_hit")
            audio.play(snd, 0.8)
            screen_shake[0] = max(screen_shake[0], 0.12)
        else:
            audio.play("swing", 0.5)

    # 2. Traffic & police collisions + near misses
    if player.wipeout_timer <= 0.0 and not player.finished:
        for car in traffic:
            dz = car.z - player.z
            dx = abs(car.x - player.x)

            # Near-miss reward when blazing past traffic
            if (
                not car.near_missed
                and -180.0 < dz < 40.0
                and car.width_norm * 0.82 <= dx < car.width_norm + 0.18
                and speed_to_kmh(player.speed) >= 130
            ):
                car.near_missed = True
                player.near_misses += 1
                player.combo += 1
                player.combo_timer = 4.0
                bonus = 150 * min(5, player.combo)
                player.score += bonus
                player.nitro = min(100.0, player.nitro + 12.0)
                particles.add_popup(f"NEAR MISS +{bonus}", 512, 430, (90, 235, 255), 0.95)
                audio.play("overtake", 0.55)

            # Direct collision
            if abs(dz) < 175.0 and dx < car.width_norm * 0.82 and player.invuln_timer <= 0.0:
                if car.kind == "police" and car.siren_active:
                    player.trigger_wipeout(2.0, bike_dmg=22.0, hp_dmg=20.0)
                    player.busted = True
                    player.wrecked = True
                    particles.add_popup("BUSTED BY HIGHWAY PATROL!", 512, 360, (255, 70, 90), 1.8)
                else:
                    player.trigger_wipeout(1.5, bike_dmg=22.0, hp_dmg=16.0)
                    particles.add_popup("WIPEOUT!", 512, 380, (255, 90, 60), 1.3)
                particles.emit_crash(512 + player.lean * 45, 535)
                audio.play("crash", 0.9)
                screen_shake[0] = max(screen_shake[0], 0.45)
                break

    # 3. Gentle rival bump separation
    if player.wipeout_timer <= 0.0 and player.invuln_timer <= 0.0:
        for rival in rivals:
            if rival.wipeout_timer > 0.0:
                continue
            if abs(rival.z - player.z) < 120.0 and abs(rival.x - player.x) < 0.14:
                push = -0.14 if player.x < rival.x else 0.14
                player.x = max(-1.3, min(1.3, player.x + push * 0.5))
                rival.x = max(-0.92, min(0.92, rival.x - push * 0.5))
                player.speed *= 0.985
                particles.emit_sparks(512, 530, count=4, spread=120.0)

    # 4. Finish check
    if not player.finished and player.z >= track.finish_z:
        player.finished = True
        audio.play("victory", 0.85)


def compute_race_standings(player: Player, rivals: list[Rival]) -> tuple[int, int]:
    """Return (player_rank_1_based, total_racers)."""
    ahead = sum(1 for r in rivals if r.z > player.z)
    return ahead + 1, len(rivals) + 1


def spawn_rivals_and_traffic(track: Track) -> tuple[list[Rival], list[TrafficVehicle]]:
    """Create rival grid and traffic/police cars tailored to the TrackSpec."""
    rng = random.Random(hash(track.spec.id) ^ 0xA5A5)
    rivals: list[Rival] = []
    n_rivals = track.spec.n_rivals
    roster = RIVAL_ROSTER[:n_rivals]
    base_top = 2950.0 + (120.0 if track.spec.difficulty in ("Hard", "Extreme") else 0.0)

    for idx, prof in enumerate(roster):
        z = 2600.0 + idx * 520.0 + rng.uniform(0.0, 260.0)
        lane = -0.58 + (idx % 4) * 0.38 + rng.uniform(-0.08, 0.08)
        rivals.append(
            Rival(
                name=prof.name,
                z=z,
                x=max(-0.8, min(0.8, lane)),
                body_color=prof.body_color,
                accent_color=prof.accent_color,
                skill=prof.skill,
                aggression=prof.aggression,
                weapon=prof.weapon,
                base_top_speed=base_top,
            )
        )

    traffic: list[TrafficVehicle] = []
    n_cars = int(38 * track.spec.traffic_density)
    car_colors = [
        (210, 48, 52),
        (42, 130, 215),
        (235, 195, 45),
        (225, 228, 235),
        (48, 175, 110),
        (155, 85, 205),
        (230, 120, 40),
    ]
    kinds = ["sedan", "sports", "van", "truck"]

    for i in range(n_cars):
        z = rng.uniform(6500.0, max(12000.0, track.finish_z - 3000.0))
        oncoming = (i % 3 == 0)
        if oncoming:
            x = rng.choice([-0.68, -0.32])
            spd = rng.uniform(1100.0, 1650.0)
        else:
            x = rng.choice([0.30, 0.68])
            spd = rng.uniform(950.0, 1550.0)
        kind = rng.choice(kinds)
        traffic.append(
            TrafficVehicle(
                kind=kind,
                z=z,
                x=x,
                speed=spd,
                color=rng.choice(car_colors),
                oncoming=oncoming,
            )
        )

    # Police interceptors
    n_cops = 2 if track.spec.cop_aggressiveness < 0.7 else 3
    for c in range(n_cops):
        cz = track.finish_z * (0.28 + c * 0.28)
        traffic.append(
            TrafficVehicle(
                kind="police",
                z=cz,
                x=0.65 if c % 2 == 0 else -0.65,
                speed=1400.0,
                color=(28, 32, 48),
                oncoming=False,
            )
        )

    return rivals, traffic
