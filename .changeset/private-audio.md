---
layers: [testbench]
bump: minor
games: [armada2]
status: none
---

### Changed
- Each session runs a private PipeWire (pipewire with the pulse module, and wireplumber) whose only outputs are null sinks; the game's environment names its sockets alone, it is verified before every launch and a launch without it is refused (`bench/privaudio.py`). The guard on the user's server now mutes and kills any stream or client of the game's there. `privaudio_selftest.py` proves it with a tone from paplay, pw-play and `audio/tone.exe` under umu, watching the user's server. `online/reference-dplay.sh` runs regsvr32 with no audio server.
