"""Foreground, loopback-only Basalt supervisor for the qualified 5090 and optional P150a."""
import argparse
import contextlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess as sp
import sys
import time

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p150_binding as binding
import p150_canary as canary

# Enable automatic active testing only after Phase 21B qualification.
CANARY_RELEASED = True
from install_p150 import (DEST, DUAL_BANK, DUAL_MANIFEST, DUAL_RECEIPT,
                          FAST_COMMIT, HOME, MANIFEST,
                          need, sha, stamp, tree)

import p150_stq as stq
import p150_stripe as stripe

# Installation manifests are immutable provenance, not the serving allowlist.
DUAL = frozenset((stq.DUAL,))
CONTEXTS = (8192, 262144)


def tier_args(mode, context):
    need(mode in stq.PINS, 'inactive mode')
    need(context in CONTEXTS, 'STQ context must be 8192 or 262144')
    return stq.TIERS.copy()


GPU = 'GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
UNIT = 'p150-daily.service'
PORT = 18942
HOST = '127.0.0.1'
GIB = 2**30
RUNTIME = Path('/run/user') / str(os.getuid())
RUNS = DEST.parent / 'sessions'


def select_cards(mode):
    if mode == stq.SOLO:
        return ()
    need(mode in DUAL, 'inactive mode')
    return binding.resolve((binding.A, binding.B))


def bank_path(mode):
    need(mode in DUAL, 'no active peer bank')
    return DEST / DUAL_BANK

# Btrfs st_dev is not stable across boots. Pin the filesystem as well as the inode.
RESOURCE_FS = '6961fa3a-b9ba-2556-2dd3-a3e82b23b539'
HOME_FS = '994ef09e-2b1f-4418-9963-bb685e33dce1'
HISTORICAL_BOOT = 'da683e86-79ba-4b3e-8042-77ab483460b4'
FAULT = re.compile(r'AER:|NVRM: Xid|IOMMU.*\bfault\b|IO_PAGE_FAULT|AMD-Vi: Event|oom-kill|DMAR:.*\bfault\b|thunderbolt.*disconnect', re.I)
# Operator-approved T374 card-1 fault and T382 deliberate replug, never a pattern exemption.
HISTORY = {
    ('1798249995919659', 'tenstorrent 0000:19:00.0: AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x001b address=0x3e5d2c0 flags=0x0000]'),
    ('1798256583003345', 'thunderbolt 0-3: device disconnected'),
}
STOP = False


def request_stop(*_):
    global STOP
    STOP = True


def command(*args):
    return sp.check_output(args, text=True, timeout=10).strip()


def read(path):
    return path.read_text().strip()


def journal():
    boot = read(Path('/proc/sys/kernel/random/boot_id'))
    args = ['journalctl', '-b', '-k', '--no-pager', '--all', '-o', 'json', '--output-fields=MESSAGE']
    exceptions = set()
    if boot == HISTORICAL_BOOT:
        args += ['--since', '@1798249990']
        exceptions = HISTORY.copy()
    # Filter in Python: empty/inaccessible journals are distinct from a successful clean scan.
    result = sp.run(args, capture_output=True, check=True, timeout=10)
    need(not result.stderr and result.stdout.strip(), 'cannot verify kernel journal')
    for line in result.stdout.splitlines():
        row = json.loads(line)
        need(row['_BOOT_ID'] == boot.replace('-', ''), 'journal boot mismatch')
        msg = row['MESSAGE']
        if isinstance(msg, list):
            msg = bytes(msg).decode(errors='replace')
        if not FAULT.search(msg):
            continue
        event = (row['__REALTIME_TIMESTAMP'], msg)
        need(event in exceptions, f'kernel fault at {event[0]}: {msg[:180]}')
        exceptions.remove(event)


def asr_status():
    try:
        result = sp.run(['systemctl', '--user', 'is-active', 'qwen-asr.service'],
                        text=True, capture_output=True, timeout=5)
        status = result.stdout.strip() or 'unknown'
    except (OSError, sp.TimeoutExpired):
        status = 'unknown'
    print(f'qwen-asr.service: {status} (informational only)', flush=True)


def check_aer(dev):
    for kind in ('correctable', 'nonfatal', 'fatal'):
        totals = [line.split()[-1] for line in read(dev / ('aer_dev_' + kind)).splitlines()
                  if line.startswith('TOTAL_')]
        need(totals == ['0'], f'bad {kind} AER counters: {dev}')


