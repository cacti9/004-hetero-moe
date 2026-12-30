"""Offline replay only. --check measures the sealed T389 records, not T420."""
import json, statistics as st, sys, types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched15 as h
import table9 as t
from table13 import resources
from matched15 import base, here, need, sha


def guards():
    need(sha(here/'table9.py') == 'f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4' and
         sha(here/'table13.py') == 'efaaaef641456f6887ff4e1509b3f2a10367fe0eca519af57881ffa97bcd60a5', 'replay drift')


def historical():
    guards()
    m = h.setup('speed',replay=(h.stage/'prior-service.py').exists())
    root = base/'T389/live'
    need(sha(root/'complete.json') == 'd7dab271cf76462e3f27c8b3e3adbb334478760aa58fdbd132eba75b4176a583', 'T389 seal')
    data = json.loads((root/'complete.json').read_bytes())
    need(data['plan'] == m.pin and len(data['runs']) == 6, 'T389 workload')
    for i,r in enumerate(data['runs']):
        sub = root/str(i)
        need(json.loads((sub/'run.json').read_bytes()) == r and list(r['rows']) == m.plan['plans'][r['mode']], 'T389 order')
        for j,(name,row) in enumerate(r['rows'].items()):
            raw = (sub/f'{j:03}.json').read_bytes()
            need(m.w.sha(raw) == r['hashes'][j] and m.A.client.validate(m.plan['rows'][name],json.loads(raw)) == row, 'T389 stream')
        print('T389',i,r['arm'],r['mode'],t.speed(r))


def verify(label):
    guards()
    h.pinned()
    m = h.setup(label,replay=(h.stage/'prior-service.py').exists())
    m.audit_gate()
    if m.dev:
        pin = h.AUDIT8 if label == 'audit8' else h.AUDIT
        if pin:
            need(sha(m.root/'complete.json') == pin, 'audit receipt')
    # Use table9 unchanged, but with our phase-local supervisor. Its setup is
    # already complete; don't reset to the historical T401 paths or schedule.
    m.setup = lambda _: None
    replay = types.FunctionType(t.replay.__code__,dict(vars(t),m=m))
    runs,_ = replay(label)
    trace = (m.root/'trace.log').read_text().splitlines()
    resources(m,trace,h)
    for line in trace:
        if line.startswith('TT '):
            a,b,ha,hb = map(int,line.split()[1:])
            need(0 < a < 80000 and 0 < b < 80000, 'P150 temperature')
    for i,r in enumerate(runs):
        sub = m.root/str(i)
        need(r['argv'] == m.A.argv_for(sub,h.PACK) and trace.count(f'EXIT {i} 0') == 1, 'launch or exit')
        need(set(r['opens']) == {m.b.A,m.b.B} and r['shape'] == [12,32,210], 'binding or geometry')
        need(r['stats']['tier'] == dict(primary=12,ram=210,file=162,slots=32) and
             {(v['primary'],v['slots']) for v in r['stats']['attachments']} == {(12,32)}, 'placement')
        need(len(list(sub.glob('[0-9][0-9][0-9].json'))) == len(r['rows']), 'extra streams')
        print(label,i,r['mode'],'routes',r['exposure'],'logical',r['logical'],'peer',r['peer'])
        if m.dev:
            print('images/words',r['images'],r['words'],'writers',r['writers'],'occupancy',r['occupancy'])
            print('L33 exact', [x for x in r['exact'] if x[0] and x[2] >= 240])
        else:
            print(label,i,r['mode'],t.speed(r))
    t.exposure(runs)
    if not m.dev:
        print(label,'combined', {k:(st.harmonic_mean if k == 'warm' else st.mean)(t.speed(r)[k] for r in runs)
                                 for k in t.speed(runs[0])})
    return runs


if __name__ == '__main__':
    label, = sys.argv[1:]
    if label == '--check':
        historical()
    else:
        verify(label)
