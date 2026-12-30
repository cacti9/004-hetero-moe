"""Approximate token intervals at nearest observed Basalt /status counts."""
import json, sys, statistics
from pathlib import Path
rows=[json.loads(l) for l in Path(sys.argv[1]).read_text().splitlines() if l.startswith('{"time"')]
print('phase,start,end,tok_s,process_read_MiB_per_token,gpu_util_median_pct')
for phase in ('first','second'):
    a=[r for r in rows if r['phase']==phase and r['generated']]
    def io(r):
        return next(s[-1] for s in r['processes'] if str(s[0])==r['compute'])
    assert len({r['compute'] for r in a})==1
    assert all(y['generated']>=x['generated'] and io(y)>=io(x) for x,y in zip(a,a[1:]))
    pts=[min(range(len(a)),key=lambda i:abs(a[i]['generated']-n)) for n in range(0,5121,256)]
    for i,j in zip(pts,pts[1:]):
        x,y=a[i],a[j]; n=y['generated']-x['generated']
        print(phase,x['generated'],y['generated'],round(n/(y['monotonic']-x['monotonic']),2),round((io(y)-io(x))/2**20/n,2),statistics.median(int(r['gpu'][4]) for r in a[i:j]),sep=',')
