"""T035 standalone one-shot supervisor. Default/file verification never touches hardware."""
import argparse
from dataclasses import astuple, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # Explicit same-directory import under python -I.
from worker import BDF, NAME, ROOT, SIZES, UUID, node, pattern, require
SCRATCH = HERE.parents[1] / '.scratch/cuda-health'
BOOT = 'da683e8679ba4b3e804277ab483460b4'
DRIVER = '620.85.02'
STANDALONE = 'CUDA diagnostic only; NVIDIA assertions unresolved; not echo clearance'
SEC = 1_000_000
LIMIT = 64 * 1024 * 1024
JOURNAL = ['/usr/bin/journalctl', '-b', '--all', '--no-pager', '-o', 'json']
AER_DEV = {'aer_dev_correctable': 'TOTAL_ERR_COR', 'aer_dev_nonfatal': 'TOTAL_ERR_NONFATAL',
           'aer_dev_fatal': 'TOTAL_ERR_FATAL'}
AER_ROOT = ('aer_rootport_total_err_cor', 'aer_rootport_total_err_nonfatal', 'aer_rootport_total_err_fatal')
FAULT = re.compile(
    r'NVRM:|\bXid(?=\s*\()|nvAssert|mem_mapper\.c|RmInitAdapter|fallen off the bus|'
    r'AER:|DPC:|PCIe Bus Error|\b(?:EDR|DMAR|IOMMU|AMD-Vi)\b.*(?:fault|error)|'
    r'(?:nvidia|\buvm\b).*(?:fail|error|fault|timeout|timed out|reset|suspend|resume|recover|unload|unbind|lost|remov|\bXid\b)|'
    r'(?:0000:01:00\.[01]|0000:00:01\.1).*(?:power|link|reset|recover|disabled|unbind|remov)|'
    r'PM:.*(?:suspend|hibernat|resume|waking)|ACPI:.*(?:sleep state|suspend|resume)|'
    r'(?:callbacks|messages|records|events)\s+(?:suppressed|dropped|missed|lost)|'
    r'(?:dropped|missed|lost|suppressed)\s+\d+\s+(?:kernel\s+)?(?:messages|records|events)|'
    r'kauditd hold queue overflow', re.I)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('ascii')


def json_strict(text):
    def pairs(items):
        d = dict(items)
        require(len(d) == len(items), 'duplicate JSON field')
        return d
    return json.loads(text, object_pairs_hook=pairs)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def output(path, value):
    with path.open('xb') as stream:
        stream.write(canonical(value) + b'\n')


def now():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC) // 1000


def sleep_offset():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1000 - now()


def left(deadline):
    t = (deadline - now()) / SEC
    require(t > 0, 'deadline exceeded')
    return t


def tiny(path):
    with Path(path).open(encoding='ascii') as stream:
        s = stream.read(65537)
    require(len(s) <= 65536, f'oversized metadata: {path}')
    return s


@dataclass(frozen=True)
class Row:
    cursor: str
    boot: str
    seqid: str
    seq: int
    mono: int
    real: int
    transport: str
    message: str | None

    def key(self):
        return astuple(self)[:-1]


def rows(text, kernel=False, archived=False):
    result = []
    for line in text.splitlines():
        x = json_strict(line)
        metadata = ('__CURSOR', '_BOOT_ID', '__SEQNUM_ID', '__SEQNUM', '__MONOTONIC_TIMESTAMP', '__REALTIME_TIMESTAMP')
        require(isinstance(x, dict) and all(isinstance(x.get(k), str) for k in metadata) and
                all(re.fullmatch(r'[0-9]+', x[k]) for k in metadata[3:]), 'invalid journal metadata')
        cursor, boot, seqid = (x[k] for k in metadata[:3])
        seq, mono, real = (int(x[k]) for k in metadata[3:])
        ref = re.fullmatch(r's=([0-9a-f]{32});i=([0-9a-f]+);b=([0-9a-f]{32});m=([0-9a-f]+);t=([0-9a-f]+);x=[0-9a-f]+', cursor)
        require(ref and boot == BOOT == ref[3] and seqid == ref[1] and (seq, mono, real) ==
                tuple(int(ref[j], 16) for j in (2, 4, 5)), 'invalid boot/cursor/sequence/timestamps')
        transport = ('kernel' if archived and kernel else x.get('_TRANSPORT'))
        require(isinstance(transport, str) and transport and (not kernel or transport == 'kernel'), 'invalid transport')
        message = x.get('MESSAGE') if kernel else None
        if not isinstance(message, str) and kernel:
            require(isinstance(message, list) and all(type(b) is int and 0 <= b < 256 for b in message),
                    'missing or unexpected kernel MESSAGE')
            message = bytes(message).decode('utf-8', errors='surrogateescape')
        if result:
            next_seq(result[-1], seqid, seq, mono, kernel)
        result.append(Row(cursor, boot, seqid, seq, mono, real, transport, message))
    return result


