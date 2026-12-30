"""T228. Matched stock CLI starts on the byte-frozen T227 panel."""
import json
import os
from pathlib import Path
import resource
import statistics
import shutil
import sys

LAB=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(LAB/'scripts'),str(LAB)]
import fp4_serial_pair as hybrid
from fp4_serial_pair import cli, p, g, digest, require
from probes.ista_panel import panel

ROOT=LAB/'.scratch/T228'
PIN='3a8014079dd5ace1e04a2bafdb16a54448be81f8f40389fbbd10a149a76a1643'
PLAN=LAB/'.scratch/T227/panel.json'
LENGTHS=(98,70,86,85,81,89,87,89)
CAP=max(LENGTHS)*cli.frame.STRIDE
ORDER=((4,'A'),(4,'B'),(1,'B'),(1,'A'),(7,'B'),(7,'A'),(2,'A'),(2,'B'),
       (6,'B'),(6,'A'),(3,'A'),(3,'B'),(8,'A'),(8,'B'),(5,'B'),(5,'A'))


CONTRAST=((4,'A'),(4,'B'),(6,'B'),(6,'A'),(2,'B'),(2,'A'),(5,'A'),(5,'B'),
          (7,'B'),(7,'A'),(3,'A'),(3,'B'),(1,'B'),(1,'A'),(8,'A'),(8,'B'))


SLOTS={'A':57,'B':53}
FIRST=tuple((i,arm) for i,arms in ((5,'BA'),(3,'AB'),(7,'AB'),(4,'BA'),(1,'AB'),(2,'BA'),(6,'AB'),(8,'BA')) for arm in arms)
PINNED={1:FIRST,2:tuple(reversed(FIRST))}


def setup():
    require(digest(Path(cli.__file__))=='7a571b26a88e07a15962c08b5e4e3503386313268e6caeef5ab182f356b14d31','CLI pin')
    require(digest(Path(panel.__file__))=='43202beac89d2fc702f5c63f5c1a582e17a46814990bfe4d720eba8700516975','panel scorer pin')
    cli.setup()
    cases=panel.load(PLAN.read_bytes(),PIN)
    require(cases==panel.build() and tuple(len(c['ids']) for c in cases)==LENGTHS and panel.SCHEDULE==ORDER,'frozen plan')
    return cases


def summarize(cases,runs,candidate=None,rep=0,k32=False):
    require(not (rep and candidate) and (not k32 or rep in PINNED),'incompatible arms')
    order=PINNED[rep] if rep else CONTRAST if candidate else ORDER
    require(tuple(runs)==order,'paired order')
    if candidate: require(candidate==hybrid.accepted()[0],'hybrid path')
    rows=list(runs.values())
    require(len({(r['pid'],r['birth']) for r in rows})==16 and all(a['end_ns']<b['start_ns'] for a,b in zip(rows,rows[1:])),'instances')
    for (i,arm),r in runs.items():
        if rep: require((r['tier']['primary'],r['tier']['slots'])==(33,57 if k32 else SLOTS[arm]),'slot receipt')
        require(r['exit']==0 and r['lookups']==240*LENGTHS[i-1] and r['pack']==str(candidate if candidate and arm=='B' else g.config.PACK) and
                r['score']['case']==i and r['start_ns']<r['end_ns'],'stock receipt')
    a,b=([runs[i,arm]['score'] for i in range(1,9)] for arm in 'AB')
    report=panel.paired(cases,a,b,PIN)
    report['identical_logits']=[runs[i,'A']['logits']==runs[i,'B']['logits'] for i in range(1,9)]
    report['launches']=[dict(case=i,arm=arm,tier=r['tier'],lookups=r['lookups'],logits=r['logits']) for (i,arm),r in runs.items()]
    report['models']=[p.pilot.ISTA,hybrid.PACK_SHA if candidate else p.pilot.ISTA]
    if rep: report['replicate']=rep
    if k32:
        import down32_guard as down
        from probes.ista_panel import slots
        history=slots.cohort(rep,cases)
        for row,((i,arm),r) in zip(report['launches'],runs.items(),strict=True):
            require(r['down32']['mode']==down.MODES[arm] and r['down32']['engine']==down.SHA,'T266 mode')
            row['down32']=r['down32']
            if arm=='A': require(r['logits']==history[i-1,'A']['hash'],'control drift from T242')
    if candidate or rep:
        for metric in report['metrics'].values():
            metric.pop('stock_order_means')
            metric['first_arm_means']={arm:statistics.fmean(metric['deltas'][i-1] for i,first in order[::2] if first==arm) for arm in 'AB'}
    return report


