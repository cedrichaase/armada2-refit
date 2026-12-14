---
layers: [testbench]
bump: minor
games: [armada2]
status: none
---

### Changed
- Each session runs a private PipeWire (pipewire with the pulse module, and wireplumber) whose only outputs are null sinks; the game's environment names its sockets alone, it is verified before every launch and a launch without it is refused (`bench/privaudio.py`). Right before the game starts the server is verified again and the game's very environment is checked (`check_env()`). The guard on the user's server is now a process of its own for as long as the game runs (`bench/audioguard.py`; it was a thread of the launching command, gone within seconds), destroys any stream or client of the game's there with `pw-cli destroy` (pactl has no kill command), and stops the game if the private server dies. `privaudio_selftest.py` proves it with a tone from paplay, pw-play and `audio/tone.exe` under umu, watching the user's server. `online/reference-dplay.sh` runs regsvr32 with no audio server.
