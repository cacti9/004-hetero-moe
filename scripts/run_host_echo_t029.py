#!/usr/bin/env python3
"""T029 independent fixed-target echo guard. Offline verification is the default safe operation."""
import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import shlex
import signal
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

SELF = Path(__file__).resolve()
LAB = SELF.parents[1]
OUT = LAB / '.scratch/echo-launch'
MANIFEST = OUT / 'inputs.json'
CASE = LAB / '.scratch/T028/recovery.json'
PROBE = LAB / 'probes/host_echo'
ADAPTER = LAB / '.scratch/host-echo/build-fxcjofm0/libhost_echo.so'
TT = LAB.parents[1] / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = TT / 'build-arch'
VENV = TT / 'python_env'
PY = VENV / 'bin/python'
PY_BASE = Path('/home/thebe/.local/share/uv/python/cpython-3.12.13-linux-x86_64-gnu')
WORKER_PY = PY_BASE / 'bin/python3.12'
PY_SITE = VENV / 'lib/python3.12/site-packages'
GPU = '0000:01:00.0'
GPU_ROOT = '0000:00:01.1'
GPU_UUID = 'GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
GPU_NAME = 'NVIDIA GeForce RTX 5090'
GPU_DRIVER = '620.85.02'
TT_BDF = '0000:19:00.0'
TT_ASIC = '8FB73AF33254E512'
WARMUP, SAMPLES = 20, 1000
TERM, KILL_AFTER = 115, 5
WAIT_POST, TOTAL_POST = 30, 45
MODE = 'shared'
US = 1_000_000
DEV = Path('/dev')
SYS = Path('/sys')
PROC = Path('/proc')
HOST_ENV = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C', 'TZ': 'UTC'}
TOOLS = ('bwrap', 'timeout', 'journalctl', 'nvidia-smi', 'fuser', 'lslocks', 'ps', 'git', 'python3')
SYSTEM_LIBS = ('ld-linux-x86-64.so.2', 'libcuda.so.1', 'libnvidia-ml.so.1',
               'libnvidia-gpucomp.so.620.85.02', 'libnvidia-ptxjitcompiler.so.1', 'libnuma.so.1',
               'libhwloc.so.15', 'libnsl.so.3', 'libtirpc.so.3', 'libatomic.so.1', 'libz.so.1',
               'libstdc++.so.6', 'libgcc_s.so.1', 'libc.so.6', 'libm.so.6', 'libdl.so.2',
               'libpthread.so.0', 'librt.so.1', 'libutil.so.1')
TT_LIBS = ('tt_metal/libtt_metal.so', 'tt_stl/libtt_stl.so', 'lib/libtracy.so.0.14.1',
           'tt_metal/third_party/umd/lib/libtt-umd.so.0')
TREES = (PY_BASE / 'lib/python3.12', PY_SITE / 'yaml', *[TT / p for p in (
    'runtime/hw', 'runtime/sfpi', 'generated', 'tt_metal/core_descriptors', 'tt_metal/soc_descriptors',
    'tt_metal/pre-compiled', 'tt_metal/hw', 'tt_metal/tt-llk', 'tt_metal/hostdevcommon', 'tt_metal/api',
    'tt_metal/impl/dispatch', 'tt_metal/fabric',
)])
POLICIES = tuple(SELF.with_name(p) for p in ('gate_health_t028.py', 'gate_reconnect_t027.py', 'gate_policy_t026.py'))
PROBE_FILES = tuple(PROBE / p for p in ('host_echo.py', 'echo.py', 'devices.py'))
GPU_FAULT = re.compile(r'\b(?:Xid|SXid)\s*\(PCI:|fallen off the bus|'
                       r'\b(?:NVRM|nvidia(?:-uvm|-modeset)?)\b.*\b(?:Xid|SXid|error|failed|failure|fault|timeout|RmInitAdapter|API mismatch)\b', re.I)
GPU_MODULE_DIAGNOSTIC = 'nvidia: module verification failed: signature and/or required key missing - tainting kernel'
GPU_PATH_EVENT = re.compile(r'(?<![0-9a-f:])(?:0000:)?(?:01:00\.0|00:01\.1)\b', re.I)
RUNTIME_WARNING = re.compile(r'\|\s*(warning|error|critical|fatal)\s*\|', re.I)
BASIC_DEVICES = {'/dev/null': (1, 3), '/dev/zero': (1, 5), '/dev/full': (1, 7), '/dev/random': (1, 8),
                 '/dev/urandom': (1, 9), '/dev/tty': (5, 0), '/dev/pts/ptmx': (5, 2)}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    obj = dict(items)
    need(len(obj) == len(items), 'duplicate JSON field')
    return obj


