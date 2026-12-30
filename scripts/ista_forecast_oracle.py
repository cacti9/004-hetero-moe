"""T283: independent per-visit future oracle, aggregate only; no dispatch."""
from collections import Counter
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_precision_capacity import ROOT, metadata, require, shadow, v2

RATES = (1, 3, 8)  # decimal GB/s = bytes/ns
SLACK = (0, 100_000, 1_000_000)  # extra lead, ns

def load(run, layout):
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first','second')]
    extra = None
    if run == 'T099':
        data, extra = shadow.load(base/'trace/ista-shadow.bin')
        require(shadow.summarize(data, extra, paths)['timings_matched'], 'shadow timing')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        s = v2.summarize(data)
        v2.reconcile(s, paths)
        require(s['server_counters_matched'], 'v2 timing')
    phase, previous, events = 0, None, []
    for i, r in enumerate(v2.records(data)):
        l, groups = r['layer'], r['groups']
        require(all(t in ('main','ram','refill_pending','refill_ready') for _,_,t in groups), 'unsupported tier')
        mask = sum(1 << j for j,(_,_,t) in enumerate(groups) if t.startswith('refill'))
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra, i*shadow.EXTRA.size)
            require(fields[11] == layout[l][-1] and fields[0] == mask, 'shadow preview mismatch')
        if phase == 1:
            lead = None
            if l:
                require(previous is not None and previous[0] == r['window'] and previous[1] == l-1, 'bad predecessor')
                lead = r['ns']['lookup_begin'] - previous[2]
                require(lead >= 0, 'negative lead')
            events.append((l, mask.bit_count(), layout[l][-1], lead, r['ns']['wait_ns']))
        previous = (r['window'], l, r['ns']['lookup_begin'])
        phase += int(r['terminal'])
    require(phase == 2, 'request count')
    return events

def quantile(xs, n, d=100):
    if not xs: return None
    xs = sorted(xs)
    return xs[(len(xs)*n+d-1)//d-1]

def compute(events):
    out = {}
    for cap in (None, 1, 2):
        eligible = [e for e in events if e[1] and (cap is None or e[1] <= cap)]
        leadable = [e for e in eligible if e[3] is not None]
        block = {'refill_visits':len(eligible), 'all_wait_ns':sum(e[4] for e in eligible),
                 'leadable_visits':len(leadable), 'leadable_wait_ns':sum(e[4] for e in leadable),
                 'excluded_layer0':len(eligible)-len(leadable)}
        for slack in SLACK:
            positive = [e for e in leadable if e[3]+slack > 0]
            req = [e[1]*e[2]/(e[3]+slack) for e in positive]
            case = {'infinite_count':len(leadable)-len(positive),
                    'lead_ns_p50_p95': [quantile([e[3] for e in leadable], q) for q in (50,95)],
                    'required_GBs_p50_p95_p100': [quantile(req,q) if len(positive)==len(leadable) else None for q in (50,95,100)]}
            for rate in RATES:
                hit = [e for e in leadable if e[1]*e[2] <= rate*(e[3]+slack)]
                case[str(rate)] = {'visits':len(hit), 'wait_ns':sum(e[4] for e in hit)}
            block[str(slack)] = case
        out['all' if cap is None else str(cap)] = block
    return out

def checks():
    events = [(0,1,10,None,7),(1,2,10,10,11),(2,3,10,0,13),(3,1,10,5,0)]
    x = compute(events)
    require(x['all']['refill_visits']==4 and x['all']['leadable_visits']==3, 'denominator')
    require(x['all']['0']['1']['visits']==0 and x['all']['0']['3']['visits']==2, 'boundary and zero lead')
    require(x['2']['0']['3']['wait_ns']==11 and x['1']['leadable_visits']==1, 'whole visit')
    require(x['all']['0']['infinite_count']==1, 'infinite requirement')
    require(x['all']['100000']['1']['visits']==3, 'slack')

def main():
    checks()
    layout,_ = metadata()
    result = {}
    for run, expected in [('T099',(24920,5365,7015)),('T073',(57600,11128,14753))]:
        e = load(run,layout)
        require((len(e),sum(x[1]>0 for x in e),sum(x[1] for x in e))==expected, 'T101 reconciliation')
        result[run] = {'visits':len(e), 'refill_groups':sum(x[1] for x in e),
                       'all_visit_wait_ns':sum(x[4] for x in e), 'cases':compute(e)}
    print(json.dumps(result, indent=2))

if __name__ == '__main__': main()
