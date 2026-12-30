"""T282 frozen prior-layer forecasts; only aggregate output, never payloads."""
from collections import Counter, defaultdict
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_precision_capacity import ROOT, metadata, require, shadow, v2

# Frozen before validation: top 1/2, and top 2 with training conditional >= 0.25.
# Association score is pooled co-occurrences / pooled source occurrences; ties by ID.
POLICIES = ('none', 'freq1', 'freq2', 'freq2_gate', 'assoc1', 'assoc2',
            'assoc2_gate', 'previous1', 'previous2')
THRESHOLD = .25


def predict(policy, layer, prior, previous, freq, visits, assoc, sources):
    if layer == 0 or policy == 'none':
        return set()
    if policy.startswith('previous'):
        return set(sorted(previous)[:int(policy[-1])])
    is_assoc = policy.startswith('assoc')
    cap = 1 if policy.endswith('1') else 2
    if is_assoc:
        counts = Counter()
        denom = sum(sources[layer][e] for e in prior)
        for e in prior:
            counts.update(assoc[layer].get(e, {}))
    else:
        counts, denom = freq[layer], visits[layer]
    candidates = sorted(counts, key=lambda e: (-counts[e], e))
    if policy.endswith('gate'):
        candidates = [e for e in candidates if denom and counts[e] / denom >= THRESHOLD]
    return set(candidates[:cap])


def run(name, layout):
    base = ROOT/'.scratch'/name/'on'
    timings = [base/(x+'.jsonl') for x in ('first', 'second')]
    extra = None
    if name == 'T099':
        data, extra = shadow.load(base/'trace/ista-shadow.bin')
        require(shadow.summarize(data, extra, timings)['timings_matched'], 'shadow timing mismatch')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary, timings)
        require(summary['server_counters_matched'], 'v2 timing mismatch')
    freq = [Counter() for _ in range(40)]
    visits = Counter()
    assoc = [defaultdict(Counter) for _ in range(40)]
    sources = [Counter() for _ in range(40)]
    results = {p: Counter() for p in POLICIES}
    overall = Counter()
    phase = 0
    prior = set()
    previous = [set() for _ in range(40)]
    for i, r in enumerate(v2.records(data)):
        l = r['layer']
        groups = r['groups']
        require(all(t in ('main','ram','refill_pending','refill_ready') for _,_,t in groups), 'unsupported tier')
        mask = sum(1 << j for j,(_,_,t) in enumerate(groups) if t.startswith('refill'))
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra, i*shadow.EXTRA.size)
            require(fields[11] == layout[l][-1] and fields[0] == mask, 'shadow preview mismatch')
        need = {e for j,(e,_,_) in enumerate(groups) if mask >> j & 1}
        routed = {e for e,_,_ in groups}
        if phase == 0:
            visits[l] += 1
            freq[l].update(need)
            if l:
                sources[l].update(prior)
                for e in prior:
                    assoc[l][e].update(need)
        else:
            overall.update(visits=1, refill_visits=bool(need), refill_groups=len(need), wait_ns=r['ns']['wait_ns'])
            for p in POLICIES:
                # Predictions depend only on frozen training, previous layer and previous window.
                pred = predict(p,l,prior,previous[l],freq,visits,assoc,sources)
                hit, wrong = pred & need, pred - need
                complete = bool(need) and need <= pred
                s = results[p]
                s.update(predictions=len(pred), correct=len(hit), incorrect=len(wrong), misses=len(need-hit),
                         predicted_bytes=len(pred)*layout[l][-1], correct_bytes=len(hit)*layout[l][-1],
                         incorrect_bytes=len(wrong)*layout[l][-1], missed_bytes=len(need-hit)*layout[l][-1],
                         eligible_visits=complete, eligible_wait_ns=r['ns']['wait_ns'] if complete else 0)
        previous[l] = need
        prior = routed
        if r['terminal']:
            phase += 1
            prior = set()
            previous = [set() for _ in range(40)]
    require(phase == 2, 'request split')
    expected = (24920,5365,7015,9627805002) if name == 'T099' else (57600,11128,14753,20445780429)
    require((overall['visits'],overall['refill_visits'],overall['refill_groups'],overall['wait_ns']) == expected, 'test totals')
    for p,s in results.items():
        require(s['correct']+s['incorrect']==s['predictions'] and s['correct']+s['misses']==overall['refill_groups'] and s['correct_bytes']+s['incorrect_bytes']==s['predicted_bytes'], 'score accounting')
        s['precision'] = s['correct']/s['predictions'] if s['predictions'] else None
        s['recall'] = s['correct']/overall['refill_groups']
    return dict(training_visits=sum(visits.values()), test=overall, policies=results)


def selftest():
    freq = [Counter() for _ in range(40)]
    visits = Counter({1: 4})
    assoc = [defaultdict(Counter) for _ in range(40)]
    sources = [Counter() for _ in range(40)]
    freq[1].update({3:2, 4:1})
    assoc[1][7].update({4:2, 3:1}); sources[1][7] = 4
    require(predict('assoc2_gate',1,{7},set(),freq,visits,assoc,sources)=={3,4}, 'association or threshold')
    require(predict('freq1',0,{7},{3},freq,visits,assoc,sources)==set(), 'layer zero')
    require(predict('previous1',1,{7},{8,2},freq,visits,assoc,sources)=={2}, 'previous tie')
    require(predict('assoc1',1,{7},set(),freq,visits,assoc,sources)=={4}, 'association rank')


def main():
    selftest()
    layout, _ = metadata()
    print(json.dumps({'threshold': THRESHOLD, 'bytes': 'source-format bytes per predicted expert',
                      'runs': {name: run(name,layout) for name in ('T099','T073')}}, indent=2))


if __name__ == '__main__':
    main()
