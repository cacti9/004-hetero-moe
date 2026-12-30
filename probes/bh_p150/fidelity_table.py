"""Condense T371 aggregate-only full replay for the Phase 2 report."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
d=json.loads((root/'.scratch/T371/full.json').read_bytes())
s=d['ista']; o=d['official_l0']
assert (s['anchors'],s['slots'],s['cpu_slots'],o['anchors'],o['experts'])==(72,432,307,12,43)
assert d['t138_official']['inputs']==10

def pair(stat,n):
    assert stat['n']==n
    return f"{100*stat['rel_median']:.2f} / {stat['cos_median']:.5f}"

def row(*items): print('| '+' | '.join(items)+' |')

names={'decoded_fp32':'Decoded IQ','bfp4_off':'BFP4 off','bfp4_on':'BFP4 on','bfp2_off':'BFP2 off','bfp2_on':'BFP2 on','tq_off':'TQ off','tq_on':'TQ on','mixed_off':'Mixed off','mixed_on':'Mixed on'}
row('ISTA vs native','Slot','All six','One CPU','One CPU p95 %')
row('---','---:','---:','---:','---:')
for key,name in names.items():
    m=s['metrics'][key]
    row(name,pair(m['slot'],432),pair(m['all_sum'],72),pair(m['one_cpu_sum'],307),f"{m['one_cpu_sum']['rel_p95']*100:.2f}")
print()
row('Official vs FP4','L0 slot','L0 all six','T138 standalone','T155 one swap')
row('---','---:','---:','---:','---:')
for key,name in names.items():
    if key not in o['metrics']: continue
    m=o['metrics'][key]
    row(name,pair(m['slot'],72),pair(m['all_sum'],12),pair(d['t138_official']['metrics'][key],10),pair(d['official_matched']['metrics'][key]['one_sum'],10))
