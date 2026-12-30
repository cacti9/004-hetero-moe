#!/usr/bin/env python3
"""Single-process offline role sensitivities. No weights, token files or event streams."""
from pathlib import Path
import json
import math

ROOT = Path(__file__).resolve().parents[1] / '.scratch'
CARD = 32_207_408_128  # T052, after reserves
L, D, FF, E, K = 40, 5120, 2304, 384, 6
ROW = D * 2
M8 = 8 * ROW
# T091 staged medians, STQ proxy only, not IQ or a DSpark port
LOW, HIGH = 271.583, 288.373


def require(ok):
    if not ok:
        raise ValueError('unexpected metadata or aggregate accounting')


def audit(g, s):
    require([g[k] for k in ('block_count','embedding_length','expert_feed_forward_length',
                            'expert_count','expert_used_count')] == [L,D,FF,E,K])
    w, o, a, y = (s[k] for k in ('windows','offered','accepted','emitted'))
    require(s['server_counters_matched'] and 0 <= a <= o and w > 0)
    widths = {int(k): v for k,v in s['widths'].items()}
    require(all(1 <= t <= 8 and v >= 0 for t,v in widths.items()))
    require(sum(widths.values()) == w and sum(t*v for t,v in widths.items()) == w+o)
    for key in ('windows','offered','accepted','emitted'):
        require(sum(r[key] for r in s['requests']) == s[key])
    for r in s['requests']:
        require(r['admission']+r['emitted'] == r['generated'] and
                r['windows']+r['accepted']-r['clipped'] == r['emitted'])
    hist = s['cpu_groups_per_visit_hist']
    require(sum(hist.values()) == w*L and sum(int(k)*v for k,v in hist.items()) ==
            sum(s['groups'].values())-s['groups']['main'])
    require(sum(s['assignments'].values()) == (w+o)*K*L)
    return w,o,a,y


