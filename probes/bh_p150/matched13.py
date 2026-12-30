"""T415/T416. Offline: --check or {audit,speed,long} check. No operator changes.

Live entry points require a pinned candidate, private label-specific approval and
an inactive daily unit. Both benchmarks require a pinned audit receipt.
"""
import inspect, json, os, re, stat, subprocess as sp, sys, types
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import matched12 as old
from matched12 import base, need, sha, svc, mx, dual, DEST, change, stamp, transfers

TASK = 'T416'
HOT_START = 55
stage = base / TASK
EXE = stage / dual / 'bin/basalt'
CANDIDATE = '7ae5ed96bbd42597e40d0334911ece92b03ad60a2506cf1621aac61518f665bc'
LABELS = ('audit', 'speed', 'long')
AUDIT = '63268cde972d83069a8baa0680a305cabefe0268f19333d5ff044b208e4aff59'
BASELINE = '3be490ffe6c46ae2ea730ad7670fee5af045b8af697081969f3352cce2ee8230'
LAYERS = (0, 19, 20, 39)
L16_SHA = '0cf49c6152a1cc2f5e6d18d9b33063ce2f62d77ec6ccfbf33c49bb11ccc9f2e8'


def long_prompt(w):
    # Tokenized offline using T389's _codec and chat/drop_thinking=True.
    # Distinct leading text avoids reusing the preceding L8 request prefix.
    x = w.load()['rows']['L8']['text']
    row = dict(id='L16', split='test', cap=32, seed=378, text='Answer only once.\n'+x+'\n\n'+x,
               prompt_n=16000, request_sha=L16_SHA)
    w.need(w.sha(w.blob(w.payload(row))) == L16_SHA, 'T416 L16 payload drift')
    return row


def l16_client():
    # Use the frozen transport unchanged, in a fresh client process. Only the
    # seventh request is dispatched here; the earlier rows already have files.
    return (f'import sys\nsys.path.insert(0,{str(base/"T389")!r})\nimport workload as w\nL16_SHA={L16_SHA!r}\n'
            + inspect.getsource(long_prompt) + '''
names=['S0','C13','R23','I43','L33','L8','L16']
plan={'plans':{'forward':names},'rows':{'L16':long_prompt(w)}}
w.client.suite=lambda:plan
w.client.order=lambda mode:plan['plans'][mode]
w.client.main('forward',6)
''')


def pinned():
    need(re.fullmatch('[a-f0-9]{64}', CANDIDATE) and CANDIDATE not in mx.PINS.values(), 'pin new tiled ELF')


def private(folder):
    s = folder.lstat()
    need(folder.resolve() == folder and stat.S_ISDIR(s.st_mode) and s.st_uid == os.getuid()
         and stat.S_IMODE(s.st_mode) == 0o700, 'private directory required: ' + str(folder))


def permit(label):
    pinned()
    private(stage)
    path = stage / 'permit'
    before = stamp(path)
    need(stat.S_IMODE(path.stat().st_mode) == 0o600 and before[2] < 300, 'private permit required')
    match = re.fullmatch(f'{TASK} {label} {CANDIDATE} mailbox=([A-Za-z0-9][A-Za-z0-9_.:@/-]{{0,127}})\n',
                         path.read_text(encoding='ascii'))
    need(match and stamp(path) == before, 'need explicit T416 mailbox approval for this phase and ELF')
    return match[1]


def authorize(label):
    reply = permit(label)
    need(svc.UNIT == 'p150-daily.service', 'daily unit changed')
    status = sp.run(['systemctl', '--user', 'is-active', svc.UNIT], capture_output=True, text=True, timeout=8)
    need(status.returncode in (3, 4) and status.stdout.strip() == 'inactive' and not status.stderr and
         svc.command('systemctl','--user','show',svc.UNIT,'--property=MainPID','--value') == '0',
         'daily service not confirmed inactive')
    print('APPROVED', label, reply, CANDIDATE, flush=True)


