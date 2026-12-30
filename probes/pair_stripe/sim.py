"""T232: finite event model. No device, model, project or vendor imports."""
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import shake_128
from random import Random


def require(ok, why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Owner:
    index: int
    mat: str
    n: int
    src: str
    k: int
    nt: int
    addr: int = 65536
    ready: int = 4096
    done: int = 4112
    initial: int = 0
    cap: int = 0

    @property
    def xy(self):  # synthetic injective permutation, not device coordinates
        return ((3*self.index+1) % 11, 9-self.index//11)


def plan(width):
    require(width in (11, 22), 'width')
    for stage, matrices in [('x', ['AG','AU','BG','BU']), ('h',['AD','BD'])]:
        k, nt = (160,72) if stage=='x' else (72,160)
        jobs = [(m,n) for m in matrices for n in range(nt)]
        for wave,start in enumerate(range(0,len(jobs),110)):
            groups = {}
            for i,(m,n) in enumerate(jobs[start:start+110]):
                a = 'X' if stage=='x' else m[0]+'H'
                groups.setdefault((i//width,a),[]).append(Owner(i,m,n,a,k,nt,cap=k))
            yield stage,wave,list(groups.values())


def verify(width, stage, wave, groups):
    # Independent absolute owner index oracle, including matrix boundaries.
    x = stage=='x'
    length = min(110,(288 if x else 320)-wave*110)
    flat = [o for group in groups for o in group]
    require(sorted(o.index for o in flat)==list(range(length)), 'coverage')
    require(len(set(o.xy for o in flat))==length, 'mapping')
    seen = set()
    for group in groups:
        require(0<len(group)<=width, 'size')
        first=group[0]
        key=(first.index//width,first.src)
        require(key not in seen, 'fragment')
        seen.add(key)
        require(group==sorted(group,key=lambda o:o.index), 'rank')
        for o in group:
            slot=wave*110+o.index
            require((o.index//width,o.src)==key, 'foreign member')
            expert='A' if slot<(144 if x else 160) else 'B'
            letter=('G' if slot%144<72 else 'U') if x else 'D'
            nt=72 if x else 160
            require((o.mat,o.n,o.src,o.k,o.nt)==(expert+letter,slot%nt,'X' if x else expert+'H',232-nt,nt), 'owner')
            require(o.cap==o.k and o.k%8==0, 'capacity')
            require(o.initial==0, 'stale')
            require((o.addr,o.ready,o.done)==(first.addr,first.ready,first.done),'offset')
            require(o.addr%64==0 and o.ready%16==o.done%16==0,'alignment')
            ranges=sorted([(o.ready,16),(o.done,16),(o.addr,512*o.k+8*1088+512)])
            top=0
            for addr,size in ranges:
                require(addr>=top and addr+size<=1<<20, 'alias or bounds')
                top=addr+size


def page(name, index, size):
    return shake_128(f'{name}:{index}'.encode()).digest(size)


class Core:
    def __init__(self, o, rank, g):
        self.o=o
        self.rank=rank
        self.lo=rank*o.k//g
        self.hi=(rank+1)*o.k//g
        self.a=[None]*o.cap
        self.b=[None]*8
        self.received=[set(),set()]
        self.pending=0
        self.reserved=self.staged=self.pulled=self.published=False
        self.popped=self.b_count=self.out=0

    def store(self, k, data):
        require(self.reserved and not self.published, 'write outside reservation')
        require(self.a[k] is None,'double fill')
        self.a[k]=data


def simulate(group, mode, rng, counts, fault=''):
    """One independent group. Runnable actions fire once or block on a predicate."""
    g=len(group)
    cores=[Core(o,j,g) for j,o in enumerate(group)]
    xy={c.o.xy:c for c in cores}
    events=[]
    k=group[0].k
    # A stock direct reader sees all K contiguous pages independently of partition.
    direct=[page(group[0].src,i,512) for i in range(k)]

    def issue(c, action):
        c.pending+=1
        def complete():
            action()
            c.pending-=1
            require(c.pending>=0,'spurious completion')
        events.append((c.rank,complete))

    def signal(c,p,phase):
        require(c.staged if phase==0 else c.pulled,'early signal')
        counts['inc']+=1
        c.pending+=1
        def ack():
            c.pending-=1
            counts['ack']+=1
        def deliver():
            target=xy[p.o.xy]
            require(not target.published,'late signal')
            if phase==1 and not target.pulled:
                counts['early_done']+=1
            seen=target.received[phase]
            require(c is not target and c.rank not in seen,'duplicate signal')
            seen.add(c.rank)
            events.append((c.rank,ack))
        events.append((c.rank,deliver))

    def reader(c):
        o=c.o
        peers=[cores[(c.rank+i)%g] for i in range(1,g)]
        c.reserved=True
        counts['a_reserve']+=1
        for start in range(c.lo,c.hi,8):
            for i in range(start,min(c.hi,start+8)):
                counts['dram']+=1
                issue(c,lambda i=i:c.store(i,page(o.src,i,512)))
            if fault=='ready' and not c.rank:
                signal(c,peers[0],0)
            yield lambda:c.pending==0
        c.staged=True
        for phase in (0,1):
            for p in peers:
                if fault=='drop' and phase==0 and c.rank==0 and p.rank==1:
                    continue
                signal(c,p,phase)
                if fault=='duplicate' and c.rank==0 and p.rank==1:
                    signal(c,p,phase)
                yield lambda:True
            yield lambda:c.pending==0
            if not (fault=='publish' and phase==1):
                yield lambda:len(c.received[phase])==g-1
            if phase==1:
                break
            for p in peers:
                for start in range(p.lo,p.hi,32):
                    m=min(32,p.hi-start)
                    counts['pulls']+=1
                    counts['peer']+=m
                    def read(p=p,start=start,m=m):
                        remote=xy[p.o.xy]
                        require(remote.staged and not remote.published,'source lifetime')
                        addr=o.addr+512*start
                        src=(addr-remote.o.addr)//512
                        require(0<m<=32 and remote.lo<=src and src+m<=remote.hi,'burst')
                        for i in range(m):
                            data=remote.a[src+i]
                            require(data is not None,'uninitialized')
                            c.store(start+i,data if fault!='corrupt' else data[::-1])
                    issue(c,read)
                    if fault=='done' and not c.rank:
                        signal(c,p,1)
                    yield lambda:c.pending==0
            c.pulled=True
        require(len(c.received[1])==g-1,'missing done fence')
        require(c.pulled and all(p.pulled for p in peers) and not c.pending,'premature push')
        require(c.a==direct,'activation oracle')
        c.published=True
        counts['a_push']+=1
        for start in range(0,k,8):
            yield lambda:c.b_count==0
            require(all(v is None for v in c.b),'B overwrite')
            for i in range(8):
                which=(start+i)*o.nt+o.n+(fault=='weight')
                counts['weights']+=1
                issue(c,lambda i=i,w=which:c.b.__setitem__(i,page(o.mat,w,1088)))
            yield lambda:c.pending==0
            c.b_count=8
            counts['b_push']+=1

    def compute(c):
        # Direct K-major oracle for each pair of full input byte strings.
        o=c.o
        yield lambda:c.published
        for pos in range(0,k,8):
            yield lambda:c.b_count==8
            require(c.popped==pos and pos+8<=k,'A pop')
            for i in range(8):
                require(c.a[c.popped+i]==direct[pos+i],'consumed A')
                expected=o.n+(pos+i)*(160 if o.mat.endswith('D') else 72)
                require(c.b[i]==page(o.mat,expected,1088),'weight oracle')
                c.a[c.popped+i]=c.b[i]=None
            c.popped+=8
            c.b_count=0
            counts['pair_pop']+=1
        require(not c.out,'output capacity')
        c.out=1

    def writer(c):
        yield lambda:c.out==1
        counts['writes']+=1
        issue(c,lambda:None)
        yield lambda:c.pending==0
        c.out=0

    tasks=[(c.rank,fn(c),lambda:True) for c in cores for fn in (reader,compute,writer)]
    # Runnable core steps and arbitrary in-flight completions share a scheduler.
    # Under skew hold rank 0 back, including its delivery/acks, while possible.
    steps=0
    while tasks or events:
        choices=[(j,t[0]) for j,t in enumerate(tasks) if t[2]()]
        choices.extend((~j,e[0]) for j,e in enumerate(events))
        require(choices,'deadlock')
        if mode=='skew':
            choices=[v for v in choices if v[1]!=0] or choices
        pick=rng.choice(choices)[0]
        if pick<0:
            events.pop(~pick)[1]()
        else:
            rank,gen,_=tasks[pick]
            pred=next(gen,None)
            if pred is None:
                tasks.pop(pick)
            else:
                tasks[pick]=(rank,gen,pred)
        steps+=1
        require(steps<g*(8*k+12*g+100),'finite bound')
    for c in cores:
        require(c.popped==k and c.pending==c.out==c.b_count==0,'not drained')
        require(not any(c.a) and not any(c.b),'residue')
        require(all(len(s)==g-1 for s in c.received),'missing signals')
    counts['steps']+=steps


def negatives():
    cases=Counter()
    def reject(name, fn, expected):
        try:
            fn()
        except ValueError as error:
            require(str(error)==expected, f'{name}: {error}')
            cases[name]+=1
        else:
            raise ValueError('accepted '+name)
    for width in (11,22):
        stage,wave,groups=list(plan(width))[4]
        for name,fields,why in [('capacity',dict(cap=8),'capacity'),('stale',dict(initial=1),'stale'),
                                ('offset',dict(addr=65536+64),'offset'),('wrong H',dict(src='BH'),'foreign member'),
                                ('matrix n',dict(n=0),'owner')]:
            bad=[g.copy() for g in groups]
            bad[0][1]=replace(bad[0][1],**fields)
            reject(name,lambda:verify(width,stage,wave,bad),why)
        reject('missing',lambda:verify(width,stage,wave,groups[1:]),'coverage')
        reject('duplicate owner',lambda:verify(width,stage,wave,groups+groups[:1]),'coverage')
        for name,fields,why in [('alias',dict(done=4096),'alias or bounds'),('misaligned',dict(addr=65552),'alignment')]:
            bad=[[replace(o,**fields) for o in group] for group in groups]
            reject(name,lambda:verify(width,stage,wave,bad),why)
        mixed=[g.copy() for g in groups]
        a=next(j for j,g in enumerate(mixed) if g[-1].index==49)
        mixed[a][-1],mixed[a+1][0]=mixed[a+1][0],mixed[a][-1]
        reject('cross boundary',lambda:verify(width,stage,wave,mixed),'foreign member')
        for fault,why in [('ready','early signal'),('done','early signal'),('drop','deadlock'),
                          ('duplicate','duplicate signal'),('publish','missing done fence'),
                          ('corrupt','activation oracle'),('weight','weight oracle')]:
            reject(fault,lambda:simulate(groups[0],'skew',Random(123),Counter(),fault),why)
    print('negative rejections',sum(cases.values()),dict(cases))


def main():
    for width,expected in [(11,(6552,62568,5996,11984)),(22,(3392,65728,12420,24832))]:
        for mode,seed in [('random',232),('skew',31415),('random',12345)]:
            rng=Random(seed)
            counts=Counter()
            hist={'x':Counter(),'h':Counter()}
            for stage,wave,groups in plan(width):
                verify(width,stage,wave,groups)
                for group in groups:
                    hist[stage][len(group)]+=1
                    simulate(group,mode,rng,counts)
            require(hist==({'x':{11:26,2:1},'h':{11:28,6:1,5:1,1:1}} if width==11 else
                           {'x':{22:13,2:1},'h':{22:13,6:1,16:1,12:1}}),'group oracle')
            require(tuple(counts[t] for t in ('dram','peer','pulls','inc'))==expected,'transactions')
            require(counts['weights']==counts['dram']+counts['peer']==69120,'page conservation')
            require(counts['ack']==counts['inc'] and counts['early_done']>0,'ack/skew')
            require(counts['a_reserve']==counts['a_push']==counts['writes']==608,'CB0/16')
            require(counts['pair_pop']==counts['b_push']==8640,'CB1')
            print(width,mode,seed,dict(counts),'DRAM B',111124480-counts['peer']*512,flush=True)
    negatives()
    print('PASS')


if __name__=='__main__':
    main()
