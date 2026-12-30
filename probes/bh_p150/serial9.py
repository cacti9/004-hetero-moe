"""Build the serial-only device transport out of tree. Reproduce old ELFs before substituting it."""
from pathlib import Path
import os,shlex,subprocess as sp,sys
here=Path(__file__).resolve().parent
lab=here.parents[1]
sys.path.insert(0,str(lab/'scripts'))
from install_p150 import MODES,sha,need
bh=lab/'.scratch/T368/bh-gsq-tp4'
out=lab/'.scratch/T398'
flags=['g++','-std=gnu++20','-O3','-march=x86-64-v4','-ffp-contract=off','-I'+str(here),'-I'+str(bh/'src'),'-I'+str(bh/'build'),'-Wall','-Wextra','-Wno-unused-parameter']

def transport(folder,*defs):
    src=bh/'src/bh_gsq_device.cpp'
    need(sha(src)=='5dde5aa848f6bd36e90ec96962b9bea66a8cca4963cdd41988a41bd79852e650','device source drift')
    s=src.read_text().replace('"Missing BAR0/BAR4 mappings on " + path','"Missing BAR0/BAR4 mappings on slot " + std::to_string(device_id)')
    start=s.index('    const std::string path = "/dev/tenstorrent/"')
    end=s.index('    tenstorrent_power_state pwr',start)
    src=folder/'bh_gsq_device.cpp'
    src.write_text('#include "serial9.hpp"\n'+s[:start]+'    impl_->fd = p150_serial::open_slot(device_id);\n\n'+s[end:])
    sp.run([*flags,*defs,'-c',src,'-o',folder/'device.o'],check=True)

def relink(mode,task,original):
    root=lab/'.scratch'/task
    cwd=root/'build'
    line=sp.check_output(['ninja','-t','commands','basalt'],cwd=cwd,text=True).splitlines()[-1]
    args=shlex.split(line)
    need(args[:3]==[':','&&','/usr/bin/c++'] and args[-2:]==['&&',':'],'link recipe changed')
    args=args[2:-2]
    args.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    dest=args.index('-o')+1
    need(args[dest]==str(root/'bin/basalt') and sha(root/'bin/basalt')==original,'original ELF drift')
    args[dest]=str(out/(mode+'.control'))
    sp.run(args,cwd=cwd,check=True)
    need(sha(Path(args[dest]))==original,'control relink mismatch: '+mode)
    args[args.index(str(bh/'build/bh_gsq_device.o'))]=str(out/'device.o')
    args[dest]=str(out/mode)
    sp.run(args,cwd=cwd,check=True)
    print(mode,sha(out/mode),flush=True)

if __name__=='__main__':
    os.umask(0o077);out.mkdir(exist_ok=True)
    transport(out)
    for mode,(task,original) in MODES.items():relink(mode,task,original)
