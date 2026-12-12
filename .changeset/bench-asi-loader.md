---
layers: [testbench]
bump: minor
games: [armada2]
status: none
---

### Fixed
- The scene's installers (`scene/install`, `scene/bench-setup.sh`) and `memdiff/install` put the vendored ASI loader into a clone that has none (`testbench/asi-loader.sh`): a clone without the platform layer never loaded `Scene.asi`
- A clone whose install folder or Wine prefix is missing fails with the variable to set (`A2_GAME`, `A2_PREFIX`) instead of `no <path>`
