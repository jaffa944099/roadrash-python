"""Procedural retro audio synthesis and mixer wrapper for Road Rash 3D."""
from __future__ import annotations

import array
import math
import random
from typing import Optional

import pygame

SAMPLE_RATE = 22050


def _clamp16(val: float) -> int:
    iv = int(val)
    if iv > 32767:
        return 32767
    if iv < -32768:
        return -32768
    return iv


def _make_sound(samples: list[int]) -> pygame.mixer.Sound:
    buf = array.array("h", samples)
    return pygame.mixer.Sound(buffer=buf)


def _synth_engine_loop(freq: float, duration: float = 0.16, grit: float = 0.45) -> list[int]:
    """Generate a seamless looping multi-harmonic engine tone."""
    n = max(64, int(SAMPLE_RATE * duration))
    # Snap cycles to exact integer for click-free looping
    cycles = max(1, round(freq * duration))
    actual_freq = cycles / duration
    out: list[int] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = (t * actual_freq) % 1.0
        saw = 2.0 * p - 1.0
        sub = math.sin(2.0 * math.pi * actual_freq * 0.5 * t)
        pulse = 1.0 if p < 0.35 else -1.0
        val = (1.0 - grit) * saw * 0.55 + grit * pulse * 0.35 + sub * 0.38
        out.append(_clamp16(val * 10500))
    return out


def _synth_music_loop() -> list[int]:
    """Generate a short driving synthwave bass/arp loop (~3.2s)."""
    bpm = 135.0
    step_dur = 60.0 / bpm / 4.0  # 16th note (~0.111s)
    # 32 steps = 2 bars
    bass_notes = [
        55.0, 55.0, 110.0, 55.0, 55.0, 55.0, 110.0, 55.0,
        49.0, 49.0, 98.0, 49.0, 65.4, 65.4, 130.8, 65.4,
        43.65, 43.65, 87.3, 43.65, 43.65, 43.65, 87.3, 43.65,
        49.0, 49.0, 98.0, 49.0, 61.74, 61.74, 123.5, 98.0,
    ]
    arp_notes = [
        220.0, 261.6, 329.6, 440.0, 329.6, 261.6, 220.0, 329.6,
        196.0, 246.9, 293.7, 392.0, 261.6, 329.6, 392.0, 523.3,
        174.6, 220.0, 261.6, 349.2, 261.6, 220.0, 174.6, 261.6,
        196.0, 246.9, 293.7, 392.0, 246.9, 293.7, 392.0, 493.9,
    ]
    step_n = int(SAMPLE_RATE * step_dur)
    out: list[int] = []
    for idx in range(len(bass_notes)):
        bf = bass_notes[idx]
        af = arp_notes[idx]
        has_kick = (idx % 4 == 0)
        has_snare = (idx % 8 == 4)
        for j in range(step_n):
            t = j / SAMPLE_RATE
            local = j / step_n
            # Bass saw + sine
            bp = (t * bf) % 1.0
            bass = (2.0 * bp - 1.0) * 0.45 + math.sin(2.0 * math.pi * bf * t) * 0.4
            b_env = math.exp(-local * 3.2)
            # Arp triangle
            ap = (t * af) % 1.0
            arp = (4.0 * abs(ap - 0.5) - 1.0) * 0.25 * math.exp(-local * 4.5)
            # Kick / snare percussion
            drum = 0.0
            if has_kick and local < 0.55:
                kf = 125.0 * math.exp(-local * 14.0) + 42.0
                drum += math.sin(2.0 * math.pi * kf * t) * math.exp(-local * 8.0) * 0.75
            if has_snare and local < 0.4:
                drum += (random.uniform(-1.0, 1.0) * 0.55) * math.exp(-local * 12.0)
            mix = (bass * b_env + arp + drum) * 6200.0
            out.append(_clamp16(mix))
    return out


