"""Offline only. No load or execution of the linked adapter."""
import hashlib,json,os,shlex,subprocess
from pathlib import Path
src=Path(__file__).resolve().parent
root=src.parents[1]
tt=(root/'../../FROM-GITHUB/tenstorrent/tt-metal').resolve()
out=root/'.scratch/T119'
out.mkdir(exist_ok=True)
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
os.environ['TMPDIR']=str(out)
b=tt/'build-arch'
def run(args):
    print(shlex.join(map(str,args)),flush=True)
    subprocess.run(args,cwd=out,check=True)
if subprocess.check_output(['git','rev-parse','HEAD'],cwd=tt,text=True).strip()!='cbd2992f8c73d2f440aa67626cb841eb1510b814': raise RuntimeError('HEAD')
db=b/'compile_commands.json'
for path,expected in [(db,'50a3007d0e71cd985f00e7aa51e5fd548dc3300fca53193c87c7bd00a3702b72'),(b/'tt_metal/libtt_metal.so','25681ea0b5c846643e5d51f1ce41c906ee3d589e71f16fc818acb3747580a8c3')]:
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected: raise RuntimeError(path)
cmd,=[shlex.split(e['command']) for e in json.loads(db.read_bytes()) if e['file'].endswith('/tt_metal/impl/program/program.cpp')]
if cmd[0]!='/usr/bin/g++' or cmd[-4]!='-o' or cmd[-2]!='-c': raise RuntimeError('command')
run([*cmd[:-4],'-c',src/'adapter.cpp','-o','adapter.o'])
libs=[b/p for p in ('tt_metal','tt_stl','lib','tt_metal/third_party/umd/lib')]
run([cmd[0],'-shared','-Wl,-z,defs','adapter.o','-o','adapter.so',*[f'-L{d}' for d in libs],'-ltt_metal','-ltt_stl','-ltt-umd','-ltracy','-pthread'])
s=subprocess.check_output(['nm','-DC',out/'adapter.so'],text=True)
(out/'symbols.log').write_text(s)
for key in (' T preflight::inspect(', ' T preflight::prepare_once(', ' U tt::tt_metal::experimental::program_preparation::prepare(', 'ProgramImpl::circular_buffers()', 'CircularBufferImpl::address()', 'GetRuntimeArgs(', 'get_sanitizer_hash'):
    if key not in s: raise RuntimeError(key)
run([cmd[0],'-std=c++20','-Wall','-Werror',src/'fixtures.cpp','-o','cpu'])
run(['./cpu'])
