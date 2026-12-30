#!/usr/bin/env python3
"""Synthetic supervisor evidence, no current health or device queries."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import expert_m8_launch as g
from test_gate_overlap_launch import refuse, deadline_tests

OUT=g.LAB/'.scratch/T074'
BENCH=g.LAB/'.scratch/expert-bench-launch/authorized-benchmark'


def log_tests():
    for rows in (1,8,2,4):
        original=BENCH/f'r{rows}'
        run=OUT/'mock'/original.name
        log=(original/'device.log').read_text().replace(str(original),str(run))
        head,body=log.split(g.BUILD+'\n')
        stages='\n'.join(body.splitlines()[:4])+'\n'
        text=head+g.BUILD+f'\nexpert M8 group8 depth8 full activation bridge rows={rows}\n'
        for phase in ('pre','post'):
            text+=f'{phase} readbacks M32 M8\n'+stages*2+f'{phase} parity PASS\n'
        for arm in g.ARMS:
            text+=f'{arm} first_ns=500 warmups=10 samples=200 p50_ns=100 p95_ns=110 p99_ns=120\n'
        text+=g.DRAIN+body.split(g.DRAIN)[1]
        assert g.check_log(text,run)['timing']['m8']['p99_ns']==120
        for before,after in [('physical=1','physical=0'),('11x10','11x9'),('group8','group4'),('nonfinite=0','nonfinite=1'),
                            ('nonzero_padding=0','nonzero_padding=1'),('min_row_cosine=','min_row_cosine=5'),
                            ('max_abs=','max_abs=4'),('relative_l2=','relative_l2=2'),('gate packed','up packed'),
                            ('pre parity PASS',''),('post readbacks','pre readbacks'),('samples=200','samples=100'),
                            ('m8 first','m32 first'),('p99_ns=120','p99_ns=1'),(g.DRAIN,g.DRAIN+'\n'+g.DRAIN),(g.CLOSE,'mesh close returned 0')]:
            assert before in text
            refuse(lambda:g.check_log(text.replace(before,after,1),run),before)
    print('4 matched synthetic logs passed, 64 malformed logs rejected')


def artifact_tests(run):
    run.mkdir()
    root=run/'cache/tt-metal/mock/kernels'
    orig=BENCH/'r1/cache/tt-metal'
    m8=g.LAB/'.scratch/T069/authorized-gate-overlap/k5120-r1/cache/tt-metal'
    for role,base,count in [('compute',orig,2),('activation_compute',orig,1),('compute_g8d8',m8,2),
                            ('reader',orig,1),('activation_reader',orig,1),('writer',orig,2),('reader_g8d8',m8,1),
                            ('writer8',m8,1),('bridge_reader',m8,1),('bridge_writer',m8,1)]:
        src=(g.FROZEN if base==orig else g.KERNELS)/(role+'.cpp')
        for i in range(count):
            p=root/role/str(i)
            p.mkdir(parents=True)
            if 'compute' in role:
                desc=next(base.glob(f'*/kernels/{role}/*/chlkc_descriptors.h'))
                (p/desc.name).write_bytes(desc.read_bytes())
                wrappers=[(f'chlkc_{name}.cpp',f'trisc{j}') for j,name in enumerate(('unpack','math','pack'))]
            else:
                wrappers=[('kernel_includes.hpp','ncrisc' if 'reader' in role else 'brisc')]
            for wrapper,cpu in wrappers:
                (p/wrapper).write_text(f'#include "{src}"\n')
                (p/cpu).mkdir()
                (p/cpu/(cpu+'.elf')).write_bytes(b'mock')
    for phase in ('pre','post'):
        for stage in g.STAGES:
            for arm,height in zip(g.ARMS,(32,8)):
                width=5120 if stage=='output' else 2304
                ref=(g.LAB/f'.scratch/full-expert/{stage}-packed-r1.bf16').read_bytes()
                raw=bytearray(width*2*height)
                for c in range(0,width,16):
                    start=(c//32)*height*64+(c%32//16)*min(height,16)*32
                    raw[start:start+32]=ref[2*c:2*c+32]
                (run/f'{phase}-{arm}-{stage}.bf16').write_bytes(raw)
    trace=run/'paired-ns.csv'
    trace.write_text('trial,m32,m8\n'+''.join(f'{i},100,100\n' for i in range(200)))
    (run/'parsed-metrics.json').write_text(json.dumps({'timing':{a:{f'p{pct}_ns':100 for pct in (50,95,99)} for a in g.ARMS}}))
    assert len(g.artifacts(run)['readback_sha256'])==17
    def corrupt(path,bad):
        data=path.read_bytes(); path.write_bytes(bad)
        try: refuse(lambda:g.artifacts(run),str(path))
        finally: path.write_bytes(data)
    corrupt(trace,trace.read_bytes().replace(b'100,100',b'101,100'))
    corrupt(trace,trace.read_bytes()[:-12])
    for offset in (0,32,288,110*512,159*512+256):
        p=run/'post-m8-output.bf16'
        bad=bytearray(p.read_bytes()); bad[offset]^=1
        corrupt(p,bad)
    corrupt(run/'pre-m32-gate.bf16',bytes(512))
    corrupt(root/'bridge_reader/0/kernel_includes.hpp',b'wrong')
    corrupt(root/'compute_g8d8/1/chlkc_descriptors.h',(root/'compute/0/chlkc_descriptors.h').read_bytes())
    corrupt(root/'activation_compute/0/chlkc_descriptors.h',b'wrong')
    corrupt(root/'writer8/0/brisc/brisc.elf',b'')
    refuse(lambda:g.packed_check('gate',1,bytes(2304*16)),'zero signal')
    print('synthetic retained artifact set passed, 13 negative tests rejected')


if __name__=='__main__':
    log_tests()
    with TemporaryDirectory(dir=OUT) as tmp:
        artifact_tests(Path(tmp)/'r1')
    deadline_tests()