def next_seq(old, seqid, seq, mono, sparse=False):
    require(old.seqid == seqid and mono >= old.mono and
            (seq > old.seq if sparse else seq == old.seq + 1), 'journal gap/source/time mismatch')


def digest_rows(records):
    h = hashlib.sha256()
    for r in records:
        h.update(canonical(astuple(r)) + b'\n')
    return h.hexdigest()


def new_faults(records):
    for r in records:
        require(not FAULT.search(r.message), f'new fault/transition/loss: {r.cursor}: {r.message!r}')


def coverage(kernel, index, baseline, clock, previous=None, witness=None):
    require(kernel and index and index[-1].mono <= clock and clock - index[-1].mono <= 60 * SEC,
            'missing, future or stale journal coverage')
    require([r.key() for r in kernel] == [r.key() for r in index if r.transport == 'kernel'],
            'independent kernel/index coverage mismatch (including capture race)')
    kn, ks = baseline['kernel']
    ix, ids = baseline['index']
    require(len(kernel) >= kn and digest_rows(kernel[:kn]) == ks and
            len(index) >= ix and digest_rows(index[:ix]) == ids, 'retained journal evidence missing or changed')
    new_faults(kernel[kn:])
    if previous:
        p_kernel, p_index = previous
        require(kernel[:len(p_kernel)] == p_kernel and index[:len(p_index)] == p_index and
                witness in index[len(p_index):], 'postflight loss, mutation or absent witness')
    return kernel, index


def witness_after(old, tail, cutoff, clock):
    if not tail:
        return None
    first = tail[0]
    next_seq(old, first.seqid, first.seq, first.mono)
    require(tail[-1].mono <= clock, 'future journal witness')
    return next((r for r in tail if r.mono >= cutoff), None)


def identity():
    require(tiny('/proc/sys/kernel/random/boot_id').strip().replace('-', '') == BOOT, 'different boot; do not infer recovery')
    version = tiny('/proc/driver/nvidia/version')
    require(re.search(r'\bOpen Kernel Module\b[^\n]*\b' + re.escape(DRIVER) + r'\b', version), 'KMD version differs')
    pci = Path('/sys/bus/pci/devices') / BDF
    resolved = pci.resolve(strict=True)
    require(resolved.parts[-2:] == (ROOT, BDF) and (pci / 'driver').resolve(strict=True).name == 'nvidia' and
            tiny(pci / 'vendor').strip() == '0x10de' and tiny(pci / 'device').strip() == '0x2b85', 'PCI identity differs')
    fields = {}
    for line in tiny(f'/proc/driver/nvidia/gpus/{BDF}/information').splitlines():
        key, sep, value = line.partition(':')
        require(key and sep and key not in fields, 'ambiguous KMD identity')
        fields[key] = value.strip()
    minor = fields.get('Device Minor', '')
    require(fields.get('GPU UUID') == UUID and fields.get('Bus Location', '').lower() == BDF and
            fields.get('Model') == NAME and re.fullmatch(r'(?:0|[1-9][0-9]{0,2})', minor) and int(minor) < 255,
            'KMD UUID/BDF/model/minor differs')
    majors = {}
    for m in re.finditer(r'^\s*([0-9]+)\s+(nvidia-frontend|nvidia-uvm)$',
                         tiny('/proc/devices').split('Block devices:')[0], re.M):
        require(m[2] not in majors, 'ambiguous NVIDIA majors')
        majors[m[2]] = int(m[1])
    require(len(majors) == 2 and len(set(majors.values())) == 2, 'existing NVIDIA frontend/UVM required')
    nodes = {}
    for key, major, num in ((f'nvidia{minor}', majors['nvidia-frontend'], int(minor)),
                           ('nvidiactl', majors['nvidia-frontend'], 255), ('nvidia-uvm', majors['nvidia-uvm'], 0)):
        nodes[key] = node(Path('/dev') / key)
        require(nodes[key][2:] == [major, num], f'wrong major/minor for {key}')
    return {'pci': str(resolved), 'kmd': version, 'minor': minor, 'nodes': nodes}


