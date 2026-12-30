"""Read only four archived T104 JIT audit manifests, not fixtures, devices or binaries."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import policy as p

PINS={1:'93b9dbb673090166f87c13da0e1bb1b3475a94f7c9cc74e2ee9a9cc4dbc6fa34',
      2:'8b2e9385af000464eaf0a62f793616a89298c0b667c5e40127177fd26a65652c',
      4:'17961ba151bf352b6d1d7f330dc5c53d21fbac4eb544f0174b3efd1ae6c5ebe7',
      8:'fc8e1a4f3b1bd6551bfc2f11a465403340005a944af59ba772bad4e8e9910e9a'}


def check():
    names=Path(__file__).with_name('background.txt').read_text().splitlines()
    p.need(p.digest('\n'.join(names).encode())=='a37ca6a473e5eaaa279de615b1166b119f47bf13a7b2d3589e369da7bb39a116','background paths')
    observed={name:set() for name in names}
    for rows,pin in PINS.items():
        meta=p.LAB/f'.scratch/T104/authorized-expert-bfp8/r{rows}/jit-audit.json'
        raw=p.regular(meta)
        p.need(p.digest(raw)==pin,'archived metadata')
        entries=json.loads(raw)['jit_sha256']
        records={k.removeprefix('cache/tt-metal/'):v for k,v in entries.items()}
        p.need(sorted(k for k in records if '/kernels/cq_' in k or '/pch/' in k)==names,'background drift')
        for name in names:
            observed[name].add(records[name])
        total=0
        for path,value in records.items():
            if '/kernels/' not in path:
                continue
            p.need(path.startswith(p.PREFIX),'build key')
            if path.endswith('/.build_state'):
                d=Path(path).parent
                cpu=d.name
                p.need(value==p.digest(str(p.TARGET[cpu][0]).encode()),'build state')
                p.need(records[str(d/(cpu+'.elf.dephash'))]==p.digest(p.link_deps(cpu)), 'link deps')
                total+=1
        p.need(total==21,'missing build metadata')
        print('T104',rows,pin,total,'processor state/link pairs')
    print('background files',len(names),'stable',sum(len(s)==1 for s in observed.values()))
    print('expected guards',p.policy(p.LAB,8)['guards'])
    for role in ('compute','DM'):
        print('predicted T112',role,'header',p.digest(p.descriptor(role=='compute')))


if __name__=='__main__':
    check()
