"""T195: read-only ABBA receipts, not a launcher. Output only aggregate diagnostics."""
import json
import re
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import ista_budget_guard as g

G=2**30

def arm(label):
    folder=g.ROOT/label
    data=json.loads((folder/'complete.json').read_text())
    flags=g.config.plan(label)
    log=(g.ROOT/(label+'.log')).read_text()
    g.require(log.endswith('server exit 0\n') or log.endswith('validated clean arm '+label+'\n'),'no final marker')
    g.require(data['label']==label and log.count('server exit 0\n')==1 and log.count('validated clean arm '+label+'\n')==1,'close')
    eng,=folder.glob('.cache/basalt/*/engine.log')
    text=eng.read_text()
    tier=g.placements(text,flags)
    g.require(tier==data['tier'],'tier')
    g.budget_metrics((folder/'budget-metrics.txt').read_text(),flags,tier)
    reads=int(g.match(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',text))
    lookups,pct=g.match(r'TIER final: (\d+) lookups: .*?CPU \(file ([0-9.]+)%\); promoted',text)
    g.require(reads==data['read_blobs'],'expert reads')
    rows=[json.loads(s) for s in log.splitlines() if s.startswith('{')]
    mem=[r for r in rows if 'sample' in r]
    gpu=[r for r in rows if 'phase' in r]
    g.require([r['sample'] for r in mem]==[r['phase'] for r in gpu] and mem[0]['sample']=='pre' and mem[-1]['sample']=='post','sampling')
    g.require(all(not r['swap'] and not any(r['events'].values()) for r in mem),'pressure')
    g.require(all(not any(r['endpoint_aer']) for r in gpu),'aer')
    mo={}; io=[]; pids=set()
    for phase in ('ready','after-first','after-second'):
        m,=[r for r in mem if r['sample']==phase]
        s,=[r for r in gpu if r['phase']==phase]
        pid,_,rss,rb=[p for p in s['processes'] if str(p[0])==s['compute']][0]
        pids.add(pid); io.append(rb)
        mo[phase]=[x/G for x in (m['pss'],rss,m['memory']['anon'],m['memory']['file']-m['memory']['shmem'],m['current'])]
    g.require(len(pids)==1 and io==sorted(io),'PID counters')
    t={}
    for phase,n in [('first',512),('second',2048)]:
        out=g.result(folder,phase,n)
        g.require(out==data['requests'][phase],'request')
        v=out['timings']
        t[phase]=[out['ttft'],out['e2e'],v['predicted_ms']/1000,n*1000/v['predicted_ms'],v['decode_windows'],v['draft_n_accepted'],v['draft_n'],out['sha256'][:12]]
    print(label,tier, 'reads/lookups/file%',reads,lookups,pct)
    for phase,values in mo.items(): print(phase, 'pss/rss/anon/nonshm-file/current GiB',*(round(v,3) for v in values))
    print('peak GiB',round(mem[-1]['peak']/G,3),'read delta GiB',*[round((b-a)/G,3) for a,b in zip(io,io[1:])], 'min available MiB',min(r['available_mib'] for r in gpu),'max temp',max(float(r['gpu'][3]) for r in gpu),'global swap delta pages',{k:v-mem[0]['vm'][k] for k,v in mem[-1]['vm'].items()})
    for phase,values in t.items(): print(phase,*[round(v,4) if isinstance(v,float) else v for v in values])
    return dict(pss=mo['after-second'][0], anon=mo['after-second'][2], reads=reads, lookups=int(lookups), storage=(io[-1]-io[0])/G, second=t['second'][2], ttft=t['second'][0], e2e=t['second'][1], start=gpu[0]['monotonic'],end=gpu[-1]['monotonic'])


def main():
    runs=[arm(label) for label in ('a1','b1','b2','a2')]
    g.require(all(a['end']<b['start'] for a,b in zip(runs,runs[1:])),'overlap')
    for bud,values in [('62',runs[::3]),('57',runs[1:3])]:
        d={k:mean(v[k] for v in values) for k in values[0] if k not in ('start','end')}
        print(bud,'means',d,'pooled long tok/s',2048/d['second'],'reads/lookup',d['reads']/d['lookups'])


if __name__=='__main__': main()
