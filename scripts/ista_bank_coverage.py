"""T196. Frozen singleton-refill shadow gate. Aggregate stdout only."""
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_precision_capacity import ROOT, EXPERT, metadata, require, shadow, v2

SIZES = (16,32,64,128)


def anchors(scope):
    # Do not shadow v2's decode module. Keep only identity counts in memory.
    spec = spec_from_file_location('capture_reader',ROOT/'probes/ista_capture/decode.py')
    cap = module_from_spec(spec)
    spec.loader.exec_module(cap)
    require(set(cap.LAYERS)==scope,'capture layer scope')
    rows = cap.load(ROOT/'.scratch/T097/on/capture/ista-anchors-v1.bin')
    pairs = Counter((r.layer,e) for r in rows for e in r.ids)
    require(len(pairs)==214 and sum(pairs.values())==432 and
            sum(r.gpu_mask.bit_count() for r in rows)==125,'T097 reconciliation')
    return pairs


def history(run,layout,scope):
    path = ROOT/'.scratch'/run/'on'
    timings = [path/(phase+'.jsonl') for phase in ('first','second')]
    extra = None
    if run=='T099':
        data,extra = shadow.load(path/'trace/ista-shadow.bin')
        require(shadow.summarize(data,extra,timings)['timings_matched'],'shadow timings')
    else:
        data = v2.load(path/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary,timings)
        require(summary['server_counters_matched'],'v2 timings')
    requests = [(Counter(),[]) for _ in range(2)]
    phase = 0
    for i,r in enumerate(v2.records(data)):
        totals,singles = requests[phase]
        l = r['layer']
        groups = r['groups']
        require(all(t in ('main','ram','refill_ready','refill_pending') for _,_,t in groups),'other tier')
        mask = sum(1<<j for j,(_,_,t) in enumerate(groups) if t.startswith('refill'))
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra,i*shadow.EXTRA.size)
            require(fields[11]==layout[l][-1] and fields[0]==mask,'preview mismatch')
            mask = fields[0]
        ns = r['ns']
        wait = ns['wait_ns']
        totals.update(visits=1,refill_visits=bool(mask),refill_groups=mask.bit_count(),wait_ns=wait)
        # Count all misses before any bank filter: a two-refill partial hit never qualifies.
        if mask.bit_count()==1:
            totals.update(singletons=1,singleton_wait_ns=wait)
            if l in scope:
                e,n,tier = groups[mask.bit_length()-1]
                singles.append(((l,e),n,r['rows'],tier,wait))
        phase += int(r['terminal'])
    require(phase==2,'request split')
    return requests


def exposure(singles,bank=None):
    stat = Counter(visits=0,rows=0,wait_ns=0,zero_wait=0,ready=0)
    lengths,widths = Counter(),Counter()
    unique = set()
    for pair,n,w,t,wait in singles:
        if bank is not None and pair not in bank:
            continue
        unique.add(pair)
        stat.update(visits=1,rows=n,wait_ns=wait,zero_wait=not wait,ready=t=='refill_ready')
        widths[w] += 1
        lengths[n] += 1
    require(sum(lengths.values())==sum(widths.values())==stat['visits'] and
            sum(k*v for k,v in lengths.items())==stat['rows'],'row reconciliation')
    return dict(stat,distinct=len(unique),group_lengths=lengths,window_widths=widths,
                missed=len(singles)-stat['visits'])


def main():
    layout,scopes = metadata()
    scope = scopes['anchors']
    train,test = history('T099',layout,scope)
    count = Counter(p for p,*_ in train[1])
    require(len(count)>=max(SIZES),'insufficient training identities')
    order = sorted(count,key=lambda p:(-count[p],p))
    prefixes = {k:set(order[:k]) for k in SIZES}
    ranked = {k:exposure(train[1],bank) for k,bank in prefixes.items()}
    chosen = next((k for k in SIZES if ranked[k]['visits']>=128),None)
    # Selection is frozen before anchor validation or any held-out scoring.
    anchor = anchors(scope)
    for k,bank in prefixes.items():
        require(ranked[k]['visits']==sum(count[p] for p in bank),'prefix totals')
        intersection = bank & anchor.keys()
        slots = k+int(not intersection)
        ranked[k].update(anchor_pairs=len(intersection),anchor_occurrences=sum(anchor[p] for p in intersection),
                         source_bytes=slots*6912000,bank_bytes=slots*EXPERT['888'])
    result = dict(train_all=train[0],train_six=exposure(train[1]),prefixes=ranked,chosen=chosen,
                  anchor_distinct=len(anchor),anchor_occurrences=sum(anchor.values()))
    if chosen is None:
        result['decision'] = 'stop_calibration'
    else:
        passed = True
        for run in ('T099','T073'):
            totals,rows = test if run=='T099' else history(run,layout,scope)[1]
            all_six = exposure(rows)
            expected = (24920,7015,754) if run=='T099' else (57600,14753,1473)
            require((totals['visits'],totals['refill_groups'],all_six['visits'])==expected,'T101 totals')
            score = exposure(rows,prefixes[chosen])
            result[run] = dict(all=totals,six=all_six,chosen=score,gate=score['visits']>=64)
            passed &= result[run]['gate']
        result['decision'] = 'coverage_only_pass' if passed else 'stop_transfer'
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
