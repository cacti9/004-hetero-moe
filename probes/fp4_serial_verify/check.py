"""Receipt-only T214 cross-check. Never open any pack or emit any token IDs."""
import hashlib, json, os, re, stat
from decimal import Decimal as D, getcontext
from itertools import combinations
from pathlib import Path

getcontext().prec = 44
root = Path(__file__).resolve().parents[2]
base = root/'.scratch/T214'
folder = base/'abba'
order = ('a1','b1','b2','a2')
pins = ('f009828e54ebb4ea8c4bf4105ee083f44213866559efe97bf5a29d022e06608a',
        '8b0d5191730b00eacba56e8196753464803321ff6775cc24f69b1c8d1b3bcda5',
        '5c819a27f4442f43c5c65f0b3eb57a2911f099dd2f1f534c0bc1f3c56d7c8ae0',
        '3daab3030a957ea0aa402477f6fe68b965cacc9222279a9471564cd0edf408c2')
plan_pin='b34c6b793097ba61c9568c193b2d3ee090fd247aa27158870567ba4bdf2e68f3'

def check(ok,label):
    if not ok: raise ValueError(label)

def sha(data): return hashlib.sha256(data).hexdigest()

def read(path,pin):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        st=os.fstat(f.fileno())
        check(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_size<=2**20,'file')
        data=f.read(2**20+1)
    check(sha(data)==pin,'digest')
    return data

def obj(path,pin): return json.loads(read(path,pin),parse_float=D)

def close(x,y): check(abs(x-y)<D('1e-14'),'arithmetic')

def summary(v,s):
    a,b,c,d=v
    pairs=(b-a,c-d)
    delta=sum(pairs)/2
    for key,val in [('delta',delta),('stock_repeat',d-a),('hybrid_repeat',c-b)]: close(val,s[key])
    for key,vs in [('abba',v),('pairs',pairs)]:
        for x,y in zip(vs,s[key],strict=True): close(x,y)
    return delta

def field(pattern,log):
    matches=re.findall(pattern,log)
    check(len(matches)==1,'nonunique tier field')
    return matches[0]

