#!/usr/bin/env python3
"""Compare fixture weights to the real T007 Metalium host packer, without device access."""
import json, os, shlex, struct, subprocess, tempfile
from pathlib import Path
LAB=Path(__file__).resolve().parents[2]
OUT=LAB/'.scratch/T015'
TT=Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
BUILD=TT/'build-arch'
src=TT/'tt_metal/impl/data_format'

def run(cmd, **kw): subprocess.run(cmd, check=True, **kw)

def main():
    entries=json.loads((BUILD/'compile_commands.json').read_text())
    with tempfile.TemporaryDirectory(prefix='packer-',dir=OUT) as tmp:
        stage=Path(tmp); objects=[]
        for name,source in [('bfloat2.cpp',src/'bfloat2.cpp'),('blockfloat_common.cpp',src/'blockfloat_common.cpp'),('probe.cpp',LAB/'probes/bfp2_host/probe.cpp')]:
            entry=next(e for e in entries if Path(e['file']) == src/('bfloat2.cpp' if name=='probe.cpp' else name))
            cmd=shlex.split(entry['command']); assert cmd[-4]=='-o' and cmd[-2]=='-c'
            pch=cmd.index('-include'); del cmd[pch:pch+2]
            obj=name+'.o'; cmd[-3],cmd[-1]=obj,str(source)
            run([*cmd,'-ffunction-sections','-fdata-sections'],cwd=stage); objects.append(obj)
        dirs=[BUILD/p for p in ('tt_metal','lib','tt_stl','tt_metal/third_party/umd/lib')]
        run([cmd[0],*objects,'-Wl,--gc-sections','-Wl,-rpath,'+':'.join(map(str,dirs)),*(f'-L{p}' for p in dirs),'-ltt_metal','-ltracy','-ltt_stl','-ltt-umd','-latomic','-o','probe'],cwd=stage)
        env = os.environ.copy()
        env['TT_METAL_MOCK_CLUSTER_DESC_PATH'] = str(TT/'tt_metal/third_party/tt-cluster-descriptors/blackhole/p100_cluster_desc/p100_cluster_desc.yaml')
        for k in (2304, 5120):
            fixture = OUT / f'k{k}'
            raw = (fixture/'control.bf16').read_bytes()
            fp = b''.join(struct.pack('<I',x<<16) for (x,) in struct.iter_unpack('<H',raw))
            (stage/'fixtures.f32le').write_bytes(fp)
            run([str(stage/'probe')],cwd=stage,env=env)
            expected = (fixture/'weights.bfp2').read_bytes()
            assert len(expected) == k//32 * 320 and len(raw) == k//32 * 2048
            for dtype in ('fp32','bf16'):
                for mode in ('packed','face','single'):
                    assert (stage/f'{dtype}.{mode}').read_bytes() == expected, (k,dtype,mode)
                assert (stage/f'{dtype}.unpacked').read_bytes() == fp, (k,dtype)
            print(f'K={k}: Metalium FP32/BF16 row/face/single packing and unpacking match all pages', flush=True)
if __name__=='__main__': main()
