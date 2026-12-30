#!/usr/bin/env python3
"""Offline T069 log, retained output and passive deadline tests."""
from pathlib import Path
from types import SimpleNamespace
import shutil
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_overlap_launch as g

LAB = Path(__file__).resolve().parents[1]
OUT = LAB / '.scratch/T069'
ORIG = LAB / '.scratch/T061/authorized-gate-m8/k5120-r1'
CPU = 'independent T022 oracle cross-check max_abs=4.76837e-07\n'


def refuse(fn, label):
    try:
        fn()
    except (OSError, ValueError, RuntimeError, KeyError, IndexError):
        return
    raise AssertionError(f'accepted a negative case: {label}')


def log_tests():
    archive = (ORIG/'device.log').read_text()
    head = archive.split('live grid verified:')[0]
    tail = archive.split('M8 gate case complete K=5120 rows=1\n')[1]
    count = 0
    for k, nt in ((512, 1), (5120, 72)):
        for r in (1,8):
            run = OUT/'mock'/f'k{k}-r{r}'
            text = head.replace(str(ORIG), str(run))
            assert CPU in text
            if k == 512:
                text = text.replace(CPU, '')
            text += f'live grid verified: 11x10 (110 TENSIX; assigned={nt})\n'
            text += f'gate overlap workloads built K={k} rows={r} M8 BFP2_B HiFi4 FP32 g4d4/g4d8/g8d8 group-pages=4/4/8 CB-pages=4/8/8\n'
            for phase in ('pre','post'):
                text += g.read_marker(phase,nt)+'\n'
                text += ''.join(metric+' rel_l2=0.001 worst_row=0.001 max_abs=0.01\n' for metric in g.METRIC_NAMES)
                text += g.pass_marker(phase)+'\n'
            for arm in g.ARMS:
                text += arm+' first_ns=500 warmups=10 samples=200 p50_ns=100 p95_ns=110 p99_ns=120\n'
            text += f'{g.DRAIN}\n{g.trusted.CLOSE}\n{g.RELEASE}\ngate overlap case complete K={k} rows={r}\n'
            text += tail.replace(str(ORIG), str(run))
            answer = g.check_log(text, run)
            assert answer['rows']==r and answer['cores']==nt and answer['timing']['g8d8']['p50_ns']==100
            changes = [
                (f'bytes_per_arm={nt*512}', 'bytes_per_arm=511'),
                ('bit-parity=1','bit-parity=0'),('padding_nonzero=0','padding_nonzero=1'),
                ('g8d8 vs packed oracle','g4d8 vs packed oracle'),('worst_row=0.001','worst_row=0.1'),
                ('rel_l2=0.001','rel_l2=nan'),('samples=200','samples=1'),('p99_ns=120','p99_ns=1'),
                ('physical=1','physical=0'),(f'assigned={nt}','assigned=2'),(g.trusted.CLOSE,'mesh close returned 0'),
                (f'K={k} rows={r}',f'K={k} rows=2'),('CB-pages=4/8/8','CB-pages=4/8/4'),
                (g.pass_marker('post')+'\n',''),(g.DRAIN,g.DRAIN+'\n'+g.DRAIN),
                ('Opening local chip ids/PCIe ids: {0}/[1]','Opening local chip ids/PCIe ids: {0,1}/[0,1]')]
            if k==5120:
                changes.append((CPU,''))
            for old,new in changes:
                assert old in text
                refuse(lambda:g.check_log(text.replace(old,new,1),run),old)
                count += 1
            refuse(lambda:g.check_log(text[:-1],run),'truncation')
            count += 1
    print(f'4 synthetic logs and {count} malformed log negatives passed')


