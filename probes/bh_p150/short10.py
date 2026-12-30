"""Frozen short, temperature-zero T389 code/review + one T391 math request. No grading."""
import sys,json
from pathlib import Path
base=Path(__file__).resolve().parents[2]/'.scratch'
sys.path.insert(0,str(base.parent/'probes/engine_a'))
import client
from suite import payload,blob,sha
pin='035965b1ced08199a3c6e77895f77a3d3e0e9923ae1e1ff02e0f686da099389a'

def suite10():
    a=(base/'T378/prompts.json').read_bytes();b=(base/'T390/prompts.json').read_bytes()
    client.need(sha(a)=='d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0' and sha(b)=='6acd85df36831554edfd89298e60e0b2a11f5e8bdc0c3634604db1b88e9f6500','frozen input')
    rows={**json.loads(a)['rows'],**json.loads(b)['rows']};cases={}
    for name,cap in [('S0',192),('S1',512),('S2',512),('M00',128),('L2',96),('L8',96)]:
        r=rows[name];client.need(r['id']==name and cap<=r['cap'] and sha(blob(payload(r)))==r['request_sha'],'case '+name)
        r['cap']=cap;r['request_sha']=sha(blob(payload(r)));cases[name]=r
    plan=dict(rows=cases,plans=dict(forward=list(cases)));digest=sha(blob(plan))
    client.need(pin is None or pin==digest,'short freeze');return plan,digest
if __name__=='__main__':
    plan,digest=suite10()
    if len(sys.argv)==1:print(digest,[(k,r['prompt_n']) for k,r in plan['rows'].items()])
    else:
        client.need(pin==digest,'pin');client.suite=lambda:plan;client.order=lambda mode:plan['plans'][mode]
        client.main(sys.argv[1],int(sys.argv[2]))