def main():
    mixed=sys.argv[1:]==['--panel-l0']
    k32=sys.argv[1:] in (['--down32-r1'],['--down32-r2'])
    label='down32' if k32 else 'slots'
    rep=next((j for j in PINNED if sys.argv[1:]==[f'--{label}-r{j}']),0)
    task='272' if k32 else '242'
    if k32:
        import down32_guard as down
        down.identity()
    require(rep or mixed or sys.argv[1:]==['--panel-stock'],'explicit panel')
    root=LAB/f'.scratch/T{task}/r{rep}' if rep else LAB/'.scratch/T231' if mixed else ROOT
    folder=Path.cwd()
    require(folder==root/'panel' and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid() and not any(folder.iterdir()),'fresh directory')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    require(cg.name==(f'basalt-{label}-r{rep}.service' if rep else 'basalt-panel-l0.service' if mixed else 'basalt-panel-stock.service') and
            cg.parent.name==(f'labserial{task}r{rep}.slice' if rep else 'labserial231.slice' if mixed else 'labserial228.slice') and
            int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'cgroup')
    require(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'environment')
    owner=int(os.environ['SERIAL_OWNER']); birth=os.environ['SERIAL_BIRTH']
    candidate=hybrid.accepted()[0] if mixed else None
    continuity=hybrid.verify(*hybrid.accepted()) if mixed else g.pack_id
    def check():
        import fcntl
        require(not (root/'broken').exists() and Path('/proc',str(owner),'stat').read_text().rsplit(')',1)[1].split()[19]==birth,'lease owner gone')
        require(shutil.disk_usage(folder).free>=32*2**30,'space')
        continuity()
        paths=[g.config.PACK,LAB/'.scratch/T042/download.lock',LAB/'.scratch/T050/download.lock']
        if candidate: paths.append(candidate)
        if k32: paths.extend(down.FILES)
        for path in paths:
            with path.open('rb') as f:
                try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: continue
                raise RuntimeError('outer lock missing')
    require(resource.getrlimit(resource.RLIMIT_FSIZE)==(CAP,CAP),'service cap')
    check(); libs=p.integrity(); cases=setup()
    stock=g.bootstrap(g.config.plan('a1')); runs={}
    try:
        for i,arm in (PINNED[rep] if rep else CONTRAST if mixed else ORDER):
            case=cases[i-1]; out=folder/(arm+str(i))
            # Parent is single-job; set exact soft cap before fork/exec and restore only after reap.
            resource.setrlimit(resource.RLIMIT_FSIZE,(LENGTHS[i-1]*cli.frame.STRIDE,CAP))
            try:
                pack=candidate if mixed and arm=='B' else g.config.PACK
                r=cli.run(out,case,stock,cg,pack,check,panel_score=panel.score,
                          slot_pin=57 if k32 else SLOTS[arm] if rep else None,down_arm=arm if k32 else None)
                if k32: down.verify_child(out,r,arm,LENGTHS[i-1],p.env_for(out))
            finally:
                resource.setrlimit(resource.RLIMIT_FSIZE,(CAP,CAP))
            r['tier']['promoted']=int(g.match(r'TIER final: \d+ lookups: .*; promoted (\d+), dropped 0,',(out/'stderr').read_text()))
            runs[i,arm]=r
    finally:
        stock.health('post');stock.journal();g.recent(stock);check()
        require(p.integrity()==libs and digest(PLAN)==PIN,'integrity')
        g.sample(cg,'final')
    report=summarize(cases,runs,candidate,rep,k32)
    (folder/'candidate.json').write_text(json.dumps(report,allow_nan=False,indent=2))


if __name__=='__main__': main()
