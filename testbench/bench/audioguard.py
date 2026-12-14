"""A session's audio guard, for as long as its game runs (testbench/README.md, "Private
audio"). `Session.launch` starts it as a process of its own, because the command that
launches the game (`a2test drive launch`) returns within seconds while the game runs on.

    python3 -m bench.audioguard <session statefile>      (cwd: testbench/)

It does two things until the game's launcher group and game process are gone:

- **Fail closed if the private server goes.** If the session's private pipewire or
  wireplumber stops while the game runs, the game is stopped. Nothing then falls back
  to the user's server (the game's environment names only the private sockets), but a
  game whose audio server vanished is not a run to keep, and no later step may assume
  it is silent for a reason that no longer holds.
- **The second layer on the user's own server.** `pactl subscribe` there; any stream
  or client of the game's (by pid, container pid or `a2test.session` marker) is a leak:
  muted and killed, and the game is stopped (`Session._silence`).

Teardown stops it before it stops the game and the private server.
"""
import os
import select
import subprocess
import sys
import time

from .privaudio import PrivateAudio
from .session import Session, _die_with_parent, pid_alive

POLL = 0.5          # seconds between looks at the private server when nothing happens


def guard(s):
    launcher = s.s['pids'].get('launcher')
    pa = PrivateAudio.load(s.s['private_audio'])
    sub = None
    try:
        while pid_alive(launcher) or s.running():
            if not pa.running():
                s.log.action('the private audio server stopped while the game ran: stopped the game',
                             status='fail')
                s.stop_game()
                return 1
            if sub is None or sub.poll() is not None:
                # (re)subscribe first, then look, so nothing between the two is missed
                sub = subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.PIPE, bufsize=0,
                                       stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                       preexec_fn=_die_with_parent)
                events = b'new'
            else:
                ready, _, _ = select.select([sub.stdout], [], [], POLL)
                events = os.read(sub.stdout.fileno(), 65536) if ready else b''
                if ready and not events:
                    sub.wait()           # the user's server went away: subscribe again
                    time.sleep(POLL)
                    continue
            if b'sink-input' in events or b'client' in events or events == b'new':
                leaks = s._silence()
                if leaks:
                    s.log.action(f'the game reached the user\'s audio server ({", ".join(leaks)}): muted, '
                                 'killed, and stopped the game', status='fail')
                    s.stop_game()
                    return 1
        return 0
    finally:
        if sub is not None:
            sub.kill()


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[3], file=sys.stderr)
        return 2
    return guard(Session.load(argv[1]))


if __name__ == '__main__':
    sys.exit(main(sys.argv))
