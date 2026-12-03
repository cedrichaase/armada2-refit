---
layers: [render3d, ui, display]
bump: patch
games: [armada2]
status: Installed, not yet seen in game
---

### Fixed
- A list of numbers in an ini (a colour, a vector: `Ambient=`, `MovePathColour=`) may be written in brackets, `[0.1, 0.1, 0.1]`; before, the bracketed first and last numbers did not parse and kept their defaults without a word. A token that is not a number, or a list longer than the key reads, is now logged once with the value used (`a2ini::floats`, read by `a2rt::Ini::floats`; issue #169).
