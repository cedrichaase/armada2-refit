# qol — gameplay quality of life

Changes to how Armada II *plays*, as opposed to how it looks: the controls, the camera,
control groups, production. Six of them are built in `QOL.asi`: the right-drag pan
speed (QOL-2), selections and control groups of up to 120 (QOL-3), Shift+number
adding to a group (QOL-4), stations in control groups (QOL-5), one build menu for
several stations, each order going to one of them (QOL-6), and long moves on the map
going to warp (QOL-8). The rest are planned here,
each with what is wrong today, what
we want, what is already known and what still has to be measured. What is installed, at which
version, and whether it has been seen in game is in [`CHANGELOG.md`](CHANGELOG.md).

    qol/install.sh                  build QOL.asi and install it with QOL.ini
    qol/install.sh --pan-speed 3    ... with PanSpeed=3
    qol/install.sh --remove         take it out (QOL.asi, QOL.ini, QOL.log)
    qol/rts-cfg-check.py [--fix]    is RTS_CFG.h stock where QOL.asi needs it to be?

**Where the log is.** `QOL.log` is in `%LOCALAPPDATA%\armada2-refit\logs\` (the Wine prefix's, under Proton), beside Display8's pipeline cache; the game directory only if that is unset or not writable. The first line says where. Written by `a2_log_path()` in `csdk/a2asi.h`; an uninstall leaves the folder.

`./install` runs `qol/install.sh`; `./a2mod stock` / `refit` switches `QOL.asi` and
`QOL.ini` like the other plugins.

## Two plugins: what other players need too

A change either stays on this player's machine or it changes the game every machine in a
network game simulates, and the two cannot ship in one plugin:

- **`QOL.asi` — stock-compatible.** The camera, the keys, which ordinary command a key
  press turns into. A player with it can join a player without it, and nothing they
  simulate differs. Installed by default. QOL-2 to 6 and QOL-8 belong here. QOL-1 became
  a plugin of its own, `GridLayout.asi` (retired), and is now the UI's bar with this plugin's keys.
- **A rules plugin (`QOLRules.asi`, the `rules/` layer since qol 2.0.0) — every player needs it.** Changes to
  what the game *does* with a command: when the bank is charged, what a group can
  hold if that travels over the network. Every node must run it with the same settings,
  so it needs a check when a network game is set up (the `online/` layer is the place)
  and it must refuse or stand down rather than desync. QOL-7 belongs here. (QOL-3 was
  the other candidate; bigger groups turned out not to change what is sent.)

The test for which side an idea falls on is the network game: would a stock player and
a player with the plugin, given the same orders, end up in the same game? If yes,
`QOL.asi`. If not, the rules plugin.

`RTS_CFG.h` is a trap on the compatible side: network games compare a CRC of its bytes
(below), so even a camera setting edited *in the file* locks a player out of games with
stock players. Compatible changes are made in memory and leave the file stock.

Status values: **idea** (not investigated), **scoped** (approach known, nothing built),
**in progress**, **done** (link to the layer).

| ID | Idea | Surface | First step | Status |
|---|---|---|---|---|
| [QOL-1](#qol-1-grid-hotkeys-for-the-button-bar) | Grid hotkeys for the button bar | `GridLayout.asi` (retired) | — | **done** ([`ui/HUD.md`](../ui/HUD.md)) |
| [QOL-2](#qol-2-configurable-right-drag-pan-speed) | Configurable right-drag pan speed | `QOL.asi`, `PanSpeed=` | A slider in the options screen | **done** (`QOL.asi`); slider open |
| [QOL-3](#qol-3-larger-control-groups) | Larger control groups | `QOL.asi`, `MaxSelection=` | A count on the selection panel; a stock peer in a network game | **done** (`QOL.asi`), bench |
| [QOL-4](#qol-4-shiftnumber-adds-to-a-group) | Shift+number adds to a group | `QOL.asi`, `ShiftAddsToGroup=` | — | **done** (`QOL.asi`), bench |
| [QOL-5](#qol-5-buildings-in-control-groups) | Buildings in control groups | `QOL.asi`, `StationGroups=` | — | **done** (`QOL.asi`), bench |
| [QOL-6](#qol-6-production-spread-across-a-group-of-buildings) | Production spread across a group of buildings | `QOL.asi`, `StationGroups=` | Construction ships | **done** for stations (`QOL.asi`), bench |
| [QOL-7](#qol-7-pay-when-queuing-refund-on-cancel) | Pay when queuing, refund on cancel | `QOLRules.asi`, `PayOnQueue=` | — | **built**, now the [`rules/`](../rules/README.md) layer |
| [QOL-8](#qol-8-long-moves-on-the-map-go-to-warp) | Long moves on the map go to warp | `QOL.asi`, `WarpDistance=` | A stock peer in a network game | **done** (`QOL.asi`), bench |
| [QOL-9](#qol-9-the-view-reaches-across-the-map) | The view reaches across the map | `Render3D.asi`, `[View] Distance=` | — | **done**, render3d's since qol 2.2.0 |
| [QOL-10](#qol-10-move-queues) | Move queues: points appended with Tab, flown at once, each leg at its own warp | `QOL.asi`, `PathStartsAtOnce=` | The path key as a binding (issue #26) | **built** (`QOL.asi`), bench |
| [QOL-11](#qol-11-a-construction-ship-does-not-block-its-own-blueprint) | A construction ship does not block its own blueprint | `QOL.asi`, `RigIgnoresSelf=` | Own, allied ships making way (issues #52, #53) | **built** (`QOL.asi`), bench |
| [QOL-13](#qol-13-the-tactical-camera-stops-short-of-the-poles) | The tactical camera stops short of straight above and below | `QOL.asi`, `TacticalTiltCap=` | Seen in game | **built** (`QOL.asi`), not yet seen in game |
| [QOL-14](#qol-14-the-camera-zooms-out-further) | The camera zooms out further | `QOL.asi`, `MaxZoomHeight=` | A change on the Refit screen, seen in game | **done** (`QOL.asi`) |

## Settings live

`QOL.asi` describes its keys to the Refit screen (`settings.toml`, turned into
`settings_table.h` by `tools/settings/gen.py`; contract: `tools/settings/README.md`) and read them through those
rows, `RefitPlayer.ini` in front of the plugin's ini. The code never holds a default of its
own: it was a `PanSpeed` of 1 in the code against 2.5 shipped, and the table's 2.5 won.

**The patches stay installed and are gated.** A key at 0 used to leave its patch out; now
the patch goes in whenever its site bytes match and the patched code reads a flag, so
`QOL_SettingsChanged` (called by UI.asi's hub on the game thread after the overlay
changes) can flip it. The log keeps the lines it always had and adds `gate:` lines for a
patch that is in but switched off.

| Key | Apply | How it flips |
|---|---|---|
| `PanSpeed` | live | the stub keeps the value `RTS_CFG.h` gave (`g_panOrig`) next to the factor; a change stores `orig x factor` again. 1 is a factor of 1: the store is unchanged |
| `MaxZoomHeight` | live | the stub keeps the value `RTS_CFG.h` gave (`g_zoomOrig`); a change stores the new height, or that value again for 0 |
| `ShiftAddsToGroup` | live | `group_stub` tests the flag; the one byte that moves Shift's old meaning to Alt is written back or forth |
| `StationGroups` | live | every station hook tests the flag (`sel_pre`, `bind_pre`, `producer_group`, `one_kind`, `focus_stub`) and takes the stock path when it is 0. Groups that already hold stations keep them |
| `WarpDistance` | live | `warp_pre` already read the distance; 0 does what stock's Alt block did |
| `PathStartsAtOnce` | live | the three calls stay re-pointed; at 0 a point sends nothing and the release sends as stock |
| `RigIgnoresSelf` | live | the first stub sets what the check ignores to the rig, or to nothing at 0 (stock's own argument) |
| `TacticalTiltCap` | live | `tilt_clamp` tests the flag and gives the pitch back unchanged at 0 |
| `MaxSelection` | restart | the selection array is moved at start; a bigger or smaller one is never re-applied |

`PayOnQueue`, the one row the players must agree on, is `QOLRules.asi`'s, in
[`rules/`](../rules/README.md).

## Hooks: what the plugins read of Armada2.exe

Every address, field offset and signature of `QOL.asi` is in the symbol profile
`profiles/<build>/qol.toml` (`profiles/gog-1.1/` for GOG's 1.1), generated into
`engine_syms.h` by `tools/engine/gen.py`
(`crates/a2engine/README.md`). A feature is a **hook**: its entries are checked in memory
by `a2e_ready` before the plugin writes anything, and a hook that fails stands down on its
own, with the reason in the log (`engine: <hook> stands down: ...`), on the feature's
`--- QOL` line (`NOT PATCHED: ...`) and in `QOL_SettingsNote`
for the settings screen. All hooks are asked first, before the first patch, because
patches change bytes another hook's check reads. Each asm stub continues through a
resolved variable (`pushl _a2s_qol_<id>; ret`), and reads a global as a load of the
variable and then of the global; field offsets, values and frame locals are read from
the build's own variables (`_a2f_qol_<id>`), filled at start-up.

| Hook | Setting | Entries | Without it |
|---|---|---|---|
| `qol.pan_speed` | `PanSpeed` | the parse's 25-byte pattern (`patch`) and the coefficient (`global`) | right-drag as stock |
| `qol.shift_group` | `ShiftAddsToGroup` | the Control test and the centre test in `mCheckGroupSelect` (`patch`), `mBindGroup` (`fn`), three continue points (`label`), the three modifier globals | number keys as stock |
| `qol.selection` | `MaxSelection` | `cOverViewImp` (`global`), its 31 selection-array sites and 3 caps (`patch`, each with the bytes it replaces) | selection of 16 |
| `qol.special_select` | `MaxSelection` | the five special-weapon array sequences (`patch`) and three continue points | selection of 16 (it is moved only with this hook) |
| `qol.stations` | `StationGroups` | the eight stub sites (`patch`/`fn`), nine continue points, the engine functions and RTTI the stations code calls, and the object fields | stations as stock |
| `qol.rebind` | `BarKeys` | the parsed key map: the named controls' array and count (`FieldDesc`: the name inline, the state cell at `+0x20`) and the discrete maps' array and count (`DiscreteMap`: its state cell, its chord's length and keys) | no key moves; the game's own key map |
| `qol.bar_keys` | `BarKeys` | the call of `mProcessKeyboardInput` in `PopupPaletteImp::Update` (`call`) and that function, the three hotkey counts and the six menu toggles, a button's state and press slot, and the click's sound (`operator new`, the `AudioSound2D` constructor, the click-sound global), `TextInput_IsActive`, `CinematicView::IsPlayingVideo` | position keys off, stock's bar keys |
| `qol.warp` | `WarpDistance` | the Alt block (`patch`) and its continue point, the warp globals and functions | moves as stock |
| `qol.move_paths` | `PathStartsAtOnce` | `mAddPathPoint`'s two calls in `mNormalModeRightClick` and `QueueCommand`'s in `mProcessWaypoints` (`call`), those two functions, the craft process's command, path and point fields, the action's no-order flag, the order's packet limit | paths sent on release, as stock |
| `qol.rig_self` | `RigIgnoresSelf` | two patches in `ConstructionRig::GetAction` (`patch`, each with two continue points as `label`) and the two vtable slots the stubs call | the ghost as stock |
| `qol.tactical_tilt` | `TacticalTiltCap` | the wrap's `fcom` in `TacticalCamera::Scroll` (`patch`, 28 bytes checked, to the wrap's first `fadd`), the 0.0 it compares with and the 2 pi it wraps by (`global`) | the camera turns over, as stock |
| `qol.max_zoom` | `MaxZoomHeight` | the `fstp` of `OVERVIEW_MAX_HEIGHT` in `RTS_Configure` (`patch`, 25 bytes checked, as `qol.pan_speed`) and the variable (`global`) | the file's zoom-out limit, as stock |
| `qol.script_input` | none (always on) | `ScriptInputCallbacks::AlwaysSimulate` at its entry (`patch`, its whole body as the check) and the callback's field | the editor after a scripted mission crashes, as stock |
| `qol.astar_path` | none (always on) | the path walk in `A_Star_Search::Plan_Path` (`patch`), its found-path and no-path returns (`label`), `linked_list::Add_Data` (`fn`), the search's path list, start and goal fields and `Get_From`'s vtable slot | a looping path chain runs the game out of memory, as stock |

`MaxSelection` needs both of its hooks; the log names the one that failed.

## Things that apply to all of them

- **Multiplayer.** Anything that changes *what commands are issued* must keep issuing
  the stock commands, so that a refit player can play against a stock player and every
  peer simulates the same game. QOL-4, 5 and 6 should be pure client-side decisions,
  resolved into ordinary commands before they leave the machine. QOL-3 might not be.
  **QOL-7 is not**: it changes when the bank is charged, and every peer simulates the
  bank, so every player needs it.
  If a bigger group changes the size of a command the game sends, it changes the
  protocol, and both sides would need the plugin. Test each one with
  `./a2test run multiplayer-two-players` and the `multiplayer-online-*` scenarios.
- **Saves.** Control groups are saved with the game. Anything that changes what a group
  can hold (QOL-3, QOL-5) has to load and save correctly. It also has to fail safe in
  two cases: a refit save loaded with `./a2mod stock`, and a stock save loaded in refit.
- **The AI.** It builds and selects through the same game objects. QOL-6 must apply to
  the player's input only, never to the AI's own build logic. QOL-7 is a rule of the
  game, so the AI plays by it too (see QOL-7).
- **No game files in the repository** (hard rule 8). `Input.map` and `RTS_CFG.h` are
  game files. A change to them ships as a script that edits the player's own copy, with
  a backup and `--revert`, the way the retired `ui-widescreen.py` edited `misc/gui_*.cfg`.
  It never ships as a modified copy of the file. The UI's Keys tab does this for
  `Input.map` in game (`ui/MENUS.md`, "The Keys tab").
- **Which plugin.** See "Two plugins" above; each idea below says which.

---

## QOL-1: Grid hotkeys for the button bar

*Done. First as `GridLayout.asi` (retired), then drawn by the UI
(`UI.asi`, [`ui/HUD.md`](../ui/HUD.md)); since phase 9 the keys are this plugin's
(`BarKeys=` in `QOL.ini`, `bar.c`) and the UI keeps the layout and the drawing.
Stock-compatible: a key sends the ordinary command its button sends. What follows
the next section is the plan as it was written.*

### What `bar.c` does, and what it reads

The stock bar (`PopupPaletteImp`) keeps running: its `Update` works out which buttons the
selection and the open menu show, and a press goes through the button's own press slot
(vtable `+0x20`), which hands its command or mode to the bar. So a key is "press the
button of that cell", and which button sits in which cell is the UI's layout.

- **The wrap.** The call of `mProcessKeyboardInput` in `Update` (made when something of
  the player's is selected and the game is not paused) is re-pointed at a function of
  ours that calls the stock one, then `UI_BarStep` (the UI presses its queued clicks and
  takes the layout of this update's buttons), then reads the keys. The wrap checks the
  call's target first (`a2e_ready`).
- **Stock's keys are global per selection**, not per open menu (F5 builds from the top
  level whatever menu is open). With the grid's keys on, the three hotkey tables'
  counts (commands `+0xcc`, build items `+0xd8`, special weapons `+0xe4`) are set to
  zero for the stock call and put back after, and the six menu toggles' control
  pointers (a global array that `Init` fills: popup, build, orders, trade, AI,
  formations) point at a zero for good. Nothing outside the bar reads them. The bar's
  vtable is never patched.
- **The keys** are scancodes (Q W E R T / A S D F G / Z X C V B by default), turned into
  virtual keys with `MapVirtualKeyA` and read with `GetAsyncKeyState`, so they are
  positions on any layout. A key goes down once. Which key presses which cell is
  `[Keys] Cell1`..`Cell15` in `QOL.ini` (row by row, `Cell1` top left), each a key by its
  name in the game's `Input.map` (`a2fmt::inputmap::KEYS`; `bar.c` holds the subset that is
  not extended, with each one's scancode and its label on the button), read at start and
  again by `QOL_SettingsChanged`. The Refit screen's Keys tab rebinds them
  (`[QOL.Keys]` in `RefitPlayer.ini`, `ui/MENUS.md`, "The Keys tab"); a name the grid
  cannot use keeps the cell's default (`bar: [Keys] Cell3=... is not a key the grid can
  use`), and a change is logged (`bar: Cell3 E -> F1`). Nothing happens while chat has the keyboard
  (`TextInput_IsActive`), Ctrl or Alt is held, or the game is not the foreground window.
- **Cells without a key.** `bk_key_cells` (a value of the build's profile, one bit per cell)
  says which cells get a key: all fifteen, on Armada II and on Fleet Operations: Roots.
  `QOL_BarLabel` answers NULL for a cell without one and the UI draws no badge there. Roots'
  own plain W (`select_next_ship`, reworked by Roots to select the damaged ships of the
  selection, which emptied a shipyard's) moves to M while the keys are on ("Key rebinds" below;
  PLAN-FLEETOPS.md, decision 349), so the W cell is the bar's there too. On Roots the keys press the UI's grid of Roots' bar (decisions 330 to 338); `qol.bar_keys` is verified there (the call in `Update` is stock's; Roots' edits to
  `mProcessKeyboardInput` leave its hotkey tables at stock's fields, which the hook empties).
- **A press** is what releasing a click does: nothing for a disabled button, else the
  click (a fire-and-forget `AudioSound2D` made with the game's `operator new`, named by
  `StandardButton::s_buttonClickSound`, unless a video plays) and the press slot.
- **The two plugins meet at three exports**, each found by name in the loaded modules
  (`a2_find_export`; UI.asi loads after this plugin, so the lookup repeats until it
  succeeds): the UI's `UI_BarCell(cell)` (the stock button in cell 0..14, or NULL),
  the UI's `UI_BarStep(palette)` and this plugin's `QOL_BarLabel(cell)` (the key's
  label, NULL while the keys are off) and `QOL_BarKeyName(cell)` (the key's `Input.map`
  name whether the keys are on or off, for the Keys tab). **The keys work only while `UI_BarCell`
  exists and gives a cell**, i.e. while the UI's bar is drawn; otherwise
  they stand down with `bar: no refit bar, position keys off` in `QOL.log` and the stock
  bar keys run.

**Problem.** The button bar's hotkeys are hard to use without looking. Each building's
build menu binds its items to `F1`–`F12` by slot. The menus themselves sit on letters
spread over the keyboard (`B` build, `C` orders, `V` trade, `N` AI, `F` formations,
`X` palette, `R` recrew, and more).

**Wanted.** A layout like StarCraft II's grid: the item at a given position always sits
under the same key, and the keys mirror the layout (`Q W E R T` / `A S D F G` /
`Z X C V B`). The hand never leaves the left side of the keyboard.

**Today.** Every binding is in the game's `Input.map`: plain text, one block per action,
492 of them, with `+` and `-` modifier lines. The build entries are named per unit
(`bc_fscout`, `bc_fdestroy2`, …) under per-building headings. So a different mapping
may need no code at all.

**Approach, in order of cost.**

1. **Key remap only.** A script rewrites `Input.map` so that build, research and order
   slots map to grid keys by position. Whether this works depends on one question: are
   bindings scoped to the open menu, or global? If they are global, `C` cannot be both
   "orders menu" and "slot 13". In that case the grid needs a prefix: `B` opens the
   build menu, and the grid keys act while it is open. Armada already works this way
   with `B` then the F-keys.
2. **Grid layout of the palette.** The floating button palette (`X`, `popupPalette*`
   in `misc/gui_*.cfg`) could be laid out as a 5×3 grid instead of a bar, with each
   button labelled with its key. This is HUD work (`ui/HUD.md`), and the palette's width keys
   are special-cased there (`popupPaletteXA`/`XB`, "The references the stock HUD is drawn against").
3. **Labels.** Show the grid key on each button, not only in the tooltip.

**Open questions.** Are `Input.map` bindings global or scoped to the open menu? How many
slots does the busiest menu have? (The Construction Ship's build list is the longest
block in `Input.map`.) Can one action carry two bindings, so the stock keys keep
working beside the grid?

**Done when.** The bench can build every unit of one faction with only grid keys. Then,
in a real game, the user doesn't have to look down.

---

### Key rebinds (`rebind.c`, hook `qol.rebind`)

`[BarKeys] Rebind` in `QOL.ini` is a table of rows `action:FROM>TO` (apart by commas): while the
grid's position keys are on (`BarKeys=1` and the Refit bar drawn), every chord of `action` that
holds FROM holds TO instead, its other keys (the modifiers it wants held or up) kept; when the keys
stop, the game's own keys come back. Fleet Operations: Roots ships one row,
`select_next_ship:W>M` (`qol/defaults/fo-roots.ini`): Roots gives plain W to `select_next_ship`,
which it reworked to select the damaged ships of the selection, and the overview reads that before
the bar's keys, so W emptied a shipyard's selection instead of pressing the bar's W cell. Plain M is
free in Roots' `Input.map` (only Alt+M, `memory_toggle`, is bound; its metal lines are comments).
Stock ships the key empty.

- **In memory, never in a file.** `Input.map` is parsed once at start (`InputInit`) into two arrays
  the input thread tests each frame: the named controls (`FieldDesc`: the name, and the state cell
  the game reads) and the discrete maps (`DiscreteMap`: the state cell it sets and a chord of up to
  eight keys, each a device, a code and held or up; `s_FindOrAppendDiscreteMap` shares one map
  among the controls of one chord). A rebind finds the control by name, its maps by its state cell,
  and writes the held key's code (set-1 scancodes for the keyboard) in each: one aligned word, put
  back when the keys stop. `RTS_CFG.h` is not involved.
- **A key never does two things.** While a row has not moved its action off FROM (the hook stood
  down, the action not in the key map, the target refused, or the table not applied yet), FROM is
  still the game's: its cell of the bar gets no position key (`QOL_BarLabel` NULL) and the UI puts
  no button there, as `bk_key_cells` does for a cell without a key; logged once per change
  (`rebind not applied: W stays the game's (select_next_ship); the W cell is left without a key
  and empty`). Generic over the table's rows, not tied to W.
- **Refused, logged:** a target another chord already fires on (it holds TO and wants none of the
  keys held that ours wants up: Roots' Alt+M is not a clash for M with Alt up), an action not in
  the key map, a key name not known, a chord without FROM held (its keys' codes logged).
- **Multiplayer.** The key map is the player's own: a network game checks the executable and
  `RTS_CFG.h`, the ODF, SOD, TT and AIP/FRM files ("... files do not match node %d"), never
  `Input.map`, and a key only makes the ordinary command it always made. A player with a rebind
  plays with stock players and with Roots players as before.

### Keybinds page: the Refit screen's Keys tab

The UI's Keys tab (`ui/MENUS.md`, "The Keys tab") lists every keyboard binding of
`Input.map` and the grid's cells. It rebinds the grid's cells through `[QOL.Keys] CellN`
(live, read by `QOL_SettingsChanged`), and the game's own bindings by rewriting the
player's `Input.map` beside its `.a2neb-backup` (applied at the next start). The rebind
table above is separate and stays as it is: in memory, only while the grid's keys are on,
for a game's own key that must make way for a cell (Roots' W). The two meet in `bar.c`: a
cell whose key is a row's FROM (until the row applies) or TO gets no key
(`rebind_blocks`, `rebind_takes`), so a cell set to M on Roots stays empty. The tab does
not yet list or write the table's rows; making the table the tab's way of moving the
game's actions (in memory, no file written) is open.

## QOL-2: Configurable right-drag pan speed

*`QOL.asi`, stock-compatible. Built: `PanSpeed=` in `QOL.ini`, default 2.5.*

**Problem.** Right-click-drag panning is slow on a large map at high resolution.

**Wanted.** A *Pan speed* slider in the game's options. Until then, a setting.

**The values.** The scroll speeds are plain values in `RTS_CFG.h`, under
`CAMERA CONTROL`:

| Key | Stock | What it does |
|---|---|---|
| `FASTSCROLL_COEFFICIENT` | 0.005 | right-drag pan only; no acceleration ramp |
| `SCROLL_COEFFICIENT` | 90000 | scales *every* pan path |
| `MAX_SCROLL_SPEED` / `INITIAL_SCROLL_SPEED` | 2.0 / 1 | ceiling and floor of the held-scroll ramp |
| `SCROLL_BORDER_WIDTH` | 2 | the edge-scroll band, in pixels |

The edge and keyboard scroll speeds the options screen sets live in `ARMADA.PRF`, not
here; right-drag ignores both, so `FASTSCROLL_COEFFICIENT` is the one value for it.

**Why not edit the file.** Editing `FASTSCROLL_COEFFICIENT` works, and the removed
`gameplay/` layer did it (with the other scroll values, at 3x). But a network game
compares a CRC of `RTS_CFG.h`'s bytes between nodes:
`TransportNetwork::ProcessPacketCRC` (`0x560af0`) reports *"EXE / RTS_CFG.h files do
not match node %d"*, and the CRC it compares is `CrcFile` on `rts_cfg.h` (called at
`0x55e63b`, beside the one for the exe). So an edited file shuts the player out of every
game with someone whose file is stock — for a value that only moves this player's
camera, and so cannot desync anything.

**How `QOL.asi` does it.** The `RTS_CFG.h` parser looks each key up by name; for
`FASTSCROLL_COEFFICIENT`, if found, it stores the parsed value with one
`fstp dword [0x70fbb4]` (at `0x491777`). Those six bytes become `call pan_stub; nop`:
the stub multiplies the value by `PanSpeed` and does the store itself. The only reads of
`0x70fbb4` are the two multiplies in `cOverViewImp::mMouseRightDrag` (`0x5268d7`,
`0x5268f5`), the x and y of the pan, so nothing but right-drag changes. Each parse scales
its own fresh value, so a second parse cannot compound it; a file without the key keeps
the compiled default, unscaled. The site's bytes are checked first, so another
`Armada2.exe` leaves the plugin inert and says so in `QOL.log`.

`ASI` plugins load before the game reads `RTS_CFG.h`, so the patch is always in place
for the parse. Seen on the bench (2026-10-03, at `PanSpeed=2`): `QOL.log` reads
`RTS_CFG.h parsed: right-drag FASTSCROLL_COEFFICIENT now 0.0100 (file value x 2.00)`
with the clone's file still at the stock 0.005, and a 200 px right-drag in the first
Federation mission moved the view about 160 px.

`install.sh` runs `rts-cfg-check.py --fix` first: if the live file's
`FASTSCROLL_COEFFICIENT` differs from the stock `RTS_CFG.h.a2neb-backup` beside it (a hand
edit, or the old `gameplay/scrollspeed.py`), that one line goes back to stock, since the
plugin would otherwise scale the edit. Every other line is the player's and is left
alone, with a warning if the file still differs from stock.

**Still open.**

1. **The slider.** The options screen is a shell menu, a Win32 dialog that the UI's menu
   host already hosts (`ui/MENUS.md`). A new slider means a new control on that dialog,
   saved with the other options (`ARMADA.PRF`, which carries no network check), and read
   by `QOL.asi` in place of `PanSpeed=`. The fallback is to apply the mouse scroll
   speed slider's value to right-drag too.
2. **Resolution.** Does a right-drag pan's speed depend on the resolution? If so, the
   default should scale with the back buffer, as the HUD does.

**Done when.** At 3440×1440, one right-drag gesture crosses a useful part of the map,
and the setting survives a restart.

---

## QOL-3: Larger control groups

*`QOL.asi`, stock-compatible. Built: `MaxSelection=` (default 40, 17 to 120; 16 or less
leaves it stock).*

**Problem.** A control group (`Ctrl+number` to store, `number` to recall) holds only 16
units. A fleet has to be split across several groups.

**Wanted.** A much higher limit, or none.

**What limits it.** The *selection*, not the group. A stored group is a `list_array` of
entity ids with no limit of its own (`cOverViewImp::mBindGroup`, 0x520c40, replaces it
from the selection with no cap). But a group is built from the selection and recalled
into it, and the selection is 16: `cOverViewImp` (one static object at 0x768e40,
`g_pOverView` at 0x768e3c points to it) keeps a count at +0xb8 and an array of 16 entity
ids at +0xbc, with live fields from +0xfc on, and `cOverViewImp::Select` (0x51f600)
refuses a 17th object. Two more caps of 16: `mBindGroup`'s add path (`Ctrl+Shift+N`,
0x520e97) and `mEditModeSelect` (0x5232e3).

**How `QOL.asi` lifts it.** The array moves into the plugin. All 31 places that address
it are `cOverViewImp` methods that reach it as `this+0xbc` with a 32-bit displacement or
immediate, so each is rewritten in place to point at the plugin's array, without
changing an instruction's length; the count stays at +0xb8. The three `cmp ...,0x10`
become `MaxSelection` (an 8-bit immediate, hence 120 at most). Every site is checked
byte for byte before any is written, so a different exe leaves the selection where it
was, in one piece.

**Who else reads the selection.** Everything outside `cOverViewImp` goes through its
`GetSelectNum` / `GetSelectList` / `GetSelectedEntityIds` (vtable +0x94/+0x98/+0x9c),
about 40 call sites, and copies into growable arrays: the button bar
(`PopupPaletteImp`), `ActionMode::GetAction` (its two stack arrays are vote counters per
action type, not per ship), the radar, `CommDisplay`'s give-units button. The selection
panel (`ShipDisplay`) has 16 icon slots and fills them from the first 16 ids; its
loops that would run to the selection count (`SimulateMultiObject`,
`DisplayMultiObject`) are never called. So a bigger selection shows its first 16 icons.

**Except the special weapons, which crashed 1.1.0.** For each special weapon of the
selection, `PopupPaletteImp::mSetupSpecialWeapons` (every frame, to set the button) and
`mQueueSpecialWeaponCommand` (to fire it) collect the selected ships that can use it
into a 16-entry array on their own stack, unbounded: `ebp-0x78` with a container right
after it at `ebp-0x38`, and `ebp-0x80` below that function's other locals. Seventeen
Galaxy or Vor'cha class ships overran the first: the frame loop never finished (a black
screen, the game at full CPU) or the heap was damaged and a ship's `CraftProcess::Attack`
later called through a destroyed weapon system (`R6025`, pure virtual call). Ships
without a special weapon never enter the array, which is why 40 Defiants and Intrepids
were fine. `QOL.asi` moves both arrays to buffers of 120; they are addressed in five
places (0x4fd32e, 0x4fd3af, 0x4fd40d, 0x4fd8f1, 0x4fd95d), each rewritten in place or
as a jump to a stub, and all five are checked before the selection is touched: if they
do not match, the cap stays at 16. The audit above missed them because it looked for
the selection being copied; these copy a per-weapon subset of it.

A bigger selection is also sent somewhere the audit above did not list: `GameObject::Select`
reports each selected handle to the transport (`MySelectedAdd`), which keeps a
`std::set` of them and, in a network game, sends it to allied co-players
(`TransportNetwork::MySelectedTransmit`). It has no fixed size.

**The network.** An order goes out as `NetOrderObjects`: two bytes, a 32-bit count, then
that many handles. The receiving end hands count and handles to
`GameObject::DeQueueCommand`, which walks however many arrive. A stock player therefore
carries out an order for 40 ships like any other, and nothing about the groups
themselves is sent. This is why QOL-3 is in `QOL.asi` and not the rules plugin; a
network game against a stock player is the check still to make.

**Seen on the bench (2026-10-04).** 30 scouts: `Ctrl+A` selected 30, `Ctrl+1` stored 30,
`1` recalled 30 (each read from the game's memory, not the panel), and a move order took
all 30 across the map. The panel shows 16 of them.

**Seen on the bench (2026-10-05).** 30 Galaxy class ships against Borg cubes: `Ctrl+A`
selected 30 with the frame loop running, and the special weapon (saucer separation) for
all 30 filled 30 entries of the moved array; then 40 selected of the 60 separated ships.
The Executioner save that crashed 1.1.0 with 18 Vor'chas selected was the original
report.

**Open.** A count, or pages, on the selection panel for more than 16. The frame rate
with 40 ships selected (seen in game with Defiants and Intrepids, gone on deselecting)
is not measured yet. Not checked yet: saving and loading a game with a group over 16,
and a two-player game against stock.

---

## QOL-4: Shift+number adds to a group

*`QOL.asi`, stock-compatible. Built: `ShiftAddsToGroup=` (default 1).*

**Wanted.** As in StarCraft II, `Shift+number` adds the current selection to that group
and keeps what is already in it. (`Ctrl+number` keeps its meaning: replace the group.)

**Stock.** `Input.map` binds `group_select_N` to the bare number key, with any
modifier; `cOverViewImp::mCheckGroupSelect` (0x521110) reads the modifiers itself from
`g_pCommandControl` (0x76133c) and `g_pCommandShift` (0x761340):

| Keys | Stock |
|---|---|
| `N` | select group N; a second `N` within 750 ms centres the camera on it |
| `Shift+N` | select group N and centre the camera at once |
| `Ctrl+N` | `mBindGroup(N, true)`: the group becomes the selection |
| `Ctrl+Shift+N` | `mBindGroup(N, false)`: the selection is added, the group kept |

A unit is in one group at a time: binding takes it out of every other group first. A
building goes into a second set of ten groups (`+0x1c4`, chosen by a flag at +0x20d of
the first selected object's class), which recall falls back to when the first set's
group is empty.

**With `QOL.asi`.** At 0x52129a, where the function tests Control to choose between
binding and selecting, a jump to the plugin sends `Shift+N` without Control to
`mBindGroup(N, false)`, the call stock makes for `Ctrl+Shift+N`; every other combination
goes back to stock. `Shift+N`'s old meaning moves to `Alt+N`: the one read of
`g_pCommandShift` that decides "centre now" (0x521350) reads `g_pCommandAlt` (0x761344)
instead. Nothing in `Input.map` uses `Alt` with a number key. With nothing selected,
`Shift+N` does nothing and the group is kept.

**Seen on the bench (2026-10-04).** Select A, `Ctrl+1`; select B, `Shift+1`; deselect;
`1` selects A and B. `Alt+1` after panning away selects both and centres the camera;
`1` selects without moving it. `Ctrl+1` on B alone replaces the group.

---

## QOL-5: Buildings in control groups

*`QOL.asi`, stock-compatible. Built: `StationGroups=` (default 1).*

**Wanted.** `Ctrl+number` stores stations (shipyards, research stations) like ships,
`number` selects them again, so their build menu is one key away, and a second
`number` centres the camera on them, as it does for ships. One kind of station to a
group is enough (decided 2026-10-05).

**Stock (seen in game, 2026-10-05).** One station can be stored, and `Shift+number`
adds a second; but recalling the group selects only the one added last. Binding a ship
to a group that held a station leaves the station's group number drawn beside it. A
second press of the number does not move the camera to a station group.

**Why.** `cOverViewImp` keeps two sets of ten groups (`cGroup`, 12 bytes: the list, and
the group number at +8 that is copied to the object's label, `GameObject` +0x120):
ships at +0x14c and stations at +0x1c4. Which set an object goes to is its class's:
`mBindGroup` (0x520c40) casts the object's `GameObjectClass` (+0x40) to `CraftClass`,
whose byte at +0x20d marks a station. Recall (`mCheckGroupSelect`, 0x521110) takes
the ships' group N, or the stations' when that is empty, and selects each member
through `cOverViewImp::Select`. Three things then go wrong:

- **`Select` (0x51f600) never holds two stations.** With one object selected that is
  not this player's ship, it deselects that object before taking the new one; with
  anything selected, it refuses anything but this player's ships. Recall therefore ends
  on the last station it selected.
- **`mBindGroup`'s replace (`Ctrl+N`) empties only the ships' group N**, and only when
  the selection is ships: stations always take the add path, so `Ctrl+N` on a station
  adds to the group, and a ship bound over a station group leaves the station in the
  stations' group N with its label (`cGroup::RemoveShip` and `RemoveThisShip` are what
  reset a label to -1).
- **The double tap (`mFocusCameraOnShipGroup`, 0x520fb0) reads the ships' group only.**
  It averages the living members' positions and points the camera at the member
  nearest that mean (camera manager's vtable +0x58), the "centre of the bulk".

**With `QOL.asi`.**

- `Select`, where it tests "one is selected" (0x51f67b): when the selection is this
  player's stations, another station of the same `GameObjectClass` is taken as stock
  takes a second ship. Anything else selected over several stations deselects them
  all first, as stock does over one. Mixing ships and stations stays impossible. This
  is the one gate, so a click with Shift and the double click (everything of that
  type on screen) select several stations too: double-clicking a yard selects every
  such yard in view.
- `mBindGroup`, at its entry: `Ctrl+N` empties both sets' group N first, labels
  included, so the group becomes exactly the selection. `Shift+N` (and `Ctrl+Shift+N`)
  refuses ships into a group that holds stations, stations into one that holds ships,
  and a second class of station; a group whose members are all gone counts as empty.
- `mFocusCameraOnShipGroup`, where it picks the group (0x520fcf): the stations' group
  N when the ships' is empty, the choice recall makes. The double tap and `Alt+N`
  (QOL-4) centre on the station nearest the group's middle.
- `Producer::FinishBuild` (0x4b8f50), where it hands the unit it has built to
  `AddCraftToGroup` (`cOverViewImp`'s vtable +0xd4) with the producer's group number
  (0x4b9127): a station's builds get -1, no group. Stock gives a yard's ships the
  yard's group, so they landed in the ships' group N, which recall prefers, and the
  key selected the new ships instead of the yards (seen in game, 2026-10-05). A unit
  that changes into another (`Evolver`, `s_GiveSameStatsAndGroupAndSelection`) keeps
  its own group as in stock.

Groups are this player's alone and saved as stock saves them (a station group could
already hold several), so nothing about this reaches other players or the save.

**Seen on the bench (2026-10-05)**, `testbench/scenarios/qol-station-groups.md`, on the
`stations` scene (three yards, an advanced yard, a research station, two ships):
three yards select together; an advanced yard or a ship replaces them; a scout built at
a yard of group 2 joins no group, and `2` still selects the yards; `Ctrl+1` on
three yards, then `1` from a ship, selects all three labelled 1; `Ctrl+1` on a ship
empties the yards' group and clears their labels; `Shift+2` refuses a ship and the
advanced yard and takes a third yard; `2 2` and `Alt+2` move the camera to the middle
yard, and a ship group's double tap still centres on the ship.

---

## QOL-6: Production spread across a group of buildings

*`QOL.asi`, stock-compatible: one ordinary order to the chosen building. Built for
stations, with QOL-5 (`StationGroups=`).*

**Wanted.** Several buildings of the same kind in one group, for example three
Federation shipyards on `4`. A build order given to the group goes to *one* of them,
chosen by:

1. the building with the fewest items in its queue (counting the one in progress);
2. on a tie, round-robin. The group remembers which building got the last order and
   moves on to the next one.

`4`, then `B`, then the Akira key pressed five times should give 2 + 2 + 1, not 5 on
one yard and nothing on the others.

**Stock.** The button bar enables its build button for exactly one producer
(`PopupPaletteImp::mUpdateButtonsAndPosition`: the first object's class can build, and
the count is 1), so with QOL-5's several yards selected the build menu would be out of
reach. Past that gate, stock already handles several: `CheckCanExecute(ModeInfo)`
queues a build (`GameObject::QueueCommand`, command 0x19, the class to build) at
**every** selected producer, and `CheckCanExecute(CommandInfoClass)` sends a cancel
(command 0x13) to every one as well. Its button is enabled when the *first* producer
has more queued than the one in progress (`Producer::BuildQueueSize` > 1).

**With `QOL.asi`**, for a selection of this player's stations of one class:

- the build button is enabled (0x4fc72c);
- a build order goes to one station: the shortest `BuildQueueSize`, and on a tie the
  next after the one that got the last order, in selection order (0x4fc486, in place
  of stock's loop);
- a cancel goes to the station with the longest queue (0x4fc0a6), and the longest
  queue is what enables its button (0x4fbf83). Stock's cancel takes the last item that
  is waiting, not the one in progress.

Each is the single-station order a stock player's game receives. One producer, or
anything that is not stations of one class, goes the stock way. The AI never uses the
button bar.

**Seen on the bench (2026-10-05).** Three yards, five orders for a slow ship: 2 + 2 + 1,
and the first three are charged as they start, the other two when they do (stock).
Five more from empty queues continued the turn: 2 + 1 + 2. A cancel with queues 2, 2, 1
took yard1 to 1, the next yard2 to 1; with yard1 at 1 (only the one in progress) and
yard3 at 3, the button stayed enabled and the cancel took yard3 to 2.

**Open.** Construction ships: should a group of them place each structure with a
different ship? They are ships, so QOL-5 and this leave them stock. Weighing *time
remaining* rather than item count was not asked for; count is predictable.

---

## QOL-7: Pay when queuing, refund on cancel

Moved to the `rules/` layer (rules 1.0.0, qol 2.0.0): [`rules/README.md`](../rules/README.md#qol-7-pay-when-queuing-refund-on-cancel). `QOLRules.asi` is no longer part of this layer.

---

## QOL-8: Long moves on the map go to warp

*`QOL.asi`, stock-compatible: the minimap's own order. Built: `WarpDistance=` (default
1100; 0 leaves moves stock).*

**Problem.** A move ordered on the minimap goes to warp; the same move ordered on the
map does not, unless Alt is held, which nothing in the game tells the player. Zoomed out,
a ship sent from the middle of the screen to its edge crawls there at impulse.

**Wanted.** A move on the map past some distance goes to warp, as if it had been
ordered on the minimap.

**Stock.** A move is one of two commands: `GO` (4) or `GO_WARP` (0x2b), each with a
`_SINGLE` form for a lone ship (`AiCommandToName`'s table). Every frame,
`cOverViewImp::mNormalModeInput` (0x522c40) works out what a click on the map would do
(`ActionMode::GetAction`) and keeps it at `cOverViewImp+0x3c`, with the map point under
the cursor at +0xa4. The click handlers (`mNormalModeLeftClick`,
`mNormalModeRightClick`, `mBroadcastAction`) send whatever is there, and the cursor is
drawn from it too. At 0x522cb8 that function turns a `GO` into `GO_WARP` when Alt
(`g_pCommandAlt`, 0x761344) is held. The minimap's `RadarComponent::Simulate` does the
opposite: `GO_WARP` unless Alt is held (0x4e8bfa).

What a ship does with `GO_WARP` is decided where it is carried out, on every machine
alike. `CraftProcess::Handle_New_Command` sets the move up as a `GO`, and then calls
`cCraftControl::TryWarp(true)` only if that ship is farther than
`cfgTOO_CLOSE_TO_WARP` (800 in `RTS_CFG.h`) from where it is going. `TryWarp` arms warp
only if the ship's warp speed is above its speed and warp is allowed (`g_allowWarp`, the
mission scripts' `AllowWarp`; `GameSetup::isAllowWarpSpeed`, the setup screen). On the
way, `cHoverCraftControlBase::mWarpCheck` drops warp near planets and black holes
(`mPreWarpCheck`) and when the destination is closer than the ship can stop from warp.
So a `GO_WARP` cannot make a ship warp where the rules say it may not, and a ship
close to its destination moves at impulse while the rest of the selection warps.

**With `QOL.asi`.** Stock's Alt block (0x522cb8 to 0x522cdf) becomes a jump to the
plugin. Alt held still turns a `GO` into `GO_WARP` as in stock. Without Alt, so does a
`GO` whose selection is on average farther than `WarpDistance` from the point under
the cursor: this player's selected ships that can warp, by the straight-line distance
from each one's position (+0xac) to the point, averaged. A ship can warp when its
control (`Craft+0x1b0`) has a warp speed (+0xc, `cCraftControl::SetWarpSpeed`) above
its speed (+0x8), `TryWarp`'s own test; a selection with none such, or a game with warp
turned off (`g_allowWarp`, `GameSetup::isAllowWarpSpeed`, as `TryWarp` reads them),
stays an ordinary move. Counting every ship turned the cursor blue for ships that
cannot warp (seen in game, 2026-10-07). One order goes to the whole selection,
so the choice is one per order. The average is what a scattered selection sent to its
own middle needs: it stays an ordinary move. The flag bit 0x4000 is kept as stock
keeps it. The order sent is the ordinary `GO_WARP`, the one a stock player's minimap
sends, so a stock player in the same game carries it out like any other.

Since the cursor is drawn from the same field, it shows the choice before the click:
stock's green move ring near, the game's blue warp ring past the distance.

**Why 1100.** It is `cfg_MIN_MOVE_WARP_DISTANCE` in `RTS_CFG.h` ("At what range will
the AI try to warp?"), so the player warps where the computer players do. Measured on
the bench at 1920x1080 (2026-10-07): at the default zoom a pixel is about 1.15 units,
so the side of the screen is about 1100 from its middle; zoomed all the way out it is
about 1.75 units, about 1700. Ordering from the middle to the side therefore warps when
zoomed out, and is on the edge of it at the default zoom.

**Seen on the bench (2026-10-07)**, `testbench/scenarios/qol-warp.md` on the `warp`
scene (three destroyers): zoomed out, a right-click near the right edge (about 1600
away) showed the warp ring, and the ships went from 3000 to 4567 at up to about 700
units a second (sampled by hand, about a second apart). A right-click about 1000 away
showed the green ring and ran at about 240 a second. The scripted run showed the same
two rings; the time warp takes to spin up was not measured.

**Open.** A network game against a stock player (the order is the minimap's, so it
should simply be carried out). Whether the threshold should follow the zoom: at the
closest zooms, a move across the screen stays an ordinary one.

## QOL-9: The view reaches across the map

Moved to render3d in qol 2.2.0: the key is `[View] Distance` in `Render3D.ini` and the
findings are in [`render3d/README.md`](../render3d/README.md#view-distance). `QOL.ini`'s
old `ViewDistance=` is carried over by `tools/settings/move-keys.py` and the release
installers.

## QOL-10: Move queues

*`QOL.asi`, stock-compatible: only stock's own path orders are sent. Built:
`PathStartsAtOnce=` (default 1, a live row; 0 leaves paths as stock). Issue #17; the
dots that show a queue are render3d's (`render3d/README.md`, "overlays", Move paths),
read through `QOL_MoveQueue`.*

**Problem.** Stock lets the player sketch a path: hold Tab and right-click points on the
map, and the selection flies them one after another. Nothing moves until Tab is let go,
a new path replaces the one being flown, and the whole path is flown with the one
command the cursor showed at the release (all at impulse or all at warp).

**Wanted.** Points queued with Tab are flown at once, a point queued for ships already
following a queue is added to the end of it, each leg is flown at the warp it was
queued with, the minimap queues points like the 3D view, and the player's own orders
end the queue, all with ordinary orders, so stock players in the same game carry them
out.

### The design

**A queue belongs to the ships it was given to**: a list of points (the clicked map
points, as the sketch holds them), each with the mode of its click (GO, GO_WARP or
PATROL), and the ships flying it. A right-click with Tab held appends the point to the
queue of every selected ship of the player's; selected ships with no queue start one
together. When only some of a queue's ships are selected, those go on in a copy of the
queue and only the copy gets the point. Stations and anything without a craft process
are left out. At most 32 queues, 256 ships and 64 points per queue.

**A run** is the longest stretch of legs of one mode. One path order carries one
command, so a queue is flown a run at a time: QOL sends the stock path order (stock's
`QueueCommand`, as the release does) for the run's points, and the ships fly them as any
path. A point that extends the run being flown (same mode, the ships on the queue's last
run) is sent at once: the order goes out again from the point each ship heads to now
(ships at different points get one order each), so the ships take it without turning
back; a point of another mode waits. When a ship reaches the end of its run, its next run
(or the next part of a long one) is sent to it alone, at once: no ship waits for the rest
of its group, so a ship held back never holds the others up (the log's `N ship(s)
behind`). The ships still aim for their own places in the formation; they just do not
wait for each other. (Until the play test of 2026-11-06 a group waited at each run's end
for its last ship, up to 8 s; it read as the group stalling to form up.)
The first point of a new queue is sent at once, so the ships are under way from the first
click, as before.

**Warp per leg.** A leg keeps the mode it was queued with. Alt makes a leg warp, a patrol
click a patrol leg, and QOL-8 (`WarpDistance`) judges an appended leg by its own length,
from the queue's last point, not by how far the ships are from the point now (a new
queue's first leg is judged as QOL-8 judges any move). A minimap point keeps the minimap's
rule: a move there is GO_WARP unless Alt is held (ui/HUD.md, "The minimap").

**A group's targets.** A path order sends every ship it names to the same points, so a
group flying one bunched up at each point and circled it, every ship trying to sit on the
same spot. So each ship of a queue has a place in the group, and flies to the point plus
that place: QOL sends each ship a path order of its own, to its own targets. The places are
stock's own formation: the formation type the ships move in (the bar's formation buttons),
that formation's slots, scaled and filled the way stock fills them for a group move, the
leader (the filled slot of the lowest rank) on the point itself and every other ship at its
slot's offset from the leader's. The places are fixed when the queue begins, the formation
facing the first leg, and at every point the formation is turned to face the leg that
ends there, as stock's formation faces the way it moves. A single ship's place is the point
itself. When the player picks another formation for the ships of a queue (an order that
leaves the queue alone), the places are worked out again from where the ships are, facing
the point they fly to, and the order is sent again from the point each heads to
(`formation changed`). Ships the formation has no slot for (more ships than slots, or no
formation readable) keep where they are in the group, turned to the first leg, at most a
few ship widths from the group's centre and pushed apart to a ship's width. A copy of a
queue (a split) keeps its ships' places. A ship counts a point reached when its process goes
past it (or stops at the end of a run), each ship at its own target, so no ship waits on a
point another ship holds, and each ship goes on to its next run on its own.

**The packet.** `QueueCommand` drops a path order that would not fit its packet
(`4 x (ships + 3 x points) + 10` above 0x1fc bytes) without a word. Every ship has an order
of its own (its own targets), so an order carries one ship and at most 40 points, and a run
longer than that is sent in parts: the first 40 points, then the rest when the ships reach
the end of the part (`next part sent`).

**Patrol.** A patrol run loops while it is the queue's last run, as stock's patrol does:
a patrol point appended to it joins the loop, sent again from the point each ship heads to
with the loop turned to start there. A point of another mode appended after a patrol ends
the loop: the ships finish the lap to the patrol's last point and go on to the next run.
A loop longer than one order takes is cut to what fits.

**What ends a queue.** Any order of the player's that replaces a ship's movement takes
that ship out of its queue: stop, a plain move or warp, a path not of QOL's, attack,
guard, follow, dock, repair, build, mine, colonize, a special weapon, forming a formation,
and every other order except those that leave the movement alone: NONE, DEFAULT, SELECT,
QUEUE, SET_RALLY_POINT, the two CANCEL_BUILDs, the RED/YELLOW/GREEN alerts, BUY/SELL
RESOURCE, SET_FORMATION, SET_ATTACK_MODE, the six autonomy settings (special weapons and
movement) and CMD_SET_FORMATION_ORIENTATION (the masks `mq_keep_lo` / `mq_keep_hi` of the
profile). A ship destroyed, removed or given to another team leaves its queue
(`ship gone`), and every queue is dropped when a game is loaded (`g_finish_load_time`
changes) or `PathStartsAtOnce` goes to 0.

### Stock, and the hooks (hook `qol.move_paths`)

**The key and the sketch.** The key is the `enter_waypoint` binding of `Input.map` (+Tab,
without Control, Shift or Alt). `cOverViewImp::Init` (0x51e4c0) asks `ControlsGetPointer`
for it and keeps the pointer to its live state at `cOverViewImp+0x30c`; three places read
it: the right-click, `mProcessWaypoints` and the sketch's draw. With it held,
`mNormalModeRightClick` (0x5229a0) adds the map point under the cursor (`+0xa4`) to the
path at `+0x264` through `mAddPathPoint` (0x5255b0; its call at 0x5229ff makes the path at
the first point, the one at 0x5229e3 inserts after the last later) and sends nothing.
`mProcessWaypoints` (0x522aa0, every frame from `mNormalModeInput`) sees the key let go
with a path there, gathers the selection's ids (`GetSelectList`, so a selection QOL-3
moved is read where it is) and, unless the action carries the flag 0x4000, calls
`GameObject::QueueCommand(the action's command, ids, path)` (0x4d4380, cdecl; its call at
0x522bba): the path order, `NetOrderObjectsWhatPath`, carrying the command the cursor
shows (GO, GO_WARP with Alt or QOL-8, PATROL in patrol mode). It then frees the sketch.
`QueueCommand` reads only the path's count and points. A double-click with the key held
throws the sketch away unsent.
*Hooks:* the two calls of `mAddPathPoint` go to `mp_add_hook`, which lets it add the point
(so the engine still draws the sketch while the key is held) and hands the point and the
action's command to the queues (`mq_point`); the release's call of `QueueCommand` goes to
`mp_release_hook`, which leaves it out when the sketch's points went to the queues.

