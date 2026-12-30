"""Offline only. Build a private serial-only canary; execute only its synthetic CPU tests."""
import json, os, subprocess as sp, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from serial9 import flags, here, bh, lab, sha, need
from install_p150 import DEST

stage = lab/'.scratch/T445'
exe = stage/'p150-canary'
fw = bh/'build/brisc_bh_gsq.bin'
source = lab/'.scratch/T407/dual/device.cpp'
quant = bh/'build/bh_gsq_quant.o'
inputs = {
    source: '90efd399d9697076d07e8a3b8b4c786079cb19c6e227f8f7e0bd81de1fb72cbb',
    fw: 'e3f8cdd5c1c7809e1a2498f3d0c919abc28b451f1ef8bbc2a70fc3d31af1d556',
    quant: '48cc390c6f484e0c6576abd6c0e121afbdd752a063ca167ec29b86aaa72b2860',
    here/'fill10.inc': '3f119c3f291dbb96a3eb4b448aa48847230038233afa2b747c38077dae5816b1',
    here/'serial9.hpp': '9ba9229333dde9cb8d930e132bc8540ef6dc9188e86fd7738870b6a4a9bedfb8',
    bh/'src/bh_gsq_device.h': '08916e19aeadf9bc1db49dc82538e951632a1bb7224c7931b05619e518e78c85',
    bh/'src/bh_gsq_quant.h': '69509c32eec2a7d308f0e714483c2db7e30bbd9e7a612eddd19d38894b7caf83',
    bh/'src/bh_gsq_abi.h': 'cac757bc77748756b85a9157fd55be8b3aaf641b19d12c6f9b41c0864657a02c',
    bh/'src/ioctl.h': 'e98c96164514e113a5563870f567866eed8942c68276f52e2c6ff07ae1a19ee7',
    bh/'src/mmio_fence.h': '2c1f2ae6ca00583de71538e31a56c3e287e6ab21cb973211843eb2be8df155b1',
}

def build():
    os.umask(0o077)
    stage.mkdir(exist_ok=True, mode=0o700)
    need(stage.resolve()==stage and stage.stat().st_mode & 0o077 == 0, 'private stage required')
    for p,h in inputs.items(): need(sha(p)==h, str(p))
    header = (bh/'src/bh_gsq_device.h').read_text()
    device = source.read_text()
    marker = 'void BlackholeDevice::write_dram('
    need(header.count('    void write_dram(')==device.count(marker)==1, 'device layout')
    (stage/'bh_gsq_device.h').write_text(header.replace('    void write_dram(', '    void test_bar4();\n    void write_dram('))
    (stage/'device.cpp').write_text(device.replace(marker, '#include "bar21.inc"\n'+marker))
    tmp=stage/'candidate'
    sp.run([*flags[:1], '-I'+str(stage), *flags[1:], '-DP150_QUALIFY_B', '-include', 'atomic',
            f'-DLOCK21="{DEST.parent}/device.lock"',f'-DLEGACY21="{lab}/.scratch/T368/device.lock"',
            here/'canary21.cpp',stage/'device.cpp',quant,'-pthread','-o',tmp],check=True)
    need(tmp.read_bytes().count(fw.read_bytes())==1, 'embedded firmware')
    sp.run([tmp,'--cpu-test'],check=True,timeout=10)
    tmp.replace(exe)
    artifacts = [*inputs, here/'bar21.inc', here/'canary21.cpp', Path(__file__), exe]
    (stage/'build.json').write_text(json.dumps({str(p):sha(p) for p in artifacts},sort_keys=True))
    print('PASS',exe,sha(exe))

if __name__=='__main__': build()
