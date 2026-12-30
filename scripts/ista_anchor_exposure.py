"""T153. Intersect immutable T151 prefixes with strict T097 anchors. Aggregates only."""
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import sys

resource.setrlimit(resource.RLIMIT_CORE,(0,0))
os.umask(0o077)
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var]='1'
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'probes')]
import ista_frozen_exposure as frozen
from ista_capture import decode as capture  # avoid the trace reader's top-level decode module


def need(cond):
    if not cond:
        raise ValueError('validation failed')


def prefixes():
    layout,_=frozen.metadata()
    first,full=frozen.read('T099',layout)
    order,_=frozen.freeze(first,[r[-1] for r in layout])
    need(len(set(order))==64 and frozen.SIZES==(8,16,32,64))
    plans={n:frozenset(order[:n]) for n in frozen.SIZES}
    # Independently reconcile the published T151 second-request exposures;
    # no selection uses the second request or the T097 anchor capture.
    second=frozen.counts(frozen.events(full,len(first)))
    need(sum(second.values())==570480)
    need([sum(second[key] for key in keys) for keys in plans.values()]==[8728,15458,26939,44105])
    return plans


def index():
    raw=(ROOT/'.scratch/T126/official-model.safetensors.index.json').read_bytes()
    need(hashlib.sha256(raw).hexdigest()=='defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e')
    mapping=json.loads(raw)['weight_map']
    shards={}
    for l in range(40):
        for e in range(384):
            files={mapping[f'layers.{l}.ffn.experts.{e}.w{p}.{suffix}']
                   for p in (1,3,2) for suffix in ('weight','scale')}
            need(len(files)==1)
            shards[l,e]=files.pop()
    need(len(shards)==15360 and len(set(mapping.values()))==48)
    return shards


def describe(keys,shards):
    return dict(pairs=len(keys),layers=len({l for l,_ in keys}),shards=len({shards[k] for k in keys}),
                indexed_tensors=6*len(keys))


def score(rows,chosen,shards):
    scoped={key for key in chosen if key[0] in capture.LAYERS}
    hits=Counter()
    owners=Counter()
    counts=[]
    per_window=Counter()
    selected_weights=[]
    fractions=[]
    for r in rows:
        active=[]
        for j,(e,w) in enumerate(zip(r.ids,r.weights)):
            key=(r.layer,e)
            if key in chosen:
                hits[key]+=1
                active.append(w)
                owners[(r.gpu_mask>>j)&1]+=1
        counts.append(len(active))
        per_window[r.window]+=len(active)
        selected_weights.extend(active)
        fractions.append(math.fsum(active)/math.fsum(r.weights))
    need(set(hits)<=scoped and sum(counts)==sum(hits.values())==sum(owners.values()))
    need(len(per_window)==capture.WINDOWS and all(0<=v<=1 for v in fractions))
    total=math.fsum(w for r in rows for w in r.weights)
    covered=math.fsum(selected_weights)
    active=[v for v in fractions if v>0]
    need(len(active)==sum(n>0 for n in counts))
    return dict(prefix=describe(chosen,shards),in_scope=describe(scoped,shards),
                matched=describe(hits,shards),recurrent_pairs=sum(v>=2 for v in hits.values()),
                matched_slots=sum(counts),slot_pct=100*sum(counts)/(capture.K*len(rows)),
                cpu_slots=owners[0],gpu_slots=owners[1],anchor_hist=[counts.count(n) for n in range(capture.K+1)],
                anchors=len(active),windows=sum(v>0 for v in per_window.values()),
                route_mass=covered,route_pct=100*covered/total,
                mean_active_anchor_pct=100*math.fsum(active)/len(active) if active else None,
                mass_bin_counts=[sum(v==0 for v in fractions)]+[sum(i/4<v<=(i+1)/4 for v in fractions) for i in range(4)])


def main():
    plans=prefixes()
    shards=index()
    rows=capture.load(ROOT/'.scratch/T097/on/capture'/capture.NAME)
    gpu=sum(r.gpu_mask.bit_count() for r in rows)
    all_keys={(r.layer,e) for r in rows for e in r.ids}
    need(len(rows)==72 and gpu==125 and len(all_keys)==214)
    result=dict(anchors=len(rows),slots=capture.K*len(rows),cpu_slots=capture.K*len(rows)-gpu,gpu_slots=gpu,
                total_mass=math.fsum(w for r in rows for w in r.weights),routing_shards=len(set(shards.values())),
                observed=describe(all_keys,shards),points={})
    previous=None
    for n,chosen in plans.items():
        point=score(rows,chosen,shards)
        need(sum(point['anchor_hist'])==sum(point['mass_bin_counts'])==len(rows))
        need(sum(i*m for i,m in enumerate(point['anchor_hist']))==point['matched_slots'])
        if previous:
            need(all(previous[k]<=point[k] for k in ('matched_slots','route_mass','anchors','windows')))
            need(all(previous['matched'][k]<=point['matched'][k] for k in ('pairs','layers','shards')))
        result['points'][n]=point
        previous=point
    return result


if __name__=='__main__':
    try:
        print(json.dumps(main(),indent=2,allow_nan=False))
    except Exception:
        raise SystemExit('Rejected: private validation, reconciliation or exposure failure') from None