**Orders are executed, not sent, on every machine.** Every order of a player is written
into the outgoing `RoundBuffer` (0x76b888) by its sender (`QueueCommand`'s overloads, the
bar's `mBroadcastCommand`, `mQueueSpecialWeaponCommand`) and carried out on every machine
when the round is processed (`RoundBuffer::ProcessOrders`), each by its `Execute`. The
`NetOrderWhat*::Execute`s are the only callers of the `GameObject::DeQueueCommand`
overloads, which post the order as the ship's next command (its `AiCmdInfo` at
`GameObject+0x7c`: the command at `+0x80`, a path at `+0x88`); the path order's static
`DeQueueCommand` (0x4d4650; node, command, ids, points) checks the ship's owner
(`+0xec`) against the node and builds each ship an `AiPath` of its own. A move of several
ships from the bar is a `NetOrderMove`, whose `Execute` calls
`FormationManager::Broadcast_Go_Command` (0x43b3e0; command, point, ids); forming a
formation is `NetOrderFormFormation` → `FormationManager::FormFormation` (0x43b680; ids);
a special weapon `NetOrderSpecialAttack` → `GameObject::SetCommand` (0x4d1d90). The
ships' own AI and the scripts never go through these: they set the process's command
directly (`GameObject::SetCommand` and the like), and so does `CraftProcess::Stop` when a
ship arrives. So an order seen at one of these calls is a player's, which is how arrival
and a player's Stop are told apart.
*Hooks:* the 15 calls are re-pointed: `NetOrderWhat::Execute` (0x55007f),
`NetOrderWhatOn` (0x5500f1), `WhatWho` (0x5502a6), `WhatWhoWhere` (0x55034a),
`WhatWhoWhereParam` (0x5503ee), `WhatClass` (0x55017e), `WhatClassWhere` (0x550212),
`WhatParam` (0x550461), `WhatWhere` (0x5504d1), `WhatWhereParam` (0x550545) and
`WhatWhoParam` (0x5505da) to stubs that note the ship (`ecx`) and the command (the first
argument) and go on to the engine's `DeQueueCommand`; the special attack's `SetCommand`
(0x5518a0) likewise; `NetOrderMove`'s `Broadcast_Go_Command` (0x5521a5) and
`NetOrderFormFormation`'s `FormFormation` (0x5526f6) to stubs that note the ids; and
`NetOrderObjectsWhatPath::Execute`'s call of the static `DeQueueCommand` (0x54f9ce) to
`mq_dq_path_hook`. A path order of QOL's own is known by its command, its point count and
its first and last points (the last 32 sent are remembered); any other is a player's and
ends the queue of each ship it names.