def decode(text):
    def bad(value):
        raise ValueError(f'invalid JSON constant {value}')
    return json.loads(text, object_pairs_hook=unique, parse_constant=bad)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def raise_error(exc):
    raise exc


def fixed_inputs():
    files = [SELF, CASE, ADAPTER, PY, VENV / 'pyvenv.cfg', WORKER_PY, PY_BASE / 'lib/libpython3.12.so.1.0',
             Path('/etc/ld.so.cache'), *POLICIES, *PROBE_FILES, PROBE / 'metal_echo.cpp']
    files += [Path('/usr/bin') / tool for tool in TOOLS]
    files += [Path('/usr/lib') / lib for lib in SYSTEM_LIBS]
    files += [BUILD / lib for lib in TT_LIBS]
    for tree in TREES:
        need(tree.resolve(strict=True) == tree and tree.is_dir(), f'invalid sealed tree: {tree}')
        for root, dirs, names in os.walk(tree, followlinks=False, onerror=raise_error):
            here = Path(root)
            need(not any((here / d).is_symlink() for d in dirs), f'symlinked directory in sealed tree: {here}')
            files.extend(here / name for name in names if not name.endswith('.pyc'))
    return sorted(set(files))


def input_map():
    result = {}
    for name in fixed_inputs():
        resolved = name.resolve(strict=True)
        need(resolved.is_file(), f'not a regular sealed input: {name}')
        if name.is_relative_to(LAB):
            need(resolved == name, f'lab input is redirected: {name}')
        result[str(name)] = {'resolved': str(resolved), 'sha256': digest(resolved)}
    return result


def verify(expected):
    need(re.fullmatch(r'[a-f0-9]{64}', expected), 'supply reviewed lowercase manifest SHA-256')
    need(OUT.resolve(strict=True) == OUT and OUT.is_dir() and not MANIFEST.is_symlink(), 'noncanonical seal directory or manifest')
    raw = MANIFEST.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == expected, 'approval manifest digest mismatch')
    need(decode(raw) == input_map(), 'sealed inputs changed (content, path target, or inventory)')
    for here, rev in ((TT, 'cbd2992f8c73d2f440aa67626cb841eb1510b814'),
                      (TT / 'tt_metal/third_party/umd', 'b255b89df1d2529eb63dc0153237da6fa8635153')):
        info = subprocess.run(['/usr/bin/git', '--no-optional-locks', '-C', str(here), 'rev-parse', 'HEAD'],
                              check=True, capture_output=True, text=True, env=HOST_ENV, timeout=5)
        need(info.stdout.strip() == rev and not info.stderr, f'checkout revision differs: {here}')


def local_import(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def output(path, value):
    with path.open('x', encoding='utf-8') as out:
        json.dump(value, out, indent=2, sort_keys=True, allow_nan=False)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


def now_us():
    return time.monotonic_ns() // 1000


def time_left(deadline):
    left = (deadline - now_us()) / US
    need(left > 0, 'phase deadline expired')
    return left


def file_limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))


def capture(args, dest, deadline, permitted=(0,), quiet=True):
    path = dest.with_name(dest.name + '.stderr')
    with dest.open('xb') as stdout, path.open('xb') as stderr:
        proc = subprocess.run(['/usr/bin/' + args[0], *args[1:]], stdin=subprocess.DEVNULL,
                              stdout=stdout, stderr=stderr, env=HOST_ENV,
                              timeout=min(15, time_left(deadline)), preexec_fn=file_limit, cwd=dest.parent)
    need(proc.returncode in permitted and (not quiet or path.stat().st_size == 0),
         f'{args[0]} status/diagnostics rejected: {dest}')
    return dest.read_text(encoding='utf-8')


def metadata(path, kind):
    s = path.lstat()
    need(kind(s.st_mode), f'unexpected file type: {path}')
    return [s.st_dev, s.st_ino, os.major(s.st_rdev), os.minor(s.st_rdev), s.st_size, s.st_nlink]


def read_small(path):
    with path.open(encoding='ascii') as stream:
        s = stream.read(65537)
    need(len(s) <= 65536, f'metadata exceeded read bound: {path}')
    return s


