"""C007 T201: one stock-only, four-process smoke cohort. No server or candidate."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import selectors
import subprocess as sp
import sys
import time

LAB=Path(__file__).resolve().parents[1]
P=LAB/'probes/ista_quality_pilot'
ROOT=LAB/'.scratch/T201'
sys.path[:0]=[str(LAB/'scripts'),str(P)]
import ista_budget_guard as guard
from ista_budget_guard import require
import pilot


def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def integrity():
    pins=P/'runtime.sha256'
    require(digest(pins)=='2358e706fa5f4247f95d8bb6a42eab4fb6604e1373e31f26759e1ad61843ae49','runtime manifest')
    files={}
    for line in pins.read_text().splitlines():
        expected,name=line.split('  ')
        loc=LAB/name
        require(digest(loc)==expected,'runtime drift: '+name)
        files[str(loc.resolve())]=expected
    guard.pack_id()
    require(digest(guard.config.ENGINE)==pilot.T041,'engine')
    return files


def env_for(folder):
    return dict(PATH='/usr/bin:/opt/cuda/bin',LANG='C.UTF-8',LD_LIBRARY_PATH='/opt/cuda/lib64',
                HOME=str(folder),TMPDIR=str(folder),XDG_CONFIG_HOME=str(folder/'config'),
                XDG_CACHE_HOME=str(folder/'cache'),XDG_DATA_HOME=str(folder/'data'),
                CUDA_CACHE_PATH=str(folder/'cuda'),CUDA_VISIBLE_DEVICES=guard.config.UUID,
                CUDA_DEVICE_ORDER='PCI_BUS_ID')


def collect(proc,deadline,observe,*,stdout_cap=1024,terminal=None):
    """Bounded concurrent stdout+stderr through EOF; a hung child is not an EOS."""
    data=[bytearray(),bytearray()]
    require(type(stdout_cap) is int and 0<stdout_cap<=128+13*768,'stdout limit')
    limits=[stdout_cap,2**20]
    with selectors.DefaultSelector() as sel:
        for index,stream in enumerate((proc.stdout,proc.stderr)):
            sel.register(stream,selectors.EVENT_READ,index)
        next_sample=time.monotonic()+.5
        draining=False
        while sel.get_map() or proc.poll() is None:
            now=time.monotonic()
            require(now<deadline,'child deadline')
            if terminal is not None:
                full=terminal()
                require(full or not draining,'terminal truncation')
                if full and not draining:
                    # Only the original, full, identity-checked inode permits this short drain.
                    # Both pipe caps, EOF and real zero status still required under BOTH clocks.
                    deadline=min(deadline,now+.60)
                    draining=True
            if not draining and now>=next_sample and proc.poll() is None:
                observe(proc)
                next_sample=now+1.5
            for key,_ in sel.select(.1):
                i=key.data
                b=os.read(key.fd,65536)
                if b:
                    require(len(data[i])+len(b)<=limits[i],'excess output')
                    data[i].extend(b)
                else:
                    sel.unregister(key.fileobj)
    require(proc.wait()==0 and time.monotonic()<deadline,'child exit or timeout')
    if terminal is not None: require(terminal(),'missing final size')
    return tuple(map(bytes,data))


def child(folder,pins,index,nonce,stock,cg,normalize,codec):
    folder.mkdir(mode=0o700)
    stock.journal(); guard.recent(stock); stock.health('pre'); guard.sample(cg,'pre')
    require(stock.psutil.virtual_memory().available>=74*2**30,'host headroom')
    guard.pack_id()
    argv=pilot.arguments(pins,index)
    start=time.monotonic_ns()
    def watch(proc):
        # No HTTP polling. The only allowed compute owner is the direct child.
        stock.health('cli',proc); guard.sample(cg,'cli'); guard.recent(stock); guard.pack_id()
    with sp.Popen(argv,env=env_for(folder),stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,
                  cwd=folder,start_new_session=True) as proc:
        try:
            birth=Path('/proc',str(proc.pid),'stat').read_text().rsplit(')',1)[1].split()[19]
            instance=f'{proc.pid}:{birth}'
            require(Path('/proc',str(proc.pid),'exe').resolve(strict=True)==guard.config.ENGINE,'running executable')
            out,err=collect(proc,start/1e9+pilot.DEADLINE_MS/1000,watch)
            end=time.monotonic_ns()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=20)
                except sp.TimeoutExpired:
                    proc.kill(); proc.wait(timeout=10)
    (folder/'stdout').write_bytes(out); (folder/'stderr').write_bytes(err)
    stock.health('post'); stock.journal(); guard.recent(stock); guard.sample(cg,'post'); guard.pack_id()
    normalized=normalize(out,err)
    ids=pilot.parse(pins,index,*normalized)
    text=codec.decode_visible(ids[:-1])
    require(text.strip() and '\ufffd' not in text,'hidden or empty')
    receipt=dict(nonce=nonce,instance=instance,start_ns=start,end_ns=end,code=proc.returncode,
                 argv=list(argv),runtime_id=pins.runtime_id,codec_id=pins.codec_id,
                 stdout_sha=digest(folder/'stdout'),stderr_sha=digest(folder/'stderr'))
    (folder/'receipt.json').write_text(json.dumps(receipt,sort_keys=True))
    print('validated process',folder.name,len(ids),'tokens including EOS',flush=True)
    return pilot.Observation(nonce,instance,argv,pins.image_sha,pins.pack_sha,pins.runtime_id,
                             start//10**6,end//10**6,proc.returncode,False,False,*normalized)


def main():
    require(sys.argv[1:]==['--stock-pilot'],'explicit entry only')
    folder=Path.cwd()
    require(folder==ROOT/'cohort' and not any(folder.iterdir()) and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid(),'fresh private cwd')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    require(cg.name=='basalt-stock-pilot.service' and int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'service')
    require(os.environ['CUDA_VISIBLE_DEVICES']==guard.config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'unexpected environment')
    libs=integrity()
    codec,normalize=bindings()
    stock=guard.bootstrap(guard.config.plan('a1')) # pin verification only; no serve command executed
    folders=[folder/str(i) for i in range(len(pilot.ORDER))]
    runtime=dict(libs=libs,env=[env_for(path) for path in folders],cwd=[str(path) for path in folders])
    (folder/'runtime.json').write_text(json.dumps(runtime,sort_keys=True))
    prompts=tuple(codec.encode(pilot.chat(q)) for q,_ in pilot.TASKS)
    for ids in prompts:
        require(type(ids) is tuple and 2<=len(ids)<=128 and all(type(i) is int and 0<=i<codec.vocab and i!=codec.eos for i in ids),'bad prompt')
    pins=pilot.Pins(str(guard.config.ENGINE),str(guard.config.PACK),pilot.T041,pilot.ISTA,
                    digest(folder/'runtime.json'),codec.identity,codec.eos,codec.vocab,prompts)
    nonces=tuple(secrets.token_hex(16) for _ in folders)
    (folder/'schedule.json').write_text(json.dumps([nonces,pilot.ORDER,prompts]))
    try:
        observations=tuple(child(path,pins,i,n,stock,cg,normalize,codec) for path,(i,_),n in zip(folders,pilot.ORDER,nonces,strict=True))
        report=pilot.evaluate(pins,codec,nonces,observations)
    finally:
        stock.health('post'); stock.journal(); guard.recent(stock); guard.sample(cg,'final')
        require(integrity()==libs,'runtime drift')
    require(not report['fixture'],'fixture codec')
    (folder/'complete.json').write_text(json.dumps(report))
    print('complete pilot',report,flush=True)


def bindings():
    codec_path=LAB/'probes/ista_pilot_codec'
    framing_path=LAB/'probes/ista_pilot_framing'
    require(digest(codec_path/'codec.py')=='f2ae092a905152ef6b90a96771b4f2b4bd7f48738af440af3f0f1390ddb811e1','codec source')
    require(digest(framing_path/'framing.py')=='e09057e0f0bc74fb7bfe357e2409b325cefb0743c616f6c8109ad980d2ce9a2b','framing source')
    sys.path[:0]=[str(codec_path),str(framing_path)]
    from codec import Codec
    from framing import normalize
    codec=Codec()
    require(codec.identity=='aedfcba363a11a8c891bf63b5160b04a31b0917b979f2ac03c3fcce1e347945e' and codec.eos==1 and codec.vocab==129280,'codec identity')
    require(codec.prompts==tuple(codec.encode(pilot.chat(q)) for q,_ in pilot.TASKS) and tuple(map(len,codec.prompts))==(17,22),'frozen prompts')
    return codec,normalize


if __name__=='__main__': main()