**How stock moves a group (hook `qol.move_paths`, read only).** A plain move of several
ships is `NetOrderMove`, whose `Execute` calls `FormationManager::Broadcast_Go_Command`
(0x43b3e0): it takes the mean of the ships' bearings to the point and hands on to
`Give_Formation_Go_Commands`, which splits the ships into clusters
(`Find_Clusters_Of_Ships`: ships that move in the same formation type, close together)
and moves each with `Do_Group_Move`, the clusters set side by side across the heading,
`FORMATION_SPACING` apart. `Do_Group_Move` takes the cluster's formation from the
`FormationManager` (`g_FormationManager`, 0x73575c, a table of 16 `Formation *` by type),
its scale from `Formation::GetScale` (the largest ship's bounding radius, at least 28,
over the formation's own ship radius; 1 when that radius is not above 0), and fills the
slots in their order (`Choose_Spot_In_Formation_For_Each_Ship`): each slot, placed about
the group's centre and turned to the group's heading (`BuildDirectionalMatrix`: right is
(z, 0, -x) of the heading), takes the nearest ship of the first of its seven ship types
that has one (`Find_Closest_Craft_To_Location`, the class's type at +0x42c; `?` any,
`-` ends the list). The leader is the filled slot of the lowest rank. Then
`Send_Ships_In_Formation` (0x43c410) gives the leader the move to the point itself and
every other ship FOLLOW of the leader at its slot's offset from the leader's, so the group
holds the formation while it flies; forming up (`FormFormation`) gives each ship
FORM_FORMATION to its slot's own point instead. A path order does none of this:
`NetOrderObjectsWhatPath`'s `DeQueueCommand` gives every ship a copy of the same points.
The formation type a ship moves in is its craft process's `+0x13c`
(`CraftProcess::SetFormation`; the constructor's default is 3), from SET_FORMATION, whose
parameter becomes the type (posted with `DeQueueCommand(SET_FORMATION, 1)` a ship moves
in the column, 2 the X; seen on the bench). The types are 0
`Assault Wall` and 1 `Column` (read from `AI/formations/*.frm`), and 2 and 3, built in code
(`XFormation`, `SheetFormation`, radius -1, so not scaled). A `Formation` keeps its slot
count at +4, ship radius at +8, slots at +0xc (0x30 bytes each: seven ship types, the ship
it holds at +0x1c, the offset (right, up, ahead) at +0x20, the rank at +0x2c) and its type
at +0x10.
*Use:* `spread` reads the queue's ships' formation type (the commonest among them), the
formation's slots, radii and ship types, and fills the slots as above, facing the first
leg; nothing of the formation is written, and the orders sent are stock's path orders, one
per ship (entries `mq_formations`, `mq_form_types`, `mq_proc_formation`, `mq_frm_*`,
`mq_slot_*`, `mq_min_radius`, `mq_ent_bounds`, `mq_bounds_radius`, `mq_class_shiptype`).

**The acknowledgement (hook `qol.move_paths`).** A ship speaks its acknowledgement as it
*takes* an order, not when the order is given: the processes' `Handle_New_Command`
(`CraftProcess`, and the cargo, colony and repair ships') call `Craft::Say` (0x4c30e0)
with a voice topic as they start the new command, and `Craft::Say`'s one call of
`CaptainsVoice::Say` (0x4c30f1 -> 0x45d720) plays it only for a ship of this machine's
player (`GameObject::IsLocal`) and remembers the last topic and time. Nothing of it is in
the order on the wire. So every path order QOL sent was spoken by each ship as it was
carried out. *Hook:* that call is re-pointed at `mq_say_hook`, which leaves the line out
(answers false, as `Say` does when it has nothing to say) for a ship whose order of QOL's
own has been carried out and not yet taken up by its process (the window between
`mq_dq_path_hook` and the tick seeing the ship fly the order), and calls the engine's
`Say` for everything else. **Which sends are the player's:** any send made while a
player's Tab right-click is handled (on the map or the minimap: a new queue's first run,
and a point that extends the run being flown, sent again at once) is that click's order
and is spoken as a stock click is. The sends QOL makes on its own from its step (a ship's
next run or next part at the end of its run, the places taken again after a formation
change) are quiet: their log line ends in `(quiet)`, and each acknowledgement left out is
logged. Only this machine's sound is touched; the orders sent are the same stock path
orders as before (entries `mq_say`, `mq_say_call`).

**Where a ship is on its path.** Each ship has a craft process (`GameObject+0x44`). When
it takes a new command (`CraftProcess::Handle_New_Command`, 0x430000), a path order's
`AiPath` moves from the object's next command (`+0x88`) to the process's `+0x88`, the
very object, and the point it heads to (`+0x12c`) starts at 0; `Move_To_Formation`
advances the index (skipping a point the ship is already at), and on arrival the process
goes to STOP (command `+0x38` 3) with another path in `+0x88` (seen on the bench: never
null, so only the pointer tells). So after the path hook has run
the engine's `DeQueueCommand`, QOL keeps each ship's `AiPath` pointer from its `+0x88`;
the ship is flying the order while its process's path is that pointer, and the queue
point it heads to is the one that equals the path's point at the index (an engine point
in between, a detour, keeps the last one found). When the pointer goes, the ship has
reached the end of the order; an order executed whose path never shows (arrived at once,
or refused) counts as flown after 1.5 s of game time, and one sent that never executes as
given up after 8 s.

**The step and the clock.** The queues advance once a frame where the player's own
input gives its orders: `cOverViewImp::Simulate`'s call of `mProcessKeyboardInput`
(0x51ef2e) goes to `mq_ov_keys_hook`, which calls it and then steps the queues. A path
order sent from inside the simulation step (after `GameObject::PreSimulateAll`, the first
place tried) is written and never carried out: on the bench every next run sent from
there stayed `POSTED` and the ships never moved, while the same order sent from the
overview's step is executed within the round. The timers run on the simulation's clock:
`GameObject::PreSimulateAll`'s call in `Simulate` (0x483327; static, the step's length in
seconds, 0.1 on the bench) goes to `mq_presim_hook`, which adds it up, so a paused game's
timers stand still. The clicks, the executors and the step are all on the game thread;
nothing the simulation reads is written but by the stock orders sent.