def kv(g, n):
    # T003 context_policy.hpp, attn_index.hpp; not pool rounding or compressor scratch
    ratios = [g['attention.compress_ratios'][i] for i in (2,8,14,20)]
    require(ratios == [2,2,2,1] and n >= 0)
    return dict(target_ring=L*136*528, target_compressed=sum(n//r+1 for r in ratios)*(288+80),
                index_workspace=8*(n+1)*9, drafter_ring=3*136*512*2)


def charge(jobs):
    return dict(jobs=jobs, padded_roundtrip_B=jobs*2*M8,
                staged_serial_s=[jobs*x/1e6 for x in (LOW,HIGH)])


def prompt(n, homes=145):
    # Independent uniform top-6 sets per row; marginal Binomial(n,K/E) per expert.
    require(0 < n <= 8192 and 0 <= homes <= E)
    p = K/E
    mass = (1-p)**n
    active = 1-mass
    jobs = 0.
    for i in range(1,n+1):
        mass *= (n-i+1)/i*p/(1-p)
        jobs += mass*((i+7)//8)
    return dict(rows=n, active_per_layer=homes*active, assigned_per_layer=homes*n*p,
                tile_fill=n*p/(8*jobs), fused_full_rows_roundtrip_B=2*ROW*n*L,
                **charge(jobs*homes*L))


def slot_limit(extra, slot):
    return max(0,(CARD-extra)//slot)


def placement(meta, ring, kept):
    # Scenario: subtract dropped MXFP4 triplets and router rows from whole section.
    expert = 3*D*FF//32*17 + (D+1)*4
    section = meta['dspark']['bytes'] - 3*(128-kept)*expert
    need = section + meta['tensors']['output.weight']['bytes'] + ring
    return dict(section_proxy_B=section, with_head_ring_B=need,
                native_A_slots=slot_limit(need,147363840),
                bfp222_A_slots=slot_limit(need,20*11059200))


def budget(meta,s):
    g = meta['geometry']
    w,o,a,y = audit(g,s)
    require(meta['dspark']['architecture']=='dflash' and meta['dspark']['bytes']==7976914912)
    context = kv(g,8192)
    groups = sum(s['groups'].values())-s['groups']['main']
    assigned = sum(s['assignments'].values())-s['assignments']['main']
    # Preserve widths, clips and launch mix only as a hypothetical perturbation.
    base_ms = 168199/w
    clips = w+a-y
    gain = {}
    for rate in (a/o,0.75,0.65,0.9):
        emitted = (w+rate*o-clips)/w
        gain[str(rate)] = {str(tps):base_ms-1000*emitted/tps for tps in (60.88,76.67)}
    # T040 write p50, pad each all-row FP32 tap bundle to next measured size.
    writes = {2:18.060,4:24.840,6:31.521,8:38.811,32:126.052,128:424.668}
    tap_s = {h:sum(v*next(us for size,us in writes.items() if size >= 2*h*int(t))
                   for t,v in s['widths'].items())/1e6 for h in (1,4,8)}
    # All rows staged vs emitted equivalent; neither counts actual neural launches.
    return dict(context_B=context, placement={keep:placement(meta,context['drafter_ring'],keep)
                                               for keep in (32,128)},
                decode=dict(rows=w+o,rows_per_emitted=(w+o)/y,accepted_share=a/o,
                            emitted_per_window=y/w,ms_per_window=base_ms,
                            net_ms_to_remove_by_acceptance_and_tps=gain,
                            beyond_five_offers=sum(max(0,int(t)-6)*v for t,v in s['widths'].items())),
                draft=dict(anchor_B=4*D, drawn_reply_B=5*(8+64*8),
                           padded_tap_write_s=tap_s, padded_anchor_reply_us=18.060+16.660,
                           staged_B_per_tap=(w+o)*4*D, emitted_equivalent_B_per_tap=y*4*D,
                           routed_assignments_per_launch=3*3*5,
                           routed_MAC_per_launch=3*3*5*3*D*FF,
                           launch_scenarios={f:dict(blocks=w*f,anchor_and_drawn_B=w*f*(4*D+2600),
                                                    serial_s_at_2ms=w*f*.002) for f in (0,.5,1)}),
                verify_all_cpu=dict(mean_rows=assigned/groups, **charge(groups)),
                verify_all_target=charge(sum(s['groups'].values())),
                verify_refill_subset=charge(s['groups']['refill_pending']+s['groups']['refill_ready']),
                prefill_uniform=[prompt(n) for n in (114,112,512,2048,4096)],
                solo_ttft_wall_fraction=(4.42+4.06)/(90.21+88.85),
                peer_ttft_wall_fraction=(3.50+2.11)/(69.85+69.32))


def check(meta,s):
    g = meta['geometry']
    require(kv(g,2)['target_compressed'] == 9*368)
    require(kv(g,8192)['target_compressed'] == 20484*368)
    require(prompt(1,E)['jobs']==240 and prompt(8,0)['jobs']==0)
    require(math.isclose(prompt(8,E)['jobs'], L*E*(1-(1-K/E)**8)))
    require(math.isclose(prompt(9,E)['jobs'], L*E*(1-(1-K/E)**9+(K/E)**9)))
    require(math.isclose(prompt(2,E)['tile_fill'], (2*K/E)/(8*(1-(1-K/E)**2))))
    require(slot_limit(CARD-101,101)==1 and slot_limit(CARD-100,101)==0)
    for bad in (dict(s,accepted=s['offered']+1),dict(s,widths={'9':1}),
                dict(s,assignments={'main':0}),dict(s,server_counters_matched=False)):
        try:
            audit(g,bad)
        except ValueError:
            continue
        raise AssertionError('malformed aggregate accepted')


if __name__ == '__main__':
    meta = json.loads((ROOT/'T049/meta').read_text())
    summary = json.loads((ROOT/'T073/summary.json').read_text())
    check(meta,summary)
    print(json.dumps(budget(meta,summary),indent=2))
