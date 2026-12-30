"""T416 offline only. Rebuild every consumer of the private workspace policy; never run Basalt."""
import os,sys,shlex,shutil,subprocess as sp,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build10 import sha,tree,need,base,change,here,flags,bh,DEST
from install_p150 import FAST_PINS
import p150_native as mx
stage=base/'T416';peer=base/'T407/dual';model=Path('models/deepseek41')
templates={'speed2':('T392','T407/twin/ram2',FAST_PINS['ram2'],'21bbbfcb3a54e9fe282ad9560ff5279f4b78316c671919a3493580289c6b8f2d','91ce5532d84c11caaa995416e8ad4aeaf5710cdfa8a029b0495e912d7dddd9e9'),
           mx.DUAL:('T394','T411/build',mx.PINS[mx.DUAL],'d1db75ab782c108e9b6dc9d3f8090aeca8861c260d8ec40df72899bc9695e63f','7d7979e11b26f48edbe646cd2ddc29284d781632d602ae095901552891decd43')}

def build(mode,action):
    name,tier,control,libpin,tierpin=templates[mode];wd=stage/('cpu-'+mode);src=base/name/'src';build=base/name/'build';overlay=wd/'src';d=overlay/model
    lib='libmodel_deepseek41.a';ar='libexpert_tier.a';orig=src/'src'/model
    need(sha(build/lib)==libpin and sha(base/tier/ar)==tierpin,'template archives')
    need(sha(orig/'prefill_plan.hpp')=='823cccffe8a48ccd520520e9fedbe0dc4aed69bdd5bf2270c2aa090932122979','plan drift')
    need(sha(peer/'global_peer.cpp')=='f446a4acd67fa83f5113c97b394710cdd745762d7164c36a41e428a36ce87bdb','peer drift')
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    link[link.index(str(bh/'build/bh_gsq_device.o'))]=str(peer/'device.o');pi=link.index(str(base/name/'global_peer.o'));link[pi]=str(peer/'global_peer.o')
    link[link.index(ar)]=str(base/tier/ar)
    def emit(exe):
        link[link.index('-o')+1]=str(exe);sp.run(link,cwd=build,check=True);return sha(exe)
    deps=sp.check_output(['ninja','-t','deps'],cwd=build,text=True).splitlines();files=set()
    for row in deps:
        if row and row[0]!=' ':obj=row.split(':')[0]
        if row.strip() in {str(orig/'prefill_plan.hpp'),str(orig/'merge_check.hpp')}:
            need(obj.startswith('CMakeFiles/model_deepseek41.dir/src/models/deepseek41/'),'unexpected consumer');files.add(Path(obj).stem)
    need(len(files)>=22 and {'prefill_ffn.cpp','prefill_ffn_ahead.cpp','ops_kernels.cpp','ops_kernels_routed.cpp','model.cpp','session_prompt.cpp'}<=files,'incomplete include graph')
    def compile(names):
        objs=[]
        for file in sorted(names):
            line,=[v for v in lines if v.endswith(' -c '+str(orig/file))];cmd=shlex.split(line);o=wd/(file+'.o')
            cmd=cmd[:cmd.index('-MD')];cmd.insert(1,'-I'+str(overlay));need(cmd[0]=='/usr/bin/c++','host builds only')
            sp.run([*cmd,'-MD','-MF',str(o)+'.d','-c',d/file,'-o',o],cwd=build,check=True)
            inc=Path(str(o)+'.d').read_text();need(str(d/'prefill_plan.hpp') in inc and str(orig/'prefill_plan.hpp') not in inc,'cap missing')
            objs.append(o);print(mode,file,flush=True)
        sp.run(['ar','rcs',wd/lib,*objs],check=True)
    plan=change((orig/'prefill_plan.hpp').read_text(),'constexpr int kMaxChunk = 16384;','constexpr int kMaxChunk = 8192;  // T416: match prompt allocation, lending and tier reserve')
    if mode==mx.DUAL:
        if not os.getenv('T416_CAP_FALLBACK'):plan=(orig/'prefill_plan.hpp').read_text()
        plan=change(plan,'constexpr int kShortPrompt = 2048;', 'constexpr int kShortPrompt = 1024;')
    if action=='cap':
        wd.mkdir(parents=True);shutil.copytree(orig,d);(d/'prefill_plan.hpp').write_text(plan)
        need(emit(wd/'control')==control,'original link mismatch')
        shutil.copyfile(build/lib,wd/lib)
        test=wd/'plan-test';cc=['/usr/bin/c++','-O1','-std=c++20','-I'+str(overlay),'-I'+str(src/'src'),'-I'+str(src/'include')]
        # Preserve the STQ tight-memory fixture's original synthetic 16K geometry, not its connection to the live maximum.
        tests=d/'prefill_plan_test.cpp';need(sha(tests)=='f78b8dde172962e4b4e8483d08c893f6e051df6fb97372eda6a9b929534905aa','tests drift')
        tests.write_text(change(tests.read_text(),'sp.max_tokens = kMaxChunk;\n        sp.max_rows = (int64_t) kMaxChunk * 8;', 'sp.max_tokens = 16384;\n        sp.max_rows = (int64_t) 16384 * 8;'))
        sp.run([*cc,tests,'-o',test],check=True);sp.run([test],check=True)
        sp.run([*cc,here/'plan13.cpp','-o',wd/'cap-test'],check=True);sp.run([wd/'cap-test'],check=True)
        compile(files);(wd/'cap.sha').write_text(sha(wd/lib));return
    need(action=='link' and (d/'prefill_plan.hpp').read_text()==plan and sha(wd/'control')==control,'cap build')
    if mode==mx.DUAL:
        import tile13,copies13
        need(sha(here/'tile13.py')=='d4238a4b1fca045aea97b54926e88e156ca42b5d5fae243e5d25c0a2c10d355b','tile patch drift')
        link[link.index(str(base/tier/ar))]=str(copies13.archive(wd,base/name,lines))
        ff,pp=tile13.patch((orig/'prefill_ffn.cpp').read_text(),(peer/'global_peer.cpp').read_text())
        merge,ahead=tile13.patch_aux((orig/'merge_check.hpp').read_text(),(orig/'prefill_ffn_ahead.cpp').read_text())
        for n,t in [('prefill_ffn.cpp',ff),('merge_check.hpp',merge),('prefill_ffn_ahead.cpp',ahead)]: (d/n).write_text(t)
        for n in ['bh_peer.hpp','loader10.inc','quarter.hpp']:shutil.copyfile(peer/n,wd/n)
        (wd/'global_peer.cpp').write_text(pp)
        sp.run([*flags,'-include','atomic','-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=wd,check=True)
        (d/'model.cpp').write_text(change((orig/'model.cpp').read_text(),'s.layer_weights.assign(kLayerSlotWeights + lo, kLayerSlotWeights + lo + n);','s.layer_weights.clear(); // T416: no layer above the uniform 16-copy cap'))
        link[pi]=str(wd/'global_peer.o');compile(['model.cpp','prefill_ffn.cpp','prefill_ffn_ahead.cpp','ops_kernels_routed.cpp'])
    else:need(sha(wd/lib)==(wd/'cap.sha').read_text(),'uncapped archive')
    link[link.index(lib)]=str(wd/lib)
    runtime=stage/mode;template=DEST/('speed' if mode==mx.DUAL else 'ram2')
    shutil.copytree(template,runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(tree(runtime)=={**tree(template),'bin/basalt':pin} and pin!=control,'candidate tree')
    (wd/'pin').write_text(pin+'\n');print(mode,pin,flush=True)
if __name__=='__main__':
    os.umask(0o077);action,mode=sys.argv[1:];build(mode,action)
