#!/usr/bin/env python3
"""Parser tests against archived diagnostic envelopes, with synthetic T060 events/artifacts."""
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_m8_launch as g

LAB = Path(__file__).resolve().parents[1]
OUT = LAB / '.scratch/T060'
ORIG = LAB / '.scratch/expert-bench-launch/authorized-benchmark/r1'
NUMS = ' rel_l2=0.001 worst_row=0.001 max_abs=0.01\n'


def must_fail(fn, label):
    try:
        fn()
    except (OSError, ValueError, RuntimeError, KeyError, IndexError):
        return
    raise AssertionError(f'negative accepted: {label}')


def logs():
    archived = (ORIG / 'device.log').read_text()
    head = archived.split(g.trusted.GRID + '\n')[0]
    assert 'expert:' not in head
    tail = archived.split(g.trusted.RELEASE + '\n')[1]
    tail = tail[tail.index('2026-'):]
    positives = negatives = 0
    for k, nt in ((32,1),(5120,72)):
        for r in (1,2,4,8):
            run = OUT / 'mock' / f'k{k}-r{r}'
            text = head.replace(str(ORIG), str(run))
            if k == 5120:
                text = text.replace(g.trusted.DISCOVERY + '\n', 'independent T022 oracle cross-check max_abs=9e-07\n' + g.trusted.DISCOVERY + '\n')
            text += f'live grid verified: 11x10 (110 TENSIX; assigned={nt})\n'
            text += f'M8 gate workloads built: K={k} rows={r} M32/M8 BFP2_B HiFi4 FP32 two-read-barriers\n'
            for phase in ('pre','post'):
                text += g.read_marker(phase, nt) + '\n' + ''.join(label + NUMS for label in g.METRIC_NAMES) + g.pass_marker(phase) + '\n'
            text += 'M32 first_ns=5000 warmups=10 samples=200 p50_ns=100 p95_ns=200 p99_ns=300\n'
            text += 'M8 first_ns=4000 warmups=10 samples=200 p50_ns=90 p95_ns=150 p99_ns=190\n'
            text += f'{g.DRAIN}\n{g.trusted.CLOSE}\n{g.RELEASE}\nM8 gate case complete K={k} rows={r}\n'
            text += tail.replace(str(ORIG), str(run))
            result = g.check_log(text, run)
            assert result['timing'][8]['p50_ns'] == 90 and result['cores'] == nt and len(result['metrics']) == 6
            positives += 1
            edits = [
                (g.read_marker('pre',nt), g.read_marker('pre',nt).replace('M8_bytes=', 'M8_bytes=1')),
                (g.pass_marker('pre'), g.pass_marker('pre').replace('padding_nonzero=0','padding_nonzero=1')),
                (g.pass_marker('post')+'\n',''), ('M8 vs M32', 'M32 vs packed oracle'),
                ('rel_l2=0.001', 'rel_l2=NaN'), ('worst_row=0.001','worst_row=0.1'), ('max_abs=0.01','max_abs=1'),
                ('samples=200','samples=199'), ('p99_ns=190','p99_ns=100'), ('physical=1','physical=0'),
                ('assigned='+str(nt),'assigned=2'), (g.trusted.CLOSE,'mesh close returned 0'),
                ('Closing devices in cluster completed.', 'Closing devices in cluster failed.'),
                (f'K={k} rows={r}', f'K={k} rows=3'), ('TT_VISIBLE_DEVICES=0000:19:00.0','TT_VISIBLE_DEVICES=0000:49:00.0'),
                ('Opening local chip ids/PCIe ids: {0}/[1]', 'Opening local chip ids/PCIe ids: {0,1}/[0,1]'),
                ('M8 gate queue drained\n', 'M8 gate queue drained\nM8 gate queue drained\n')]
            if k == 5120:
                edits.append(('max_abs=9e-07','max_abs=3e-02'))
            for old, new in edits:
                assert old in text and old != new, old
                must_fail(lambda: g.check_log(text.replace(old,new,1),run), old)
                negatives += 1
            must_fail(lambda: g.check_log(text[:-1],run),'truncated newline')
            negatives += 1
    print(f'{positives} synthetic workload logs and {negatives} parser negatives passed')


