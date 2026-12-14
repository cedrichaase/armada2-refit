"""The game exactly as GOG ships it: `a2test session start --mod stock --original`.

`--mod stock` is what `a2mod stock` makes of the install, and that deliberately keeps
the player's ASI loader and widescreen patch (README, "The stock cache"). A question
about what the unmodified original does (a timing an ASI's hooks could change, a
layout at an aspect the widescreen patch touches) needs a clone with nothing of anyone's
in it. GOG installs carry their own manifest, `goggame-<id>.hashdb`: a zip holding one
record per shipped file (a 1024-byte path, NUL padded, then the file's md5 in 32 hex
digits; a 12-byte header whose third word is the record count). Against it, the clone

- loses every file the manifest does not list (the loader, `*.asi`, our inis, `.a2mod/`),
  except GOG's own `goggame-*` files and what the game itself writes as it runs
  (`save/`, `Logs/`), and
- must match the manifest in every listed file, except the settings files the bench or a
  player sets (`ARMADA.PRF`, the GOG wrapper's `dxcfg.ini`): a listed file that differs
  is an error, never repaired, since the shipped bytes are not on disk to restore.

Nothing is read from the user's install: only the clone is listed, hashed and pruned.
"""
import hashlib
import zipfile
from pathlib import Path

RECORD = 1024 + 32
# Settings a player sets in the shipped files: the bench writes the display mode,
# interface mode and volumes into ARMADA.PRF, and `--dxcfg` the wrapper's keys.
SETTINGS = {'armada.prf', 'dxcfg.ini'}
# What the game writes as it runs, and GOG's own manifest files.
RUNTIME_DIRS = ('save/', 'logs/')


class NotOriginal(Exception):
    pass


def manifest(game_dir):
    """{lower-case relative path with /: md5} from the clone's goggame-*.hashdb."""
    dbs = sorted(Path(game_dir).glob('goggame-*.hashdb'))
    if not dbs:
        raise NotOriginal(f'no goggame-*.hashdb in {game_dir}: not a GOG install, so there is '
                          'no manifest to hold the clone to')
    with zipfile.ZipFile(dbs[0]) as z:
        raw = z.read(z.namelist()[0])
    n = int.from_bytes(raw[8:12], 'little')
    if len(raw) != 12 + n * RECORD:
        raise NotOriginal(f'{dbs[0].name}: {len(raw)} bytes do not hold {n} records of {RECORD}')
    out = {}
    for i in range(n):
        rec = raw[12 + i * RECORD: 12 + (i + 1) * RECORD]
        path = rec[:1024].split(b'\0')[0].decode('latin-1').replace('\\', '/').lower()
        out[path] = rec[1024:].decode('ascii').lower()
    return out


def _rel(p, root):
    return p.relative_to(root).as_posix().lower()


def _exempt(rel):
    return rel.startswith('goggame-') or rel.startswith(RUNTIME_DIRS)


def make_original(game_dir, hash_files=True):
    """Prunes the clone to GOG's manifest and checks it. Returns a dict: `files` (listed
    files present), `removed` (relative paths taken out), `settings` (settings files that
    differ from the shipped ones). Raises NotOriginal on a listed file that differs or is
    missing."""
    root = Path(game_dir)
    man = manifest(root)
    removed, settings, differ, seen = [], [], [], set()
    for p in sorted(root.rglob('*'), key=lambda q: len(q.parts), reverse=True):
        rel = _rel(p, root)
        if p.is_dir() and not p.is_symlink():
            # only a folder emptied here: GOG ships empty folders the manifest cannot list
            if any(r.startswith(rel + '/') for r in removed) and not any(p.iterdir()):
                p.rmdir()
                removed.append(rel + '/')
            continue
        if rel in man:
            seen.add(rel)
            if not hash_files and rel not in SETTINGS:
                continue
            h = hashlib.md5()
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            if h.hexdigest() != man[rel]:
                (settings if rel in SETTINGS else differ).append(rel)
        elif not _exempt(rel):
            p.unlink()
            removed.append(rel)
    missing = sorted(set(man) - seen)
    if differ or missing:
        raise NotOriginal('the clone is not GOG\'s original: ' +
                          '; '.join(f'{what}: {", ".join(l[:8])}{" ..." if len(l) > 8 else ""}'
                                    for what, l in (('differs', differ), ('missing', missing)) if l))
    return dict(files=len(seen), removed=sorted(removed), settings=sorted(settings))


def foreign_modules(exe_dir, game_dir):
    """The `*.dll` and `*.asi` beside the executable that the manifest does not list: a
    cheap check before each launch that nothing was put in since `make_original`."""
    root = Path(game_dir)
    man = manifest(root)
    return sorted(_rel(p, root) for p in Path(exe_dir).iterdir()
                  if p.suffix.lower() in ('.dll', '.asi') and _rel(p, root) not in man)
