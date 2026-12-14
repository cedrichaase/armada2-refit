# Test bench — the game, headless, end to end

`./a2test` runs Armada II on a private, invisible display at any resolution. It drives
the game with a real (virtual) mouse and keyboard, and checks plain-text scenarios
against it. Each run leaves a report with screenshots, logs and every verdict.

    ./a2test run no-assets font          # scenarios in testbench/scenarios/
    ./a2test run no-assets --res 16:9,21:9   # override the resolutions
    ./a2test run admirals-log --vnc          # ... and watch it (view-only VNC)
    ./a2test watch                           # the bench dashboard: http://127.0.0.1:5950/
    ./a2test watch --install-desktop         # ... in the app launcher, from the main checkout
    ./a2test run hud --jobs 1                # one game at a time (default: 5 at once)
    ./a2test check hud                       # how each step would run, no launch
    ./a2test list

    ./a2test session start --res 16:10       # a live session to drive by hand; prints its ID
    ./a2test session start --install .       # this checkout's ./install, from stock
    ./a2test session start --install . --layers display,render3d   # ... only these layers (layers.toml)
    ./a2test session start --res 800x600 --mod stock --stock-shell embed   # the stock baseline, menus clickable
    ./a2test session start --assets none --install .   # as a release installs it: no textures, plates, movies
    A2_DATA=$(mktemp -d) ./a2test session start --install .   # ... as without any assets
    ./a2test session start --clock bench     # animations on the sim time: "A frame that repeats"
    ./a2test session start --mute music,voice   # the game's own music and voice volumes at 0
    ./a2test session start --stems music,voice  # music and voice each on a silent sink of their own
    ./a2test drive --session ID shot menu    #   prints the PNG path
    ./a2test drive --session ID click-text "Single Player"
    ./a2test drive --session ID step 'Wait for the single player screen'
    ./a2test drive --session ID note "Checking the bloom on the nacelles at 21:9"   # your intent, now
    ./a2test session stop ID                 #   ends the game, gathers logs, writes the report
    ./a2test session list                    # the active sessions and their IDs
    ./a2test baseline compare NAME --from ID # pixel diff against a baseline ("Baselines")

### Which session a command acts on

Several jobs share the bench, and every case of an `a2test run` is a session too. So
a session is named, not guessed:

- **`session start` prints the session's ID** (`session 20261006-142501-48213`,
  date, time and the starting process) together with the exact `drive` and `stop`
  commands for it. The ID is the name of its state directory,
  `~/.cache/a2test/sessions/<ID>/`.
- **`session stop` requires the ID** (`session stop ID`, `--session ID`, or
  `A2TEST_SESSION`). There is no default, so a stop can only end a session someone
  named.
- **`drive` takes `--session ID`** anywhere on its line, or `A2TEST_SESSION`. Without
  either, it drives the one active session if there is exactly one, and refuses, listing
  them, if there are several.
- `A2TEST_SESSION` takes the ID or the `state:` path `session start` prints; agent steps
  get it set for them. An ID that has ended or does not exist is an error, never a
  fall-back to another session.

**An agent that starts a session keeps track of its ID and passes it on every
command** -- `drive --session ID ...` and `session stop ID` -- and stops only the
sessions it started itself. It never stops a session it did not start: one in `session
list` that it does not recognise belongs to another job, however stale it looks. Each
tool call is a fresh shell, so an `export A2TEST_SESSION=...` does not carry over; write
the ID into the command, or into the script that runs the steps. With two sessions of
its own (a host and a joiner, red and green), it keeps both IDs and names the right one
each time.

Reports go to `~/.local/share/a2test/results/<run>/`, with `latest` pointing at the
newest. Each holds `index.html` (look at it), `report.md` (read or paste it),
`results.json`, and per case `log.txt`, `shots/` and `logs/`.

**Cases run in parallel**, up to `--jobs N` games at once (default 5, or
`A2TEST_JOBS`). Each case already has its own clone, prefix (and so wineserver),
headless sway, Xwayland and `a2input`, so nothing is shared but the machine. A
scenario's reference case runs first, and its other cases join the queue once it is
done. Console lines are prefixed with their case. Ctrl-C or SIGTERM stops every running
game and waits for each case to tear down. Five fit this machine (12 cores, 15 GB,
one GPU): 18 cases of five scenarios at five at once, with the user's own game also
running, left at least 5.5 GB available and swap untouched, at a peak load of 17
(run 20260926-142801). Past that, fixed waits such as "Wait 45 seconds" risk turning
flaky.

Since testbench 3.31.0 `--jobs` above the slot count queues: see "Game slots" below. The
measurement above was taken before slots; two stock probes died at four games at once
under load (2026-10-17), which is what the slots are for.

**A case can run several games** (`Players: host, joiner`), each with all of the above
to itself, steps addressed by player name (`scenarios/README.md`, "Several players").
`multiplayer-two-players` hosts, joins and plays a match that way in under four
minutes; it counts as one job but runs two games.

**The user's install is never written.** Every case runs on a reflink clone of the
game directory and the prefix, so a run is free to re-tune, break or `a2mod stock` its
copy, and can run while the game is being played.

**Scenes on demand** (`scene/`): `Scene.asi` turns a directly launched, empty map into
a test scene, so renderer work need not reach a model, an angle or a weapon through
the menus. It also lists the game's objects and selects and orders them by
handle on any map (`SCENE=game`; `a2test drive objects`), in Armada II and in Fleet
Operations: Roots. Fog, HUD, grid, cursor and notices are off, and the objects come from a
scene file (`SCENE=planet|nebula|firing`). A free camera can be moved while the game
runs: `a2test drive scene "orbit ship 120 20 250"`. `--install testbench/scene`; see
`scene/README.md`.

**The player's overlay** (`RefitPlayer.ini`, `tools/settings/README.md`): every clone
starts with **no** `RefitPlayer.ini`, `RefitPlayer.ini.tmp`, `UIPlayer.ini` or
`UIPlayer.ini.migrated` (deleted in `prepare`, logged `overlay emptied`), so the user's
own choices never reach a bench game; `collect_logs` keeps the clone's `RefitPlayer.ini`
in the run's `logs/`. Keys come back in three ways, all written with
`tools/settings/overlay.py` (the edit `UI.asi` makes), the section spelled as in the
overlay (`<Stem>.<Section>`):

- a scenario's header **`Overlay: Render3D.Modules:sky=0 UI.HUD:Minimap=0`**, written
  after `Setup:` and before the launch (`scenarios/README.md`); `a2test check` shows it;
- **`./a2test drive --session ID overlay Render3D.World:Surfaces=0`** in a running game,
  and `... overlay --unset Render3D.World:Surfaces`. It then waits up to 5 s for the hub's
  `settings: RefitPlayer.ini changed` in `UI.log` and fails, saying so, when there is none
  (no `UI.asi` in the clone, or the hub is not running); a game that is not running only
  has the file written;
- `Setup: tools/settings/bench-overlay.sh ...`, which still works and also runs a scene
  or script after it.

`python3 testbench/bench/overlay_selftest.py` checks the header, the emptying and
`drive overlay` against a fake clone.

**Sound by category** (`--mute`, `--stems`; "Audio stems" below): a session can set
the game's music, voice, effects and interface volumes to 0 in its clone, and can play
music, voice and the interface on silent sinks of their own, so a take records each as
a separate track and the mix is made in the edit (`films/README.md`, "Sound").

## How a case runs

| Stage | What | Why this way |
|---|---|---|
| clone | `cp -a --reflink=always` of the game (4.5 GB) and the prefix (558 MB) into `~/.cache/a2test/sessions/<id>/`. A case that starts from stock (`Mod: stock`, `--install`, `--assets none`) copies the game from the stock cache instead (below) | btrfs: 0.7 s and no space. Must be the same filesystem as the game |
| prepare | `ARMADA.PRF` line 5 set to the resolution, then `ui/install.sh` with `A2_GAME=<clone>`: this checkout's `UI.asi` in (the legacy plugins it replaced are gone from the repository; an old install's are `retire/`'s to take out: `ui/README.md`, "Installing", and "The legacy plugins" below). For `Mod: stock`, `a2mod stock` on the clone instead. With `--install PATH` (repeatable), `a2mod stock` and then each `PATH/install` in order (with `--only` the `--layers`, below), so the case shows exactly those checkouts; the log's `installs=` names each one's commit (`-dirty` if uncommitted). The `a2mod stock` comes done from the stock cache, and `prepare.log` carries its output from when the entry was made | `UI.asi` takes no resolution, so every case runs the same install: a pass at every aspect is what it claims |
| display | `sway` with `WLR_BACKENDS=headless`, one output at exactly the resolution, `xwayland force` | the game gets the same Xwayland path it has under Hyprland, and nothing appears on the desktop |
| input | `input/a2input`: a wlr virtual pointer and virtual keyboard on sway's seat, fed through a FIFO | see "Input" |
| game | `umu_run.py` with Heroic's environment, the clone as `WINEPREFIX`/`STEAM_COMPAT_DATA_PATH`; silent: the session's private audio server, and no other, in its environment | see "Private audio" and "Traps" |
| capture | `grim -o HEADLESS-1` | what the compositor actually shows, scaling included |
| teardown | Proton's `wineserver -k` on the clone, the launcher's process group, the private audio server, sway; logs gathered; clone deleted | also when `session start` fails part-way (an install, the display, a launch the audio guard stops): before 2.12.1 such a session kept its sway, input and VNC running and stayed in `session list` with no game |

### The stock cache

`a2mod stock` on a clone of the user's install is the same work with the same result
every time: hashing and moving the 1879 files the install carries of ours and copying
the stock backups back, 12 s per session, measured. So it runs once per state of the
install, on a reflink clone kept in `~/.cache/a2test/stock/<key>/game` (the bench's own
cache, since it is the game's own files; never a checkout or `A2_DATA`), and every
stock-start session takes a reflink copy of that (0.7 s). `bench/stockcache.py`.

- **What stock is** here is exactly what `a2mod stock` makes of the install: what
  `a2mod` deliberately leaves (the ASI loader,
  the widescreen patch, `ARMADA.PRF`, `RTS_CFG.h`) is the user's, as before. Measured:
  a fresh clone with `a2mod stock` and a copy from the cache are the same over all
  10,734 entries by type, mode, size, mtime and sha256, except `.a2mod/state.json`'s
  `since` time.
- **The key** is the install's tree by `lstat` (path, mode, size, inode, mtime, ctime of
  every entry), the hash of the `a2mod` the bench runs from, and a version of the cache's
  own logic. ctime cannot be set from user space, so anything that changes the install
  (the user playing, which writes `ARMADA.PRF` and the plugins' logs; `./install`;
  `a2mod`; Heroic replacing a DLL) makes a new key, and the next stock session
  builds a new entry. Taking it costs 0.3 s. It is taken again after a build, and an
  entry is not kept if the install changed meanwhile (that session then falls back to
  `a2mod stock` on its own clone).