def candidate(mode):
    need(mode == dual, 'candidate only')
    pinned()
    private(stage / dual)
    # Redirect only T412's candidate root and expected image; preserve all bank,
    # T410 part, deployment, venv, Python, filesystem and runtime stamp checks.
    native = types.SimpleNamespace(**vars(mx))
    native.PINS = {dual: CANDIDATE}
    impl = types.FunctionType(old.candidate.__code__, dict(vars(old), stage=stage, mx=native))
    return impl(mode)


def geometry(text, mode):
    from p150_geometry13 import geometry as native_geometry
    p, n, r = native_geometry(text, mode, hot_start=HOT_START)
    need(mode == dual and 0 <= p <= 8 and p < n and 6 <= n <= 16 and r == 82, 'T416 startup placement')
    return [p, n, r]


def verify_engine(mode, folder, exe, pack, pids, cards, max_context):
    # Local native branch of svc.verify_engine, replacing only the old SHAPE gate.
    need(max_context in (8192, 262144) and mode == dual and exe == EXE and pack == mx.PARTS[0], 'native mode')
    pid, = pids
    need((Path('/proc') / str(pid) / 'exe').samefile(exe), 'wrong running image')
    need({str(p) for p in mx.PARTS} <= svc.binding.check_fds(pid, cards), 'both native descriptors')
    text = svc.engine_log(folder)
    geometry(text, mode)
    need(f'context {max_context} tokens ' in text, 'context mismatch')
    need(len(cards) == 2 and text.count('BH bound slot=') == 2 and
         all(b.log_line(i) in text for i, b in enumerate(cards)), 'native binding')
    need(text.count('GRID id=') == 2 and all(f'GRID id={i} usable=120 selected=120' in text for i in range(2)), 'native grid')