def artifact_tests():
    run = OUT/'mock-artifacts/k512-r1'
    if run.exists():
        assert run.resolve()==run
        shutil.rmtree(run)
    root = run/'cache/tt-metal/mock/kernels'
    modeled = OUT/'kernel_objects/g4d4/kt16/chlkc_descriptors.h'
    for i, arm in enumerate(g.ARMS):
        p=root/f'compute_{arm}'/'1'
        p.mkdir(parents=True)
        shutil.copyfile(modeled,p/'chlkc_descriptors.h')
        for j, stage in enumerate(('unpack','math','pack')):
            (p/f'chlkc_{stage}.cpp').write_text(f'#include "{g.KERNELS}/compute_{arm}.cpp"\n')
            (p/f'trisc{j}').mkdir()
            (p/f'trisc{j}/trisc{j}.elf').write_bytes(b'not executable')
        for name, riscv in ((f'reader_{arm}','ncrisc'),('writer','brisc')) if i==0 else ((f'reader_{arm}','ncrisc'),):
            d=root/name/'1'/riscv
            d.mkdir(parents=True)
            (d/f'{riscv}.elf').write_bytes(b'not executable')
            (d.parent/'kernel_includes.hpp').write_text(f'#include "{g.KERNELS}/{name}.cpp"\n')
        for phase in ('pre','post'):
            (run/f'{phase}-{arm}.bf16').write_bytes(bytes(512))
    trace = run / 'paired-ns.csv'
    trace.write_text('trial,g4d4,g4d8,g8d8\n'+''.join(f'{i},100,100,100\n' for i in range(200)))
    (run/'parsed-metrics.json').write_text(json.dumps({'timing':{a:{f'p{pct}_ns':100 for pct in (50,95,99)} for a in g.ARMS}}))
    assert len(g.artifacts(run)['readback_sha256'])==7
    def corrupt(path, val):
        save=path.read_bytes()
        path.write_bytes(val)
        try: refuse(lambda:g.artifacts(run), str(path))
        finally: path.write_bytes(save)
    corrupt(trace, trace.read_bytes().replace(b'100,100,100', b'99,100,100'))
    corrupt(trace, trace.read_bytes().replace(b'0,100,100,100\n', b'0,100,100,100\n0,100,100,100\n', 1))
    path=run/'post-g8d8.bf16'
    corrupt(path,bytes(511))
    for offset, v in ((32,b'\x01\x00'),(288,b'\x01\x00'),(0,b'\xc1\x7f'),(0,b'\x01\x00')):
        raw=bytearray(512); raw[offset:offset+2]=v
        corrupt(path,raw)
    fp=root/'compute_g8d8/1/chlkc_descriptors.h'
    corrupt(fp, fp.read_bytes().replace(b'DST_ACCUM_MODE = true',b'DST_ACCUM_MODE = false'))
    wrapper=root/'compute_g4d8/1/chlkc_unpack.cpp'
    corrupt(wrapper, wrapper.read_bytes().replace(b'compute_g4d8.cpp', b'compute_g4d4.cpp'))
    wrapper=root/'reader_g4d8/1/kernel_includes.hpp'
    corrupt(wrapper, wrapper.read_bytes().replace(b'reader_g4d8.cpp', b'reader_g4d4.cpp'))
    (root/'reader_g8d8/1/ncrisc/ncrisc.elf').unlink()
    refuse(lambda:g.artifacts(run),'missing g8d8 reader')
    print('1 synthetic artifact set and 11 malformed raw/JIT/paired timing negatives passed')


def deadline_tests():
    u = g.post.health.US
    marker = 10*u
    anchor = SimpleNamespace(mono=marker-u, cursor='test-anchor')
    assert g.post.WAIT_US==90*u and g.post.POST_US==105*u
    def try_at(secs):
        clock=[marker]
        def poll(cursor, attempt, remaining):
            assert cursor == 'test-anchor' and 0 < remaining <= 90 and attempt > 0
            if clock[0] < marker+secs*u:
                return [anchor]
            return [anchor,SimpleNamespace(mono=marker,cursor='exit-covered')]
        def sleep(seconds):
            clock[0] += int(seconds*u)
        return g.post.wait_for_exit([anchor],marker,poll,clock=lambda:clock[0],sleep=sleep)
    assert try_at(31)[-1].mono == marker
    assert try_at(89)[-1].mono == marker
    refuse(lambda:try_at(90),'coverage at deadline')
    refuse(lambda:try_at(91),'late coverage')
    # Both host entrypoints use exactly the reviewed T061 classification, no further exemptions.
    assert g.post.health.classify.__name__ == 'reviewed'
    assert g.reviewed.gate.rev2.health.classify.__name__ == 'reviewed'
    assert g.post.health.capture_journal is g.reviewed.gate.rev2.capture
    print('passive wait mock: 31s and 89s accepted, 90s and 91s refused; T061 policy bound both ways')


if __name__ == '__main__':
    log_tests()
    artifact_tests()
    deadline_tests()