def aer_device(text, total):
    counters = {}
    for line in text.splitlines():
        m = re.fullmatch(r'([A-Za-z0-9_ :/()-]+?)\s+([0-9]+)', line)
        require(m and m[1] not in counters, 'malformed AER counters')
        counters[m[1]] = int(m[2])
    require(total in counters and not any(counters.values()), 'unavailable/nonzero device AER')
    return counters


def links():
    snap = {}
    base = Path('/sys/bus/pci/devices')
    for bdf in (ROOT, BDF):
        p = base / bdf
        cap = {k: tiny(p / k).strip() for k in ('max_link_speed', 'current_link_speed', 'max_link_width',
                                               'current_link_width', 'power_state', 'power/runtime_status')}
        require(cap['max_link_speed'] == '32.0 GT/s PCIe' and
                cap['current_link_speed'] in {f'{v} GT/s PCIe' for v in ('2.5', '5.0', '8.0', '16.0', '32.0')}
                and cap['max_link_width'] == cap['current_link_width'] == '16' and cap['power_state'] == 'D0'
                and cap['power/runtime_status'] == 'active', f'bad power/link profile on {bdf}')
        cap.update({k: aer_device(tiny(p / k), total) for k, total in AER_DEV.items()})
        if bdf == ROOT:
            for k in AER_ROOT:
                value = tiny(p / k).strip()
                require(value == '0', f'unavailable/nonzero root AER: {k}')
                cap[k] = 0
        snap[bdf] = cap
    return snap


def same_links(a, b):
    def fixed(m):
        return {bdf: {k: v for k, v in fields.items() if k != 'current_link_speed'} for bdf, fields in m.items()}
    require(fixed(a) == fixed(b), 'GPU power/link/counters changed beyond valid speed variation')


def sandbox(run, devices, argv):
    cmd = ['/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-user', '--disable-userns',
           '--unshare-pid', '--unshare-net', '--unshare-ipc', '--unshare-uts', '--cap-drop', 'ALL', '--clearenv',
           '--dev', '/dev', '--proc', '/proc', '--remount-ro', '/proc', '--ro-bind', '/usr', '/usr',
           '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--symlink', 'usr/bin', '/bin',
           '--ro-bind', '/sys', '/sys', '--ro-bind', '/etc/ld.so.cache', '/etc/ld.so.cache',
           '--ro-bind', str(HERE / 'worker.py'), '/worker.py', '--bind', str(run / 'tmp'), '/tmp']
    for name in devices:
        path = '/dev/' + name
        cmd += ['--dev-bind', path, path]
    for k, v in {'CUDA_VISIBLE_DEVICES': UUID, 'CUDA_CACHE_DISABLE': '1', 'CUDA_CACHE_PATH': '/tmp',
                 'HOME': '/tmp', 'TMPDIR': '/tmp', 'TMP': '/tmp', 'TEMP': '/tmp', 'XDG_CACHE_HOME': '/tmp',
                 'XDG_CONFIG_HOME': '/tmp', 'XDG_STATE_HOME': '/tmp', 'LC_ALL': 'C', 'PATH': '/usr/bin'}.items():
        cmd += ['--setenv', k, v]
    return cmd + ['--remount-ro', '/dev', '--remount-ro', '/', '--chdir', '/tmp', '--'] + argv


def idle(data, compute, minor):
    columns = [x.strip() for x in data.strip().split(',')]
    require(len(data.splitlines()) == 1 and len(columns) == 7, 'ambiguous targeted NVML result')
    uuid, model, bus, number, driver, free, util = columns
    require(uuid == UUID and model == NAME and bus.lower() in (BDF, '0000' + BDF) and number == minor and
            driver == DRIVER and re.fullmatch(r'[0-9]+', free) and int(free) >= 1024 and
            re.fullmatch(r'[0-9]+', util) and int(util) <= 5, 'target NVML identity/idle failed')
    require(not compute.strip(), 'target NVML reports compute holders or unknown status')


