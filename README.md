# Road Rash 3D (Python)

A retro pseudo-3D motorcycle combat racer inspired by the classic *Road Rash*, built in Python and Pygame.

## Features
- **Authentic Lou's Pseudo-3D Engine**: Smooth cosine-eased hills, sweeping curves, hill-crest occlusion clipping, centrifugal cornering drift, and speed-reactive FOV.
- **4 Scenic Tracks**:
  1. **Pacific Coast** — Sunlit coastal highway with palm trees & ocean breeze
  2. **Sierra Canyon** — Golden desert sunset, red mesas & sweeping canyon bends
  3. **Redwood Run** — Misty twilight pines, technical S-curves & steep crests
  4. **Neon Expressway** — Midnight synthwave city, neon arches & ruthless highway cops
- **3 Selectable Superbikes**: *Interceptor 600*, *Diablo 1000*, and *Viper Streetfighter*, each with distinct top speed, acceleration, handling, and armor.
- **Highway Brawler Combat**: Punch, kick, and steal Clubs & Chains by knocking out rival racers.
- **Traffic, Highway Patrol & Near Misses**: Dodge multi-lane oncoming/same-direction vehicles, outrun pursuing police cruisers, and weave close at 130+ km/h for near-miss combos and Nitro refills.
- **Classic Road Rash HUD & Procedural Audio**: Dual rear-view mirrors, 6-gear tachometer, track progress bar, persistent track high scores, and synthesized engine, SFX, and synthwave BGM.

## Setup & Usage
```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

Run Road Rash 3D directly:
```bash
./run.sh
```
Or open the Game Launcher (requires `tkinter`):
```bash
./run.sh --launcher
```

## Controls
| Action | Keys |
| --- | --- |
| Accelerate / Brake | `UP` / `DOWN` or `W` / `S` |
| Steer Left / Right | `LEFT` / `RIGHT` or `A` / `D` |
| Nitro Boost | `SPACE` or `Left Shift` |
| Left Punch / Weapon | `Z` or `Q` |
| Right Punch / Weapon | `X` or `E` |
| Kick | `C` or `F` |
| Pause / Back | `P` or `ESC` |
| Mute / Unmute Audio | `M` |
