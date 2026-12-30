"""Reproduce T041 link, instrument private --gpu-plan to print the otherwise hidden home/copy split."""
import sys,os,shlex,subprocess as sp,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen12 import work,base,stock,pinned,need
os.umask(0o077);build=base/'T041/build';source=base/'T003/basalt';folder=work/'bin';folder.mkdir();exe=folder/'basalt'
lines=sp.check_output(['ninja','-t','commands','basalt'],text=True,cwd=build).splitlines()
link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d');link[link.index('-o')+1]=str(exe)
sp.run(link,check=True,cwd=build);pinned(exe,stock)
for name,library,old,new in [('model','libmodel.a','TierFit f = plan_tier(t);','''TierFit f = plan_tier(t);
    std::fprintf(stderr,"SLOTS primary=%d copies=%lld ram=%d file=%d slot=%llu budget=%llu free=%llu\\n",f.main,(long long)(f.start-f.main),f.ram,f.file,(unsigned long long)f.one_each,(unsigned long long)t.resident_budget,(unsigned long long)t.free);'''),
('models/deepseek41','libmodel_deepseek41.a','t.ram_reserve = platform::ram_reserve();','t.ram_reserve = platform::ram_reserve(); t.resident_budget = spec.resident_budget;')]:
    origin=f'/src/src/{name}/memory_plan.cpp';line,=[s for s in lines if s.endswith(' -c '+origin)]
    args=shlex.split(line.replace('/src/',str(source)+'/').replace('/lab/build/',str(build)+'/'))
    orig=source/origin[5:];src=work/'memory_plan.cpp';text=orig.read_text();need(text.count(old)==1,old);src.write_text('#include <cstdio>\n'+text.replace(old,new))
    obj=work/'memory_plan.cpp.o';args=args[:args.index('-MD')]+['-iquote',orig.parent,'-c',src,'-o',obj];sp.run(args,check=True,cwd=build)
    ar=work/library;shutil.copyfile(build/library,ar);sp.run(['ar','rcs',ar,obj],check=True);link=[str(ar) if s==library else s for s in link]
sp.run(link,check=True,cwd=build);shutil.copytree(base/'T041/data/profiles',work/'data/profiles');print('Diagnostic only',exe)
