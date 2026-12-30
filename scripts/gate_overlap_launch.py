#!/usr/bin/env python3
"""T069 strict reader log/artifact validation with T061 reviewed passive policy."""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_m8_reviewed as reviewed

trusted = reviewed.gate.trusted
post = reviewed.gate.post
# Only deadlines change. All baseline history, classifiers and capture bindings remain T061.
WAIT_S, POST_S = 90, 105
post.WAIT_US = WAIT_S * post.health.US
post.POST_US = POST_S * post.health.US
need = trusted.need
BDF = trusted.BDF
DRAIN = 'gate overlap queue drained'
RELEASE = 'gate overlap mesh wrapper released'
ARRAY = re.compile(r'\b(\w+)\[64\]\s*=\s*\{([^}]+)\};')
ARMS = ('g4d4', 'g4d8', 'g8d8')
KERNELS = Path(__file__).resolve().parents[1] / 'probes/gate_overlap/kernels'
METRIC_NAMES = tuple(f'{arm} vs packed oracle' for arm in ARMS)
METRIC = re.compile(r'((?:g4d4|g4d8|g8d8) vs packed oracle) ' +
                    ' '.join(rf'{x}=({trusted.NUM})' for x in ('rel_l2', 'worst_row', 'max_abs')))
TIME = re.compile(r'(g4d4|g4d8|g8d8) first_ns=([1-9][0-9]*) warmups=10 samples=200 p50_ns=([1-9][0-9]*) p95_ns=([1-9][0-9]*) p99_ns=([1-9][0-9]*)')


def case(run):
    m = re.fullmatch(r'k(512|5120)-r([18])', run.name)
    need(m is not None, 'wrong case directory name')
    k, rows = map(int, m.groups())
    return k, rows, 1 if k == 512 else 72


def read_marker(phase, nt):
    return f'gate overlap {phase} readbacks complete bytes_per_arm={nt * 512}'


def pass_marker(phase):
    return f'gate overlap {phase} oracle PASS all-arms bit-parity=1 nonfinite=0 padding_nonzero=0'


