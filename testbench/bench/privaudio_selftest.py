#!/usr/bin/env python3
"""Proves the private audio server (testbench/README.md, "Private audio") without the
game: a private server comes up with null sinks only and no device; a test tone played
under the session's client environment, by a native PulseAudio client (paplay), a
native PipeWire client (pw-play) and, through umu and Proton exactly as the game is
launched, a Windows program (testbench/audio/tone.exe), lands on the private null sink;
and on the user's own audio server, watched with `pw-dump -m` for the whole run, no
client or stream of any of them appears. A control client (`pactl info`, which plays
nothing) is sent to the user's server on purpose first, so the watcher is shown to see
what it is looking for. alsa-lib under the same environment knows no hardware PCM.
Fail closed: verify() refuses a server that is down, lacks its session manager, and a
session whose server cannot start does not launch. Exit 0 when all of it holds.

    python3 testbench/bench/privaudio_selftest.py            # with the Wine tone
    python3 testbench/bench/privaudio_selftest.py --no-wine  # native clients only

The Wine part needs Heroic's Proton and umu (config.PROTON, config.UMU) and sway; it
makes its own prefix once, in $A2TEST_CACHE/audio-selftest/ (about a minute), and runs
on a headless sway of its own. Nothing is played on, or opened on, the user's session.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
import wave
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from bench import privaudio  # noqa: E402
from bench.privaudio import AudioError, PrivateAudio  # noqa: E402

failed = []


def check(ok, what):
    print(('ok    ' if ok else 'FAIL  ') + what, flush=True)
    if not ok:
        failed.append(what)


def tone_wav(path, seconds=1.5, silent=False):
    """A quiet 440 Hz triangle (or silence) as 16-bit stereo 48 kHz."""
    rate, n = 48000, int(48000 * seconds)
    period = rate // 440
    frames = bytearray()
    for i in range(n):
        p = i % period
        v = 0 if silent else int((abs(2 * p / period - 1) * 2 - 1) * 3000)
        frames += v.to_bytes(2, 'little', signed=True) * 2
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


class RealWatch:
    """`pw-dump -m` on the USER's server for the whole run: every object that appears
    or changes there, with its properties."""

    def __init__(self, path):
        self.path = path
        self.f = open(path, 'w')
        self.p = subprocess.Popen(['pw-dump', '-m', '-N'], stdout=self.f, stderr=subprocess.DEVNULL,
                                  stdin=subprocess.DEVNULL)
        time.sleep(1.0)          # the initial dump

    def stop(self):
        time.sleep(1.0)          # the last events
        self.p.terminate()
        self.p.wait(5)
        self.f.close()

    def objects(self):
        text = Path(self.path).read_text()
        dec, i, out = json.JSONDecoder(), 0, []
        while True:
            while i < len(text) and text[i] in ' \r\n\t':
                i += 1
            if i >= len(text):
                break
            try:
                v, i = dec.raw_decode(text, i)
            except json.JSONDecodeError:
                break
            out.extend(v if isinstance(v, list) else [v])
        return out

    def hits(self, marker=None, pids=(), binaries=()):
        """Objects on the user's server carrying `marker`, one of `pids` or one of
        `binaries`: (type, id, label)."""
        out = []
        for o in self.objects():
            p = privaudio._props(o)
            if not p:
                continue
            pid = str(p.get('application.process.id', p.get('pipewire.sec.pid', '')))
            if ((marker and marker in json.dumps(p)) or (pid and pid in {str(x) for x in pids})
                    or p.get('application.process.binary') in binaries):
                out.append((o.get('type', '').rsplit(':', 1)[-1], o.get('id'),
                            p.get('application.name') or p.get('node.name') or ''))
        return out


def linked_to(pa, sink, client, seconds=6.0):
    """Does a stream of `client` reach `sink` on the private server within `seconds`?"""
    end = time.time() + seconds
    while time.time() < end:
        r = pa.run(['pw-link', '-l'], timeout=5)
        cur = None
        for line in r.stdout.splitlines():
            if not line.startswith(' '):
                cur = line.strip()
            elif cur and cur.startswith(client + ':') and f'|-> {sink}:' in line:
                return True
        time.sleep(0.1)
    return False


def play_native(pa, argv, client, marker, wav):
    env = pa.env_for(os.environ)
    env['PULSE_PROP'] = f'a2test.session={marker}'
    env['PIPEWIRE_PROPS'] = f'{{ a2test.session = "{marker}" }}'
    p = subprocess.Popen(argv + [str(wav)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                         stdin=subprocess.DEVNULL, text=True)
    linked = linked_to(pa, pa.sink, client)
    try:
        rc = p.wait(15)
    except subprocess.TimeoutExpired:
        p.kill()
        rc = 'timeout'
    return p.pid, linked, rc


def headless_display(work):
    """A sway of our own, headless, for Wine's display: never the user's."""
    rt = work / 'swayrt'
    rt.mkdir(mode=0o700, exist_ok=True)
    envfile = work / 'sway.env'
    conf = work / 'sway.conf'
    conf.write_text('output HEADLESS-1 mode --custom 640x480@60Hz\nxwayland force\n'
                    f"exec sh -c 'env > {envfile}.tmp && mv {envfile}.tmp {envfile}'\n")
    nodes = sorted(Path('/dev/dri').glob('renderD*'))
    env = dict(HOME=str(Path.home()), PATH=os.environ['PATH'], XDG_RUNTIME_DIR=str(rt),
               WLR_BACKENDS='headless', WLR_HEADLESS_OUTPUTS='1', WLR_LIBINPUT_NO_DEVICES='1',
               WLR_RENDER_DRM_DEVICE=str(nodes[0]) if nodes else '')
    p = subprocess.Popen(['sway', '-c', str(conf)], env=env, stdout=open(work / 'sway.log', 'w'),
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        if envfile.exists():
            break
        time.sleep(0.1)
    senv = dict(l.split('=', 1) for l in envfile.read_text().splitlines() if '=' in l)
    return p, senv['DISPLAY']


def play_wine(pa, marker, work):
    """tone.exe through umu and Proton, with the environment Session.launch gives the
    game: the user's, minus the display and audio variables, plus the private server's.
    Returns (pids seen, linked, umu's exit code)."""
    from bench import config
    if not (config.UMU.exists() and config.PROTON.exists() and shutil.which('sway')):
        return None
    build = subprocess.run(['bash', str(config.BENCH / 'audio' / 'build.sh')], capture_output=True, text=True)
    if build.returncode:
        print(build.stdout + build.stderr)
        return None
    exe = config.BENCH / 'audio' / 'build' / 'tone.exe'
    pfx = config.CACHE / 'audio-selftest' / 'prefix'
    pfx.mkdir(parents=True, exist_ok=True)
    sway, display = headless_display(work)
    try:
        env = {k: v for k, v in os.environ.items()
               if k not in ('WAYLAND_DISPLAY', 'SWAYSOCK', 'WINEPREFIX', 'LD_PRELOAD')}
        env.update(DISPLAY=display, GAMEID='umu-0', STORE='none', PROTONPATH=str(config.PROTON),
                   WINEPREFIX=str(pfx), STEAM_COMPAT_DATA_PATH=str(pfx), UMU_RUNTIME_UPDATE='0',
                   WINEDEBUG='-all', WINEDLLOVERRIDES='winealsa.drv=d;wineoss.drv=d',
                   PULSE_PROP=f'a2test.session={marker}',
                   PIPEWIRE_PROPS=f'{{ a2test.session = "{marker}" }}')
        env = pa.env_for(env)
        log = open(work / 'wine.log', 'w')
        p = subprocess.Popen(['python3', str(config.UMU), str(exe)], env=env, stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True, cwd=str(work))
        pids = set()
        linked = False
        end = time.time() + 300           # the first run makes the prefix
        while time.time() < end and p.poll() is None:
            pids.update(_group(p.pid))
            if not linked:
                linked = linked_to(pa, pa.sink, 'tone.exe', seconds=0.5)
            else:
                time.sleep(0.2)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
        return pids, linked, p.returncode
    finally:
        subprocess.run([str(config.PROTON / 'files/bin/wineserver'), '-k'],
                       env=dict(os.environ, WINEPREFIX=str(pfx / 'pfx')), capture_output=True)
        os.killpg(sway.pid, signal.SIGTERM)
        sway.wait(10)


def _group(pgid):
    """Pids of a process group, with their pids inside umu's container (NSpid)."""
    out = set()
    for d in Path('/proc').glob('[0-9]*'):
        try:
            st = (d / 'stat').read_text()
            if int(st.rsplit(') ', 1)[1].split()[2]) != pgid:
                continue
            for line in (d / 'status').read_text().splitlines():
                if line.startswith('NSpid:'):
                    out.update(int(x) for x in line.split()[1:])
        except (OSError, ValueError, IndexError):
            continue
    return out


def guard_checks(base, sm):
    """audioguard.py against a fake session whose "game" is a `sleep` in a launcher group
    of its own: it stops the game when a client carrying the session's marker appears on
    the user's server (a `pactl subscribe`, which plays nothing), and when the private
    server dies. Nothing is played."""
    def session(tag):
        sid = f'selftest-guard-{tag}-{os.getpid()}'
        d = base / f'guard-{tag}'
        (d / 'logs').mkdir(parents=True, exist_ok=True)
        gpa = PrivateAudio(base / f'ga-{tag}', f'a2test-{sid}')
        gpa.start()
        game = subprocess.Popen(['sleep', '120'], start_new_session=True)
        st = dict(id=sid, dir=str(d), work=str(d / 'work'), res=[640, 480], audio=False,
                  pids=dict(launcher=game.pid), private_audio=gpa.state())
        statefile = d / 'session.json'
        statefile.write_text(json.dumps(st))
        s = sm.Session.load(statefile)
        s.start_audio_guard()
        return s, gpa, game

    def stopped(game, seconds=8.0):
        try:
            game.wait(seconds)
            return True
        except subprocess.TimeoutExpired:
            game.kill()
            game.wait()
            return False

    s, gpa, game = session('leak')
    try:
        time.sleep(1.5)
        check(game.poll() is None, 'audioguard leaves a quiet game alone')
        leak = subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(os.environ, PULSE_PROP=f'a2test.session={s.s["id"]}'))
        check(stopped(game), 'audioguard stops the game when a client of its reaches the user\'s server')
        try:
            leak.wait(5)
            check(True, 'audioguard disconnected that client from the user\'s server')
        except subprocess.TimeoutExpired:
            leak.kill()
            check(False, 'audioguard disconnected that client from the user\'s server')
    finally:
        s.stop_audio_guard()
        gpa.stop()

    s, gpa, game = session('down')
    try:
        time.sleep(1.5)
        os.kill(gpa.pids['pipewire'], signal.SIGTERM)
        check(stopped(game), 'audioguard stops the game when the private server dies')
    finally:
        s.stop_audio_guard()
        gpa.stop()


