"""Exercise the generated tile and ahead paths with CPU doubles. No device access."""
import os,sys,json,subprocess as sp,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build23 as b
from build23 import T,base,svc,need,sha,tree,model,change
pins={b.STQ:'04d2b5fcf5623c89d44d0cebe2dcc85af4134486f1fcecdfbadee1b069d98e93',b.IQ:'3b849efe675d4d57deabe733886d6ade1d749b53c5f8b4873d2f47492ce90a86'}
lengths=[1,64,2047,2048,2049,2288,2668,4095,4096,4097,4398,5147,6144,6145,7999,8192,8193]

def check(mode):
    wd=T/('cpu-'+mode);d=wd/'src'/model;receipt=json.loads((wd/'build.json').read_bytes());pin=pins[mode]
    exe,_,verify=svc.artifacts(mode,262144);verify()
    need(sha(exe)==sha(wd/'control')==receipt['control'] and receipt['mode']==mode and pin==receipt['elf'] and all(sha(Path(k))==v for k,v in receipt['inputs'].items()),'build receipt')
    need(tree(T/mode)=={**tree(exe.parents[1]),'bin/basalt':pin},'runtime')
    if mode==b.STQ:
        stq=(d/'prefill_ffn_stq.cpp').read_text();need('rows <= prefillp::kMaxChunk' in stq and 'stripe22::prompt(' in stq and 'rows <= 2048' not in stq,'prime')
        need(stq.replace('rows <= prefillp::kMaxChunk','rows <= 2048').replace('All planned chunks tile BH; retain the file fallback beyond the cap.','Long chunks must retain their local backing and ordinary read-ahead.')==(b.b.wd/'prefill_ffn_stq.cpp').read_text(),'unexpected STQ changes')
    p,a,m,_=[(d/f).read_text() for f in b.files];pp=(wd/'global_peer.cpp').read_text()
    need('if(pf && t>8192)' in pp and 't<=(pf?2048:64)' in pp and 'if (T>8192)' in p,'cutoff')
    r=p[p.index('bool PrefillFfnImpl::route_bh('):p.index('bool PrefillFfnImpl::routed(')]
    r=r.replace('bool PrefillFfnImpl::','bool ').replace('g_.n_embd != 5120','g_.n_embd != 8')
    m=m.replace('#pragma once','').replace('#include "bh_peer.hpp"','').replace('D=5120','D=8')
    start=a[a.index('bool PrefillFfnImpl::start_ahead('):a.index('// Hands the reader')]
    start=start.replace('PrefillFfnImpl::','').replace('m_.prompt_host()', 'host_mock').replace('pf_th_ = std::thread([this] { prefetch_loop(run_layers_); });','')
    issue=a[a.index('bool PrefillFfnImpl::issue_next('):a.index('// The routed experts of one layer')]
    issue=issue.replace('PrefillFfnImpl::','').replace('m_.pack().experts[(size_t) (tier_lo_ + l)]','el_mock').replace('g_.n_ff_exp','2304')
    length=a[a.index('    if (tier_->bh_peer() && (tier_lo_'):a.index('    const float* peer_acc = nullptr;')]
    templates=base/'T414/test13';mock=templates/'mock.cpp.in';ahead=templates/'ahead.cpp.in'
    need(sha(mock)=='a2ad83a0506654a3be02f36c47685d3535e47bacc5d26cb86b1f5930aa76f90c' and sha(ahead)=='791254cb343c99387666d98ee5d89ce3a7fcf46f42afbf18655547447b3b7e60','mock')
    a=ahead.read_text().replace('16384','8192').replace('16385','8193').replace('16383','7999').replace('8334','2668')
    a=a.replace('@START@',start).replace('@ISSUE@',issue).replace('@LENGTH@',length)
    cpp=mock.read_text().split('    for(int t:{1,2047')[0].replace('16384','8192').replace('@MERGE@',m).replace('@ROUTE@',r).replace('@AHEAD@',a)
    cpp+='    for(int t:{'+','.join(map(str,lengths))+'})for(int l:{0,19,20,39})test(l,t);\n'
    cpp+='    test(0,8192,15,true);test(39,2288,0);test(19,7999,5);test(20,2049,2);test(0,8192,8);test(39,6145,15,false,2);test(0,8192,255,false,4);\n}\n'
    with tempfile.TemporaryDirectory(dir=T) as temp:
        tmp=Path(temp);(tmp/'mock.cpp').write_text(cpp)
        sp.run(['c++','-std=c++17','-O1','-fsanitize=undefined','-fno-sanitize-recover=all','mock.cpp','-o','mock'],cwd=tmp,check=True)
        log=sp.run([tmp/'mock'],cwd=tmp,env=dict(os.environ,BH_VERIFY='1'),capture_output=True,text=True)
        need(log.returncode==0,log.stderr[-500:]);text=log.stderr
    for t in lengths:
        rows=len({0,t//2,t-1}|{i for i in range(t) if i%2048 in (0,2047)});n=(t+2047)//2048
        for l in (0,19,20,39):
            need(f'BH EXACT pf=1 L={l} T={t} hits={3*t if t<=8192 else 0} mask={6*t} rows={rows}\n' in text,'merge')
            if 2048<t<=8192:need(f'BH TILED L={l} T={t} tiles={n} calls={n} hits={3*t} quarters={12*t}\n' in text,'dispatch')
    for s in ['T=8192 tiles=4 calls=4 hits=49152 quarters=196608','T=7999 tiles=4 calls=2 hits=12288 quarters=49152','T=2288 tiles=2 calls=0 hits=0 quarters=0']:need(s in text,'edge')
    need('T=8193 tiles=' not in text,'oversize');print('PASS',mode,text.count('BH EXACT'),'CPU mock merges, seams, empty tiles, failure injection, ahead, artifacts')

if __name__=='__main__':
    os.umask(0o077)
    check(b.STQ)  # The IQ1_M control and trial ELF were retired in T479.
    for mode in svc.active_modes():
        for ctx in [8192,262144]:svc.artifacts(mode,ctx)[2]()
    need(b.IQ not in svc.active_modes(),'retired IQ1_M exposed')
