---
layers: [display, render3d, qol, ui]
bump: minor
games: [fo-roots]
status: Untested: built from the profiles only; on 5.0Z12 the layers' Display8 is not loaded (the executable imports d3dw.dll)
---

### Added
- The plugins' symbol tables know Roots 5.0Z12 (`profiles/fo-roots-5.0Z12/`): its hooks run or stand down by 5.0Z11's marks and three new run-time ones