def gpu_identity():
    pci = SYS / 'bus/pci/devices' / GPU
    canonical = pci.resolve(strict=True)
    need(canonical.parts[-2:] == (GPU_ROOT, GPU) and (pci / 'driver').resolve(strict=True).name == 'nvidia',
         '5090 topology or driver mismatch')
    for name, expected in (('vendor', '0x10de'), ('device', '0x2b85')):
        need(read_small(pci / name).strip() == expected, f'5090 PCI {name} mismatch')
    fields = {}
    for line in read_small(PROC / 'driver/nvidia/gpus' / GPU / 'information').splitlines():
        key, _, value = line.partition(':')
        need(key and key not in fields and _, 'ambiguous NVIDIA KMD identity')
        fields[key] = value.strip()
    minor = fields.get('Device Minor', '')
    need(re.fullmatch(r'(?:0|[1-9][0-9]{0,2})', minor) and int(minor) < 255 and
         fields.get('Model') == GPU_NAME and fields.get('GPU UUID') == GPU_UUID and
         fields.get('Bus Location', '').lower() == GPU, '5090 KMD BDF/UUID/name/minor mismatch')
    majors = {}
    for line in read_small(PROC / 'devices').split('Block devices:', 1)[0].splitlines():
        m = re.fullmatch(r'\s*([0-9]+)\s+(nvidia-frontend|nvidia-uvm)', line)
        if m:
            need(m[2] not in majors, 'ambiguous NVIDIA driver major')
            majors[m[2]] = int(m[1])
    need(majors.keys() == {'nvidia-frontend', 'nvidia-uvm'} and majors['nvidia-frontend'] != majors['nvidia-uvm'],
         'expected existing NVIDIA frontend and UVM registrations')
    binds = {}
    for suffix, major, number in ((f'nvidia{minor}', majors['nvidia-frontend'], int(minor)),
                                  ('nvidiactl', majors['nvidia-frontend'], 255),
                                  ('nvidia-uvm', majors['nvidia-uvm'], 0)):
        node = DEV / suffix
        info = metadata(node, stat.S_ISCHR)
        need(info[2:4] == [major, number], f'NVIDIA node major/minor mismatch: {node}')
        binds[str(node)] = info
    return {'pci': str(canonical), 'minor': minor, 'uuid': GPU_UUID, 'devices': binds}


def gpu_health(health):
    result = {}
    for bdf in (GPU_ROOT, GPU):
        path = SYS / 'bus/pci/devices' / bdf
        cap = {key: read_small(path / key).strip() for key in
               ('max_link_speed', 'max_link_width', 'current_link_speed', 'current_link_width', 'power_state', 'power/runtime_status')}
        # Healthy idle generations may downshift, but only to a valid link at full lane width.
        need(cap['max_link_speed'] == '32.0 GT/s PCIe' and cap['max_link_width'] == cap['current_link_width'] == '16'
             and cap['current_link_speed'] in {f'{v} GT/s PCIe' for v in ('2.5', '5.0', '8.0', '16.0', '32.0')}
             and cap['power_state'] == 'D0' and cap['power/runtime_status'] == 'active', f'5090 link/power health mismatch: {bdf}')
        counters = {key: health.aer_count(path / key, total, False) for key, total in health.AER_DEVICE.items()}
        counters.update({key: health.aer_count(path / key, None, False) for key in health.AER_AGGREGATE})
        cap['aer'] = counters
        result[bdf] = cap
    need(not health.metadata_blockers(result), 'nonzero 5090 path AER counter')
    return result


def observe(health, case):
    tt = health.observe(case)
    need(not health.metadata_blockers(tt['links']), 'nonzero TT AER counter')
    gpu = gpu_identity()
    fields = tt['target_snapshot'].split()
    index = fields[1]
    device = DEV / 'tenstorrent' / index
    pci = SYS / 'bus/pci/devices' / TT_BDF
    need((pci / 'driver').resolve(strict=True).name == 'tenstorrent', 'unexpected P150a driver')
    for key, expected in (('vendor', '0x1e52'), ('device', '0xb140'), ('subsystem_vendor', '0x1e52'), ('subsystem_device', '0x0040')):
        need(read_small(pci / key).strip() == expected, f'P150a PCI {key} mismatch')
    devices = {**gpu['devices'], str(device): metadata(device, stat.S_ISCHR)}
    locks = {str(DEV / 'shm' / name): metadata(DEV / 'shm' / name, stat.S_ISREG)
             for name in health.evidence.base.lock_names(index)}
    need(':'.join(map(str, devices[str(device)][:4])) == fields[2] and
         [':'.join(map(str, m[:2])) for m in locks.values()] == fields[3:] and
         (DEV / 'tenstorrent/by-id' / f'blackhole-{TT_ASIC}').resolve(strict=True) == device,
         'node or lock identity changed during snapshot')
    return {'tt': tt, 'gpu': gpu, 'gpu_links': gpu_health(health), 'tt_index': index,
            'devices': devices, 'locks': locks}


def same_health(a, b):
    # Speed alone may vary with normal NVIDIA ASPM/P-state behavior. Width/caps/AER cannot.
    def static(snap):
        return {**snap, 'gpu_links': {bdf: {k: v for k, v in fields.items() if k != 'current_link_speed'}
                                     for bdf, fields in snap['gpu_links'].items()}}
    need(static(a) == static(b), 'boot, identity, link, power or AER changed')


