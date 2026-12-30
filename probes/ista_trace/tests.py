"""Exercise the actual C++ trace producer, then corrupt its output independently."""
from pathlib import Path
import json
import os
import struct
import subprocess as sp
import sys
import tempfile

sys.path.insert(0, '/probe')
import decode

assert Path.cwd() == Path('/lab') and sys.flags.isolated
key = 'BASALT_ISTA_TRACE_DIR'


def fixture(path, mode):
    env = os.environ.copy()
    env.pop(key, None)
    if path is not None:
        env[key] = str(path)
    sp.run(['/lab/mock', mode], env=env, check=True)


def rejected(path):
    try:
        decode.summarize(decode.load(path))
    except (ValueError, OSError):
        return
    raise AssertionError(f'unexpected acceptance of {path}')


def cli(path, *args):
    return sp.run([sys.executable, '-IBS', '/probe/decode.py', str(path), *args], capture_output=True, text=True)


with tempfile.TemporaryDirectory(dir='/lab/tmp') as d:
    base = Path(d)
    fixture(None, 'off')
    fixture(base.relative_to('/lab'), 'off')
    fixture(base/'missing', 'off')
    alias = base/'alias'
    alias.symlink_to(base)
    fixture(alias, 'off')
    base.chmod(0o755)
    fixture(base, 'off')
    base.chmod(0o700)
    f = base/'ista-v1.bin'
    assert not f.exists()
    protected = base/'protected'
    protected.write_text('untouched')
    f.symlink_to(protected)
    fixture(base, 'off')
    assert protected.read_text() == 'untouched'
    f.unlink()
    fixture(base, 'fixture')
    assert f.stat().st_mode & 0o777 == 0o600
    original = f.read_bytes()
    fixture(base, 'off')
    assert f.read_bytes() == original
    print('PASS: disabled, relative, missing, symlink directory, unsafe mode, symlink leaf, existing file')
    decoded = cli(f)
    assert decoded.returncode == 0, decoded.stderr
    stats = json.loads(decoded.stdout)
    assert (stats['windows'], stats['emitted'], stats['accepted'], stats['offered']) == (6, 21, 15, 15)
    assert sum(stats['assignments'].values()) == 21*40*6
    assert set(stats['groups']) == set(decode.TIERS[1:])
    events = cli(f, '--jsonl')
    assert events.returncode == 0
    items = list(map(json.loads, events.stdout.splitlines()))
    assert len(items) == 240 and items[0]['groups'][2] == [381, 1, 'refill_ready']
    assert items[40]['groups'][3] == [380, 2, 'refill_pending']
    assert items[2]['peer_join'] and not items[1]['host_join']
    assert len(items[203]['groups']) == 36 and items[-1]['emitted'] == 6
    print('PASS: 6 complete windows, 240 layers, T=1..6, 8 tiers, maximum groups, host/direct/no join')
    f.chmod(0o644)
    rejected(f)
    f.chmod(0o600)
    for raw in (original[:4], original[:-1], original+b'x', b'X'+original[1:], original[:-2]+b'xx',
                original[:60]+b'\xff'*8+original[68:]):
        f.write_bytes(raw)
        rejected(f)
    for off, val in ((8, 255), (12, 0), (16, 0), (20, 1), (28, 1)):
        bad = bytearray(original)
        struct.pack_into('<I', bad, off, val)
        f.write_bytes(bad)
        rejected(f)
    # Recompute the checksum, so structural validation must independently fail.
    for off, fmt, val in ((0, 'Q', 0), (8, 'Q', 1), (96, 'Q', 2**63), (104, 'H', 2),
                          (106, 'B', 1), (107, 'B', 1), (108, 'B', 39), (109, 'B', 7),
                          (110, 'B', 37), (111, 'B', 0), (112, 'H', 384), (114, 'B', 0),
                          (115, 'B', 9), (116, 'H', 383), (255, 'B', 1), (239*256+107, 'B', 0)):
        bad = bytearray(original)
        struct.pack_into('<'+fmt, bad, 32+off, val)
        struct.pack_into('<I', bad, 24, decode.checksum(bad[32:-8]))
        f.write_bytes(bad)
        rejected(f)
    output = cli(f, '--jsonl')
    assert output.returncode and not output.stdout and 'refused' in output.stderr
    print('PASS: 28 mode/header/body/footer/structural negatives; no partial JSONL')
    for mode in ['overflow', 'unsupported']:
        f.unlink()
        fixture(base, mode)
        rejected(f)
    print('PASS: producer capacity and unsupported T refusal')
