"""One request per requested Phase 8b mode, including independent stock IN_OPEN checks."""
import ctypes
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import selectors
import signal
import struct
import subprocess as sp
import sys
import time

lab = Path(__file__).resolve().parents[2]
work = lab / '.scratch/T397'
mode = sys.argv[1]
assert __debug__ and mode in ('speed', 'iq2-stock')
stock = mode == 'iq2-stock'
port = 18947 if stock else 18946
os.umask(0o077)


def open_monitor():
    # inotify watches inodes without opening the devices. Observe the whole run,
    # not just an fd snapshot at readiness. The T041 image is a positive control.
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    assert fd >= 0
    paths = [Path.home() / 'ResourceVol/p150-serving/v1/iq2-stock/bin/basalt',
             Path('/dev/tenstorrent/0'), Path('/dev/tenstorrent/1'), Path('/dev/tenstorrent')]
    watches = [libc.inotify_add_watch(fd, os.fsencode(p), 0x20 | 0x400 | 0x800) for p in paths]
    assert min(watches) > 0 and len(set(watches)) == 4

    def finish():
        seen = []
        try:
            while True:
                data = os.read(fd, 65536)
                pos = 0
                while pos < len(data):
                    wd, mask, _, size = struct.unpack_from('iIII', data, pos)
                    pos += 16 + size
                    assert mask == 0x20 and wd == watches[0], ('device open or monitor invalidated', wd, mask)
                    seen.append(wd)
        except BlockingIOError:
            pass
        finally:
            os.close(fd)
        assert seen, 'IN_OPEN control did not fire'
        return {'control_seen': True, 'tt_opens': 0}
    return finish


cmd = [lab / 'scripts/serve_p150.sh', '--mode', mode, '--port', str(port)]
if stock:
    verify_opens = open_monitor()
else:
    persistent = work / 'persistent key'
    with persistent.open('x') as out:
        out.write(secrets.token_hex(32) + '\n')
    initial = persistent.stat()
    original = persistent.read_bytes()
    cmd += ['--api-key-file', persistent.relative_to(lab)]
start = time.monotonic()
p = sp.Popen(cmd, cwd=lab, stdout=sp.PIPE, start_new_session=True)
try:
    sel = selectors.DefaultSelector()
    sel.register(p.stdout, selectors.EVENT_READ)
    buf = b''
    while b'Ready:' not in buf:
        assert sel.select(max(0, start+480-time.monotonic())), 'startup timeout'
        part = os.read(p.stdout.fileno(), 4096)
        assert part, 'launcher exited early'
        buf += part
        print(part.decode().strip(), flush=True)
    elapsed = time.monotonic()-start
    assert f'http://127.0.0.1:{port}/v1'.encode() in buf
    folder = Path(next(x[9:] for x in buf.decode().splitlines() if x.startswith('Session: ')))
    auth = folder / 'api-key'
    assert auth.stat().st_mode & 0o777 == 0o600
    key = auth.read_text().strip() if stock else original.decode().strip()
    assert len(key) == 64 and key.encode() not in buf
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=100)
    payload = dict(model='basalt', messages=[dict(role='user', content='What is 12 plus 7? Answer with just the number.')],
                   temperature=0, max_tokens=32, chat_template_kwargs={'enable_thinking':False})
    conn.request('POST', '/v1/chat/completions', json.dumps(payload),
                 {'Content-Type':'application/json', 'Authorization':'Bearer '+key})
    response = conn.getresponse()
    assert response.status == 200, response.status
    body = json.loads(response.read(1000000))
    conn.close()
    assert body['choices'][0]['message']['content'].strip().rstrip('.') == '19'
finally:
    if p.poll() is None:
        p.send_signal(signal.SIGTERM)
    rc = p.wait(timeout=550)
    print('launcher exit',rc,flush=True)
assert rc == 0 and not auth.exists()
log, = folder.glob('.cache/basalt/*/engine.log')
text = log.read_text()
assert text.count('basalt serve: prompt ') == 1 and 'dropped 0,' in text
r = dict(mode=mode, port=port, session=str(folder), ready_s=elapsed, total_s=time.monotonic()-start,
         status=response.status, signal='SIGTERM', exit=rc, log_sha256=hashlib.sha256(log.read_bytes()).hexdigest())
if stock:
    r.update(verify_opens())
    assert (folder/'stopped').exists() and not (folder/'parked').exists()
    assert 'GRID id=' not in text and 'BH ' not in text
else:
    after = persistent.stat()
    assert os.path.samestat(initial, after) and initial.st_ctime_ns == after.st_ctime_ns
    assert after.st_mode & 0o777 == 0o600 and persistent.read_bytes() == original
    assert (folder/'parked').exists() and text.count('BH parked all opened cards') == 1
    assert 'GRID id=0' in text and 'GRID id=1' not in text
    r.update(parked=True, persistent_preserved=True)
print(json.dumps(r))
with (work/(mode+'.json')).open('x') as f:
    json.dump(r, f)
