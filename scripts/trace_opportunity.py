"""T073 private trace to aggregate host timing and optimistic link scenarios."""
import sys, json
from pathlib import Path
from collections import Counter
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'probes/ista_trace_v2'))
import decode

base = root/'.scratch/T073/on'
data = decode.load(base/'trace/ista-v2.bin')
summary = decode.summarize(data)
paths = [base/f'{phase}.jsonl' for phase in ('first','second')]
decode.reconcile(summary, paths)
# T040 scalar single-link median proxy; interpolate only between adjacent measured sizes.
echo_us = [0,32.730,36.530,43.5205,50.511,56.601,62.691,69.8515,77.012]
roll = [Counter() for _ in paths]
mult = Counter()
req = 0
for r in decode.records(data):
    c = roll[req]
    ts = r['ns']
    cpu = [g for g in r['groups'] if g[2] in decode.TIERS[5:]]
    mult.update(g[1] for g in cpu)
    c['visits'] += 1
    c['cpu_groups'] += len(cpu)
    c['cpu_visits'] += bool(cpu)
    c['cpu_groups_ge_3'] += len(cpu)>=3
    c['refill_visits'] += any(g[2].startswith('refill') for g in cpu)
    c['wait_visits'] += ts['wait_ns']>0
    c['wait_s'] += ts['wait_ns']/1e9
    for k,a,b in [('drain_s','drain_begin','drained'),('file_s','drained','file_done'),('host_s','fetched','released')]:
        c[k] += (ts[b]-ts[a])/1e9
    if cpu:
        c['one_echo_s'] += echo_us[r['rows']]/1e6
        c['per_group_echo_s'] += sum(echo_us[n] for _,n,_ in cpu)/1e6
    req += int(r['terminal'])
assert req == len(paths)
for c,p in zip(roll,paths):
    t, = [x['server_timings'] for x in map(json.loads,p.read_text().splitlines()) if x['kind']=='stream']
    c['decode_s'] = t['predicted_ms']/1000
    c['tokens'] = t['predicted_n']
    assert c['wait_s'] <= c['file_s'] and c['file_s']+c['drain_s'] <= c['host_s']
print(json.dumps({'requests':roll,'total':sum(roll,Counter()),'cpu_group_rows':mult},indent=2))
