"""T407: one full dual writer audit including NOC and weight guard; no tuning."""
import json,os,sys,re
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import run10 as h
from run10 import need,sha,svc
stage=h.base/'T407'
pin='2d4e729cf6861366854ea4d147503f4f529d69dbfb87c0d0119ce5a738211728'

def transfers(text):
    images=re.findall(r'BH BYTE L=(\d+) slot=(\d) rank=(\d+) bytes=19906560 channels=8',text)
    need(sorted(tuple(map(int,x)) for x in images)==[(i,i%2,75*i+k) for i in range(40) for k in (0,74)],'images')
    noc=[tuple(map(int,v)) for v in re.findall(r'BH NOC fd=(\d+) ch=(\d) offset=(\d+) bytes=37324800 words=3',text)]
    fds=sorted({v[0] for v in noc})
    need(len(fds)==2 and sorted(noc)==[(fd,ch,(320<<20)+i*37324800) for fd in fds for ch in range(8) for i in range(100)],'NOC coverage')
    writers=re.findall(r'BH writer slot=(\d) stripes=100 elapsed_s=([\d.]+) stall_s=([\d.]+) write_s=([\d.]+)',text)
    need(sorted(w[0] for w in writers)==['0','1'],'writer count')
    return dict(images=len(images),words=3*len(noc),writers=[list(row) for row in writers])

def main():
    os.umask(0o077);label,action=sys.argv[1:]
    need(label=='audit' and sha(here/'run10.py')=='492558170377d27c2c698e46b501a5efb120b657f8f9eee91f71b7676326f386','guard')
    need(sha(h.stage/'audit/complete.json')==h.checkpin,'T404 seal')
    m=h.make(label);m.__file__=str(Path(__file__).resolve());m.task='T407';m.root=h.root=stage/'audit'
    h.runtime=stage/'twin/speed2/runtime';h.variant='twin';h.variants['twin']={'speed2':pin}
    original=m.details
    def details(text,mode):return {**original(text,mode),**transfers(text)}
    m.details=details
    if action=='inside':return m.inside()
    if action=='launch':
        h.candidate('speed2');m.launch(label)
    else:need(action=='report','action')
    data=m.root/'complete.json';r,=json.loads(data.read_bytes())['runs']
    need((m.root/'trace.log').read_text().splitlines()[-1]=='PASS T407 audit '+sha(data),'receipt')
    need(r['exe']==pin and all(r[k]==v for k,v in details(svc.engine_log(m.root/'0'),'speed2').items()),'audit drift')
    ready=(r['snapshots']['ready']['at']-r['start'])/1e9
    print('Ready',ready,'twin eligible',ready<=62.7,'receipt',sha(data))
    print(r['writers'],r['images'],r['words'],len(r['exact']),sum(x[4] for x in r['exact']),sum(x[5] for x in r['exact'])*5120)
if __name__=='__main__':main()