- **Concurrency**: the check, build, prune and copy run under one flock
  (`stock/.lock`); a build goes into `.build-<key>-<pid>` and is renamed into place. A
  session that finds another building waits about 12 s and copies the result. The three
  most recently used entries are kept; an entry shares all its data with the install
  (`btrfs filesystem du`: 0 B exclusive), so it costs only metadata.
- **The real install is only read**: `a2mod stock` runs with `A2_GAME` on the build's
  own clone.
- `a2test stock-cache status` shows the install's key and the entries;
  `rebuild` makes the current one again; `drop` removes them all.
  `A2TEST_STOCK_CACHE=0` turns the cache off for a run (the old clone and `a2mod stock`).

What it saves is the 12 s, out of a stock start of about 80 s: the rest of a
`--install` start is the checkout's `./install`, measured in a clone at steady state as
`a2tex install` 23–37 s, `models/install.sh` 25 s (all of it `hull-sod.py`, which
keeps its models in `$A2_DATA/cache/hull-sod/` since models 5.0.1 and so takes 3 s), and
under 2 s for the rest. The first `--install` of a checkout also builds its plugins
(`render3d`, `ui`, `display`: about 50 s together), once.

The launch step also proves isolation: it scans `/proc/<pid>/maps` and `fd` for the
real install's path, and fails the case if the game has it open.