def artifact_tests():
    run = OUT / 'mock-artifacts/k32-r1'
    if run.exists():
        assert run.resolve() == run
        shutil.rmtree(run)
    for m in (8,32):
        root = run / 'cache/tt-metal/mock/kernels'
        p = root / 'compute' / str(m)
        p.mkdir(parents=True)
        modeled = LAB / f'.scratch/T059/kernel_objects/m{m}/kt1/chlkc_descriptors.h'
        shutil.copyfile(modeled,p/'chlkc_descriptors.h')
        for i, stage in enumerate(('unpack','math','pack')):
            (p/f'chlkc_{stage}.cpp').write_text('// synthetic test fixture\n')
            (p/f'trisc{i}').mkdir()
            (p/f'trisc{i}/trisc{i}.elf').write_bytes(b'not-an-executable-test')
        for role,risc in (('reader','ncrisc'),('writer','brisc')):
            sub = root / role / str(m) / risc
            sub.mkdir(parents=True)
            (sub/f'{risc}.elf').write_bytes(b'not-an-executable-test')
        for phase in ('pre','post'):
            (run/f'{phase}-m{m}.bf16').write_bytes(bytes(m*64))
    good = g.artifacts(run)
    assert good['physical_heights'] == [8,32] and len(good['readback_sha256']) == 4
    buf = run / 'pre-m8.bf16'
    def changed(path, payload, label):
        before = path.read_bytes()
        path.write_bytes(payload)
        try:
            must_fail(lambda: g.artifacts(run), label)
        finally:
            path.write_bytes(before)
    changed(buf, bytes(511), 'short raw readback')
    raw = bytearray(512); raw[32] = 1
    changed(buf,raw,'M8 left padding')
    raw = bytearray(512); raw[2*(128+16)] = 1
    changed(buf,raw,'M8 right padding')
    raw = bytearray(512); raw[0:2] = b'\xc1\x7f'
    changed(buf,raw,'nonfinite active BF16')
    m8 = root/'compute/8/chlkc_descriptors.h'
    changed(m8, m8.read_bytes().replace(b'DST_ACCUM_MODE = true', b'DST_ACCUM_MODE = false'), 'mismatched JIT fp32')
    changed(m8, (root/'compute/32/chlkc_descriptors.h').read_bytes(), 'missing M8 variant')
    missing = root/'writer/8/brisc/brisc.elf'
    missing.unlink()
    must_fail(lambda:g.artifacts(run),'missing writer')
    print('1 synthetic retained-artifact set and 7 raw/JIT negatives passed')


def bracket_tests():
    base = LAB / '.scratch/tt-echo/rev2/authorized-echo/sweep'
    boot = g.rev2.health.read_json(LAB/'.scratch/T028/recovery.json')['boot_id']
    load = g.rev2.health.evidence.load
    for name in ('health-preflight','health-postflight'):
        d = base/name
        first,index,last = load(d/'kernel-before.jsonl',boot,True),load(d/'journal-index.jsonl',boot,False),load(d/'kernel.jsonl',boot,True)
        g.rev2.bracket(first,index,last)
        must_fail(lambda:g.rev2.bracket(first,index,last[:-1]),'truncated kernel')
        must_fail(lambda:g.rev2.bracket(first,index,last + last[-1:]),'extra kernel')
        must_fail(lambda:g.rev2.bracket(first,index,last[:1]+last[2:]),'gapped kernel')
    print('2 archived rev2 bracketed snapshots and 6 continuity negatives passed; no live journal reads')


if __name__ == '__main__':
    logs()
    artifact_tests()
    bracket_tests()