def _synth_sweep(
    f0: float, f1: float, duration: float, amp: float = 13000.0, noise: float = 0.0, square: bool = False
) -> list[int]:
    n = max(16, int(SAMPLE_RATE * duration))
    phase = 0.0
    out: list[int] = []
    for i in range(n):
        u = i / n
        freq = f0 + (f1 - f0) * u
        phase += freq / SAMPLE_RATE
        p = phase % 1.0
        tone = (1.0 if p < 0.5 else -1.0) if square else math.sin(2.0 * math.pi * p)
        if noise > 0.0:
            tone = tone * (1.0 - noise) + random.uniform(-1.0, 1.0) * noise
        env = math.sin(math.pi * min(1.0, u * 6.0)) if u < 0.15 else (1.0 - u) ** 1.4
        out.append(_clamp16(tone * env * amp))
    return out


def _synth_crash() -> list[int]:
    n = int(SAMPLE_RATE * 0.48)
    out: list[int] = []
    lp = 0.0
    for i in range(n):
        u = i / n
        raw = random.uniform(-1.0, 1.0)
        lp = lp * 0.65 + raw * 0.35
        thump = math.sin(2.0 * math.pi * (95.0 * (1.0 - u * 0.6)) * (i / SAMPLE_RATE)) * 0.65
        env = (1.0 - u) ** 1.6
        out.append(_clamp16((lp * 0.85 + thump) * env * 19000.0))
    return out


def _synth_siren() -> list[int]:
    n = int(SAMPLE_RATE * 0.52)
    out: list[int] = []
    phase = 0.0
    for i in range(n):
        u = i / n
        freq = 640.0 + 300.0 * math.sin(2.0 * math.pi * u)
        phase += freq / SAMPLE_RATE
        val = math.sin(2.0 * math.pi * phase) * 0.6 + (1.0 if (phase % 1.0) < 0.5 else -1.0) * 0.25
        env = min(1.0, u * 8.0) * min(1.0, (1.0 - u) * 8.0)
        out.append(_clamp16(val * env * 9000.0))
    return out


def _synth_fanfare() -> list[int]:
    notes = [(523.25, 0.10), (659.25, 0.10), (783.99, 0.11), (1046.5, 0.28)]
    out: list[int] = []
    for freq, dur in notes:
        n = int(SAMPLE_RATE * dur)
        for i in range(n):
            u = i / n
            t = i / SAMPLE_RATE
            val = (
                math.sin(2.0 * math.pi * freq * t) * 0.6
                + math.sin(4.0 * math.pi * freq * t) * 0.25
                + ((2.0 * ((t * freq) % 1.0)) - 1.0) * 0.15
            )
            env = min(1.0, u * 12.0) * ((1.0 - u) ** 0.7)
            out.append(_clamp16(val * env * 12000.0))
    return out