**Where the plugins' logs are.** Since 13.50.0 every plugin's log (`Render3D`, `UI`, `Display8`, `QOL`,
`QOLRules`, `Online`, `BinkProxy`) is `%LOCALAPPDATA%\armada2-refit\logs\<name>.log`, which in a
clone is `<session>/prefix/drive_c/users/steamuser/AppData/Local/armada2-refit/logs/`, not the clone's
game directory (its first line says where; with `LOCALAPPDATA` unset or unwritable it is
the game directory). `Session.log_dirs` / `log_path` / `game_log` look in the prefix first and
the game directory second, so older builds and `Scene.log` (the scene plugin's, beside the exe)
read the same way; every `Expect "X.log"` and `Wait ... for "X.log"` goes through them. A script
that reads a log by path must glob the prefix (see `gpu/replay.sh`, `render3d/perf/ab.sh`).
The launch deletes the previous logs in both places.

Logs gathered per case (into the case's `logs/`, from wherever they were): `wine.log` (umu, Proton, Wine; `A2TEST_WINEDEBUG` sets
channels, `trace+cursor` for Wine's pointer clip), `UI.log`, `Render3D.log`, `Display8.log`, `BinkProxy.log` (and `Menus.log`, `HUD.log`, `Armada2_d3d9.log`, `xalia_dxgi.log` from an old install seeded by `legacy.py`), `sway.log` (with `A2TEST_XWAYLAND_DEBUG=1` in the
environment of `session start` or `run`, every Wayland request and event of Xwayland's:
its pointer's enter and leave, locks and confinements; large, so for short runs),
`bar.log` (`Show a bar ...`), `input.log`, `prepare.log`,
`launch-env.txt` (the exact environment and argv), `Scene.log` and `Scene.marks`
(`scene/README.md`, "Marks"), `Stems.log` and `Stems.ini`, the clone's `ARMADA.PRF`,
`UI.ini`, `Display8.ini`, `Render3D.ini` (and a legacy install's `Menus.ini`, `dxvk.conf`), `exception.txt` if the game crashed, and
anything new in the game's `Logs/`.

### The unmodified original

`--mod stock` keeps what `a2mod` leaves (the ASI loader, the widescreen patch), and an
`a2mod stock` of a modded install can leave a shipped file changed (a stock cache entry
built from one differed in `ART_CFG.h`). A question about what the original game does,
untouched by any hook, takes `--original`:

    ./a2test session start --res 800x600 --mod stock --original --args "-nointro a2_borg01"
    ./a2test session start --res 1920x1080 --mod stock --original --dxcfg display=application ...
    ./a2test drive --session ID video 8 first-hover     # 8 s at 30 fps, lossless, into shots/

- **The clone is held to GOG's own manifest** (`bench/original.py`): `goggame-<id>.hashdb`,
  shipped with every GOG install, lists each file with its md5. A file it does not list
  is taken out (the loader, every `.asi`, our inis, `.a2mod/`), except GOG's `goggame-*`
  files and what the game writes as it runs (`save/`, `Logs/`); a listed file that differs
  or is missing fails the start (it cannot be repaired: the shipped bytes are not on disk).
  `ARMADA.PRF` and `dxcfg.ini` are settings and may differ. The session log says
  `original: 6844 files match GOG's manifest`, and each launch refuses a `.dll` or `.asi`
  beside the executable that the manifest does not list. About 8 s per start.
- **It goes with nothing of ours in the game**: no `--stock-shell`, `--stems` or
  `--install`, and no `Scene.asi`. So nothing can be staged from inside: go in by a direct
  map launch, a campaign mission's name, or a save made elsewhere (`-nointro save\s1.sav`
  with the save copied into the clone's `save/`; a save made in a `Scene.asi` session is
  the engine's own state, loaded by the untouched game).
- **`--dxcfg KEY=VALUE`** sets a key of the GOG wrapper's `dxcfg.ini`, a setting of the
  shipped game. Shipped, `display=desktop` with `aspect=enabled` and `scaling=fit` draws the
  game's mode scaled into the desktop's, pillarboxed when the aspects differ;
  `display=application` gives the game the mode it asks for, so a wide output shows the
  original at a native wide mode.
- **`drive video`** records the output with `wf-recorder` (30 fps by default, lossless),
  for what a screenshot every 0.4 s cannot resolve: a tooltip's first frame, a camera cut,
  a dwell time. It does not count among the numbered shots and can run in the background
  beside other `drive` commands. `ffmpeg -i X.mkv -vf fps=10 f%04d.png` takes frames out.

### Installing a subset

`--layers display,render3d` (`a2test session start`, `a2test run`) and a scenario's
`Layers: display render3d` install only those layers of the registry (`layers.toml`;
`./install --list` names them): each `--install` checkout runs `./install --only` them,
into a clone that starts from stock, this checkout's when no `--install` is given. The
core layers (platform, display, renderer) are always in, a layer's requirements are
added, and a layer not named is taken out with its `remove`, a no-op on a clone from
stock. `a2test run --layers` overrides a scenario's `Layers:`; neither goes with
`Mod: stock`. The session log's `layers=` and each case's `result.json` and report
heading record the selection. A checkout from before the registry has no `--only`, so
its `./install` fails the prepare step.

## Another game: Fleet Operations: Roots

`./a2test --game fo-roots ...` (or `A2_PROFILE=fo-roots`) runs Fleet Operations: Roots
from `games/fo-roots.toml` (FO-1, `PLAN-FLEETOPS.md`). A session records its game in
`session.json`, so `drive` and `session stop` on it need no `--game`. What differs from
Armada II, all read from the descriptor:

- **The install and its own prefix are found where Heroic records them** (`a2env.py`,
  `heroic_install()`): the sideloaded app's folder and its `GamesConfig` prefix, by the
  descriptor's `install.heroic` app names, before the default folder names; `A2_GAME` and
  `A2_PREFIX` (or a `[fo-roots]` section of `~/.config/armada2-refit.conf`) override both.
  A clone fails with the variable to set when either is missing. **Roots needs its own
  prefix**: with another game's, the main menu runs but the skirmish set-up screen draws an
  empty panel (#1806 in STA64).
- **Launched as Roots' launcher launches it.** `FleetOps.exe`, which Heroic starts, only
  calls `CreateProcess` on `Data\ArmadaL.exe` with its own command line and `Data\` as
  the working folder, and exits (read from the launcher, 2026-12-12). The bench starts
  `Data/ArmadaL.exe` itself in `Data/`, with the arguments the scenario gives; the one
  difference is the first word of the command line (ArmadaL's own path, not the
  launcher's), which the engine skips.

- **Nothing is installed.** The descriptor lists no layers, so the clone is the user's
  install as it ships (no stock cache, no `a2mod`, no `./install`): DxWrapper's `d3d8.dll`,
  then DXVK's `d3d9.dll`, as Heroic launches it. `--mod`, `--install`, `--layers` and
  `--assets` have nothing to act on there.
- **`Data/ArmadaL.exe` is launched directly** (not `FleetOps.exe`), in `Data/`, and found by
  its name. The plugins' inis and logs, the settings file and the crash file are looked for
  in `Session.exe_dir` (the clone's `Data/`), not the game folder.
- **`Settings.xml` is the settings adapter** (`fo-settings-xml`): `displayWidth` and
  `displayHeight` to the session's resolution, `WindowMode` False, `multisample` 0,
  `IntroVideo` False; the rest as the user left it (the user's first run wrote it, under
  `Data/settings_saves_logs/`). `--mute` and `--stems` have no adapter yet.
- **The output must be at least 1200x900.** The shell runs at 1200x900; on a 1280x720
  output Roots shows a madExcept dialog one second in (null read in
  `SetActiveDisplay_Internal`, the engine finding no mode of the size it asks for). The
  session refuses a smaller one and says which to use; **1280x960** is the bench size.
- **Roots writes no log** beyond madExcept's crash file
  (`settings_saves_logs/Logs/exceptArmada2.txt`, with a dialog the process stays under;
  `Expect no crash` reads it), and DXVK's `ArmadaL_d3d9.log`, gathered with `wine.log`. Waits
  are OCR (`Wait for "6000"`), until `FleetOpsHook.dll` is measured (FO-2) or a plugin
  logs; **no tick is logged yet.**
- **The front end is Roots' own**: the `ui.json` design points are Armada II's, so a step
  by label (`Click "Instant Action"`) works and a target by name does not; `Quit the game`
  finds Exit and "Exit to Desktop" by their labels.
- Scenarios: `fo-launch` (to the main menu) and `fo-skirmish` (Instant Action, Federation
  against the Klingon AI, to the map with its HUD up), both at 1280x960: about 26 s and
  65 s. **Pick the sides** (`_fo-sides`): Instant Action deals them at random, and a wait on
  the HUD's "6000" depended on the race. **Roots' shell takes a click only after the pointer
  has been over the spot** (a click straight after a jump is lost): move, pause, click, and
  give a dropdown two seconds. With render3d on Roots (`--install .`, the descriptor's
  layers) the fragment `_fo-render3d-skirmish` waits on `Render3D.log` saying `(claimed at
  the instance draw)`, and the `fo-render3d-*` scenarios (FO-5 step 8) check the seam and the hull claim (`-seam`), the range ring
  of FleetOpsHook with hulls claimed (`-rings`), the debris at the callee hook (`-debris`),
  the shields' `RTS_CFG.h` keys (`-shields`), the grid's colour (`-grid`) and the logo node's
  texture (`-stlogo`), and the Enterprise-E of the first allied tutorial (`-tutorial`, the
  single-player screen's mission list; double-click the item, then OK); with the UI layer, `fo-ui-loading` and `fo-ui-loading-off` (FO-6 step 2: the loading screen of ours over Roots' own, `Setup: display/bench-mode.sh stub Backend=vulkan ui/bench-asi.sh ...`), and the `fo-ui-forms-*` scenarios (FO-6 step 7, option C: Roots' front-end forms drawn by the UI with `Menus.Forms=1`, `ui/MENUS.md`, "Roots' forms"; our buttons carry Roots' captions, so a step clicks them by label). The fight for `-debris` and
  `-shields` is the Hard AI's own attack on a base left alone, with Game Speed at its top
  (`_fo-render3d-battle`), a few minutes in; `Scene.asi` now runs on Roots too (below). `Setup: display/bench-mode.sh stub
  Backend=vulkan` sets Display8's backend and, on Vulkan, `Validate=1` (the validation
  layer), which is how these scenarios run it before the bench sets it itself. Roots' logs
  are in the prefix's `AppData/Local/armada2-refit/logs/`, which `"Render3D.log"` and
  `"Display8.log"` name.

### Roots straight into a map, and scenes on Roots

The menus are only walked where the menus are what is tested. Everything else starts in
the map (decisions 420 to 439 of `PLAN-FLEETOPS.md`):

- **A mission or tutorial by its map: `Launch: -nointro tutorialgameplay.bzn`.** Roots'
  `ArmadaL.exe` parses its command line as stock does (the option table, `CommandLine::*`,
  `Program::MainLoop` and `SetupDefaultGame` are stock's in the file, and FleetOpsHook
  writes nothing in them at run time; it adds `-mod` and `rec`), so a bare argument is a
  map, set up by `SetupDefaultGame`. **The `.bzn` is required**: with it the map's details
  are read, the player is the race its first start location names (`unitedfederation` for
  the first allied tutorial) and the map's Lua mission runs (Roots' `mmm_loader` finds it
  from the map; nothing else is needed): the HUD in about 25 s, the tutorial's briefing at
  about 50 s. Without it (`tutorialgameplay`) the map loads with no title, no units, no
  script and a random race. The other tutorials and missions go by their `.bzn` names.
- **A skirmish with an AI opponent: an Instant Action save, `Launch: -nointro
  save\ia-fed-kli.sav`.** A command-line name with a backslash is a saved game to stock's
  `MainLoop`, and a save whose header says Instant Action is set up by
  `LoadInstantActionGameSetup`: the slots, races, AI and game type come back from the
  file (HUD in about 25 s). Roots needs its own `<name>.ias` beside the `.sav`, or it stops
  on a black screen. Saves are the game's data: they live in
  `$A2_DATA/bench/fo-roots/saves/`, and `Setup: testbench/bench/roots-save.sh ia-fed-kli
  [next setup script ...]` copies a pair into the clone's `Data/settings_saves_logs/save/`.
  One is made once per machine: walk Instant Action (`_fo-sides`), LAUNCH, Ctrl+S on the
  map (Roots writes `save/s1.sav` and `s1.ias`), then `testbench/bench/roots-save.sh --keep
  SESSION_ID s1 ia-fed-kli`. Only `save\<name>.sav` resolves (a longer or absolute path was
  taken as a map name).
- **What does not work: a multiplayer map named bare** (`-nointro Battlezone1v1.bzn`).
  `SetupDefaultGame` always makes a mission game (`GameTypeDLLMission`); it marks the free
  start locations as computer players, but nobody gets starting units, and the player's
  race is random (its start locations name none; one run drew the Observer). **For a scene
  that is the empty stage it wants**: no units, no AI and no script, with `Race=` pinning the
  player's race (`scene/scenes/fo-duel.ini` on `Battlezone1v1.bzn`, below).
- **Arguments with spaces** go in double quotes (`Launch: -nointro "Blue Skies.bzn"`,
  `drive launch -nointro "Blue Skies.bzn"`); the bench keeps backslashes as typed.
- **The race on Roots is spelled as Roots' `races.odf` spells it**: `unitedfederation`,
  `klingonempire`, `romulanempire`, and `borg`, `cardassian`, `dominion`, `species8472`,
  `freeborg` as stock. **`federation` is Roots' Observer** (`Race::Find` takes the first
  exact match), so `Race=federation` in a scene gives the observer's HUD.

**Scenes on Roots.** `Scene.asi` reads its engine knowledge from the symbol profiles
(`profiles/gog-1.1/scene.toml`, inherited by `fo-roots-5.0Z11` and by `fo-roots-5.0Z12`,
which inherits 5.0Z11), so on Roots each of its
parts runs or stands down by the build's marks, as the shipped plugins' hooks do, and it
reads and calls what FleetOpsHook replaced through the engine's own entries (the
overview's `Select`, FleetOpsHook's with its cap of 30), never writing it. It goes into
`Data/`, and the scene's installers (`scene/install`, `scene/bench-setup.sh`) see that
something loads it (`testbench/asi-loader.sh`): on Roots as it ships, DxWrapper's own
plugin loading (`[Plugins] LoadPlugins=1` in the clone's `dxwrapper.ini`; the Ultimate
ASI Loader beside DxWrapper kills Roots at start, `c0000409`, in 5.0Z11 and 5.0Z12 alike),
and elsewhere the vendored ASI loader where the clone has none. So a scene runs on the
game as shipped, DxWrapper and DXVK drawing it, with no layer of ours:

    SCENE=fo-duel ./a2test --game fo-roots session start --res 1280x960 \
        --install testbench/scene --args '-nointro Battlezone1v1.bzn'

**5.0Z12 imports its Direct3D 8 as `d3dw.dll`** (DxWrapper's stub, renamed; 5.0Z11
imported `d3d8.dll`), so Display8 put in as `d3d8.dll` (`Layers: display ...`) is never
loaded there and the ASI loader layer then sits beside DxWrapper, which kills the game:
the layers' scenarios (`fo-display8`, `fo-render3d-*`, `fo-ui-*`, `fo-qol-*`) run on 5.0Z11
only until the display layer learns the new slot. `Setup: testbench/scene/bench-setup.sh game` is the harness alone on
whatever map the game loaded: the object list, selection and orders by id, the camera,
pause, seed and step (`scene/README.md`; `scenarios/README.md`, "Objects").
On Roots' first allied tutorial 36 of its 39 hooks are ready; `scene.damage`
(`CraftInstance::Update` is trampolined), `scene.special` (both `Craft::FireAtSpecial`
change at their entry) and `scene.tech` (Roots answers from its own tree) stand down, and
their commands say so (`! scene.<hook> stood down: ...`). `spawn` takes Roots' ODF names
(`fconst` is the Federation construction ship; `fdestroy` and `fdefiant` do not exist).
Roots' map planets (`map_planet_*`) are listed as kind `other`: their class is not a
`PlanetClass`.

## Private audio

A session's game cannot reach the user's audio session at all: not its outputs, not its
server. Each session runs a PipeWire of its own (`bench/privaudio.py`), started at the
first launch, reused by a relaunch and stopped in teardown:

- **One `pipewire` process** with the PulseAudio protocol module (so it is
  pipewire-pulse as well) and a **`wireplumber`** to link streams, both started from an
  empty environment: no D-Bus, no display, their runtime, config and state directories
  under the session's work directory (`<work>/audio/`), and config names of their own,
  so neither the user's PipeWire and WirePlumber fragments nor stored state apply.
- **Its only outputs are null sinks**: `a2test-<id>`, and with `--stems` one per stem.
  The server has no device factory and no ALSA, Bluetooth, JACK or realtime module;
  WirePlumber runs its multi-instance `policy` profile with every hardware monitor off.
  It cannot open a sound card.
- **The game's environment names it and nothing else**: `XDG_RUNTIME_DIR`,
  `PIPEWIRE_RUNTIME_DIR`, `PIPEWIRE_REMOTE`, `PULSE_SERVER` and a pulse client config
  point at its sockets, and the caller's sink, node and server variables are dropped.
  umu's container (pressure-vessel) takes the PipeWire and Pulse sockets it mounts from
  `XDG_RUNTIME_DIR` and `PULSE_SERVER`; inside it the user's own sockets do not exist
  (measured 2026-12-14: the container's `pipewire-0` and `pulse/native` are the private
  ones, inode for inode). `ALSA_CONFIG_PATH` names a configuration whose only PCM is
  `null`, so alsa-lib in the container knows no `hw:` device either.
- **Fail closed.** Before every launch `PrivateAudio.verify()` checks that both daemons
  run, that the sockets are the private ones and not the user's, that every sink is one
  of the session's null sinks, that there is no device and no hardware node, that the
  session manager is connected and that the pulse side's default sink is the session's.
  Right before the game starts, the server is verified again and
  `PrivateAudio.check_env()` checks the very environment it is given: every audio
  variable names the private server, and none of the caller's is left.
  Anything else is `no launch: ...` and the game is not started.
- **The guard stays, as a second layer**, for as long as the game runs: a process of its
  own (`bench/audioguard.py`, log in `logs/audioguard.log`), since `a2test drive launch`
  returns within seconds. On the user's own server any stream or client of the game's
  (by pid, container pid or `a2test.session` marker) is a leak: muted, its PipeWire node
  or client destroyed (`pw-cli destroy`; pactl has no kill command), and the game is
  stopped. If the private server stops while the game runs, the game is stopped too.
- `a2film` records the sinks' monitors from the private server (the session's
  `null_sink.server`). `--audio` is unchanged: it plays on the user's output on purpose.

`python3 testbench/bench/privaudio_selftest.py` proves all of it without the game: the
server's objects, alsa-lib's PCMs, a tone from `paplay`, from `pw-play` and from a small
Windows program (`audio/tone.exe`, through umu and Proton with the game's launch
environment, on a headless sway of its own and a prefix of its own in
`$A2TEST_CACHE/audio-selftest/`) each linked to the private null sink, and `pw-dump -m`
on the user's server for the whole run, which sees a control client sent there on
purpose (`pactl info`, silent) and nothing of the tone runs. It also checks
`check_env()` and the guard, against a stand-in game (a `sleep`) and a silent client
carrying the session's marker. `--no-wine` skips the
Proton part. Run it after changing anything in the launch environment.

## Audio stems

The game plays four categories of sound, each with its own volume in the options and in
the clone's `ARMADA.PRF`, whose third line opens with them in this order (0 silent, 20
full; the rest of the line is not volumes):

| Category | What it is (eAudioVolume) | `--mute` | `--stems` |
|---|---|---|---|
| `music` | the jukebox's tracks and a mission's scripted music (1) | yes | yes |
| `voice` | mission narration, and the speech `AudioQueue` plays (2) | yes | yes |
| `effects` | the 3D sounds of the world: weapons, explosions, engines (3) | yes | no: the rest |
| `interface` | the button bar's sounds (4) | yes | yes |

**`--mute music,voice`** sets those volumes to 0 in the clone's `ARMADA.PRF` before the
game starts; the user's install keeps its own. This is what the user did by hand on
2026-10-17 to film mission intros without their narration and music, as a bench option.

**Graphics Detail is the player's too**: a clone inherits the user's `ARMADA.PRF`, and
with it the Graphics Detail slider (line 5, field 6, 0 to 4), which changes the
engine's texture formats, levels of detail, starfield and first mip level loaded
(`display/README.md`, "Texture formats"). A scenario that depends on it sets it:
`Setup: testbench/bench-detail.sh <0-4> [the rest of the setup]`
(`render3d-nebula-detail` runs at 2).

**`--stems music,voice`** records them apart. The engine plays every sound through one
DirectSound device, and Wine mixes all of a device's buffers into one output stream, so
the bench could only ever record the whole mix: no setting of the game or of PipeWire
can split it. `stems/Stems.asi` (in the clone only) opens one DirectSound device more
per category, on a null sink the session makes for it on its private server
(`a2test-<id>-<category>`, beside the session's own), and moves every 2D sound of that category onto it as it starts.
What stays on the session's sink is the `effects` stem: the 3D effects, plus any
category not named. A stem's volume is set to 20 in the clone, so each stem carries its
sound at full level; categories not named keep the user's setting. `--mute` and
`--stems` cannot name the same category, and `--stems` cannot go with `--audio`.

How `Stems.asi` finds the sound (each finding is used by its one hook, `stems.c`):

- Every `AudioSound` keeps its category as the int at +0xc, where `AudioSound::mSetVolume`
  (0x45fa60) reads it to pick the player's volume, and its file name at +4. The
  constructors are handed the category as a constant: 1 by `AudioMusic2D`, 2 by
  `AudioQueue::Play`, 3 by every `AudioSound3D`, 4 by `PopupPaletteImp`'s keyboard
  handler. `AudioSettings` writes the volumes for 1 to 4, in that order, as the third
  line of `ARMADA.PRF`; the user's change (music and voice to 0) is exactly its first
  two fields.
- A 2D sound gets its buffer from `SoundBuffer::RequestBuffer`, which loads the whole
  wave (or duplicates a cached one) and calls back at once, synchronously; the callback
  hands it to `AudioSound2D::mInit` (0x45fb90), which stores it at +0x10 and plays it.
  There is no streaming: music and narration are loaded whole too. So the hook is that
  one call (at 0x45fb7d): for a category with a device of its own, the buffer is copied
  there (format, flags, every byte), the game's copy released, and the copy passed on.
  The sound owns it and releases it when it ends, as before.
- 3D buffers are never moved: their listener lives on the game's device. That is why
  the effects are the remainder and not a stem of their own.
- Each new device's primary buffer takes the game's own format
  (`AudioDefault::s_sampleRate` and `s_bitsPerSample`, 22050 Hz and 16 bits).

The plugin finds its device among DirectSound's by the sink's name (Wine lists a sink by
its description, `Speakers (a2test-<id>-music)`); a category whose device cannot be
found or opened stays in the game's mix, and `Stems.log` (gathered with the logs) says
so. A device is opened only for a sink found by name, so nothing can reach a real
output; the audio guard accepts any `a2test-` sink. `a2film` records each sink's monitor
with its own `parec` and cuts every recording from its end, as it does the picture.

Measured on 2026-10-17 (`a2_fed01.bzn`, its intro, stock, 45 s at 1280x720): the music
stem held `Mfed300.wav`, the voice stem `a2_fed01_intro.wav`, and the effects stem
(-42.4 dB mean) matched a take of the same shot with `--mute music,voice` (-42.1 dB).

## Traps, each measured here

- **A run must be silent, and three obvious ways to do it fail.** Each was measured.
  `PULSE_SINK` at a null sink: winepulse ignores it and plays to the server's default,
  and the user heard the menu music and the Borg cutscene. Disabling `winepulse.drv` and
  `winealsa.drv`: Proton-CachyOS's **`winepipewire.drv`**, which this prefix uses, played
  the stock case's menu music. Disabling every driver (or `Audio=""`): Armada2.exe dies at
  start-up without an audio device (`virtual_setup_exception stack overflow`). **Since
  2026-12-14 the game cannot see the real server at all ("Private audio"), after a second
  stream still reached the user's output for a moment in a smoke run.** What follows is
  how it was done before, kept for its measurements. Each session loaded its own null
  sink on the real server (`a2test-<session>`, unloaded in
  teardown). In the clone's `user.reg` it is pre-registered under a GUID of ours
  (`Drivers\\<drv>\\devices\\0,<sink>`) and named as `DefaultOutput` and
  `DefaultVoiceOutput` for `winepipewire.drv` and `winepulse.drv`. mmdevapi reads those
  as `{0.0.0.00000000}.{GUID}`. A watchdog follows `pactl subscribe` for the whole case.
  It recognises the game's streams by pid (host or container, from `NSpid`), by an
  `a2test.session` marker, or by their being on the null sink. It logs where the audio
  went, and any stream of ours elsewhere is moved to the null sink, muted, and the game
  stopped. The last part is tested with a marked stream at volume 0.
  **Open: the routing is not airtight.** Besides its main stream (`Star Trek Armada 2`,
  pid -1, which has always landed on the null sink) the game sometimes opens a second
  one named `Armada2.exe`, with its real pid. In the logs of ~170 launches on
  2026-09-26 that one reached the null sink five times and the default output twice
  (run `session-20260926-173731`: `alsa_output…analog-stereo`, within the first 6 s).
  The watchdog muted and moved it and stopped the game each time, but for that moment it
  was on the user's output. **Explained 2026-10-29:** that stream is winepulse's
  `format test stream`, which it opens *corked* on every sink at start-up (the user's
  outputs and other sessions' null sinks included) to probe each one's format, and
  closes within milliseconds. Corked, it plays nothing; the guard now ignores corked
  streams (an uncork is a `change` event and is checked again). Catching one was the
  intermittent "game is no longer running" at launch (1 of 17 launches alone, 3 of 6
  on a busy bench, where every session's probes cover every other session's sinks).
  **Sinks no longer leak (2026-10-30).** `start_null_sink` loaded a sink at every launch
  and teardown unloaded only the last, so a session's relaunches (and every crashed
  session) left same-named `a2test-*` sinks behind (28 found on the bench). A relaunch now
  reuses the session's sink, teardown unloads every module carrying its names, and a
  launch first sweeps the sinks of sessions whose work directory or sway is gone
  (`sweep_stale_sinks`; a live session's sink is never touched). **The main stream
  reaching the real output** (`20261029-201059`: first on the session's sink, 9 s later
  the same stream index on `alsa_output…`) was not reproduced: the sink was alive and
  unique at the time, and a probe on the shared server was not allowed. What is known:
  PipeWire re-links a stream to the default output when its target changes under it, and
  sinks coming and going (another job's teardown, or the leaked duplicates) are such
  changes; the guard still moves, mutes and stops it. Fewer stray sinks means fewer such
  events. If it recurs, log `pactl list short sinks` at the leak.
- **XTest input does not work.** In headless sway the seat has no devices. `xdotool`
  moves Xwayland's core pointer, and Wine even logs the `ButtonPress`, but the frame
  stays pixel-identical: with no keyboard on the seat nothing holds focus, and no
  release arrives. A virtual pointer and keyboard (`a2input`) are real seat devices,
  and clicks work. The wlr protocol XMLs are vendored in `input/` because
  `wlr-protocols` is not installed; `a2input` is rebuilt whenever its source changes.
- **The game must go through umu, as Heroic launches it.** With Proton's `wine` run
  bare, button releases are lost ("XInput2 not supported, refusing to clip", every
  frame, from the game's `ClipCursor`), so no click completes. Through umu and the
  Steam runtime the same clicks work.
- **Which process is the game.** `umu_run.py`, the proton script and `umu.exe` all
  carry `Armada2.exe` as an argument and exit within seconds. The real game process,
  argv[0] `X:\…\Armada2.exe`, appears about 4 s after launch. Matching on "the command
  line contains Armada2.exe" latches onto a short-lived one, reports the game dead
  2–8 s in, and leaves the real game running unwatched past its teardown. Only argv[0]
  identifies it. The Wine errors in `wine.log` (`failed to update … wine.inf`) are a
  red herring, not the cause.
- **The game ignores WM_CLOSE.** It is still up 20 s after one. `Quit the game`
  therefore goes through its menus: in a mission Esc, "Exit to Windows", "Yes"; on the
  main menu the Exit panel, then "Yes". `session stop` does not bother: the clone is
  thrown away and every log is already on disk, so it terminates the game (two
  sessions in 3 s); `--graceful` quits through the menus.
- **Menu buttons are the pictures.** The labels ("SINGLE PLAYER") are painted into the
  background and take no clicks; the emblem above them does. Named targets in
  `ui.json` are the pictures, in 800x600 design space. They are mapped to the screen
  with the transform the menu host (`UI.asi`) logs (`MoveWindow 800x600 @0,0 -> WxH @X,Y`).
- **OCR is a scene-text model, not tesseract.** Tesseract reads documents, dark on
  light; game text is every colour on every ground. It needed three preprocessing
  passes (as-is, background subtracted, adaptive threshold) and upscaling tuned per
  height, and still read the 21:9 mission list's "Werewolf Pack" (dark on a bright blue
  button) as "B er If Pack". Scored on 547 phrase instances in 86 bench frames across
  every screen the scenarios use, at 800x600 to 3440x1440 (labelled from tesseract's
  own readings, which favours it): tesseract's three passes found 93.6%, the best five
  of ten preprocessings 97.3%, **PaddleOCR's PP-OCRv3 100%**, in 0.8 s a frame (1.2 s
  max), with no upscaling and no false hits. It runs on `cv2.dnn`, so it needs no
  package the bench did not already have; `bench/ppocr.py` fetches its two ONNX models
  (Apache-2.0) into `~/.cache/a2test/models` on first use, pinned by revision and
  sha256. Tesseract is not kept as a fallback: it found nothing PP-OCR missed. (If it
  is ever run in parallel again for a comparison, set `OMP_THREAD_LIMIT=1`: it starts an
  OpenMP thread per core in every process, and sixteen at once finished 18 of 1720
  reads in ten minutes.)
- **In a mission the pointer moves by relative motion only.** The game keeps its own
  cursor there and moves it by (absolute pointer position - a reference point it fixes
  once and then tries to warp back to). Xwayland cannot warp a virtual pointer, so each
  absolute move arrives as a jump from that stale point: moving +50 across four times
  draws the cursor +200, +250, +300, +350 across and +100 down each time, and the
  cursor ends up in the corner at 0,0 — where it looks as if the game *hid* it, since
  a frame difference mistakes it for the animated resource-bar icon. `a2input rel`
  (relative motion) moves it exactly, so `Session.move` sends the difference from the
  last known position; only a session's first move is absolute. Wine's
  `MouseWarpOverride=disable` changes nothing, so the warp is not DirectInput's.
- **A click in the in-mission menu can miss after a long mission.** Opening the menu turns the
  engine's locked mission pointer into an arrow, and the compositor's pointer and the game's
  may then stand apart: the drawn cursor stays where the last mission click was and a press
  lands beside its button (`multiplayer-online-loss`, 2026-11-08: the exit confirmation's
  Yes three times; about one run in two on main and fo-b, none on 2026-11-06). `Quit the
  game` therefore pushes the pointer into the corner before each press (`Session.to_corner`),
  after the menu is up; a push made before Esc, while the pointer is still locked, did not
  help. Any step that clicks in a menu after a long mission may want the same.
- **OCR boxes cannot measure shape.** The same word's box can come back 28 px tall in
  one pass and 36 in another: a phantom 30% stretch. Text is only *located* by OCR in
  the reference shot. Its shape is measured by the template match, like any patch.
- **Dark art is not a pillarbox.** The main menu's plate fades to near-black space at
  21:9, and a "mostly dark column" test called that 267 px of black bar. A bar is a
  column with *no* pixel above 4/255.
- **A campaign mission's opening cinematic skips with Space**, not Esc, straight to the
  briefing, where Space does nothing: `Wait for the briefing` presses Space at every
  look (`ui.json`'s `skip`), so the briefing is up seconds after the load instead of
  ~70 s later. For anything that only needs *a map*, launch
  straight into one (`Launch: -nointro a2_borg01`): a bare argument is a mission name
  (see `platform/run-wine.sh`), and the HUD is up in ~30 s.
- **A direct map launch deals a random faction.** One run drew the Federation,
  Cardassian and Romulan HUDs across its cases, and their panels have different shapes
  (the Federation's minimap panel is about half as wide as the Romulan's). A comparison
  across resolutions then measures different sprites. Anything compared across
  resolutions goes in through the Borg campaign
  (`Include "_enter-borg-mission"`), which is always Borg. The Admiral's Log and the
  in-mission menu are shell UI and faction-independent, so they keep the fast launch.
- **Fog of war is flat grey.** A map opens scrolled to its top-left corner, so its
  unexplored area fills part of the 3D view with flat grey, and so does the minimap.
  The flat-area check will flag it. Don't use that check on a map.
- **`a2test drive` used to drive the newest active session on the machine**, and every
  case of an `a2test run` counts as one. With another job running scenarios, a `drive`
  after your own `session start` went to *that* job's game (2026-09-27: an Escape and two
  clicks landed in another job's case), and a bare `session stop` terminated a
  parallel job's session (2026-10-05). That is why `session stop` now requires an ID and
  `drive` refuses to choose among several ("Which session a command acts on").
- **The briefing's OK button did not take a click** in one session, though Esc did.
  Not investigated.
- **A clone starts with the player's own shell settings.** The game keeps the
  multiplayer name, and the rest of what the shell remembers, in `save/shell.set` in the
  game directory, in plain text at offset 0x10f. The clone copies it like everything
  else. So the Enter Name field opens with whatever the player last typed ("asdfasdfasdf"
  on this install, saved 2026-09-27), not with stock's "Player". In the 2026-10-02 sweep
  this looked like a name leaking from one session into a later clone, but it was never
  the bench's. A scenario must not expect the default name; `multiplayer-name.md` clears
  the field before it types.

## A frame that repeats

Two sessions of one scene, stopped at one moment, can draw the same picture pixel for
pixel, so that a port of the renderer can be checked against a baseline by a diff. It
takes three things, each off by default:

- **`--clock bench`** (`a2test session start`, `a2test run`; a scenario's `Clock: bench`;
  `A2TEST_CLOCK=bench`): `[Bench] Clock=bench` in the clone's `Render3D.ini` and
  `UI.ini`. Every animation of the plugins then runs on the simulation's time, which
  stands while the game is paused, cosmetic seeds are fixed, and what adds frames up
  (the nebulae's `Temporal=`) settles on one picture (`render3d/README.md` and
  `ui/README.md`, "The animation clock").
- **`Seed=`, `Step=` and `Pause=`** in the scene (`scene/README.md`, "A frame that
  repeats"): the engine's random sequences from a seed, every tick the same length, and
  the pause on a tick counted from the scene's build. `Setup:
  testbench/scene/bench-setup.sh showcase Seed=7 Step=16 Pause=200 Race=federation`.
- **Nothing by hand before the pause.** A command from `drive scene` lands on whatever
  tick is running; the camera and every order belong in the scene file.

`bench-determinism` is the regression scenario: a shot of the paused frame, another 3 s
later, then a second launch of the same clone and a third, compared with `Expect shots
"A" and "B" to match`.

Measured at 1280x720, two launches each, the shot 4 s after the pause, mean absolute
difference over every channel (0..255), the largest difference, and the share of pixels
that differ (2026-10-22):

| Scene | Before: wall clock, `scene pause` 15 s after the build | Seed, Pause, wall-length ticks | + `Step=16` | + per-object seeds from handles, the engine's sprite animation on the sim time: today |
|---|---|---|---|---|
| `showcase` | 3.516, 254, 15.8% | 0.557, 255, 9.5% | 0.159, 211, 2.9% | **0, 0, 0%** |
| `nebula` | 0.220, 253, 16.7% | | 0, 0, 0% | **0, 0, 0%** (`Step=16` run) |
| `firing` | 0.511, 254, 5.3% | | 0, 0, 0% | **0, 0, 0%** (`Step=16` run) |

What each step took out: before, the battle was simply at another moment, and the
stars of the sky stood elsewhere on each launch (the engine lays them out from a
sequence seeded by the wall clock as the mission loads). With a seed and a fixed tick
count the stars matched but torpedoes did not: the game's tick is as long as the frame
that ran it, so tick 200 was 4.3550 s of simulation on one launch and 4.3484 s on the
next. With `Step=16` both were 3.7 s exactly (`0x406c8b57`), and what was left was the
torpedoes' starbursts and the phasers' texture, animated by the engine's sprite clock
and seeded from heap addresses. Within one launch, before: `nebula`'s paused frame still
moved (0.145, 4, 29.6% of pixels, 3 s apart: the gas's frames adding up); with the bench
clock nothing moves. The clock's own share, `showcase` with everything of today but
`--clock wall`: 0.122, 200, 1.9% between launches (the shots' sprite animation and
address-seeded flicker), which is why `bench-determinism` allows a mean of 0.01 at most
between launches and 0 within one; it passed at 0 (run 20261022-225239, 123 s).

## Operating the game: what agents learned

Lessons from agents driving the game on the bench, kept so the next one need not
re-learn them. Recipes for staging particular things are in `operating/`, one file
per topic: `construction.md` (a station built by a construction ship, sparks),
`special-weapons-and-mining.md` (mines, model-drawn special weapons, mining beams),
`special-object-effects.md` (Computer Override, Energy Dissipator, Psionic
Disruption), `stations-ghosts-holograms-evolver.md` (the build ghost and height
posts, a hologram, the Evolver, a survey of what no module draws).

- **The bench's GPU is the user's.** A GPU hang in one bench game (2026-10-15) reset
  the GPU, killed every bench game and crashed the user's desktop compositor. Run one
  game at a time (`a2test run -j 1`; a scenario with a judged step also runs its 4:3
  reference case), stop each session as soon as you have what you need, run at 720p
  (`--res 1280x720`) unless fine detail is judged, and keep every new shader pass
  fixed-cost. A session whose game died shows "game not running" in `session list`;
  `session stop` still cleans it up (exit code 2 then).
- **Starting takes one to three minutes** (clone, both installs, the first tick), so
  `session start` can outlast a 120 s tool timeout: start it in the background and
  wait for `stop it:` in its output. The scene is built 30-60 s after that: wait for
  `scene ready` in the clone's `Scene.log`, not a fixed time.
- **Without a scene the 3D view is grey**, in stock too: a bare `-nointro a2_borg01`
  shows the HUD over nothing. Always stage with `SCENE=` (`scene/README.md`).
- **`Setup:` runs from the checkout `a2test` runs from**, not from `--install`: a scene
  or scene command that exists only in a copy is not found. Use an existing scene and
  `Scene "spawn ..."` steps, or a temporary copy of the scenario with an absolute
  `Setup:` path. `a2test run` takes a scenario by path.
- **`--install` runs that tree's `./install`, which builds into it**: for a stock
  comparison install a reflink copy of a pristine tree, never the tree itself.
  Several cases may install one tree at once (`-j`): the builds write their
  temporaries under names of their own and rename them into place, or take a lock
  (`build/.build.lock`), and cargo locks its target directory. A build script that
  writes a fixed temporary name into the tree (`mod.rs.new`, until ui 0.20.1) fails
  one of them.
- **A start view is not a place to click**: the start position is dealt at random and
  the camera can open zoomed in or out. Press Home (`center_player`, "Recenter camera
  on mission start") first, which sets the camera's place and zoom, click where the
  unit is after it, and check the selection in `UI.log` ("info: ... | Assembler |")
  before going on (`ui-hud-bar.md`, `qol-refused-advisor.md`).
- **A stock reference in the same setup** (`--install` cannot go with `--mod stock`):
  `session start --no-launch`, set `Enable=0` under `[Render3D]` in the clone's
  `Render3D.ini`, then `drive launch -nointro a2_borg01`.
- **A/B at the same moment**: a module key with `Reload=1` is read again while the game
  runs (read again every ~2 s); `scene pause`, shoot,
  switch the module off, wait for the log to say so, shoot again. Rendering continues
  while paused. Cloud particles drift while paused in stock, so that side moves.
- **Scenario pacing**: `spawn X; select X` on one line selects nothing (spawn, wait a
  second, then select); a `special` fired in the second its shooter spawned answers
  "fired" but does nothing (wait 2 s); button-bar clicks need a second between them.
  `answers "fired"` also matches "NOT fired": check `", fired"`.
- **A key cannot be held.** Wine under Xwayland lets a held key go at once: `a2input`'s
  `keydown` (and `xdotool keydown` on the session's display) reach the game as one tap
  (a held arrow scrolls one step; a held Tab is never seen held). A scene command that
  sets what the engine reads stands in where a step needs a key held:
  `Scene "waypoint-key on"` for Tab's move paths (`render3d-move-paths.md`).
- **Escape during placement opens the OPTIONS menu**, not a cancel, and `Scene.asi`
  stops reading commands until "Return to Game" is clicked.
- **Agent sandboxes** may refuse shell lines that mix variables with `sed`, loops of
  `drive` commands or heredocs: put the sequence in a small script and run that.
- **Find units by what they are, not where they are.** `a2test drive --session ID objects
  ships mine` (with `Scene.asi` in: `--install testbench/scene`, or `Setup:
  testbench/scene/bench-setup.sh game` on any map) lists every object with its handle, ODF,
  class, team, position, hull and shields; `scene "select #<id>"`, `"select+ #<id>"`,
  `"camera on #<id>"`, `"goto #<id> world X Y Z"` and `"attack #<a> #<b>"` act on them
  through the engine's own selection and order paths. In a scenario: `Select the ship of
  class "Mediterranean"`, `Wait up to 60 seconds until a ship named "rig" is within 100 of
  3500,0,3000` (`scenarios/README.md`, "Objects"). A box drag by an agent was the slow,
  flaky way to select one ship; a start fleet's ships change places from game to game.
- **Handles are large unsigned numbers** (`#2147516417`): the top bit is set. Copy them
  from the list, never from a hex `query` line.
- **A paused game still takes Scene commands**: with no tick for 500 ms the plugin reads
  `Scene.cmd` from the camera hook (Roots' tutorial briefing pauses the simulation).
- **Roots goes straight into a map** (`Launch: -nointro tutorialgameplay.bzn`, `.bzn` and
  all; or an Instant Action save, `save\<name>.sav` with its `.ias`): walk Roots' menus
  only where the menus are what is tested ("Roots straight into a map, and scenes on
  Roots"). Roots' `federation` race is the Observer: `Race=unitedfederation`.
- **A Roots scenario that points at the HUD sets Display8's `OneWindow=0`** (`display/bench-mode.sh
  stub Backend=vulkan OneWindow=0 ...`). With one window (#127, Display8's host keeping Roots'
  device windows as children, the shipped default) the game's own pointer
  (`DisplayInterface::s_mousePos`, which `UI.log`'s `bar: hover` lines give) stays where it started,
  12,12 canvas, through every bench move, corner push and click, so no stock button is hovered,
  clicked or ringed; the window's pointer, which the UI reads, still moves. With `OneWindow=0` it
  follows the bench (`fo-ui-bar-grid`, 2026-11-07). The user's own game with one window hovers
  normally (its `UI.log`), so this is the bench's virtual pointer and the child window, not the
  game. Scenarios that only press keys and use `Scene.asi` keep the default.
- **After a direct launch, push the pointer into the corner before aiming at anything**
  (`Move the mouse into the bottom right corner`). No menu has moved the game's own
  cursor, and in a mission it moves by relative motion only, so the first moves land
  elsewhere: on `fo-ui-bar-grid` the UI saw the hover at the right cell while the game's
  cursor sat at the top of the screen, and neither FleetOpsHook's range ring nor the
  tooltip came up.
- **Say what you are doing**: `a2test drive --session ID note "what, and why"` when
  you start driving a session and whenever your intent changes (a new scene, a new
  question, waiting on a build). The dashboard shows the latest note as the session's
  intent line, with its age, and every note in its timeline, so the user and the other
  agents on the bench can see what each game is for. `session start --note "..."` gives
  the first one. A note is a line in the session's log like any drive command; it
  touches nothing in the game.

## Which executable ran

At session start the bench reads the clone's executable (the game descriptor's,
`games/armada2.toml`: `Armada2.exe`; `./a2test --game <id>` or `A2_PROFILE` picks another
game, whose executable it launches and matches processes by) and records
`exe: {name, sha256, timestamp, image_size, sections}` in `session.json`, notes it in
the session log, and copies it into each case's `result.json` and the run's `report.md`.
`timestamp`, `image_size` and `sections` are the executable's identity, as the plugins
read it from memory and log it (`engine: Armada2.exe timestamp 0x…, image size 0x…,
sections 0x…`, the executable named by the matched build's `exe`, else by its own file
name; `crates/a2engine/src/pe.rs` is the reader, `bench/session.py`
`exe_identity` its offline twin), so a log line and a report can be compared by eye. The
sha256 is the bench's alone: plugins never hash the file, and it is not a run-time key
(`profiles/gog-1.1/build.toml` lists it as information). `Expect "Display8.log" contains
"engine: Armada2.exe timestamp 0x3c4c76bd"` checks a plugin logged it.

### The symbol profiles, offline and on the bench

`./a2test syms [--exe PATH] [--build B] [--plugin P] [--record] [--json]` (`bench/syms.py`)
checks `profiles/` against an executable file, read only (default `$A2_GAME/Armada2.exe`):
it identifies the build, then runs every plugin table's hooks through the resolver of
`tools/engine/resolve.py` (the algorithm the plugins run, so the same stand-down reasons),
mapping addresses to file offsets through the sections. It prints each table's
`symbols: N/M` line, each hook `ready` or its reason, and the total. `--build` forces a
build's profile onto the exe (the wrong-profile test), `--record` appends the exe's
sha256 to `[[known]]` of the matched build (it refuses an unknown one; the line is
information, never a key), `--json` prints the same as data. It cannot see what changes
at run time (FleetOpsHook, the widescreen `.asi`): the plugin's own log is for that.
`tools/engine/negative.sh` runs it on scratch copies of the exe (timestamp changed,
one checked entry changed per plugin file, a forced child build, `--record`): offline,
no game running.

The bench's negative cases use two `Setup:` scripts of `tools/engine/`, which chain to
the next script as `display/bench-mode.sh` does. `bench-exe.sh stamp` flips one bit of
the PE timestamp of the clone's `Armada2.exe` (written beside it and moved over its name,
so the install's file is never written even if the clone shares its blocks):
`engine-unknown-build`. `bench-mismatch.sh <globs>|by-player` writes the clone's
`A2EngineTest.ini` (`[Test] Mismatch=<globs>`, `*` only): the hooks named stand down as
a failed check would, on a stock exe. With `by-player` the scenario's `Players:` name
picks the globs, so one file runs variants side by side (`engine-mismatch`: `display`,
`radar`). A `Players:` list is one game each, so the variants that need a third or fourth
game are their own files, pending the packages that put their plugin on a profile:
`engine-mismatch-hulls` (render3d, 8e) and `engine-mismatch-cplugins` (QOL, rules, Online,
8d). The Display8 shell under a forced `display.modes` is not the engine's.

### What changes in memory: MemDiff.asi

`a2test syms` reads the file; what another module rewrites of the exe at run time
(Fleet Operations' `FleetOpsHook.dll`, the widescreen `.asi`, our own hooks) only the
running game shows. `testbench/memdiff/` (`MemDiff.asi`, `--install testbench/memdiff`,
clones only; the ASI loader goes in beside the exe where a clone has none) compares the
image's sections with the exe's file at its own load and at 1, 3, 10, 30, 60, 120, 240,
480 and 900 s, and writes `MemDiff.log` beside the exe: which of `FleetOpsHook.dll`,
`Win2kDisableTaskSwitch.dll`, `d3d8`, `d3d9` and the D3DX DLLs were loaded when it was, the
module list in load order, and per pass the changed ranges (section, addresses, the first
bytes before and after, and for a rel32 `jmp` or `call` the module it now leads into),
logged only when the set changed. The import table is skipped (every import hook writes
it), and writable data is compared only at load (the game writes it as it runs). The
ranges are named by function offline, against the map, outside the repository (hard
rule 9). On stock 1.1 with nothing else installed it shows the widescreen patch's two
words in `.text`, from its first second on: the control.

## Frame dumps

    ./a2test drive --session ID dump NAME      # or a scenario step: Dump the frame called "NAME"

A grim shot is 8 bits, after the swapchain and the compositor. A dump is read from
inside the game, byte for byte: `Render3D.asi` writes its HDR scene target, each bloom
level (PFM, float RGB) and the back buffer after its tone map (PPM), and `UI.asi` the
back buffer as presented, HUD and UI included (PPM). What each file is, and how it is
read back, is in `render3d/README.md` and `ui/README.md`, "Frame dumps". The dumps are
meant for `a2test baseline compare`, which reads PNG, PPM and PFM: a port of the
renderer is checked against them stage by stage, so a difference shows where in the
frame it starts.

`dump` (`bench/dumps.py`) writes the trigger files `Render3D.dump` and `UI.dump`, each
holding `NAME`, into the clone for every plugin installed there, and waits up to 20 s
for each plugin to take its trigger and write its sidecar. It then moves the new files
from the clone's `Dumps/` into the session's `dumps/NAME/`, writes a PNG preview beside
each (`*.pfm.png`, `*.ppm.png`; a PFM clamped to [0, 1], a bloom level stretched to its
99.9th percentile so it can be seen), and prints and logs each file's size and its
min/mean/max. It fails when no plugin dumped, with the reason: neither is installed,
or a trigger was never taken. **Render3D dumps only in a mission's main 3D view**, so in
the menus only the UI's comes back (a warning, not a failure). Files a trigger written
by hand leaves in `Dumps/` are gathered into `logs/Dumps/` when the session stops.

**A dump is not a grim shot with more bits.** Measured on `showcase` at 1280x720
(2026-10-22): the UI's presented PPM against a grim shot of the same paused frame
differed by a mean absolute 3.26 (max 10, 8% of pixels equal), and the difference was
one fixed curve per channel: every value of the PPM went to exactly one value in the
shot (2 to 3, 10 to 13, 80 to 90, 255 to 255), and mapped through that curve the two
were identical. Something after `Present` (the swapchain, the compositor; a gamma ramp
would do it) lifts the frame. So compare dumps with dumps, and shots with shots.

## Recording a frame of gpu calls

    ./a2test drive --session ID record NAME    # one frame of render3d's and the UI's calls
    gpu/replay.sh NAME                         # drawn again with no game: vulkan
    ./a2test baseline diff $A2_DATA/replays/NAME/game.ppm $A2_DATA/replays/NAME/replay-vulkan.ppm

`record` (`bench/record.py`) writes the trigger `Gpu.record` (the name and a time, so
each request is new) and waits up to 180 s for every installed plugin to write its
stream and the UI to dump the frame it recorded, then moves the recording from the
clone's `Dumps\NAME\` into `$A2_DATA/replays/NAME/` (a time is added when that exists),
with `game.ppm` (the frame as the game presented it), the clone's `Display8.ini`,
`Render3D.ini` and `UI.ini` (the replay draws with the same Display8
settings) and `meta.json` (the session, its installs, the time). It prints each
plugin's sidecar: records, snapshots, and what could not be read back. A recording holds
the game's textures, so it lives in `A2_DATA`, never in a checkout.

The plugins record only on Display8's **Vulkan backend** (`display/bench-mode.sh stub
Backend=vulkan PixelCentres=d3d9 ...`, which puts the game on lavapipe); on another
backend `record` fails, saying so. It was proven on a paused mission scene. What is
recorded, how it replays and what it cannot hold: `gpu/README.md`, "Record and replay".
The replays run on lavapipe with the validation layer, never on the GPU, and need no
session: `gpu/replay.sh` brings up a headless display of its own.

## The stretch measurement

Every aspect fix in this project keeps the vertical axis as stock draws it and corrects
the horizontal. Between the 4:3 reference and any other resolution, whatever is drawn
right has therefore scaled by exactly `H / H_ref` on both axes. `vision.measure_stretch`
fixes the vertical factor there and template-matches the reference patch across a
range of horizontal factors. It reports the best one: 1.00 is undistorted, and stock's
HUD at 21:9 should read ~1.79. It recovered a synthetic 1.344x stretch as 1.34, at a
correlation of 0.995. Text uses the same measurement, on the patch around the phrase
that OCR locates in the reference. `stock-control.md` is the control that shows the
measurement can fail.

**What the reference is.** For the HUD, cursors and font the baseline is **stock at
800x600**: the shape and resolution the original game was designed for. Refit 4:3
is not a baseline, because the mod changes things at 4:3 too (the font is condensed at
every resolution), and a comparison against it would pass anything the mod gets
consistently wrong. At 800x600 the front end's own 800x600 mode fills the screen, so
clicks map 1:1 and the game quits through its menus. At 1600x1200, stock did neither.
`hud.md` says `Reference: 800x600 stock` and `Stock shell: embed`.

## Baselines

A port of the renderer (render3d and ui onto a shared `gpu` crate, then Vulkan and
Direct3D 12) is right when it draws the same pixels. That is checked against
**baselines**: named sets of frames, kept with their provenance, and a pixel diff
against them (`bench/baseline.py`).

    ./a2test baseline record pre-gpu --from SESSION_ID --shot orbit --shot wide
    ./a2test baseline compare pre-gpu --from ~/.local/share/a2test/results/<run>/<scenario>/1280x720
    ./a2test baseline diff a.pfm b.pfm --gif        # any two frames, dirs, sessions or baselines
    ./a2test baseline list
    ./a2test baseline show pre-gpu

**Where they live.** `$A2_DATA/baselines/<NAME>/` (`A2_BASELINES` overrides): one file
per shot, copied as it was (PNG, PPM or PFM), and `meta.json`. Each shot there carries
its own provenance: when it was recorded, the bench's commit, the `installs=` commits
of the session or case it came from, its resolution, mod state, scene and session. A
frame is game-derived, so neither a baseline nor a comparison's output may go into a
checkout (hard rule 8): the tool refuses a path inside one. Comparisons write to
`~/.cache/a2test/baselines/<time>-<name>/` (or `--out`): a heat map and a side by side
per shot, `compare.json` and an `index.html`.

**Where frames come from** (`--from`, and both sides of `diff`): an image file, named
by its stem; a case directory of a run or a session, whose screenshots are named as the
step log names them (the last of each name) and whose `.ppm`/`.pfm` dumps anywhere
under it are named by stem; a scenario or run directory holding one case; any other
directory of images; a session ID, live or ended; or a baseline's name. `record` adds
to a baseline and refuses to replace a shot it holds unless given `--force`.

**Vulkan on the bench.** A game whose clone's `Display8.ini` says
`Backend=vulkan` or names Vulkan or `auto` (the shipped default) runs on the user's GPU
with the Khronos validation layer on, in every launch path (sessions, `a2test run`, films,
the recorder): at launch `Session.launch` sets `Validate=1` in the clone's `Display8.ini`
(beside the game's executable, so under `Data/` on Fleet Operations: Roots; never a real
install) and `bench/session.py`, `vulkan_env`, puts `VK_INSTANCE_LAYERS` in the environment.
`logs/launch-env.txt` has a `vulkan validation: on|off` line and the session log says
so too, so errors are caught before they can hang the GPU. Flags of
`session start`, `run` and `drive`-less runs: `--vulkan-device lavapipe` (or
`A2TEST_VULKAN_DEVICE=lavapipe`) puts it on lavapipe, Mesa's CPU Vulkan
(`VK_DRIVER_FILES`, `VK_ICD_FILENAMES`, `Device=llvmpipe`); `--no-validate` (or
`A2TEST_VULKAN_VALIDATE=0`) drops the layer, for timing runs. Keep 1280x720 and stop
sessions promptly: a GPU hang has crashed the desktop. Judge a lavapipe run against a baseline taken
on the GPU (`p10-vk-*`, which replaced `pre-gpu-*`), not against a run on another driver: the retired Direct3D 9 path on lavapipe
drew the port scenes visibly differently from the GPU's (`port-nebula` at RMSE
25.8, `port-firing` 7.0), while render3d on Vulkan on lavapipe is within 1 to 2 of the
GPU's (`gpu/README.md`, "Measured"). A whole campaign mission does not load on
lavapipe on either backend (32-bit address space, likely); on the GPU it does.

**Direct3D 12 on the bench** (`Backend=d3d12`) runs through Proton's vkd3d-proton on
the GPU; there is no CPU driver for it here. With `Validate=1` the game gets the Khronos
layer under vkd3d-proton, writing `logs/vvl.log` (`vulkan_env`), but its messages do
not come through the 32-bit winevulkan and vkd3d-proton has no Microsoft debug layer
(`display/README.md`, "Direct3D 12"): judge a run by its pictures against the GPU's
baselines.

**What the numbers mean.** Every frame is compared as RGB; an alpha channel is dropped,
and the report says so.

| Number | What |
|---|---|
| `rmse` | root mean square of every channel's difference, in 1/255 |
| `max` | the largest single channel difference, in 1/255 |
| `over` | pixels where any channel differs by more than `--threshold` (default 2/255), as a count and a share of the frame. Strictly more: a difference of exactly the threshold is not over it |
| `psnr` | 20 log10(255 / rmse), in dB; `inf` when identical |

A PFM (float, the HDR scene target and the bloom levels) is compared in linear values:
`linear rmse` and `linear max` as stored. The other four are then measured after a fixed
tone map (Reinhard, x/(1+x) per channel, times 255), so the same `--threshold` and
tolerances read the same way for a float frame as for an 8-bit one. Frames of different
sizes, or an 8-bit frame against a float one, are not compared; that is a failure with
its reason, never a number. PFM rows are stored bottom to top and the sign of its scale
is the byte order (negative: little-endian); the reader undoes both, and the self-test
checks it against hand-made bytes and against OpenCV.

**The heat map** shows each pixel's largest channel difference (linear for a PFM) on a
square-root scale up to that frame's own maximum, so that one changed pixel still
shows. It is drawn over a dimmed grey copy of the baseline, and identical pixels stay
grey. The legend under it gives the scale. `--gif` adds a two-frame flicker GIF
(ImageMagick): a one-pixel shift that a heat map shows as an outline is obvious there.

**Pass or fail.** `--rmse X` and `--max-over N` (a count, or `P%`) are the tolerances.
With neither, no pixel may be over the threshold. `compare` and `diff` exit 0 when
every shot is within tolerance, 1 when any is not (or a shot is missing, or the sizes
differ), and 2 on a usage error such as a missing baseline.

**In a scenario** (`scenarios/README.md`, "Baselines"):

    1. Take a screenshot called "orbit".
    2. Expect the screenshot "orbit" matches baseline "pre-gpu" within RMSE 0.5.

A missing baseline fails the step and says how to record it. The report shows the
numbers and links the heat map and the side by side, kept in the case's `baseline/`.

**Why not the judge.** A judged step asks a model whether a picture looks right. A port
is right only when it draws the same pixels, and a model cannot see a half-texel shift,
a channel swapped in one material, or bloom 3% too strong. It passes all three, and
each costs money and time. The diff is exact, free and the same on every run. It
also gives a number to track: before/after a refactor, and backend against backend.

**The noise floor.** Measured on `showcase` at 1280x720, paused with `scene pause`
(session 20261022-214129-23171): shots taken 2 s and 5 s apart in one pause are
identical, rmse 0 and no pixel over 2/255. One second of simulation between two shots
(`scene resume`, then `pause`) gives rmse 15.4/255, max 254/255, 10.9% of pixels over
2/255. The beams, shields, sparks and the planet's clouds have moved, and the sky has
not. So a paused frame is stable within a launch. What is not yet measured is two
launches of the same scene, or two builds: the cosmetic simulation, its particles and
the march's thresholds run on the sim clock, so a baseline compares only frames taken
at the same tick, with the same camera. Until the render is deterministic across
launches, a tolerance has to sit above that floor. Once it is, the default (nothing
over 2/255) is the target.

`python3 testbench/bench/baseline_selftest.py` checks every number, the readers, the
exit codes and the steps on synthetic frames, with no game.

## Judged and agent steps

Steps that name no measurable check go to `claude -p` (`bench/judge.py`). A judged
assertion reads the screenshot and the same-named reference shot, and returns pass,
fail or inconclusive, with its reasoning and cost in the report. An agent step drives
the live session through `a2test drive` until it reports done or failed; every command
it runs is logged like any other. `--no-claude` turns judged steps into REVIEW, left
for a person, and makes agent steps fail. The model is **Sonnet** (`--model sonnet`) for judged and agent steps alike. `A2TEST_MODEL` picks another, and `A2TEST_MODEL=` (empty) leaves it to the `claude` CLI's default. The judge
prompt carries a short brief of what is *supposed* to look odd (pillarbox areas, fog of
war, the 21:9-tuned font). Add to it when it flags something known.

## Watching

**`./a2test watch`** serves the bench dashboard on `127.0.0.1:5950` and opens it as a
Chromium `--app` window (`--no-open` only serves it; `--port` or `A2TEST_WATCH_PORT`
moves it). It shows what is happening on the whole bench, whoever started it, and
touches no session: input is disabled at the VNC server, and Ctrl-C (or closing the
window) stops only the `wayvnc`s it started. The page (`bench/dash.html`) needs nothing
from the network: noVNC is vendored in `vendor/novnc-1.6.0/` (MPL 2.0, its `SOURCE.txt`
lists every file's hash), and the type falls back to the system's fonts.

**From the app launcher.** `./a2test watch --install-desktop` writes
`~/.local/share/applications/a2test-watch.desktop` ("Armada II Bench Watch"), whose
`Exec=` is the absolute path of the **main checkout's** `a2test`, whichever worktree it
is run from (the main worktree is the parent of git's common dir), so the launcher
always shows the bench as `main` has it; `--uninstall-desktop` removes it. Re-run it if
the checkout moves. The entry runs `a2test watch --desktop`: output goes to
`~/.cache/a2test/watch-desktop.log` instead of a terminal, a failure is a
`notify-send` with the log's last lines, and if a watcher already holds the port it
brings that one's window forward instead of failing (on Hyprland by its class,
`chrome-127.0.0.1__-Default`, with the Lua dispatcher of 0.55+ or the older syntax;
`hyprctl` exits 0 either way, so its `ok` is what is read; elsewhere it opens the page
with `xdg-open`).

- **Header**: CPU (the 1-minute load over the cores), memory, swap and, on amdgpu, the
  GPU's busy percentage and VRAM (`/sys/class/drm/card*/device/gpu_busy_percent`,
  `mem_info_vram_used`/`_total`; the two gauges are hidden without them). Green under
  60 %, amber to 85 %, orange-red above. The slots held and waiting, and the LLM
  judge's tokens today.
- **On the bench**: one column per *job*, not per slot: a run's cases, a film's players,
  ab.sh's sessions are one column, with a view per slot. A free slot is a dashed column
  that says why nobody has taken it. One job alone is shown wide; otherwise a column can
  be maximized, with tabs **Status** (a run's cases, steps and phases; a session's
  intent, counters and timeline; a film's takes; an A/B's plan), **Logs** (the tail of
  its `log.txt`), **Baseline** (every compare against a baseline: the scenario steps and
  `a2test baseline compare --from` runs on its frames) and **Dump** (its `dumps/NAME/`).
- **Queue**: the waiters, oldest first, each with the reason it waits, worked out from
  the rules in "Game slots" (all or none, only the oldest tries).
- **Recently finished**: jobs that ended in the last 2 h, with how they ended; a row
  opens the run's report.

Where it reads each part (`bench/dash.py`, no game needed to check it:
`python3 testbench/bench/dash_selftest.py`, which also serves its fixtures with
`--serve NAME` for a look at the page):

| Part | Read from |
|---|---|
| slots held | `/proc/locks` (no lock is taken, so a watcher never makes a waiter miss its turn); `slot-K.json` for who |
| queue | `waiters/*.json`, and the job each names |
| jobs | `~/.cache/a2test/jobs/<id>.json`, written by `a2test run`, `session start` and `a2film` (below) |
| a run's progress | its cases' `steps.jsonl` and `result.json`; the scenario file for the steps to come, its `## ` headings as phases (else one phase per screenshot) |
| a session | its `steps.jsonl`: drive commands (each record carries the command line), notes, bench lines |
| a film take | the phase `a2film` writes into its job (queued, starting, scene, setup, recording, finishing, done) |
| a perf A/B | an `ab.sh` among the session's parent processes; its `sides.tsv` and the logs in its output directory |
| baselines | the case's checks with `how` naming the baseline, and `~/.cache/a2test/baselines/*/compare.json` naming a frame of the session |
| judge tokens | `~/.cache/a2test/judge-usage.json`, summed per day as each `claude -p` call returns (`modelUsage`: input with the cache reads and writes, and output) |

**Live and snapshots.** Only the maximized column streams live (noVNC over a WebSocket
the watcher bridges to a view-only `wayvnc` it starts when the column opens and stops
20 s after the last viewer leaves). Every other view is a JPEG snapshot, taken with
`grim` when the page asks for it and the last one is over 5 s old, kept in memory and
never written to disk. **While a perf A/B runs nothing streams live**: the page shows
snapshots, and the watcher refuses the WebSocket and stops its `wayvnc`s, so encoding
cannot skew the frame times being measured.

A snapshot costs, measured on a 1280x720 session (2026-10-22, ten each, medians): **10
ms of CPU and 17 ms wall, 61 KB**, as a full-size JPEG (quality 75). Asking grim to
scale makes it dearer, not cheaper, since it scales on the CPU: 23 ms of CPU at `-s
0.75`, 105 ms at `-s 0.5`; a PNG is 242 ms. So snapshots are taken at full size: one
every 5 s is about 0.2 % of one core per 720p session, and a 3440x1440 game (5.4 times
the pixels) roughly 1 %. Nobody looking means no snapshot at all. `/api/snapcost` on
the watcher lists what each one cost.

**Idle.** A session with no drive command (or drive note) for **10 minutes** is shown
idle: an amber edge, a still dot and a desaturated view, and the time it has held its
slot while others wait. It is a state, not an alert. The threshold sits above every gap
between commands in the bench's session logs so far (729 gaps: median 2 s, 99th
percentile 124 s, longest 429 s, measured 2026-10-22), so an agent that is still at work
does not read as idle. Runs, films and A/Bs are driven by the bench and never idle.

**Who started it.** `a2test run`, `session start` and `a2film probe`/`take` record, as
they start, who started them (`bench/who.py`): the checkout's worktree, branch and
commit (`-dirty` with uncommitted changes), and, from the environment Claude Code gives
every command it runs:

| Recorded | From | Reliable? |
|---|---|---|
| the Claude Code session | `CLAUDE_CODE_SESSION_ID` | yes; a subagent's commands carry its main session's id |
| main session or subagent | `AI_AGENT` ends in `_agent` only on a subagent's commands | yes (Claude Code 2.1) |
| which subagent | its worktree, `.claude/worktrees/agent-<id>` | only when it works in a worktree of its own; not in the environment |
| the parent's worktree | the main session's transcript, `~/.claude/projects/<its cwd, every non-alphanumeric as ->/<session>.jsonl`, matched against `git worktree list` | yes, while the transcript exists |
| attended or not, a background session's name | `CLAUDE_CODE_SESSION_ATTENDED`, `CLAUDE_JOB_DIR/state.json` | yes |
| by hand | no `CLAUDECODE` in the environment: the user's name | a script a person ran counts as by hand |

The column shows `Claude Code <session>`, `subagent of <parent's worktree>` or `by hand ·
<user>`, then `worktree @ commit`; hovering it gives the whole record. A session a run or
a film starts belongs to that job (`A2TEST_JOB` in its environment), and a session under
`render3d/perf/ab.sh` to the A/B. A checkout from before this records nothing, and
shows as "not recorded" with the worktree its slot names.

`--vnc` (per case) or `session start --vnc` starts a view-only `wayvnc` on the headless
output: `vncviewer localhost:5910` (the port is printed; it counts up if busy). `--record`
writes each case to `run.mp4` with `wf-recorder`. All are optional and need `wayvnc`
(and `wf-recorder`, or a viewer such as `tigervnc`). Without them the bench warns and
carries on; without `wayvnc` the dashboard shows snapshots only.

The WebSocket bridge is the watcher's own (`bench/watch.py`, stdlib only) because
**`wayvnc --websocket` segfaults on the first client** (wayvnc 0.10.1 with neatvnc 1.0.1:
a call through a null pointer in `libneatvnc`). It answers as HTTP/1.1, because Chromium
refuses an upgrade answered as 1.0. noVNC is vendored as its ES-module source
(`core/rfb.js`) because its npm package is CommonJS and jsdelivr's `/+esm` fails to
bundle it.

## Game slots

Several agents run the game on the bench at once, from separate worktrees and processes
(`a2test run --jobs`, `a2film probe --jobs`, interactive sessions), and the machine
carries only so many games: four at once killed two stock probes. So every place that
starts a game takes a **slot** first, from one queue shared by the whole machine
(`bench/slots.py`). When all are taken it waits, and prints who holds them.

- **How.** `N` files `slot-0` ... under `$A2_SLOTS_DIR` (default `$XDG_RUNTIME_DIR/a2-slots`,
  else `$A2_DATA/locks`). A slot is taken while some process holds `flock` on its file. The
  kernel drops the lock when the last holder exits, a crash or `kill -9` included, so a
  slot never stays taken by a dead process. `slot-K.json` beside it says who has it (pid,
  worktree, label, since); it is information only, and the lock is the truth.
- **What holds a slot.** A bench session, from before its clone to its teardown: the file
  descriptor is inherited by the session's sway and game launcher, so the slot outlives
  the `a2test session start` that took it and is freed by `session stop`, or by the
  session's processes dying. `a2test run` takes one per case, `a2film` one per take.
- **Several games at once.** A case with `Players:` and an a2film shot with `Players`
  take all their slots in one request: all or none, and only the oldest waiter tries.
  Two such shots therefore cannot each hold one and wait for the other, and a shot that
  needs two slots is not overtaken for ever by single games. A request for more slots
  than exist is refused (raise `A2_SLOTS`). The cost is that a small request waits behind
  a large one in front of it.
- **How many.** `A2_SLOTS` in the environment, else `A2_SLOTS=3` in
  `~/.config/armada2-refit.conf` (the file `a2env.sh` reads), else a default from the
  machine: one game per 4 cores and per 5 GiB of memory, from 2 to 3 (3 on 12 cores and
  15 GiB). The GPU is not measured. `--jobs` above the count just queues. Every process
  should see the same count; one that is set lower or higher takes slots by the number it
  believes in.
- **Where it looks.** `A2_SLOTS_DIR` moves the files; `A2_SLOTS_POLL` (default 1 s) is how
  often a waiter looks.
- **`./a2test slots`** (and `./a2film slots`) lists the slots, their holders and the
  queue. A waiter prints the same holders when it starts waiting, and every 30 s.
- **Old code.** A checkout from before 3.31.0 does not know the slots and neither takes
  one nor is stopped by them; only processes running this code queue.

`python3 testbench/bench/slots_selftest.py` checks all of it with dummy processes
and no game.

## The legacy plugins

`HUD.asi`, `GridLayout.asi` and `Menus.asi` left the repository in 15.2.0, and the Direct3D 9
chain and `dxvk.conf` in 15.6.0 (`retire/` takes them out of an old install). The bench
still needs the plugins in three places, so
`bench/legacy.py` builds them once from the last tag that has them (`v13.51.3`: `git
archive` of `menus hud grid csdk` into a scratch directory, never a worktree) and caches
them in `$A2_DATA/bench/legacy/<tag>/`, with the tag's `hud/` scripts and the vendored
chain DLLs. It is our code, compiled; nothing of the game is in it.

- `Stock shell: embed` (a stock reference case): `Menus.asi` with `Embed=1` and nothing
  else, so the stock menus take clicks (`session.embed_stock_shell`).
- `display/bench-abi.sh old-display`: the old Display8 forwards, and needs `Menus.asi` to
  raise the shell's 800x600 mode (`legacy.py install <game> menus`). A clone with a
  `d3d9.dll` of its own gets the `d3d9=n,b` override; no other clone has one.
- `retire-old-install`: `testbench/scenarios/retire-old-install.sh` (its `Setup:`) seeds
  an old install (`legacy.py seed`), runs `./install` and compares with the stock clone.

`python3 testbench/bench/legacy.py ensure|install|embed|seed` is the whole interface.

## Requirements

`sway`, `grim`, `python-opencv` (numpy with it; its `dnn` module runs the OCR models),
`wayland-scanner`
and `cc` (for `a2input`), `pipewire`, `wireplumber`, `pactl` and `pw-dump` (the private
audio server), Heroic's Proton-CachyOS and umu, and `claude` for
judged and agent steps. Optional: `wayvnc` (for the dashboard's live view and `--vnc`,
with Chromium for `watch`'s window), `wf-recorder`, `tigervnc`. The texture
pipeline's "no numpy" rule is about what that pipeline may assume. The bench is
separate and needs opencv.

## Further improvements

Not built yet. Each is recorded with what is known so far.

**Sonnet, checked against Opus.** The judge runs on Sonnet; Opus, the CLI's default
here, costs $0.11–0.21 per judged step. Haiku was considered, but the judgments that
matter are fine ones: a panel a few percent off, or a small copy of the log in a
corner. A false pass there costs more than the tokens saved. Still open:

- Re-judge stored shots from past Opus runs with Sonnet and compare the verdicts,
  including the known failures (stretched HUD at 16:9 and wider, pillarbox bars). A way
  to re-judge without launching the game may need adding.
- Agent steps (many turns of reading the screen and clicking, where a slip costs a
  two-minute launch) may want the stronger model back. That needs a second variable,
  e.g. `A2TEST_AGENT_MODEL`, since `A2TEST_MODEL` sets both today.
- Unmeasured: how much of each call's cost is the `claude` CLI's own start-up context
  rather than the judgment. If it is most of it, the switch saves less than list prices
  suggest.
