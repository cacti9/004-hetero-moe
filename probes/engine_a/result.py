"""T367 postflight replay and descriptive counters. No service launch or answer text output."""
import json
from pathlib import Path
import re
import sys

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB / 'scripts'))
import engine_a_guard as guard
from engine_a_treatment import need, pinned

ROOT = LAB / '.scratch/T367'
LIVE = ROOT / 'live'
GIB = 2**30


def replay():
    exit_record = pinned(ROOT / 'exit0', '2b4e4567e36d46016060f820b4c7ade8d5405c26d7f1cc08fa974102f9781910')
    digest, name = exit_record.decode().strip().split('  ')
    need(LAB / name == LIVE / 'complete.json', 'wrong exit marker')
    report = json.loads(pinned(LIVE / 'complete.json', digest))
    seal = report.pop('acceptance')
    post = json.loads(pinned(ROOT / 'postflight.json', seal['postflight_sha256']))
    need(post['exit'] == seal['service_exit'] == seal['requires_launcher_exit'] == 0 and
         not post['errors'] and post['launch_pin'] == seal['pin'], 'postflight')
    manifest = pinned(ROOT / 'launch.sha256', seal['pin'])
    for line in manifest.decode().splitlines():
        pin, path = line.split('  ')
        need(guard.pilot.digest(LAB / path) == pin, 'changed source ' + path)
    original = json.loads(pinned(LIVE / 'candidate.json', seal['candidate_sha256']))
    need(report == original == guard.verify(LIVE, 367), 'receipt replay mismatch')
    return report, post['evidence']


def pooled(rows):
    def total(field):
        return sum(row[field] for row in rows)
    return dict(tokens=total('tokens'), decode_tps=1000*total('tokens')/total('ms'),
                prefill_tps=1000*total('prompt_n')/total('prompt_ms'),
                client_s=total('e2e'), client_median_p95_s=guard.grade.tails([r['e2e'] for r in rows]))


def start(i, s):
    rows = s['rows']
    scores = s['scores']
    snaps = s['service']['snapshots']
    log, = (LIVE / str(i)).glob('.cache/basalt/*/engine.log')
    chunks = re.findall(r'prefill chunk of (\d+) tokens: attention (\d+) ms, ffn (\d+) ms, '
                        r'engram (\d+) ms \(wait (\d+),', log.read_text())
    need(len(chunks) == 99 and all(int(v[0])+1 == r['prompt_n'] for v, r in zip(chunks, rows.values())),
         'unexpected prefill accounting')
    parts = dict(zip(('attention', 'ffn', 'engram', 'engram_wait'),
                     (sum(int(v[k]) for v in chunks[3:]) for k in range(1, 5))))
    return dict(correct=sum(scores.values()),
                by_category={c:sum(scores[k] for k in scores if k[0] == c) for c in 'CRIL'},
                length={c:sum(rows[k]['stop']=='length' for k in scores if k[0] == c) for c in 'CRIL'},
                draft_accepted_offered=[sum(rows[k][v] for k in ('S1','S2')) for v in ('accepted','draft')],
                pss_gib=[snaps[k]['pss']/GIB for k in ('S2','last')],
                read_gib=(snaps['last']['reads']-snaps['ready']['reads'])/GIB,
                expert_reads=s['log']['expert_reads'], tier=s['log']['tier'],
                attachment_counts=sorted(set((r['primary'],r['slots']) for r in s['log']['attachments'])),
                scored_prefill_log_ms=parts)


def describe(report, evidence):
    runs = report['starts']
    drift = {}
    for a,b in ((0,1),(3,2),(0,3),(1,2)):
        x,y = runs[a],runs[b]
        drift[f'{a}->{b}'] = dict(text_changes=sum(x['rows'][k]['sha'] != y['rows'][k]['sha'] for k in x['scores']),
                                   correctness_changes=[k for k,v in x['scores'].items() if v != y['scores'][k]])
    serving = {}
    for name, indices in [('stock',(0,3)),('candidate',(1,2))]:
        serving[name] = dict(scored=pooled([runs[i]['rows'][k] for i in indices for k in runs[i]['scores']]),
                             speed=pooled([runs[i]['rows'][k] for i in indices for k in ('S1','S2')]))
    return dict(decision=report['summary'], start_order=[start(i,s) for i,s in enumerate(runs)],
                drift=drift, pooled=serving, peak_gib=evidence['cumulative']['peak']/GIB)


if __name__ == '__main__':
    print(json.dumps(describe(*replay()), indent=2, allow_nan=False))