**The minimap.** Stock's minimap (`RadarComponent::Simulate`, 0x4e8a90) never touches the
sketch: a command click there asks `ActionMode::GetAction` and hands the action to the
bar's `BroadcastCommand`, a plain order, and the UI's minimap does the same from the
panel's always-step (ui/HUD.md, "The minimap"). So with Tab held a minimap click would
have been a plain move, which ends the queue. The UI now offers the click to
`QOL_MoveQueuePoint(xyz, action)` first (found by name, `find_export`): with the waypoint
key held (read through `cOverViewImp+0x30c`) and the queue on, QOL appends the point as a
3D right-click would and returns 1, and the UI gives no order; else 0, and the UI's stock
order goes out.

**For render3d.** `QOL_MoveQueueVersion()` (1) and
`QOL_MoveQueue(ship, xyz, flags, cap)`: for a `GameObject *`, -1 when QOL keeps no queues
(`PathStartsAtOnce=0` or the hook stood down), 0 when the ship has none, else the number
of points still ahead of it (at most `cap` written), from the one it heads to now, each
where this ship goes (its own target); flag bit 0 a warp leg, bit 1 a leg of a patrol
that loops back to its run's first point (a looping patrol is listed from the point the
ship heads to, round the loop). `QOL_MoveQueueGroup(ship, own, pts, flags, cap, queue)`
answers the same, and also the queue's own points (where the leader goes) into `pts` and
the queue's serial into `*queue`, so that several selected ships of one group can be drawn
as one path; render3d uses it when it is there. Cheap: no allocation, no log.

