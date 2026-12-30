"""Independent, fail-closed T313 direct-CLI placement/ledger receipt parser."""
import re

SIZES = (6912000,6912000,6912000,6912000,6912000,7188480,7649280,7649280,8386560,7649280,7649280,8386560,7649280,7649280,6912000,6912000,7649280,6912000,7649280,6912000,8386560,6912000,6912000,7188480,8017920,9123840,7649280,7649280,7649280,7649280,7649280,6912000,7188480,6912000,6912000,6912000,6912000,7188480,8202240,9861120)
VARIABLE = (222,222,222,222,222,222,203,216,207,190,194,177,212,222,180,222,153,208,191,222,172,205,198,222,174,153,183,219,156,217,214,205,222,222,211,211,208,222,222,222)

def parse(banner: bytes, stderr: bytes, mode: str, victim: str, *, price=False) -> dict:
    def need(ok, why):
        if not ok: raise ValueError(why)
    counts={'uniform':204,'low198':198,'low189':189} if price else {'uniform':204,'variable':None}
    need(mode in counts and victim in ('stock','duplicate'), 'mode/victim')
    caps = (counts[mode],)*40 if counts[mode] else VARIABLE
    resident = sum(c*s for c,s in zip(caps,SIZES))
    need(banner == f'auto flags: resident {resident/1e9:.1f} GB, pool-workers 15\n'.encode(), 'banner')
    need(isinstance(stderr, bytes) and stderr.endswith(b'\n'), 'stderr framing')
    try: lines = stderr.decode('utf-8').splitlines()
    except UnicodeDecodeError as exc: raise ValueError('stderr encoding') from exc
    need(not any(re.search(r'(?i)\b(warn(?:ing)?|error|failed|failure)\b', x) for x in lines), 'warning/error')
    need(not any(re.search(r'expert homes of|(?<!V)RAM expert tier [0-9]|VRAM expert tier seed:', x) for x in lines), 'stock placement')
    def one(pattern, label):
        found = [(i,m) for i,x in enumerate(lines) if (m:=re.fullmatch(pattern,x))]
        need(len(found)==1, label)
        return found[0]
    # Malformed and duplicated private markers cannot be hidden among unrelated logs.
    layer_pat = r'LAB302 layer=(\d+) primary=33 copy=24 ram=(\d+) spare=(\d+) file=(\d+) raw=(\d+) capacity=(\d+) registered=(\d+) vmm=([01])'
    layer_lines = [(i,re.fullmatch(layer_pat,x)) for i,x in enumerate(lines) if 'LAB302' in x]
    need(len(layer_lines)==40 and all(m for _,m in layer_lines), 'layer markers')
    for n,(idx,m) in enumerate(layer_lines):
        l,ram,spare,file,raw,capacity,registered,vmm = map(int,m.groups())
        size=SIZES[n]; cap=caps[n]; span=(cap+1)*size; padded=(span+2097151)//2097152*2097152
        need((l,ram,spare,file,raw,capacity)==(n,cap,cap,351-cap,span,padded), 'layer geometry')
        need(span<=registered<=padded and vmm in (0,1), 'pin span')
        if price: need(registered==padded and not vmm, 'pin implementation')
    prefix = r'basalt deepseek41: '
    a,_=one(prefix+r'VRAM expert tier 9\.19 GiB, 33 of 384 experts per layer \(9%\); CPU pool 15 workers', 'GPU startup')
    b,_=one(prefix+r'VRAM expert tier 57 of 384 experts per layer \(33 beside the prompt workspaces\)', 'GPU copies')
    c,mm=one(r'LAB313 mode=(uniform|variable|low198|low189) victim=(stock|duplicate) evicted=(\d+) changed=(\d+) retained=(\d+)', 'victim ledger')
    d,sm=one(r'LAB310 settled visits=(\d+) active=(\d+) submitted_ready_blobs=(\d+) logical_bytes=(\d+) route=([0-9a-f]{16})', 'settled ledger')
    e,tm=one(prefix+r'TIER final: (\d+) lookups: (\d+\.\d)% VRAM, (\d+\.\d)% second card, (\d+\.\d)% bus copy, (\d+\.\d)% CPU \(file (\d+\.\d)%\); promoted (\d+), dropped (\d+), bus (\d+)%/(\d+)%', 'tier final')
    f,rm=one(prefix+r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)', 'tier reads')
    g,_=one(r'LAB310 cli_return=0', 'cli return')
    need(sum('LAB313' in x for x in lines)==1 and sum('LAB310' in x for x in lines)==2, 'private marker uniqueness')
    need(a<b<layer_lines[0][0] and layer_lines[-1][0]<c<d<e<f<g, 'receipt order')
    evicted,changed,retained=map(int,mm.groups()[2:]); visits,active,blobs,logical=map(int,sm.groups()[:4]); route=sm.group(5)
    need(mm.group(1)==mode and mm.group(2)==victim and evicted+retained==960 and changed<=evicted and (victim!='stock' or changed==0), 'victim reconciliation')
    need(visits==415*40 and 0<active<=visits and active<=blobs<=active*6 and blobs==int(rm.group(1)) and blobs>0 and blobs*min(SIZES)<=logical<=blobs*max(SIZES), 'read reconciliation')
    need(int(tm.group(1))==415*40*6 and tm.group(3)=='0.0' and tm.group(4)=='0.0' and tm.group(7)=='0' and tm.group(8)=='0', 'tier reconciliation')
    need(0<=float(tm.group(6))<=float(tm.group(5))<=100 and abs(float(tm.group(2))+float(tm.group(5))-100)<=0.11, 'tier percentages')
    return dict(route=route, visits=visits, active=active, blobs=blobs, logical_bytes=logical, evicted=evicted, changed=changed, retained=retained)
