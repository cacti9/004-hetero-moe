"""T165: CPU-only checked compact plans, aggregate output only; never execute addresses."""
from collections import Counter
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_quality_exposure import SOURCE, events, metadata, rank, read, require
from ista_mixed_shapes import cp

MX = (39,39)
LIMIT = 48
SLOT = 1024
# Artificial pointer space: 32 MiB stride, high half nonzero. Per-visit only.
STEP = 1 << 25
BASE = 1 << 36


def routes(lengths,width):
    require(1<=width<=8 and sum(lengths)==6*width and all(0<n<=width for n in lengths),'route counts')
    cursor = 0
    groups = []
    for n in lengths:
        # Column-major traversal of a width x 6 token/slot rectangle.
        dest = sorted(6*(j%width)+j//width for j in range(cursor,cursor+n))
        groups.append(dest)
        cursor += n
    require(sorted(d for g in groups for d in g)==list(range(6*width)), 'route bijection')
    require(all(len({d//6 for d in g})==len(g) for g in groups),'duplicate token')
    return groups


def pack(fmt,ids,groups):
    require(ids and len(ids)<=LIMIT,'group count')
    ptr = [BASE+STEP*(i+(LIMIT if fmt==MX else 0)) for i in ids]
    starts = [0]
    dst = []
    for i in ids:
        dst.extend(groups[i])
        starts.append(len(dst))
    tail = starts+[len(ids)]+dst+[d//6 for d in dst]
    raw = struct.pack(f'<{len(ids)}Q{len(tail)}I',*ptr,*tail)
    require(len(raw)<=SLOT,'slot overflow')
    return fmt,len(ids),len(dst),raw


def scatter(plan,groups,expected,source,width,output):
    # Independent consumer: decode as uint32 words, not Python pointer tuples.
    fmt,ng,ne,raw = plan
    require(0<ng<=ne<=6*width and len(raw)==4*(3*ng+2+2*ne),'plan extent')
    w = struct.unpack(f'<{len(raw)//4}I',raw)
    starts = w[2*ng:3*ng+1]
    require(w[3*ng+1]==ng and starts[0]==0 and starts[-1]==ne,'plan header')
    require(len(expected)==ng and all(a<b for a,b in zip(starts,starts[1:])),'group spans')
    for j,i in enumerate(expected):
        addr = w[2*j] | w[2*j+1]<<32
        bank,off = divmod(addr-BASE,LIMIT*STEP)
        require(bank in (0,1) and off==i*STEP and fmt==(MX if bank else source),'address or type')
        lo,hi = starts[j:j+2]
        require(hi-lo==len(groups[i]),'multiplicity')
        for p in range(lo,hi):
            dest,tok = w[3*ng+2+p],w[3*ng+2+ne+p]
            require(dest<6*width and tok==dest//6 and dest==groups[i][p-lo],'scatter mismatch')
            require(output[dest] is None,'double scatter')
            output[dest] = (i,tok,fmt)


def selfcheck():
    source = (19,19)
    groups = routes([2,1,2,1,2,1,2,1],2)
    plan = pack(source,[0,1],groups)
    raw = plan[-1]
    # Corrupt pointer high half, start, ng, destination and token independently.
    for word in (1,4,7,8,11):
        bad = bytearray(raw)
        bad[word*4] ^= 1
        try:
            scatter((*plan[:-1],bad),groups,[0,1],source,2,[None]*12)
        except ValueError:
            continue
        raise ValueError('corruption accepted')
    try:
        scatter(plan,groups,[0,1],source,2,[True]*12)
    except ValueError:
        return
    raise ValueError('duplicate accepted')


def replay(records,keys,layout):
    stat = Counter()
    by_fmt = Counter()
    pool = Counter()
    peaks = Counter()
    arms = {a:Counter() for a in ('old','resident','split','mixed')}
    for r in records:
        l = r['layer']
        items = r['groups']
        chosen = [i for i,(e,_,_) in enumerate(items) if (l,e) in keys]
        if not chosen:
            continue
        _,a,b,_,size = layout[l]
        source = (a,b)
        require(0<size<STEP and size%256==0 and SOURCE<STEP and source!=MX,'layout')
        width = r['rows']
        groups = routes([n for _,n,_ in items],width)
        main = [i for i,(_,_,tier) in enumerate(items) if tier=='main']
        remote = [i for i in chosen if i not in main]
        require(all(items[i][2]=='ram' for i in remote),'unmodeled selected tier')
        rest = [i for i in main if i not in chosen]
        union = sorted(rest+chosen)
        blueprints = dict(old=[(source,main)],resident=[(source,union)],
                          split=[(source,rest),(source,chosen)],mixed=[(source,rest),(MX,chosen)])
        results = {}
        for arm,buckets in blueprints.items():
            out = [None]*(width*6)
            for fmt,ids in buckets:
                if not ids:
                    continue
                plan = pack(fmt,ids,groups)
                scatter(plan,groups,ids,source,width,out)
                _,ng,ne,raw = plan
                arms[arm].update(calls=1,groups=ng,entries=ne,upload_bytes=len(raw),over512=int(len(raw)>512),
                                 weight_bytes=ng*(SOURCE if fmt==MX else size))
                peaks['plan_bytes'] = max(peaks['plan_bytes'],len(raw))
                peaks['groups'] = max(peaks['groups'],ng)
                peaks['entries'] = max(peaks['entries'],ne)
                peaks['slot_max'] = max(peaks['slot_max'],max(d for i in ids for d in groups[i]))
            for i,dests in enumerate(groups):
                # CPU/nonmain rows remain untouched; compare per-row identity tags.
                expected = i in main if arm=='old' else i in union
                f = MX if arm=='mixed' and i in chosen else source
                for d in dests:
                    require(out[d]==((i,d//6,f) if expected else None),'arm coverage')
            results[arm] = out
        require(results['resident']==results['split'],'split IQ mismatch')
        if not remote:
            require(results['old']==results['resident'],'main match')
        selected_rows = [len(groups[i]) for i in chosen]
        stat.update(visits=1,groups=len(chosen),rows=sum(selected_rows),ram_visits=int(bool(remote)),
                    ram_groups=len(remote),ram_rows=sum(len(groups[i]) for i in remote),
                    no_rest=int(not rest),cp_envelope=int(cp(selected_rows)),single=int(width==1),
                    over32=int(sum(len(groups[i]) for i in union)>32))
        by_fmt[f'{a}/{b}'] += 1
        pool[f'{a}/{b}'] = max(pool[f'{a}/{b}'],len(union)*size)
        pool['39/39'] = max(pool['39/39'],len(chosen)*SOURCE)
        peaks['iq_weights'] = max(peaks['iq_weights'],len(union)*size)
        peaks['mx_weights'] = max(peaks['mx_weights'],len(chosen)*SOURCE)
        peaks['paired_weights'] = max(peaks['paired_weights'],len(union)*size+len(chosen)*SOURCE)
    require(all(arms['split'][x]==arms['mixed'][x]
            for x in ('groups','entries','calls','upload_bytes')), 'split accounting')
    require(arms['split']['entries']==arms['old']['entries']+stat['ram_rows'],'entry reconciliation')
    return dict(stats=stat,types=by_fmt,peaks=peaks,arms=arms,pool=pool)


def main():
    selfcheck()
    layout,_ = metadata()
    first,full = read('T099',layout)
    order = rank(first)
    result = {}
    for run in ('train','T099','T073'):
        if run=='T073':
            first,full = read(run,layout)
        block = result[run] = {}
        for j,k in enumerate((16,32)):
            records = events(first) if run=='train' else events(full,len(first))
            block[k] = replay(records,set(order[:k]),layout)
            want = {'train':[(6400,8797,21555),(11920,16120,36311)],
                    'T099':[(5227,6588,15458),(9807,12305,26939)],
                    'T073':[(12183,15269,35255),(22218,28000,60008)]}[run][j]
            require(tuple(block[k]['stats'][s] for s in ('visits','groups','rows'))==want,'T162 totals')
    pool = Counter()
    calls = 0
    for block in result.values():
        for cell in block.values():
            pool |= cell['pool']
            calls += sum(a['calls'] for a in cell['arms'].values())
    result['budget'] = dict(pool=pool,pool_bytes=sum(pool.values()),plan_checks=calls)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
