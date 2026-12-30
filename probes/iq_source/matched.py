"""T155. Private T153 overlap only. Default is offline verification."""
import hashlib,json,os,sys,re
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(BASE/'scripts'),str(Path(__file__).resolve().parent)]
import ista_anchor_exposure as a
import get_fixture as g


def keys():
    chosen=a.prefixes()[32]
    shards=a.index()
    rows=a.capture.load(BASE/'.scratch/T097/on/capture'/a.capture.NAME)
    data=a.score(rows,chosen,shards)
    a.need(data['gpu_slots']==data['anchors']==25 and data['cpu_slots']==0)
    result=sorted(chosen & {(r.layer,e) for r in rows for e in r.ids})
    a.need(len(result)==len({shards[k] for k in result})==3)
    return result


def main(online):
    meta=(BASE/'.scratch/T126/api2.json').read_bytes()
    a.need(hashlib.sha256(meta).hexdigest()=='2d5c97f24d1d315166e938afb1b2031ee43e0a2a7883c7fb8e58259ac6b99193')
    info=json.loads(meta)
    a.need(info['sha']==g.REV and info['id']=='deepseek-ai/DeepSeek-V4.1-Flash-1214')
    files={f['rfilename']:f for f in info['siblings']}
    shards=a.index()
    mapping=json.loads((BASE/'.scratch/T126/official-model.safetensors.index.json').read_bytes())['weight_map']
    root=BASE/'.scratch/T155'
    selected=keys()
    if online: root.mkdir(mode=0o700) # single use, no automatic retries
    a.need(3*(8+1048576+18800640)<60000000)
    total=0
    for i,key in enumerate(selected):
        name=shards[key]
        a.need(re.fullmatch(r'model-\d{5}-of-00048\.safetensors',name))
        f=files[name]
        g.SHA=f['lfs']['sha256']; g.TOTAL=f['size']
        a.need(g.TOTAL==f['lfs']['size'] and re.fullmatch('[0-9a-f]{64}',g.SHA))
        g.URL=f"https://huggingface.co/{info['id']}/resolve/{g.REV}/{name}"
        g.PREFIX='layers.%d.ffn.experts.%d.'%key
        g.ROOT=root/str(i)
        if online: g.ROOT.mkdir(mode=0o700)
        expected={k for k,v in mapping.items() if v==name}
        def plan(head):
            fields=json.loads(head,object_pairs_hook=g.unique)
            fields.pop('__metadata__',None)
            a.need(set(fields)==expected)
            return stock(head,expected_count=len(expected))
        g.plan=plan
        g.run(online)
        total+=sum(json.loads(r).get('size',0) for r in (g.ROOT/'ranges.jsonl').read_text().splitlines())
    a.need(total<=60000000)
    print('all verified',total)

stock=g.plan
if __name__=='__main__':
    try: main(sys.argv[1:]==['--authorized-t155'])
    except g.Stop as e: sys.exit('stop: '+str(e))
    except Exception as e: sys.exit('stop: '+type(e).__name__)