def verify_run(name,r,plan,tier):
    cell=folder/name
    argv=[str(root/'.scratch/T041/bin/basalt'),'--model',r['pack'],
          *('--gpu 0 --max-context 8192 --kv fp8 --ple-io direct --ram-reserve-mib 12288 '
            '--vram-reserve-mib 4096 --spec 0 --suffix-draft 0 --seed 12417 --temperature 0 '
            '--top-p 1 --greedy --max-new 1 --eos-ids 1 --diag-serial-prompt --diag-logits').split(),
          str(cell/'raw'),'--tokens',','.join(map(str,plan['ids']))]
    check(sha('\0'.join(argv).encode())==r['argv_sha'],'argv')
    check(r['exit']==0 and r['lookups']==99600 and re.fullmatch('[a-f0-9]{64}',r['logits']),'run')
    log=read(cell/'stderr',r['stderr']).decode()
    check(log.count('basalt generate: sampling greedy\n')==1,'sampling')
    primary,ram,file=map(int,field(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies 0',log))
    slots=int(field(rf'VRAM expert tier (\d+) of 384 experts per layer \({primary} beside the prompt workspaces\)',log))
    reads=int(field(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',log))
    promoted=int(field(r'TIER final: 99600 lookups: [^\n]*, 0\.0% second card, [^\n]*; promoted (\d+), dropped 0,',log))
    check(primary+ram+file==384 and r['tier']==dict(primary=primary,ram=ram,file=file,slots=slots,reads=reads),'tier')
    check(dict(r['tier'],promoted=promoted)==tier,'promotions')
    stream=read(cell/'stdout',r['stdout'])
    banner,*lines,end=stream.split(b'\n')
    check(re.fullmatch(rb'auto flags: resident \d+\.\d GB, pool-workers \d+',banner) and len(lines)==415 and not end,'framing')
    picks=[]
    for i,line in enumerate(lines):
        prefix=f'R {i} ' if i<414 else 'T '
        m=re.fullmatch(prefix.encode()+rb'(0|[1-9][0-9]{0,5})',line)
        check(m and int(m[1])<129280,'prediction')
        picks.append(int(m[1]))
    return picks

def main():
    p=obj(root/'.scratch/T208/plan.json',plan_pin)
    result=obj(folder/'complete.json','a00fc4f96cd18a110a0335c891b90a93888d1c1e1bd663ef8d59055ff23991d0')
    post=obj(base/'postflight.json','efcf34b4503bac5244bd87205241dcc81f1ac9b060143b036d9f8df084256f64')
    check(post['exit']==0 and not any(post[k] for k in ('failure','signal','errors')),'postflight')
    check(len(read(base/'launch.sha256',post['launch_pin']).splitlines())==21,'seal')
    ev=post['evidence']; c=ev['cumulative']
    check(c['peak']==72310505472 and not c['swap_peak'] and not c['cgroup']['populated'] and not any(c['events'].values()) and ev['pressure']['samples']==114 and ev['asr']=='active' and round(post['elapsed'],2)==D('167.79'),'postflight summary')
    ids=p['ids']; turns=p['turns']
    check(len(ids)==415 and p['vocab']==129280 and len(turns)==18 and result['plan']==plan_pin,'plan')
    answers=[]; eos=[]; weights=[]
    for i,t in enumerate(turns,1):
        a=t['answer_indices']; e=t['eos_index']
        check(t['turn']==i and a and a==list(range(e-len(a),e)) and a[0]>(eos[-1] if eos else 0),'mask')
        answers.extend(a);eos.append(e);weights.append(len(a))
    check(len(answers)==29 and answers==p['answer_indices'] and eos==p['eos_indices']==[i for i,x in enumerate(ids) if x==p['eos']] and eos[-1]==414,'targets')
    rows=[set(i-1 for i in mask) for mask in (answers,eos)]
    rows.extend([set(range(414))-rows[0]-rows[1],{414}])
    runs=[obj(folder/name/'receipt.json',pin) for name,pin in zip(order,pins)]
    check(len({(r['pid'],r['birth']) for r in runs})==4 and all(a['end_ns']<b['start_ns'] for a,b in zip(runs,runs[1:])) and all(r['start_ns']<r['end_ns'] for r in runs),'ABBA schedule')
    check(runs[0]['pack']==runs[3]['pack']!=runs[1]['pack']==runs[2]['pack'],'pack grouping')
    hashes=[r['logits'] for r in runs]
    check(hashes[0]=='148e0f20d04060595140fb84671acea9ec2e096a930612491c4aa22e07ae23ba' and len(set(hashes))==3 and hashes[1]==hashes[2] and result['same_hybrid'] and not result['same_stock'],'logit digests')
    allp=[]; means=[]; primary=[]; equal=[]
    for name,r,tier in zip(order,runs,result['tiers'],strict=True):
        picks=verify_run(name,r,p,tier);allp.append(picks)
        hits=[sum(picks[i]==ids[i+1] for i in mask) for mask in rows[:3]]
        check(hits[:2]==[29,18],'ceiling')
        s=r['score'];check(s['plan_sha256']==plan_pin and s['answer_tokens']==29,'score scope')
        v=[]
        for t,z in zip(turns,s['per_turn'],strict=True):
            check((z['turn'],z['family'],z['answer_tokens'])==(t['turn'],t['family'],len(t['answer_indices'])) and z['mean_answer_nll']>=0,'score fields')
            v.append(z['mean_answer_nll'])
        means.append(v); primary.append(sum(x*w for x,w in zip(v,weights))/29);equal.append(sum(v)/18)
        close(primary[-1],s['mean_answer_nll']);close(equal[-1],s['mean_turn_nll'])
        print(name,format(primary[-1],'.12f'),format(equal[-1],'.12f'),'hits answer/eos/other/total',*hits,sum(hits),'tier',*tier.values())
    for key,v in [('mean_answer_nll',primary),('mean_turn_nll',equal)]:
        delta=summary(v,result[key]);a,b,c,d=v
        print(key,'A B pair1 pair2 avg repeat-A repeat-B',*[format(x,'.12f') for x in ((a+d)/2,(b+c)/2,b-a,c-d,delta,d-a,c-b)])
    deltas=[]
    for t,s,v in zip(turns,result['per_turn'],zip(*means),strict=True):
        check((s['turn'],s['family'],s['tokens'])==(t['turn'],t['family'],len(t['answer_indices'])),'turn summary')
        deltas.append(summary(v,s))
    print('positive',sum(x>0 for x in deltas),'turn contrasts',*[format(x,'+.6f') for x in deltas])
    print('third weighted contribution',format(deltas[2]*weights[2]/29,'.10f'),'A1 A2',*[format(means[i][2],'.8f') for i in [0,3]])
    for a,b in [(0,3),(1,2)]:
        d=[y-x for x,y in zip(means[a],means[b])]
        print(order[b],'-',order[a],'turn changes + / - / =',sum(x>0 for x in d),sum(x<0 for x in d),d.count(0),'MAE maxabs',format(sum(map(abs,d))/18,'.10f'),format(max(map(abs,d)),'.10f'))
    sets=[]
    for a,b in combinations(range(4),2):
        diff={i for i,(x,y) in enumerate(zip(allp[a],allp[b])) if x!=y};sets.append(diff)
        gains=sum(allp[b][i]==ids[i+1] for i in diff if i<414)
        losses=sum(allp[a][i]==ids[i+1] for i in diff if i<414)
        print(order[a],order[b],'changed all / answer / eos / other / final',len(diff),*[len(diff & mask) for mask in rows],'gains losses',gains,losses)
    print('any disagreement',len(set.union(*sets)),'triple-distinct',sum(len(set(v))==3 for v in zip(*allp)))
    print('PASS receipt-level only')

if __name__=='__main__': main()
