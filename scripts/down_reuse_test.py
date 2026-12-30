"""Offline evidence only: archived text plus synthetic JIT metadata and test bytes."""
import json
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
import down_reuse_launch as g
from test_gate_overlap_launch import deadline_tests,refuse


def test(run):
    run.mkdir()
    orig=g.LAB/'.scratch/T104/authorized-expert-bfp8/r1'
    log=(orig/'device.log').read_text().replace(str(orig),str(run))
    text=log.split(g.GRID)[0]+g.GRID+'\n'+g.BUILD+'\n'
    text+=''.join(x+' words=40960 exact PASS\n' for x in g.labels())+g.CHECKS+'\n'
    for arm,ns in zip(g.ARMS,(120,100)):
        text+=f'{arm} first_ns=500 warmups=10 samples=200 p50_ns={ns} p95_ns={ns} p99_ns={ns}\n'
    text+=g.DRAIN+log.split(g.DRAIN)[1]
    (run/'device.log').write_text(text)
    (run/'parsed-metrics.json').write_text(json.dumps(g.check_log(text,run)))
    changes=[('physical=1','physical=0'),('11x10','11x9'),('group8','group4'),('1088 M8','320 M8'),
             ('SyncHalf','SyncFull'),('tail=2','tail=1'),('pre-waves-poison','pre-reuse-poison'),
             ('post-reuse-output',''),('pairs=200','pairs=199'),('40960','40959'),('checks=424','checks=420'),
             ('reuse first','waves first'),('p99_ns=120','p99_ns=1'),(g.DRAIN,g.DRAIN+'\n'+g.DRAIN),
             (g.CLOSE,'mesh close returned 0'),('ARC_MSG','BAD'),('PCIe ids: {0}/[1]','PCIe ids: {0}/[0]'),
             ('RLIMIT_CORE=0/0','RLIMIT_CORE=1/1'),('0000:19:00.0','0000:18:00.0')]
    for before,after in changes:
        assert before in text
        refuse(lambda:g.check_log(text.replace(before,after,1),run),before)
    refuse(lambda:g.check_log(text[:-1],run),'truncated')
    print('synthetic lifecycle accepted,',len(changes)+1,'invalid logs refused')
    root=run/'cache/tt-metal/mock/kernels'
    for role in ('compute','reader','writer'):
        p=root/role/'1'; p.mkdir(parents=True)
        (p/'chlkc_descriptors.h').write_bytes((g.LAB/f'.scratch/T136/kernel_objects/{role}/chlkc_descriptors.h').read_bytes())
        for i,s in enumerate(('unpack','math','pack') if role=='compute' else ('',)):
            cpu=f'trisc{i}' if s else ('brisc' if role=='writer' else 'ncrisc')
            (p/cpu).mkdir()
            (p/cpu/(cpu+'.elf')).write_bytes(b'\x7fELF\x01\x01'+bytes(12)+b'\xf3\0'+bytes(32))
            wrapper=p/(f'chlkc_{s}.cpp' if s else 'kernel_includes.hpp')
            head=f'#define TRISC_{s.upper()}\n#include "defines_generated.h"\n' if s else ''
            wrapper.write_text(head+f'void kernel_main();\n#include "{g.KERNELS}/{role}.cpp"\n')
    for name in g.labels():
        data=b'\xc1\x7f'*40960 if name.endswith('-poison') else (g.LAB/'.scratch/T121/oracle.bf16').read_bytes()
        (run/(name+'.bf16')).write_bytes(data)
    csv=run/'paired-ns.csv'
    csv.write_text('trial,first,waves,reuse\n'+''.join(f'{i},{g.ARMS[i%2]},120,100\n' for i in range(200)))
    audit=g.artifacts(run)
    assert len(audit['readback_sha256'])==13 and audit['median_saving_ns']==20 and audit['performance_gate']
    def bad(path,modify):
        src=path.read_bytes(); change=modify(src); assert change!=src
        path.write_bytes(change)
        try:refuse(lambda:g.artifacts(run),str(path))
        finally:path.write_bytes(src)
    for label in g.labels():bad(run/(label+'.bf16'),lambda v:v[:-1]+b'\xff')
    for item in ('compute/1/chlkc_math.cpp','reader/1/kernel_includes.hpp','writer/1/brisc/brisc.elf',
                 'compute/1/chlkc_descriptors.h','reader/1/chlkc_descriptors.h','writer/1/chlkc_descriptors.h'):
        bad(root/item,lambda v:b'x'+v[1:])
    bad(csv,lambda v:v[:-1]);bad(csv,lambda v:v.replace(b'1,reuse',b'1,waves',1))
    bad(csv,lambda v:v.replace(b',120,',b',121,'));bad(csv,lambda v:v.replace(b',100\n',b',0\n',1))
    (root/'other').mkdir();refuse(lambda:g.artifacts(run),'extra kernel')
    print('synthetic evidence accepted, 23 artifact mutations refused')

if __name__=='__main__':
    with TemporaryDirectory(dir=g.LAB/'.scratch/T140') as tmp:test(Path(tmp)/'r1')
    deadline_tests()
    # Exercise the actual exclusion predicate on fake rows, never /proc.
    shell=(g.LAB/'scripts/run_down_reuse.sh').read_text()
    awk=shell.split("awk -v self=\"$$\" '",1)[1].split("' >",1)[0]
    rows=['1 bash run_down_reuse.sh --authorized-once','2 bash run_expert_bfp8.sh --mount-check',
          '3 expert_staged_ph host','4 down_reuse_phys worker','5 python3 basalt_decode.py',
          '6 bash run_gate_m8_v2.sh --authorized-once','7 bash run_down_reuse.sh --mount-check',
          '8 python3 run_host_echo_t029.py authorized-once','9 bash run_basalt_capture.sh',
          '10 python3 harmless.py']
    got=subprocess.check_output(['awk','-v','self=1',awk],input='\n'.join(rows)+'\n',text=True)
    assert got.splitlines()==rows[1:-1]
    print('8 overlap mocks refused; self and unrelated rows ignored')
