"""T401. Reuse T398 link closures; substitute parity transport/peer and two tier objects only."""
import os,sys,shlex,shutil,subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from serial9 import flags,here,bh,lab,transport
from install_p150 import need,sha,MODES,SERIAL_PINS
src=lab/'.scratch/T388';out=lab/'.scratch/T401'

def change(s,a,b,n=1):
    need(s.count(a)==n,a);return s.replace(a,b)

def peer():
    transport(out,'-DP150_DUAL')
    for name,h in [('bh_peer.hpp','57a8bd68ca74cb897660943c682ccc8ad8f6cbde9e82974cc13905ed6bac23be'),('quarter.hpp','8481ff5b5c9d87880f03b9fdede4e8ef953a6109f87829e9325999b3011bc499'),('global_peer.cpp','1cf37e90e8f778cd94c12302678cc0a5cb8f6ec921abd962609877f663026ade')]:
        need(sha(src/name)==h,'peer template');shutil.copyfile(src/name,out/name)
    s=(out/'global_peer.cpp').read_text()
    s=change(s,'return (75*l+1)/2;', 'return 75*l;')
    s=change(s,'long long routes[2]','long long logical[2][2]{};\n    long long routes[2]')
    s=change(s,'hot=dir.ends_with("/T384/fp4_hot");\n        require(hot || dir.ends_with("/T373/full"),"unknown bank");','''hot=dir.ends_with("/T400/dual_hot");
        require(hot && width==75 && mode==Mode::dual && p150_serial::requested().size()==2,"dual bank/serial mismatch");''')
    s=change(s,'hot?38-(l&1):width','width')
    begin=s.index('        // Source stride');end=s.index('        constexpr off_t record',begin)
    s=s[:begin]+'''        for(int c=0;c<2;c++) cards[c]=std::make_unique<Card>(c,width,true);
        int per_card[2]{};
'''+s[end:]
    s=change(s,'int count=38-(l&1);','''auto& card=*cards[l%2];
            int count=width;
            require(per_card[l%2]==(l/2)*width,"parity bank offset");
            std::fprintf(stderr,"BH parity L=%d slot=%d first=%d count=%d\\n",l,l%2,per_card[l%2],count);''')
    s=change(s,'write_quarters(card.d,card.pool,loaded++,gu,dn);','write_quarters(card.d,card.pool,per_card[l%2]++,gu,dn); ++loaded;')
    s=change(s,'loaded==1500 && first(L)==loaded','loaded==3000 && per_card[0]==1500 && per_card[1]==1500 && first(L)==loaded')
    s=change(s,'        card.d.check_workers();','        for(auto& c:cards) c->d.check_workers();')
    s=change(s,'auto& card=*cards[0];','auto& card=*cards[layer%2];')
    s=change(s,'((first(layer)+r)*Q+q)','(((layer/2)*width+r)*Q+q)')
    s=change(s,'counts[0][pf]','counts[layer%2][pf]',2)
    s=change(s,'s->counts[0][s->pf]','s->counts[s->layer%2][s->pf]')
    s=change(s,'    require(!s->hot || r<38-(l&1),"bank row");','')
    s=change(s,'s->cards[0] && s->slots','s->cards[l%2] && s->slots')
    s=change(s,'    if(!hits) return 0;','    if(!hits) return 0;\n    s->logical[l%2][pf]+=hits;')
    s=change(s,'        require(counts[0][0].pairs+counts[0][1].pairs==served[0]+served[1],"route accounting");','''        for(int c=0;c<2;c++) {
            require(counts[c][0].pairs+counts[c][1].pairs==logical[c][0]+logical[c][1],"card accounting");
            std::fprintf(stderr,"BH logical slot=%d decode=%lld prefill=%lld\\n",c,logical[c][0],logical[c][1]);
        }
        for(int f=0;f<2;f++) require(logical[0][f]+logical[1][f]==served[f],"route accounting");''')
    (out/'global_peer.cpp').write_text('#include "serial9.hpp"\n'+s)
    sp.run([*flags,'-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=out,check=True)

def engine(mode):
    task=MODES[mode][0];template=lab/'.scratch'/task;build=template/'build';work=out/mode
    work.mkdir(exist_ok=True)
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    archive=work/'libexpert_tier.a';shutil.copyfile(build/archive.name,archive)
    for file in ['expert_tier.cpp','expert_tier_ram.cpp']:
        orig=template/'src/src/core'/file
        line,=[s for s in lines if s.endswith(' -c '+str(orig))]
        cmd=shlex.split(line);obj=build/cmd[cmd.index('-o')+1]
        cmd=cmd[:cmd.index('-MD')]+['-iquote',orig.parent,'-c',work/file,'-o',work/obj.name]
        s=orig.read_text();(work/file).write_text(s)
        sp.run(cmd,cwd=build,check=True)
        need(sha(work/obj.name)==sha(obj),'original object mismatch: '+str(obj))
        s=change(s,'38-(l&1)','75').replace('homes_.file<38','homes_.file<75').replace('BhP150Peer::Mode::dma0','BhP150Peer::Mode::dual')
        (work/file).write_text(s);sp.run(cmd,cwd=build,check=True)
        sp.run(['ar','rcs',archive,work/obj.name],cwd=work,check=True)
    args=shlex.split(lines[-1])[2:-2];args.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    args[args.index('-o')+1]=str(work/'control')
    idx=args.index(str(bh/'build/bh_gsq_device.o'));args[idx]=str(lab/'.scratch/T398/device.o')
    sp.run(args,cwd=build,check=True);need(sha(work/'control')==SERIAL_PINS[mode],'single relink')
    args[idx]=str(out/'device.o');args[args.index(str(template/'global_peer.o'))]=str(out/'global_peer.o')
    args[args.index('libexpert_tier.a')]=str(archive);args[args.index('-o')+1]=str(work/'basalt')
    sp.run(args,cwd=build,check=True);print(mode,sha(work/'basalt'),flush=True)
if __name__=='__main__':
    os.umask(0o077);out.mkdir(exist_ok=True)
    need(not (out/'sealed').exists(),'sealed')
    peer()
    for m in MODES:engine(m)
    (out/'sealed').touch(exist_ok=False)
