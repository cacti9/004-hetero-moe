"""T294 sealed ABCCBA workload checks and paired effects; durations in µs."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
DIR=ROOT/'.scratch/T294'


def need(ok):
    if not ok:raise ValueError('invalid receipt')


def check(name,digest):
    src=(DIR/name).read_bytes();need(hashlib.sha256(src).hexdigest()==digest)
    for line in src.decode().splitlines():
        pin,path=line.split('  ');need(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==pin)


def main():
    check('build.sha256','502f33af14b1d86a347dfe22979c14da2408ad523147b8346eb310879ad638e5')
    check('raw.sha256','eb32b20c288fef9e2d2ca5f6b86c30063420727e08f4c03375fffdcb150c7b0e')
    meta=(DIR/'data/metadata.txt').read_text().splitlines()
    need(meta[-1]=='status=PASS' and 'mode=full' in meta and 'workers=15 caller=1' in meta and sum(x.startswith('task=') for x in meta)==16)
    hist=json.loads((ROOT/'.scratch/T287/aggregate.json').read_bytes());weights={key:r['full']['n'] for key,r in hist.items()}
    shapes=[];off=0
    for line in (ROOT/'.scratch/T287/shapes.txt').read_text().splitlines():
        i,t,s,w,n,*ws=map(int,line.split());need(i==len(shapes) and n==len(ws) and w+sum(ws)<=48 and n>0)
        shapes.append((t,s,w,n,':'.join(str(j%96) for j in range(off,off+n)),':'.join(map(str,ws)),sum(ws),f'T{t:03d}-{s}'));off+=n
    need(Counter(r[-1] for r in shapes)==Counter({k:128 for k in weights}))
    rows=[[] for _ in shapes];hashes={};transfers=[]
    with (DIR/'data/raw.csv').open() as f:
        for j,line in enumerate(csv.DictReader(f)):
            seq,p,a,phase,i,t,s,w,n,ids,widths,post,cpu,retire,total,seen,wake,work,h=line.values()
            seq,p,i,t,s,w,n,post,cpu,retire,total,seen,wake,work=map(int,(seq,p,i,t,s,w,n,post,cpu,retire,total,seen,wake,work))
            pas,pos=divmod(j,528);warm=pos<16
            need((seq,p,a,phase,i)==(j,pas,'ABCCBA'[pas],'warm' if warm else 'measure',pos if warm else pos-16))
            need((t,s,w,n,ids,widths)==shapes[i][:6] and len(h.split(':'))==shapes[i][6] and hashes.setdefault(i,h)==h)
            need(min(post,cpu,retire,wake,work)>=0 and total==post+cpu+retire and total>0 and seen in (0,1))
            if a=='C':
                need(work>=400000 and wake+work<=(post+cpu if seen else total))
            else:need(seen==wake==work==0)
            if not warm:
                rows[i].append((total/1000,seen))
                if a=='C':transfers.append([v/1000 for v in (post,wake,work,retire)]+[seen,w])
    need(j+1==3168 and all(len(r)==6 for r in rows))
    def quant(items):
        mass=sum(w for _,w in items);out=[];acc=0
        for v,w in sorted(items):
            acc+=100*w
            while len(out)<4 and acc>=mass*[5,50,95,99][len(out)]:out.append(round(v,3))
        return out+[round(sum(v*w for v,w in items)/mass,3)]
    for k,key in enumerate(['post','wake','work','retire']):print(key,quant([(r[k],1) for r in transfers]))
    print('C observations',len(transfers),'visible',sum(r[4] for r in transfers),'widths',Counter(r[5] for r in transfers))
    for label in [*weights,'T099','T073']:
        data=[]
        for shape,run in zip(shapes,rows,strict=True):
            group=shape[-1]
            if not group.startswith(label):continue
            a,b,c,d,e,f=[row[0] for row in run];A=(a+f)/2;B=(b+e)/2;C=(c+d)/2
            data.append((weights[group],dict(A=A,B=B,C=C,BA=B-A,CA=C-A,CB=C-B,rel=100*(C/A-1),visible=50*(run[2][1]+run[3][1]),
                    drift_A=f-a,drift_B=e-b,drift_C=d-c)))
        mass=sum(w for w,_ in data)
        def mean(key):return sum(w*r[key] for w,r in data)/mass
        vis=mean('visible');ratio=mean('C')/mean('A');poll=mean('B')/mean('A')
        print(label,'n',len(data),'visible%',round(vis,3),'C/A',round(ratio,5),'B/A',round(poll,5),'pass',ratio<=1.05 and vis>=80)
        for k in data[0][1]:print(k,quant([(r[k],w) for w,r in data]))


if __name__=='__main__':main()
