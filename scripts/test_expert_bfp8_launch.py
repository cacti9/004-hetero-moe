#!/usr/bin/env python3
"""Synthetic supervisor evidence, no current health or device queries."""
import json
import struct
import shutil
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import expert_bfp8_launch as g
import expert_m8_launch as old
from test_gate_overlap_launch import refuse, deadline_tests

OUT=g.LAB/'.scratch/T104'
BENCH=g.LAB/'.scratch/T086/authorized-expert-m8'


def log_tests():
    for rows in (1,8,2,4):
        original=BENCH/f'r{rows}'
        run=OUT/'mock'/original.name
        log=(original/'device.log').read_text().replace(str(original),str(run))
        text=log.replace('expert M8 group8','expert BFP8_B 1088 M8 group8').replace(old.BUILD,g.BUILD).replace('readbacks M32 M8','readbacks resident staged')
        text=text.split('m32 first_ns=')[0]+'staged pack/read/scatter intact first=1 warmups=10 samples=200\n'
        for arm in g.ARMS:
            text+=f'{arm} first_ns=500 warmups=10 samples=200 p50_ns=100 p95_ns=110 p99_ns=120\n'
        text+=g.DRAIN+log.split(g.DRAIN)[1]
        assert g.check_log(text,run)['timing']['staged']['p99_ns']==120
        for before,after in [('physical=1','physical=0'),('11x10','11x9'),('group8','group4'),('1088 M8','320 M8'),('nonfinite=0','nonfinite=1'),
                            ('nonzero_padding=0','nonzero_padding=1'),('min_row_cosine=','min_row_cosine=5'),
                            ('max_abs=','max_abs=4'),('relative_l2=','relative_l2=2'),('gate packed','up packed'),
                            ('pre parity PASS',''),('post readbacks','pre readbacks'),('samples=200','samples=100'),
                            ('staged first','resident first'),('intact first=1','intact first=0'),('p99_ns=120','p99_ns=1'),(g.DRAIN,g.DRAIN+'\n'+g.DRAIN),(g.CLOSE,'mesh close returned 0')]:
            assert before in text
            refuse(lambda:g.check_log(text.replace(before,after,1),run),before)
    print('4 matched synthetic logs passed, 72 malformed logs rejected')


def artifact_tests(run):
    run.mkdir()
    root=run/'cache/tt-metal/mock/kernels'
    orig=BENCH/'r1'
    for role in ('activation_compute','compute_g8d8','reader_g8d8','writer8','bridge_reader','bridge_writer'):
        shutil.copytree(next((orig/'cache/tt-metal').glob(f'*/kernels/{role}')),root/role)
    for path in root.rglob('*'):
        if path.name=='chlkc_descriptors.h' and 'compute_g8d8' in path.parts:
            path.write_text(path.read_text().replace('5,15,','5,6,').replace('512,320,','512,1088,'))
        elif path.name=='kernel_includes.hpp' or path.name.startswith('chlkc_') and path.suffix=='.cpp':
            path.write_text(path.read_text().replace('/expert_m8/kernels/','/expert_bfp8/kernels/'))
    for phase in ('pre','post'):
        for stage in g.STAGES:
            for arm in g.ARMS:
                ref=(OUT/f'fixture/{stage}-packed-r1.bf16').read_bytes()
                width=5120 if stage=='output' else 2304
                raw=b''.join(ref[c:c+32]+bytes(224) for c in range(0,2*width,32))
                (run/f'{phase}-{arm}-{stage}.bf16').write_bytes(raw)
        raw=(run/f'{phase}-resident-output.bf16').read_bytes()
        output=bytearray(struct.pack('<f',-1234567.)*(8*6*5120))
        for face in range(320):
            for j in range(16):
                index=face*256+2*j
                offset=4*((5*6+4)*5120+16*face+j)
                output[offset:offset+4]=b'\0\0'+raw[index:index+2]
        (run/f'{phase}-scatter.f32').write_bytes(output)
    trace=run/'paired-ns.csv'
    trace.write_text('trial,resident,staged\n'+''.join(f'{i},100,100\n' for i in range(200)))
    (run/'parsed-metrics.json').write_text(json.dumps({'timing':{a:{f'p{pct}_ns':100 for pct in (50,95,99)} for a in g.ARMS}}))
    assert len(g.artifacts(run)['readback_sha256'])==19
    def corrupt(path,bad):
        data=path.read_bytes(); path.write_bytes(bad)
        try: refuse(lambda:g.artifacts(run),str(path))
        finally: path.write_bytes(data)
    corrupt(trace,trace.read_bytes().replace(b'100,100',b'101,100'))
    corrupt(trace,trace.read_bytes()[:-12])
    for offset in (0,32,288,110*512,159*512+256):
        p=run/'post-staged-output.bf16'
        bad=bytearray(p.read_bytes()); bad[offset]^=1
        corrupt(p,bad)
    corrupt(run/'pre-resident-gate.bf16',bytes(512))
    for offset in (0,34*5120*4,48*5120*4-1):
        p=run/'post-scatter.f32'
        bad=bytearray(p.read_bytes()); bad[offset]^=1
        corrupt(p,bad)
    def artifact(p): return next(root.glob(p))
    desc=artifact('compute_g8d8/*/chlkc_descriptors.h')
    corrupt(desc,desc.read_bytes().replace(b'5,6,',b'5,15,'))
    corrupt(desc,desc.read_bytes().replace(b'512,1088,',b'512,320,'))
    corrupt(artifact('bridge_reader/*/kernel_includes.hpp'),b'wrong')
    corrupt(artifact('compute_g8d8/*/chlkc_descriptors.h'),artifact('activation_compute/*/chlkc_descriptors.h').read_bytes())
    corrupt(artifact('activation_compute/*/chlkc_descriptors.h'),b'wrong')
    corrupt(artifact('writer8/*/brisc/brisc.elf'),b'')
    refuse(lambda:g.packed_check('gate',1,bytes(2304*16)),'zero signal')
    print('synthetic retained artifact set passed, 18 negative tests rejected')


if __name__=='__main__':
    log_tests()
    with TemporaryDirectory(dir=OUT) as tmp:
        artifact_tests(Path(tmp)/'r1')
    deadline_tests()
