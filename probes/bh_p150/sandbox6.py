"""One Python solution per isolated process; compare JSON in parent, never send keys."""
import json,subprocess as sp,os,sys,resource,tempfile,re
from pathlib import Path
RUNNER='''
import sys,ctypes as c,json,errno
lib=c.CDLL('libseccomp.so.2');lib.seccomp_init.restype=c.c_void_p
ctx=c.c_void_p(lib.seccomp_init(0x50000|errno.EPERM))
if not ctx: raise RuntimeError('seccomp')
for name in 'read write close pread64 fstat newfstatat statx lseek getdents64 openat readlink readlinkat access fcntl brk mmap mremap munmap mprotect madvise futex clock_gettime gettimeofday getrusage getrandom getpid gettid getuid geteuid getgid getegid rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack exit exit_group'.split():
    nr=lib.seccomp_syscall_resolve_name(name.encode())
    if nr<0 or lib.seccomp_rule_add(ctx,0x7fff0000,nr,0):raise RuntimeError('filter')
if lib.seccomp_load(ctx):raise RuntimeError('load')
print('FILTERED',flush=True)
code,tests=json.load(sys.stdin)
ns={'__name__':'solution'}
exec(compile(code,'solution','exec'),ns)
print(json.dumps([ns['solve'](*args) for args in tests],allow_nan=False))
'''
def limits():
    for kind,value in [('CORE',0),('AS',384<<20),('CPU',3),('NOFILE',48),('FSIZE',1<<20)]:resource.setrlimit(getattr(resource,'RLIMIT_'+kind),(value,value))

def run(code,tests):
    if sys.version_info[:2]!=(3,14):raise RuntimeError('use /usr/bin/python3')
    cmd=['/usr/bin/bwrap','--unshare-all','--unshare-user','--disable-userns','--die-with-parent','--new-session','--clearenv','--cap-drop','ALL','--symlink','usr/lib','/lib','--symlink','usr/lib','/lib64']
    for name in ('bin/python3.14','lib/python3.14','lib/libpython3.14.so.1.0','lib/ld-linux-x86-64.so.2','lib/libc.so.6','lib/libm.so.6','lib/libseccomp.so.2','lib/libz.so.1','lib/libffi.so.8','lib/libgcc_s.so.1','lib/libbz2.so.1.0','lib/liblzma.so.5','lib/libexpat.so.1'):
        path='/usr/'+name
        if Path(path).exists():cmd.extend(['--ro-bind',path,path])
    cmd+=['--size','4096','--tmpfs','/usr/lib/python3.14/site-packages','--remount-ro','/usr/lib/python3.14/site-packages','--remount-ro','/','--','/usr/bin/python3.14','-ISB','-c',RUNNER]
    with tempfile.TemporaryFile() as output:
        try:
            r=sp.run(cmd,input=json.dumps([code,tests]).encode(),stderr=sp.DEVNULL,stdout=output,timeout=6,env={},preexec_fn=limits)
        except sp.TimeoutExpired:return None
        output.seek(0)
        if output.readline(100)!=b'FILTERED\n':raise RuntimeError('sandbox bootstrap failed')
        if r.returncode:return None
        try:return json.loads(output.read())
        except (ValueError,UnicodeError,RecursionError):return None

def score(text,task):
    blocks=re.findall(r'```(?:python3?|py)?[ \t]*\r?\n(.*?)```',text,re.S|re.I)
    if len(blocks)!=1:return False
    args,keys=zip(*task['cases']);actual=run(blocks[0],args)
    try:return json.dumps(actual,sort_keys=True,allow_nan=False)==json.dumps(keys,sort_keys=True,allow_nan=False)
    except (ValueError,TypeError,RecursionError):return False
if __name__=='__main__':
    assert run('import math, collections, heapq, itertools, functools, fractions, decimal, re, datetime, bisect, typing\ndef solve(x):return math.factorial(x)',[[5]])==[120]
    assert run('import os\ndef solve():return os.listdir("/")',[[]]) and run('def solve():return open("/etc/passwd").read()', [ [] ]) is None
    assert run('import os\ndef solve():return os.fork()', [[]]) is None
    assert run('import os\ndef solve():return os.system("true")', [[]])!=[0]
    assert run('def solve():return open("/test","w").write("x")',[[]]) is None
    assert score('```python\ndef solve(x):return x+1\n```',{'cases':[[[3],4]]})
    print('Sandbox checks passed')
