"""Compile/link only; never import, dlopen or run the resulting library."""
import hashlib,json,os,shlex,subprocess
from pathlib import Path
src=Path(__file__).resolve().parent
root=src.parents[1]
tt=(root/'../../FROM-GITHUB/tenstorrent/tt-metal').resolve()
out=root/'.scratch/T125'
out.mkdir(exist_ok=True)
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
os.environ['TMPDIR']=str(out)
b=tt/'build-arch'
def run(args):
    print(shlex.join(map(str,args)),flush=True)
    subprocess.run(args,cwd=out,check=True)
if subprocess.check_output(['git','rev-parse','HEAD'],cwd=tt,text=True).strip()!='cbd2992f8c73d2f440aa67626cb841eb1510b814': raise RuntimeError('HEAD')
db=b/'compile_commands.json'
factory=src.parent/'iq_factor_diag/factory.hpp'
pre=src.parent/'iq_factor_preflight'
for path,expected in [(db,'50a3007d0e71cd985f00e7aa51e5fd548dc3300fca53193c87c7bd00a3702b72'),
                      (b/'tt_metal/libtt_metal.so','25681ea0b5c846643e5d51f1ce41c906ee3d589e71f16fc818acb3747580a8c3'),
                      (factory,'72fa469ecad4a92b55e201fbd4743dfd796346857a3f50130431cd02414c79b3'),
                      (pre/'adapter.cpp','25f32474649e09148924a27a9d8e187f32876f3e84e3fb650d0ac052ccf3c6c3'),
                      (pre/'verify.hpp','658804aae4e9ed0c130d85b52a4ed0906d8550fee350dea3138f2e4763261dbe')]:
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected: raise RuntimeError(path)
# Isolate a copy of just the function, using the original diag::Work, not a second workload.
text=factory.read_text()
body='using diag::Buffer; using diag::Work; namespace distributed=diag::distributed;\n'+text[text.index('inline Work build('):].rstrip().removesuffix('}')
for old,new in [('inline Work build(', 'Retained build_retained('),
                ('CreateKernel(p,kernels+"/compute.cpp"','auto compute=CreateKernel(p,kernels+"/compute.cpp"'),
                ('return w;', 'return {std::move(w),{reader,writer,compute}};')]:
    if body.count(old)!=1: raise RuntimeError(old)
    body=body.replace(old,new)
(out/'retained.inc').write_text(body)
cmd,=[shlex.split(e['command']) for e in json.loads(db.read_bytes()) if e['file'].endswith('/tt_metal/impl/program/program.cpp')]
if cmd[0]!='/usr/bin/g++' or cmd[-4]!='-o' or cmd[-2]!='-c': raise RuntimeError('command')
run([*cmd[:-4],'-iquote',out,'-c',src/'binding.cpp','-o','binding.o'])
libs=[b/p for p in ('tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib')]
run([cmd[0],'-shared','-Wl,-z,defs','binding.o','-o','binding.so',*[f'-L{d}' for d in libs],'-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-lcrypto','-pthread'])
s=subprocess.check_output(['nm','-DC',out/'binding.so'],text=True)
(out/'symbols.log').write_text(s)
for key in (' T binding::build_retained(', ' T binding::prepare_and_export(', ' T binding::recheck(',
            ' T preflight::prepare_once(', ' U tt::tt_metal::experimental::program_preparation::prepare(',
            'ProgramImpl::get_kernel(', 'Kernel::binaries(', 'll_api::memory::process_spans(', ' U SHA256'):
    if key not in s: raise RuntimeError(key)
if 'EnqueueMeshWorkload' in s: raise RuntimeError('dispatch import')
run([cmd[0],'-std=c++20','-Wall','-Werror',src/'fixtures.cpp','-lcrypto','-o','cpu'])
run(['./cpu'])
