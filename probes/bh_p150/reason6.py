"""Local reasoning cases. Run as a script to check the answer key offline."""

_MATH = [
    ([4, 114, 356], """A ferry loads trucks in strict queue order, never skipping a truck. The deck holds 19 tonnes. Trucks (arrival minute, tonnes) are (0,8),(6,7),(9,6),(18,9),(29,4),(31,7),(41,10),(54,3),(63,8),(69,6). At minute 0 the ferry is ready at the dock. Whenever ready, wait until there is a truck, then start a 10-minute boarding window. Include arrivals exactly at the end. Take the longest fitting prefix of the waiting queue at that cutoff; even if full early, sail only at cutoff. Normally the ferry is ready back at the dock 22 minutes after sailing. No sailings may start during minutes 40 through 49 inclusive: hold a blocked sailing until 50 without reopening boarding. Return [number of sailings to clear the queue, last sailing minute, sum over trucks of minutes from arrival to sailing]."""),
    ([3, 6, 0, 106], """A ceramics shop needs at least 90 kg of a dry blend containing 28% through 32% feldspar by mass. Only whole sacks can be mixed. Type A is 12 kg, 20% feldspar, $13; B is 9 kg, 40%, $12; C is 15 kg, 30%, $21. At most 5 sacks of A and 3 of C are available, B is unlimited. Buying any B adds a single $7 pickup fee; ordering at least four B discounts every B by $2. Discard any surplus after mixing. Minimize total dollars, then surplus mass, then number of B sacks. Return [counts of A, B, C, total dollars] as four integers."""),
    ([9192, 1464, 4935], """At a bottling plant 3% of bottles leak. A first screen flags 90% of leakers and 10% of sound bottles. Only flagged bottles get a second screen. Among flagged bottles the second screen flags 80% of leakers and 5% of sound bottles. All double flags go to manual review, plus a uniform 20% sample of those flagged only on the first screen. No others go. For 200,000 bottles, return [expected number reviewed, expected number of leaking bottles missed by review, probability in basis points that a randomly drawn bottle leaks given it goes to review]. Round only the probability to the nearest whole basis point (1% = 100 basis points)."""),
    ([237, 240, 2180, 3059], """An invoice has lines A,B,C,D priced 1299, 2599, 895, 1207 cents before discount and tax. A single 1001-cent coupon is allocated among A,B,D proportional to their prices: floor each share, then give remaining cents one per line in descending fractional remainder order (alphabetical for ties). C is ineligible. Charge 8.25% tax on each discounted line except tax-exempt B, rounding each tax separately to nearest cent, halves up. A return of A and D refunds their original net charges including their tax, without reallocating the coupon. Return [coupon cents on D, original total tax cents, refund cents, amount retained in cents]."""),
    ([2, 3, 1, 4, 1, 19], """A print line has a press followed by a binder. Each job uses the press once then the binder once, uninterrupted, with unlimited waiting room. Both machines start free at time 0 and each handles one job at a time. Use the same job order on both; start each operation as soon as possible. Jobs 1 to 4 have (press minutes,binder minutes,binding deadline) (5,2,13),(2,6,14),(4,3,11),(3,5,18). Minimize total tardiness (sum of positive parts of binding finish minus deadline), then last finish, then lexicographic job order. Return the four job IDs in order followed by total tardiness and last finish, all in one list."""),
    ([9, 7, 1, 9], """A clinic opens day 1 with 11 doses expiring at the end of day 2 and 9 expiring end of day 5. Deliveries (day, doses, expiry day) are (2,8,3),(3,12,6),(5,9,7),(6,7,6). Each morning accept as many arriving doses as fit up to a total of 20 in stock, rejecting overflow (never displace stock). Then meet that day's demand earliest-expiry first; unmet demand is lost. Discard leftovers expiring that evening. Demands on days 1 through 7 are 5,4,6,9,3,4,10. Return [total rejected on arrival, total discarded on expiry, total unmet demand, doses used on day 7]."""),
    ([77, 64, 5], """A technician can leave base at minute 0, must visit sites A and B in either order for 8 minutes each and then return to base. Travel only on scheduled direct shuttles. Each row gives route, first departure minute, interval between departures, ride time: base-A 4 12 11; base-B 0 5 16; A-B 3 10 7; B-A 5 12 9; A-base 6 15 13; B-base 1 11 10. They run indefinitely. Site A cannot be serviced during [20,32); B cannot be serviced during [40,48); service must be continuous, can finish at a closure start, or start at reopening. Waiting is allowed and boarding at the exact finish minute is allowed. Return [earliest base return via A first, earliest via B first, latest possible initial departure still achieving the better of these two return times], in minutes."""),
    ([160, 53, 160], """A shift lead picks 4 distinct bins uniformly without replacement from 10: 4 red, 3 blue, 3 white. The audit software retains only samples containing at least one red and at least one blue. Of the red bins 2 are overdue, of the blue 1 is overdue, and no white is overdue. Conditional on retention, what is the probability of selecting exactly two overdue bins? Return [number of retained unordered samples, numerator, denominator] with the probability reduced to lowest terms."""),
    ([9, 5, 7, 8, 572], """A cold store's four successive one-hour loads are 5,9,7,4 kWh at grid prices 9,31,24,12 cents per kWh respectively. A battery starts and must end with 2 stored units and holds at most 6. In each hour either charge up to 3 whole units (each costs 2 extra kWh of grid draw), discharge up to 4 whole units (each offsets 1 kWh of load), or idle. Grid draw must stay between 0 and 10 kWh per hour inclusive. A demand charge of 8 cents times the largest hourly grid draw is added once. Minimize total cents, breaking ties by lexicographically smallest list of hourly grid draws. Return the four grid draws in order followed by the bill in cents, as one list."""),
    ([1, 0, 0, 1, 3, 26], """An installation finishes when both acceptance tests finish. Preparation P takes 4 days; then crews in parallel run wiring W (6 days) and plumbing L (5). Test X takes 4 days after both W and L; test Y takes 7 days after L alone. Crews are independent, no gaps. Whole days can be removed from P,W,L,X,Y up to 1,2,2,2,3 respectively at costs per removed day of 8,4,6,3,5 hundred dollars. Find the cheapest plan to finish within 12 days from start, breaking ties by fewer days removed in total, then lexicographically smaller vector of reductions in the stated order. Return the five reductions followed by total cost in hundreds of dollars as one list."""),
    ([9, 16, 11, 1, 511], """An archive packed 36 cartons. Small, medium and large cartons contain 8, 13 and 21 folders respectively. There were strictly more medium cartons than large, at least 6 large, and at least 5 small. Three ledger entries claim: (1) 481 folders total; (2) the small and large cartons together held 303 folders; (3) charging 2, 4 and 7 dollars per small, medium and large carton respectively cost $159. Exactly one of these three entries was copied incorrectly. Return [small count, medium count, large count, incorrect entry number, corrected value for that entry]."""),
    ([6, 22, 21, 445], """A reservoir holds up to 1600 litres and starts with 780. In each minute first add 95 litres if the pump is on (spill anything above capacity), then draw 60 litres in minutes 1–12, 25 in minutes 13–26, and 90 in minutes 27–40. The pump starts off. At the start of each minute, if off and volume is at most 500, turn it on; if on and volume is at least 1300, turn it off, but only if it has already run for at least 15 consecutive full minutes. Otherwise keep its state. Return [first minute it turns on, first subsequent minute it turns off, total minutes on, final litres] through minute 40 inclusive."""),
    ([103, 33, 3, 648], """A venue credits customers for unscheduled loss of space during a 180-minute rental [0,180). Halls A and B are unusable on these half-open intervals: A [8,39),[35,58),[94,122),[155,190); B [22,47),[74,105),[119,164). Ignore minutes in scheduled breaks [30,40) and [100,110) entirely. Credit 3 dollars per minute with only one hall unavailable, 8 dollars per minute with both unavailable, plus 25 dollars for each continuous run of at least 20 minutes with one or both unavailable. A scheduled break interrupts a run; switching which hall is down without a gap does not. Return [single-hall minutes, double-hall minutes, qualifying runs, total dollars credited]."""),
    ([4, 2, 3, 27, 16], """A club elects one chair by ranked ballots. Each row gives a ballot count and a preference list best first (missing names are unranked): 19 ABC; 12 BD; 9 CBA; 7 DCA; 6 DC; 5 CAB; 4 B; 3 A. Each round count each ballot for its highest remaining name, dropping exhausted ballots from the denominator. A strict majority of active ballots wins. Otherwise eliminate the lowest tally, eliminating the alphabetically later name in a tie. Number A,B,C,D as 1,2,3,4. Return the eliminated IDs in chronological order, followed by winner ID, winner's tally and number of exhausted ballots in the winning round, all in one list."""),
]