def card_health(bound, idle=False):
    card, dev = bound.card, bound.pci
    need(read(card / 'tt_fw_bundle_ver') == '19.17.1.0', 'P150a firmware mismatch')
    need(read(dev / 'iommu_group/type') in ('DMA', 'DMA-FQ'), 'IOMMU mismatch')
    need(read(dev / 'current_link_width') == '4' and read(dev / 'current_link_speed').startswith('16.0 '), 'P150a link mismatch')
    check_aer(dev)
    hw, = (dev / 'hwmon').glob('hwmon*')
    need(0 < int(read(hw / 'temp1_input')) < 80000 and read(card / 'tt_therm_trip_count') == '0', 'P150a thermal limit')
    if idle:
        r = sp.run(['fuser', '-v', str(bound.node)], capture_output=True, timeout=8)
        need(r.returncode == 1 and not r.stdout and not r.stderr and read(card / 'tt_aiclk') == '800', 'P150a busy or cannot prove idle')


def memory_limits(mode):
    # Available-memory admission and the separate systemd ceiling, both GiB.
    need(mode in stq.PINS, 'inactive mode')
    return (80, 82)


def health(mode, server=None, pre=False, cards=None):
    need(mode in stq.PINS, 'inactive mode')
    if mode in DUAL:
        if cards is None:
            cards = select_cards(mode)
        need(cards == select_cards(mode), 'P150a identity changed')
        for bound in cards:
            card_health(bound, idle=server is None)
    journal()
    if mode == stq.DUAL:
        stripe.storage_health(check_aer)
    floor = memory_limits(mode)[0] if pre else 12
    need(psutil.virtual_memory().available >= floor * GIB, f'need at least {floor} GiB available RAM')
    need(min(shutil.disk_usage(p).free for p in (HOME, DEST)) >= 60 * GIB, 'need 60 GiB disk reserve')
    q = ['nvidia-smi', '-i', GPU, '--format=csv,noheader,nounits']
    uid, bus, mem, temp = command(*q, '--query-gpu=uuid,pci.bus_id,memory.free,temperature.gpu').split(', ')
    need(uid == GPU and int(mem) > (24576 if pre else 1024) and 0 < float(temp) < 80, '5090 identity/thermal/VRAM')
    domain, slot = bus.lower().split(':', 1)
    check_aer(Path('/sys/bus/pci/devices') / f'{int(domain, 16):04x}:{slot}')
    pids = [int(pid) for pid in command(*q, '--query-compute-apps=pid').splitlines()]
    ours = [] if server is None else [server.pid, *[p.pid for p in psutil.Process(server.pid).children(recursive=True)]]
    need(set(pids) <= set(ours), 'unrelated 5090 compute process')
    return pids


def artifacts(mode, max_context=8192):
    need(mode in stq.PINS, 'inactive mode')
    need(max_context in CONTEXTS, 'STQ context must be 8192 or 262144')
    pins = DEST / 'pins.json'
    need(sha(pins) == MANIFEST, 'unrecognized deployment manifest')
    data = json.loads(pins.read_bytes())
    bin_mode = mode
    model = stq.PACK
    if mode in DUAL:
        pins2 = DEST / 'dual-pins.json'
        need(sha(pins2) == DUAL_MANIFEST, 'unknown dual deployment')
        extra = json.loads(pins2.read_bytes())
        need(extra['source'] == DUAL_RECEIPT, 'dual bank receipt')
        data['files'].update(extra['files'])
    watched = {pins: stamp(pins)}
    if mode in DUAL:
        watched[pins2] = stamp(pins2)
    # Keep checking the immutable T407 provenance of the earlier loaders.
    commit = DEST / 'fast-pins.json'
    watched[commit] = stamp(commit)
    need(commit.read_bytes() == FAST_COMMIT, 'unrecognized fast deployment')
    stq.watch(watched, RESOURCE_FS)
    pin = stq.PINS[mode]
    if mode == stq.DUAL:
        stripe.watch(watched, HOME_FS)
        bin_mode, pin = stripe.RUNTIME, stripe.PIN
    engine = DEST / bin_mode / 'bin/basalt'
    # 'speed' is a hash template in pins.json, never a directory dependency.
    expected = {**data['trees']['speed'], 'bin/basalt': pin}
    need(sha(engine) == pin and sha(Path('/usr/bin/python3')) == data['python'], 'engine/python drift')
    need(tree(DEST / bin_mode) == expected and tree(DEST / 'venv') == data['trees']['venv'], 'runtime drift')
    watched[engine] = stamp(engine)
    payloads = {}
    if mode in DUAL:
        for k in ('bank.bin', 'ids.bin'):
            path = bank_path(mode) / k
            payloads[path] = str(path.relative_to(DEST))
    for path, key in payloads.items():
        uuid = RESOURCE_FS
        need(command('findmnt', '-nro', 'UUID', '-T', str(path)) == uuid, 'wrong filesystem: ' + key)
        current = stamp(path)
        need(current[1:] == data['files'][key][1:], 'artifact changed: ' + key)
        watched[path] = current

    def verify():
        for path, initial in watched.items():
            need(stamp(path) == initial, 'artifact changed: ' + str(path))
    verify()
    return engine, model, verify