def gpu_idle(run, label, snap, deadline):
    query = ['nvidia-smi', '-i', GPU]
    fmt = '--format=csv,noheader,nounits'
    data = capture([*query, '--query-gpu=uuid,name,pci.bus_id,minor_number,driver_version,memory.free,utilization.gpu', fmt],
                   run / f'{label}-nvidia.csv', deadline)
    fields = [x.strip() for x in data.rstrip('\n').split(',')]
    need(len(fields) == 7 and len(data.splitlines()) == 1, 'ambiguous targeted nvidia-smi record')
    uuid, model, bdf, minor, driver, free, util = fields
    need(uuid == GPU_UUID and model == GPU_NAME and bdf.lower() in (GPU, '0000' + GPU) and
         minor == snap['gpu']['minor'] and driver == GPU_DRIVER and re.fullmatch(r'[0-9]+', free) and
         re.fullmatch(r'[0-9]+', util) and int(free) >= 1024 and int(util) <= 5, '5090 identity or idle threshold failed')
    apps = capture([*query, '--query-compute-apps=pid', fmt], run / f'{label}-compute.csv', deadline)
    need(not apps.strip(), f'5090 compute holders or ambiguous query: {apps!r}')


def holders(run, label, snap, deadline):
    index = snap['tt_index']
    tt_node = f'/dev/tenstorrent/{index}'
    gpu_node = f"/dev/nvidia{snap['gpu']['minor']}"
    checks = []

    def attempt(name, fn):
        started = now_us()
        try:
            fn()
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            checks.append({'check': name, 'started_us': started, 'error': str(exc), 'finished_us': now_us()})
        else:
            checks.append({'check': name, 'started_us': started, 'finished_us': now_us()})

    def kmd():
        pids = read_small(PROC / 'driver/tenstorrent' / index / 'pids')
        (run / f'{label}-kmd-holders.log').write_text(pids)
        need(not pids.strip(), 'P150a KMD reports holders')

    def fuser():
        dest = run / f'{label}-fuser.log'
        # fuser's only clean no-match is status 1, stdout and stderr both empty.
        found = capture(['fuser', '-v', tt_node, gpu_node, *snap['locks']], dest, deadline, permitted=(1,))
        need(not found, 'fuser output is not empty')

    def lslocks():
        data = capture(['lslocks', '--notruncate', '-n', '-o', 'PID,COMMAND,PATH'], run / f'{label}-lslocks.log', deadline)
        target = re.compile(rf'(?:{re.escape(tt_node)}|{re.escape(gpu_node)}|TT_UMD_LOCK\.[^/\s]*_{index}_PCIe|tt-drisc-seats)(?:\s|$)')
        need(not target.search(data), 'target/UMD lock holder found')

    attempt('tt-kmd', kmd)
    attempt('target-fuser', fuser)
    attempt('lslocks', lslocks)
    attempt('target-nvidia-smi', lambda: gpu_idle(run, label, snap, deadline))
    output(run / f'{label}-holder-checks.json', checks)
    need(all('error' not in item for item in checks), f'{label} holder/idle checks failed (see evidence)')
    need(read_small(SYS / 'class/tenstorrent' / f'tenstorrent!{index}/tt_aiclk').strip() == '800',
         'P150a AI clock is not idle at 800 MHz')


def journal_cmd(kernel=False, cursor=None):
    cmd = ['journalctl', '-b', '--all', '--no-pager', '-o', 'json']
    if kernel:
        cmd += ['-k', '--output-fields=MESSAGE,_TRANSPORT,_BOOT_ID']
    else:
        cmd += ['--output-fields=_TRANSPORT,_BOOT_ID']
    return cmd + (['--after-cursor=' + cursor] if cursor else [])


def classify_gpu(kernel, end):
    history, blockers = [], []
    for row in kernel:
        if row.seq < end.seq and row.message == GPU_MODULE_DIAGNOSTIC:
            history.append(('historical NVIDIA module signing/taint diagnostic; not a runtime assertion', row))
        elif GPU_FAULT.search(row.message) or (row.seq > end.seq and GPU_PATH_EVENT.search(row.message)):
            blockers.append(('NVIDIA fault or post-recovery 5090 path event', row))
    return history, blockers


