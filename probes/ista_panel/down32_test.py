"""T265 offline only: exercise checked ledger, schedules, pinned historical controls."""
from pathlib import Path
import sys
import json
import re
import copy
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import ista_panel_guard as guard
import down32_guard as d
from probes.ista_panel import slots


def reject(fn):
    try:fn()
    except (RuntimeError,ValueError):return
    raise AssertionError('negative accepted')


def main():
    cases=guard.setup()
    for rep in (1,2):
        slots.cohort(rep,cases)
        runs={}
        for k,(i,arm) in enumerate(guard.PINNED[rep]):
            n=len(cases[i-1]['ids']); path=ROOT/f'.scratch/T242/r{rep}/panel/A{i}'
            receipt=json.loads((path/'receipt.json').read_bytes()); err=(path/'stderr').read_bytes()
            percent=float(re.search(rb'(\d+\.\d)% CPU \(file',err)[1]); total=round(n*240*percent/100)
            jobs=int(total*.4); treated=jobs*5120 if arm=='B' else 0
            line=f'LAB266 mode={d.MODES[arm]} joined=1 other={total-jobs} wide=0 expected={jobs} prepared={jobs} jobs={jobs} tasks={jobs*9} rows={jobs*5120} treated={treated}\n'.encode()
            original,ledger=d.parse(err+line,arm,n)
            assert original==err and ledger['jobs']==jobs
            for bad in (err,err+line*2,err+line[:-1],err+line+b'x',err+line.replace(b'wide=0',b'wide=1'),
                        err+line.replace(b'jobs=',b'jobs=9'),err+line.replace(b'treated=',b'treated=9'),err+line.replace(b'other=',b'other=9')):
                reject(lambda:d.parse(bad,arm,n))
            reject(lambda:d.parse(err+line,'A' if arm=='B' else 'B',n))
            receipt.update(down32=ledger,pid=10+k,start_ns=2*k+1,end_ns=2*k+2)
            runs[i,arm]=receipt
        out=guard.summarize(cases,runs,rep=rep,k32=True)
        assert out['identical_logits']==[True]*8 and out['metrics']['mean_answer_nll']['mean_delta']==0
        for key,value in [('logits','bad'),('tier',{'primary':33,'slots':53})]:
            bad=copy.deepcopy(runs);bad[1,'A'][key]=value
            reject(lambda:guard.summarize(cases,bad,rep=rep,k32=True))
        print('Passed T265 mock cohort',rep)

if __name__=='__main__':main()