def persistent_key(path):
    def valid(s):
        return stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o600
    msg = 'API key must be a user-owned regular 0600 file, not a symlink'
    before = path.lstat()
    need(valid(before), msg)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        actual = os.fstat(f.fileno())
        need(valid(actual) and os.path.samestat(before, actual), msg)
        line = f.readline(8193).strip()
    need(0 < len(line) <= 8192 and all(33 <= b <= 126 for b in line), 'API key must start with a nonempty ASCII bearer token')
    return line.decode('ascii')


def check_port(port):
    need(1 <= port <= 65535, 'port must be 1–65535')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))


def model_alias(mode):
    need(mode in stq.PINS, 'inactive mode')
    return stq.ALIAS


def ready(server, key, port, alias, vision='dynamic'):
    # Do not send a persistent token to an unrelated process racing the port bind.
    listeners = []
    parent = psutil.Process(server.pid)
    for proc in [parent, *parent.children(recursive=True)]:
        try:
            listeners.extend(tuple(c.laddr) for c in proc.net_connections(kind='tcp') if c.status == 'LISTEN')
        except psutil.NoSuchProcess:
            continue
    if not listeners:
        return False
    need(set(listeners) == {(HOST, port)}, 'unexpected listener')
    con = http.client.HTTPConnection(HOST, port, timeout=3)
    try:
        con.request('GET', '/health', headers={'Authorization': 'Bearer ' + key})
        r = con.getresponse()
        v = json.loads(r.read(1000000))
        need(v['service'] == 'basalt' and r.status in (200, 503), 'health mismatch')
        return r.status == 200 and v['loaded'] and v['model'] == alias and bool(v['images']) == (vision != 'off')
    except (ConnectionRefusedError, TimeoutError):
        return False
    finally:
        con.close()


def guard_limits(cg, mode):
    need(cg.name == UNIT and int(read(cg / 'memory.max')) == memory_limits(mode)[1] * GIB and
         not int(read(cg / 'memory.swap.max')) and not int(read(cg / 'memory.swap.current')), 'service cgroup')
    need(not any(int(line.split()[1]) for line in read(cg / 'memory.events').splitlines()
                 if line.split()[0] in ('max', 'oom', 'oom_kill')), 'service memory pressure')


def engine_log(folder):
    log, = folder.glob('.cache/basalt/*/engine.log')
    return read(log)


def verify_engine(mode, folder, exe, pack, pids, cards, max_context=8192):
    pid, = pids
    proc = Path('/proc') / str(pid)
    need((proc / 'exe').samefile(exe), 'wrong running image')
    paths = binding.check_fds(pid, cards)
    need(str(pack) in paths, 'unexpected pack')
    text = engine_log(folder)
    need(f'context {max_context} tokens ' in text, 'STQ context')
    stq.geometry(text, mode)
    if mode == stq.DUAL:
        stripe.descriptors(paths)
        need(text.count('STQ22 DIRECT records=7680 alignment=4096') == 1, 'STQ direct routing')
        need(len(cards)==text.count('BH bound slot=')==text.count('GRID id=')==2 and
             all(b.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text for i,b in enumerate(cards)), 'STQ binding')


def active_check(opts, cards, fds):
    if not cards or not CANARY_RELEASED:
        return
    if opts.skip_canary:
        print('WARNING: active canary skipped for debugging', flush=True)
        return
    canary.run(sys.modules[__name__], cards, fds)
    need(not STOP, 'stop requested during canary')
    health(opts.mode, pre=True, cards=cards)


def supervise(opts):
    with (canary.exclusive() if opts.mode in DUAL else contextlib.nullcontext()) as fds:
        serve_locked(opts, fds)