**`QOL.log`** (the first 600 lines of the queue):
- `move queue: new queue K, ships S`
- `move queue: appended point N (go|warp|patrol), queue K: M point(s), ships S` (M: the
  points still ahead of the group's last ship)
- `move queue: run sent: go|warp|patrol, P point(s) from point F, S ship(s), queue K`, and
  `next run sent: ...` when ships go on to the next run, `next part sent: ...` to the
  rest of a run split for the packet; then `, N ship(s) behind` when ships of the queue are
  not yet that far, ` (quiet)` for a send of QOL's own (no acknowledgement), and
  ` (split for the packet: R more later)` when it is split
- `move queue: acknowledgement left out, queue K ship ID (topic T)`, once per quiet order
- `move queue: cleared for N ship(s): stop|move|warp|path|<order>` (`<order>` is
  `AiCommandToName`'s, in lower case: `attack`, `guard`, `special_attack`, ...)
- `move queue: queue K spread (new queue|formation changed): formation T, scale X, P ship(s)
  in slots, L by layout`, then one line per ship: `move queue: queue K ship ID slot S|by
  layout: right R, up U, ahead A`
- `move queue: queue K ship ID passed point N, D from its target (x,z)` (D in 3D), and
  `... at the end of its run, point N, ...`; `, short of it` when a ship went past a point
  more than 200 from its own target (the engine moves a ship on to its next point about 150
  short of the one it heads to), `, nearer another ship's` when it stopped nearer another
  ship's target than its own
- `move queue: ship gone, queue K: S ship(s) left`, `move queue: queue K done, S ship(s)`,
  with `, each at its own target at every point` for a group whose ships all were, or
  `, N time(s) a ship not at its own target`
- `move queue: minimap point at x,z`, `move queue: key let go, the points are queued already`
- `move queue: reset (a game was loaded | PathStartsAtOnce off)`, `move queue: simulation
  step T ms` (once), `move queue: an order executed, its path never flown (...)`

**Open.** A network game against a stock player (it is stock's order, so it should simply
be carried out). A Tab click's own sends are spoken, one order per ship, so a group's
ships may each acknowledge a click (the engine's voice keeps its own pacing). Which of the bar's formation buttons gives which type was not
checked in game (the buttons' ODFs say `param` 1 to 4; on the bench, 1 gave the column).
A formation's up offsets (the column's and the wall's rows, the X's arms) are kept as stock
keeps them, so ships of a queue fly at different heights as they do in a stock group move. The double-click that throws a sketch away no longer stops the ships. The
key itself: it is the `enter_waypoint` binding, so it can be rebound in `Input.map` today;
issue #26 (key bindings in game) is the place for Shift. A binding there can rebind
`enter_waypoint`, or point `cOverViewImp+0x30c` (written once per mission by `Init`, at
0x51e7f9) at a key state of its own: all three readers and `QOL_MoveQueuePoint` go through
that pointer. Shift alone is taken without modifiers by `enter_waypoint` (`-Shift`) and
means "add to the selection" on a left click, so the binding has to say +Shift and drop
the -Shift.

**Seen on the bench (2026-11-05)**, on the `warp` scene, Tab held with Scene.asi's
`waypoint-key`: `testbench/scenarios/qol-move-queue.md` passes (a point appended while the
ship flies, sent again from point 2; a 3D point then a minimap point, the warp run sent
when the ship reached the first and flown; a queue ended by the bar's Stop and one by a
plain right-click; a point for one of two queued ships, which went on in a copy). By hand
in sessions: two and three ships flying a queue together; a patrol of three points (the
bar's Order > Patrol) looping, then a go point appended after it, sent when the ships
reached the patrol's last point; a ship killed in a queue (`ship gone`). The diagnostics
of the first sessions showed a ship's process taking the order's own `AiPath` and, on
arrival, STOP with another path in its place; and that a next run sent from inside the
simulation step was never executed (hence the overview's step). A Scene.asi `stop` (a
script's order, not the player's) does not clear a queue: the ship's run counts as ended.
Not yet seen: an attack or special weapon ending a queue, a run split for the packet, a
network game, render3d drawing `QOL_MoveQueue`.

## QOL-11: A construction ship does not block its own blueprint

*`QOL.asi`, stock-compatible. Built: `RigIgnoresSelf=` (default 1, a live row; 0 leaves
the ghost as stock). Issue #51, the first of three steps of #47; the next two (own ships
make way, #52; allies too, a rules change, #53) are not built.*

**Problem.** Placing a building with a construction ship selected often puts the
blueprint over the ship itself, and the ghost turns red: the ship is in its own way.

**Stock.** Each frame `cOverViewImp::Simulate` asks `ActionMode::GetAction` what a click
at the cursor would do, and for a construction ship the answer is
`ConstructionRig::GetAction` (0x4afa30): in build mode, over shroud the build is
allowed, otherwise it calls the class's `CanPlaceHere` (vtable +0x8, `CraftClass`'s at
0x4c01b0) with the position, **nothing to ignore** and the marking of blockers on. It
answers BUILD (0x19), plus 0x4000 ("no order") when the spot is not free; the overview
colours the ghost from that and `PopupPaletteImp::BroadcastCommand` sends nothing for a
refused click. `CanPlaceHere` reaches `Station_Placement::Is_Clear_For_Placement`
(0x494de0), which refuses the map edge, any blocked cell of the 50-unit placement grid
(stations, sites, terrain) and then every object whose bounding sphere overlaps the
footprint except the one it was told to ignore, the destroyed, background objects,
stations (the grid has them) and most nebulae. There is no team test: own, allied and
enemy ships block alike.

The simulation is the other half, and it is more lenient: when a construction ship
reaches its building spot, `CraftProcess::Build` (0x4355d0, the call at 0x4359b0) asks the
same `CanPlaceHere` with **the rig as the object to ignore**, on every node, and builds if
it says clear. A ship that stands on its own site is therefore no obstacle to the build:
it is already inside the spot's distance and the order moves it out. Only the ghost made
it one.

**With `QOL.asi`.** `ConstructionRig::GetAction` is patched at two places. Its first
instruction after the prologue is a virtual call on `this`, and `this` is lost a few
instructions later (the register holding it takes the position), so the first stub
(`rig_this_stub`, 8 bytes at 0x4afa37, which does what they did) stores `this` as the
object to ignore, or nothing when the setting is 0. The second (`rig_check_stub`, the 13
bytes at 0x4afa71 that load the class and make the `CanPlaceHere` call) makes the same
call with that value where stock passes nothing, then hands the answer back to the
unchanged code that follows. Nothing else changes: own warships, allies and enemies,
the grid and the map edge still block, so the only new green ghost is one whose sole
blocker is the constructing ship. The click now sends the ordinary BUILD, which every
peer treats as any other; stock's arrival check, which already ignores the rig, finds
the site clear. Both sites' bytes are checked first (`profiles/gog-1.1/qol.toml`, hook
`qol.rig_self`), else the ghost stays stock and the log says why. `QOL.log` says
`rig: the blueprint's spot is clear|blocked (...)` when the answer changes (at most 60
lines), which the scenario waits on.

**Why its own key and not `ClearBuildSite`.** The second step (own ships move out of the
way, issue #52) is a bigger feature with its own risks (orders sent for the player, a
held build) and will take `ClearBuildSite=`. This step is only the ghost's argument, so a
player can keep it with that one off, and each row says what it does.

**Several constructors.** The ghost is shown only with one object selected (stock) and
the check ignores that one. The palette sends one BUILD per selected rig, so with
several selected the others still count as blockers in the ghost: step 2 deals with it.

**Seen on the bench:** `testbench/scenarios/qol-rig-ignores-self.md`.

## QOL-13: The tactical camera stops short of the poles

*`QOL.asi`, stock-compatible. Built: `TacticalTiltCap=` in `QOL.ini`, default 1; hook
`qol.tactical_tilt`, `tilt.c`. Not yet seen in game.*

**Problem.** In the tactical view (Caps Lock), a long drag up or down with the right button
carries the camera over straight above (or below) the point it turns about, and it comes
out upside down: the scroll keys and the drag then work backwards.

**The engine.** `TacticalCamera::Scroll` (`0x4e4cb0`, vtable `+0x3c`; `mCheckCameraPan`'s
tactical branch and the right-drag call it) adds `CINEMATIC_ROTATION_COEFFECIENT` (0.035,
`RTS_CFG.h`) times the drag to the yaw (`+0xd8`) and the pitch (`+0xdc`), then wraps the
pitch into [0, 2 pi) by adding or taking 2 pi; nothing else bounds it. The pitch is
an elevation: `UpdateCamera`'s up vector is (sin p sin y, cos p, sin p cos y), world up at
0 (level with the map's plane) and upside down past +-pi/2, straight above or below.
`ResetToDefault` sets a negative pitch (a global times -0.55): above the plane is negative.
A first version kept the pitch between multiples of pi, which stopped the camera at the
plane and still let it roll over the top (seen in game, 2026-11-28).

**How `QOL.asi` does it.** The wrap's first `fcom dword [0.0]` (at `0x4e4cd7`, st(0) the new
pitch and the only value on the x87 stack, ecx the camera) becomes `call tilt_stub; nop`.
`tilt_clamp` takes the new pitch to (-pi, pi], by the wrap's own 2 pi (`0x6b2030`), and keeps it within pi/2 less 0.05 rad (about
87 degrees) of level, above and below the plane, and the stub then does the `fcom` itself, so
stock's wrap runs on the clamped value (a negative one comes back into [0, 2 pi)). A camera
that is already over (stock, before the plugin) comes back upright at the nearest limit.

**Multiplayer.** Only this player's camera; `RTS_CFG.h` stays stock.

## A script's input monitor (a crash fix, hook `qol.script_input`)

*`QOL.asi`, no key: it changes nothing a player sees, only a crash. Found on Fleet Operations:
Roots (PLAN-FLEETOPS.md, decision 500); the bug is stock's code.*

**The crash.** Starting the map editor (a new map or Edit Map) after playing Roots' first
tutorial, *TUTORIAL: Gameplay*, in the same run of the game kills the game at the first frame
after the load: madExcept's `exceptArmada2.txt` names an access violation at address 0, from
`DisplayInterface::SimulateAll` (through FleetOpsHook's `DisplayInterface_SimulateAll_Callback`).
Stock Roots, with nothing of ours installed, crashes the same way (bench, below); the editor
started without a scripted mission first works.

**Why.** A mission script watches the player's input through
`ScriptInterfaceImp::MonitorInputControls(fn)`: it stores `fn` in the engine's static
`s_inputCallbacks` (a `ScriptInputCallbacks`, at +0x24) and registers that object in the
simulate lists of view 0 and view 1 (`DisplayInterface::AddViewSimulate`); a null `fn` takes it
out of both again (`RemViewSimulate`). Each frame `ScriptInputCallbacks::AlwaysSimulate` (0x451dc0)
calls `fn` with no test, and when `fn` answers false it clears the field and leaves the object
registered. The tutorial's script ends that way, so the next view that simulates the object,
the editor's, calls address 0.

**The fix.** QOL replaces `AlwaysSimulate` at its entry with a jump to a `__fastcall` function
of its own (`script_always` in `qol.c`: `this` in ecx, the float popped by its `ret 4`, as the
original's), which does the same with the test the original lacks: no function, nothing called.
It leaves the registration as it is (taking it out from inside the list's own walk would free
the node the walk is on). It is display-side only: nothing the simulation or the network reads
changes, so a player with it plays a player without it. `QOL.log` says
`--- QOL script input monitor: called only while a script has one set, patched` at start-up and,
the first time the guard is needed, `script: the input monitor is registered with no function`.
On Armada II the editor is started with `-edit`, in a run of its own, so no mission script has
run before it there; the guard is the same on both builds.

**Seen on the bench:** `testbench/scenarios/fo-mapedit-after-tutorial.md` (Roots with every layer: the tutorial,
End Mission, Map Editor, Create new map, the editor up). Roots as it ships was driven the same way
by hand in a stock session (PLAN-FLEETOPS.md, decision 500): the editor opens from a fresh start
and crashes after the tutorial.

## A* path construction (an Out of Memory fix, hook `qol.astar_path`)

*`QOL.asi`, no key: it changes nothing a player sees, only a crash late in long games. The
bug is stock's code (issue #174).*

**The crash.** Late in long skirmishes the game stops with *"Out of Memory: Increase swap
file size."*, with plenty of memory free. Seen on the bench of armada2-decomp (a harness of
AI-only games on Armada II 1.1): 6 of 6 such crashes on `mp02ring`, each the 2 GB address
space used up by one runaway loop; the failing request was each time a 12 KB chunk of list
cells, under `A_Star_Search::Plan_Path` <- `Path_Planner::Plan_A_Path` <-
`CraftProcess::Path_To_Tactical_Range`, in the moments after a craft left a wormhole.

**Why.** When `Plan_Path` (0x40ad40) reaches the goal, it builds the result by following each
node's `Get_From` (A_Star_Node vtable +0x2c) back from the goal (search +0x18) towards the
start (+0x14), appending every node to the search's path list (+0x10) with
`linked_list::Add_Data`. The walk stops only on reaching the start or a null link. When a
chain loops back on itself without passing the start, as one left over from a wormhole exit
does, the walk never ends: it appends until the allocator fails, and the engine's out-of-memory
handler ends the game.

**The fix.** QOL replaces the walk at its first test (0x40ae5b, a jump) with a function of
its own (`astar_build` in `qol.c`) that walks the same way and adds the same nodes, but stops
after 20,000 nodes (`ASTAR_CAP`; a real path is a few hundred at most). A walk that reaches
the start goes on to `Plan_Path`'s found-path return (0x40ae8b), as stock. A walk that is
stopped goes to its no-path return (0x40ae4d), a result `Plan_A_Path` already handles (it
hands back no `AiPath`, and the craft asks again later); `Setup_Search` empties the path
list before the next search, so the partial list is not reused. The two returns are where
stock's own code restores `Plan_Path`'s registers and frame.

**Stock players.** Path planning is part of the simulation, so a change to it would
ordinarily belong to the rules layer. This one stays in `QOL.asi` because it changes no
result stock arrives at: a path stock builds is built the same, node for node, and the only
walk that differs is one stock never finishes, where stock crashes. A player with it can
play a player without it; in a game where the loop happens, the player without it still
crashes, as before.

`QOL.log` says `--- QOL A* path construction: a path whose chain never reaches its start is
no path, patched` at start-up and, each time the cap is needed (the first 20, then every
1000th), `astar: a path's Get_From chain does not reach its start: no path (<n>)`.

**Seen:** on armada2-decomp's harness, 6 `mp02ring` games that ran out of memory 3 times in 6
before ran to their end with the same plugin logic; the cap fired once, just after a craft was
queued at a wormhole exit, and memory stayed flat. Then with this `QOL.asi`, under Wine, three
`mp02ring` games against three without any cap: one of the three without ran out of memory
(the failing request again a 12 KB chunk, from inside the walk), none of the three with it did;
in one of those the cap fired once and the game played on to its 40-minute limit, its address
space flat at about 290 MB. Not yet on this repository's bench.

## On Fleet Operations: Roots

`./install --game fo-roots` puts QOL.asi into Roots' `Data/` with `qol/defaults/fo-roots.ini`
applied over `QOL.ini`: `PanSpeed`, `ShiftAddsToGroup` and `PathStartsAtOnce` run, every other key is 0
because it was measured beside Roots' own behaviour and found moot or blocked (PLAN-FLEETOPS.md,
"FO-7: QOL on Roots", decisions 100-115).

- **The pan hook** is `RTS_Configure`'s store over the parsed `FASTSCROLL_COEFFICIENT`.
  Roots' executable has the function byte for byte as stock, FleetOpsHook's one run-time
  write inside it is a call far past the site, and Roots' `RTS_CFG.h` has stock's value, so the
  hook is the same as on Armada II; `QOL.log` says `RTS_CFG.h parsed: ... now 0.0125`.
- **The overview** is read through `g_pOverView` (`ov_base()` in `qol.c`), since Roots
  constructs an enlarged one of its own instead of the static object. Anything of QOL that
  addresses the overview must do the same.
- **`ShiftAddsToGroup` is on** (decision 108): Roots has no Shift+number of its own, and every
  site `qol.shift_group` uses is stock's in the file and in memory. Roots jumps out of
  `mCheckGroupSelect` before its key loop to take **Alt+number** itself, and Roots' Alt+number
  empties the selection and recalls the *station* group, not QOL's "select and centre the ship
  group" (the log and Refit text say so): on Roots Shift+number adds, and Shift's old
  select-and-centre is gone (the second tap still centres). `fo-qol-groups` shows it.
- **`MaxSelection` stays 16 and `selection` and `special_select` are disabled** (decision 109):
  FleetOpsHook has moved the selection into an array of its own in the enlarged overview, at
  +0x3d0 (so the `+0xbc` sites are not stock's), with a cap of 30 in its own `Select` and in the
  group add of `mBindGroup`, and its own special-weapon gathering. Its readers are not ours to
  re-point, so QOL's array would disagree with them; Roots' 30 is already past stock's 16.
- **`BarKeys` stays off**: Roots' bar is FleetOpsHook's, up to 64 buttons with several per
  weapon classlabel, so the slot plan of QOL-1 does not hold there.
- **`PathStartsAtOnce` is on** (decision 114): QOL-10's queue reads and hooks only functions
  that Roots leaves byte for byte as stock's (the right-click and its release, `mAddPathPoint`,
  `QueueCommand` and `DeQueueCommand`, the `NetOrder*::Execute` family, the formation manager's
  two entries), reads the selection through `GetSelectList` and the overview through
  `g_pOverView`, and the three functions of Roots that it shares ground with
  (`mProcessKeyboardInput`, `Simulate`, `Craft::Say`) are marked verified. Two differences:
  `Craft::Say` is FleetOpsHook's port, so the re-pointed call of `CaptainsVoice::Say` never
  runs and the ships **speak as they take each leg** (QOL's own sends are not quiet there); and
  the engine moves a path on about 300 short of a point for the Mediterranean class, not the
  150 of stock's destroyers, which the log marks `short of it`. render3d (`EngineMoves = all` on
  Roots) draws QOL's queue where a ship has one and the engine's path for its ordinary moves.
  `fo-qol-move-queue` stages it: the bench cannot hold Tab, so `testbench/bench/roots-waypoint.sh`
  binds Roots' `enter_waypoint` to the middle mouse button in the clone.
- **`StationGroups` is off and `stations` is disabled** (decision 111): Roots replaces
  `cOverViewImp::Select` (the site that lets a second station be selected) and the bar's
  `mUpdateButtonsAndPosition` (the build button's enable site) with FleetOpsHook's own ports, so
  two of QOL-6's sites are in bodies that never run; Roots has station groups of its own.
- **`WarpDistance` stays 0** (decision 112): the hook is verified and installed, but Roots has no
  warp in its games (`GAME_OPTIONS_WARP = 0`, no warp option on the Instant Action settings, AI
  warp distance 999999), and the hook asks `isAllowWarpSpeed` first.
- **`RigIgnoresSelf` stays 0** (decision 113): the hook is verified and works (the log says the
  ship is ignored, the ghost is green, the click builds), but Roots' ghost is green over its
  own construction ship, and over other ships, with the key at 0 as well (`fo-qol-rig`,
  `fo-qol-rig-off`).

## QOL-14: The camera zooms out further

*Done (`QOL.asi`, `MaxZoomHeight=`, `zoom.c`). Seen in game 2026-12-02; the live change
from the Refit screen is not yet seen.*

The RTS camera stops zooming out at `OVERVIEW_MAX_HEIGHT`, 2200 in a stock `RTS_CFG.h`
(1.0 had 1500). On a large map that is well short of the whole map, and render3d's
`[View] Distance` (QOL-9) already draws far past it. Raising the value in the file works, but
the file is CRC-checked in network games (PanSpeed, above), so the height is set in memory.

`MaxZoomHeight=0` (the default) keeps the file's value; 1000 to 20000 sets the height. It is
live: a change on the Refit screen takes effect at the next zoom step. Only this player's view
changes. The raised height also changes what a zoom *level* means (0 is
`OVERVIEW_MIN_HEIGHT`, 1 is the limit), so a testbench scene's `Zoom=` frames a different
view with it set; the scenarios run with the default.

### Hook (`qol.max_zoom`)

- `RTS_Configure` stores the parsed value with one `fstp dword [0x709a1c]` at 0x4916b6, the
  shape of PanSpeed's store at 0x491777. Those six bytes become `call zoom_stub; nop`; the
  stub keeps the file's value and stores the height in force. A second parse stores it again.
- The readers are `ParabolicCamera::Zoom` (0x4dfbd0) and `ParabolicCamera::SetZoomLevel`
  (0x4dfcc0), on every step; nothing the simulation reads uses the value.

### Seen

2026-12-02, GOG 1.1 with Refit, quick-start `mp04assault`, a stock `RTS_CFG.h` (2200) unless
named; the camera zoomed fully out with the wheel, then the limit and the camera's height read
from the game (`OVERVIEW_MAX_HEIGHT`, `gParabolicCamera` +0x54):

| Build | `MaxZoomHeight` | `RTS_CFG.h` | Limit | Height zoomed out |
|---|---|---|---|---|
| without QOL-14 | none | stock | 2200 | 2200 |
| QOL-14 | 5000 | stock | 5000 | 5000 |
| QOL-14 | 0 | stock | 2200 | 2200 |
| without QOL-14 | none | edited to 5000 | 5000 | 5000 |

The file stayed byte-for-byte stock in the QOL-14 runs. The zoomed-out view at 5000 matches the
edited file's (mean difference in the map area 1.7 of 255, against 13.4 between 2200 and 5000).