class Guard:
    def __init__(self, run, baseline):
        self.run, self.baseline = run, baseline
        self.offset = sleep_offset()
        self.env = {'PATH': '/usr/bin', 'LC_ALL': 'C', 'HOME': str(run / 'tmp'), 'TMPDIR': str(run / 'tmp')}

    def capture(self, label, argv, deadline, status=0, limit=8):
        out, err = (self.run / f'{label}.{suffix}' for suffix in ('stdout', 'stderr'))
        with out.open('xb') as stdout, err.open('xb') as stderr:
            p = subprocess.run(argv, env=self.env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                               timeout=min(limit, left(deadline)), check=False)
        left(deadline)
        require(p.returncode == status and err.stat().st_size == 0 and out.stat().st_size < LIMIT,
                f'{label} status={p.returncode}, stderr or output-limit failure; see logs')
        return out.read_text(encoding='utf-8')

    def epoch(self):
        require(abs(sleep_offset() - self.offset) < 500_000, 'system suspend/clock discontinuity')

    def metadata(self, label):
        self.epoch()
        snap = identity(), links()
        output(self.run / f'{label}-metadata.json', snap)
        return snap

    def holders(self, label, snap, deadline):
        dev, _ = snap
        path = f"/dev/nvidia{dev['minor']}"
        require(all(node(Path('/dev') / k) == v for k, v in dev['nodes'].items()), 'target binds changed before holder check')
        require(not self.capture(label + '-fuser-before', ['/usr/bin/fuser', '-v', path], deadline, 1, 4),
                'target NVIDIA node holder or ambiguous fuser output')
        cmd = ['/usr/bin/nvidia-smi', '-i', BDF, '--format=csv,noheader,nounits']
        def query(name, opt):
            return self.capture(f'{label}-{name}', sandbox(self.run, dev['nodes'], cmd + [opt]), deadline, limit=4)
        data = query('nvml', '--query-gpu=uuid,name,pci.bus_id,minor_number,driver_version,memory.free,utilization.gpu')
        compute = query('compute', '--query-compute-apps=pid')
        idle(data, compute, dev['minor'])
        require(not self.capture(label + '-fuser-after', ['/usr/bin/fuser', '-v', path], deadline, 1, 4),
                'target holder appeared during idle checks')

    def journal(self, label, deadline, kernel=False, cursor=None):
        cmd = JOURNAL + (['-k', '--output-fields=MESSAGE,_TRANSPORT,_BOOT_ID'] if kernel else
                         ['--output-fields=_TRANSPORT,_BOOT_ID'])
        if cursor:
            cmd += ['--after-cursor=' + cursor]
        return rows(self.capture(label, cmd, deadline), kernel)

    def sample(self, label, deadline, previous=None, witness=None):
        k = self.journal(label + '-kernel', deadline, kernel=True)
        i = self.journal(label + '-index', deadline)
        return coverage(k, i, self.baseline, now(), previous, witness)

    def work(self, snap, pre):
        dev, _ = snap
        spec = canonical(dev['nodes']).decode('ascii')
        cmd = ['/usr/bin/timeout', '--kill-after=2s', '20s', *sandbox(self.run, dev['nodes'],
               ['/usr/bin/python3', '-IBSu', '/worker.py', spec])]
        deadline = now() + 23 * SEC
        with (self.run / 'worker.stdout').open('xb') as out, (self.run / 'worker.stderr').open('xb') as err:
            p = subprocess.Popen(cmd, env=self.env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 start_new_session=True)
            try:
                last = pre[-1]
                for i in range(24):
                    try:
                        return p.wait(timeout=min(1, left(deadline)))
                    except subprocess.TimeoutExpired:
                        self.epoch()
                        k = self.journal(f'active-{i}', deadline, True, last.cursor)
                        if k:
                            next_seq(last, k[0].seqid, k[0].seq, k[0].mono, sparse=True)
                            require(k[-1].mono <= now(), 'future active journal tail')
                            new_faults(k)
                            last = k[-1]
                raise ValueError('active monitoring budget exhausted')
            finally:
                if p.poll() is None:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    p.wait(timeout=2)

    def wait_witness(self, after, deadline, exit_us, cutoff):
        stop = min(deadline, exit_us + 30 * SEC)
        for i in range(31):
            tail = self.journal(f'witness-{i}', stop, cursor=after.cursor)
            found = witness_after(after, tail, cutoff, now())
            left(stop)
            if found:
                return found
            self.epoch()
            time.sleep(min(1, left(stop)))
        raise ValueError('no natural post-exit witness')


