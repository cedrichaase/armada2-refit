---
layers: [ui]
bump: patch
games: [armada2]
---

### Fixed
- Game Setup's pull-downs that open upwards (the last player rows, slots 7 and 8 on an 8-player map) choose the item picked: they counted an upward list from the top and chose items in reverse, so Hard AI could not be set (it gave Empty Slot), Easy gave Medium, and a side chosen gave another (#162).