def patch_logs(m):
    # Private namespaces, as in matched12; no mutation of the T389 protocol.
    a = types.SimpleNamespace(**vars(m.A))
    g = a.g = types.SimpleNamespace(**vars(a.g))
    def placements(text, flags):
        match = g.match
        p, ram, file, copies = map(int, match(
            r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies (\d+)', text))
        need(flags['requested_budget_bytes'] // mx.SLOT == 84 and ram == 82 and p+ram+file == 384, 'host capacity')
        if p == 0:
            n = copies
            need('beside the prompt workspaces' not in text and text.count('BH copies13') == 1, 'copies-only attachment')
            match(rf'BH copies13 base={n} slots={n}\b', text)
        else:
            need(not copies and 'BH copies13' not in text, 'unexpected base copies')
            n = int(match(rf'VRAM expert tier (\d+) of 384 experts per layer \({p} beside the prompt workspaces\)', text))
        need(0 <= p <= 8 and p < n and 6 <= n <= 16, 'startup GPU slots')
        match(rf'VRAM expert tier [\d.]+ GiB, {p or n} of 384 experts per layer', text)
        seed = (n-p)*40
        match(rf'VRAM expert tier seed: {seed} of {seed} copy slots filled from the {ram} experts a layer held in RAM', text)
        match(rf'RAM expert tier [\d.]+ GiB \({ram} of 384 experts per layer\) loaded in ', text)
        match('CPU pool 15 workers', text)
        match('drafter on GPU 0: .*?32 of 128 experts per stage, windows of at most 6 tokens', text)
        return dict(primary=p, ram=ram, file=file, slots=n)
    g.placements = placements
    code = change(inspect.getsource(g.budget_metrics), '299151360', str(mx.SLOT))
    exec(compile(code, 'T416-placements', 'exec'), vars(g))
    code = inspect.getsource(a.placement_history) + '\n' + inspect.getsource(a.check_logs)
    code = change(code, '50<=n<=60', '1<=m<=8 and m<n<=16')
    code = change(code, '    need(history and history[0]', '''    if tier['primary']==0:
        need(not history,'copies-only extension')
        history.append(dict(after=0,slots=tier['slots'],primary=0))
    need(history and history[0]''')
    code = change(code, '    front=(sub/', '''    large=[int(t) for t in re.findall(r'prefill chunk of (\\d+) tokens',text) if int(t)>1000]
    names=list(records)
    expected=([2288,7999,15999],[2048,7999,15999]) if 'L33' in names else ([2046,7999] if names.index('L2')<names.index('L8') else [7999,2046],)
    need(large in expected,'logical prompt chunks')
    front=(sub/''')
    code = change(code, "    match(r'ready +", f"    match(r'weights +loaded, ctx={m.ctx} images=off',front)\n    match(r'ready +")
    code = change(code, "tier['ram']==(192 if BUDGET=='53.50' else 213)", "tier['ram']==82 and BUDGET=='59.50'")
    code = change(code, 'context 8192 tokens', f'context {m.ctx} tokens')
    code = change(code, 'ctx=8192 ple-io=', f'ctx={m.ctx} ple-io=')
    code = change(code, 'reserve=2304MiB resident-budget=', 'reserve=2496MiB diag-tier-ram=82 diag-tier-vram=16 resident-budget=')
    exec(compile(code, 'T416-checks', 'exec'), vars(a))
    m.A = a


def long_checks(text, exact, logical, dev):
    chunks = re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:', text)
    need(len(chunks) == text.count('prefill chunk of '), 'unparsed prefill')
    long = []
    for size, skipped, depth in chunks:
        t, k, d = int(size), int(skipped or 0), int(depth or 40)
        need(0 <= k < t and 0 < d <= 40, 'prefill split')
        if t > 2048:
            # T394 far_below: 20 layers * (128 - 1) + a final 128-row window.
            # The L16 request reaches the >8333 read-ahead path on layers 0..19.
            if t in (7999, 15999):
                need((d, t-k) == (20, 2668), 'compressor boundary')
            long.append([(l, t if l < d else t-k) for l in range(40)])
    lengths = [int(t) for t,_,_ in chunks]
    split = dev and lengths == [113,92,62,65,2048,240,7999,15999]
    if dev:
        need(split or lengths == [113,92,62,65,2288,7999,15999], 'audit chunk sequence')
    if split:
        need([(l,t) for pf,l,t,h,mask,rows in exact if pf and t in (2048,240) and 0<h<mask and rows>=3] ==
             [(l,t) for t in (2048,240) for l in LAYERS], 'L33 split exact rows')
    need([group[0][1] for group in long] == ([7999,15999] if split else [2288,7999,15999] if dev else [7999]), 'logical long chunks')
    need(text.count('BH EXACT') == len(exact), 'unparsed exact')
    if not dev:
        need('BH TILED' not in text, 'benchmark tile diagnostics')
        return []
    expected = [pair for group in long for pair in group]
    tiles = [list(map(int, row)) for row in re.findall(
        r'BH TILED L=(\d+) T=(\d+) tiles=(\d+) calls=(\d+) hits=(\d+) quarters=(\d+)', text)]
    need(len(tiles) == text.count('BH TILED') and [(l,t) for l,t,*_ in tiles] == expected, 'all long layers tiled in order')
    need(all(2048 < t <= 16384 and calls == n == (t+2047)//2048 and 0 < h < 6*t and q == 4*h
             for l,t,n,calls,h,q in tiles), 'tile calls and quarters')
    for i in (0,1):
        need(sum(h for l,t,n,calls,h,q in tiles if l%2 == i) <= logical[i][1], 'tiled hits exceed logical total')
    seen = []
    for pf, l, t, hits, mask, rows in exact:
        need(0 <= hits <= mask and rows <= t, 'exact bounds')
        if pf and t > 2048 and l in LAYERS:
            # Full logical mask, plus first/mid/last and both sides of every seam.
            sample = {0, t//2, t-1} | set(range(2047, t, 2048)) | set(range(2048, t, 2048))
            need(0 < hits < mask and rows >= len(sample), 'long mixed reduction/seam sampling')
            seen.append((l, t, hits))
    need(seen == [(l,t,h) for l,t,_,_,h,_ in tiles if l in LAYERS], 'missing full logical long boundary')
    return tiles


def details(m, raw, text, mode):
    shape = geometry(text, mode)
    result = dict(shape=shape, **raw(text, mode))
    result['tiles'] = long_checks(text, result['exact'], result['logical'], m.dev)
    if m.dev:
        result.update(transfers(text))
        p, n, _ = shape
        checks = [list(map(int, row)) for row in re.findall(
            r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)', text)]
        need(len(checks) == text.count('BH occupancy') >= 2 and checks[0] == [0, 40*n, 40*n, 3000, 0]
             and checks[-1][0] > 0 and any(step > 0 and gpu > 0 for step,gpu,*_ in checks)
             and all(c == 0 and h == 3000 and 40*p <= g <= total <= 16*40
                                          for _, g, total, h, c in checks), 'exclusive GPU/card occupancy')
        result['occupancy'] = checks
    else:
        need(not any(x in text for x in ('BH NOC', 'BH BYTE', 'BH150R', 'BH occupancy')), 'benchmark diagnostics')
    return result


def setup(label):
    need(label in LABELS, 'label')
    need(sha(here/'matched12.py') == '6aa8fc6ab7f22b1e137005e24078f4d4117e45af379ae4c8bf484503b9067665', 'T412 guard')
    need(sha(here/'matched9.py') == '306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027', 'T401 guard')
    need(sha(here/'audit10b.py') == '5fbff55d285b510e3114bcefb85ccd8fce60c34b95e5fc62f8598e2e9aebd3af', 'writer guard')
    need(sha(here.parent/'engine_a/client.py') == 'de0b37ba5358d8ef70133357ab6457640078d32a4b1802f86fb8170a9dc1a24e', 'client')
    need(sha(base/'T407/audit/complete.json') == old.FAST_AUDITS['T407'], 'writer qualification')
    need(sha(base/'T411/audit/complete.json') == old.AUDIT and sha(base/'T412/fixed/complete.json') == mx.FIXED
         and sha(base/'T412/speed/complete.json') == BASELINE, 'prior gates')
    s = (here/'matched9.py').read_text()
    s = change(s, 'exe,pack,verify=svc.artifacts(mode)', 'exe,pack,verify=candidate(mode)')
    s = change(s, 'T401/audit/complete.json', TASK+'/audit/complete.json')
    s = change(s, 't>2048 and h==0', 't>2048 and 0<h<mask')
    s = change(s, 'boundary fallback', 'long boundary')
    s = change(s, 'cut==6*sum(t for t in sizes if t>2048)', 'cut==0')
    s = change(s, 'svc.ready(server,key,svc.PORT)', "svc.ready(server,key,svc.PORT,'basalt','off')")
    s = change(s, 'svc.verify_engine(mode,sub,exe,pack,pids,cards)', 'verify_engine(mode,sub,exe,pack,pids,cards,ctx)')
    s = change(s, ";b.check_fds(ids['engine'],cards)", ";need({str(p) for p in mx.PARTS}<=b.check_fds(ids['engine'],cards),'native descriptors')")
    s = change(s, "    need({(v['primary'],v['slots']) for v in stats['attachments']}==({(16,35)} if single=='iq2' else {(30,55)}),'dynamic attachments')",
               "    need(all(0<=v['primary']==tier['primary']<=8 and v['primary']<v['slots']<=16 for v in stats['attachments']),'dynamic attachments')")
    s = change(s, "    need(svc.psutil.virtual_memory().available>=74*svc.GIB,'headroom')", "    headroom('PRESTART',80)")
    s = change(s, "        print('TT',", "        headroom('AVAILABLE',12)\n        print('TT',")
    s = change(s, '        start=time.monotonic_ns()', "        authorize(root.name);headroom('ADMIT',80)\n        start=time.monotonic_ns()")
    s = change(s, 'RuntimeMaxSec=3600', 'RuntimeMaxSec=7200' if label != 'audit' else 'RuntimeMaxSec=2200')
    s = change(s, "        with (root/'complete.json').open", "        need(len({tuple(r['shape']) for r in runs})==1,'unmatched placement')\n        with (root/'complete.json').open")
    # Append L8 at its frozen reverse index and a separately pinned L16.
    s = change(s, "                client=sp.Popen([str(A.g.config.PYTHON),'-IB',str(script),order,str(j)]", """                bonus=dev and name=='L8'
                if bonus:script=base/ref/'workload.py'
                args=[str(script),'reverse' if bonus else order,'15' if bonus else str(j)]
                if dev and name=='L16':
                    need(j==6,'L16 stream order')
                    args=['-c',l16_client()]
                client=sp.Popen([str(A.g.config.PYTHON),'-IB',*args]""")
    s = change(s, "                data=(sub/f'{j:03}.json').read_bytes()", """                if bonus:
                    need(j==5 and not (sub/'005.json').exists(),'bonus stream')
                    (sub/'015.json').rename(sub/'005.json')
                data=(sub/f'{j:03}.json').read_bytes()""")
    m = types.ModuleType('native13')
    m.__file__ = str(Path(__file__).resolve())
    m.candidate, m.mx, m.verify_engine = candidate, mx, verify_engine
    m.authorize, m.headroom, m.l16_client = authorize, headroom, l16_client
    exec(compile(s, 'T416-supervisor', 'exec'), vars(m))
    m.setup('speed' if label == 'long' else label)
    m.task, m.root, m.unit = TASK, stage/label, 'p150-matched'+TASK[1:]+'.service'
    m.dual, m.single = dual, mx.SOLO
    m.DUAL_PINS, m.SERIAL_PINS, m.AUDIT = {dual: CANDIDATE}, {}, AUDIT
    m.schedule = [(dual, 'dev')] if m.dev else [(dual, 'forward'), (dual, 'reverse')]
    if m.dev:
        extra = m.w.load()
        need(extra['plans']['reverse'][15] == 'L8' and extra['rows']['L8']['prompt_n'] == 8000 and
             m.plan['plans']['dev'] == ['S0','C13','R23','I43','L33'], 'audit cases')
        m.plan['plans']['dev'].extend(['L8', 'L16'])
        m.plan['rows']['L8'] = extra['rows']['L8']
        m.plan['rows']['L16'] = long_prompt(m.w)
        m.pin = [m.pin, m.w.PIN, L16_SHA]
        compile(l16_client(), 'T416-L16-client', 'exec')
    m.ctx = 8192 if label == 'speed' else 262144
    patch_logs(m)
    original = m.A.argv_for
    def argv_for(sub, pack):
        argv = original(sub, pack)
        argv[0] = str(EXE)
        argv[argv.index('--python')+1] = str(DEST/'venv/bin/python')
        argv[argv.index('--max-context')+1] = str(m.ctx)
        argv[argv.index('--vram-reserve-mib')+1] = '2496'
        argv[-4:-4] = ['--diag-tier-ram','82','--diag-tier-vram','16']
        need(argv[argv.index('--alias')+1] == 'basalt' and argv[argv.index('--vision')+1] == 'off'
             and argv[-3] == '59.50', 'benchmark identity')
        return argv
    m.A.argv_for = argv_for
    raw = m.details
    m.details = lambda text, mode: details(m, raw, text, mode)
    return m


def headroom(tag, floor):
    free = svc.psutil.virtual_memory().available
    need(free >= floor*svc.GIB, 'host RAM floor')
    print(tag, free, flush=True)


def check(label):
    m = setup(label)
    need(m.A.flags()['requested_budget_bytes'] == 63887638528, 'budget')
    if CANDIDATE:
        pinned()
        private(stage)
        private(stage / dual)
        stamp(EXE)
        need(sha(EXE) == CANDIDATE, 'private image')
    print(label, m.pin, m.schedule, m.A.argv_for(m.root/'0', mx.PARTS[0]))
    print('offline only; ELF', CANDIDATE or 'UNPINNED', 'audit', AUDIT or 'UNPINNED')


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] == ['--check']:
        for label in LABELS:
            check(label)
    else:
        label, action = sys.argv[1:]
        if action in ('check', '--check'):
            check(label)
        else:
            need(action in ('launch', 'inside') and label in LABELS, 'live action')
            permit(label)
            from p150_geometry13 import geometry as native_geometry
            need(callable(native_geometry), 'new native validator required')
            m = setup(label)
            m.audit_gate()
            authorize(label)
            if action == 'inside':
                m.inside()
            else:
                candidate(dual)
                m.launch(label)
