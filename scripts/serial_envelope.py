"""External T214 acceptance gate. Keep pressure evidence and host postflight outside the timed service."""
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess as sp
import sys
import time

LAB=Path(__file__).resolve().parents[1]
ROOT=LAB/'.scratch/T214'
RUN=ROOT/'abba'
LOG=ROOT/'abba.log'
UNIT='basalt-loss-l0.service'
CONTROL=['/usr/bin/systemctl','--user']
SLICE='labserial214.slice'
SOURCES='''scripts/run_fp4_serial_pair.sh scripts/serial_envelope.py scripts/fp4_serial_pair.py
scripts/ista_loss_guard.py scripts/ista_pilot_guard.py scripts/ista_budget_guard.py scripts/basalt_budget.py
scripts/basalt_warm.py scripts/build_fp4_layer.py probes/ista_quality_pilot/pilot.py
probes/ista_quality_pilot/runtime.sha256 probes/ista_pilot_codec/codec.py probes/ista_pilot_framing/framing.py
probes/ista_loss_plan/plan.py probes/ista_loss_framing/loss_framing.py probes/fp4_layer_build/build.py
probes/fp4_layer_stream/repack.py probes/fp4_layer_pack/layer_pack.py probes/basalt_client/bench.py
probes/basalt_client/long_code.py probes/ista_budget_live/client.py'''.split()


PANEL=False
MIXED=False


def panel_mode(mixed=False):
    global ROOT,RUN,LOG,UNIT,SLICE,PANEL,MIXED
    need(not PANEL,'duplicate configuration')
    PANEL=True
    MIXED=mixed
    ROOT=LAB/('.scratch/T231' if mixed else '.scratch/T228'); RUN=ROOT/'panel'; LOG=ROOT/'panel.log'
    UNIT='basalt-panel-l0.service' if mixed else 'basalt-panel-stock.service'
    SLICE='labserial231.slice' if mixed else 'labserial228.slice'
    SOURCES.extend(['scripts/ista_panel_guard.py','probes/ista_panel/panel.py','probes/ista_panel/__init__.py',
                    'reports/ista-loss-followup.md','scripts/run_ista_panel.sh'])


REPLICA=0
DOWN=False
CACHE=False
GSQ=False
SERVE=0


def serving_mode(task):
    global ROOT,RUN,LOG,UNIT,SLICE,SERVE
    need(task in (364,365,366,367) and not any((PANEL,CACHE,GSQ,SERVE)),'invalid serving mode')
    SERVE=task
    ROOT=LAB/f'.scratch/T{task}'; RUN=ROOT/'live'; LOG=ROOT/'supervisor.log'
    UNIT=f'basalt-a{task}.service'; SLICE=f'labserve{task}.slice'
    SOURCES.extend('''scripts/engine_a_guard.py scripts/run_engine_a.sh probes/engine_a/client.py
        probes/engine_a/suite.py probes/engine_a/grade.py probes/engine_a/test_suite.py
        probes/engine_a/test_server.py reports/engine-a-protocol.md .scratch/T363/suite.json
        .scratch/T363/freeze.sha256'''.split())
    SOURCES.append('scripts/engine_a_treatment.py')
    if task>=366:
        SOURCES.extend('''.scratch/T366/candidate-build.json .scratch/T366/build-exit0 .scratch/T366/build.sha256
            .scratch/T365/live/complete.json .scratch/T365/exit0 .scratch/T014/header-01.bin .scratch/T049/header .scratch/T049/meta'''.split())
    if task==367: SOURCES.extend(['.scratch/T366/live/complete.json','.scratch/T366/exit0'])
    for sub in ('serve','tools'):
        SOURCES.extend(str(p.relative_to(LAB)) for p in sorted((LAB/'.scratch/T041'/sub).rglob('*.py')))


