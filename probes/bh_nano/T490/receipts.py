"""Offline rejection checks for later direct child logs. Does not launch a process."""
import re


def need(condition, why):
    if not condition:
        raise ValueError(why)


def healthy(rc, text):
    need(rc == 0 and not re.search('uncertified|fatal|FAIL|failure at |nonfinite|fail/timeout', text, re.I), 'child or device failure')


def kat(rc, stdout, stderr, card, binding):
    healthy(rc, stdout + stderr)
    need(card in (0, 1), 'card')
    o = 26 + card
    expected = (f'PASS nano serial={binding.serial} ordinal={o} workers=120 slot=7167 '
                'T=1,2,4,8,17,32,8,8 stress=disjoint80,mixed44 lanes=61440\nBH parked all opened cards\n')
    need(stdout == expected, 'KAT receipt')
    need(re.findall(r'^BH bound .*$', stderr, re.M) == [binding.log_line(card)], 'KAT identity')
    lines = [s for s in stderr.splitlines() if s.startswith(('run ordinal=', 'T='))]
    need(len(lines) == 16, 'KAT case count')
    for i, n in enumerate((1, 2, 4, 8, 17, 32, 8, 8)):
        tag = {6: ' disjoint80', 7: ' mixed44'}.get(i, '')
        need(lines[2*i] == f'run ordinal={o} T={n}{tag}', 'KAT case order')
        pair = re.fullmatch(fr'T={n} lanes={n*768} worst_row_rel_L2=(\S+) peak_over_rms=(\S+)', lines[2*i+1])
        need(pair and 0 <= float(pair[1]) <= .03 and 0 <= float(pair[2]) <= .15, 'KAT numerical gate')


def dual(rc, text, bindings, pins):
    """Combined output from the actual engine, not the launcher or serial bench."""
    healthy(rc, text)
    need(len(bindings) == len(pins) == 2 and bindings[0].serial != bindings[1].serial, 'two cards')
    need(text.count('BH parked all opened cards; canary elapsed=') == 1, 'active preflight')
    need(re.findall(r'^Canary card=([AB]) serial=(\S+)', text, re.M) ==
         [(label, b.serial) for label, b in zip('AB', bindings)], 'KAT identity')
    need(re.findall(r'^BH bound .*$', text, re.M) == [b.log_line(i) for i, b in enumerate(bindings)], 'device identity')
    need(re.findall(r'^NANO loaded .*$', text, re.M) ==
         [f'NANO loaded slot={i} experts=7168 sha256={p}' for i, p in enumerate(pins)], 'bank pin')
    need(re.findall(r'^NANO park=.*$', text, re.M) == ['NANO park=clean'], 'park')
    hist = re.findall(r'^NANO ordinal=(\d+) calls_by_width=([0-9,]+)$', text, re.M)
    need([int(l) for l, _ in hist] == list(range(28)), 'ordinal accounting')
    widths = [tuple(map(int, counts.split(','))) for _, counts in hist]
    need(len(widths[0]) == 32 and sum(widths[0]) > 0 and len(set(widths)) == 1, 'partial or divergent decoder')
    calls = sum(widths[0]) * 14
    rows = sum(i*n for i, n in enumerate(widths[0], 1)) * 14
    need(re.findall(r'^NANO closed .*$', text, re.M) ==
         [f'NANO closed slot={i} calls={calls} rows={rows}' for i in (1, 0)], 'card totals')
    return widths[0]  # includes prefill; not proof of concurrent decode
