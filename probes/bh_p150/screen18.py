"""T430 CPU screen. Replays HF catalog and three immutable, bounded byte ranges; no engine startup."""
from pathlib import Path
import collections,hashlib,json,os,struct,sys,subprocess as sp,shutil
here=Path(__file__).resolve().parent; lab=here.parents[1]; base=lab/'.scratch'; stage=base/'T430'; G=2**30
sys.path[:0]=[str(here),str(lab/'scripts')]
import stq_fetch as st
from screen12 import need,digest,pinned,stock,heads,profile
from install_p150 import DEST,sha,stamp,sync_dir
from p150_service import RESOURCE_FS,HOME_FS
repo=st.REPO;rev='6b81219a3dbf5a4593e7514b4f1d121bd65fbe6d';name='DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt'
size=334067602651; expected='970aba8080fb9cc0414af9ea0dc1790bdf2a9537a33a903c547645d4f7e95fb0'
root=Path.home()/'ResourceVol/p150-stq225';dest=root/name
clean='34c9c3aa652a30778da9c8919f277876da4c381a7231269798f81783f6daa2de'
def parser():
    src=st.TOOLS;libs=[]
    for stem,pin in [('kernels_cpu','fcca8959d0b7504306e3d44a967b8bde1822f30c01e0f234172382c08d372c81'),('ggml_quants','9cd04fca3118f57df99ef0b6abfc5f7723450024511130eecc4e8dab5a4bfb7b'),('platform','2e05f5c4b082869957dcead765be4fcc74570dc955ee57ad88073c7261902d44')]:
        lib=base/'T041/build'/('lib'+stem+'.a');need(sha(lib)==pin,'archive');libs.append(lib)
    exe=stage/'layout';sp.run(['g++','-O2','-std=c++20','-I'+str(src/'include'),here/'layout18.cpp','-Wl,--start-group',*libs,'-Wl,--end-group','-lpthread','-o',exe],check=True)
    sp.run([exe,stage/'experts.layout'],check=True)
def screen():
    pinned(stage/'clean.json',clean);need(sha(base/'T041/bin/basalt')==stock,'stock pin')
    c=json.loads(pinned(stage/'catalog.json','003efe05ad34bea3d23902d87d566a4128a5fdb63c1f55b00a49bbf93e301219'))
    f,=[a for a in c['siblings'] if a['rfilename']==name];need((c['id'],c['sha'],f['size'],f['lfs']['size'],f['lfs']['sha256'])==(repo,rev,size,size,expected),'revision')
    m=st.load_tools(False);h=pinned(stage/'header','c28c84ce3837eb7eda763b65bb31057057c8e5d612bb01158f2ec06a51161063')
    v,_,_,table=st.parse_header(m,h,size);need(v==2 and table['meta'][1]+table['meta'][2]==size,'single part')
    old=st.parse_header(m,pinned(base/'T409/h1',heads[0]),288792511757)[3]
    same=[k for k,t in table.items() if old[k][2:]==t[2:]];need(set(same)==set(old)-{'experts','experts.layout','meta','engram'},'shared section digest')
    payload=[(0,h)]
    for k in ['experts.layout','meta']:
        _,o,n,d=table[k];b=pinned(stage/k,d.hex());need(len(b)==n,k);payload.append((o,b))
    meta=json.loads(payload[-1][1]);g=meta['geometry'];eng=meta['engram'];e=meta['checkpoint']['experts']
    need(meta['arch']=='deepseek41' and meta['name']==name[:-7] and (g['block_count'],g['expert_count'],g['embedding_length'],g['expert_feed_forward_length'])==(40,384,5120,2304),'model')
    need(e==dict(format='stq_pair1_v8',codebook='pair1-w16-v1',tile_order='pair_major',avg_bpw=2.25),'STQ')
    need((eng['type'],eng['type_id'],eng['row_bytes'],eng['row_values'],eng['rows']*210)==('Q6_K',14,210,256,table['engram'][2]) and meta['dspark']['architecture']=='dflash','Engram/draft')
    def dist(prefix):return dict(collections.Counter(t['dst_type'] for t in meta['conversions']['tensors'] if t['name'].startswith(prefix)))
    need(dist('dspark/')=={'F32':42,'MXFP8':25,'MXFP4':9,'BF16':2} and dist('vision/')=={'F32':136,'BF16':162},'draft/vision')
    data=pinned(base/'T041/data/profiles/deepseek41-40x384.prof',profile);ranks=[[] for _ in range(40)]
    for l,x in struct.iter_unpack('<HH',data[20:20+4*15360]):ranks[l].append(x)
    ids=pinned(DEST/'T400/dual_hot/ids.bin','64ae1059b4850b9db416cfa8897518a6f61454b0736cffc719918928941e221d')
    rows=payload[1][1].decode().splitlines();need(len(rows)==15401 and rows[0].startswith('# experts v8:'),'layout')
    rates=[[] for _ in range(384)];sizes=[];offset=0
    for l,r in enumerate(ranks):
        need(sorted(r)==list(range(384)) and list(struct.unpack_from('<75i',ids,300*l))==r[55:130],'rank IDs')
        layer=rows[1+385*l:1+385*(l+1)];need(list(map(int,layer[0].split()))==[l,200,201,offset,11288064,200],'layer')
        for i,line in enumerate(layer[1:]):
            tag,*values=line.split();a,b,gu,d,up,n=map(int,values);ng,wg=st.rate(gu);nd,wd=st.rate(d)
            need((tag,a,b,wg,wd,up,d)==('e',l,i,16,16,gu,gu+1) and 195<=gu<=200 and n==(2*ng+nd)*5120*2304//128+6*(5120+2304),'blob')
            rates[r.index(i)].append((2*ng+nd)/48);sizes.append(n);offset+=n
    need(offset==table['experts'][2]==153566576640 and abs(sum(map(sum,rates))/15360-2.25)<0.000051,'average')
    slot=max(sizes)*40;ram=int(59.50*G)//slot;need(ram==141,'resident budget')
    # Explicit 54 ceiling, not a physical 32 GiB / uniform-stride argument. STQ uses variable classes.
    bounds={ctx:dict(ram_homes_cap=ram,primary_plus_copy_cap=54,spare_bytes=slot,ram_padded=40*((142*max(sizes)+2097151)//2097152)*2097152) for ctx in [8192,262144]}
    report=dict(revision=rev,sha256=expected,size=size,matching_sections=same,draft=dist('dspark/'),vision=dist('vision/'),sizes=dict(collections.Counter(sizes)),bpw=sum(map(sum,rates))/15360,ranks=[dict(rank=i,mean=sum(rr)/40,hist=dict(collections.Counter(rr))) for i,rr in enumerate(rates)],bounds=bounds,rank_matches=3000)
    return payload,report
if __name__=='__main__':
    os.umask(0o077);_,r=screen();parser();p=stage/'screen.json';data=json.dumps(r,sort_keys=True).encode()
    if not p.exists():p.write_bytes(data)
    need(p.read_bytes()==data,'screen drift');print('PASS',sha(p),r['bpw'],r['bounds']);print('GiB free',shutil.disk_usage(stage).free/G)
