"""Self-test of bench/original.py against a fake GOG install (no game needed):

    python3 testbench/bench/original_selftest.py
"""
import hashlib
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import original  # noqa: E402


def fake(root, files):
    """A game dir with `files` {rel: bytes} and a hashdb listing them."""
    recs = b''
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        recs += rel.replace('/', '\\').encode().ljust(1024, b'\0') + hashlib.md5(data).hexdigest().encode()
    raw = (12).to_bytes(4, 'little') + (1).to_bytes(4, 'little') + len(files).to_bytes(4, 'little') + recs
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('goggame-1.hashdb', raw)
    (root / 'goggame-1.hashdb').write_bytes(buf.getvalue())


def main():
    shipped = {'Armada2.exe': b'exe', 'd3d8.dll': b'wrapper', 'ARMADA.PRF': b'prf',
               'dxcfg.ini': b'[dxcfg]\r\n', 'odf/a.odf': b'odf'}
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        fake(root, shipped)
        for rel, data in (('winmm.dll', b'loader'), ('scripts/x.asi', b'asi'), ('UI.ini', b''),
                          ('.a2mod/state.json', b'{}'), ('save/s1.sav', b'kept'), ('Logs/a.txt', b'kept')):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(data)
        (root / 'ARMADA.PRF').write_bytes(b'prf changed')
        assert original.foreign_modules(root, root) == ['winmm.dll']
        r = original.make_original(root)
        assert r['files'] == 5, r
        assert r['removed'] == sorted(['winmm.dll', 'scripts/x.asi', 'scripts/', 'ui.ini',
                                       '.a2mod/state.json', '.a2mod/']), r['removed']
        assert r['settings'] == ['armada.prf'], r
        assert (root / 'save/s1.sav').exists() and (root / 'Logs/a.txt').exists()
        assert original.foreign_modules(root, root) == []
        # a shipped file that differs fails, and so does one that is missing
        (root / 'd3d8.dll').write_bytes(b'ours')
        try:
            original.make_original(root)
        except original.NotOriginal as e:
            assert 'differs: d3d8.dll' in str(e), e
        else:
            raise AssertionError('a changed d3d8.dll passed')
        (root / 'd3d8.dll').write_bytes(b'wrapper')
        (root / 'odf/a.odf').unlink()
        try:
            original.make_original(root)
        except original.NotOriginal as e:
            assert 'missing: odf/a.odf' in str(e), e
        else:
            raise AssertionError('a missing file passed')
    print('original_selftest: ok')


if __name__ == '__main__':
    main()