def serve_locked(opts, fds):
    mode, folder = opts.mode, opts.inside
    peer = mode in DUAL
    cg = Path('/sys/fs/cgroup') / read(Path('/proc/self/cgroup')).split('::/')[1]
    guard_limits(cg, mode)
    need(folder.parent == RUNS and folder == Path.cwd(), 'bad session')
    exe, pack, verify = artifacts(mode, opts.max_context)
    cards = select_cards(mode)
    health(mode, pre=True, cards=cards)
    check_port(opts.port)
    active_check(opts, cards, fds)
    key = persistent_key(opts.api_key_file) if opts.api_key_file else secrets.token_hex(32)
    # Basalt reads a private snapshot; the caller's file is never written or removed.
    auth = folder / 'api-key'
    budget = '59.50'
    alias = model_alias(mode)
    args = [str(exe), 'serve', str(pack), '--python', str(DEST / 'venv/bin/python'),
            '--host', HOST, '--port', str(opts.port), '--alias', alias, '--gpu', '0', '--vision', opts.vision,
            '--max-running', '1', '--max-context', str(opts.max_context), '--ple-io', 'direct', '--kv', 'fp8',
            '--ram-reserve-mib', '8192', '--vram-reserve-mib', '2304', *tier_args(mode, opts.max_context),
            '--resident-budget-gib', budget, '--api-key-file', str(auth)]
    env = dict(PATH='/usr/bin:/opt/cuda/bin', LANG='C.UTF-8', LD_LIBRARY_PATH='/opt/cuda/lib64',
               HOME=str(folder), TMPDIR=str(folder), XDG_CONFIG_HOME=str(folder / 'config'),
               XDG_CACHE_HOME=str(folder / 'cache'), XDG_DATA_HOME=str(folder / 'data'),
               CUDA_CACHE_PATH=str(folder / 'cuda'), CUDA_VISIBLE_DEVICES=GPU, CUDA_DEVICE_ORDER='PCI_BUS_ID',
               PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', PYTHONPYCACHEPREFIX=str(folder / 'bytecode'))
    if mode == stq.DUAL:
        env['BASALT_STQ_STRIPE'] = str(stripe.DATA)
    if peer:
        env.update(BASALT_BH_BANK=str(bank_path(mode)), BASALT_BH_DUP='1',
                   BASALT_BH_SERIALS=','.join(b.serial for b in cards))
        heartbeat = [b.heartbeat() for b in cards]
        last_beats, last_tick = heartbeat, time.monotonic()
    server = None
    loaded = False
    with auth.open('x') as f:
        f.write(key + '\n')
    try:
        verify()
        if peer:
            binding.verify(cards)
            for bound in cards:
                card_health(bound, idle=True)
        if STOP or (folder / 'stop').exists():
            return
        server = sp.Popen(args, env=env, start_new_session=True)
        deadline = time.monotonic() + 420
        while True:
            if loaded and (STOP or (folder / 'stop').exists()):
                break
            need(server.poll() is None, 'server exited unexpectedly')
            guard_limits(cg, mode)
            verify()
            pids = health(mode, server, cards=cards)
            if peer and time.monotonic() - last_tick >= 2:
                beats = [b.heartbeat() for b in cards]
                need(all(x > y for x, y in zip(beats, last_beats)), 'P150a heartbeat stalled or reset')
                last_beats, last_tick = beats, time.monotonic()
            if loaded:
                need(pids == engine_pids, 'engine changed')
                paths = binding.check_fds(pids[0], cards)
                need(str(pack) in paths, 'STQ descriptor drift')
                if peer:
                    stripe.descriptors(paths)
            if not loaded:
                need(time.monotonic() < deadline, 'startup timeout')
                if pids and ready(server, key, opts.port, alias, opts.vision):
                    verify_engine(mode, folder, exe, pack, pids, cards, opts.max_context)
                    engine_pids = pids
                    loaded = True
                    (folder / 'ready').touch()
            time.sleep(2 if loaded else 1)
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
        auth.unlink(missing_ok=True)
        if server is not None:
            rc = server.wait(timeout=75)
            time.sleep(1)
            health(mode, cards=cards)
            verify()
            guard_limits(cg, mode)
            text = engine_log(folder)
            need(rc == 0, 'server exit was not clean')
            if peer:
                need(text.count('BH parked all opened cards') == 1 and 'BH shutdown failure' not in text and
                     all(b.heartbeat() > h for b, h in zip(cards, heartbeat)), 'park not verified; inspect before next use')
                if mode in DUAL:
                    need(text.count('BH logical slot=') == 2 and all(f'BH card={i} prefill=0' in text for i in range(2)), 'missing dual close')
                (folder / 'parked').touch()
            else:
                need('GRID id=' not in text and 'BH ' not in text, 'unexpected stock peer activity')
                (folder / 'stopped').touch()


def launch(opts):
    mode = opts.mode
    RUNS.mkdir(mode=0o700, exist_ok=True)
    folder = RUNS / (mode + '-' + str(time.time_ns()))
    folder.mkdir(mode=0o700)
    print('Session:', folder, flush=True)
    properties = [f'MemoryMax={memory_limits(mode)[1]}G', 'MemorySwapMax=0', 'LimitCORE=0', 'UMask=0077',
                  'TimeoutStopSec=540', 'KillMode=mixed', 'StandardOutput=append:' + str(folder / 'service.log'),
                  'StandardError=inherit']
    args = ['systemd-run', '--user', '--wait', '--quiet', '--collect', '--unit=' + UNIT,
            '--working-directory=' + str(folder), *('--property=' + o for o in properties),
            '/usr/bin/env', '-i', 'PATH=/usr/bin:/opt/cuda/bin', 'LANG=C.UTF-8', 'HOME=' + str(HOME),
            'XDG_RUNTIME_DIR=' + str(RUNTIME), '/usr/bin/python3', '-IB', str(Path(__file__).resolve()),
            '--inside', str(folder), '--mode', mode, '--port', str(opts.port),
            '--max-context', str(opts.max_context), '--vision', opts.vision]
    if opts.skip_canary:
        args.append('--skip-canary')
    if opts.api_key_file:
        args += ['--api-key-file', str(opts.api_key_file)]
    run = sp.Popen(args, start_new_session=True)
    notified = stopping = False
    while run.poll() is None:
        if STOP and not stopping:
            stopping = True
            (folder / 'stop').touch()
            print('Waiting for clean stop after safe initialization.', flush=True)
        if not notified and not stopping and (folder / 'ready').exists():
            print(f'Ready: http://{HOST}:{opts.port}/v1  model={model_alias(mode)}  API key file:',
                  opts.api_key_file or folder / 'api-key', flush=True)
            notified = True
        try:
            run.wait(timeout=.4)
        except sp.TimeoutExpired:
            pass
    done = folder / ('stopped' if mode == stq.SOLO else 'parked')
    need(run.returncode == 0 and (done.exists() or (stopping and not (folder / 'ready').exists())),
         'launch or exit failed; see ' + str(folder / 'service.log'))
    if done.exists():
        print('Stock server stopped.' if mode == stq.SOLO else
              'Both P150a cards parked.', flush=True)
    else:
        print('Stopped before launch.', flush=True)


def active_modes():
    return (stq.DUAL, stq.SOLO) if stq.ACTIVE.is_file() else ()


def main():
    os.umask(0o077)
    need(HOME == Path(pwd.getpwuid(os.getuid()).pw_dir) and os.getuid() != 0, 'use the deployment account')
    ap = argparse.ArgumentParser(prog='serve_p150.sh', description=__doc__, allow_abbrev=False)
    ap.add_argument('--mode', choices=active_modes(), required=True,
                    help='stq225-dual: striped, both cards with active canary; stq225-stock: 5090 only')
    ap.add_argument('--port', type=int, default=PORT, help=f'loopback port (default: {PORT})')
    ap.add_argument('--max-context', type=int, choices=CONTEXTS, default=8192, help='context window in tokens (default: 8192)')
    ap.add_argument('--vision', choices=('dynamic', 'off', 'on'), default='dynamic', help='vision encoder mode (default: dynamic)')
    ap.add_argument('--api-key-file', type=Path, help='personal 0600 bearer-token file (default: fresh session key)')
    ap.add_argument('--inside', type=Path, help=argparse.SUPPRESS)
    ap.add_argument('--check', action='store_true', help='preflight only; no model load')
    ap.add_argument('--skip-canary', action='store_true', help='debug only: omit active peer canary, never passive guards')
    opts = ap.parse_args()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, request_stop)
    if opts.inside:
        supervise(opts)
        return
    if opts.api_key_file:
        opts.api_key_file = opts.api_key_file.expanduser().absolute()
        persistent_key(opts.api_key_file)
    asr_status()
    check_port(opts.port)
    cards = select_cards(opts.mode)
    for slot, b in enumerate(cards):
        print(b.log_line(slot), flush=True)
    if opts.check:
        with (canary.exclusive() if cards else contextlib.nullcontext()) as fds:
            _, _, verify = artifacts(opts.mode, opts.max_context)
            health(opts.mode, pre=True, cards=cards)
            active_check(opts, cards, fds)
            verify()
        print('Preflight passed:', opts.mode)
    else:
        launch(opts)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, sp.SubprocessError, ValueError) as exc:
        raise SystemExit(f'serve_p150: {exc}') from None
