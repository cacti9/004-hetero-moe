"""Pooled T389 results; prior measurements, not simultaneous retests."""
from pathlib import Path
import json, statistics as st,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from matched15 import need,sha,base
from table9 import speed
from p150_hybrid import SPEED

def compare(task,label,pin):
    path=base/task/label/'complete.json'
    need(sha(path)==pin,'wrong '+str(path))
    runs=json.loads(path.read_bytes())['runs']
    if task=='T402':runs=[r for r in runs if r['arm']=='speed2']
    need([r['mode'] for r in runs]==['forward','reverse'] and all(len(r['rows'])==17 for r in runs),'plan')
    stats=[speed(r) for r in runs]
    merged={k:(st.harmonic_mean if k=='warm' else st.mean)(s[k] for s in stats) for k in stats[0]}
    card,total,*_=map(sum,zip(*(r['exposure'] for r in runs)))
    print(task,label,'warm pair',*[round(s['warm'],3) for s in stats])
    if task=='T420':
        routes,mx,iq=map(sum,zip(*(r['hybrid'] for r in runs)))
        need(total==routes and card+mx+iq<=routes,'mixed decode')
        print('routes',total,'mx',mx,'bh',card,'iqgpu',iq,'other',total-mx-iq-card)
        print('percent MX/BFP4/both/IQ GPU/rest',*[round(100*x/total,3) for x in (mx,card,card+mx,iq,total-mx-iq-card)])
    else:print('percent BFP4',round(100*card/total,3))
    print(' | '.join(k+' %.2f'%v for k,v in merged.items()))

if __name__=='__main__':
    compare('T402','speed','d8123a1f12ae93fba6a092a0b75c4b5b69286c1a6bc61616b2b6add61caab247')
    for t,pins in [('T416',['32cb846a646c526caf978566424e00cc3e8efb76bc7af8070efbd13934bb0853','f33bef030af7afa260209b6cb664038157660b269b6e14314e837d286c3de5df']),('T418',['dee48ef8c665f50277a5682bd62b662d3ccd5ea26c3f4b22f3618a0d0cdbd958','979cd0dfaed38a006b926624d5276d5b75476f8e639ab6485e6ccb938934ed99']),('T420',SPEED)]:
        for label,pin in zip(('speed','long'),pins):compare(t,label,pin)
