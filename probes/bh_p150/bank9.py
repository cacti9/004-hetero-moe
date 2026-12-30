"""T400: reuse verified T384 headers and records; fetch only the complementary 37/38 ranks."""
import sys,os,types,json,struct,hashlib,shutil
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import hot_source as old
from hot_source import check,pinned,sha,base

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

out=base/'T400';combined=out/'dual_hot';stride=19906560

def qualify():
    for name,d in [('solo','07b7970fefce184cc1738c4dfa45d0b6b0fc75c663068a07fde631aa1e7530ba'),('dual','c5c02cd028e9206c180330b55fabc1487cd1cb93a3d19ef8f63a81026311a86a')]:
        pinned(base/f'T399/{name}.json',d)
    check((base/'T399/passed').exists() and not (base/'T399/QUARANTINE').exists(),'9B')
    pinned(old.root/'manifest.json','fb58cfa3f8557ab386cdc868680a85b85491db1d32f648827d0167dd72d6a674')

def source():
    code=pinned(here/'hot_source.py','0b12a7a0739c6bc9482d6aa9f1023d777b44f61f29e538ae0f917ee5499681cf').decode()
    code=code.replace("out=base/'T384'","out=base/'T400'").replace('row[55:93-l%2]','row[93-l%2:130]')
    code=code.replace("+8 # 4.length was the pinned transport preflight",'').replace('        val=read(i,start,n)\n        with p.open',"        raise RuntimeError('missing cached header')\n        with p.open")
    code=code.replace('    name,lfs,total=source(3);local=', '''    previous=pinned(base/'T384/ranges.jsonl','68773a848ca2f7eb0c88a2fc3817142006ee64c059567eb2502df881dd00d3ea')
    prior.update({tuple(x['received']):x['sha'] for x in map(json.loads,previous.splitlines()) if 'received' in x})
    name,lfs,total=source(3);local=''')
    h=types.ModuleType('selected9');h.__file__=old.__file__
    exec(compile(code,'T400-source','exec'),vars(h))
    check(not set(old.keys)&set(h.keys) and len(set(old.keys+h.keys))==3000,'overlap')
    return h

def pull(h):
    if not (out/'headers').exists():shutil.copytree(old.out/'headers',out/'headers')
    check(len(list((out/'headers').iterdir()))==80,'headers')
    h.space(120*2**30)
    h.main()

def seal(h):
    code=pinned(here/'hot_gate.py','227bc66a628be392f9e1d55b642216287e3f7dc943b72742e7236a4d5c829783').decode()
    plan=(out/'plan.json').read_bytes();jobs=json.loads(plan)['jobs']
    check(sha(plan)==PLAN and len(jobs)==JOBS,'plan digest')
    check(digest(base/'T385/hot_pack')=='edab8cca38672678debfa3b718f640c5e71291f6846497cae89cf3855a490c1d','converter')
    code=code.replace('09fa7ab7e89a27149be697a647c68a5a195d19e8eb56cb40ea1fb92fa79fc12a',PLAN).replace('==2720','=='+str(JOBS))
    code=code.replace('profile_rank_start=55,layer_counts=[38,37]','profile_rank_start=[93,92]*20,layer_counts=[37,38]')
    sys.modules['hot_source']=h
    exec(compile(code,'T400-seal','exec'),dict(__name__='__main__'))

def merge(h):
    pinned(h.root/'manifest.json','aa68261812ee8b612649fea960fce7df2a23250eaec0f35e1c1fd1d091ec35c2')
    h.space(62*2**30);combined.mkdir(exist_ok=False)
    roots=[old.root,h.root];indexes=[];banks=[];rows=[]
    for src in roots:
        manifest=json.loads((src/'manifest.json').read_bytes())
        check(manifest['revision']==old.REV and manifest['gsq_opt'] and manifest['format']=='BFP4','source format')
        for f in ['bank.bin','ids.bin']:check(digest(src/f)==manifest['hashes'][f],'bank drift')
        indexes.append((src/'ids.bin').read_bytes());banks.append((src/'bank.bin').open('rb'))
    check(indexes==[old.ids,h.ids],'source ids')
    offsets=[0,0];ids=bytearray();bank_digest=hashlib.sha256()
    profile=pinned(base/'T003/basalt/data/profiles/deepseek41-40x384.prof','4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4')
    layers=[[] for _ in range(40)]
    for l,e in struct.iter_unpack('<HH',profile[20:20+4*15360]):layers[l].append(e)
    with (combined/'bank.bin').open('xb') as dst:
        for l in range(40):
            h.space(2**31);row=hashlib.sha256()
            for j,count in enumerate([38-l%2,37+l%2]):
                a=offsets[j];ids.extend(indexes[j][4*a:4*(a+count)]);offsets[j]+=count
                for _ in range(count):
                    data=banks[j].read(stride);check(len(data)==stride and dst.write(data)==stride,'copy')
                    bank_digest.update(data);row.update(data)
            check(list(struct.unpack('<75i',ids[-300:]))==layers[l][55:130],'layer order')
            rows.append(row.hexdigest())
        dst.flush();os.fsync(dst.fileno())
    for f in banks:check(not f.read(1),'trailing data');f.close()
    (combined/'ids.bin').write_bytes(ids)
    check(offsets==[1500,1500] and digest(combined/'ids.bin')==sha(ids) and digest(combined/'bank.bin')==bank_digest.hexdigest(),'readback')
    receipt=dict(revision=old.REV,source_manifests=[digest(src/'manifest.json') for src in roots],layers=rows,rank=[55,129],bytes=3000*stride,ids=sha(ids),bank=bank_digest.hexdigest())
    (combined/'manifest.json').write_text(json.dumps(receipt,sort_keys=True))
    print('MERGED',receipt['ids'],receipt['bank'],digest(combined/'manifest.json'))

PLAN='0660254d96747e5a573080c913b48e8306bd21b5d858c10085b153d41f0c64b5'
JOBS=2710
if __name__=='__main__':
    os.umask(0o077);qualify();out.mkdir(mode=0o700,exist_ok=True);h=source()
    {'--selected':pull,'--verify':pull,'seal':seal,'merge':merge}[sys.argv[1]](h)
