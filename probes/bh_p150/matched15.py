"""T420 IQ1_M + MXFP4 hybrid; --check is offline, never an approval.

Only launch/inside may touch the service, port or devices. Each phase needs
its own private mailbox permit; speed/long require the matching audit pin.
"""
import inspect, json, os, re, stat, subprocess as sp, sys, types
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from matched13 import base, need, sha, svc, mx, DEST, change, stamp, transfers, private, headroom
from install_p150 import tree, IQ1, FAST_PINS

TASK = 'T420'
stage = base / TASK
runtime = stage / 'hybrid2'
EXE = runtime / 'bin/basalt'
PACK = DEST / IQ1
BANK = DEST / 'mxfp4_hot'
SEAL = base / 'T418/bank.json'
SERVICE = 'd07d483a2f30020d06d48ffa773f3d419cd31a71411226276b0560f9b95198d2'
CANDIDATE = 'a5a40a7b59a5e3412c60fb0e1889091228d97476c604681c195902ad9b952856'
AUDIT8 = '6877ba49cb34293b0ea81116570706f93bdef0cc21072efbc7671bf1c884c19b'
AUDIT = '4ded8b8199035dc769091b9fdecd9f252b435eb3e52b3f7719c5a0d25baff677'
LABELS = {'audit8':8192, 'audit':262144, 'speed':8192, 'long':262144}
dual = 'speed2'  # selection, binding, health and IQ1 deployment only
LAYERS = (0,19,20,39)


def pinned():
    need(re.fullmatch('[a-f0-9]{64}', CANDIDATE) and CANDIDATE not in (*mx.PINS.values(), *FAST_PINS.values()), 'pin hybrid ELF')


def permit(label):
    need(label in LABELS, 'phase')
    pinned()
    private(stage)
    path = stage/'permit'
    before = stamp(path)
    need(stat.S_IMODE(path.stat().st_mode) == 0o600 and before[2] < 300, 'private permit')
    match = re.fullmatch(f'{TASK} {label} {CANDIDATE} mailbox=([A-Za-z0-9][A-Za-z0-9_.:@/-]{{0,127}})\n',
                         path.read_text(encoding='ascii'))
    need(match and stamp(path) == before, 'explicit mailbox approval for this phase and ELF required')
    return match[1]


def inactive():
    need(svc.UNIT == 'p150-daily.service', 'daily unit changed')
    status = sp.run(['systemctl','--user','is-active',svc.UNIT], capture_output=True, text=True, timeout=8)
    need(status.returncode in (3,4) and status.stdout.strip() == 'inactive' and not status.stderr and
         svc.command('systemctl','--user','show',svc.UNIT,'--property=MainPID','--value') == '0', 'daily unit not idle')


def authorize(label):
    reply = permit(label)
    inactive()
    print('APPROVED', label, reply, CANDIDATE, flush=True)


def bank_stamps():
    need(sha(SEAL) == '231a1c5c56decbad57e40a917ec3c2dbe9f478f275049cd535833ab2a88062f0', 'T418 bank seal')
    files = json.loads(SEAL.read_bytes())['files']
    watched = {BANK/name:stamp(BANK/name) for name in ('bank.bin','ids.bin')}
    need(set(BANK.iterdir()) == set(watched) and all(files[p.name] == s for p,s in watched.items()), 'T418 bank drift')
    return watched


def image():
    pinned()
    private(stage)
    private(runtime)
    template = json.loads((DEST/'pins.json').read_bytes())['trees']['speed']
    need(tree(runtime) == {**template, 'bin/basalt':CANDIDATE} and sha(EXE) == CANDIDATE, 'hybrid runtime')


def candidate(mode):
    need(mode == dual, 'dual only')
    _, pack, verify = svc.artifacts('speed2')
    need(pack == PACK, 'IQ1_M base')
    paths = (EXE, SEAL, Path(svc.__file__))
    watched = {p:stamp(p) for p in paths}
    image()
    need(sha(paths[-1]) == SERVICE, 'service drift')
    watched.update(mx.watch_parts(base/'T410/receipt.json', svc.HOME_FS))
    bank = bank_stamps()
    for p in bank:
        need(svc.command('findmnt','-nro','UUID','-T',str(p)) == svc.RESOURCE_FS, 'bank filesystem')
    watched.update(bank)
    def guard():
        verify()
        need(all(stamp(p) == s for p,s in watched.items()), 'hybrid artifact drift')
    guard()
    return EXE, pack, guard


