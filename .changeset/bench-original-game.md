---
layers: [testbench]
bump: minor
games: [armada2]
status: none
---

### Added
- `a2test session start --mod stock --original`: the clone held to GOG's own manifest (`goggame-*.hashdb`, `bench/original.py`): files it does not list (ASI loader, widescreen patch, `.asi`, our inis) are taken out, a shipped file that differs fails the start, and each launch refuses a module the manifest does not list; `original_selftest.py`. README, "The unmodified original".
- `--dxcfg KEY=VALUE` (with `--mod stock`): a key of the GOG wrapper's `dxcfg.ini`, e.g. `display=application` for the original at a native wide mode.
- `a2test drive video SECONDS [NAME] [--fps N]`: the session's output recorded losslessly with `wf-recorder` into `shots/`, outside the shot counter so it can run beside other drive commands.
