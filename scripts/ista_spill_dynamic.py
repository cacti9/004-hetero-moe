"""T177: necessary stock-event coverage checks only. Never save route state."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_precision_capacity import ROOT, metadata, require, shadow, v2


def engine_totals(base):
    logs = list((base/'.cache/basalt').glob('*/engine.log'))
    require(len(logs)==1, 'expected one T099 engine log')
    text = logs[0].read_text()
    def one(pattern):
        hits = re.findall(pattern, text)
        require(len(hits)==1, 'startup or final counter missing/duplicated')
        return (int(hits[0]),) if isinstance(hits[0],str) else tuple(map(int, hits[0]))
    homes = one(r'expert homes of 384 per layer: main card (\d+), second card (\d+), RAM (\d+), file (\d+); main card copies (\d+)')
    attach = one(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)')
    seed = one(r'VRAM expert tier seed: (\d+) of (\d+) copy slots filled from the (\d+) experts a layer held in RAM')
    require(homes==(31,0,222,131,0) and attach==(55,31) and seed==(960,960,222), 'T099 tier geometry')
    groups,claims,dropped = one(r'TIER final: (\d+) lookups: .*?; promoted (\d+), dropped (\d+),')
    blobs, = one(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)')
    return dict(groups=groups,claims=claims,dropped=dropped,blobs=blobs,primary=homes[0],peer=homes[1],
                ram=homes[2],file=homes[3],seeded_copies_per_layer=seed[0]//40)


def main():
    layout,scope = metadata()
    base = ROOT/'.scratch/T099/on'
    final = engine_totals(base)
    data,extra = shadow.load(base/'trace/ista-shadow.bin')
    checked = shadow.summarize(data,extra,[base/'first.jsonl',base/'second.jsonl'])
    require(checked['timings_matched'] and not final['dropped'], 'timings or drops')
    totals = checked['validated']
    req = 0
    by_request = [Counter(),Counter()]
    previous = [{} for _ in layout]
    gaps = Counter(within_request=0,across_requests=0,iq_subset=0)
    for i,r in enumerate(v2.records(data)):
        layer = r['layer']
        fields = shadow.EXTRA.unpack_from(extra,i*shadow.EXTRA.size)
        require(fields[11]==layout[layer][-1], 'pinned layout')
        counts = by_request[req]
        counts.update(groups=len(r['groups']),blobs=fields[0].bit_count(),
                      arrival_claims=fields[4].bit_count(),visits=1)
        for e,_,tier in r['groups']:
            prior,when = previous[layer].get(e, ('unknown',req))
            if prior=='evicted' and tier=='ram':
                gaps['across_requests' if when!=req else 'within_request'] += 1
                if layer in scope['iq']:
                    gaps['iq_subset'] += 1
            if prior=='ram' and tier=='main' and when==req:
                counts['ram_to_main'] += 1
            previous[layer][e] = tier,req
        for word,bits in enumerate(fields[5:11]):
            while bits:
                low = bits & -bits
                previous[layer][64*word+low.bit_length()-1] = 'evicted',req
                bits ^= low
        req += int(r['terminal'])
    require(req==2 and not totals['mapped'] and not totals['vacancies'], 'unsupported event')
    missing = {}
    for name in ('groups','blobs'):
        require(sum(x[name] for x in by_request)==totals[name]<=final[name], 'counter mismatch')
        missing[name] = final[name]-totals[name]
    print(json.dumps(dict(engine=final,validated=totals,requests=by_request,
                          outside_trace=missing,eviction_next_ram=gaps,
                          complete_counts=not any(missing.values()),dynamic_estimate=False),indent=2))


if __name__=='__main__':
    main()