def sample(health, case, dest, deadline, previous=None, exit_us=0, witness=None):
    dest.mkdir(mode=0o700)
    before = observe(health, case)
    output(dest / 'sysfs-before.json', before)
    kp, ip = dest / 'kernel.jsonl', dest / 'journal-index.jsonl'
    capture(journal_cmd(kernel=True), kp, deadline)
    capture(journal_cmd(), ip, deadline)
    after = observe(health, case)
    output(dest / 'sysfs-after.json', after)
    e = health.evidence
    kernel, index = e.load(kp, case['boot_id'], True), e.load(ip, case['boot_id'], False)
    target, end = health.recovery(case, kernel, index)
    history, blockers = health.classify(kernel, target, end)
    gpu_history, gpu_blockers = classify_gpu(kernel, end)
    history += gpu_history
    blockers += gpu_blockers
    output(dest / 'history.json', [{'reason': reason, **row.ref} for reason, row in history])
    output(dest / 'blockers.json', [{'reason': reason, **row.ref} for reason, row in blockers])
    health.check_coverage(kernel, index, end, now_us(), exit_us)
    need(not blockers, 'journal has unresolved blockers')
    same_health(before, after)
    if previous:
        prev_snap, prev_kernel, prev_index = previous
        same_health(prev_snap, before)
        verify_extension(prev_kernel, prev_index, kernel, index, witness)
    time_left(deadline)
    output(dest / 'summary.json', {'exit_us': exit_us, 'kernel_tail_us': kernel[-1].mono,
                                    'index_tail_us': index[-1].mono, 'quiet_us': kernel[-1].mono - end.mono,
                                    'index_tail_cursor': index[-1].cursor, 'historical_diagnostics': len(history)})
    return after, kernel, index


def verify_extension(pre_kernel, pre_index, kernel, index, witness):
    need(kernel[:len(pre_kernel)] == pre_kernel and index[:len(pre_index)] == pre_index,
         'journal is not an append-only extension of preflight')
    need(witness is not None and any(row == witness for row in index[len(pre_index):]),
         'passive exit-coverage witness is not in the full verified index')


def tail_witness(end, rows, exit_us, clock):
    if not rows:
        return None
    first = rows[0]
    need(first.seq == end.seq + 1 and first.seqid == end.seqid and first.boot == end.boot and
         first.mono >= end.mono and rows[-1].mono <= clock, 'cursor successor gap, boot, sequence or time mismatch')
    return next((row for row in rows if row.mono >= exit_us), None)


def wait_index(health, case, previous, run, exit_us):
    deadline = exit_us + WAIT_POST * US
    tail = previous[2][-1]
    for attempt in range(1, WAIT_POST * 2 + 2):
        time_left(deadline)
        dest = run / f'journal-wait-{attempt:02}.jsonl'
        data = capture(journal_cmd(cursor=tail.cursor), dest, deadline)
        rows = health.evidence.load(dest, case['boot_id'], False) if data else []
        result = tail_witness(tail, rows, exit_us, now_us())
        time_left(deadline)
        if result is not None:
            output(run / 'exit-coverage-witness.json', result.ref)
            return result
        time.sleep(min(1, time_left(deadline)))
    raise ValueError('no natural journal exit coverage within budget')


def make_sandbox(run, slots, snap):
    args = ['/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-user', '--disable-userns',
            '--unshare-pid', '--unshare-net', '--unshare-ipc', '--unshare-uts', '--cap-drop', 'ALL', '--clearenv', '--dev', '/dev',
            '--proc', '/proc', '--remount-ro', '/proc', '--ro-bind', '/sys', '/sys', '--ro-bind', '/usr', '/usr']
    for dst in ('/lib', '/lib64', '/bin', '/sbin'):
        args += ['--symlink', 'usr/lib' if dst.startswith('/lib') else 'usr/bin', dst]
    # No bind of host /, /run, /home, /dev/shm, /dev/dri, or /dev/nvidia-caps.
    for path in (Path('/etc/ld.so.cache'), TT, PY_BASE, SELF, *PROBE_FILES, ADAPTER):
        args += ['--ro-bind', str(path), str(path)]
    args += ['--ro-bind', str(slots), '/dev/shm']
    for node in snap['devices']:
        args += ['--dev-bind', node, node]
    for lock in snap['locks']:
        args += ['--bind', lock, lock]
    args += ['--remount-ro', '/dev', '--bind', str(run), str(run), '--bind', str(run / 'tmp'), '/tmp',
             '--remount-ro', '/', '--chdir', str(run)]
    env = {**HOST_ENV, 'HOME': str(run / 'home'), 'TMPDIR': str(run / 'tmp'), 'TMP': str(run / 'tmp'),
           'TEMP': str(run / 'tmp'), 'XDG_CACHE_HOME': str(run / 'cache'), 'XDG_CONFIG_HOME': str(run / 'config'),
           'XDG_DATA_HOME': str(run / 'data'), 'XDG_STATE_HOME': str(run / 'state'),
           'XDG_RUNTIME_DIR': str(run / 'runtime'), 'HOST_ECHO_WORKER': str(run), 'CUDA_VISIBLE_DEVICES': GPU_UUID,
           'CUDA_CACHE_PATH': str(run / 'cache/cuda'), 'TT_VISIBLE_DEVICES': TT_BDF,
           'TT_METAL_RUNTIME_ROOT': str(TT), 'TT_METAL_HOME': str(run), 'TT_METAL_CACHE': str(run / 'cache/tt-metal'),
           'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES': '0'}
    for key, value in env.items():
        args += ['--setenv', key, value]
    return args + [str(WORKER_PY), '-IBSu', '-X', 'pycache_prefix=/no-pycache', str(SELF), '_sandbox-worker',
                   json.dumps({'index': snap['tt_index'], 'devices': snap['devices'], 'locks': snap['locks'],
                               'tmp': metadata(run / 'tmp', stat.S_ISDIR)[:2]}, separators=(',', ':'))]


