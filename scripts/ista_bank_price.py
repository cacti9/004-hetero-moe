"""T331: independent frozen-GPU bank/no-bank forks; aggregate-only CPU replay."""
import json
from pathlib import Path
from ista_duplicate_price import checks
from ista_frozen_ram import simulate
from ista_profile_ram import profile, bank_choices, raw
from ista_variable_ram import span
from ista_bypass_screen import metadata, read, visit_data, train_ranks, require

ROOT = Path(__file__).resolve().parents[1]

def main():
    count = checks()
    orders = profile(); layout, scopes = metadata(); blobs = [x[-1] for x in layout]
    first099, _ = read('T099', layout); trained = train_ranks(first099)
    old = json.loads((ROOT/'.scratch/T309/aggregate.json').read_text())
    prior = json.loads((ROOT/'.scratch/T314/aggregate.json').read_text())
    out = {'reference_cases': count, 'allocation': {}, 'runs': {}, 'thresholds': {}}
    for cap in range(175,205):
        out['allocation'][cap] = {'raw': raw([cap]*40,blobs), 'padded': span([cap]*40,blobs)}
    for run in ('T099','T073'):
        first, full = read(run,layout); train = visit_data(first); held = visit_data(full,len(first))
        result = out['runs'][run] = {'bank': {}, 'none': {}, 'lru204': {}}
        def replay(cap, redundant, bank):
            states = []
            for order in orders:
                s = {e:0 for e in order[33:33+cap]}
                for i,e in enumerate(order[33:57],1): s[e]=i
                require(len(s)==cap and len(s.keys() & set(order[33:57]))==24, 'initial state')
                states.append(s)
            a, clocks = simulate(train,states,orders,bank,blobs,redundant,[24]*40,True)
            b, _ = simulate(held,states,orders,bank,blobs,redundant,clocks,True)
            require(b['visits']==(24920 if run=='T099' else 57600), 'held visits')
            return {'first':dict(a),'held':dict(b)}
        for cap in range(175,205):
            bank = bank_choices(orders,trained,scopes['iq'],33,[cap]*40)['profile']
            result['bank'][cap] = replay(cap,True,bank)
            result['none'][cap] = replay(cap,True,{})
            require(result['none'][cap] == prior['runs'][run][str(cap)], 'T314 full reconciliation')
        result['lru204'] = replay(204,False,{})
        for policy,card,entry in [('lru','none',result['lru204']),('redundant','none',result['none'][204]),('redundant','profile',result['bank'][204])]:
            require(entry['held']==old['runs'][run]['uniform'][policy][card], 'T309 held reconciliation')
    for reference in ('lru204','duplicate204'):
        out['thresholds'][reference] = {}
        for scope in ('both','held'):
            phases = ('first','held') if scope=='both' else ('held',)
            failures = {}; passing=[]
            for cap in range(175,205):
                bad=[]
                for run in ('T099','T073'):
                    r=out['runs'][run]; base=r['lru204'] if reference=='lru204' else r['none'][204]
                    for phase in phases:
                        for metric in ('bytes','active'):
                            if r['bank'][cap][phase][metric] > base[phase][metric]: bad.append(f'{run}:{phase}:{metric}')
                if bad: failures[cap]=bad
                else: passing.append(cap)
            out['thresholds'][reference][scope]={'smallest':min(passing) if passing else None,'passing':passing,'failures':failures}
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
