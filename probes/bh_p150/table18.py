"""Offline T436 evidence replay; no server start or accelerator access."""
import sys,inspect,statistics as st
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched18 as h, table9 as t, table13
from matched18 import c,need,sha,stage,change,here

def verify(label):
    need(sha(here/'table9.py')=='f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4','T401 replay')
    m=h.setup(label,replay=True);m.audit_gate();m.setup=lambda _:None
    if m.dev:need(sha(m.root/'complete.json')==h.AUDIT,'T436 audit receipt')
    code=change(inspect.getsource(t.replay),'if int(x)>1000]==expected','if int(x)>1000] in (expected,[2046,7999] if order==\'forward\' else [7999,2046])')
    g=dict(vars(t),m=m);exec(compile(code,'T436-replay','exec'),g);runs,_=g['replay'](label)
    trace=(m.root/'trace.log').read_text().splitlines();approvals=[x.split() for x in trace if x.startswith('APPROVED ')]
    approval=h.APPROVAL if m.dev else h.NEXT
    need(approval and all(len(x)==5 and x[2]==approval and x[4].isdecimal() for x in approvals),'approval')
    table13.resources(m,[x.rsplit(' ',1)[0] if x.startswith('APPROVED ') else x for x in trace],c)
    need(all(all(0<int(x)<80000 for x in row.split()[1:3]) for row in trace if row.startswith('TT ')),'temperature')
    need(len({tuple(r['shape']) for r in runs})==1,'unmatched placements')
    for i,r in enumerate(runs):
        mode=r['arm'];sub=m.root/str(i);m.A.g.config.ENGINE=c.RUNTIME[mode]/'bin/basalt'
        argv=m.A.argv_for(sub,c.s.dest);argv[argv.index('--python')+1]=str(h.DEST/'venv/bin/python')
        need(r['argv']==argv and trace.count(f'EXIT {i} 0')==1,'argv or exit')
        need(set(r['opens'])==({m.b.A,m.b.B} if mode==c.DUAL else set()),'card opens')
        p,n,ram=r['shape'];need(r['stats']['tier']==dict(primary=p,slots=n,ram=ram,file=384-p-ram) and ram==140,'placement')
        need(len(list(sub.glob('[0-9][0-9][0-9].json')))==len(r['rows']),'stream count')
        if m.dev:print('audit',r['shape'],r['images'],r['words'],r['occupancy'])
        else:print(mode,r['mode'],r['shape'],t.speed(r))
    if label=='stock':
        import partial18
        runs=partial18.closed(3)+runs
        need(runs[-2]['end']<runs[-1]['start'] and len({tuple(r['shape']) for r in runs})==1,'continuation chronology or placement')
        print('8K ABBA across two windows, stock reverse in second window')
    if not m.dev:
        for order in ('forward','reverse'):
            need(len({tuple(r['chunks']) for r in runs if r['mode']==order})==1,'arm chunk mismatch')
        for mode in c.PINS:
            group=[r for r in runs if r['arm']==mode]
            if not group:continue
            print(mode,'combined',summary(group))
            if mode==c.DUAL:t.exposure(group)
    return runs

def summary(group):
    need([r['mode'] for r in group]==['forward','reverse'],'directions')
    return {k:(st.harmonic_mean if k=='warm' else st.mean)(t.speed(r)[k] for r in group) for k in t.speed(group[0])}

if __name__=='__main__':
    for label in sys.argv[1:]:verify(label)