def unchanged(a, b):
    require(a[0] == b[0], 'target identity or binding changed')
    same_links(a[1], b[1])


def validate_worker(text):
    expected = {'uuid': UUID, 'bdf': BDF, 'clean_close': True,
                'copies': [{'bytes': n, 'readback_sha256': sha(pattern(n))} for n in SIZES]}
    parsed = json_strict(text)
    require(canonical(parsed) == canonical(expected), 'invalid CUDA worker proof')
    return parsed


def supervise(g, approval, seal):
    run = g.run
    pre_deadline = now() + 35 * SEC
    snap = g.metadata('pre-initial')
    g.holders('pre', snap, pre_deadline)
    pre = g.sample('pre', pre_deadline)
    unchanged(snap, g.metadata('pre-final'))
    left(pre_deadline)
    try:
        status = g.work(snap, pre[0])
    except (ValueError, OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        status = str(exc)
    exit_us = now()
    deadline = exit_us + 45 * SEC
    immediate_errors = []
    # Check original exact target first, including after timeout, crash or monitor failure.
    for check in (lambda: g.holders('immediate', snap, min(deadline, exit_us + 12 * SEC)),
                  lambda: unchanged(snap, g.metadata('immediate'))):
        try:
            check()
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            immediate_errors.append(str(exc))
    output(run / 'worker-exit.json', {'status': status, 'exit_monotonic_us': exit_us,
                                     'immediate_errors': immediate_errors})
    require(not immediate_errors and status == 0 and not tiny(run / 'worker.stderr'),
            'CUDA worker, active monitor or immediate checks failed')
    proof = validate_worker(tiny(run / 'worker.stdout'))
    g.holders('final', snap, deadline)
    unchanged(snap, g.metadata('final'))
    cutoff = now()
    witness = g.wait_witness(pre[1][-1], deadline, exit_us, cutoff)
    post = g.sample('post', deadline, pre, witness)
    unchanged(snap, g.metadata('post-capture'))
    left(deadline)
    payload = {'scope': STANDALONE, 'approval': approval, 'seal': seal, 'boot': BOOT, 'driver': DRIVER,
               'cuda': proof, 'historical_unresolved': g.baseline['historical_unresolved'],
               'pre_cursor': pre[1][-1].cursor, 'exit_monotonic_us': exit_us, 'witness': astuple(witness),
               'final_journal_cursor': post[1][-1].cursor}
    pending = run / 'diagnostic.pending'
    output(pending, payload)
    left(deadline)
    os.link(pending, run / 'diagnostic.json')  # Atomic, non-overwriting; never exposed to worker.


def inputs():
    return {name: sha((HERE / name).read_bytes()) for name in ('guard.py', 'worker.py', 'baseline.json')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    sub.add_parser('verify', help='file-only print of source/evidence digests')
    launch = sub.add_parser('authorized-once')
    launch.add_argument('--seal', required=True)
    launch.add_argument('--approval', required=True)
    launch.add_argument('--reserved-idle-no-sleep-complete-visibility', action='store_true', required=True)
    args = parser.parse_args()
    source = inputs()
    seal = sha(canonical(source))
    if args.mode == 'verify':
        print(canonical({'scope': STANDALONE, 'files': source, 'seal': seal}).decode('ascii'))
        return
    require(args.seal == seal and re.fullmatch(r'[A-Za-z0-9._:/-]{3,160}', args.approval),
            'reviewed seal and operator reference required')
    baseline = json_strict(tiny(HERE / 'baseline.json'))
    require(baseline['boot'] == BOOT, 'wrong baseline boot')
    require(SCRATCH.is_dir() and SCRATCH.resolve() == SCRATCH, 'scratch path missing or redirected')
    os.umask(0o077)
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    bounds = [x for x in (soft, hard, LIMIT) if x != resource.RLIM_INFINITY]
    resource.setrlimit(resource.RLIMIT_FSIZE, (min(bounds), hard))
    run = SCRATCH / 'authorized-once'
    run.mkdir(mode=0o700)  # Consumed even when metadata/health preflight fails.
    (run / 'tmp').mkdir(mode=0o700)
    output(run / 'approved-inputs.json', {'files': source, 'seal': seal, 'reference': args.approval, 'scope': STANDALONE})
    supervise(Guard(run, baseline), args.approval, seal)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print(f'T035 diagnostic not published: {e}', file=sys.stderr)
        sys.exit(1)
