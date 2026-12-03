---
layers: [render3d]
bump: patch
games: [armada2]
status: Installed, not yet seen in game
---

### Fixed
- A ship or station being built no longer vents plasma and steam: the particles module showed every emitter of an instance another module fed it, the ones under the model's damage systems included, where the engine keeps them off for a build instance, whose systems all work. A fed craft instance now carries the systems it hides (`particles::feed_hidden`, `engine::instance::systems_hidden`), and the construction effect passes its own (issue #160).