class SoundEngine:
    """Manages procedural SFX, multi-band engine audio, and synthwave BGM."""

    def __init__(self, enabled: bool = True) -> None:
        self.available = False
        self.muted = not enabled
        self._engine_running = False
        self._music_running = False
        self._sfx: dict[str, pygame.mixer.Sound] = {}
        self._ch_low: Optional[pygame.mixer.Channel] = None
        self._ch_mid: Optional[pygame.mixer.Channel] = None
        self._ch_high: Optional[pygame.mixer.Channel] = None
        self._ch_music: Optional[pygame.mixer.Channel] = None
        self._engine_sounds: dict[str, pygame.mixer.Sound] = {}
        self._music_sound: Optional[pygame.mixer.Sound] = None

        if not enabled:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1, buffer=512)
            pygame.mixer.set_num_channels(16)
            self._build_sounds()
            self.available = True
        except Exception:
            self.available = False

    def _build_sounds(self) -> None:
        # Engine RPM layers
        self._engine_sounds = {
            "low": _make_sound(_synth_engine_loop(58.0, 0.16, 0.35)),
            "mid": _make_sound(_synth_engine_loop(118.0, 0.14, 0.50)),
            "high": _make_sound(_synth_engine_loop(196.0, 0.12, 0.65)),
        }
        self._music_sound = _make_sound(_synth_music_loop())

        # SFX
        self._sfx = {
            "punch": _make_sound(_synth_sweep(260.0, 90.0, 0.11, 15000.0, noise=0.55)),
            "kick": _make_sound(_synth_sweep(190.0, 65.0, 0.15, 17500.0, noise=0.45)),
            "club_hit": _make_sound(_synth_sweep(340.0, 110.0, 0.14, 17000.0, noise=0.35, square=True)),
            "chain_hit": _make_sound(_synth_sweep(980.0, 320.0, 0.18, 15000.0, noise=0.45, square=True)),
            "swing": _make_sound(_synth_sweep(420.0, 180.0, 0.08, 8000.0, noise=0.7)),
            "crash": _make_sound(_synth_crash()),
            "nitro": _make_sound(_synth_sweep(180.0, 760.0, 0.25, 13000.0, noise=0.35)),
            "overtake": _make_sound(_synth_sweep(520.0, 880.0, 0.11, 10000.0)),
            "pickup": _make_sound(_synth_sweep(440.0, 1100.0, 0.16, 12000.0)),
            "beep": _make_sound(_synth_sweep(520.0, 520.0, 0.12, 11500.0, square=True)),
            "go": _make_sound(_synth_sweep(880.0, 1046.0, 0.25, 13500.0, square=True)),
            "siren": _make_sound(_synth_siren()),
            "victory": _make_sound(_synth_fanfare()),
            "menu_move": _make_sound(_synth_sweep(480.0, 620.0, 0.05, 8500.0)),
            "menu_select": _make_sound(_synth_sweep(520.0, 920.0, 0.10, 11000.0)),
        }

        self._ch_low = pygame.mixer.Channel(0)
        self._ch_mid = pygame.mixer.Channel(1)
        self._ch_high = pygame.mixer.Channel(2)
        self._ch_music = pygame.mixer.Channel(3)
        pygame.mixer.set_reserved(4)

    def play(self, name: str, volume: float = 0.75) -> None:
        if not self.available or self.muted:
            return
        snd = self._sfx.get(name)
        if snd is not None:
            snd.set_volume(max(0.0, min(1.0, volume)))
            snd.play()

    def start_music(self) -> None:
        if not self.available or self.muted or self._music_running:
            return
        if self._ch_music and self._music_sound:
            self._ch_music.set_volume(0.28)
            self._ch_music.play(self._music_sound, loops=-1)
            self._music_running = True

    def stop_music(self) -> None:
        if self._ch_music:
            self._ch_music.stop()
        self._music_running = False

    def update_engine(self, active: bool, speed_ratio: float, nitro: bool = False) -> None:
        if not self.available or self.muted or not active:
            self.stop_engine()
            return

        if not self._engine_running:
            if self._ch_low and self._ch_mid and self._ch_high:
                self._ch_low.play(self._engine_sounds["low"], loops=-1)
                self._ch_mid.play(self._engine_sounds["mid"], loops=-1)
                self._ch_high.play(self._engine_sounds["high"], loops=-1)
                self._engine_running = True

        sr = max(0.0, min(1.35, speed_ratio + (0.25 if nitro else 0.0)))
        low_v = max(0.06, 0.34 - sr * 0.20)
        mid_v = max(0.0, min(0.36, (sr - 0.15) * 0.48)) if sr > 0.15 else 0.03
        high_v = max(0.0, min(0.38, (sr - 0.55) * 0.60)) if sr > 0.55 else 0.0

        if self._ch_low:
            self._ch_low.set_volume(low_v)
        if self._ch_mid:
            self._ch_mid.set_volume(mid_v)
        if self._ch_high:
            self._ch_high.set_volume(high_v)

    def stop_engine(self) -> None:
        if not self._engine_running:
            return
        for ch in (self._ch_low, self._ch_mid, self._ch_high):
            if ch:
                ch.stop()
        self._engine_running = False

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.muted:
            self.stop_engine()
            self.stop_music()
        else:
            self.start_music()
        return self.muted