def gsq_mode():
    global ROOT,RUN,LOG,UNIT,SLICE,GSQ
    need(not PANEL and not CACHE and not GSQ,'duplicate configuration')
    GSQ=True
    ROOT=LAB/'.scratch/T354'; RUN=ROOT/'serial'; LOG=ROOT/'serial.log'
    UNIT='basalt-gsq354.service'; SLICE='labserial354.slice'
    SOURCES.extend('''scripts/run_gsq.sh scripts/gsq_guard.py scripts/gsq_identity.py
        scripts/ista_cache_guard.py scripts/ista_cache_identity.py scripts/ista_cache_pss.py
        scripts/down32_guard.py probes/ista_variable_receipt/receipt.py probes/ista_panel/panel.py
        probes/ista_panel/__init__.py probes/gsq_context/plan.py probes/gsq_reader/decode.py
        .scratch/T349/plan.json .scratch/T348/manifest .scratch/T353/logs/build.sha256
        probes/gsq_reader/cleanup.py probes/gsq_recorder/overlay.py probes/gsq_recorder/gsq348.hpp
        reports/gsq-cross-plan.md'''.split())


def cache_mode():
    global ROOT,RUN,LOG,UNIT,SLICE,CACHE
    need(not PANEL and not CACHE,'duplicate configuration')
    CACHE=True
    ROOT=LAB/'.scratch/T334'; RUN=ROOT/'serial'; LOG=ROOT/'serial.log'
    UNIT='basalt-cache334.service'; SLICE='labserial334.slice'
    SOURCES.extend(['scripts/ista_cache_guard.py','scripts/run_ista_cache.sh','scripts/ista_cache_identity.py',
                    'probes/ista_variable_receipt/receipt.py','.scratch/T325/logs/build.sha256',
                    'scripts/ista_cache_pss.py','probes/ista_cache_price/overlay.py','.scratch/T322/manifest',
                    '.scratch/T318/serial/complete.json','reports/ista-cache-price-plan.md',
                    '.scratch/T313/manifest','probes/ista_variable_serial/victim.hpp',
                    'probes/ista_variable_serial/revise.py','probes/ista_variable_serial/factorial.py',
                    'probes/ista_variable_overlay/checks.inc','probes/ista_variable_overlay/prepare.py',
                    'probes/ista_variable_caps/caps.hpp','scripts/down32_guard.py'])


def slot_mode(rep):
    global ROOT,RUN,LOG,UNIT,SLICE,REPLICA
    need(rep in (1,2),'slot replicate')
    panel_mode()
    REPLICA=rep
    ROOT=LAB/f'.scratch/T242/r{rep}'; RUN=ROOT/'panel'; LOG=ROOT/'panel.log'
    UNIT=f'basalt-slots-r{rep}.service'; SLICE=f'labserial242r{rep}.slice'


def down_mode(rep):
    global ROOT,RUN,LOG,UNIT,SLICE,DOWN
    slot_mode(rep)
    DOWN=True
    ROOT=LAB/f'.scratch/T272/r{rep}'; RUN=ROOT/'panel'; LOG=ROOT/'panel.log'
    UNIT=f'basalt-down32-r{rep}.service'; SLICE=f'labserial272r{rep}.slice'
    SOURCES.extend(['scripts/down32_guard.py','probes/ista_panel/slots.py','reports/ista-down32-plan.md',
                    'probes/ista_down32/down32.hpp','.scratch/T266/logs/build.sha256','.scratch/T266/logs/overlay.patch'])
    SOURCES.extend('probes/ista_down32_checked/'+name for name in ('ledger.hpp','impl.hpp','prepare.py','build.sh','inside.sh'))


def need(ok,why):
    if not ok: raise RuntimeError(why)


def manifest():
    lines=[]
    for name in SOURCES:
        path=LAB/name; s=path.lstat()
        need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o022 and path.resolve()==path,'untrusted source')
        lines.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+name+'\n')
    return ''.join(lines).encode()


def seal(pin):
    raw=manifest()
    need(hashlib.sha256(raw).hexdigest()==pin and (ROOT/'launch.sha256').read_bytes()==raw,'launch pin')


