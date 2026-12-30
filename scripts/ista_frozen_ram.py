"""T309: fixed GPU replay; aggregate-only, independent policy histories."""
import json
from collections import Counter
from pathlib import Path
from ista_profile_ram import profile, allocate, bank_choices
from ista_bypass_screen import metadata, read, visit_data, train_ranks, require

ROOT = Path(__file__).resolve().parents[1]


def step(state, visit, gpu, copies, rank, clock, bank, redundant):
    ids = {e for e, _, _ in visit}
    require(len(ids) == len(visit), 'unique group')
    hits = ids & state.keys()
    for e in hits:
        state[e] = clock
    missing = [e for e, _, _ in visit if e not in gpu and e not in state]
    picked = max((e for e in missing if e in bank), key=rank.__getitem__, default=None)
    for e in missing:
        if e == picked:
            continue
        eligible = state.keys() - ids
        require(bool(eligible), 'no unprotected victim')
        duplicates = eligible & copies
        pool = duplicates if redundant and duplicates else eligible
        victim = min(pool, key=lambda x: (state[x], x))
        del state[victim]
        state[e] = clock
    return len(ids & gpu), len(hits - gpu), len(missing) - (picked is not None), int(picked is not None)


def tests():
    rank = {i:i for i in range(10)}
    for redundant, expected in ((False, {1,2,3}), (True, {0,2,3})):
        s = {0:0, 1:1, 2:2}
        require(step(s, [(2,1,None),(3,1,None)], set(), {1}, rank, 3, set(), redundant) == (0,1,1,0), 'accounting')
        require(set(s) == expected, 'victim policy')
    s = {0:0,1:0,2:0}
    step(s, [(0,1,None),(3,1,None)], {0}, {0}, rank, 1, set(), True)
    require(set(s)=={0,2,3} and s[0]==1, 'protected GPU hit and tie')
    s = {0:0,1:0}; result=step(s, [(2,1,None),(3,1,None)], set(), set(), rank, 1, {2,3}, False)
    require(result==(0,0,1,1) and set(s)=={1,2}, 'one credit')
    step(s, [(3,1,None)], {3}, {3}, rank, 2, set(), False)
    require(3 not in s, 'GPU hit no refill')


def simulate(visits, states, orders, banks, blobs, redundant, clock_start, collect):
    totals=Counter(); clocks=[]
    for l,layer in enumerate(visits):
        state=states[l]; order=orders[l]; gpu=set(order[:57]); copies=set(order[33:57]); rank={e:384-i for i,e in enumerate(order)}
        bank=banks.get(l,set()); clock=clock_start[l]
        if collect: totals['duplicates_start']+=len(state.keys() & copies)
        for groups,_ in layer:
            clock+=1
            g,r,f,t=step(state,groups,gpu,copies,rank,clock,bank,redundant)
            if collect:
                totals.update(visits=1, groups=len(groups), gpu=g, ram=r, file=f, tt=t, bytes=f*blobs[l], active=int(f>0), duplicate_slot_visits=len(state.keys() & copies))
        if collect: totals['duplicates_end']+=len(state.keys() & copies)
        clocks.append(clock)
    if collect:
        require(totals['groups']==sum(totals[k] for k in ('gpu','ram','file','tt')), 'conservation')
    return totals,clocks


def main():
    tests(); orders=profile(); layout,scopes=metadata(); blobs=[x[-1] for x in layout]
    first099,_=read('T099',layout); trained=train_ranks(first099)
    ledger=allocate(visit_data(first099),trained,blobs)
    out={'plan':ledger,'runs':{},'synthetic_checks':'passed'}
    for run in ('T099','T073'):
        first,full=read(run,layout); train=visit_data(first); held=visit_data(full,len(first)); result=out['runs'][run]={}
        for name,caps in (('uniform',[204]*40),('variable',ledger['caps'])):
            banks=bank_choices(orders,trained,scopes['iq'],33,caps)
            table=result[name]={}
            for policy in ('lru','redundant'):
                table[policy]={}
                for card in ('none','profile'):
                    states=[]
                    for order,cap in zip(orders,caps,strict=True):
                        state={e:0 for e in order[33:33+cap]}
                        for i,e in enumerate(order[33:57],1):state[e]=i
                        require(len(state)==cap and len(state.keys() & set(order[33:57]))==24,'initial slots')
                        states.append(state)
                    bank=banks[card]
                    _,clocks=simulate(train,states,orders,bank,blobs,policy=='redundant',[24]*40,False)
                    c,_=simulate(held,states,orders,bank,blobs,policy=='redundant',clocks,True)
                    require(c['visits']==(24920 if run=='T099' else 57600), 'visits')
                    table[policy][card]=dict(c)
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