def mounts_ok(mounts, work, devices, locks):
    readonly = ('/', '/proc', '/sys', '/usr', '/dev', '/dev/shm', str(TT), str(PY_BASE), str(SELF), str(ADAPTER),
                '/etc/ld.so.cache', *map(str, PROBE_FILES))
    rw = (str(work), '/tmp', *devices, *locks)
    need(all('ro' in mounts.get(path, ()) for path in readonly), 'missing read-only sandbox bind')
    need(all('rw' in mounts.get(path, ()) for path in rw), 'missing writable private or exact shared bind')
    # /dev/pts and per-process /proc are infrastructure, not additional shared filesystems.
    need(all('rw' not in opts or path in (*rw, '/dev/pts', *BASIC_DEVICES) for path, opts in mounts.items()),
         'unexpected writable mount in worker')


def sandbox_guard(spec, work):
    need(work == OUT / 'authorized-once/run-physical' and os.environ.get('HOST_ECHO_WORKER') == str(work) and
         os.environ.get('TT_VISIBLE_DEVICES') == TT_BDF and os.environ.get('CUDA_VISIBLE_DEVICES') == GPU_UUID,
         'unexpected worker location or selectors')
    mounts = {}
    for line in (PROC / 'self/mountinfo').read_text().splitlines():
        parts = line.split()
        need(parts[4] not in mounts and '\\' not in parts[4], 'ambiguous mount namespace')
        mounts[parts[4]] = set(parts[5].split(','))
    mounts_ok(mounts, work, spec['devices'], spec['locks'])
    need(not (PROC / '1/root/dev/dri').exists() and not Path('/run').exists(), 'host broker or graphics path exposed')
    expected = set(spec['devices'])
    found = set()
    for path in DEV.rglob('*'):
        info = path.lstat()
        need(not stat.S_ISBLK(info.st_mode), f'block device exposed in sandbox: {path}')
        if stat.S_ISCHR(info.st_mode):
            if str(path) in BASIC_DEVICES:
                need((os.major(info.st_rdev), os.minor(info.st_rdev)) == BASIC_DEVICES[str(path)],
                     f'unexpected identity for sandbox infrastructure device: {path}')
            else:
                found.add(str(path))
    need(found == expected, 'unexpected or missing character nodes in private /dev')
    need({str(p) for p in (DEV / 'shm').iterdir()} == spec['locks'].keys(), 'unexpected objects in private /dev/shm')
    need([str(p) for p in (DEV / 'tenstorrent').iterdir()] == [f"/dev/tenstorrent/{spec['index']}"], 'non-singleton TT node tree')
    for name, info in spec['devices'].items():
        need(metadata(Path(name), stat.S_ISCHR) == info, f'bound node identity mismatch: {name}')
    for name, info in spec['locks'].items():
        need(metadata(Path(name), stat.S_ISREG) == info and info[4:] == [56, 1] and os.access(name, os.R_OK | os.W_OK),
             f'bound UMD lock identity/access mismatch: {name}')
    need(metadata(Path('/tmp'), stat.S_ISDIR)[:2] == spec['tmp'] == metadata(work / 'tmp', stat.S_ISDIR)[:2],
         'sandbox /tmp is not the private work directory')
    pci = (SYS / 'class/tenstorrent' / f"tenstorrent!{spec['index']}" / 'device').resolve(strict=True)
    need(pci == (SYS / 'bus/pci/devices' / TT_BDF).resolve(strict=True), 'worker TT BDF mismatch')
    with (work / 'tmp').joinpath('namespace-canary').open('x') as file:
        file.write('private tmp\n')
    need(Path('/tmp/namespace-canary').read_text() == 'private tmp\n', 'private /tmp canary mismatch')


def sandbox_worker(state):
    sandbox_guard(decode(state), Path.cwd())
    print('T029 sandbox guards passed', flush=True)
    # -S bypasses all venv .pth code; add exactly the pre-existing PyYAML package location.
    sys.path[:0] = [str(PROBE), str(PY_SITE)]
    harness = local_import(PROBE / 'host_echo.py')
    harness.SCRATCH = OUT / 'authorized-once'
    harness.worker(SimpleNamespace(adapter=ADAPTER, tt_bdf=TT_BDF, host_path=MODE, warmup=WARMUP, samples=SAMPLES))
    print('T029 candidate written after explicit CUDA and TT cleanup; awaiting process exit', flush=True)