def command():
    props=['RuntimeMaxSec=25min','MemoryMax=82G','MemorySwapMax=0','LimitCORE=0','LimitFSIZE=214604800',
           'UMask=0077','TimeoutStopSec=60','KillMode=control-group','SendSIGKILL=yes',
           'StandardOutput=append:'+str(LOG),'StandardError=inherit']
    child='scripts/fp4_serial_pair.py'; action='--compare-l0'
    if SERVE:
        props[0]='RuntimeMaxSec=15min' if SERVE in (364,366) else 'RuntimeMaxSec=80min'
        child='scripts/engine_a_guard.py'; action=f'--serve{SERVE}'
    if GSQ:
        props[0]='RuntimeMaxSec=45min';props[4]='LimitFSIZE=66191360'
        child='scripts/gsq_guard.py'; action='--gsq354'
    if CACHE:
        child='scripts/ista_cache_guard.py'; action='--cache334'
    if PANEL:
        props[0]='RuntimeMaxSec=90min';props[4]='LimitFSIZE=50677760'
        child='scripts/ista_panel_guard.py'
        action=f'--slots-r{REPLICA}' if REPLICA else '--panel-l0' if MIXED else '--panel-stock'
        if DOWN: action=f'--down32-r{REPLICA}'
    birth=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
    return ['/usr/bin/systemd-run','--user','--wait','--collect','--unit='+UNIT,'--slice='+SLICE,
            '--working-directory='+str(RUN),*('--property='+s for s in props),
            '/usr/bin/env','-i','SERIAL_OWNER='+str(os.getpid()),'SERIAL_BIRTH='+birth,
            'HOME='+str(RUN),'TMPDIR='+str(RUN),'PATH=/usr/bin:/opt/cuda/bin',
            'LD_LIBRARY_PATH=/opt/cuda/lib64','LANG=C.UTF-8','CUDA_VISIBLE_DEVICES=GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca',
            'CUDA_DEVICE_ORDER=PCI_BUS_ID','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1','MKL_NUM_THREADS=1',
            str(LAB/'.scratch/T042/venv/bin/python'),'-IB',str(LAB/child),action]


def state():
    out=sp.check_output(CONTROL+['show',UNIT,'-p','LoadState','-p','ActiveState','-p','MainPID','-p','ControlGroup'],text=True,timeout=10)
    values=dict(line.split('=',1) for line in out.splitlines())
    need(values==dict(LoadState='not-found',ActiveState='inactive',MainPID='0',ControlGroup=''),'unit still present')
    base=sp.check_output(CONTROL+['show','-p','ControlGroup','--value','--','-.slice'],text=True,timeout=10).strip()
    root=Path('/sys/fs/cgroup')/base.lstrip('/')
    need(base.startswith('/user.slice/') and root.is_dir() and not (root/SLICE/UNIT).exists(),'cgroup still present or unknown')
    return values


def slice_path():
    base=sp.check_output(CONTROL+['show','-p','ControlGroup','--value','--','-.slice'],text=True,timeout=10).strip()
    need(base.startswith('/user.slice/'),'unknown slice')
    return Path('/sys/fs/cgroup')/base.lstrip('/')/SLICE


def cumulative(root,identity):
    need(root==slice_path() and root.stat().st_ino==identity,'slice identity')
    def counts(name): return dict((k,int(v)) for k,v in (s.split() for s in (root/name).read_text().splitlines()))
    events=counts('memory.events'); swap=int((root/'memory.swap.peak').read_text())
    record=dict(events=events,swap_peak=swap,peak=int((root/'memory.peak').read_text()),cgroup=counts('cgroup.events'))
    print('slice counters',record,flush=True)
    need(not swap and not record['cgroup']['populated'] and all(events[k]==0 for k in ('max','oom','oom_kill','oom_group_kill')),'final pressure or remaining child')
    return record


def asr():
    return sp.check_output(CONTROL+['is-active','qwen-asr.service'],text=True,timeout=10).strip()


