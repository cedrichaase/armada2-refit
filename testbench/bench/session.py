"""One bench session: a private copy of the game on a private headless display.

    clone     reflink copies of the game directory and the Wine prefix -- the user's
              install is never written, and a run can do anything to its copy
    prepare   the resolution into ARMADA.PRF; the resolution-dependent layers (HUD
              canvas, cursors, font) rebuilt for it; or a2mod stock
    display   sway, headless, one output at exactly the resolution under test, with
              Xwayland inside it -- the same Xwayland path the game takes under Hyprland
    input     a2input: a virtual pointer and keyboard on that sway's seat
    game      launched through umu, exactly as Heroic launches it
    teardown  game, display and input stopped; logs gathered; the clone deleted

A session outlives the process that started it (`a2test session start` returns while
the game keeps running), so everything needed to reattach is in session.json.
"""
import datetime
import fcntl
import glob
import hashlib
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import threading
import uuid
import time
from pathlib import Path

from . import config, jobs, legacy, original, slots, stockcache
from .log import Log


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # a zombie is not alive
    try:
        return Path(f'/proc/{pid}/stat').read_text().split(') ', 1)[1][0] != 'Z'
    except OSError:
        return False


def _die_with_parent():
    """preexec_fn: SIGTERM this child when the thread that started it exits (Linux
    PR_SET_PDEATHSIG, option 1), so a killed driver cannot leave it running."""
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM, 0, 0, 0)


def kill_group(pid, sig=signal.SIGTERM):
    """Everything here is started with setsid, so its pid is its process group -- but a
    pid out of session.json may be long gone and reused.  Only a group that pid still
    LEADS, and never the bench's own, is signalled."""
    if not pid or pid in (os.getpid(), os.getpgrp()):
        return
    try:
        pgid = os.getpgid(pid)
    except OSError:
        pgid = pid          # the leader has exited; its group may live on without it
        if not _group_has_members(pgid):
            return
    if pgid != pid or pgid == os.getpgrp():
        return
    try:
        os.killpg(pgid, sig)
    except OSError:
        pass


def _group_pids(pgid):
    out = set()
    if not pgid:
        return out
    for d in glob.glob('/proc/[0-9]*/stat'):
        try:
            if int(Path(d).read_text().rsplit(')', 1)[1].split()[2]) == pgid:
                out.add(int(d.split('/')[2]))
        except (OSError, ValueError, IndexError):
            continue
    return out


def _group_has_members(pgid):
    for d in glob.glob('/proc/[0-9]*/stat'):
        try:
            if int(Path(d).read_text().rsplit(')', 1)[1].split()[2]) == pgid:
                return True
        except (OSError, ValueError, IndexError):
            continue
    return False


def split_args(args):
    """The game's arguments from one string: words, with a double-quoted run kept as one
    (`-nointro "Blue Skies.bzn"`). Backslashes are kept as typed (`save\\s1.sav`)."""
    out = []
    for w in shlex.split(args or '', posix=False):
        if len(w) >= 2 and w[0] == w[-1] and w[0] in '"\'':
            w = w[1:-1]
        out.append(w)
    return out


class GameError(Exception):
    pass


def set_xml_value(path, key, value):
    """`<key>old</key>` to `<key>value</key>` in Fleet Operations: Roots' Settings.xml,
    the file otherwise untouched; a key the file does not have is added before the
    closing tag."""
    path = Path(path)
    text = path.read_text(encoding='utf-8-sig', errors='replace')
    pat = re.compile(r'(<%s>)[^<]*(</%s>)' % (re.escape(key), re.escape(key)))
    if pat.search(text):
        text = pat.sub(lambda m: f'{m.group(1)}{value}{m.group(2)}', text, count=1)
    else:
        i = text.rfind('</')
        if i < 0:
            raise GameError(f'{path}: not a Settings.xml (no closing tag)')
        text = text[:i] + f'\t<{key}>{value}</{key}>\n' + text[i:]
    path.write_text(text, encoding='utf-8')


def exe_identity(path):
    """`exe: {name, sha256, timestamp, image_size, sections}` of the executable at path
    (phase 8, contract P1; crates/a2engine/src/pe.rs is the run-time twin and its
    fixtures pin the same fingerprint). The hex strings are what the plugins log
    (`engine: <exe> timestamp 0x.., image size 0x.., sections 0x..`); the sha256
    is the bench's alone, never a run-time key. None parts if the file is not a PE."""
    path = Path(path)
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        head = f.read(0x2000)
        h.update(head)
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    out = dict(name=path.name, sha256=h.hexdigest(), timestamp=None, image_size=None, sections=None)
    try:
        nt = struct.unpack_from('<I', head, 0x3c)[0]
        if head[:2] != b'MZ' or head[nt:nt + 4] != b'PE\0\0':
            return out
        count, ts = struct.unpack_from('<HI', head, nt + 6)
        opt_size = struct.unpack_from('<H', head, nt + 20)[0]
        opt = nt + 24
        size = struct.unpack_from('<I', head, opt + 56)[0]
        fnv = 0x811c9dc5
        for i in range(count):
            at = opt + opt_size + i * 40
            name = head[at:at + 8]
            vsize, va, raw = struct.unpack_from('<III', head, at + 8)
            for chunk in (name, struct.pack('<III', va, vsize, raw)):
                for b in chunk:
                    fnv = ((fnv ^ b) * 0x01000193) & 0xffffffff
        out.update(timestamp=f'{ts:#010x}', image_size=f'{size:#x}', sections=f'{fnv:#010x}')
    except (struct.error, IndexError):
        pass
    return out


def checkout_provenance(path):
    """A checkout given to --install: its absolute path and the commit it is at, with
    `-dirty` when it has uncommitted changes -- the report records exactly this."""
    p = Path(path).expanduser().resolve()
    if not os.access(p / 'install', os.X_OK):
        raise GameError(f'{p}: no executable ./install (not a checkout of either repository?)')
    r = subprocess.run(['git', '-C', str(p), 'describe', '--always', '--dirty', '--abbrev=10'],
                       capture_output=True, text=True)
    return dict(path=str(p), describe=r.stdout.strip() if r.returncode == 0 else 'not a git checkout')


LAVAPIPE_ICD = '/usr/share/vulkan/icd.d/lvp_icd.json'


def vulkan_device():
    """Where a bench game's Vulkan draws: `gpu` (the default, the physical GPU DXVK uses)
    or `lavapipe` (Mesa's CPU Vulkan), by `--vulkan-device` / `A2TEST_VULKAN_DEVICE`."""
    return 'lavapipe' if os.environ.get('A2TEST_VULKAN_DEVICE', '').lower() == 'lavapipe' else 'gpu'


def vulkan_validate():
    """The Khronos validation layer on a Vulkan game: on unless `--no-validate` /
    `A2TEST_VULKAN_VALIDATE=0` (timing runs)."""
    return os.environ.get('A2TEST_VULKAN_VALIDATE', '1') != '0'


def set_vulkan_keys(ini):
    """Put the clone's `Display8.ini` (beside the game's executable) in step with the
    bench's Vulkan rules, for every launch path: when its `Backend=` names Vulkan or
    `auto`, `Validate=1` (`Validate=0` with `--no-validate`) and, with `--vulkan-device
    lavapipe`, `Device=llvmpipe` unless a `Device=` is set. Only ever a bench clone's
    ini. Returns the text it left, '' when there is no ini."""
    ini = Path(ini)
    try:
        text = ini.read_text(errors='replace')
    except OSError:
        return ''
    m = re.search(r'^Backend=(.*)$', text, re.M | re.I)
    if not m or not re.search(r'vulkan|auto', m.group(1), re.I):
        return text

    def put(t, key, val, only_if_empty=False):
        km = re.search(rf'^{key}=(.*?)\r?$', t, re.M)
        if km:
            if only_if_empty and km.group(1).strip():
                return t
            return t[:km.start()] + f'{key}={val}' + t[km.end():]
        return re.sub(r'^\[Display8\][ \t]*\r?\n', lambda x: x.group(0) + f'{key}={val}\n', t, 1, re.M)

    new = put(text, 'Validate', '1' if vulkan_validate() else '0')
    if vulkan_device() == 'lavapipe':
        new = put(new, 'Device', 'llvmpipe', only_if_empty=True)
    if new != text:
        ini.write_text(new)
    return new


def missing_install(path):
    """Why the bench cannot clone `path` (the game folder or its Wine prefix), and how to
    name the right one."""
    what, key = (('Wine prefix', 'A2_PREFIX') if Path(path) == config.PREFIX
                 else ('install folder', 'A2_GAME'))
    heroic = ', '.join(config.GAME_DESC.get('install', {}).get('heroic', ())) or 'none'
    return (f"{config.GAME_ID}: no {what} at {path} (resolved from {key}, the config file, "
            f"Heroic's records of the apps {heroic}, then the descriptor's default name, in that "
            f"order). Set {key}=<path> in the environment or in a [{config.GAME_ID}] section of "
            f"~/.config/armada2-refit.conf (games/README.md, \"Choosing a game\"). "
            f"{config.GAME_DESC['label']} needs its own prefix: another game's runs the "
            f"front end but not all of it.")


def log_dirs(prefix, game):
    """The folders a plugin's log may be in: the prefix's LocalAppData logs folder, then
    the game directory. `prefix` is the directory WINEPREFIX points at (its `pfx` inside
    for Proton; the prefix itself for a plain Wine one)."""
    prefix = Path(prefix)
    out = []
    for base in (prefix / 'pfx', prefix):
        out += sorted((base / 'drive_c' / 'users').glob('*/AppData/Local/armada2-refit/logs'))
    return out + [Path(game)]


def log_path(dirs, name):
    for d in dirs:
        if (Path(d) / name).exists():
            return Path(d) / name
    return None