def geometry(text, mode):
    need(mode == dual and text.count('BH loaded width=75 bytes=59719680000 ') == 1, 'dual bank')
    need(text.count('BH writer ') == 2 and sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ', text)) == ['0','1'], 'writers')
    need(text.count('BH parity ') == text.count('BH homes ') == 40, 'layer count')
    for l in range(40):
        need(text.count(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75\n') == 1 and
             text.count(f'BH homes L={l} primary=12 ram=210 file=87 card=75 RAM_ranks=12:16,92:296\n') == 1, f'homes/parity L{l}')
    need(text.count('expert homes of 384 per layer:') == 1 and
         'expert homes of 384 per layer: main card 12, second card 0, RAM 210, file 162; main card copies 0 ' in text and
         text.count('beside the prompt workspaces') == text.count('VRAM expert tier 32 of 384 experts per layer (12 beside the prompt workspaces)') > 0 and
         text.count('VRAM expert tier seed: 800 of 800 copy slots filled from the 210 experts a layer held in RAM') == 1, 'hybrid tier')
    return [12,32,210]


def descriptors(pid, cards):
    need({str(PACK),str(mx.PARTS[0])} <= svc.binding.check_fds(pid,cards), 'IQ1 and MX descriptors')


def verify_engine(mode, folder, exe, pack, pids, cards, ctx):
    pid, = pids
    need(pack == PACK and exe == EXE and (Path('/proc')/str(pid)/'exe').samefile(exe), 'running image')
    descriptors(pid,cards)
    text = svc.engine_log(folder)
    geometry(text,mode)
    need(f'context {ctx} tokens ' in text and len(cards) == text.count('BH bound slot=') == 2 and
         all(c.log_line(i) in text for i,c in enumerate(cards)), 'hybrid context/binding')
    need(text.count('GRID id=') == 2 and all(f'GRID id={i} usable=120 selected=120' in text for i in range(2)), 'grid')


def patch_logs(m):
    # Keep T389's budget metrics, client/log validation and attachment history.
    a = types.SimpleNamespace(**vars(m.A))
    g = a.g = types.SimpleNamespace(**vars(a.g))
    code = change(inspect.getsource(g.placements), '(30|31)', '(12)')
    code = change(code, '(ram == limit or (limit == 222 and 210 <= ram < limit))', '(ram == 210 and limit == 213)')
    code = change(code, '50 <= slots <= 60', 'slots == 32')
    code = change(code, ', exact_t181=primary == 31 and slots == 55 and ram == limit', '')
    exec(compile(code, 'T420-placements', 'exec'), vars(g))
    code = inspect.getsource(a.placement_history) + '\n' + inspect.getsource(a.check_logs)
    code = change(code, '50<=n<=60', 'n==32 and m==12')
    code = change(code, "tier['ram']==(192 if BUDGET=='53.50' else 213)", "tier['ram']==210 and BUDGET=='59.50'")
    code = change(code, 'context 8192 tokens', f'context {m.ctx} tokens')
    code = change(code, "    match(r'ready +", f"    match(r'weights +loaded, ctx={m.ctx} images=off',front)\n    match(r'ready +")
    code = change(code, 'ctx=8192 ple-io=', f'ctx={m.ctx} ple-io=')
    code = change(code, 'reserve=2304MiB resident-budget=', 'reserve=1792MiB diag-tier-ram=210 diag-tier-vram=32 resident-budget=')
    exec(compile(code, 'T420-logs', 'exec'), vars(a))
    m.A = a


def chunks(m, text, exact):
    parsed = re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:', text)
    sizes = [int(t) for t,_,_ in parsed]
    need(len(sizes) == text.count('prefill chunk of ') and all(0 < t <= 8192 for t in sizes), 'prefill parsing')
    for t,k,d in parsed:
        need((k,d) == (('5331','20') if t == '7999' else ('','')), 'compressor boundary')
    need(len(exact) == text.count('BH EXACT') and 'BH TILED' not in text, 'unexpected diagnostics')
    if not m.dev:
        def expected(order):
            return [t for name in m.plan['plans'][order] for t in
                    ([1024,1022] if name == 'L2' else [m.plan['rows'][name]['prompt_n']-1])]
        need(any(sizes == expected(order) for _,order in m.schedule), 'IQ1_M chunking')
        return
    need(sizes in ([113,92,62,65,2288], [113,92,62,65,2048,240]), 'L33 chunking')
    need([(l,t) for pf,l,t,*_ in exact if pf] == [(l,t) for t in sizes for l in LAYERS], 'prefill boundary sequence')
    for pf,l,t,h,mask,rows in exact:
        need(l in LAYERS and 0 <= h <= mask == 6*t and 0 < rows <= t, 'exact bounds')
        if pf:
            need((h == 0 and rows == 5) if t > 2048 else (0 < h < mask and rows == 3), 'prefill cutoff or mixed reduction')
        else:
            need(rows == t, 'decode exact rows')


def details(m, raw, text, mode):
    result = dict(shape=geometry(text,mode), **raw(text,mode))
    chunks(m,text,result['exact'])
    need('HY15 DIFFER' not in text and text.count('HY15 budget main=12 ram=210 ')==1, 'hybrid budget/execution')
    decode=[list(map(int,x)) for x in re.findall(r'HY15 DECODE dev=0 routes=(\d+) mx_gpu=(\d+) iq_gpu=(\d+)',text)]
    dc,total=result['exposure'][:2]; counts=list(map(sum,zip(*decode)))
    need(len(decode)==text.count('HY15 DECODE')>0 and counts[0]==total and min(counts)>0 and sum(counts[1:])+dc<=total,'mixed decode counters')
    result['hybrid']=counts
    if m.dev:
        need(text.count('HY15 readback records=480 bytes=9024307200')==1,'primary readback')
        mixed=re.findall(r'HY15 EXACT L=(\d+) T=(\d+) mx_gpu=(\d+) iq_gpu=(\d+)',text)
        need(len(mixed)==text.count('HY15 EXACT')>0 and all(int(x[2]) and int(x[3]) for x in mixed),'isolated vs grouped GPU')
        groups=[tuple(map(int,x)) for x in re.findall(r'HY15 MMQ L=(\d+) T=(\d+) pos=(\d+) gu=(\d+) down=(\d+) experts=(\d+) rows=(\d+) gu_bytes=(\d+) down_bytes=(\d+) bytes=(\d+) ptrs=(\d+)',text)]
        need(len(groups)==text.count('HY15 MMQ') and {g[0] for g in groups if g[3]==39}==set(range(40)) and {g[0] for g in groups if g[3]!=39}==set(range(40)), 'mixed prompt coverage')
        for l,t,pos,gu,d,n,rows,b1,b2,b,ptr in groups:
            need(0<n<=384 and 0<rows<=6*t and b1+b2==b and ((gu==d==39 and ptr==1 and b==18800640*n and b1==12533760*n) or (gu in (16,19,29) and d in (16,17,19,22,29) and b<=9861120*n)), 'MMQ launch')
        result.update(mixed=list(map(list,mixed)),mmq=len(groups))
    else:need(not any(x in text for x in ('HY15 EXACT','HY15 MMQ','HY15 readback')), 'hybrid diagnostics')
    if m.dev:
        result.update(transfers(text))
        need(text.count('BH BYTE ') == result['images'] == 80 and 3*text.count('BH NOC ') == result['words'] == 4800, 'writer coverage')
        checks = [list(map(int,x)) for x in re.findall(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)', text)]
        need(len(checks) == text.count('BH occupancy') >= 2 and checks[0] == [0,1280,1280,3000,0] and checks[-1][0] > 0 and
             all(480 <= gpu <= slots <= 1280 and hot == 3000 and conflict == 0 for _,gpu,slots,hot,conflict in checks), 'exclusive occupancy')
        result['occupancy'] = checks
    else:
        need(not any(x in text for x in ('BH NOC','BH BYTE','BH150R','BH occupancy')), 'benchmark diagnostics')
    return result


def setup(label, *, replay=False):
    need(label in LABELS, 'label')
    need(sha(here/'matched9.py') == '306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027', 'T401 supervisor')
    need(sha(here/'matched13.py') == '6c3da6516ffc693dee0a30d41cfb7dd801abe5c631415155c7cca4a7594a3e53', 'T416 guard')
    need(sha(here/'audit10b.py') == '5fbff55d285b510e3114bcefb85ccd8fce60c34b95e5fc62f8598e2e9aebd3af', 'writer guard')
    need(sha(here.parent/'engine_a/client.py') == 'de0b37ba5358d8ef70133357ab6457640078d32a4b1802f86fb8170a9dc1a24e', 'client')
    need(sha(base/'T401/audit/complete.json') == 'fc7979aff070830845bf4d8c33b154663979daad7ebbb4bd8537c069e2b294e4' and
         sha(base/'T418/audit/complete.json') == 'f86a8de2b0e08a9e216b283a156cfcd2631bcf019eae7e1b1e3d0b53088c0f26', 'prior audits')
    service = stage/'prior-service.py' if replay else Path(svc.__file__)
    need(sha(service) == SERVICE, 'service guard')
    s = (here/'matched9.py').read_text()
    s = change(s, 'exe,pack,verify=svc.artifacts(mode)', 'exe,pack,verify=candidate(mode)')
    s = change(s, 'BASALT_BH_BANK=str(svc.bank_path(mode))', 'BASALT_BH_BANK=str(BANK),BASALT_HYBRID_MX=str(mx.PARTS[0])')
    s = change(s, 'svc.ready(server,key,svc.PORT)', "svc.ready(server,key,svc.PORT,'basalt','off')")
    s = change(s, 'svc.verify_engine(mode,sub,exe,pack,pids,cards)', 'verify_engine(mode,sub,exe,pack,pids,cards,ctx)')
    s = change(s, ";b.check_fds(ids['engine'],cards)", ";descriptors(ids['engine'],cards)")
    # The complete exact sequence and fallback/mixed rules are enforced by chunks().
    s = change(s, "            need(any(pf and l==layer and t>2048 and h==0 for pf,l,t,h,mask,rows in exact),'boundary fallback')", '')
    s = change(s, "({(16,35)} if single=='iq2' else {(30,55)})", '{(12,32)}')
    s = change(s, "    need(svc.psutil.virtual_memory().available>=74*svc.GIB,'headroom')", "    headroom('PRESTART',80)")
    s = change(s, "        print('TT',*[int(svc.read(t)) for t in sensors],*hs,flush=True)", """        headroom('AVAILABLE',12)
        temps=[int(svc.read(t)) for t in sensors]
        need(all(0<t<80000 for t in temps),'card temperature')
        print('TT',*temps,*hs,flush=True)""")
    s = change(s, '        start=time.monotonic_ns()', "        authorize(root.name);headroom('ADMIT',80)\n        start=time.monotonic_ns()")
    s = change(s, "A.g.sample(cg,'post')", "A.g.sample(cg,'post');inactive()\n            need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR post')")
    s = change(s, 'RuntimeMaxSec=3600', 'RuntimeMaxSec=2200' if label.startswith('audit') else 'RuntimeMaxSec=7200')
    m = types.ModuleType('hybrid15')
    m.__file__ = str(Path(__file__).resolve())
    m.candidate,m.mx,m.BANK,m.descriptors,m.verify_engine = candidate,mx,BANK,descriptors,verify_engine
    m.authorize,m.inactive,m.headroom = authorize,inactive,headroom
    exec(compile(s, 'T420-supervisor', 'exec'), vars(m))
    m.setup('audit' if label.startswith('audit') else 'speed')
    m.task,m.root,m.unit,m.ctx = TASK,stage/label,'p150-matched420.service',LABELS[label]
    m.DUAL_PINS,m.SERIAL_PINS = {dual:CANDIDATE},{}
    m.schedule = [(dual,'dev')] if m.dev else [(dual,'forward'),(dual,'reverse')]
    need(m.dual == dual and m.ref == 'T389' and m.A.BUDGET == '59.50', 'IQ1_M protocol')
    if m.dev:
        need(m.plan['plans']['dev'] == ['S0','C13','R23','I43','L33'], 'dev cases')
    def audit_gate():
        if m.dev:
            return
        name,pin = ('audit8',AUDIT8) if label == 'speed' else ('audit',AUDIT)
        path = stage/name/'complete.json'
        need(pin and sha(path) == pin, 'matching context audit required')
        run, = json.loads(path.read_bytes())['runs']
        need(run['exe'] == CANDIDATE and run['argv'] == m.A.argv_for(stage/name/'0',PACK), 'audit image or context')
    m.audit_gate = audit_gate
    patch_logs(m)
    original = m.A.argv_for
    def argv_for(sub, pack):
        argv = original(sub,pack)
        argv[0] = str(EXE)
        argv[argv.index('--python')+1] = str(DEST/'venv/bin/python')
        argv[argv.index('--max-context')+1] = str(m.ctx)
        argv[argv.index('--vram-reserve-mib')+1] = '1792'
        argv[-4:-4] = ['--diag-tier-ram','210','--diag-tier-vram','32']
        need(pack == PACK and argv[argv.index('--alias')+1] == 'basalt' and argv[argv.index('--vision')+1] == 'off'
             and argv[-3] == '59.50', 'benchmark identity')
        return argv
    m.A.argv_for = argv_for
    raw = m.details
    m.details = lambda text,mode: details(m,raw,text,mode)
    return m


def check(label):
    m = setup(label,replay=(stage/'prior-service.py').exists())
    need(m.A.flags()['requested_budget_bytes'] == 63887638528, 'budget')
    bank_stamps()
    if CANDIDATE:
        image()
    print(label, m.pin, m.schedule, m.A.argv_for(m.root/'0',PACK))
    print('offline only; ELF', CANDIDATE or 'UNPINNED', 'audits', AUDIT8 or 'UNPINNED', AUDIT or 'UNPINNED')


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] == ['--check']:
        for label in LABELS:
            check(label)
    else:
        label,action = sys.argv[1:]
        if action in ('check','--check'):
            check(label)
        else:
            need(action in ('launch','inside'), 'action')
            permit(label)
            m = setup(label)
            m.audit_gate()
            authorize(label)
            if action == 'inside':
                m.inside()
            else:
                candidate(dual)[2]()
                m.launch(label)
