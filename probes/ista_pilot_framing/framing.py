"""T204: validate one stock T003 SSD placement warning for T191, never run a process.

The parent must authenticate the original byte streams. Feed the returned pair
straight to pilot.parse/evaluate; this adapter does not check tokens or EOS.
"""
import re

# T141 checked sum of one blob per v5 layer, not the padded span.
EACH = 299_151_360
TAG = b'basalt deepseek41: '
HOMES = TAG + b'expert homes of '
LOADED = TAG + b'RAM expert tier '


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def normalize(stdout, stderr, *, l0_mx=False):
    """Return (unchanged stdout, canonical stderr) for the pinned spill path only."""
    _require(type(stdout) is bytes and 0 < len(stdout) <= 1024 and stdout.endswith(b'\n'), 'stdout')
    _require(type(stderr) is bytes and 0 < len(stderr) <= 2**20 and stderr.endswith(b'\n')
             and b'\0' not in stderr, 'stderr')
    lines = stderr.split(b'\n')
    indices = [i for i,line in enumerate(lines) if HOMES in line]
    _require(len(indices)==1 and 0 < indices[0] < len(lines)-3, 'tier count')
    i = indices[0]
    _require(lines[i-1].startswith(b'basalt generate: RAM floor '), 'placement order')
    m = re.fullmatch(HOMES + rb'384 per layer: main card ([1-9]\d{0,2}), second card 0, '
                     rb'RAM ([1-9]\d{0,2}), file ([1-9]\d{0,2}); main card copies 0 '
                     rb'\([1-9]\d{0,6} MiB free as the tier opened\)', lines[i])
    _require(m, 'placement')
    main,ram,file = map(int,m.groups())
    _require(main+ram+file==384, 'homes')
    # Explicit caller binding to one of the two pinned v5 layouts only.
    _require(type(l0_mx) is bool, 'layout selector')
    each = EACH + (18_800_640 - 6_912_000 if l0_mx else 0)
    gib = file*each/2**30
    warning = (f'basalt: warning: {40*file} experts on SSD ({gib:.1f} GiB) · free '
               f'{gib:.1f} GiB RAM, or --gpu 0,1 --gpu-mode peer').encode('utf-8')
    _require(lines[i+1]==warning and stderr.count(b'experts on SSD')==1, 'spill diagnostic')
    vram = re.fullmatch(TAG + rb'VRAM expert tier \d+\.\d\d GiB, (\d+) of 384 experts per layer '
                        rb'\((\d+)%\); CPU pool ([1-9]\d{0,3}) workers', lines[i+2])
    _require(vram and vram[1]==str(main).encode() and vram[2]==f'{100*main/384:.0f}'.encode(), 'GPU tier')
    banner = f'auto flags: resident {ram*each/1e9:.1f} GB, pool-workers '.encode()+vram[3]
    _require(stdout.partition(b'\n')[0]==banner, 'resident count or workers')
    loaded = [j for j,line in enumerate(lines) if LOADED in line]
    _require(len(loaded)==1 and loaded[0]>i+2 and re.fullmatch(
        re.escape(LOADED + f'{ram*each/2**30:.1f} GiB ({ram} of 384 experts per layer) loaded in '.encode())
        + rb'\d+\.\d s', lines[loaded[0]]), 'RAM loaded')
    _require(b'basalt generate: sampling greedy' in lines[loaded[0]+1:], 'sampling order')
    # Preserve the full placement text and line boundaries. Only remove the
    # level of this byte-exact warning, not the line or other diagnostics.
    lines[i+1] = warning.replace(b': warning: ',b': ',1)
    canonical = b'\n'.join(lines)
    _require(not re.search(rb'(?i)\b(?:warning|error):', canonical), 'other diagnostic')
    return stdout,canonical
