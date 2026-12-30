"""Run under offline.sh test; no hardware, model or server."""
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib
sys.path.insert(0, '/probe')
import decode as d


def run(path, mode, rc):
    env = {} if path is None else {'BASALT_ISTA_CAPTURE_DIR': str(path)}
    result = subprocess.run(['/lab/mock', mode], env=env, timeout=10)
    assert result.returncode == rc, (mode, result.returncode, rc)


def reject(fn, arg):
    try:
        fn(arg)
    except (ValueError, OSError):
        return
    raise AssertionError('negative accepted')


with TemporaryDirectory(dir='/lab/tmp') as tmp:
    base = Path(tmp)
    private = base/'private'
    private.mkdir()
    out = private/d.NAME
    run(None, 'disabled', 0)
    run('relative', 'ok', 3)
    private.chmod(0o750)
    run(private, 'ok', 3)
    private.chmod(0o700)
    link = base/'link'
    link.symlink_to(private)
    run(link, 'ok', 3)
    out.symlink_to(base/'absent')
    run(private, 'ok', 3)
    out.unlink()
    for mode in ['unclean', 'copy', 'format', 'duplicate', 'peer', 'gap', 'pointer', 'missing']:
        run(private, mode, 5)
        assert not out.exists()
    run(private, 'ok', 0)
    run(private, 'ok', 3)
    rows = d.load(out)
    assert len(rows)==72 and out.stat().st_size==d.TOTAL
    for r in rows:
        i = r.window-1
        assert r.width == i%8+1 and r.gpu_mask == (0,63,37)[i%3]
        assert r.ids == (383,4,27,6,311,0) and r.weights == (.125,.25,.0625,.375,.1875,.5)
        tag = i*1000000+r.layer*20000
        assert all(v == tag+j for j,v in enumerate(r.x))
        for k,y in enumerate(r.y):
            sign = 1 if r.gpu_mask & (1<<k) else -1
            assert all(v == sign*(tag+j+10000*k+1) for j,v in enumerate(y))
    del rows, y, r
    reject(d.load, link/d.NAME)
    private.chmod(0o755)
    reject(d.load, out)
    private.chmod(0o700)
    out.chmod(0o640)
    reject(d.load, out)
    out.chmod(0o600)
    os.link(out,base/'hard')
    reject(d.load, out)
    (base/'hard').unlink()
    data = bytearray(out.read_bytes())
    reject(d._parse, memoryview(data)[:-1])
    data.append(0)
    reject(d._parse, data)
    data.pop()
    for offset in (0,8,12,16,20,1234,-1):
        data[offset] ^= 1
        reject(d._parse,data)
        data[offset] ^= 1
    changes = [(0,0),(4,1),(8,9),(d.SIZE+8,2),(12,64),(16,-1),(16,384),(20,383),
               (40,float('nan')),(40,0.),(40,.126),(64,float('inf')),(d.SIZE-4,float('nan'))]
    for offset, value in changes:
        start = d.HEADER.size+offset
        old = data[start:start+4]
        struct.pack_into('<f' if isinstance(value,float) else '<i',data,start,value)
        struct.pack_into('<I',data,16,zlib.adler32(memoryview(data)[d.HEADER.size:-8]))
        reject(d._parse,data)
        data[start:start+4] = old
    print('PASS: disabled, unsafe path/mode, exclusive, 8 producer negatives; 12 windows T1-8 x 6 layers, exact tagged CPU/GPU/mixed; 22 framing/semantic negatives')
