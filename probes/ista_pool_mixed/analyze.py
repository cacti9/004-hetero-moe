"""T293: check sealed ABBA records; weight T287 strata before taking quantiles."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
DIR=ROOT/'.scratch/T293'


def need(ok):
    if not ok:raise ValueError('invalid workload or receipt')


def check(name,digest):
    src=(DIR/name).read_bytes();need(hashlib.sha256(src).hexdigest()==digest)
    for line in src.decode().splitlines():
        pin,path=line.split('  ');need(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==pin)


def main():
    check('build.sha256','e5517a88e62f2aded2bd8092fea52aa0a17a4f7c7552952d3c949460508bb578')
    check('raw.sha256','992fb328d981617a202f78acbf5f3c890411a543443532a962c7f4a85fc95b9c')
    meta=(DIR/'data/metadata.txt').read_text().splitlines()
    need(meta[-1]=='status=PASS' and 'mode=full' in meta and 'workers=15 caller=1' in meta and sum(x.startswith('task=') for x in meta)==16)
    hist=json.loads((ROOT/'.scratch/T287/aggregate.json').read_bytes());weights={key:r['full']['n'] for key,r in hist.items()}
    shapes=[];off=0
    for line in (ROOT/'.scratch/T287/shapes.txt').read_text().splitlines():
        i,t,s,w,n,*ws=map(int,line.split());need(i==len(shapes) and n==len(ws) and w+sum(ws)<=48 and n>0)
        shapes.append((t,s,w,n,':'.join(str(j%96) for j in range(off,off+n)),':'.join(map(str,ws)),sum(ws),f'T{t:03d}-{s}'));off+=n
    need(Counter(r[-1] for r in shapes)==Counter({k:128 for k in weights}))
    rows=[[] for _ in shapes];hashes={};delays=[]
    with (DIR/'data/raw.csv').open() as f:
        for j,line in enumerate(csv.DictReader(f)):
            seq,p,a,phase,i,t,s,w,n,ids,widths,start,delay,end,total,h=line.values()
            seq,p,i,t,s,w,n,start,delay,end,total=map(int,(seq,p,i,t,s,w,n,start,delay,end,total))
            pas,pos=divmod(j,528);warm=pos<16
            need((seq,p,a,phase,i)==(j,pas,'ABBA'[pas],'warm' if warm else 'measure',pos if warm else pos-16))
            need((t,s,w,n,ids,widths)==shapes[i][:6] and len(h.split(':'))==shapes[i][6] and hashes.setdefault(i,h)==h)
            need(min(start,delay,end)>=0 and total==start+delay+end and total>0 and (a=='A' or delay>=400000))
            if not warm:
                rows[i].append((total/1000,start/1000,delay/1000,end/1000))
                if a=='B':delays.append(delay/1000)
    need(j+1==2112 and all(len(r)==4 for r in rows))
    print('B actual delay µs range',min(delays),max(delays),'over 410',sum(x>410 for x in delays),'of',len(delays))
    for label in [*weights,'T099','T073']:
        data=[]
        for shape,run in zip(shapes,rows,strict=True):
            group=shape[-1]
            if not group.startswith(label):continue
            a,b,c,d=[row[0] for row in run];A=(a+d)/2;B=(b+c)/2
            data.append((weights[group],dict(A=A,B=B,delta=B-A,a0=a,b1=b,b2=c,a3=d,drift_A=d-a,drift_B=c-b,
                      finish_B=(run[1][3]+run[2][3])/2,initial_A=A-(run[0][1]+run[3][1])/2)))
        mass=sum(w for w,_ in data)
        def frac(test):return round(100*sum(w for w,r in data if test(r))/mass,2)
        def dist(key):
            vs=sorted((r[key],w) for w,r in data);out=[];acc=0
            for v,w in vs:
                acc+=100*w
                while len(out)<3 and acc>=mass*[5,50,95][len(out)]:out.append(round(v,2))
            return out+[round(sum(v*w for v,w in vs)/mass,2)]
        print(label,'n',len(data),'A>=400%',frac(lambda r:r['A']>=400),'delta<100%',frac(lambda r:r['delta']<100),
              'after start A>=400%',frac(lambda r:r['initial_A']>=400),'negative%',frac(lambda r:r['delta']<0))
        for k in data[0][1]:print(k,dist(k))


if __name__=='__main__':main()
