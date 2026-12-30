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
    sp.run(['/lab/regression'], env={**os.environ, key: d}, check=True)
    original_format = base/'ista-v1.bin'
    assert original_format.stat().st_size == 26337320
    rejected(original_format)
    fixture(None, 'off')
    fixture(base.relative_to('/lab'), 'off')
    fixture(base/'missing', 'off')
    alias = base/'alias'
    alias.symlink_to(base)
    fixture(alias, 'off')
    base.chmod(0o755)
    fixture(base, 'off')
    base.chmod(0o700)
    f = base/'ista-v2.bin'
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
    assert (stats['windows'], stats['emitted'], stats['accepted'], stats['offered']) == (8, 36, 28, 28)
    assert sum(stats['assignments'].values()) == 36*40*6
    assert set(stats['groups']) == set(decode.TIERS[1:])
    events = cli(f, '--jsonl')
    assert events.returncode == 0
    items = list(map(json.loads, events.stdout.splitlines()))
    assert len(items) == 320 and items[0]['groups'][2] == [381, 1, 'refill_ready']
    assert items[40]['groups'][3] == [380, 2, 'refill_pending']
    assert items[2]['peer_join'] and not items[1]['host_join']
    assert len(items[243]['groups']) == 42 and len(items[283]['groups']) == 48
    assert items[-1]['emitted'] == 8 and items[-1]['terminal']
    assert items[-1]['request_window'] == 8 and items[-1]['produced_before'] == 28
    assert stats['requests'][0]['admission'] == 0 and stats['requests'][0]['generated'] == 36
    print('PASS: 8 complete windows, 320 layers, T=1..8, 8 tiers, 42 and 48 groups, host/direct/no join')
    f.chmod(0o644)
    rejected(f)
    f.chmod(0o600)
    for raw in (original[:4], original[:-1], original+b'x', b'X'+original[1:], b'ISTA067'+original[7:], original[:-2]+b'xx',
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
                          (106, 'B', 1), (107, 'B', 1), (108, 'B', 39), (109, 'B', 9),
                          (110, 'B', 49), (111, 'B', 0), (112, 'H', 384), (114, 'B', 0),
                          (115, 'B', 9), (116, 'H', 383), (303, 'B', 1), (304, 'I', 1), (39*312+308, 'I', 2),
                          (79*312+304, 'I', 3), (79*312+308, 'I', 2), (79*312+107, 'B', 1),
                          (319*312+111, 'B', 19), (319*312+107, 'B', 0)):
        bad = bytearray(original)
        struct.pack_into('<'+fmt, bad, 32+off, val)
        struct.pack_into('<I', bad, 24, decode.checksum(bad[32:-8]))
        f.write_bytes(bad)
        rejected(f)
    output = cli(f, '--jsonl')
    assert output.returncode and not output.stdout and 'refused' in output.stderr
    print('PASS: 35 mode/header/body/footer/structural negatives including v1 magic, no partial JSONL')
    for mode in ['overflow', 'unsupported', 'nonterminal_clip', 'dropped_window']:
        f.unlink()
        fixture(base, mode)
        rejected(f)
    print('PASS: capacity, T9, nonterminal clipping, and window-gap refusal')
    f.unlink()
    fixture(base, 'pair')
    paths = [base/'a.jsonl', base/'b.jsonl']
    for path, (windows, offered, accepted) in zip(paths, [(1258,4617,3868), (1475,4388,3644)]):
        timings = dict(decode_windows=windows, draft_n=offered, draft_n_accepted=accepted,
                       predicted_n=5120, decode_window_tokens=5120)
        path.write_text(json.dumps(dict(kind='stream', ok=True, finish_reason='length', server_timings=timings)))
    output = cli(f, '--timings', paths[0], '--timings', paths[1])
    assert output.returncode == 0, output.stderr
    pair = json.loads(output.stdout)
    assert pair['server_counters_matched'] and (pair['windows'],pair['offered'],pair['accepted'],pair['emitted']) == (2733,9005,7512,10238)
    assert pair['widths']['7'] == 60 and pair['widths']['8'] == 101
    assert sum(pair['assignments'].values()) == 11738*40*6
    assert [r['clipped'] for r in pair['requests']] == [7,0]
    assert [r['admission'] for r in pair['requests']] == [1,1]
    print('PASS: synthetic counter pair, 2733 windows, 109320 visits, 161 widths >6, terminal clipping 7/0')
    def mismatch(files):
        try:
            decode.reconcile(pair, files)
        except ValueError:
            return
        raise AssertionError('accepted inconsistent HTTP counters')
    mismatch(paths[:1])
    mismatch(paths[::-1])
    good = json.loads(paths[1].read_text())
    for key in timings:
        bad = json.loads(json.dumps(good))
        bad['server_timings'][key] += 1
        paths[1].write_text(json.dumps(bad))
        mismatch(paths)
    paths[1].write_text(json.dumps(good)+'\n'+json.dumps(good))
    mismatch(paths)
    paths[1].write_text('x' * 1048577)
    mismatch(paths)
    paths[1].unlink()
    paths[1].symlink_to(paths[0])
    try:
        decode.reconcile(pair, paths)
    except OSError:
        pass
    else:
        raise AssertionError('followed a symlink')
    print('PASS: wrong request count/order, five independent counter errors, multiple streams, oversized or linked files refused')