def check_log(text, run):
    k, rows, nt = case(run)
    need(text.endswith('\n') and '\x00' not in text and '\r' not in text, 'truncated or corrupt device log')
    lines = text.split('\n')[:-1]
    for i, kind in enumerate(post.evidence.base.KINDS):
        need(len(lines) > i and re.fullmatch(rf'/dev/shm/TT_UMD_LOCK\.{kind}_1_PCIe same writable host device:inode=[0-9]+:[0-9]+', lines[i]),
             f'missing or misordered shared-lock proof: {kind}')
    need(len(lines) >= 8 and re.fullmatch(r'tmpfile succeeded: /tmp/#[0-9]+ \(deleted\)', lines[4]) and
         lines[5:7] == [trusted.MOUNT, trusted.CORE], 'missing or misordered mount/core proof')
    # load_fixture prints this one CPU cross-check only for full K, before discovery.
    start = 7
    if k == 5120:
        m = re.fullmatch(rf'independent T022 oracle cross-check max_abs=({trusted.NUM})', lines[start])
        need(m is not None and float(m[1]) <= 2e-5, 'missing or failed long-K CPU oracle cross-check')
        start += 1
    need(len(lines) > start and lines[start] == trusted.DISCOVERY, 'missing reserved discovery marker')
    descriptor = re.compile(rf'descriptor={re.escape(str(run / "tmp"))}/umd_[A-Za-z0-9]+/cluster_descriptor\.yaml logical=0 BDF={re.escape(BDF)} physical=1')
    grid = f'live grid verified: 11x10 (110 TENSIX; assigned={nt})'
    built = f'gate overlap workloads built K={k} rows={rows} M8 BFP2_B HiFi4 FP32 g4d4/g4d8/g8d8 group-pages=4/4/8 CB-pages=4/8/8'
    complete = f'gate overlap case complete K={k} rows={rows}'
    plain = [grid, built, DRAIN, trusted.CLOSE, RELEASE, complete]
    expected = ['open', 'dram-off', 'descriptor', grid, built]
    for phase in ('pre', 'post'):
        pair = [read_marker(phase, nt), pass_marker(phase)]
        plain += pair
        expected += [pair[0], *METRIC_NAMES, pair[1]]
    expected += [*(f'timing-{arm}' for arm in ARMS), DRAIN, trusted.CLOSE, RELEASE, complete,
                 'umd-closing', 'umd-closed', 'umd-destroying', 'umd-destroyed']
    cursor, pgd = 0, []
    result = dict(k=k, rows=rows, cores=nt, bdf=BDF, physical_index=1, metrics=[], timing={})
    for line in lines[start + 1:]:
        if pgd:
            need(re.fullmatch(pgd.pop(0), line) is not None, f'bad PGD diagnostic: {line}')
            continue
        event = None
        if descriptor.fullmatch(line):
            event = 'descriptor'
        elif line in plain:
            event = line
        elif m := METRIC.fullmatch(line):
            event = m[1]
            rel, worst, maxabs = map(float, m.groups()[1:])
            need((rows != 1 or rel == worst) and 0 <= rel <= worst <= .01 and 0 <= maxabs <= .125, 'gate metric out of bounds')
            result['metrics'].append(dict(name=event, rel_l2=rel, worst_row=worst, max_abs=maxabs))
        elif m := TIME.fullmatch(line):
            arm = m[1]
            first, p50, p95, p99 = map(int, m.groups()[1:])
            need(p50 <= p95 <= p99, 'timing percentiles out of order')
            event = f'timing-{arm}'
            result['timing'][arm] = dict(first_ns=first, p50_ns=p50, p95_ns=p95, p99_ns=p99, warmups=10, samples=200)
        elif m := trusted.RUNTIME.fullmatch(line):
            level, category, message = m.groups()
            part = re.fullmatch(r'(.*) \(([\w.-]+):[0-9]+\)', message)
            msg, src = part.groups() if part else (message, None)
            if 'Opening local chip ids/' in msg or any(msg.startswith(x) for x in ('Closing devices in cluster', 'Cluster destructor')):
                need((level, category, src) == ('info', 'UMD', 'cluster.cpp') and msg in trusted.UMD,
                     f'unexpected UMD identity or teardown: {line}')
                event = trusted.UMD[msg]
            elif 'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES' in message:
                need((level, category, src, msg) == ('info', 'Metal', 'metal_env.cpp', trusted.DRAM), 'wrong DRAM mode')
                event = 'dram-off'
            elif level == 'warning':
                if category == 'Fabric' and message == 'No Physical Grouping Descriptor file found; mapping without a PGD. Searched:':
                    path = run / 'tests/tt_metal/tt_fabric/physical_groupings/default_physical_grouping_descriptor.textproto'
                    pgd = [re.escape(f'  - {path}'), 'TT_CLUSTER_NAME not set', r' \(physical_grouping_descriptor_core\.cpp:[0-9]+\)']
                else:
                    need((category == 'UMD' and src == 'silicon_sysmem_manager.cpp' and re.fullmatch(
                         r'Sysmem \(0x[0-9a-f]+ bytes\) using regular pages; pre-allocate hugepages for better DMA performance \(e\.g\. 1 × 1GB or 512 × 2MB; on AArch64 also 2 × 512MB\)\.', msg)) or
                         (category == 'Always' and src == 'physical_system_discovery.cpp' and re.fullmatch(
                         r"Unknown motherboard '[^']+' for chip_id=0 \(bus_id=0x19\) — falling back to bus_id as tray_id\. Add this motherboard and its bus IDs to mobo_to_bus_ids in physical_system_discovery\.cpp\.", msg)),
                         f'unexpected runtime warning: {line}')
            else:
                need(level in ('info', 'debug', 'trace') and src is not None, f'unexpected runtime diagnostic: {line}')
        else:
            need('descriptor' in expected[:cursor] and read_marker('pre', nt) not in expected[:cursor] and
                 any(p.fullmatch(line) for p in trusted.JIT), f'unexpected device line: {line}')
        if event is not None:
            need(cursor < len(expected) and event == expected[cursor], f'duplicated, missing or misordered milestone: {line}')
            cursor += 1
    need(cursor == len(expected) and not pgd, f'incomplete device log; next {expected[cursor:cursor+1]}')
    return result


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def artifacts(run):
    _, rows, nt = case(run)
    hashes = {}
    baseline = None
    for phase in ('pre', 'post'):
        for arm in ARMS:
            name = f'{phase}-{arm}.bf16'
            p = run / name
            need(not p.is_symlink() and p.is_file() and p.stat().st_size == nt * 512, f'bad raw readback: {name}')
            raw = p.read_bytes()
            # Independent face-order test and exact cross-arm, pre/post parity.
            words = tuple(w for (w,) in struct.iter_unpack('<H', raw))
            for i, word in enumerate(words):
                r = (i // 16) % 8
                need(word & 0x7f80 != 0x7f80 and (r < rows or word & 0x7fff == 0), f'bad raw nonfinite/padding: {name}')
            if baseline is None:
                baseline = words
            else:
                need(words == baseline, f'raw peer parity mismatch: {name}')
            hashes[name] = hashlib.sha256(raw).hexdigest()
    trace = run / 'paired-ns.csv'
    parsed = run / 'parsed-metrics.json'
    need(trace.is_file() and not trace.is_symlink() and trace.stat().st_size < 32768, 'bad paired trace')
    records = trace.read_text().splitlines()
    need(len(records) == 201 and records[0] == 'trial,g4d4,g4d8,g8d8', 'wrong sample count or paired trace header')
    stats = json.loads(parsed.read_text())['timing']
    samples = {a: [] for a in ARMS}
    for i, row in enumerate(records[1:]):
        m = re.fullmatch(r'([0-9]+),([1-9][0-9]*),([1-9][0-9]*),([1-9][0-9]*)', row)
        need(m is not None and m[1] == str(i), 'invalid paired timing or sequence')
        for arm, v in zip(ARMS, m.groups()[1:]):
            samples[arm].append(int(v))
    for arm in ARMS:
        ordered = sorted(samples[arm])
        need(all(ordered[i] == stats[arm][key] for i, key in ((99,'p50_ns'),(189,'p95_ns'),(197,'p99_ns'))),
             'paired timings do not reproduce percentiles')
    hashes[trace.name] = digest(trace)
    root = run / 'cache/tt-metal'
    need(root.resolve() == root and root.is_dir(), 'missing/noncanonical JIT cache')
    variants = {}
    for arm in ARMS:
        for role in ('reader','compute'):
            kernel = f'{role}_{arm}'
            folders = list(root.glob(f'*/kernels/{kernel}/*'))
            need(len(folders) == 1 and folders[0].is_dir(), f'missing/duplicate JIT variant: {kernel}')
            p = folders[0]
            source_line = f'#include "{KERNELS / (kernel + ".cpp")}"'
            if role == 'compute':
                need(reviewed.gate.layout(p/'chlkc_descriptors.h') == 8, f'{kernel}: expected M8 geometry')
                wrappers = [(f'chlkc_{stage}.cpp', f'trisc{n}/trisc{n}.elf') for n, stage in enumerate(('unpack','math','pack'))]
            else:
                wrappers = [('kernel_includes.hpp','ncrisc/ncrisc.elf')]
            for wrapper, obj in wrappers:
                need(source_line in (p/wrapper).read_text().splitlines(), f'JIT wrapper points at wrong arm: {p/wrapper}')
                entry = p/obj
                need(not entry.is_symlink() and entry.is_file() and entry.stat().st_size > 0, f'missing JIT artifact: {entry}')
            variants[kernel] = str(p.relative_to(run))
    inventory = {}
    for path in sorted(root.rglob('*')):
        need(not path.is_symlink(), f'symlink in runtime JIT cache: {path}')
        if path.is_dir():
            continue
        need(path.is_file() and len(inventory) < 8192 and path.stat().st_size <= 64*1024*1024, f'unexpected JIT artifact: {path}')
        inventory[str(path.relative_to(run))] = digest(path)
    writers = [p for p in inventory if re.search(r'/kernels/writer/[^/]+/brisc/brisc\.elf$',p)]
    need(1 <= len(writers) <= 3, 'missing/excess runtime JIT writer ELFs')
    return dict(variants=variants, readback_sha256=hashes, jit_sha256=inventory)


def postflight(case, run, marker):
    try:
        post.journal_postflight(case, run, marker)
    except ValueError as e:
        if str(e) == 'no natural journal coverage within 30s of process exit':
            raise ValueError(f'no natural journal coverage within {WAIT_S}s of process exit') from e
        raise
    except TimeoutError as e:
        if str(e) == '45s postflight deadline reached':
            raise TimeoutError(f'{POST_S}s postflight deadline reached') from e
        raise


def main(args):
    if len(args) == 2 and args[0] == 'log':
        log = Path(args[1]).absolute()
        need(not log.is_symlink() and 0 < log.stat().st_size <= 2*1024*1024, 'bad device log size/path')
        print(json.dumps(check_log(log.read_text(encoding='utf-8', newline=''), log.parent), indent=2))
    elif len(args) == 2 and args[0] == 'artifacts':
        print(json.dumps(artifacts(Path(args[1]).absolute()), indent=2))
    elif len(args) == 3 and args[0] == 'immediate':
        post.immediate(post.health.read_json(Path(args[1])), Path(args[2]))
    elif len(args) == 4 and args[0] == 'postflight':
        postflight(post.health.read_json(Path(args[1])), Path(args[2]), post.evidence.decimal(args[3]))
    else:
        raise ValueError('usage: gate_overlap_launch.py {log FILE | artifacts RUN | immediate CASE RUN | postflight CASE RUN EXIT_US}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, IndexError) as e:
        sys.exit(f'gate overlap refused: {e}')