def main():
    wine = '--no-wine' not in sys.argv
    for tool in ('pipewire', 'wireplumber', 'pw-dump', 'pw-link', 'pw-play', 'paplay', 'pactl'):
        if not shutil.which(tool):
            print(f'FAIL  {tool} is not installed')
            return 1
    base = Path(tempfile.mkdtemp(prefix='a2pa-'))   # short: socket paths
    nonce = f'a2test-selftest-{uuid.uuid4().hex[:8]}'
    sink = f'a2test-selftest-{os.getpid()}'
    pa = PrivateAudio(base / 'audio', sink)
    watch = RealWatch(base / 'real-server.json')
    try:
        # -- the watcher sees what it looks for: a silent control client, on purpose
        ctl = subprocess.run(['pactl', 'info'], env=dict(os.environ, PULSE_PROP=f'a2test.session={nonce}-control'),
                             capture_output=True)
        check(ctl.returncode == 0, 'control: pactl info reached the user\'s server (plays nothing)')

        # -- fail closed before it exists
        try:
            pa.verify()
            check(False, 'verify() refuses a server that is not running')
        except AudioError as e:
            check(True, f'verify() refuses a server that is not running ({e})')

        # -- up, and nothing but null sinks
        what = pa.start()
        check(True, what)
        dump = pa.dump()
        kinds = sorted({o.get('type', '').rsplit(':', 1)[-1] for o in dump})
        check(not any(o.get('type', '').endswith(':Device') for o in dump),
              f'the private server has no device (object types: {", ".join(kinds)})')
        sinks = [privaudio._props(o).get('node.name') for o in dump
                 if privaudio._props(o).get('media.class', '').startswith('Audio/Sink')]
        check(sinks == [sink], f'its only sink is the null sink {sink} ({sinks})')
        pids = {pa.pids['pipewire'], pa.pids['wireplumber']}
        envs = []
        for pid in pids:
            envs.append(dict(x.split('=', 1) for x in Path(f'/proc/{pid}/environ').read_text().split('\0') if '=' in x))
        check(all('DBUS_SESSION_BUS_ADDRESS' not in e and e.get('XDG_RUNTIME_DIR') == str(pa.rt) for e in envs),
              'the daemons run without D-Bus, in the private runtime directory')

        # -- alsa-lib under the client environment
        if shutil.which('aplay'):
            env = pa.env_for(os.environ)
            lst = subprocess.run(['aplay', '-L'], env=env, capture_output=True, text=True)
            names = [l for l in lst.stdout.splitlines() if l and not l.startswith(' ')]
            check(not any(n.startswith(('hw:', 'plughw:', 'sysdefault', 'front:', 'dmix', 'pipewire', 'pulse'))
                          for n in names), f'alsa-lib lists no hardware PCM ({names})')
            hush = base / 'silence.wav'
            tone_wav(hush, 0.2, silent=True)    # silence, in case the check were wrong
            hw = subprocess.run(['aplay', '-q', '-D', 'hw:0,0', str(hush)], env=env, capture_output=True, text=True)
            check(hw.returncode != 0, f'alsa-lib cannot open hw:0,0 ({hw.stderr.strip().splitlines()[-1:]})')

        # -- the tone, native clients
        wav = base / 'tone.wav'
        tone_wav(wav)
        client_pids = []
        for argv, client in ((['paplay'], 'paplay'), (['pw-play'], 'pw-play')):
            pid, linked, rc = play_native(pa, argv, client, nonce, wav)
            client_pids.append(pid)
            check(linked and rc == 0, f'{client}: the tone reached the private null sink (exit {rc})')

        # -- the tone, through umu and Proton
        binaries = ('paplay', 'pw-play')
        if wine:
            r = play_wine(pa, nonce, base)
            if r is None:
                check(False, 'tone.exe: Proton, umu or sway missing, or the build failed (--no-wine skips it)')
            else:
                wpids, linked, rc = r
                client_pids.extend(wpids)
                binaries += ('tone.exe',)
                check(linked and rc == 0, f'tone.exe under umu and Proton: the tone reached the private null sink '
                                          f'(exit {rc}; see {base / "wine.log"})')

        # -- fail closed once it breaks
        os.kill(pa.pids['wireplumber'], signal.SIGTERM)
        time.sleep(0.5)
        try:
            pa.verify()
            check(False, 'verify() refuses a server whose session manager is gone')
        except AudioError as e:
            check(True, f'verify() refuses a server whose session manager is gone ({e})')
    finally:
        pa.stop()
        watch.stop()

    # -- the user's server
    control = watch.hits(marker=f'{nonce}-control')
    check(bool(control), f'the watcher on the user\'s server saw the control client ({control[:1]})')
    leaks = [h for h in watch.hits(marker=nonce, pids=client_pids, binaries=binaries)
             if h not in control]
    check(not leaks, f'the user\'s server saw no client, stream or node of the tone runs ({leaks})')
    check(not any(privaudio._alive(p) for p in pids), 'the private daemons are gone after stop()')

    # -- a session refuses to launch without its server
    sys.path.insert(0, os.path.dirname(HERE))
    from bench import session as sm
    s = sm.Session.__new__(sm.Session)
    s.s = dict(id='selftest-' + 'x' * 120, audio=False, pids={})
    s.work = base / ('w' * 120)
    s.dir = base
    s.save = lambda: None
    s.log = type('L', (), {'action': lambda *a, **k: None})()
    try:
        s.private_audio()
        check(False, 'a session whose private server cannot start refuses to launch')
    except sm.GameError as e:
        check(str(e).startswith('no launch:'), f'a session whose private server cannot start refuses to launch ({e})')

    # -- the environment handed to the game is checked, not only the server
    good = pa.env_for(dict(os.environ, PULSE_SINK='elsewhere'))
    try:
        pa.check_env(good)
        check(True, 'check_env() accepts the environment env_for() makes')
    except AudioError as e:
        check(False, f'check_env() accepts the environment env_for() makes ({e})')
    for k, v in (('PULSE_SERVER', 'unix:/run/user/0/pulse/native'), ('XDG_RUNTIME_DIR', '/run/user/0'),
                 ('PULSE_SINK', 'x'), ('ALSA_CONFIG_PATH', None)):
        bad = dict(good)
        if v is None:
            bad.pop(k)
        else:
            bad[k] = v
        try:
            pa.check_env(bad)
            check(False, f'check_env() refuses an environment with {k} changed')
        except AudioError:
            check(True, f'check_env() refuses an environment with {k} changed')

    # -- the guard, for as long as the "game" runs (a sleep stands in for it)
    guard_checks(base, sm)

    if not failed:
        shutil.rmtree(base, ignore_errors=True)
    print(f'\n{"all passed" if not failed else f"{len(failed)} FAILED (kept {base})"}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
