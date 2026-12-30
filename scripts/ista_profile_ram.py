"""T298. Freeze one no-card 57GiB variable vector, then test two history transfers."""
import sys,struct,json
from pathlib import Path
from hashlib import sha256
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from ista_variable_ram import losses,span,padded
from ista_bypass_screen import prepare,warm,evaluate,metadata,train_ranks,read,visit_data,MAX_TT,require


def profile():
    data=(ROOT/'.scratch/T041/data/profiles/deepseek41-40x384.prof').read_bytes()
    require(sha256(data).hexdigest()=='4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4','T041 profile')
    require(struct.unpack_from('<5I',data)==(1,40,384,15360,15360),'header')
    pairs=[[] for _ in range(40)]
    for l,e in struct.iter_unpack('<HH',data[20:20+4*15360]):pairs[l].append(e)
    require(all(sorted(p)==list(range(384)) for p in pairs),'permutation')
    return pairs


def raw(caps,blobs):return sum((h+1)*b for h,b in zip(caps,blobs,strict=True))


def allocate(train,ranks,blobs):
    # As T290 except each extra home must also fit the raw unpadded ceiling.
    stock=[204]*40;budget=span(stock,blobs);limit=raw(stock,blobs)
    loss=losses(train,ranks,blobs);caps=[150]*40
    while True:
        used=span(caps,blobs);unrounded=raw(caps,blobs);choices=[]
        for l,h in enumerate(caps):
            if h>=222:continue
            b=blobs[l];cost=padded((h+2)*b)-padded((h+1)*b)
            if used+cost>budget or unrounded+b>limit:continue
            gain=loss[l][MAX_TT-h]-loss[l][MAX_TT-h-1]
            choices.append((gain/cost,gain,-cost,-l))
        if not choices:break
        caps[-max(choices)[-1]]+=1
    ledger=dict(caps=caps,raw=raw(caps,blobs),padded=span(caps,blobs),raw_slack=limit-raw(caps,blobs),padded_slack=budget-span(caps,blobs))
    require(0<=ledger['raw_slack']<=16*2**20 and 0<=ledger['padded_slack']<=16*2**20,'equal budget')
    return ledger


def bank_choices(pairs,trained,iq,primary,caps):
    banks={'none':{},'profile':{},'trained':{}}
    for l in sorted(iq):
        tail=pairs[l][primary+caps[l]:]
        banks['profile'][l]=set(tail[:48]);banks['trained'][l]=set(sorted(tail,key=trained[l].__getitem__,reverse=True)[:48])
    require(all(sum(map(len,bank.values()))==768 for name,bank in banks.items() if name!='none'),'bank size')
    return banks


def main():
    profile_order=profile();layout,scopes=metadata();blobs=[b[-1] for b in layout]
    first,data=read('T099',layout);training=visit_data(first);trained=train_ranks(first)
    ledger=allocate(training,trained,blobs)
    out={'plan':ledger};designs={}
    for p in (31,33):
        # Shift all ranks so the non-primary boundary remains MAX_TT in the T295 reader.
        ranks=[{e:MAX_TT+p-i-1 for i,e in enumerate(layer)} for layer in profile_order]
        for name,caps in [('uniform',[204]*40),('variable',ledger['caps'])]:
            banks=bank_choices(profile_order,trained,scopes['iq'],p,caps)
            designs[p,name]=(ranks,caps,banks)
    for run in ('T099','T073'):
        if run=='T073':first,data=read(run,layout)
        train=visit_data(first);held=visit_data(data,len(first));offsets=list(map(len,train))
        result=out[run]={}
        for (p,name),(ranks,caps,banks) in designs.items():
            section=result.setdefault(p,{});warm_start,_=warm(prepare(train,ranks),ranks,caps)
            observed=prepare(held,ranks);arms=section[name]={}
            for policy,bank in banks.items():
                # Among qualifying bank misses, serve the hottest by fixed stock profile.
                c=arms[policy]=evaluate(observed,ranks,blobs,warm_start,bank,offsets)
                require(c['visits']==(24920 if run=='T099' else 57600),'visits')
                require(c['cpu_candidates']==section['uniform']['none']['cpu_candidates'],'same primary hits')
                if policy!='none':c['pass']=all(c[k]*100<=arms['none'][k]*95 for k in ('bytes','active'))
            if name=='variable':arms['none']['pass']=all(arms['none'][k]<section['uniform']['none'][k] for k in ('bytes','active'))
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