def _math_check():
    from fractions import Fraction
    from itertools import combinations, permutations, product

    # Board one truck at a time against the departure deadline.
    ready = trips = wait = load = 0
    for arrival, weight in [(0,8),(6,7),(9,6),(18,9),(29,4),(31,7),(41,10),(54,3),(63,8),(69,6)]:
        if not load or arrival > cutoff or weight + load > 19:
            cutoff = max(ready, arrival) + 10
            departure = 50 if 40 <= cutoff < 50 else cutoff
            ready = departure + 22
            trips += 1
            load = 0
        load += weight
        wait += departure - arrival
    yield [trips, departure, wait]

    offers = []
    # Even 11 B alone cost more than a feasible order.
    for a,b,c in product(range(6),range(11),range(4)):
        mass = 12*a + 9*b + 15*c
        feld = 240*a + 360*b + 450*c
        if mass >= 90 and 28*mass <= feld <= 32*mass:
            cost = 13*a + 12*b + 21*c + 7*(b > 0) - 2*b*(b >= 4)
            offers.append((cost,mass,b,a,c))
    cost,mass,b,a,c = min(offers)
    assert cost < 117 and sum(t[:3] == (cost,mass,b) for t in offers) == 1
    yield [a,b,c,cost]

    reviewed = [Fraction(0),Fraction(0)]
    for leak, first, second, sampled in product(range(2), repeat=4):
        n = 200000
        for bit, pct in [(leak,3),(first,90 if leak else 10),(second,80 if leak else 5),(sampled,20)]:
            n *= Fraction(pct if bit else 100-pct,100)
        if first and (second or sampled):
            reviewed[leak] += n
    yield [int(sum(reviewed)), int(6000-reviewed[1]), round(10000*reviewed[1]/sum(reviewed))]

    prices = [1299,2599,895,1207]
    shares = [Fraction(1001*x,5105) for x in (1299,2599,0,1207)]
    discounts = list(map(int,shares))
    for i in sorted(range(4), key=lambda i: -(shares[i] % 1))[:1001-sum(discounts)]:
        discounts[i] += 1
    net = [x-y for x,y in zip(prices,discounts)]
    tax = [(33*x+200)//400 if i != 1 else 0 for i,x in enumerate(net)]
    refund = net[0]+net[3]+tax[0]+tax[3]
    yield [discounts[3],sum(tax),refund,sum(net)+sum(tax)-refund]

    jobs = {1:(5,2,13),2:(2,6,14),3:(4,3,11),4:(3,5,18)}
    def score(order):
        press = bind = late = 0
        for job in order:
            p,b,d = jobs[job]
            press += p
            bind = max(bind,press)+b
            late += max(0,bind-d)
        return late,bind,order
    late,end,order = min(map(score,permutations(jobs)))
    yield [*order,late,end]

    stock = [2]*11 + [5]*9
    rejected = expired = lost = 0
    for day,demand in enumerate([5,4,6,9,3,4,10],1):
        for expiry in {2:[3]*8,3:[6]*12,5:[7]*9,6:[6]*7}.get(day,[]):
            if len(stock) == 20:
                rejected += 1
            else:
                stock.append(expiry)
        stock.sort()
        used = min(demand,len(stock))
        lost += demand-used
        del stock[:used]
        expired += stock.count(day)
        stock = [e for e in stock if e > day]
    yield [rejected,expired,lost,used]

    def routes(out, mid, back, first, second):
        def runs(route):
            start, step, duration = route
            return [(d,d+duration) for d in range(start,140,step)]
        def visit(a,d,closure):
            return any(not set(range(t,t+8)).intersection(closure) for t in range(a,d-7))
        return min((r,-s) for (s,a),(m,b),(d,r) in product(*map(runs,[out,mid,back]))
                   if visit(a,m,first) and visit(b,d,second))
    ca,cb = range(20,32),range(40,48)
    ra = routes((4,12,11),(3,10,7),(1,11,10),ca,cb)
    rb = routes((0,5,16),(5,12,9),(6,15,13),cb,ca)
    yield [ra[0],rb[0],-min(ra,rb)[1]]

    samples = [set(s) for s in combinations(range(10),4) if min(s)<4 and any(4<=i<7 for i in s)]
    p = Fraction(sum(len(s & {0,1,4})==2 for s in samples),len(samples))
    yield [len(samples),p.numerator,p.denominator]

    bills = []
    for moves in product(range(-4,4),repeat=4):
        if sum(moves) or not all(-2 <= sum(moves[:k]) <= 4 for k in (1,2,3)):
            continue
        draws = [load+x+max(0,x) for load,x in zip([5,9,7,4],moves)]
        if 0 <= min(draws) and max(draws) <= 10:
            bills.append((8*max(draws)+sum(p*x for p,x in zip([9,31,24,12],draws)),draws))
    bill,draws = min(bills)
    yield draws+[bill]

    plans = []
    for v in product(range(2),range(3),range(3),range(3),range(4)):
        p,w,l,x,y = v
        if max(14-p-w-x,13-p-l-x,16-p-l-y) <= 12:
            plans.append((8*p+4*w+6*l+3*x+5*y,sum(v),v))
    cost,_,v = min(plans)
    yield [*v,cost]

    solutions = []
    for s,l in product(range(5,37),range(6,37)):
        m = 36-s-l
        values = [8*s+13*m+21*l,8*s+21*l,2*s+4*m+7*l]
        wrong = [i for i,x in enumerate(values) if x != [481,303,159][i]]
        if m > l and len(wrong)==1:
            solutions.append([s,m,l,wrong[0]+1,values[wrong[0]]])
    assert len(solutions)==1
    yield solutions[0]

    volume = 780
    run = 0
    starts,stops,on = [],[],[]
    for i,use in enumerate([60]*12+[25]*14+[90]*14,1):
        if run >= 15 and volume >= 1300:
            stops.append(i)
            run = 0
        if not run and volume <= 500:
            starts.append(i)
        if run or volume <= 500:
            run += 1
            on.append(i)
            volume = min(volume+95,1600)
        volume -= use
    yield [starts[0],stops[0],len(on),volume]

    breaks = set(range(30,40)) | set(range(100,110))
    a = set().union(range(8,39),range(35,58),range(94,122),range(155,180))-breaks
    b = set().union(range(22,47),range(74,105),range(119,164))-breaks
    down = a|b
    runs = sum(t-1 not in down and down.issuperset(range(t,t+20)) for t in down)
    single,both = len(a^b),len(a&b)
    yield [single,both,runs,3*single+8*both+25*runs]

    ballots = ['ABC']*19+['BD']*12+['CBA']*9+['DCA']*7+['DC']*6+['CAB']*5+['B']*4+['A']*3
    ids = {c:i for i,c in enumerate('ABCD',1)}
    eliminated = []
    while True:
        counts = {c:sum(b.startswith(c) for b in ballots) for c in ids}
        best = max(counts,key=counts.get)
        if counts[best]*2 > sum(counts.values()):
            yield eliminated+[ids[best],counts[best],ballots.count('')]
            break
        drop = max(ids,key=lambda c:(-counts[c],c))
        eliminated.append(ids.pop(drop))
        ballots = [b.replace(drop,'') for b in ballots]


# The snippets are fixed local test fixtures, not model-provided text.
_PYTHON = [
    ([3, 2, 1, -1, 2, 4, -1, 1, 2], 'A parts ledger loses backorders during consolidation. Compare the two reconciliation paths.', '''from collections import Counter
stock = Counter(A=4, B=2, C=1)
orders = Counter(A=6, C=1, D=3)
late = Counter(A=3, B=-3, D=2)
x = stock - orders
x += late
y = stock.copy()
y.subtract(orders)
y.update(late)
out = [x['A'], x['D'], y['A'], y['D'], len(x), len(y),
       sum(y.values()), sum((+y).values()), sum((-y).values())]'''),
    ([8, 2, 0, 7, 0, 2, 1, 0, 3, 0], 'A batch report started losing event IDs after group processing was deferred. Trace the saved iterators.', '''from itertools import groupby
rows = [(1,8),(1,5),(2,7),(2,3),(1,2),(3,6),(3,9)]
stream = groupby(rows, key=lambda row: row[0])
k, first = next(stream)
head = next(first)[1]
j, second = next(stream)
a = sum(v for _,v in first)
b = next(second)[1]
rest = list(stream)
out = [head, j, a, b, sum(v for _,v in second), len(rest)]
for key, group in rest:
    out.extend([key, sum(v for _,v in group)])'''),
    ([42, 46, 15, 19, 60, 23, 20], 'A warehouse preview and a sampler disagree on the next record. Neither should be assumed to rewind.', '''from itertools import tee, islice, takewhile
preview, sample = tee(iter(range(10, 31)))
a = list(islice(preview, 1, 9, 3))
b = list(takewhile(lambda n: n < 14, sample))
c = next(sample)
d = next(preview)
e = list(islice(sample, 2, 7, 2))
out = [sum(a), sum(b), c, d, sum(e), next(sample), next(preview)]'''),
    ([1, 0, 1, 3145, 314, 315, 1, 0], 'A finance regression concerns rounding and flags persisting across exact operations. Trace the decimal context.', '''from decimal import Decimal as D, localcontext, Inexact, Rounded, ROUND_HALF_EVEN
with localcontext() as ctx:
    ctx.prec = 4
    ctx.rounding = ROUND_HALF_EVEN
    ctx.clear_flags()
    a = D('2.4500').quantize(D('.01'))
    out = [int(ctx.flags[Rounded]), int(ctx.flags[Inexact])]
    b = D('3.145') + D('0.0004')
    c = b.quantize(D('.01'))
    d = D('3.1454').quantize(D('.01'))
    _ = D('1') + D('1')
    out += [int(ctx.flags[Inexact]), int(b*1000), int(c*100), int(d*100)]
    ctx.clear_flags()
    _ = D('9.999') + D('.001')
    out += [int(ctx.flags[Rounded]), int(ctx.flags[Inexact])]'''),
    ([9, 9, 9, 23, 7, 7, 1, 1], 'A report cache is meant to isolate edits by department. Figure out which buckets actually changed.', '''from copy import copy, deepcopy
base = dict.fromkeys([1, 2], {'ids': [4]})
view = copy(base)
snapshot = deepcopy(base)
view[1]['ids'] += [6]
view[2] = copy(view[2])
view[2]['ids'].append(8)
snapshot[1]['ids'].append(3)
base[2]['ids'] = [9]
view[2]['ids'] += [5]
out = [sum(d[k]['ids']) for d in (base, view, snapshot) for k in (1,2)]
out += [int(view[1] is base[2]), int(snapshot[1] is snapshot[2])]'''),
    ([4, 30, 144, 2, 19, 5, 3, 2], 'A parser reads overlapping item codes, but its cleanup pass seems to remove fewer codes. Compare the matches.', r'''import re
s = 'P12P34P56 Q7P08P90P'
pat = r'P(\d{2})P'
look = list(re.finditer('(?=' + pat + ')', s))
clean, n = re.subn(pat, r'<\1>', s)
parts = re.split(pat, s, maxsplit=2)
out = [len(look), sum(m.start() for m in look), sum(int(m[1]) for m in look),
       n, len(clean), len(parts), len(parts[-1]), clean.count('P')]'''),
    ([5, 14, 3, 12, 1, 8, 9], 'A cleanup hook swallowed a conversion failure. Trace the journal including exception handling and stack order.', '''from contextlib import ExitStack, suppress
out = []
def record(code, consume=False):
    def leave(kind, value, tb):
        out.append(code + (10 if kind is ValueError else 0))
        return consume
    return leave
try:
    with ExitStack() as stack:
        stack.push(record(1))
        stack.enter_context(suppress(ValueError))
        stack.push(record(2))
        stack.callback(record(3, True), None, None, None)
        stack.push(record(4))
        out.append(5)
        int('missing')
        out.append(6)
except ValueError:
    out.append(7)
else:
    out.append(8)
finally:
    out.append(9)'''),
    ([2, 6, 7, 70, 50, 20, 30, 80], 'A sorted shipment index accepts duplicate timestamps. Compare the two insertion policies and the half-open query.', '''from bisect import insort_left, insort_right, bisect_left, bisect_right
rows = [(3,10), (6,20), (6,30), (9,40)]
time = lambda r: r[0]
for row in [(6,50),(4,60),(6,70)]:
    insort_left(rows, row, key=time)
insort_right(rows, (6,80), key=time)
i = bisect_left(rows, 6, key=time)
j = bisect_right(rows, 6, hi=len(rows)-2, key=time)
k = bisect_left(rows, 9, key=time)
out = [i, j, k] + [v for _,v in rows[i:j]] + [sum(v for _,v in rows[j:k])]'''),
    ([2, 7, 5, 0, 4, 4, 7, 17, 5, 0, 0, 0, 6, 2, -1, 0], 'A CSV importer counts physical rows and logical fields differently. The input has no header. Trace DictReader.', r'''import csv, io
source = '1,"red\nfox",5\n\n2,blue,7,8,9\n3,,\n4\n'
r = csv.DictReader(io.StringIO(source), fieldnames=['id','tag','qty'],
                   restkey='extra', restval='-1')
out = []
for row in r:
    out.extend([r.line_num, len(row['tag']), int(row['qty'] or 0),
                sum(map(int, row.get('extra', [])))])'''),
]

_SQL = [
    ([4, 6, 0, 4, 4, 0, 9, 3, 4, 12, 1, 5, 12, 3, 5], 'A running balance jumps on tied days. Compare the implicit window frame, the row frame and the previous peer group.', '''WITH ledger(id,day,amt) AS (
  VALUES (1,2,6),(2,2,-2),(3,4,5),(4,5,-4),(5,5,7)
)
SELECT sum(amt) OVER (ORDER BY day),
       sum(amt) OVER (ORDER BY day,id ROWS BETWEEN 1 PRECEDING AND CURRENT ROW),
       coalesce(sum(amt) OVER (ORDER BY day GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW
                                EXCLUDE GROUP),0)
FROM ledger ORDER BY id;'''),
    ([0, 3, 22, 15, 1], 'An exclusion list contains a missing identifier. Compare counts before deciding which predicate to keep.', '''WITH jobs(id,units) AS (VALUES (1,4),(2,6),(3,9),(NULL,7),(4,2)),
     skip(id) AS (VALUES (2),(2),(NULL))
SELECT count(*) FILTER (WHERE j.id NOT IN (SELECT id FROM skip)),
       count(*) FILTER (WHERE j.id NOT IN (SELECT id FROM skip WHERE id IS NOT NULL)),
       sum(units) FILTER (WHERE NOT EXISTS (SELECT 1 FROM skip s WHERE s.id = j.id)),
       sum(units) FILTER (WHERE NOT EXISTS (SELECT 1 FROM skip s WHERE s.id IS j.id)),
       count(j.id IN (SELECT id FROM skip))
FROM jobs j;'''),
    ([1, 4, 4, 24, 6, 22, 2, 2, 1, 8, 8, 10, 4, 2, 0, 0, 0, 6], 'An order summary inflates both payments and package counts. Determine exactly what the existing report emits.', '''WITH orders(id) AS (VALUES (1),(2),(3),(4)),
     payment(ord,amt) AS (VALUES (1,6),(1,6),(1,3),(2,8),(2,NULL),(3,4)),
     box(ord,weight) AS (VALUES (1,4),(1,7),(2,2),(2,5),(4,3),(4,3))
SELECT o.id,count(*),count(p.amt),coalesce(sum(p.amt),0),
       coalesce(sum(DISTINCT p.amt),0),coalesce(sum(b.weight),0)
FROM orders o LEFT JOIN payment p ON o.id=p.ord
LEFT JOIN box b ON b.ord=o.id AND b.weight>=3
WHERE p.amt IS NULL OR p.amt>=5
GROUP BY o.id ORDER BY o.id;'''),
    ([1, 13, 4, 4, 2, 25, 5, 4, 3, 6, 3, 4], 'An incremental stock import feeds repeated keys to one UPSERT. The version check was intended to block stale adjustments.', '''CREATE TABLE stock(id INTEGER PRIMARY KEY, qty INTEGER, version INTEGER);
INSERT INTO stock VALUES (1,10,2),(2,20,1);
INSERT INTO stock VALUES (1,3,4),(2,-2,1),(1,8,3),(3,7,2),(2,5,5),(3,-1,3)
ON CONFLICT(id) DO UPDATE SET
    qty = stock.qty + excluded.qty,
    version = max(stock.version + 1, excluded.version)
WHERE excluded.version > stock.version;
SELECT id,qty,version,changes() FROM stock ORDER BY id;'''),
    ([4, 1, 6, 2, 5, 2, 11, 2, 6, 4, 46, 3], 'A parts explosion report switched from UNION ALL to UNION. Check which paths survive the new deduplication rule.', '''WITH RECURSIVE
edge(parent,child,n) AS (VALUES (1,2,2),(1,3,3),(2,4,3),(3,4,2),
                               (2,5,4),(3,5,1),(4,6,2),(5,6,2),(1,6,12)),
parts(id,units,depth) AS (
  VALUES (1,1,0)
  UNION
  SELECT e.child,p.units*e.n,p.depth+1 FROM parts p JOIN edge e ON p.id=e.parent
)
SELECT id,count(*),sum(units),max(depth) FROM parts
WHERE id>=4 GROUP BY id ORDER BY id;'''),
]


def _api_check():
    import sqlite3
    for _,_,code in _PYTHON:
        env = {}
        exec(code,env)
        yield env['out']
    for _,_,sql in _SQL:
        db = sqlite3.connect(':memory:')
        try:
            *setup, query = sql.rstrip(';').split(';')
            for statement in setup:
                db.execute(statement)
            yield [x for row in db.execute(query) for x in row]
        finally:
            db.close()


def tasks():
    rows = [dict(category='math', prompt=p, answer=a.copy()) for a,p in _MATH]
    for answer, problem, code in _PYTHON:
        prompt = (f'{problem} Use CPython 3.12 in a fresh interpreter. '
                  'Return the final contents of out as a list of integers in order.\n\n'
                  f'```python\n{code}\n```')
        rows.append(dict(category='api', prompt=prompt, answer=answer.copy()))
    for answer, problem, sql in _SQL:
        prompt = (f'{problem} Use SQLite 3.45 with a fresh empty database. '
                  'Return the final SELECT result flattened into one list of integers, '
                  'row by row in query order, columns left to right.\n\n'
                  f'```sql\n{sql}\n```')
        rows.append(dict(category='api', prompt=prompt, answer=answer.copy()))
    return rows


def verify():
    """Recompute keys from operational models and direct standard-library traces."""
    rows = tasks()
    expected = ['math']*14 + ['api']*14
    if [r['category'] for r in rows] != expected or len({r['prompt'] for r in rows}) != 28:
        raise AssertionError('wrong case count, ordering or duplicate prompt')
    checks = [*_math_check(), *_api_check()]
    for i,(row,actual) in enumerate(zip(rows,checks,strict=True),1):
        key = row['answer']
        if key != actual or not all(type(n) is int for n in key+actual):
            raise AssertionError((i,key,actual))


if __name__ == '__main__':
    verify()
    print('Verified 14 math and 14 API answers.')
