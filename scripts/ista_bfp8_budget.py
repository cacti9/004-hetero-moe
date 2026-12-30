"""T105: serial service vs fixed historical host intervals, not decode speed."""
import csv,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ista_exclusive as ex

base=ex.ROOT/'.scratch/T104/authorized-expert-bfp8'
ex.require('ALL FOUR MATCHED EXPERT CASES PASSED' in (base/'sequence.log').read_text(),'device gates')
old=json.loads((ex.ROOT/'.scratch/T103/aggregate.json').read_text())
times={}
for n in (1,2,4,8):
    with (base/f'r{n}/paired-ns.csv').open() as f: pairs=list(csv.DictReader(f))
    ex.require(len(pairs)==200 and all(int(p['trial'])==i for i,p in enumerate(pairs)),'pairs')
    t=sorted(int(p['staged']) for p in pairs)
    times[n]=(t[99],t[189])
layout,scopes=ex.metadata()
scope=scopes['anchors']
out={'charges_ns':times}
for run,host in ex.HOST.items():
    visits,rank=ex.observations(run,scope)
    out[run]={}
    for k in (151,180,200,227,285):
        st=ex.storage(layout,scope,host,k)
        ex.require('888' in st['card_bytes'],'capacity')
        stats=ex.Counter()
        for l,groups,d,f,_ in visits:
            selected=[times[1<<(r-1).bit_length()] for e,r,_ in groups if rank[l][e]<k]
            if not selected: continue
            stats.update(visits=1,groups=len(selected))
            for tag,charges in zip(('p50','p95'),zip(*selected)):
                cost=sum(charges)
                stats[tag+'_service_ns']+=cost
                for label,interval in [('drain',d),('file',f)]:
                    stats[tag+'_'+label+'_fit']+=cost<=interval
                    stats[tag+'_'+label+'_over_ns']+=max(0,cost-interval)
        if str(k) in old[run]['six']:
            prev=old[run]['six'][str(k)]['totals']
            ex.require(all(prev['tt_'+a]==stats[a] for a in ('groups','visits')),'T103 match')
        stats['span_gib']=st['delta_padded']/2**30
        out[run][k]=stats
print(json.dumps(out,indent=2))
