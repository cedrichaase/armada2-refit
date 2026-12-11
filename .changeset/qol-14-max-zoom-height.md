---
layers: [qol]
bump: minor
games: [armada2]
status: Confirmed in game 2026-12-02
---

### Added
- QOL-14: the RTS camera can zoom out further (`MaxZoomHeight=`, default 0: the file's `OVERVIEW_MAX_HEIGHT`, stock 2200; 1000 to 20000 sets it, live on the Refit screen). The height is stored in memory over the parsed value (hook `qol.max_zoom`, the store in `RTS_Configure`), so `RTS_CFG.h` stays stock and network games still accept the player. Only this player's view changes.
