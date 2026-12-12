---
layers: [testbench, root]
bump: minor
games: [fo-roots]
status: none
---

### Added
- `profiles/fo-roots-5.0Z12/`: Roots 5.0Z12, inheriting 5.0Z11, with its identity and the three functions its FleetOpsHook newly writes at run time (MemDiff.asi)
- `games/fo-roots.toml` names Heroic's app `armada2roots` too, so the install and its own prefix are found where Heroic sideloaded them
- Scenes on Roots as shipped: DxWrapper loads `Scene.asi` and `MemDiff.asi` (`[Plugins] LoadPlugins=1` in the clone's `dxwrapper.ini`), never the ASI loader beside it; scene `fo-duel` (two destroyers fighting to a kill on a bare multiplayer map)
- `negative.sh` tests the Roots build the installed executable is (`FO_ROOTS_BUILD` still overrides)