def pressure():
    need(LOG.stat().st_size<32*2**20,'log overflow')
    rows=[json.loads(line) for line in LOG.read_text().splitlines() if line.startswith('{"sample":')]
    starts={364:1,365:2,366:1,367:4}.get(SERVE,32 if GSQ else 14 if CACHE else 16 if PANEL else 4)
    need(rows and [x['sample'] for x in rows if x['sample']!='serial']==['pre','post']*starts+['final'],'incomplete pressure record')
    need(all(x['swap']==0 and all(x['events'][k]==0 for k in ('max','oom','oom_kill','oom_group_kill')) for x in rows),'pressure')
    return dict(samples=len(rows),peak=max(x['peak'] for x in rows),events=rows[-1]['events'])


def inspect_all(checks):
    evidence={}; errors={}
    for name,fn in checks.items():
        try: evidence[name]=fn()
        except Exception as exc: errors[name]=repr(exc)
    return evidence,errors


def main(pin,stack):
    need(ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid() and stat.S_IMODE(ROOT.stat().st_mode)==0o700,'private workspace')
    RUN.mkdir(mode=0o700); LOG.touch(exist_ok=False,mode=0o600)
    stop=[]
    def interrupt(sig,frame):
        if not stop: stop.append(sig); raise InterruptedError('signal '+str(sig))
    for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT): signal.signal(sig,interrupt)
    error=None; launched=False; start=time.monotonic(); rc=None; identity=None; root=None; held=None
    sys.path.insert(0,str(LAB/'scripts'))
    try:
        seal(pin); state(); need(asr()=='active','ASR')
        from fp4_serial_pair import accepted,verify,g,leases
        for task,mode in [('T042',fcntl.LOCK_EX),('T050',fcntl.LOCK_SH)]:
            lock=stack.enter_context((LAB/'.scratch'/task/'download.lock').open('rb'))
            fcntl.flock(lock,mode|fcntl.LOCK_NB)
        def lost():
            (ROOT/'broken').touch()
            if launched and rc is None: interrupt(signal.SIGIO,None)
        packs=(g.config.PACK,) if SERVE or GSQ or CACHE or (PANEL and not MIXED) else (accepted()[0],g.config.PACK)
        if SERVE: packs+=(g.config.ENGINE,)
        if SERVE>=366:
            import engine_a_treatment as arm
            packs+=(arm.PATH,)
        if CACHE or GSQ:
            if GSQ: import gsq_identity as cache_id
            else: import ista_cache_identity as cache_id
            packs+=tuple(cache_id.FILES)
        if DOWN:
            import down32_guard as down
            packs+=tuple(down.FILES)
        held=stack.enter_context(leases(packs,lost))
        def inputs():
            held(); g.pack_id()
            if SERVE>=366: arm.verify()
            if DOWN: down.identity()
            if CACHE or GSQ: cache_id.identity()
            elif not SERVE and (not PANEL or MIXED): verify(*accepted())
            held()
        inputs()
        root=slice_path()
        need(not root.exists(),'dedicated slice in use')
        sp.run(CONTROL+['start',SLICE],check=True,timeout=15)
        identity=root.stat().st_ino
        need(cumulative(root,identity)['peak']==0,'stale slice')
        held(); launched=True
        with (ROOT/'service.log').open('xb') as trace:
            result=sp.run(command(),timeout=5530 if PANEL or SERVE in (365,367) else 2830 if GSQ else 1630,stdout=trace,stderr=sp.STDOUT,start_new_session=True)
        rc=result.returncode
        need(rc==0 and 'Finished with result: success' in (ROOT/'service.log').read_text(),'service did not succeed')
    except BaseException as exc:
        error=repr(exc)
    finally:
        for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda n,_:stop.append(n))
        if launched and rc is None:
            try: sp.run(CONTROL+['stop',UNIT],timeout=80,check=True)
            except Exception as exc: error=str(error)+'; stop '+repr(exc)
        def stock():
            old=sys.argv
            try:
                sys.argv=['basalt_warm.py','--check','ista1']
                import basalt_warm
                return basalt_warm
            finally: sys.argv=old
        def recent():
            import ista_budget_guard
            ista_budget_guard.recent(stock())
        def physical():
            need(held is not None,'missing outer leases')
            inputs()
        checks={'teardown':state,'cumulative':lambda:cumulative(root,identity),'asr':asr,'health':lambda:stock().health('post'),
                'journal':lambda:stock().journal(),'recent':recent,'pressure':pressure,
                'sources':lambda:seal(pin),'pack':physical}
        evidence,errors=inspect_all(checks)
        if identity is not None:
            try:
                need(root.stat().st_ino==identity and 'populated 0' in (root/'cgroup.events').read_text(),'nonempty or unknown slice')
                sp.run(CONTROL+['stop',SLICE],check=True,timeout=15)
            except Exception as exc: errors['slice']=repr(exc)
        if evidence.get('asr')!='active': errors['asr']='not active'
        receipt=dict(launch_pin=pin,exit=rc,elapsed=time.monotonic()-start,errors=errors,signal=stop,failure=error,evidence=evidence)
        with (ROOT/'postflight.json').open('x') as out:
            json.dump(receipt,out,sort_keys=True); out.flush(); os.fsync(out.fileno())
        print(json.dumps(receipt),flush=True)
        need(not stop and not errors and not error and rc==0,'no acceptance')
    raw=(RUN/'candidate.json').read_bytes(); report=json.loads(raw)
    if SERVE:
        import engine_a_guard as guard
        need(guard.verify(RUN,SERVE)==report,'serving evidence')
    elif GSQ:
        import gsq_guard as guard
        need(guard.verify(RUN)==report,'GSQ cohort')
    elif CACHE:
        import ista_cache_guard as guard
        need(guard.verify(RUN)==report,'cache cohort')
    elif PANEL:
        import ista_panel_guard as guard
        need(report['panel_sha256']==guard.PIN and len(report['cases'])==8 and len(report['launches'])==16,'panel')
        order=guard.PINNED[REPLICA] if REPLICA else guard.CONTRAST if MIXED else guard.ORDER
        if REPLICA:
            need(not MIXED and report['replicate']==REPLICA,'slot panel')
            cases=guard.panel.load(guard.PLAN.read_bytes(),guard.PIN)
            if DOWN:
                from probes.ista_panel import slots
                prior=slots.cohort(REPLICA,cases)
        models=[guard.p.pilot.ISTA,guard.hybrid.PACK_SHA if MIXED else guard.p.pilot.ISTA]
        need(report['models']==models and tuple((r['case'],r['arm']) for r in report['launches'])==order,'panel schedule')
        for i,arm in order:
            child=json.loads((RUN/(arm+str(i))/'receipt.json').read_bytes())
            expected=accepted()[0] if MIXED and arm=='B' else g.config.PACK
            if REPLICA:
                pin_slots=57 if DOWN or arm=='A' else 53
                folder=RUN/(arm+str(i))
                args=guard.cli.arguments(cases[i-1],expected,folder/'raw',slot_pin=pin_slots)
                if DOWN:
                    args[0]=str(down.ENGINE)
                    down.verify_child(folder,child,arm,len(cases[i-1]['ids']),guard.p.env_for(folder))
                    item=report['launches'][order.index((i,arm))]
                    need(item['down32']==child['down32'] and child['logits']==item['logits'],'down32 binding')
                    if arm=='A': need(child['logits']==prior[i-1,'A']['hash'],'historical drift')
                need(child['argv_sha']==hashlib.sha256(os.fsencode('\0'.join(args))).hexdigest(),'child argv digest')
                need((child['tier']['primary'],child['tier']['slots'])==(33,pin_slots),'slot report')
            need(child['pack']==str(expected) and child['exit']==0 and child['score']==report['cases'][i-1][arm.lower()],'panel binding')
    else: need(len(report['per_turn'])==18 and len(report['tiers'])==4,'cohort')
    # One-shot atomic publication. A marker without an external zero exit is never valid.
    evidence=(ROOT/'postflight.json').read_bytes()
    need(json.loads(evidence)==receipt and not stop,'postflight continuity')
    report['acceptance']=dict(pin=pin,service_exit=rc,postflight_sha256=hashlib.sha256(evidence).hexdigest(),
                              candidate_sha256=hashlib.sha256(raw).hexdigest(),requires_launcher_exit=0)
    staged=RUN/'pending.json'; accepted_path=RUN/'complete.json'
    with staged.open('xb') as out:
        out.write(json.dumps(report,allow_nan=False,indent=2).encode());out.flush();os.fsync(out.fileno())
    held(); need(not stop,'interruption')
    os.link(staged,accepted_path)
    try:
        staged.unlink()
        fd=os.open(RUN,os.O_DIRECTORY|os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
        held(); need(not stop,'interruption')
        if SERVE: print('validated service',SERVE,report['summary'])
        elif GSQ: print('accepted GSQ parity, contexts',len(report['cases']))
        elif CACHE: print('valid measurement; candidate passes:',report['decisions'],report['metrics'])
        elif PANEL: print('accepted down32 panel' if DOWN else 'accepted L0 panel' if MIXED else 'accepted stock panel',report['metrics']['mean_answer_nll'],report['exact'],report['identical_logits'])
        else: print('accepted fixed serial contrast',report['mean_answer_nll'],report['mean_turn_nll'])
    except BaseException:
        accepted_path.unlink(); raise


if __name__=='__main__':
    if sys.argv[1:2] in (['--serve364'],['--serve365'],['--serve366'],['--serve367']):
        serving_mode(int(sys.argv[1][-3:]))
        if sys.argv[2:]==['--manifest']:
            sys.stdout.buffer.write(manifest()); sys.exit(0)
        need(len(sys.argv)==3,'explicit serving seal')
        with ExitStack() as stack: main(sys.argv[2],stack)
        sys.exit(0)
    if sys.argv[1:2] in (['--gsq-manifest'],['--gsq354']): gsq_mode()
    if sys.argv[1:2] in (['--cache-manifest'],['--cache334']): cache_mode()
    if sys.argv[1:2] in (['--panel-manifest'],['--panel-stock']): panel_mode()
    if sys.argv[1:2] in (['--panel-l0-manifest'],['--panel-l0']): panel_mode(True)
    if sys.argv[1:2] in (['--slots-r1'],['--slots-manifest']): slot_mode(1)
    if sys.argv[1:2]==['--slots-r2']: slot_mode(2)
    if sys.argv[1:2] in (['--down32-r1'],['--down32-manifest']): down_mode(1)
    if sys.argv[1:2]==['--down32-r2']: down_mode(2)
    if sys.argv[1:] in (['--manifest'],['--gsq-manifest'],['--cache-manifest'],['--panel-manifest'],['--panel-l0-manifest'],['--slots-manifest'],['--down32-manifest']): sys.stdout.buffer.write(manifest())
    else:
        need(len(sys.argv)==3 and sys.argv[1] in ('--compare-l0','--gsq354','--cache334','--panel-stock','--panel-l0','--slots-r1','--slots-r2','--down32-r1','--down32-r2'),'explicit launch')
        with ExitStack() as stack:
            if not GSQ: main(sys.argv[2],stack)
            else:
                need(not os.path.lexists(RUN),'prior run')
                try: main(sys.argv[2],stack)
                except BaseException:
                    # No child files are evidence on their own. Clean only our fresh,
                    # stopped service's private buffers. Escalate ambiguous teardown.
                    state()
                    root=slice_path()
                    need(not root.exists() or 'populated 0' in (root/'cgroup.events').read_text(),'quarantine')
                    if RUN.exists():
                        sys.path.insert(0,str(LAB))
                        from probes.gsq_reader.cleanup import clean
                        clean(RUN)
                    raise
