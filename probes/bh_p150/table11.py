"""Offline Phase 11 comparisons, time-matched within the same frozen requests, not across dates."""
import json,statistics as st,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lite11 as lab,table9 as t
from lite11 import need,sha,base,stage

refs=[('T389/live','d7dab271cf76462e3f27c8b3e3adbb334478760aa58fdbd132eba75b4176a583','A'),
      ('T402/speed','d8123a1f12ae93fba6a092a0b75c4b5b69286c1a6bc61616b2b6add61caab247','speed2'),
      ('T402/ram','0b2a70bb0c8c3b197c5d751962a773b86cf09d88427813d8640600f952250bb2','ram2'),
      ('T408/bench','a100053f254755fbf03dedd1d00684d1e5bd2451d0b1b6b5ab63a577834c9569','ram2-lite')]

def compare():
    for label in ('audit','bench'):
        m=lab.setup(label);m.setup=lambda _:None
        t.m=m
        runs,_=t.replay(label)
        if m.dev:
            need(sha(m.root/'complete.json')==lab.AUDIT,'audit receipt')
            print('images, words',runs[0]['images'],runs[0]['words'])
    for name,pin,mode in refs:
        root=base/name;receipt=root/'complete.json';need(sha(receipt)==pin,'reference')
        data=json.loads(receipt.read_bytes());need(data['plan']==m.pin,'T389 freeze')
        pair=[r for r in data['runs'] if r['arm']==mode]
        need([r['mode'] for r in pair]==['forward','reverse'],'order')
        for r in pair:
            need(list(r['rows'])==m.plan['plans'][r['mode']] and not r['stats']['drops'],'requests')
        trace=(root/'trace.log').read_text().splitlines()
        samples=[json.loads(x) for x in trace if x.startswith('{"sample"')]
        need(samples and all(not x['swap'] and not any(x['events'][k] for k in ('max','oom','oom_kill')) for x in samples),'pressure')
        if mode==lab.LITE:
            need(pair==runs,'bench receipt')
            avail=[int(x.split()[1])/2**30 for x in trace if x.startswith('AVAILABLE ')]
            print('host available GiB first/min/last',avail[0],min(avail),avail[-1])
            for r in runs:print(r['mode'],t.speed(r))
        values={k:(st.harmonic_mean if k=='warm' else st.mean)(t.speed(r)[k] for r in pair) for k in t.speed(pair[0])}
        print(mode,' '.join(f'{k}={v:.5f}' for k,v in values.items()),'cohort_peak',max(x['peak'] for x in samples)/2**30)
        if mode!='A':t.exposure(pair)

if __name__=='__main__':compare()
