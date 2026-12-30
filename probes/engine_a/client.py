"""One authenticated loopback stream. Import the T043 client in a fresh process."""
import json
import math
from pathlib import Path
import secrets
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
from suite import LAB, blob, sha, payload, order
sys.path.insert(0,str(LAB/'probes/basalt_client'))
import bench

PIN = '863b3703062ec92d713b8e827c7ec4e58502c81cc259214d96069c07b54e6b78'
need = bench.require


def suite():
    raw=(LAB/'.scratch/T363/suite.json').read_bytes()
    need(sha(raw)==PIN,'suite pin')
    return json.loads(raw)


def validate(case,r):
    speed=case['split']=='speed'
    need(r['case']==case['id'] and r['request']==payload(case) and sha(blob(r['request']))==case['request_sha'],'request drift')
    need(r['ok'] is True and r['http_status']==200 and r['response_id'] and r['response_model']=='basalt','response')
    need(r['finish_reason'] in ('length','stop') and 'first_reasoning_content_ns' not in r,'finish/hidden reasoning')
    clocks=[r[k+'_ns'] for k in ('start','headers','first_content','last_text','finish','usage','done','observed_end')]
    need(all(type(v) is int for v in clocks) and clocks==sorted(clocks) and clocks[-1]-clocks[0]<300*10**9,'stream clocks')
    need(r['ttft_s']==(clocks[2]-clocks[0])/1e9 and r['e2e_s']==(clocks[-2]-clocks[0])/1e9 and 0<r['ttft_s']<=r['e2e_s'],'wall timing')
    ans=r['text']
    need(type(ans) is str and 0<len(ans.encode())<=262144 and sha(ans.encode())==r['text_sha'],'visible response')
    u,t=r['usage'],r['server_timings']
    bench.check_usage(u,t,SimpleNamespace(max_tokens=case['cap'],max_cached_tokens=0,allow_short=not speed))
    n=u['completion_tokens']
    need(u['completion_tokens_details']['reasoning_tokens']==0 and u['prompt_tokens']==case['prompt_n']==t['prompt_n'],'template or reasoning')
    need(t['predicted_n']==n and all(type(t[k]) in (int,float) and math.isfinite(t[k]) and 0<=t[k]<=1000*r['e2e_s']+5 for k in ('predicted_ms','prompt_ms')),'engine times')
    need(t['prompt_ms']>0 and (r['finish_reason']!='length' or n==case['cap']),'truncation accounting')
    if 'draft_n' in t:
        need(0<=t['draft_n_accepted']<=t['draft_n'],'draft counts')
    if speed:
        need(ans.strip() and r['finish_reason']=='length' and 0<t['predicted_ms'] and t['decode_windows']>0 and
             t['decode_window_tokens']==n and 0<t['draft_n_accepted']<=t['draft_n'],'speed evidence')
    return dict(tokens=n,ms=t['predicted_ms'],prompt_n=t['prompt_n'],prompt_ms=t['prompt_ms'],ttft=r['ttft_s'],e2e=r['e2e_s'],
                stop=r['finish_reason'],draft=t.get('draft_n'),accepted=t.get('draft_n_accepted'),windows=t.get('decode_windows'),sha=r['text_sha'])


def main(mode,index):
    plan=suite(); name=order(mode)[index]; case=plan['rows'][name]
    need(name==plan['plans'][mode][index] and (case['split']=='speed' or case['split']==('dev' if mode=='dev' else 'test')),'wrong split')
    dst=Path(f'{index:03}.json')
    need(not dst.exists(),'duplicate request')
    args=SimpleNamespace(max_tokens=case['cap'],max_cached_tokens=0,allow_short=case['split']!='speed',
                        timeout=300,idle_timeout=150,endpoint=('127.0.0.1',18942),api_key=Path('auth').read_text().strip())
    need(len(args.api_key)==64,'private session')
    events=bench.sse; parts=[]
    def tap(response,deadline):
        for data,at in events(response,deadline):
            if data and data!='[DONE]':
                msg=json.loads(data)
                for c in msg.get('choices',[]):
                    d=c['delta']; need(not d.get('reasoning_content') and not d.get('function_call'),'unexpected channel')
                    parts.append(d.get('content') or '')
                    need(len(parts)<16384,'stream size')
            yield data,at
    bench.sse=tap
    bench.payload=lambda *_: (secrets.token_hex(12),payload(case))
    rows,group=bench.run_group(args,1,1)
    r,=rows
    if not group['ok']:
        raise ValueError(('invalid stream',name,r.get('error_type'),r.get('error','')[:120]))
    text=''.join(parts)
    r.update(case=name,text=text,text_sha=sha(text.encode()))
    validate(case,r)
    with dst.open('xb') as f:
        f.write(blob(r))


if __name__=='__main__':
    main(sys.argv[1],int(sys.argv[2]))
