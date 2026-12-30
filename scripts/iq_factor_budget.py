"""M09 T110. Aggregate only: storage possibilities, marginal cycles, frozen A02 demand."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ista_exclusive as ex

TILES=3*160*72
WEIGHTS=TILES*1024
# byte costs per eight K32 x N32 tiles; 32 binary16 d plus 8*32 four-bit selectors
SIDE=32*2+8*32//2
SLABS={'original':1600,'BFP2_lossy':320*8,'codes_only_plus_side':256*8+SIDE,
       'ternary_plus_side':320*8+SIDE,'scale_fp32_signed_offset_bit':320*8+8*(32*4+4),
       'scale_and_offset_fp32':320*8+8*32*8,'BFP8':1088*8}
assert SIDE==192 and TILES%8==0
OTHER=(512*TILES+512*(2*72+2*72+72+160))
assert OTHER+TILES*320==29020160

def storage(slab):
    # Round each separately fetchable slab, including any partial last 64 B line.
    size=TILES//8*((slab+63)//64*64)
    slots=ex.BUDGET//size
    return dict(bpw=8*size/WEIGHTS,bytes=size,MiB=size/2**20,payload=OTHER+size,
                card_slots=slots,uniform_40=slots//20,uniform_16=min(353,slots//8),
                uniform_9_7=[min(353,slots//n) for n in (9,7)])


def screen(visits,ranks,k):
    active=[]
    for layer,groups,drain,file_done,_ in visits:
        n=sum(ranks[layer][e]<k for e,_,_ in groups)
        if n: active.append((n,drain,file_done))
    budgets=ex.quantiles([f/n/1000 for n,d,f in active])
    return dict(groups=sum(n for n,d,f in active),visits=len(active),file_us_per_group=budgets,
                scenarios={str(us):dict(fit_pct=100*sum(n*us*1000<=f for n,d,f in active)/len(active),
                    excess_s=sum(max(0,n*us*1000-f) for n,d,f in active)/1e9) for us in [271.583,350,390.623]})


def main():
    result={'storage':{k:storage(v) for k,v in SLABS.items()}}
    # Historical medians, not an instruction throughput assumption.
    critical_k=160+160+72+72
    result['marginal_cycles_per_K32']={label:(b-a)*800/critical_k for label,a,b in
         [('resident_r1',191.331,309.423),('staged_r1',271.583,390.623),('resident_r8',190.982,309.462)]}
    layout,scopes=ex.metadata(); iq=scopes['iq']
    assert len(iq)==16 and sum(l<20 for l in iq)==9
    slots=result['storage']['ternary_plus_side']['card_slots']
    for run,host in ex.HOST.items():
        visits,ranks=ex.observations(run,iq)
        result[run]={}
        for k in (151,180,200,227,285,slots//9,slots//8):
            after=ex.MAX_TT-k
            assert 0<=after<=host and k*8<=slots
            # Per-layer span plus a retained swap spare as in T103, not uniform stock allocation.
            delta=sum(ex.padded(layout[l][-1]*(host+1))-ex.padded(layout[l][-1]*(after+1)) for l in iq)
            result[run][k]=dict(span_gib=delta/2**30,needs_rebalance=k*9>slots,**screen(visits,ranks,k))
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
