"""Phase 13 only: distinguish fixed homes plus an extension from a lendable base of copies."""
import re
from install_p150 import need
from p150_native import DUAL


def geometry(text, mode, *, hot_start=55):
    need(mode == DUAL and hot_start in (17,55), 'expected native dual with approved rank start')
    tiers = re.findall(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies (\d+)',text)
    need(len(tiers)==1, 'expected one tier')
    p, ram, file, base = map(int, tiers[0])
    need(0 <= p <= 8 and ram == 82 and p+ram+file == 384, 'T416 homes')
    ext = [tuple(map(int,x)) for x in re.findall(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)',text)]
    if p:
        need(not base and ext and 'BH copies13' not in text and all(m==p and m<n<=16 for n,m in ext), 'unexpected extensions')
        n = ext[0][0]
    else:
        n = base
        need(not ext and 'beside the prompt workspaces' not in text and text.count('BH copies13')==1 and
             f'BH copies13 base={n} slots={n}\n' in text and 'VRAM expert tier copies by layer' not in text, 'nonuniform base')
    need(6<=n<=16 and f'VRAM expert tier seed: {40*(n-p)} of {40*(n-p)} copy slots filled from the {ram} experts a layer held in RAM' in text,'seed mismatch')
    need(text.count('BH homes L=')==40 and text.count('BH parity L=')==40 and 'BH loaded width=75 bytes=59719680000' in text,'dual bank')
    need(sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text))==['0','1'],'bank writers')
    for l in range(40):
        need(text.count(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75')==1 and
             text.count(f'BH homes L={l} primary={p} ram={ram} file={file-75} card=75 RAM_ranks={p}:{hot_start-1},{hot_start+75}:{p+ram+74}\n')==1,'exclusive homes L'+str(l))
    return p,n,ram
