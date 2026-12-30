"""Replay only affected stock compile/archive steps; never execute the resulting binary."""
from pathlib import Path
import sys, os, shutil, subprocess as sp, shlex

root = Path(__file__).resolve().parent
build, src, out = root/'build', root/'src', root/'nano'
target = root/'bin/basalt-nano'
overlay = Path(sys.argv[1]).resolve(strict=True)
args = sys.argv[2:]
crypto = args[-1:] == ['-lcrypto']
extras = [str(Path(p).resolve(strict=True)) for p in (args[:-1] if crypto else args)]
assert all(p.endswith('.o') and Path(p).is_file() for p in extras)
assert overlay.is_dir() and not overlay.is_relative_to(out)
assert not sp.check_output(['git','status','--porcelain'],cwd=src)
sp.run(['sha256sum','-c','control.sha256'],cwd=root,check=True)
target.unlink(missing_ok=True)
if out.exists(): shutil.rmtree(out)
out.mkdir()
shadow = out/'src'
shutil.copytree(src,shadow,ignore=shutil.ignore_patterns('.git'))
changed = set()
for p in sorted(overlay.rglob('*')):
    assert not p.is_symlink(), p
    if not p.is_file(): continue
    rel = p.relative_to(overlay)
    assert rel.parts[0] in ('src','include') and p.suffix in ('.h','.hpp','.cuh','.cpp','.cu','.cc','.c','.inl'), p
    changed.add(str(src/rel))
    (shadow/rel).parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(p,shadow/rel)
assert changed
# Use the actual include graph for replacements of existing headers. New headers
# are resolved through the complete shadow tree by changed TUs.
affected = set()
for line in sp.check_output(['ninja','-t','deps'],cwd=build,text=True).splitlines():
    if ': #deps ' in line: obj = line.split(':',1)[0]
    elif line.strip() in changed: affected.add(obj)
commands = [shlex.split(s) for s in (root/'stock.commands').read_text().splitlines()]
log = (out/'replay.commands').open('w')
def run(cmd):
    print(shlex.join(cmd),file=log,flush=True)
    sp.run(cmd,cwd=build,check=True)
replace = {}
compiled = set()
for cmd in commands:
    if cmd[0] not in ('/usr/bin/c++','/usr/bin/cc','/opt/cuda/bin/nvcc'): continue
    obj = cmd[cmd.index('-o')+1]
    if obj not in affected and changed.isdisjoint(cmd): continue
    if cmd[0].endswith('nvcc'): assert any(x.startswith('--generate-code=arch=compute_120') for x in cmd)
    compiled.update(changed.intersection(cmd))
    dest = out/obj
    dest.parent.mkdir(parents=True,exist_ok=True)
    replace[obj] = str(dest)
    print('recompile',obj,flush=True)
    cmd = [x.replace(str(src)+'/',str(shadow)+'/').replace(obj,str(dest)) for x in cmd]
    cmd.insert(1,'-I'+str(root.parent/'T490'))
    run(cmd)
assert replace and all(f in compiled for f in changed if Path(f).suffix in ('.cpp','.cu','.cc','.c'))
for cmd in commands:
    if '/usr/bin/ar' not in cmd: continue
    i = cmd.index('/usr/bin/ar')
    ar = cmd[i:cmd.index('&&',i)]
    if replace.keys().isdisjoint(ar): continue
    assert ar[1]=='qc'
    dest = out/ar[2]
    dest.parent.mkdir(parents=True,exist_ok=True)
    replace[ar[2]] = str(dest)
    run([replace.get(x,x) for x in ar]); run(['/usr/bin/ranlib',str(dest)])
link = commands[-1][2:-2]
assert link[0]=='/usr/bin/c++' and link[link.index('-o')+1]==str(root/'bin/basalt')
replace[str(root/'bin/basalt')] = str(out/'basalt-nano')
link = [replace.get(x,x) for x in link if not x.startswith('-Wl,--dependency-file=')]
i = link.index('-o')
link[i:i] = extras
if crypto:
    assert Path('/usr/lib/libcrypto.so').is_file()
    link.extend(['-Wl,-Bdynamic','-lcrypto'])
run(link)
dynamic = sp.check_output(['readelf','-d',str(out/'basalt-nano')],text=True)
(out/'dynamic').write_text(dynamic)
if crypto: assert 'Shared library: [libcrypto.so.' in dynamic
(out/'basalt-nano').replace(target)
sp.run(['sha256sum',str(target)],check=True)
