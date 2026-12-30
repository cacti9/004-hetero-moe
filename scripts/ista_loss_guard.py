"""T211: stock only, serial diagnostic at one fixed conversation. No generated comparisons."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import resource
import stat
import subprocess as sp
import sys
import time

LAB=Path(__file__).resolve().parents[1]
ROOT=LAB/'.scratch/T211'
sys.path[:0]=[str(LAB/'scripts'),str(LAB)]
import ista_pilot_guard as p
from ista_pilot_guard import guard as g, digest, require
from probes.ista_loss_plan import plan
from probes.ista_loss_framing import loss_framing as frame


def setup():
    require(digest(Path(p.__file__))=='eccc75e6d90178f4b986108b1dcb5cc70e9e4e0ff72ebddbae41dcbd18d06615','pilot parent')
    require(digest(Path(plan.__file__))=='5fa4d21ba8d19184d9397ff823896b46c3c08acbed99fbde6ef4dfde1e57f0a1','scorer')
    require(digest(Path(frame.__file__))=='5e91a763bc628fc9d1b3c19daa77e45a12fdfa6fd9e71d982454038cded75922','framing')
    p.bindings() # Check exact codec and spill parser sources before using them.
    raw=(LAB/'.scratch/T208/plan.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()=='b34c6b793097ba61c9568c193b2d3ee090fd247aa27158870567ba4bdf2e68f3','plan pin')
    require(plan.blob(plan.build())==raw,'regeneration')
    x=json.loads(raw)
    require(len(x['ids'])==415 and x['vocab']==frame.VOCAB and x['eos']==1 and len(x['eos_indices'])==18 and len(x['answer_indices'])==29,'plan geometry')
    return x


def arguments(x,pack,output,*,slot_pin=None):
    extra=[]
    if slot_pin is not None:
        require(type(slot_pin) is int and slot_pin in (53,57) and pack==g.config.PACK,'stock slot pin')
        extra=['--expert-cache',str(40*slot_pin)]
    return [str(g.config.ENGINE),'--model',str(pack),'--gpu','0','--max-context','8192','--kv','fp8',
            '--ple-io','direct','--ram-reserve-mib','12288','--vram-reserve-mib','4096',
            '--spec','0','--suffix-draft','0','--seed','12417','--temperature','0','--top-p','1','--greedy',
            '--max-new','1','--eos-ids','1','--diag-serial-prompt','--diag-logits',str(output),
            *extra,'--tokens',','.join(map(str,x['ids']))]


def run(folder,x,stock,cg,pack,check,*,panel_score=None,slot_pin=None,down_arm=None,cache_arm=None,gsq_arm=None):
    import numpy as np
    n=len(x['ids'])
    if gsq_arm is not None:
        require(cache_arm is None and n==128 and x['ids'][0]==0 and 1 not in x['ids'],'GSQ geometry')
        cache_arm=gsq_arm
    elif panel_score is None:
        require(n==415 and plan.digest(plan.blob(x))==plan.FROZEN,'T208 plan')
    else:
        require(70<=n<=98 and x['eos_indices']==[n-1] and x['ids'][-1]==1,'panel geometry')
    folder.mkdir(mode=0o700)
    check(); stock.journal(); g.recent(stock); stock.health('pre'); g.sample(cg,'pre')
    require(stock.psutil.virtual_memory().available>=74*2**30,'available memory')
    raw_size=frame.STRIDE*len(x['ids'])
    require(resource.getrlimit(resource.RLIMIT_FSIZE)[0]==raw_size,'wrong file ceiling')
    file=folder/'raw'
    require(slot_pin is None or panel_score is not None,'panel only')
    argv=arguments(x,pack,file,slot_pin=slot_pin)
    env=p.env_for(folder)
    engine=g.config.ENGINE
    watcher=nullcontext()
    if cache_arm is not None:
        if gsq_arm is not None: import gsq_guard as cache
        else: import ista_cache_guard as cache
        require(slot_pin is None and panel_score is None and down_arm is None and pack==g.config.PACK,'cache scope')
        argv,env,engine=cache.launch(folder,x,cache_arm)
        mappings=set()
        watcher=cache.identity.watch(engine)
        memory=[]
        boundary={'previous':0,'cut_ns':None,'last_watch_ns':None}
    if down_arm is not None:
        import down32_guard as down
        require(down_arm in down.MODES and slot_pin==57 and folder.name==down_arm+str(x['case']) and
                folder.parent in [LAB/f'.scratch/T272/r{j}/panel' for j in (1,2)],'private panel only')
        down.identity()
        engine=down.ENGINE
        argv[0]=str(engine)
        env[down.ENV]=down.MODES[down_arm]
        mappings=set()
        watcher=down.profile_watch()
    def watch(proc):
        if cache_arm is not None:
            cache.identity.sample(proc,engine,mappings)
            if gsq_arm is not None: cache.live(proc,birth,engine,cg)
            else: cache.pss.observe(memory,proc,birth,engine,cg,same)
        if down_arm is not None: down.sample(proc,mappings)
        stock.health('serial',proc); g.sample(cg,'serial'); g.recent(stock); check()
        if cache_arm is not None: boundary['last_watch_ns']=time.monotonic_ns()
    with file.open('x+b') as f:
        def same():
            s=os.fstat(f.fileno())
            require(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1 and s.st_uid==os.getuid() and os.path.samestat(s,file.lstat()),'logit file identity')
            return s.st_size
        def terminal():
            size=same()
            require(boundary['previous']<=size<=raw_size,'output size drift')
            boundary['previous']=size
            if size==raw_size and boundary['cut_ns'] is None:
                boundary['cut_ns']=time.monotonic_ns()
                # Record whether this boundary was seen while still waiting, not retroactively.
                status=proc.poll()
                require(status in (None,0),'unsuccessful terminal child')
                boundary['phase']='unreaped' if status is None else 'exit-first'
                cache.terminal_health(stock,cg,check,proc.pid if status is None else None)
                boundary['watch_done_ns']=time.monotonic_ns()
                require(same()==raw_size,'terminal inode')
            return size==raw_size
        require(same()==0,'stale logits')
        try:
            start=time.monotonic_ns()
            with watcher, sp.Popen(argv,cwd=folder,env=env,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True) as proc:
                try:
                    birth=Path('/proc',str(proc.pid),'stat').read_text().rsplit(')',1)[1].split()[19]
                    require(Path('/proc',str(proc.pid),'exe').resolve(strict=True)==engine and os.path.samefile(Path('/proc',str(proc.pid),'exe'),engine),'wrong engine')
                    out,err=p.collect(proc,start/1e9+300,watch,stdout_cap=128+13*len(x['ids']),
                                      terminal=terminal if cache_arm is not None else None)
                    end=time.monotonic_ns()
                    if cache_arm is not None:
                        cache.drain(boundary,start,end)
                        # Immediately after EOF and wait; no child-specific /proc access.
                        stock.health('serial'); g.sample(cg,'serial'); g.recent(stock); check()
                except BaseException:
                    if cache_arm is not None:
                        print('cache observer failure',folder.name,'status before cleanup',proc.poll(),boundary,flush=True)
                    raise
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try: proc.wait(timeout=20)
                        except sp.TimeoutExpired:
                            proc.kill(); proc.wait(timeout=10)
            if gsq_arm is None: (folder/'stdout').write_bytes(out)
            (folder/'stderr').write_bytes(err)
            stock.health('post'); g.recent(stock); g.sample(cg,'post'); check()
            require(same()==raw_size,'logit length')
            raw=f.read(raw_size+1)
        finally:
            same(); file.unlink()
    if cache_arm is not None:
        return cache.score(folder,x,cache_arm,argv,env,engine,mappings,proc.pid,birth,start,end,out,err,raw,memory,boundary)
    if down_arm is not None:
        err,ledger=down.parse(err,down_arm,n)
    rows=frame.validate(tuple(x['ids']),out,err,raw,eos_indices=tuple(x['eos_indices']),l0_mx=pack!=g.config.PACK)
    require(len(rows)==n,'row count')
    text=err.decode('utf-8')
    count=int(g.match(r'TIER final: (\d+) lookups: .*?0\.0% second card.*?dropped 0,',text))
    require(count==n*40*6,'routing count')
    primary,ram,file_homes=map(int,g.match(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies 0',text))
    slots=int(g.match(rf'VRAM expert tier (\d+) of 384 experts per layer \({primary} beside the prompt workspaces\)',text))
    if slot_pin is not None:
        require((primary,slots)==(33,slot_pin),'actual GPU homes or slots differ')
        g.match(r'VRAM expert tier 9\.19 GiB, 33 of 384 experts per layer \(9%\); CPU pool (15) workers',text)
    copies=(slots-primary)*40
    g.match(rf'VRAM expert tier seed: {copies} of {copies} copy slots filled from the {ram} experts a layer held in RAM',text)
    reads=int(g.match(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',text))
    require(20<=primary<slots<=65 and 140<=ram<=240 and primary+ram+file_homes==384,'unexpected residency')
    logits=np.frombuffer(raw,dtype='<f4').reshape(n,frame.VOCAB)
    result=(plan.score if panel_score is None else panel_score)(x,logits)
    proof=dict(pid=proc.pid,birth=birth,start_ns=start,end_ns=end,exit=proc.returncode,
               argv_sha=hashlib.sha256(os.fsencode('\0'.join(argv))).hexdigest(),env=env,
               stdout=digest(folder/'stdout'),stderr=digest(folder/'stderr'),logits=hashlib.sha256(raw).hexdigest(),
               tier=dict(primary=primary,slots=slots,ram=ram,file=file_homes,reads=reads),
               pack=str(pack),lookups=count,score=result)
    if down_arm is not None: proof.update(down32=ledger,maps=down.confirm_maps(mappings),profile_read=True)
    (folder/'receipt.json').write_text(json.dumps(proof,allow_nan=False,sort_keys=True))
    print('validated serial loss',folder.name,count,'lookups',flush=True)
    return proof


def main():
    require(sys.argv[1:]==['--stock-repeat'],'explicit launch')
    folder=Path.cwd()
    require(folder==ROOT/'repeat' and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid() and not any(folder.iterdir()),'fresh directory')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    require(cg.name=='basalt-loss-stock.service' and int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'cgroup')
    require(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'environment')
    libs=p.integrity(); x=setup()
    stock=g.bootstrap(g.config.plan('a1'))
    try:
        a,b=[run(folder/name,x,stock,cg,g.config.PACK,g.pack_id) for name in ('one','two')]
    finally:
        stock.health('post'); stock.journal(); g.recent(stock); g.sample(cg,'final')
        require(p.integrity()==libs,'library drift')
    require(a['end_ns']<b['start_ns'] and (a['pid'],a['birth'])!=(b['pid'],b['birth']),'process schedule')
    report={k:[r['score'][k] for r in (a,b)] for k in ('mean_answer_nll','mean_turn_nll')}
    report.update(identical_logits=a['logits']==b['logits'],turn_delta=[v['mean_answer_nll']-u['mean_answer_nll'] for u,v in zip(a['score']['per_turn'],b['score']['per_turn'],strict=True)])
    (folder/'complete.json').write_text(json.dumps(report,allow_nan=False))
    print('complete serial repeat',report,flush=True)


if __name__=='__main__': main()