def vulkan_env(game_dir, logs=None):
    """The environment of a game whose Display8 draws on Vulkan (`Backend=vulkan` in its
    Display8.ini): Mesa's CPU Vulkan (lavapipe) as the only
    driver and the Khronos validation layer. Since testbench 3.70.0 the default is the
    physical GPU with the layer on (it catches errors before they can hang the GPU);
    `--vulkan-device lavapipe` (`A2TEST_VULKAN_DEVICE=lavapipe`) gives the CPU driver
    and `--no-validate` (`A2TEST_VULKAN_VALIDATE=0`) drops the layer (display/README.md,
    "Vulkan").

    On `Backend=d3d12` (vkd3d-proton, on the GPU) with `Validate=1`: the Khronos
    validation layer under vkd3d-proton (`VK_INSTANCE_LAYERS`), writing its errors and
    warnings to `logs/vvl.log` itself (`VK_LAYER_DEBUG_ACTION`, `VK_LAYER_LOG_FILENAME`):
    a messenger of vkd3d-proton's (`VKD3D_CONFIG=vk_debug`) hears nothing through the
    32-bit winevulkan, and would take the layer's own log away.

    On `Backend=auto` or a list that names Vulkan (display 0.7.0; `auto` is the shipped
    default from display 0.8.0): the drivers as they are, so the default game runs on
    the GPU as a player's does; with `Validate=1` the Khronos layer too, which Display8's
    messenger reports. `display/bench-mode.sh` puts such a Vulkan on lavapipe by
    `Device=llvmpipe` when `--vulkan-device lavapipe` asks, keeping the GPU for the
    backends after it."""
    ini = Path(game_dir) / 'Display8.ini'
    try:
        text = ini.read_text(errors='replace')
    except OSError:
        return {}
    keys = {m.group(1).lower(): m.group(2).strip().lower()
            for m in re.finditer(r'^\s*(\w+)\s*=\s*(.*?)\s*$', text, re.M)}
    # Since display 1.0.0 the stub is Display8's one mode and `Mode=` is retired (read past,
    # and absent from the shipped ini): only a retired `Mode=forward` left in an old ini is
    # not the stub, and Display8 runs the stub then too. Gating on `Mode=stub` left every
    # game without the validation layer (found in FO-A, 2026-11-06).
    stub = keys.get('mode', 'stub') in ('stub', 'forward', '')
    if stub and keys.get('backend') == 'd3d12' and keys.get('validate') == '1':
        env = {'VKD3D_CONFIG': 'vk_debug', 'VK_INSTANCE_LAYERS': 'VK_LAYER_KHRONOS_validation', 'VK_LAYER_DEBUG_ACTION': 'VK_DBG_LAYER_ACTION_LOG_MSG',
               'VK_LAYER_REPORT_FLAGS': 'error,warn'}
        if logs is not None:
            env['VK_LAYER_LOG_FILENAME'] = str(Path(logs) / 'vvl.log')
        return env
    if not stub:
        return {}
    order = {w.strip() for w in keys.get('backend', '').split(',')}
    if keys.get('backend') != 'vulkan':
        if order & {'vulkan', 'auto'} and keys.get('validate') == '1' and vulkan_validate():
            return {'VK_INSTANCE_LAYERS': 'VK_LAYER_KHRONOS_validation'}
        return {}
    env = {}
    if vulkan_validate():
        env['VK_INSTANCE_LAYERS'] = 'VK_LAYER_KHRONOS_validation'
    else:
        env = {}
    if vulkan_device() == 'lavapipe':
        env.update(VK_DRIVER_FILES=LAVAPIPE_ICD, VK_ICD_FILENAMES=LAVAPIPE_ICD)
    return env


