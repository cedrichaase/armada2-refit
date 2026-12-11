---
layers: [render3d]
bump: patch
games: [armada2]
status: Installed, not yet seen in game
---

### Fixed
- A station being built shows the model's coarsest level of detail, as stock does, whatever the camera's distance: the hulls module chose the level by distance, so close up it built a finer level, in that level's face order, against the coarsest level's face count (the Cardassian starbase's lit pylon tips appeared before the pylons; issue #159).
