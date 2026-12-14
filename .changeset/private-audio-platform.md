---
layers: [platform]
bump: patch
games: [armada2]
status: none
---

### Changed
- `platform/run-wine.sh` refuses to run in an agent session: it plays on the user's own audio and display, with no private audio server (`testbench/README.md`, "Private audio").
