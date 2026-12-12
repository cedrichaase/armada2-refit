---
layers: [root]
bump: minor
games: [armada2]
status: none
---

### Added
- `a2env.py` finds `A2_GAME` and `A2_PREFIX` where Heroic records the game (`heroic_install()`: its GOG and sideloaded installs and `GamesConfig/<app>.json`'s prefix, by the descriptor's `install.heroic` app names) before the descriptor's default folder names; the environment and the config file still win
