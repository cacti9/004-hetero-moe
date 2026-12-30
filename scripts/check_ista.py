from pathlib import Path
import sys, urllib.request, hashlib, json
lab=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(lab/'.scratch/T003/basalt/tools'))
import model_file as mf
root=lab/'.scratch/T049'
size=241049124689
url='https://huggingface.co/Biomanticus/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M-Basalt/resolve/ed00b24c5d3ceae144c645eabb262fb964266a49/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
def get(name,off,n,sha=None):
    f=root/name
    if not f.exists():
        assert 0<n and 0<=off<=size-n and sum(p.stat().st_size for p in root.iterdir())+n<=32*2**20
        region=f'{off}-{off+n-1}'
        with urllib.request.urlopen(urllib.request.Request(url+'?offset='+str(off),headers={'Range':'bytes='+region}),timeout=30) as r:
            assert r.status==206 and r.headers['Content-Range']==f'bytes {region}/{size}'
            data=r.read(n+1);assert len(data)==n
            f.write_bytes(data)
    data=f.read_bytes();assert len(data)==n and (not sha or hashlib.sha256(data).digest()==sha)
    return data
head=get('header',0,mf.HEADER_BYTES)
magic,v,n,total,part,extra,_,_=mf.HEADER.unpack_from(head)
assert magic==mf.MAGIC and v in (mf.LEGACY_VERSION,mf.VERSION) and total==size and not part and not extra
sections={}
for i in range(n):
    name,off,length,digest,pt,_=mf.ENTRY.unpack_from(head,mf.HEADER.size+i*mf.ENTRY.size)
    name=name.rstrip(b'\0').decode(); print(name,off,length)
    sections[name]=(length,digest.hex())
    if name in ('meta','experts.layout','vision.meta','dspark.meta'):
        get(name,off,length,digest)
x=json.loads((root/'meta').read_bytes())
inputs=json.loads((lab/'.scratch/T048/inputs.json').read_bytes())
assert sorted((s['path'],s['size']) for s in x['sources'])==sorted((f['path'],f['bytes']) for f in inputs)
assert x['engram']['type']=='IQ4_NL' and x['name'].endswith('GSQ-RCO-IQ1_M')
for section,prefix in [('vision/mmproj','mmproj-'),('dspark/gguf','dspark-')]:
    f,=[f for f in inputs if f['path'].startswith(prefix)]
    print(section,sections[section],f['sha256']); assert sections[section]==(f['bytes'],f['sha256'])
offset=0
rows=(root/'experts.layout').read_text().splitlines()[1:]
assert len(rows)==40
for i,row in enumerate(rows):
    layer,gu,d,at,length=map(int,row.split()); assert layer==i and offset==at
    # Mixed GGUF quant types in this IQ1_M build. Check the byte geometry per projection.
    block={16:66,17:74,19:50,22:82,29:56}
    assert length==5120*2304//256*(2*block[gu]+block[d])
    assert x['gguf_kv']['general.name']=='DeepSeek-V4.1-Flash-1214 GSQ-RCO IQ1_M'
    offset+=384*length
assert offset==sections['experts'][0]
print('Recipe metadata and auxiliary hashes match')