class Session:
    def __init__(self, state, statefile):
        self.s = state
        self.statefile = Path(statefile)
        self.dir = Path(state['dir'])            # artifacts: kept
        self.work = Path(state['work'])          # clone, sockets, fifos: deleted
        self.res = tuple(state['res'])
        self.log = Log(self.dir)
        self.slot = None         # the game slot, in the process that created the session

    # ------------------------------------------------------------------ lifecycle

    @classmethod
    def create(cls, artifacts_dir, res, mod='refit', vnc=False, record=False,
               audio=False, keep=False, label='', stock_shell=None, installs=None, assets=None, slot=None,
               mute=None, stems=None, clock=None, layers=None, original=False, dxcfg=None):
        """`slot`: a game slot already taken for this session (several at once for a
        multi-player case, or handed down in A2_SLOT_FD); without one, waits for a slot here."""
        slot = slot or slots.adopt_from_env() or slots.acquire(label or 'session')[0]
        try:
            return cls._create(artifacts_dir, res, mod, vnc, record, audio, keep, label, stock_shell,
                               installs, assets, slot, mute, stems, clock, layers, original, dxcfg)
        except BaseException:
            slot.release()
            raise

    @classmethod
    def _create(cls, artifacts_dir, res, mod, vnc, record, audio, keep, label, stock_shell, installs, assets, slot,
                mute=None, stems=None, clock=None, layers=None, original=False, dxcfg=None):
        # timestamp and pid alone collide when a run starts cases in parallel threads
        with _SID_LOCK:
            n = next(_SID_SEQ)
        sid = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-') + f'{os.getpid() % 100000}' + (f'-{n}' if n else '')
        work = config.CACHE / 'sessions' / sid
        artifacts_dir = Path(artifacts_dir)
        for d in (work, artifacts_dir / 'shots', artifacts_dir / 'logs'):
            d.mkdir(parents=True, exist_ok=True)
        # assets='none': the game as someone without a texture pack gets it -- A2_DATA is
        # an empty directory, and this checkout's ./install runs into the clone unless
        # --install names others.
        # layers: only these of the registry's (layers.toml) -- `./install --only`, into a
        # clone that starts from stock; this checkout's unless --install names others.
        layers = [w for x in (layers or []) for w in re.split(r'[,\s]+', x) if w]
        if layers and mod != 'refit':
            raise GameError('--layers selects what ./install puts in; it cannot go with --mod stock')
        # original: GOG's files and nothing else (bench/original.py); dxcfg: keys of the
        # GOG wrapper's dxcfg.ini, a setting of the shipped game (display=application).
        if (original or dxcfg) and mod != 'stock':
            raise GameError('--original and --dxcfg go with --mod stock')
        if original and (stock_shell or stems):
            raise GameError('--original runs nothing of ours in the game: no --stock-shell, no --stems')
        if (assets == 'none' or layers) and mod == 'refit' and not installs:
            installs = [config.REPO]
        installs = [checkout_provenance(p) for p in (installs or [])]
        # The plugins' animation clock (`[Bench] Clock=`): --clock, a scenario's `Clock:`,
        # else A2TEST_CLOCK, else the player's (wall).
        clock = (clock or os.environ.get('A2TEST_CLOCK') or 'wall').strip().lower()
        if clock not in CLOCKS:
            raise GameError(f'clock {clock!r}: one of {", ".join(CLOCKS)}')
        state = dict(id=sid, game=config.GAME_ID, dir=str(artifacts_dir), work=str(work), res=list(res), mod=mod, stock_shell=stock_shell,
                     installs=installs, assets=assets, layers=layers or None,
                     mute=sorted(mute or []), stems=sorted(stems or []), clock=clock,
                     original=bool(original), dxcfg=list(dxcfg or []),
                     vnc=vnc, record=record, audio=audio, keep=keep, label=label,
                     created=now(), pids={}, env={}, shots=0, game_started=None,
                     exception_mtime=None, vnc_port=None,
                     # for the dashboard (bench/dash.py): the job it belongs to, its slot,
                     # the scene and the film take it was started for
                     job=jobs.current(), slot=slot.index, started=round(time.time(), 1),
                     scene=os.environ.get('SCENE'), take=os.environ.get('A2TEST_TAKE'))
        sess = cls(state, work / 'session.json')
        sess.slot = slot
        slot.describe(session=sid, pid=os.getpid(), worktree=str(config.REPO), job=state['job'])
        sess.save()
        (artifacts_dir / 'session.json').write_text(json.dumps({'statefile': str(sess.statefile)}))
        sess.log.meta(session=sid, resolution=config.res_name(res),
                      aspect=config.aspect_name(res), mod=mod, label=label, started=now(),
                      **({'assets': assets} if assets else {}),
                      **({'mute': ', '.join(sorted(mute))} if mute else {}),
                      **({'stems': ', '.join(sorted(stems))} if stems else {}),
                      **({'clock': clock} if clock != 'wall' else {}),
                      **({'original': 'GOG manifest'} if original else {}),
                      **({'dxcfg': ' '.join(dxcfg)} if dxcfg else {}),
                      **({'layers': ','.join(layers)} if layers else {}),
                      **({'installs': [f"{i['path']} @ {i['describe']}" for i in installs]} if installs else {}))
        return sess

    @classmethod
    def load(cls, statefile):
        state = json.loads(Path(statefile).read_text())
        return cls(state, statefile)

    def save(self):
        tmp = self.statefile.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.s, indent=1))
        tmp.replace(self.statefile)

    @property
    def game_dir(self):
        return self.work / 'game'

    @property
    def exe_dir(self):
        """Where the executable and the game's own files are in the clone (the game
        directory; `Data/` in Fleet Operations: Roots): plugins, their inis and logs, the
        settings file and exception.txt live here."""
        return self.game_dir / config.DATA_DIR if config.DATA_DIR else self.game_dir

    @property
    def prefix_dir(self):
        return self.work / 'prefix'

    @property
    def log_dirs(self):
        """Where the plugins write their logs: %LOCALAPPDATA%\\armada2-refit\\logs in this
        clone's Wine prefix, and the game directory (builds before 13.50.0, and the
        fallback when LOCALAPPDATA is unset or not writable)."""
        return log_dirs(self.prefix_dir, self.exe_dir)

    def log_path(self, name):
        """The file of the log `name` (a plugin's, or a file beside Armada2.exe), or None."""
        return log_path(self.log_dirs, name)

    # ------------------------------------------------------------------ clone + prepare

    def starts_from_stock(self):
        """`--mod stock` and `--install` (and so `--assets none`) start from stock."""
        return self.s['mod'] == 'stock' or bool(self.s.get('installs'))

    def clone(self):
        t = time.time()
        pairs = [(config.GAME, self.game_dir), (config.PREFIX, self.prefix_dir)]
        # A stock start takes the game from the stock cache (bench/stockcache.py): the
        # install with `a2mod stock` already run, made once per state of the install.
        self.s['stock_cache'] = None
        if config.LAYERS and self.starts_from_stock() and stockcache.enabled():
            if not config.GAME.is_dir():
                raise GameError(missing_install(config.GAME))
            try:
                info = stockcache.clone_stock(self.game_dir)
            except stockcache.StockCacheError as e:
                shutil.rmtree(self.game_dir, ignore_errors=True)
                self.log.action(f'stock cache not used: {str(e).splitlines()[0]}', status='warn',
                                detail=str(e))
            else:
                pairs = pairs[1:]
                self.s['stock_cache'] = {k: info[k] for k in ('key', 'built', 'built_now', 'build_seconds')}
                self.s['stock_cache_log'] = info['log']
                self.log.action(
                    f"stock game from the stock cache {info['key']}"
                    + (f" (built now, in {info['build_seconds']:.1f}s)" if info['built_now']
                       else f" (built {info['built']})"),
                    detail=f"{stockcache.ROOT / info['key'] / 'game'} -> {self.game_dir}")
        for src, dst in pairs:
            if not src.is_dir():
                raise GameError(missing_install(src))
            r = subprocess.run(['cp', '-a', '--reflink=always', str(src), str(dst)],
                               capture_output=True, text=True)
            if r.returncode:
                raise GameError(f'reflink clone of {src} failed (must be btrfs, same '
                                f'filesystem as {config.CACHE}): {r.stderr.strip()}')
        exe = self.game_dir / config.EXE_REL
        if exe.is_file():
            self.s['exe'] = exe_identity(exe)
            e = self.s['exe']
            self.log.action(f"{config.EXE_NAME} sha256 {e['sha256']}; timestamp {e['timestamp']}, image size "
                            f"{e['image_size']}, sections {e['sections']}")
        exc = self.exe_dir / config.LOG_CRASH
        self.s['exception_mtime'] = exc.stat().st_mtime if exc.exists() else None
        self.save()
        what = 'the prefix' if self.s.get('stock_cache') else 'the game and prefix'
        self.log.action(f'cloned {what} (reflink) in {time.time() - t:.1f}s',
                        detail='\n'.join(f'{a} -> {b}' for a, b in pairs))

    def prf(self):
        """The clone's settings file (the game descriptor's `[settings] file`, under the
        game's data directory); the adapters by `[settings] kind` are `armada-prf` and
        `fo-settings-xml`."""
        if config.SETTINGS_KIND not in ('armada-prf', 'armada1-prf', 'fo-settings-xml'):
            raise GameError(f'no settings adapter for {config.SETTINGS_KIND!r} '
                            f'({config.GAME_ID}) yet')
        return self.exe_dir / config.SETTINGS_FILE

    def prepare(self):
        w, h = self.res
        sw, sh = config.SHELL_RES
        if w < sw or h < sh:
            # The engine asks for the shell's mode (the descriptor's display.shell) and the
            # headless output must offer it: Fleet Operations: Roots asks for 1200x900 and,
            # on a 1280x720 output, dereferences a null display mode in
            # SetActiveDisplay_Internal (a madExcept dialog one second in; games/README.md).
            raise GameError(f'{config.GAME_ID}: the shell runs at {sw}x{sh}, so the bench '
                            f'output must be at least that; {w}x{h} is too small '
                            f'(use --res {max(w, sw)}x{max(h, sh)}, e.g. 1280x960)')
        if config.SETTINGS_KIND == 'fo-settings-xml':
            # Fleet Operations: Roots' Settings.xml in place of ARMADA.PRF: the display
            # mode, fullscreen, no MSAA from the settings (render3d's is its own).
            for key, val in (('displayWidth', w), ('displayHeight', h), ('WindowMode', 'False'),
                             ('multisample', 0), ('IntroVideo', 'False')):
                set_xml_value(self.prf(), key, val)
            self.log.action(f'{config.SETTINGS_FILE} display mode set to {w}x{h}, fullscreen, '
                            'no intro video')
        elif config.SETTINGS_KIND == 'armada1-prf':
            # Armada 1 (local measurement descriptor): resolution only; line 6 is one number.
            set_prf_resolution(self.prf(), w, h)
            self.log.action(f'{config.SETTINGS_FILE} resolution set to {w}x{h}')
        else:
            set_prf_resolution(self.prf(), w, h)
            self.log.action(f'{config.SETTINGS_FILE} resolution set to {w}x{h}')
            set_prf_interface_mode(self.prf(), 1)
            self.log.action(f'{config.SETTINGS_FILE} interface mode set to 1 (no unit view)')
        data = config.DATA
        if self.s.get('assets') == 'none':
            data = self.work / 'no-assets'
            data.mkdir(exist_ok=True)
        env = dict(os.environ, A2_GAME=str(self.game_dir), A2_GAME_DIR=str(self.game_dir),
                   A2_DATA=str(data),
                   XDG_DATA_HOME=str(self.work / 'xdg'), TMPDIR=str(self.work))
        plog = self.dir / 'logs' / 'prepare.log'
        installs = self.s.get('installs') or []
        stock = [] if self.s.get('stock_cache') else [[str(config.REPO / 'a2mod'), 'stock']]
        if self.s.get('stock_cache'):
            # Already stock: the clone came from the stock cache. Its a2mod output goes in
            # the log where the step's own would have been.
            with open(plog, 'a') as f:
                f.write(f"$ a2mod stock  (stock cache {self.s['stock_cache']['key']}, "
                        f"built {self.s['stock_cache']['built']})\n{self.s.get('stock_cache_log', '')}[cached]\n\n")
            self.log.action(f"prepare: a2mod stock, from the stock cache {self.s['stock_cache']['key']}",
                            detail='logs/prepare.log')
        if not config.LAYERS:
            # A game with no layers on offer (Fleet Operations: Roots in FO-1): nothing of
            # ours goes in; the clone is the game as it ships. An --install still runs
            # (a test tool such as testbench/memdiff, or a layer's own script measured
            # there by hand, FO-2), with no a2mod stock first: there is no stock to reach.
            steps = [[str(Path(i['path']) / 'install')] for i in installs]
            if not steps:
                self.log.action(f'prepare: {config.GAME_ID} has no layers on offer; nothing installed')
        elif self.s['mod'] == 'stock':
            steps = stock
        elif installs:
            # Checkouts stacked with --install: a known baseline first -- stock, whatever
            # the user's install happens to carry -- then each checkout's ./install, in
            # the order given, into the clone. So what the case shows is those commits
            # and nothing else, and the report names them.
            # With layers, each runs `--only` them (./install takes the others out).
            only = ['--only', ','.join(self.s['layers'])] if self.s.get('layers') else []
            steps = stock + [[str(Path(i['path']) / 'install')] + only for i in installs]
        else:
            # The user's install with this checkout's UI.asi: the UI lays the HUD, menus
            # and cursor out at run time for whatever mode is set, so the install takes
            # no resolution and every case runs the same one.  ui/install.sh also takes
            # out what the UI supersedes (HUD.asi, GridLayout.asi, Menus.asi) and puts
            # back the file-based HUD fixes the user's install may carry, as ./install
            # does (ui/README.md, "Installing").
            steps = [[str(config.REPO / 'ui/install.sh')]]
        with open(plog, 'a') as f:
            for cmd in steps:
                f.write(f'$ {" ".join(cmd)}\n')
                f.flush()
                r = subprocess.run(cmd, env=env, stdout=f, stderr=subprocess.STDOUT,
                                   cwd=str(Path(cmd[0]).parent))
                f.write(f'[exit {r.returncode}]\n\n')
                name = Path(cmd[0]).name
                if name == 'install':
                    i = next(i for i in installs if Path(i['path']) / 'install' == Path(cmd[0]))
                    name = f"{i['path']}/install @ {i['describe']}"
                if r.returncode:
                    self.log.action(f'prepare: {name} failed (exit {r.returncode})',
                                    status='fail', detail=f'see logs/prepare.log')
                    raise GameError(f'{name} failed; see {plog}')
                self.log.action(f'prepare: {name} {" ".join(cmd[1:])}', detail='logs/prepare.log')
        if self.s['mod'] == 'stock' and self.s.get('stock_shell') == 'embed':
            self.embed_stock_shell()
        if self.s.get('original'):
            self.make_original()
        self.set_dxcfg()
        self.empty_overlay()
        self.set_volumes()
        self.set_clock()

    # the player's files the plugins read in front of their inis (tools/settings/README.md)
    OVERLAY_FILES = ('RefitPlayer.ini', 'RefitPlayer.ini.tmp', 'UIPlayer.ini', 'UIPlayer.ini.migrated')

    def empty_overlay(self):
        """Every clone starts with no `RefitPlayer.ini` (and no `UIPlayer.ini`): the user's
        own choices must never reach a bench game. A scenario's `Overlay:` writes it again."""
        gone = []
        for name in self.OVERLAY_FILES:
            f = self.exe_dir / name
            if f.exists() or f.is_symlink():
                f.unlink()
                gone.append(name)
        self.log.action('overlay emptied' + (f' (removed {", ".join(gone)})' if gone else ''))

    def set_overlay(self, words):
        """Writes `Section:Key=value` words (and `--unset Section:Key`) into the clone's
        RefitPlayer.ini with tools/settings/overlay.py, the edit UI.asi makes. Returns
        (ok, what overlay.py said)."""
        words = list(words)
        for i, w in enumerate(words):
            if w == '--unset':
                continue
            if i and words[i - 1] == '--unset':
                continue
            if ':' not in w or '=' not in w:
                raise GameError(f'overlay word {w!r}: want Section:Key=value (or --unset Section:Key), '
                                'the section spelled as in the overlay, e.g. Render3D.World:Surfaces=0')
        r = subprocess.run([sys.executable, str(config.REPO / 'tools/settings/overlay.py'),
                            str(self.exe_dir / 'RefitPlayer.ini'), *words],
                           capture_output=True, text=True)
        out = ((r.stdout or '') + (r.stderr or '')).strip()
        if r.returncode:
            raise GameError(f'overlay {" ".join(words)} failed: {out}')
        self.log.action(f'overlay: {" ".join(words)}', detail=out or None)
        return out

    def drive_overlay(self, words):
        """`a2test drive overlay ...` in a running game: writes the overlay, then waits up to
        5 s for the hub in UI.asi to log `settings: RefitPlayer.ini changed` (it notices the
        file's stamp). Fails clearly when the game has no UI to notice."""
        key = 'settings: RefitPlayer.ini changed'
        before = (self.game_log('UI.log') or '').count(key)
        self.set_overlay(words)
        if not self.running():
            return True, 'written; the game is not running (it reads the file at start)'
        if self.game_log('UI.log') is None:
            return False, ('written, but this clone has no UI.asi / UI.log: nothing in the game '
                           'watches RefitPlayer.ini for a change (it is read at start)')
        end = time.time() + 5
        while time.time() < end:
            body = self.game_log('UI.log') or ''
            if body.count(key) > before:
                line = [l for l in body.splitlines() if key in l][-1].strip()
                return True, line
            time.sleep(0.2)
        return False, f'written, but UI.log shows no "{key}" within 5 s (is the hub running? see drive log UI.log)'

    def set_clock(self):
        """`--clock bench`: `[Bench] Clock=bench` in the clone's Render3D.ini and UI.ini, so
        every animation of the plugins runs on the simulation's time and a paused game
        draws the same frame from launch to launch (render3d/README.md, "The animation
        clock"). A plugin with no ini in the clone (stock) has nothing to set."""
        clock = self.s.get('clock') or 'wall'
        if clock == 'wall':
            return
        done = []
        for name in ('Render3D.ini', 'UI.ini'):
            ini = self.exe_dir / name
            if ini.exists():
                set_ini_value(ini, 'Bench', 'Clock', clock)
                done.append(name)
        self.log.action(f'[Bench] Clock={clock} in ' + (', '.join(done) if done else 'nothing (no plugin ini in the clone)'))

    def set_volumes(self):
        """`--mute` and `--stems` in the clone's ARMADA.PRF: a muted category at volume 0, a
        stem at full volume (20), so the stem carries the sound at its own level and the mix
        is made in the edit. The rest keep the player's own settings."""
        vols = {c: 0 for c in self.s.get('mute') or []}
        vols.update({c: VOLUME_MAX for c in self.s.get('stems') or []})
        if vols and config.SETTINGS_KIND != 'armada-prf':
            self.log.action(f'{config.SETTINGS_FILE}: --mute and --stems have no adapter for '
                            f'{config.SETTINGS_KIND!r} yet', status='warn')
        elif vols:
            set_prf_volumes(self.prf(), vols)
            self.log.action(f'{config.SETTINGS_FILE} volumes: ' + ', '.join(f'{c} {v}' for c, v in sorted(vols.items())))

    def dll_overrides(self):
        """The overrides the game launches with. Since display 1.0.0 nothing in the chain
        needs Direct3D 9; a clone that carries a `d3d9.dll` of its own (the old Display8 of
        `display/bench-abi.sh old-display`, which forwards to DXVK) gets its override."""
        o = config.DLL_OVERRIDES
        if (self.exe_dir / 'ddraw.dll').exists():
            o += ';ddraw=n,b'   # Armada 1: GOG's DirectDraw-to-d3d9 wrapper
        if (self.exe_dir / 'd3d9.dll').exists():
            o += ';d3d9=n,b'
        return o

    def make_original(self):
        """`--original`: the clone held to GOG's own manifest (bench/original.py): what
        it does not list goes, a listed file that differs fails the start. Runs before
        the bench writes its settings into ARMADA.PRF."""
        t = time.time()
        try:
            r = original.make_original(self.game_dir)
        except original.NotOriginal as e:
            raise GameError(str(e))
        self.s['original_check'] = r
        self.save()
        self.log.action(f"original: {r['files']} files match GOG's manifest ({time.time() - t:.1f}s)"
                        + (f"; removed {', '.join(r['removed'])}" if r['removed'] else '; nothing to remove')
                        + (f"; settings differ from shipped: {', '.join(r['settings'])}" if r['settings'] else ''))

    def set_dxcfg(self):
        """`--dxcfg key=value`: GOG's d3d8 wrapper reads `dxcfg.ini [dxcfg]`; shipped,
        `display=desktop` with `aspect=enabled` and `scaling=fit` draws the game's mode
        scaled into the desktop's, pillarboxed when the aspects differ. `display=application`
        gives the game the mode it asks for."""
        for kv in self.s.get('dxcfg') or []:
            k, v = kv.split('=', 1)
            set_ini_value(self.exe_dir / 'dxcfg.ini', 'dxcfg', k.strip(), v.strip())
            self.log.action(f'dxcfg.ini [dxcfg] {k.strip()}={v.strip()}')

    def embed_stock_shell(self):
        """Stock, except that the menus are one window with the game (menus/README.md,
        "One window"). Without Embed each menu is its own X11 window and injected clicks
        mostly never reach it: the stock Borg campaign click did nothing, twice
        (2026-09-26). Menus.asi goes back with nothing else on: no scaling, the stock
        800x600 shell mode, no backdrops, stock Esc. The HUD, font and cursors, which the
        stock baseline exists for, stay stock."""
        # Built from the last tag that has menus/ and cached in $A2_DATA (bench/legacy.py):
        # the layer left the repository in 15.2.0 and ./install no longer puts it in.
        legacy.embed(self.game_dir)
        self.log.action('stock shell embedded: Menus.asi with Embed=1 and nothing else, so menus take clicks')

    # ------------------------------------------------------------------ display

    def start_display(self):
        w, h = self.res
        rt = self.work / 'rt'
        rt.mkdir(mode=0o700, exist_ok=True)
        envfile = self.work / 'sway.env'
        conf = self.work / 'sway.conf'
        conf.write_text(f"""\
# generated by the Armada II test bench
output HEADLESS-1 mode --custom {w}x{h}@60Hz
output HEADLESS-1 bg #000000 solid_color
default_border none
default_floating_border none
focus_follows_mouse no
xwayland force
seat seat0 hide_cursor 0
exec sh -c 'env > {envfile}.tmp && mv {envfile}.tmp {envfile}'
""")
        env = dict(HOME=str(config.HOME), PATH=os.environ['PATH'], XDG_RUNTIME_DIR=str(rt),
                   WLR_BACKENDS='headless', WLR_HEADLESS_OUTPUTS='1',
                   WLR_LIBINPUT_NO_DEVICES='1', WLR_RENDER_DRM_DEVICE=_render_node())
        if os.environ.get('A2TEST_XWAYLAND_DEBUG'):
            # Xwayland inherits it: every request and event between it and sway, in
            # sway.log (pointer focus, locks and confinements). Large; for a short run.
            env['WAYLAND_DEBUG'] = 'client'
        slog = open(self.dir / 'logs' / 'sway.log', 'w')
        p = subprocess.Popen(['sway', '-c', str(conf)], env=env, stdout=slog, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True, cwd=str(self.work),
                             pass_fds=self._slot_fds())
        self.s['pids']['sway'] = p.pid
        if self.slot:       # the session's processes hold the slot from here: it outlives this one
            self.slot.describe(pid=p.pid)
        for _ in range(100):
            if envfile.exists():
                break
            if p.poll() is not None:
                raise GameError('sway exited during start-up; see logs/sway.log')
            time.sleep(0.1)
        else:
            raise GameError('sway did not come up in 10s; see logs/sway.log')
        senv = dict(l.split('=', 1) for l in envfile.read_text().splitlines() if '=' in l)
        self.s['env'] = dict(DISPLAY=senv['DISPLAY'], SWAYSOCK=senv['SWAYSOCK'],
                             WAYLAND_DISPLAY=str(rt / senv['WAYLAND_DISPLAY']),
                             XDG_RUNTIME_DIR=str(rt))
        self.save()
        self.log.action(f'headless display up: sway output HEADLESS-1 at {w}x{h}, '
                        f'Xwayland {self.s["env"]["DISPLAY"]}')
        self.start_input()
        if self.s['vnc']:
            self.start_vnc()
        if self.s['record']:
            self.start_recording()

    def _slot_fds(self):
        """The slot's descriptor, for the processes that make up the session to inherit
        (slots.py): it is taken while any of them lives."""
        return (self.slot.fd,) if self.slot and self.slot.fd is not None else ()

    def wl_env(self):
        e = self.s['env']
        return dict(os.environ, WAYLAND_DISPLAY=e['WAYLAND_DISPLAY'],
                    XDG_RUNTIME_DIR=e['XDG_RUNTIME_DIR'], SWAYSOCK=e['SWAYSOCK'])

    def swaymsg(self, *args):
        return subprocess.run(['swaymsg', '-s', self.s['env']['SWAYSOCK'], *args],
                              capture_output=True, text=True).stdout

    def start_input(self):
        build_input()
        infifo, outfifo = self.work / 'input.in', self.work / 'input.out'
        for f in (infifo, outfifo):
            if not f.exists():
                os.mkfifo(f)
        # O_RDWR on both ends: the daemon never sees EOF between clients, and a client's
        # open never blocks waiting for the other side.
        fin = os.open(infifo, os.O_RDWR)
        fout = os.open(outfifo, os.O_RDWR)
        err = open(self.dir / 'logs' / 'input.log', 'w')
        p = subprocess.Popen([str(config.INPUT_BIN), str(self.res[0]), str(self.res[1])],
                             stdin=fin, stdout=fout, stderr=err, env=self.wl_env(),
                             start_new_session=True)
        os.close(fin)
        os.close(fout)
        self.s['pids']['input'] = p.pid
        self.save()
        if self._input_reply(timeout=5) != 'ready':
            raise GameError('a2input did not start; see logs/input.log')

    def start_vnc(self):
        if not shutil.which('wayvnc'):
            self.log.note('VNC requested but wayvnc is not installed (pacman -S wayvnc); continuing without it',
                          status='warn')
            return
        with _VNC_LOCK:            # parallel cases: a port one of them has claimed may not be bound yet
            port = config.VNC_BASE_PORT
            while port in _VNC_CLAIMED or _port_busy(port):
                port += 1
            _VNC_CLAIMED.add(port)
        vlog = open(self.dir / 'logs' / 'wayvnc.log', 'w')
        p = subprocess.Popen(['wayvnc', '--disable-input', '-o', 'HEADLESS-1', '127.0.0.1', str(port)],
                             env=self.wl_env(), stdout=vlog, stderr=subprocess.STDOUT,
                             start_new_session=True)
        self.s['pids']['vnc'] = p.pid
        self.s['vnc_port'] = port
        self.save()
        self.log.note(f'VNC (view-only) on 127.0.0.1:{port} -- e.g. `vncviewer localhost:{port}`')
        print(f'  watch: vncviewer localhost:{port}', flush=True)

    def start_recording(self):
        if not shutil.which('wf-recorder'):
            self.log.note('recording requested but wf-recorder is not installed (pacman -S wf-recorder)',
                          status='warn')
            return
        out = self.dir / 'run.mp4'
        rlog = open(self.dir / 'logs' / 'wf-recorder.log', 'w')
        p = subprocess.Popen(['wf-recorder', '-o', 'HEADLESS-1', '-y', '-r', '15', '-f', str(out)],
                             env=self.wl_env(), stdout=rlog, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        self.s['pids']['record'] = p.pid
        self.save()
        self.log.note('recording the run to run.mp4')

    # ------------------------------------------------------------------ input

    def _input_reply(self, timeout=10):
        fd = os.open(self.work / 'input.out', os.O_RDONLY | os.O_NONBLOCK)
        buf = b''
        end = time.time() + timeout
        try:
            while time.time() < end:
                try:
                    chunk = os.read(fd, 4096)
                except BlockingIOError:
                    chunk = b''
                buf += chunk
                if b'\n' in buf:
                    return buf.split(b'\n', 1)[0].decode()
                time.sleep(0.01)
        finally:
            os.close(fd)
        return None

    def input(self, cmd):
        """Send one command to a2input and wait for its answer."""
        if not pid_alive(self.s['pids'].get('input')):
            raise GameError('the input daemon is not running')
        with open(self.work / 'input.lock', 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # drop any answer a previous, interrupted client never collected
            fd = os.open(self.work / 'input.out', os.O_RDONLY | os.O_NONBLOCK)
            try:
                while os.read(fd, 4096):
                    pass
            except BlockingIOError:
                pass
            finally:
                os.close(fd)
            with open(self.work / 'input.in', 'w') as f:
                f.write(cmd.rstrip('\n') + '\n')
            r = self._input_reply(timeout=30)
        if r != 'ok':
            raise GameError(f'input "{cmd}": {r or "no answer"}')

    def move(self, x, y):
        """Put the pointer at x,y -- by relative motion once its position is known.
        In a mission the game keeps its own cursor and moves it by (absolute position -
        a reference point it fixes once, then tries to warp back to); Xwayland cannot
        warp a virtual pointer, so absolute moves arrived as ever-growing jumps and the
        cursor piled into the corner (+50 across drew +200, +250, +300 ...).  Relative
        motion moved it exactly, and moves the compositor's pointer the same way, so
        the shell's Win32 menus see the same position (measured 2026-09-26)."""
        w, h = self.res
        x = min(max(int(round(x)), 0), w - 1)
        y = min(max(int(round(y)), 0), h - 1)
        cur = self.s.get('cursor')
        if cur is None:
            self.input(f'move {x} {y}')
        elif (x, y) != tuple(cur):
            self.input(f'rel {x - cur[0]} {y - cur[1]}')
        self.s['cursor'] = [x, y]
        self.save()

    def to_corner(self):
        """Push the pointer into the bottom right corner, where every pointer stops
        whatever it was: the compositor's, a locked one and the game's alike. After a
        change of focus the compositor's and the game's pointers can part (the motion
        made while one is locked moves only the other), and `move` then aims from a
        place neither is at; this puts both back where `move` thinks they are."""
        w, h = self.res
        # in steps short enough not to read as a jump of the pointer (UI.asi's
        # PointerLog logs one of more than 320 pixels between two frames)
        for _ in range((2 * max(w, h)) // 100 + 1):
            self.input('rel 100 100')
            time.sleep(0.02)
        self.s['cursor'] = [w - 1, h - 1]
        self.save()

    def glide(self, x, y, steps=8):
        """Move there in a few steps: the menu buttons only light up (and the shell only
        tracks the hover) on WM_MOUSEMOVE inside them, which a single jump can skip."""
        cx, cy = self.s.get('cursor') or [x - 40, y]
        for i in range(1, steps + 1):
            self.move(cx + (x - cx) * i / steps, cy + (y - cy) * i / steps)
            time.sleep(0.02)

    def click(self, x, y, button=1, double=False):
        self.glide(x, y)
        time.sleep(0.15)
        for _ in range(2 if double else 1):
            self.input(f'down {button}')
            time.sleep(0.08)
            self.input(f'up {button}')
            time.sleep(0.08)

    def drag(self, x0, y0, x1, y1, button=1):
        """Press at one point, glide to the other with the button held, release: a
        selection box in a mission."""
        self.glide(x0, y0)
        time.sleep(0.15)
        self.input(f'down {button}')
        time.sleep(0.1)
        self.glide(x1, y1, steps=16)
        time.sleep(0.15)
        self.input(f'up {button}')
        time.sleep(0.1)

    def key(self, combo):
        self.input(f'key {combo}')

    def type(self, text):
        self.input(f'type {text}')

    def wheel(self, n):
        self.input(f'wheel {n}')

    def take_focus(self, seconds=1.0, how='window'):
        """Take the focus away from the game for a while and give it back, as a player
        does who switches to another window (`window`: a terminal on the session's sway,
        focused, which takes the game out of full screen, then closed) or takes a
        region screenshot (`overlay`: `slurp`, a layer-shell overlay over everything,
        with a region dragged on it; `screenshot`: as Omarchy's screenshot key takes
        one, a frozen screen first, `hyprpicker -r -z`, another layer-shell overlay
        that takes the keyboard, then `slurp` over it, the freeze ended after). The
        pointer ends where it started."""
        env = self.wl_env()
        if how in ('overlay', 'screenshot'):
            if not shutil.which('slurp'):
                raise GameError('slurp is not installed: no overlay to take the focus with')
            slog = open(self.dir / 'logs' / 'slurp.log', 'a')
            freeze = None
            if how == 'screenshot':
                if not shutil.which('hyprpicker'):
                    raise GameError('hyprpicker is not installed: no screen freeze to take a screenshot with')
                # the session's sway only: nothing of the user's own session
                fenv = {k: v for k, v in env.items()
                        if k not in ('HYPRLAND_INSTANCE_SIGNATURE', 'NIRI_SOCKET', 'DISPLAY')}
                freeze = subprocess.Popen(['hyprpicker', '-r', '-z'], env=fenv, stdout=slog,
                                          stderr=subprocess.STDOUT, start_new_session=True)
                time.sleep(0.1)
            p = subprocess.Popen(['slurp'], env=env, stdout=slog, stderr=subprocess.STDOUT)
            time.sleep(max(seconds, 0.5))
            # a move first: the overlay takes the pointer only once it moves over it
            self.input('rel 10 10')
            time.sleep(0.3)
            self.input('down 1')
            time.sleep(0.1)
            self.input('rel 120 80')
            time.sleep(0.2)
            self.input('up 1')
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                raise GameError('slurp did not take the region dragged on it (logs/slurp.log)')
            if freeze:
                time.sleep(0.1)
                freeze.terminate()
                try:
                    freeze.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    freeze.kill()
            self.input('rel -130 -90')
        else:
            term = next((t for t in ('foot', 'alacritty', 'kitty') if shutil.which(t)), None)
            if not term:
                raise GameError('no terminal (foot, alacritty, kitty) to take the focus with')
            app = f'a2test-focus-{os.getpid()}'
            args = [term, '-a', app] if term == 'foot' else [term, '--class', app]
            p = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            for _ in range(50):
                if f'"app_id": "{app}"' in self.swaymsg('-t', 'get_tree'):
                    break
                time.sleep(0.1)
            self.swaymsg(f'[app_id="{app}"] focus')
            time.sleep(seconds)
            self.swaymsg(f'[app_id="{app}"] kill')
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
            self.swaymsg('[shell="xwayland"] focus')
            self.swaymsg('[shell="xwayland"] fullscreen enable')
        time.sleep(0.5)

    def show_bar(self, height=None):
        """A bar along the top of the screen, as a desktop's panel is (Omarchy's,
        waybar): a layer-shell surface that takes the pointer and never the keyboard.
        `swaynag` on the overlay layer, since sway draws its top layer under a
        full-screen window where Hyprland still gives that layer the pointer. Stays
        until `hide_bar` or the session ends."""
        if self.s.get('pids', {}).get('bar'):
            return
        if not shutil.which('swaynag'):
            raise GameError('swaynag is not installed: no bar to show')
        # the session's sway only: nothing of the user's own session
        env = {k: v for k, v in self.wl_env().items()
               if k not in ('HYPRLAND_INSTANCE_SIGNATURE', 'NIRI_SOCKET', 'DISPLAY')}
        args = ['swaynag', '-y', 'overlay', '-e', 'top', '-t', 'warning', '-m', 'a2test bar',
                '--background', '202020', '--text', 'cccccc', '--border-bottom-size', '0']
        if height:
            pad = max(0, (int(height) - 14) // 2)
            args += ['--message-padding', str(pad)]
        blog = open(self.dir / 'logs' / 'bar.log', 'a')
        p = subprocess.Popen(args, env=env, stdout=blog, stderr=subprocess.STDOUT,
                             start_new_session=True)
        self.s['pids']['bar'] = p.pid
        self.save()
        time.sleep(1.0)
        if p.poll() is not None:
            self.s['pids'].pop('bar', None)
            self.save()
            raise GameError('swaynag exited at once (logs/bar.log)')

    def hide_bar(self):
        pid = self.s.get('pids', {}).pop('bar', None)
        self.save()
        if pid:
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            time.sleep(0.3)

    # ------------------------------------------------------------------ game

    def launch(self, args='-nointro'):
        if self.game_pid():
            raise GameError('the game is already running in this session')
        if self.s.get('original'):
            extra = original.foreign_modules(self.exe_dir, self.game_dir)
            if extra:
                raise GameError(f"--original, but {', '.join(extra)} beside the executable: GOG's "
                                'manifest does not list them')
        g = self.game_dir
        d = self.exe_dir                 # the plugins' and the game's own files
        exe = g / config.EXE_REL          # launched where it is, beside the game's files
        for name in ('Menus.log', 'HUD.log', 'QOL.log', 'QOLRules.log', 'GridLayout.log',
                     'BinkProxy.log', 'Scene.log', 'Scene.marks', 'Armada2_d3d9.log',
                     'Render3D.log', 'Stems.log', 'UI.log', 'Online.log',
                     'Display8.log', 'Display8.inventory.tsv', 'Display8.mark'):
            for ld in self.log_dirs:
                try:
                    (ld / name).unlink()
                except FileNotFoundError:
                    pass
        logs = self.dir / 'logs'
        e = self.s['env']
        env = {k: v for k, v in os.environ.items()
               if k not in ('WAYLAND_DISPLAY', 'SWAYSOCK', 'WINEPREFIX', 'LD_PRELOAD')}
        env.update(
            DISPLAY=e['DISPLAY'],
            GAMEID='umu-0', STORE='gog', PROTONPATH=str(config.PROTON),
            WINEPREFIX=str(self.prefix_dir), STEAM_COMPAT_DATA_PATH=str(self.prefix_dir),
            STEAM_COMPAT_INSTALL_PATH=str(g),
            STEAM_COMPAT_CLIENT_INSTALL_PATH=str(config.HOME / '.local/share/.steam/steam'),
            STEAM_COMPAT_APP_ID='0', SteamAppId='0', SteamGameId='a2test',
            UMU_RUNTIME_UPDATE='0',
            WINEDLLOVERRIDES=self.dll_overrides(),
            WINEDEBUG=os.environ.get('A2TEST_WINEDEBUG', '-all,err+all'),
            WINE_FULLSCREEN_FSR='0',
            DXVK_LOG_PATH=str(logs), DXVK_LOG_LEVEL='info',
        )
        if not self.s['audio']:
            # Silence by giving the game a device that plays nowhere.  History, all measured:
            # - PULSE_SINK at a null sink: winepulse ignores it and uses the server default;
            #   the user heard the menu music and the Borg cutscene.
            # - Disabling winepulse and winealsa: Proton-CachyOS's winepipewire.drv, which
            #   this prefix uses, still played the menu music (2026-09-26).
            # - Disabling every driver: Armada2.exe dies at start-up without an audio
            #   device (`virtual_setup_exception stack overflow`, every case).
            # So: a null sink of this session's on the real server, pre-registered in the
            # clone's registry under our own GUID and made Wine's default output
            # (mmdevapi reads Software\Wine\Drivers\<drv>\DefaultOutput).  The watchdog
            # checks the game's stream lands there and moves it there if not.
            sink = self.start_null_sink()
            if self.s.get('stems'):
                self.start_stems()
            env['WINEDLLOVERRIDES'] = self.dll_overrides() + ';winealsa.drv=d;wineoss.drv=d'
            route_wine_audio(self.prefix_dir / 'pfx' / 'user.reg', sink)
        set_vulkan_keys(d / 'Display8.ini')
        venv = vulkan_env(d, self.dir / 'logs')
        env.update(venv)
        # a marker the watchdog can match whatever pid namespace the game ends up in
        env['PULSE_PROP'] = f'a2test.session={self.s["id"]}'
        env['PIPEWIRE_PROPS'] = f'{{ a2test.session = "{self.s["id"]}" }}'
        (logs / 'launch-env.txt').write_text(
            f'cwd: {exe.parent}\nargv: python3 {config.UMU} {exe} {args}\n'
            f'vulkan validation: {"on" if "VK_INSTANCE_LAYERS" in venv else "off"}\n\n' +
            ''.join(f'{k}={v}\n' for k, v in sorted(env.items())))
        wlog = open(logs / 'wine.log', 'a')
        wlog.write(f'--- {now()} launch {config.EXE_NAME} {args}\n')
        wlog.flush()
        p = subprocess.Popen(['python3', str(config.UMU), str(exe), *split_args(args)],
                             env=env, cwd=str(exe.parent), stdout=wlog, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True, pass_fds=self._slot_fds())
        self.s['pids']['launcher'] = p.pid
        self.s['game_started'] = time.time()
        self.s['launch_args'] = args
        self.save()
        for _ in range(1200):
            if self.game_pid():
                break
            if p.poll() is not None:
                raise GameError(f'the launcher exited ({p.returncode}) before the game started; see logs/wine.log')
            time.sleep(0.1)
        else:
            raise GameError(f'{config.EXE_NAME} did not appear within 120s; see logs/wine.log')
        self.log.action(f'launched {config.EXE_NAME} {args} through umu (pid {self.game_pid()}), '
                        f'Vulkan validation {"on" if "VK_INSTANCE_LAYERS" in venv else "off"}' +
                        ('' if self.s['audio'] else f', audio to the null sink {self.s["null_sink"]["name"]}'))
        if not self.s['audio']:
            threading.Thread(target=self._audio_watchdog, daemon=True).start()
            self.assert_silent()

    # ------------------------------------------------------------------ audio

    def start_null_sink(self):
        """A sink on the real server that plays nowhere, one per session (parallel cases
        each get their own). Unloaded in teardown. A relaunch reuses the session's sink
        (loading another of the same name leaked one per launch: the teardown unloaded
        only the last), and the first launch sweeps the sinks of sessions that are gone."""
        name = f'a2test-{self.s["id"]}'
        sweep_stale_sinks()
        have = [m for m, n in _null_sink_modules() if n == name]
        if have:
            for extra in have[1:]:      # duplicates an earlier build leaked
                subprocess.run(['pactl', 'unload-module', str(extra)], capture_output=True)
            self.s['null_sink'] = dict(name=name, module=have[0])
            self.save()
            return name
        r = subprocess.run(['pactl', 'load-module', 'module-null-sink', f'sink_name={name}',
                            f'sink_properties=device.description={name}'],
                           capture_output=True, text=True)
        if r.returncode:
            raise GameError(f'could not create the silent sink: {r.stderr.strip()}')
        self.s['null_sink'] = dict(name=name, module=int(r.stdout.strip()))
        self.save()
        return name

    def stop_null_sink(self):
        # every module that carries this session's names, not just the recorded ids
        mine = f'a2test-{self.s["id"]}'
        ids = {str(m) for m, n in _null_sink_modules() if n == mine or n.startswith(mine + '-')}
        ns = self.s.get('null_sink')
        if ns:
            ids.add(str(ns['module']))
        for st in (self.s.get('stem_sinks') or {}).values():
            ids.add(str(st['module']))
        for m in sorted(ids):
            subprocess.run(['pactl', 'unload-module', m], capture_output=True)

    def start_stems(self):
        """`--stems`: a null sink per category, beside the session's own, and Stems.asi
        in the clone, which plays that category's sounds on a DirectSound device of their
        own on it (testbench/README.md, "Audio stems"). What stays on the session's sink is
        the effects stem. Once per session: a relaunch keeps them."""
        sinks = self.s.get('stem_sinks') or {}
        for cat in self.s['stems']:
            if cat in sinks:
                continue
            name = f'a2test-{self.s["id"]}-{cat}'
            r = subprocess.run(['pactl', 'load-module', 'module-null-sink', f'sink_name={name}',
                                f'sink_properties=device.description={name}'],
                               capture_output=True, text=True)
            if r.returncode:
                raise GameError(f'could not create the {cat} stem sink: {r.stderr.strip()}')
            sinks[cat] = dict(name=name, module=int(r.stdout.strip()))
            self.s['stem_sinks'] = sinks
            self.save()
        r = subprocess.run(['bash', str(config.REPO / 'testbench/stems/build.sh')], capture_output=True, text=True)
        if r.returncode:
            raise GameError(f'building Stems.asi failed:\n{r.stdout}{r.stderr}')
        shutil.copy2(config.REPO / 'testbench/stems/build/Stems.asi', self.exe_dir / 'Stems.asi')
        (self.exe_dir / 'Stems.ini').write_text(
            '[Stems]\r\n' + ''.join(f'{STEM_KEYS[c]}={sinks[c]["name"]}\r\n' for c in self.s['stems']))
        self.log.action('stems: ' + ', '.join(f'{c} to {sinks[c]["name"]}' for c in self.s['stems']) +
                        f'; the rest (effects) to {self.s["null_sink"]["name"]}')

    def _our_pids(self):
        """This session's processes, by host pid and by their pid inside umu's container
        (the pid a PipeWire client reports is the one it sees)."""
        pids = set(self.game_pids())
        pids.update(_group_pids(self.s['pids'].get('launcher')))
        for pid in list(pids):
            try:
                for line in Path(f'/proc/{pid}/status').read_text().splitlines():
                    if line.startswith('NSpid:'):
                        pids.update(int(x) for x in line.split()[1:])
            except OSError:
                pass
        return pids

    def audio_streams(self):
        """This session's playback streams: [(index, sink name, label)]."""
        pids = self._our_pids()
        sinks = _pactl_json('sinks')
        names = {it.get('index'): it.get('name') for it in sinks}
        out = []
        for it in _pactl_json('sink-inputs'):
            props = it.get('properties', {})
            try:
                pid = int(props.get('application.process.id', -1))
            except ValueError:
                pid = -1
            sink = names.get(it.get('sink'), '')
            ns = self.s.get('null_sink') or {}
            if pid in pids or props.get('a2test.session') == self.s['id'] or sink == ns.get('name'):
                out.append((it.get('index'), sink, f'#{it.get("index")} {props.get("application.name", "")} '
                                                    f'(pid {pid}) on {sink}'))
        return out

    def _silence(self):
        """Move any stream of ours that is not on our null sink onto it, and mute it.
        Returns the ones that had to be moved: each is a leak."""
        ns = (self.s.get('null_sink') or {}).get('name')
        leaks = []
        corked = {it.get('index') for it in _pactl_json('sink-inputs') if it.get('corked')}
        it_corked = corked.__contains__
        for idx, sink, label in self.audio_streams():
            if not sink:
                continue      # not linked to any sink yet, so inaudible; its 'change' event comes back here
            if it_corked(idx) and sink != ns and not sink.startswith('a2test-'):
                # Corked: it plays nothing. winepulse opens a corked "format test stream"
                # on EVERY sink at start-up (the user's outputs included) to probe its
                # format and closes it within milliseconds; catching one was stopping the
                # game as a leak (2026-10-29: 3 of 6 launches on a busy bench). An uncork
                # is a 'change' event, which comes back here.
                continue
            if sink != ns and not sink.startswith('a2test-'):   # any session's null sink is silent
                subprocess.run(['pactl', 'set-sink-input-mute', str(idx), '1'], capture_output=True)
                if ns:
                    subprocess.run(['pactl', 'move-sink-input', str(idx), ns], capture_output=True)
                leaks.append(label)
            elif not self.s.get('audio_routed'):
                self.s['audio_routed'] = label
                self.log.action(f"the game's audio goes to the silent sink: {label}")
        return leaks

    def _audio_watchdog(self):
        """For the whole case. `pactl subscribe` reports each new stream as it is created,
        so a stray one is moved and muted within milliseconds; the game is then stopped
        and the next step fails on it.

        `pactl subscribe` dies with the thread that started it (PR_SET_PDEATHSIG): a
        session stopped by terminating its driver never reaches the `finally`, and each
        orphaned subscriber kept a connection until pipewire-pulse refused every client
        ("too many client application connections") and no session could start."""
        sub = subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.PIPE, text=True,
                               stderr=subprocess.DEVNULL, preexec_fn=_die_with_parent)
        self._audio_sub = sub            # teardown kills it: readline() may wait on the next event
        try:
            leaks = self._silence()
            while not leaks and self.running():
                line = sub.stdout.readline()
                if not line:
                    break
                if 'sink-input' in line and ("'new'" in line or "'change'" in line):
                    leaks = self._silence()
            if leaks:
                self.log.action(f'the game played to a real output ({", ".join(leaks)}): moved to the '
                                'silent sink, muted, and stopped the game', status='fail')
                self.stop_game()
        finally:
            sub.kill()

    def assert_silent(self, seconds=6):
        """The first seconds, synchronously, so a leak fails the launch itself."""
        end = time.time() + seconds
        while time.time() < end:
            leaks = self._silence()
            if leaks:
                self.stop_game()
                raise GameError(f'the game played to a real output ({", ".join(leaks)}); moved, muted '
                                'and stopped it')
            time.sleep(0.1)

    def game_pids(self):
        """The game process of THIS session: argv[0] is the Windows path of its
        Armada2.exe (`X:\\...\\Armada2.exe`), and its environment names this session's
        prefix.

        Matching "Armada2.exe anywhere in the command line" is wrong in a way that looks
        like a crash: umu_run.py, the proton script and umu.exe all carry it as an
        argument and are gone within seconds, while the real game process appears ~4 s
        after launch.  Latching onto one of those made the game "stop running" 2-8 s in,
        every time, while it went on running unwatched (and outlived its teardown).
        Wine names the process `Armada2.exe` under umu but `Main` elsewhere
        (platform/stop-game.sh), so the name is not used either."""
        out = []
        exe = config.EXE_NAME.encode()
        pfx = str(self.prefix_dir).encode()
        for d in glob.glob('/proc/[0-9]*'):
            try:
                argv0 = Path(d, 'cmdline').read_bytes().split(b'\0', 1)[0]
                if not (argv0.endswith(b'\\' + exe) or argv0.endswith(b'/' + exe)):
                    continue
                if pfx in Path(d, 'environ').read_bytes():
                    out.append(int(d.rsplit('/', 1)[1]))
            except OSError:
                continue
        return [p for p in out if pid_alive(p)]

    def game_pid(self):
        p = self.game_pids()
        return p[0] if p else None

    def running(self):
        return self.game_pid() is not None

    def crashed(self):
        """exception.txt is where the game's crash handler writes; it ships non-empty,
        so a crash is a change of mtime."""
        exc = self.exe_dir / config.LOG_CRASH
        if not exc.exists():
            return False
        return exc.stat().st_mtime != self.s.get('exception_mtime')

    def isolation_check(self):
        """Prove the game reads its own copy: no open file or mapping of the real install."""
        real = str(config.GAME)
        pid = self.game_pid()
        if not pid:
            return None
        hits = set()
        try:
            for line in Path(f'/proc/{pid}/maps').read_text().splitlines():
                if real in line:
                    hits.add(line.split(None, 5)[-1])
            for fd in Path(f'/proc/{pid}/fd').iterdir():
                try:
                    t = os.readlink(fd)
                    if t.startswith(real):
                        hits.add(t)
                except OSError:
                    pass
        except OSError:
            return None
        return sorted(hits)

    def quit_game(self, timeout=20):
        """Ask nicely (WM_DELETE_WINDOW -> WM_CLOSE), then stop the prefix.  Returns
        True if the game closed on its own."""
        if not self.running():
            return True
        self.swaymsg('[class="steam_proton"]', 'kill')
        for _ in range(timeout * 4):
            if not self.running():
                return True
            time.sleep(0.25)
        self.stop_game()
        return False

    def stop_game(self):
        env = dict(os.environ, WINEPREFIX=str(self.prefix_dir / 'pfx'))
        ws = config.PROTON / 'files/bin/wineserver'
        if ws.exists():
            subprocess.run([str(ws), '-k'], env=env, capture_output=True, timeout=30)
        kill_group(self.s['pids'].get('launcher'))
        for _ in range(40):
            if not self.game_pids():
                break
            time.sleep(0.25)
        for p in self.game_pids():
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        kill_group(self.s['pids'].get('launcher'), signal.SIGKILL)

    # ------------------------------------------------------------------ capture

    def screenshot(self, name='shot'):
        self.s['shots'] += 1
        self.save()
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '-', name).strip('-') or 'shot'
        path = self.dir / 'shots' / f'{self.s["shots"]:03d}-{safe}.png'
        r = subprocess.run(['grim', '-o', 'HEADLESS-1', str(path)], env=self.wl_env(),
                           capture_output=True, text=True)
        if r.returncode:
            raise GameError(f'grim failed: {r.stderr.strip()}')
        return path

    def video(self, seconds, name='video', fps=30):
        """`drive video SECONDS [NAME]`: the session's output for SECONDS at `fps`,
        lossless (libx264rgb, crf 0), into shots/video-NAME-HHMMSS.mkv, for what a
        screenshot every 0.4 s cannot resolve (a tooltip's first frame, a camera cut).
        It does not number itself among the shots, so it can run beside other drive
        commands (in the background) without a race on the shot counter."""
        if not shutil.which('wf-recorder'):
            raise GameError('wf-recorder is not installed (pacman -S wf-recorder)')
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '-', name).strip('-') or 'video'
        path = self.dir / 'shots' / f'video-{safe}-{time.strftime("%H%M%S")}.mkv'
        with open(self.dir / 'logs' / 'wf-recorder.log', 'a') as rlog:
            p = subprocess.Popen(['wf-recorder', '-o', 'HEADLESS-1', '-y', '-r', str(fps),
                                  '-c', 'libx264rgb', '-p', 'crf=0', '-p', 'preset=ultrafast',
                                  '-f', str(path)],
                                 env=self.wl_env(), stdout=rlog, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                time.sleep(seconds)
            finally:
                p.send_signal(signal.SIGINT)
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
        if not path.exists():
            raise GameError('wf-recorder wrote nothing; see logs/wf-recorder.log')
        return path

    def last_shot(self):
        shots = sorted((self.dir / 'shots').glob('*.png'))
        return shots[-1] if shots else None

    def game_log(self, name):
        """A log the instrumented code writes (the prefix's LocalAppData logs folder, or
        beside Armada2.exe), or one of ours."""
        for p in (self.log_path(name), self.dir / 'logs' / name):
            if p and p.exists():
                return p.read_text(errors='replace')
        return None

    def scene(self, commands):
        """Hand commands (a list, or one string with ';' between them) to Scene.asi
        through Scene.cmd in the clone, and return what it logged in answer. The plugin
        reads the file on its next tick (or frame, while paused), deletes it and ends
        its answer with '< done'; a failed command's answer has a '  !' line."""
        if isinstance(commands, str):
            commands = [commands]
        lines = [c.strip() for a in commands for c in a.split(';') if c.strip()]
        if not lines:
            raise GameError('scene: no command')
        cmd, slog = self.exe_dir / 'Scene.cmd', self.exe_dir / 'Scene.log'
        if not (self.exe_dir / 'Scene.asi').exists():
            raise GameError('scene: Scene.asi is not installed in this game '
                            '(--install testbench/scene, or Setup: testbench/scene/bench-setup.sh)')
        end = time.time() + 10
        while cmd.exists():                      # a previous command not yet taken
            if time.time() > end:
                raise GameError('scene: Scene.cmd is not being read -- is the scene built?')
            time.sleep(0.1)
        start = slog.stat().st_size if slog.exists() else 0
        tmp = cmd.with_suffix('.tmp')
        tmp.write_text('\r\n'.join(lines) + '\r\n')
        tmp.rename(cmd)                          # the plugin never sees half a file
        end = time.time() + 15
        while True:
            out = slog.read_bytes()[start:].decode(errors='replace') if slog.exists() else ''
            if '< done' in out or time.time() > end:
                break
            time.sleep(0.1)
        self.log.action(f'scene: {"; ".join(lines)}')
        if '< done' not in out:
            raise GameError('scene: Scene.asi did not answer within 15 s')
        return out.replace('\r', '').rstrip()

    def objects(self):
        """The game's objects now: Scene.asi's `objects` writes Scene.objects.jsonl beside
        Scene.log (testbench/scene/README.md), read here as (header, [object dicts])
        (bench/objects.py has the fields and the filters). Read-only on the game."""
        from . import objects
        out = self.scene('objects')
        if '\n  !' in '\n' + out:
            raise GameError('scene: objects refused: ' + out)
        f = self.exe_dir / objects.FILE
        if not f.exists():
            raise GameError(f'scene: objects answered but wrote no {objects.FILE}: {out}')
        return objects.parse(f.read_text(errors='replace'))

    def collect_logs(self):
        dst = self.dir / 'logs'
        g = self.exe_dir
        for name in ('Menus.log', 'HUD.log', 'BinkProxy.log', 'Scene.log', 'Scene.marks', 'Scene.objects.jsonl',
                     'RetireCheck.log',
                     'RefitPlayer.ini', 'Scene.ini', config.SETTINGS_FILE,
                     'Stems.log', 'Stems.ini',
                     'Menus.ini', 'HUD.ini', 'QOL.log', 'QOL.ini', 'QOLRules.log', 'QOLRules.ini', 'GridLayout.log',
                     'GridLayout.ini', 'dxvk.conf', 'Online.log',
                     'Online.ini', 'OnlineServer.log', 'Render3D.log', 'Render3D.ini', 'UI.log', 'UI.ini',
                     'Display8.log', 'Display8.ini', 'Display8.inventory.tsv'):
            src = self.log_path(name)
            if src:
                shutil.copy2(src, dst / Path(name).name)
        if self.crashed():
            shutil.copy2(g / config.LOG_CRASH, dst / Path(config.LOG_CRASH).name)
        # frame dumps not yet moved by `drive dump` (a trigger written by hand)
        if (g / 'Dumps').is_dir() and any((g / 'Dumps').iterdir()):
            shutil.copytree(g / 'Dumps', dst / 'Dumps', dirs_exist_ok=True)
        started = self.s.get('game_started') or 0
        for ld in config.LOG_DIRS:
            if (g / ld).is_dir():
                for f in (g / ld).iterdir():
                    if f.is_file() and f.stat().st_mtime >= started:
                        (dst / 'game-Logs').mkdir(exist_ok=True)
                        shutil.copy2(f, dst / 'game-Logs' / f.name)

    def teardown(self):
        try:
            # unconditionally: whatever the liveness check believes, nothing of this
            # prefix may outlive the session (it would keep rewriting a deleted clone)
            if self.s['pids'].get('launcher') or self.running():
                self.stop_game()
        finally:
            sub = getattr(self, '_audio_sub', None)
            if sub:
                sub.kill()
            self.stop_null_sink()
            try:
                self.collect_logs()
            except Exception as e:  # never let log collection keep a display alive
                self.log.note(f'collecting logs failed: {e}', status='warn')
            for k in ('record', 'bar', 'vnc', 'input', 'sway'):
                pid = self.s['pids'].get(k)
                if pid_alive(pid):
                    kill_group(pid, signal.SIGINT if k == 'record' else signal.SIGTERM)
                    for _ in range(40):
                        if not pid_alive(pid):
                            break
                        time.sleep(0.1)
                    kill_group(pid, signal.SIGKILL)
            self.s['ended'] = now()
            self.save()
            if self.slot:
                self.slot.release()
            if self.s.get('slot') is not None:
                slots.mark_freed(self.s['slot'], self.s['id'])
            shutil.copy2(self.statefile, self.dir / 'logs' / 'session-state.json')
            if not self.s['keep']:
                for _ in range(5):
                    shutil.rmtree(self.work, ignore_errors=True)
                    if not self.work.exists():
                        break
                    time.sleep(1)


# ---------------------------------------------------------------------- helpers

CLOCKS = ('wall', 'bench')


def set_ini_value(path, section, key, value):
    """Sets `key=value` in `[section]` of a Windows ini, keeping everything else: the
    key replaced where it is, else added at the end of the section, which is added at
    the end of the file when there is none. CRLF, as the game's files are."""
    lines = Path(path).read_text(errors='replace').splitlines()
    out, sec, done, found = [], None, False, False
    for ln in lines:
        t = ln.strip()
        if t.startswith('[') and t.endswith(']'):
            if sec == section.lower() and not done:
                out.append(f'{key}={value}')
                done = True
            sec = t[1:-1].strip().lower()
            found = found or sec == section.lower()
        elif sec == section.lower() and not done and t.split('=', 1)[0].strip().lower() == key.lower() \
                and not t.startswith(';'):
            out.append(f'{key}={value}')
            done = True
            continue
        out.append(ln)
    if not done:
        if not found:
            out += ['', f'[{section}]']
        out.append(f'{key}={value}')
    Path(path).write_text('\r\n'.join(out) + '\r\n')


def set_prf_resolution(prf, w, h):
    """ARMADA.PRF line 5 holds `... <w> <h> <bpp> ...` and the file carries an embedded
    NUL, so this works on bytes (platform/README.md, "Setting the resolution").  Fields 7
    and 8 of that line, the same walk hud/ui-widescreen.py's reader does."""
    data = Path(prf).read_bytes()
    lines = data.split(b'\r\n')
    f = lines[4].split(b' ')
    if len(f) < 9 or not (f[6].isdigit() and f[7].isdigit()):
        raise GameError(f'unexpected ARMADA.PRF line 5: {lines[4]!r}')
    f[6], f[7] = str(w).encode(), str(h).encode()
    lines[4] = b' '.join(f)
    Path(prf).write_bytes(b'\r\n'.join(lines))


def set_prf_interface_mode(prf, mode):
    """ARMADA.PRF line 6 is `1 0 1 <interface mode> <seconds>`: Game Settings' Interface
    Mode, which Ctrl+I steps through 0..3 (ui/HUD.md, "When it shows").  The clone
    inherits the player's, so the scenarios that press Ctrl+I three times to reach mode 0
    (the unit view) started anywhere and ended in a mode that hides the whole HUD."""
    data = Path(prf).read_bytes()
    lines = data.split(b'\r\n')
    f = lines[5].split(b' ') if len(lines) > 5 else []
    if len(f) < 5 or not f[3].isdigit():
        raise GameError(f'unexpected ARMADA.PRF line 6: {lines[5:6]!r}')
    f[3] = str(mode).encode()
    lines[5] = b' '.join(f)
    Path(prf).write_bytes(b'\r\n'.join(lines))


# The player's four volumes, in the order of ARMADA.PRF's third line (the engine's
# eAudioVolume 1..4; testbench/README.md, "Audio stems"). 0 is silent, 20 full.
CATEGORIES = ('music', 'voice', 'effects', 'interface')
VOLUME_MAX = 20
# the categories Stems.asi can move to a device of their own (the effects are 3D and stay)
STEMS = ('music', 'voice', 'interface')
STEM_KEYS = {'music': 'Music', 'voice': 'Voice', 'interface': 'Interface'}


def parse_categories(text, allowed=CATEGORIES, what='category'):
    """'music, voice' -> ['music', 'voice']; an unknown name is an error."""
    out = [w for w in re.split(r'[\s,+]+', (text or '').strip().lower()) if w]
    for w in out:
        if w not in allowed:
            raise GameError(f'{what} {w!r} is not one of {", ".join(allowed)}')
    return sorted(set(out))


def set_prf_volumes(prf, vols):
    """ARMADA.PRF line 3 opens with the music, voice, effects and interface volumes
    (0..20), the order AudioSettings writes them; set the ones in `vols` by name."""
    data = Path(prf).read_bytes()
    lines = data.split(b'\r\n')
    f = lines[2].split(b' ')
    if len(f) < 4 or not all(x.isdigit() for x in f[:4]):
        raise GameError(f'unexpected ARMADA.PRF line 3: {lines[2]!r}')
    for c, v in vols.items():
        f[CATEGORIES.index(c)] = str(int(v)).encode()
    lines[2] = b' '.join(f)
    Path(prf).write_bytes(b'\r\n'.join(lines))


def prf_volumes(prf):
    """{category: volume} from ARMADA.PRF line 3."""
    f = Path(prf).read_bytes().split(b'\r\n')[2].split(b' ')
    return {c: int(f[i]) for i, c in enumerate(CATEGORIES)}


_SINK_SID = re.compile(r'^a2test-(\d{8}-\d{6}-\d+(?:-\d+)?)(?:-[a-z]+)?$')


def _null_sink_modules():
    """[(module id, sink name)] of the bench's null sinks (`a2test-<session>[-<stem>]`)."""
    r = subprocess.run(['pactl', 'list', 'short', 'modules'], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        f = line.split('\t')
        if len(f) >= 3 and f[1] == 'module-null-sink':
            m = re.search(r'sink_name=(\S+)', f[2])
            if m and m.group(1).startswith('a2test-'):
                out.append((int(f[0]), m.group(1)))
    return out


def sweep_stale_sinks():
    """Unload the null sinks of sessions that no longer exist: their work directory is
    gone, or its sway (up for the whole session) is dead. A live session's sink is never
    touched: unloading a sink moves its streams to the default output. Returns the names
    unloaded."""
    gone = []
    for mod, name in _null_sink_modules():
        m = _SINK_SID.match(name)
        if not m:
            continue
        sf = config.CACHE / 'sessions' / m.group(1) / 'session.json'
        stale = not sf.exists()
        if not stale:
            try:
                sway = (json.loads(sf.read_text()).get('pids') or {}).get('sway')
            except (OSError, ValueError):
                continue
            stale = bool(sway) and not pid_alive(sway)
        if stale:
            subprocess.run(['pactl', 'unload-module', str(mod)], capture_output=True)
            gone.append(name)
    return gone


def _pactl_json(what):
    r = subprocess.run(['pactl', '--format=json', 'list', what], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or '[]')
    except json.JSONDecodeError:
        return []


def route_wine_audio(user_reg, sink):
    """Make `sink` Wine's default output in this prefix. mmdevapi names an endpoint
    `{0.0.0.00000000}.{GUID}` and keeps each device's GUID under
    Software\\Wine\\Drivers\\<drv>\\devices\\0,<sink>; pre-registering one of ours lets
    DefaultOutput name it before Wine has ever seen the sink."""
    u = uuid.uuid4()
    endpoint = '{0.0.0.00000000}.{' + str(u).upper() + '}'
    guid = 'hex:' + ','.join(f'{b:02x}' for b in u.bytes_le)
    for drv in ('winepipewire.drv', 'winepulse.drv'):
        base = r'Software\\Wine\\Drivers\\' + drv
        set_reg_value(user_reg, base + r'\\devices\\0,' + sink, 'guid', guid, raw=True)
        for name in ('DefaultOutput', 'DefaultVoiceOutput'):
            set_reg_value(user_reg, base, name, endpoint)


def set_reg_value(reg, key, name, value, raw=False):
    """Set a value in a Wine .reg file (wineserver not running): `key` as the file
    spells it, with doubled backslashes. A string unless `raw` (e.g. 'hex:01,02')."""
    reg = Path(reg)
    text = reg.read_text(encoding='utf-8', errors='surrogateescape')
    line = f'"{name}"=' + (value if raw else f'"{value}"')
    m = re.search(r'^\[' + re.escape(key) + r'\][^\n]*\n', text, re.M | re.I)
    if not m:
        text = text.rstrip('\n') + f'\n\n[{key}]\n{line}\n'
    else:
        end = text.find('\n[', m.end())
        end = len(text) if end < 0 else end + 1
        body = text[m.end():end]
        rx = re.compile(r'^"' + re.escape(name) + r'"=.*$', re.M | re.I)
        body = rx.sub(lambda _: line, body, 1) if rx.search(body) else line + '\n' + body
        text = text[:m.end()] + body + text[end:]
    reg.write_text(text, encoding='utf-8', errors='surrogateescape')


_SID_SEQ, _SID_LOCK = itertools.count(), threading.Lock()
_VNC_CLAIMED, _VNC_LOCK = set(), threading.Lock()


def build_input():
    src = [config.INPUT_SRC / n for n in ('a2input.c', 'build.sh', 'wlr-virtual-pointer-unstable-v1.xml',
                                          'virtual-keyboard-unstable-v1.xml')]
    if config.INPUT_BIN.exists() and all(s.stat().st_mtime <= config.INPUT_BIN.stat().st_mtime for s in src):
        return
    r = subprocess.run(['bash', str(config.INPUT_SRC / 'build.sh')], capture_output=True, text=True)
    if r.returncode:
        raise GameError(f'building a2input failed:\n{r.stdout}{r.stderr}')


def _render_node():
    nodes = sorted(glob.glob('/dev/dri/renderD*'))
    return os.environ.get('A2TEST_RENDER_NODE', nodes[0] if nodes else '')


def _port_busy(port):
    import socket
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', port)) == 0


def _comm(pid):
    try:
        return Path(f'/proc/{pid}/comm').read_text().strip()
    except OSError:
        return ''
