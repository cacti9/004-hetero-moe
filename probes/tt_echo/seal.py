import sys
from pathlib import Path
lab = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(lab / 'scripts'))
import generate_expert_smoke_seal as base
import tt_echo_launch as parser

out = lab / '.scratch/tt-echo'
run = base.OUT / 'authorized-smoke/r1'
text = (run/'device.log').read_text()
# Replace only the application events, retaining actual namespace/UMD diagnostics.
case = (text[:text.index('live grid verified:')] + parser.GRID + '\n' + (out/'mock.log').read_text() +
        text[text.index(parser.DRAIN):text.index('gate packed rows=')] + text.split('expert: packed comparisons passed rows=1\n')[1])
assert parser.check_log(case,run)['percentiles']==[50,95,99]
assert parser.quantiles(range(200,0,-1)) == [100,190,198]
for old,new in [('verified=210','verified=209'), ('bytes=10240','bytes=10241'), ('write_ns=', 'write_ns=0,'),
                ('mesh close returned 1','mesh close returned 0'),('physical=1','physical=0'),('rows=6 ','rows=4 ')]:
    try: parser.check_log(case.replace(old,new,1),run)
    except (RuntimeError, ValueError): continue
    raise RuntimeError('negative test failed: '+old)
print('Mock and negative checks passed')
prior = base.OUT / 'launch.sha256'
assert base.digest(prior) == '4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b'
paths = {prior}
for line in prior.read_text().splitlines():
    sha, name = line.split('  ',1)
    p = Path(name)
    if base.digest(p)!=sha: raise RuntimeError('prior dependency changed: '+name)
    paths.add(p)
binary=out/'tt_echo_physical'
assert base.digest(binary)=='84bdf742f782e94437a89dd67774a8a7f233c5c3b6e6553895c3c4050931a3a6'
paths.update([binary,*base.dynamic_closure({binary}), *base.tree(lab/'probes/tt_echo',{'__pycache__'})])
paths.update(lab/'scripts'/name for name in ('tt_echo_launch.py','run_tt_echo.sh','check_tt_echo_mount.sh'))
seal=out/'launch.sha256'
with seal.open('x') as stream:
    for p in sorted(paths): stream.write(f'{base.digest(p)}  {p}\n')
print(len(paths),base.digest(seal))