def workload(command, run):
    with (run.parent / 'worker.log').open('x') as log:
        p = subprocess.Popen(command, cwd=run, env=HOST_ENV, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=file_limit)
        try:
            return p.wait(timeout=TERM + KILL_AFTER + 1)
        except BaseException:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait(timeout=2)
            raise


def validate_candidate(run, policy, index):
    sys.path.insert(0, str(PROBE))
    echo = local_import(PROBE / 'echo.py')
    candidate = run / 'candidate.json'
    fd = os.open(candidate, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(f.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 4 << 20,
             'missing or invalid worker candidate')
        obj = decode(f.read((4 << 20) + 1))
    log = (run.parent / 'worker.log').read_text(encoding='utf-8').splitlines()
    start = 'T029 sandbox guards passed'
    opened = f'CUDA {GPU}, TT {TT_BDF} logical ID 0; both contexts live'
    cleanup = 'T029 candidate written after explicit CUDA and TT cleanup; awaiting process exit'
    need(all(log.count(marker) == 1 for marker in (start, opened, cleanup)) and
         log.index(start) < log.index(opened) < log.index(cleanup), 'missing/out-of-order worker lifecycle evidence')
    policy.check_opening(log, index)
    allowed = ('using regular pages; pre-allocate hugepages', 'Unknown motherboard', 'No Physical Grouping Descriptor file found')
    for line in log:
        severity = RUNTIME_WARNING.search(line)
        need(not severity or (severity[1].lower() == 'warning' and any(w in line for w in allowed)),
             f'unexpected runtime diagnostic: {line}')
    expected = {'schema': 1, 'host_path': MODE, 'warmup_per_size': WARMUP, 'samples_per_size': SAMPLES,
                'tt_logical_id': 0, 'quantile_method': 'nearest_rank', 'sample_columns': list(echo.STAGES)}
    need(obj.keys() == expected.keys() | {'cuda_driver_api_version', 'sizes'} and
         all(type(obj[k]) is type(v) and obj[k] == v for k, v in expected.items()) and
         type(obj['cuda_driver_api_version']) is int and obj['cuda_driver_api_version'] > 0,
         'bad candidate header, selector or schema')
    need(type(obj['sizes']) is list and len(obj['sizes']) == len(echo.ROWS), 'wrong candidate size count')
    for m, rows in zip(obj['sizes'], echo.ROWS, strict=True):
        case = {'rows': rows, 'bytes_per_leg': rows * echo.ROW_BYTES, 'application_cpu_copy_calls': 0,
                'application_cpu_copy_bytes': 0, 'validated_trials': WARMUP + SAMPLES}
        need(m.keys() == case.keys() | {'samples_ns', 'quantiles_ns'} and
             all(type(m[k]) is int and m[k] == v for k, v in case.items()), 'invalid size metadata')
        raw = m['samples_ns']
        need(type(raw) is list and len(raw) == SAMPLES, 'incorrect measured count')
        for row in raw:
            need(type(row) is list and len(row) == len(echo.STAGES) and
                 all(type(number) is int and number >= 0 for number in row) and
                 row[1] == row[4] == row[6] == 0 and row[7] == sum(row[:6]) > 0, 'invalid echo timing row')
        want = {stage: echo.quantiles_ns(col) for stage, col in zip(echo.STAGES, zip(*raw))}
        need(json.dumps(m['quantiles_ns'], sort_keys=True) == json.dumps(want, sort_keys=True), 'quantiles do not match raw records')
    return obj


def publish(campaign, payload):
    # Same filesystem, no overwrite, only outside the writable worker mount.
    tmp = campaign / 'result.pending'
    output(tmp, payload)
    os.link(tmp, campaign / 'result.json', follow_symlinks=False)


def supervise(campaign, run, health, case, pre, command, seal, approval):
    status = None
    launch_error = None
    try:
        status = workload(command, run)
    except (Exception, KeyboardInterrupt) as exc:
        launch_error = repr(exc)
    exit_us = now_us()
    # Holder observations are first even for crash/timeout/missing candidate, before any
    # health sample, journal polling, or workload-status decision.
    holder_error = None
    try:
        holders(campaign, 'immediate', pre[0], exit_us + 12 * US)
    except (Exception, KeyboardInterrupt) as exc:
        holder_error = repr(exc)
    output(campaign / 'workload-exit.json', {'status': status, 'error': launch_error, 'marker_us': exit_us,
                                             'immediate_holder_error': holder_error})
    deadline = exit_us + TOTAL_POST * US
    immediate = observe(health, case)
    output(campaign / 'immediate-metadata.json', immediate)
    same_health(pre[0], immediate)
    need(holder_error is None, f'immediate postflight failed: {holder_error}')
    need(status == 0 and launch_error is None, f'workload did not exit cleanly: status={status}, {launch_error}')
    witness = wait_index(health, case, pre, campaign, exit_us)
    finish = sample(health, case, campaign / 'health-postflight', deadline, pre, exit_us, witness)
    holders(campaign, 'final', pre[0], deadline)
    same_health(finish[0], observe(health, case))
    candidate = validate_candidate(run, health.evidence.base, pre[0]['tt_index'])
    time_left(deadline)
    publish(campaign, {**candidate, 'status': 'validated_and_clean_exit', 'manifest_sha256': seal,
                       'approval': approval, 'cuda_bdf': GPU, 'cuda_uuid': GPU_UUID, 'tt_bdf': TT_BDF,
                       'tt_asic': TT_ASIC, 'exit_us': exit_us, 'exit_coverage_cursor': witness.cursor})


def launch(seal, approval):
    need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{2,127}', approval), 'invalid operator approval reference')
    campaign = OUT / 'authorized-once'
    campaign.mkdir(mode=0o700)  # Atomically consumes the only attempt, including preflight failure.
    try:
        verify(seal)
        health = local_import(POLICIES[0])
        case = health.read_json(CASE)
        need('exceptions' not in case, 'unapproved recovery exceptions')
        run, slots = campaign / 'run-physical', campaign / 'lock-slots'
        run.mkdir(mode=0o700)
        slots.mkdir(mode=0o700)
        for name in ('home', 'tmp', 'cache', 'config', 'data', 'state', 'runtime'):
            (run / name).mkdir(mode=0o700)
        output(campaign / 'approval.json', {'reference': approval, 'manifest_sha256': seal, 'idle_attested': True})
        snap = observe(health, case)
        for path in snap['locks']:
            (slots / Path(path).name).touch(exist_ok=False)
        command = ['/usr/bin/timeout', '--verbose', '--signal=TERM', f'--kill-after={KILL_AFTER}s', f'{TERM}s',
                   *make_sandbox(run, slots, snap)]
        (campaign / 'command.txt').write_text(shlex.join(command) + '\n')
        pre = sample(health, case, campaign / 'health-preflight', now_us() + 35 * US)
        same_health(snap, pre[0])
        deadline = now_us() + 12 * US
        procs = capture(['ps', '-eo', 'comm=,args='], campaign / 'preflight-processes.log', deadline)
        need(not re.search(r'^(?:bfp2_\S*|gate_multicore\S*)\s|^.*(?:run_gate_t02[5-8]\.sh|run_bfp2_t017\.sh)\s+--authorized',
                           procs, flags=re.M), 'another reviewed launcher or gate workload is present')
        holders(campaign, 'preflight', pre[0], deadline)
        same_health(pre[0], observe(health, case))
        health.need(now_us() - pre[1][-1].mono <= health.FRESH_US and now_us() - pre[2][-1].mono <= health.FRESH_US,
                    'journal preflight went stale before execution')
        supervise(campaign, run, health, case, pre, command, seal, approval)
    except BaseException as exc:
        output(campaign / 'failure.json', {'error': repr(exc), 'monotonic_us': now_us()})
        raise
    print(campaign / 'result.json')


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.flags.no_site, 'invoke with Python -IBS')
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if sys.argv[1:2] == ['_sandbox-worker']:
        need(len(sys.argv) == 3, 'bad internal worker invocation')
        sandbox_worker(sys.argv[2])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    off = sub.add_parser('verify', help='offline; verifies only the sealed local inputs')
    live = sub.add_parser('authorized-once', help='LIVE; requires separate operator approval and reservation')
    for p in (off, live):
        p.add_argument('--manifest-sha256', required=True)
    live.add_argument('--approval', required=True)
    live.add_argument('--confirmed-idle', action='store_true', required=True)
    args = parser.parse_args()
    cold_cache = OUT / '.no-bytecode-cache'
    need(not cold_cache.exists() and not cold_cache.is_symlink(), 'unexpected bytecode cache location')
    sys.pycache_prefix = str(cold_cache)
    verify(args.manifest_sha256)
    if args.action == 'verify':
        print('T029 offline manifest and checkout revisions verified; no device or mount checks')
        return
    need(os.getuid() != 0 and os.geteuid() == os.getuid(), 'run as the reserved lab user; do not use sudo')
    lock = os.open(OUT / 'launch.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def stop(signum, _frame):
            raise KeyboardInterrupt(f'signal {signum}')
        signal.signal(signal.SIGTERM, stop)
        launch(args.manifest_sha256, args.approval)
    finally:
        os.close(lock)


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        sys.exit(f'T029 refused or failed: {exc}')
