"""T175: equal static host cuts, with spill and one BFP8_B card. Aggregates only."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_static_frontier import read, visit_data, COST
from ista_exclusive import BUDGET, EXPERT, HOST, MAIN, MAX_TT, metadata, padded, require

SIZE = EXPERT['888']
CHARGES = {'fast': [200000]*4, 'median': COST['T105'],
           'p95': [408673,398764,406444,418314], 'slow': [600000]*4}


def train_ranks(first):
    rng = random.Random(75)
    ranks = []
    for visits in visit_data(first):
        counts = Counter(e for groups,_ in visits for e,_,_ in groups)
        order = list(range(384))
        rng.shuffle(order)
        order.sort(key=counts.__getitem__)
        ranks.append({e:i for i,e in enumerate(order)})
    return ranks


def plan(blobs, scope, host, cut, policy):
    # Prefix of cold ranks is the entire non-main/non-RAM pool.
    spill = MAX_TT-host
    slots = raw = release = 0
    maps = []
    for layer,b in enumerate(blobs):
        d = cut if layer in scope else 0
        end = spill+d
        a,z = {'none':(0,0), 'cold':(0,d), 'tail':(spill,end), 'full':(0,end)}[policy]
        if layer not in scope:
            a = z = 0
        homes = ['file']*end + ['ram']*(host-d) + ['main']*MAIN
        homes[a:z] = ['tt']*(z-a)
        require(len(homes)==384 and homes.count('main')==31 and homes.count('ram')==host-d
                and 0<=host-d<=host and homes.count('file')==end-(z-a), 'exclusive homes')
        slots += homes.count('tt')
        maps.append(homes)
        raw += d*b
        release += padded((host+1)*b)-padded((host-d+1)*b)
    return maps, dict(slots=slots, device_bytes=slots*SIZE, raw_cut=raw, padded_cut=release)


def score(visits, ranks, scope, maps):
    count = Counter(main=0,ram=0,file=0,tt=0)
    for layer in sorted(scope):
        for groups,deadline in visits[layer]:
            tt = []
            files = 0
            for e,rows,_ in groups:
                home = maps[layer][ranks[layer][e]]
                count[home] += 1
                count[home+'_rows'] += rows
                files += home=='file'
                if home=='tt':
                    tt.append((rows-1).bit_length())
            count.update(visits=1,groups=len(groups),file_active=files>0,tt_active=bool(tt),
                         both=bool(files and tt),tt_over_two=len(tt)>2)
            if not tt:
                continue
            for name,charges in CHARGES.items():
                ns = sum(charges[i] for i in tt)
                count[name+'_ns'] += ns
                count[name+'_fit'] += ns<=deadline
                count[name+'_excess_ns'] += max(0,ns-deadline)
    require(count['groups']==sum(count[t] for t in ('main','ram','file','tt')), 'group conservation')
    return count


def main():
    layout,scopes = metadata()
    blobs = [r[-1] for r in layout]
    four = {l for c in range(2) for l in sorted(i for i in scopes['anchors'] if i//20==c)[:2]}
    require(len(four)==4 and four<scopes['iq'] and BUDGET//SIZE==856, 'geometry')
    out = dict(charges_ns=CHARGES, budget=BUDGET, expert_bytes=SIZE)
    for run,host in HOST.items():
        first,full = read(run,layout)
        ranks = train_ranks(first)
        visits = visit_data(full,len(first))
        result = out[run] = dict(train_bytes=len(first), reconciled=True,
                                 original_span=sum(padded((host+1)*b) for b in blobs))
        for scope,cuts in ((four,[16,48,80]), (scopes['iq'],[48])):
            block = result[len(scope)] = {}
            base = block['baseline'] = score(visits,ranks,scope,plan(blobs,scope,host,0,'none')[0])
            for d in cuts:
                rows = block[d] = {}
                for policy in ('none','cold','tail','full'):
                    maps,ledger = plan(blobs,scope,host,d,policy)
                    rows[policy] = ledger
                    require(ledger['padded_cut']==rows['none']['padded_cut'], 'unmatched cut')
                    if ledger['device_bytes']>BUDGET:
                        require(policy=='full' and len(scope)==16,'unexpected overflow')
                        ledger['infeasible'] = True
                        continue
                    held = ledger['held'] = score(visits,ranks,scope,maps)
                    require(held['file']+held['tt']==rows['none']['held']['file'], 'pool split')
                    if policy=='tail':
                        require(all(held[k]==base[k] for k in ('file','file_rows','file_active')), 'tail spill')
                require(rows['cold']['slots']==rows['tail']['slots']==len(scope)*d,'partial slots')
    print(json.dumps(out,indent=2))


if __name__=='__main__':
    main()
