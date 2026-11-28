---
layers: [qol]
bump: minor
games: [armada2]
status: Installed, not yet seen in game
---

### Added
- QOL-13: the tactical camera stops about 3 degrees short of straight above and straight below (`TacticalTiltCap=`, default 1): it can go under the map's plane but no longer rolls over and comes out upside down with the keys and the drag reversed (hook `qol.tactical_tilt`, the pitch wrap in `TacticalCamera::Scroll`). Only this player's camera changes.
