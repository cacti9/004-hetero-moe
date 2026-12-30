"""Offline T416 replay. Compare speed vs frozen T412, long vs speed; never relaunch."""
import inspect, json, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import matched13 as h
import table9 as t
from matched13 import base, dual, here, mx, need, sha


def baseline():
    need(sha(base/'T412/speed/complete.json') == h.BASELINE, 'T412 receipt')
    need(sha(here/'table12.py') == '3057d4a0f322fdb91c20166228614ef5f0866f800d3401d09ed164c6ca5d4704', 'T412 replay')
    import table12
    runs, _ = table12.verify('speed')
    group = [r for r in runs if r['arm'] == dual]
    need([r['mode'] for r in group] == ['forward', 'reverse'] and all(tuple(r['shape']) == mx.SHAPE for r in group), 'baseline order')
    return group


def resources(m, trace, h):
    def values(tag):
        return [int(x.split()[1]) for x in trace if x.startswith(tag+' ')]
    count = len(m.schedule)
    for tag in ('PRESTART','ADMIT'):
        samples = values(tag)
        need(len(samples) == count and min(samples) >= 80*2**30, 'admission')
    free = values('AVAILABLE')
    need(len(free) == sum(x.startswith('TT ') for x in trace) and min(free) >= 12*2**30, 'live headroom')
    samples = [json.loads(x) for x in trace if x.startswith('{"sample"')]
    need([s['sample'] for s in samples].count('post') == count and
         sum(s['sample']=='serial' for s in samples) == len(free), 'cgroup coverage')
    approvals = [x.split() for x in trace if x.startswith('APPROVED ')]
    need(len(approvals) == count+1 and all(len(a)==4 and a[1]==m.root.name and a[3]==h.CANDIDATE for a in approvals)
         and len({a[2] for a in approvals}) == 1, 'approval trace')
    print('mailbox', approvals[0][2], 'minimum host GiB admit/live', min(values('ADMIT'))/2**30, min(free)/2**30)


def verify(label, h=h):
    h.pinned()
    need(sha(here/'table9.py') == 'f6fe81ccc84ec006dc36a734e61cbd7cf4fbb59484de3163e3e69fc83471b1c4', 'T401 replay')
    m = h.setup(label)
    m.audit_gate()
    if m.dev and h.AUDIT:
        need(sha(m.root/'complete.json') == h.AUDIT, 'T416 audit receipt')
    m.setup = lambda _: None
    # Retain the frozen T412 parser for historical runs only. T416 admits
    # L2 as a single 2046-token chunk in both context configurations.
    code = h.change(inspect.getsource(t.replay), '[1024,1022,7999]', '[2046,7999]')
    code = h.change(code, '[7999,1024,1022]', '[7999,2046]')
    parser = dict(vars(t), m=m)
    exec(compile(code, 'T416-replay', 'exec'), parser)
    runs, _ = parser['replay'](label)
    trace = (m.root/'trace.log').read_text().splitlines()
    resources(m, trace, h)
    need(len({tuple(r['shape']) for r in runs}) == 1, 'startup shape changed')
    for i, r in enumerate(runs):
        sub = m.root/str(i)
        need(r['argv'] == m.A.argv_for(sub, mx.PARTS[0]) and trace.count(f'EXIT {i} 0') == 1, 'launch or close')
        need(set(r['opens']) == {m.b.A, m.b.B}, 'device access')
        tier = r['stats']['tier']
        p,n,ram = r['shape']
        need((tier['primary'],tier['slots'],tier['ram']) == (p,n,ram), 'geometry drift')
        need(all(0 <= v['primary'] == p <= 8 and p < v['slots'] <= 16 for v in r['stats']['attachments']), 'extension placement')
        if not p:
            need(r['stats']['attachments'] == [dict(after=0, slots=n, primary=0)], 'copies-only attachment')
        need(len(list(sub.glob('[0-9][0-9][0-9].json'))) == len(r['rows']), 'extra streams')
        print(i, r['mode'], 'shape', r['shape'], 'ready_s', (r['snapshots']['ready']['at']-r['start'])/1e9,
              'routes', r['exposure'], 'logical', r['logical'], 'peer', r['peer'])
        if m.dev:
            print('images, words', r['images'], r['words'], 'occupancy', r['occupancy'], 'writers', r['writers'])
            print('tiled layers, calls, hits, quarters', len(r['tiles']), *[sum(row[k] for row in r['tiles']) for k in (3,4,5)])
            groups = ('L8','L16') if len(r['tiles'])==80 else ('L33','L8','L16')
            if len(groups)==2: print('L33 split 2048+240, both boundaries exact')
            for j,name in enumerate(groups):
                chunk = r['tiles'][40*j:40*(j+1)]
                print(name, 'logical T at layers 0/19/20/39', [chunk[l][1] for l in h.LAYERS],
                      'calls/hits/quarters', *[sum(row[k] for row in chunk) for k in (3,4,5)])
            print('long exact pf/layer/T/hits/mask/rows', [row for row in r['exact'] if row[2] > 2048])
    t.exposure(runs)
    return runs


def compare(old, new, *, long=False):
    if long:
        first, second = 'T416 speed 8192', 'T416 long 262144'
        print('context comparison, startup shapes', old[0]['shape'], new[0]['shape'])
    else:
        first, second = 'T412', 'T416'
        print('historical comparison; T412 dual (72 RAM homes) vs T416 dual (82 RAM homes), not isolated tiling')
    for a,b in zip(old,new,strict=True):
        need(a['mode'] == b['mode'] and list(a['rows']) == list(b['rows']), 'direction mismatch')
        print(a['mode'], first, t.speed(a), second, t.speed(b))
    for key in t.speed(old[0]):
        fn = st.harmonic_mean if key == 'warm' else st.mean
        a,b = [fn(t.speed(r)[key] for r in group) for group in (old,new)]
        print(key, round(a,5), round(b,5), 'change %', round(100*(b/a-1),4) if a else 'n/a')


if __name__ == '__main__':
    label, = sys.argv[1:]
    if label == '--check':
        print('offline frozen dual', h.BASELINE, [t.speed(r) for r in baseline()])
    else:
        runs = verify(label)
        if label == 'speed':
            compare(baseline(), runs)
        elif label == 'long':
            compare(verify('speed'), runs, long=True)
