"""Private capture-only relink; build an independent local 16K calibration request."""
from pathlib import Path
import os,sys,json,shutil,shlex,subprocess as sp
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from build14 import base,bh,flags,prior,src,dual,DEST,sha,tree,need,change,CANDIDATE
stage=base/'T429';wd=stage/'cpu'

def freeze():
    lab=base.parent;sys.path[:0]=[str(lab),str(base/'T389')]
    import workload as w
    from probes.ista_panel.panel import _codec
    tok,enc,*_=_codec()
    def tokens(s):return len(tok.encode(enc.encode_messages([dict(role='user',content=s)],thinking_mode='chat',drop_thinking=True),parse_special=True))
    paths=['reports/p150-phase13.md','probes/bh_p150/tile13.py','probes/bh_p150/homes15.py','scripts/p150_service.py','probes/bh_p150/matched13.py','scripts/install_p150.py']
    docs='\n'.join(name+'\n'+(lab/name).read_text() for name in paths)
    def text(n):return 'Read these local implementation notes and source excerpts.\n'+docs[:n]+'\nExplain what guards prevent unsafe changes in two sentences.'
    lo,hi=0,len(docs)
    while lo<hi:
        n=(lo+hi+1)//2
        if tokens(text(n))<=16000:lo=n
        else:hi=n-1
    s=next(text(n) for n in range(lo,lo-60,-1) if tokens(text(n))==16000)
    need(not any(v['text'] in s for v in w.load()['rows'].values()),'duplicate request')
    row=dict(id='L16',split='test',cap=32,seed=378,text=s,prompt_n=16000)
    row['request_sha']=w.sha(w.blob(w.payload(row)));file=stage/'prompt.json'
    with file.open('x') as f:json.dump(row,f,sort_keys=True)
    print('frozen',sha(file),row['request_sha'])

def build():
    wd.mkdir();build=src/'build';lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    for old,new in [(bh/'build/bh_gsq_device.o',base/'T407/dual/device.o'),(src/'global_peer.o',prior/'global_peer.o'),('libmodel_deepseek41.a',prior/'libmodel_deepseek41.a'),('libexpert_tier.a',prior/'libexpert_tier.a')]:link[link.index(str(old))]=str(new)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    need(emit(wd/'control')==CANDIDATE,'T416 control link')
    need(sha(prior/'global_peer.cpp')=='9a5ffea26e4f0d87372d6be70edae18e86790d490e8b2f38afff66fcf5b362e1','peer drift')
    for name in ['bh_peer.hpp','loader10.inc','quarter.hpp']:shutil.copyfile(prior/name,wd/name)
    capture='''    if (pf && (l==0 || l==10 || l==19 || l==20 || l==30 || l==39)) {
        static int next[40]={};
        const int j=next[l]++;
        require(j<24 && std::getenv("BH_VERIFY"),"capture limit");
        char path[512];
        std::snprintf(path,sizeof(path),"@CAP@/%02d-%02d.f32",l,j);
        FILE *f=std::fopen(path,"wbx");
        require(f!=nullptr,"capture open");
        const size_t count=size_t(t)*K;
        const auto got=std::fwrite(x,sizeof(float),count,f);
        require(std::fclose(f)==0 && got==count,"capture write");
        std::fprintf(stderr,"CAP17 L=%d i=%d T=%d\\n",l,j,t);
    }
'''.replace('@CAP@',str(stage/'rows'))
    key='    s->active.assign(t,0);'
    (wd/'global_peer.cpp').write_text(change((prior/'global_peer.cpp').read_text(),key,capture+key))
    sp.run([*flags,'-include','atomic','-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=wd,check=True)
    link[link.index(str(prior/'global_peer.o'))]=str(wd/'global_peer.o')
    runtime=stage/dual;template=DEST/'speed';shutil.copytree(template,runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(tree(runtime)=={**tree(template),'bin/basalt':pin} and pin!=CANDIDATE,'tree');print('PASS capture-only',pin)

if __name__=='__main__':
    os.umask(0o077);stage.mkdir(exist_ok=True);{'freeze':freeze,'build':build}[sys.argv[1]]()
