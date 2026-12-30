"""Self-contained programming probes. Only the local oracles below run to build cases."""

from collections import defaultdict, deque
from copy import deepcopy
from functools import lru_cache
from itertools import combinations, product
import json


_specs = []


def probe(description, example, answer, *inputs):
    def register(oracle):
        _specs.append((oracle, description, example, answer, inputs))
        return oracle
    return register


@probe("""Implement solve(readings, modulus, period) for a utility meter. Readings [minute, counter] arrive out of order; the last input at each minute replaces earlier ones. Counter is in [0,modulus). Between consecutive distinct times the consumption is the forward difference modulo modulus (equal means zero). Split that integer across the touched billing periods in proportion to overlapping minutes. For EACH gap independently give each period its floor share, then one extra to periods with largest fractional remainders first, ties earlier, until accounted for. Period k is [k*period,(k+1)*period); times are nonnegative, gaps half-open. Return sorted [k,units] totals including touched zero periods, [] without a gap. At most 1000 periods spanned; use exact arithmetic.""",
       [[[2, 9], [8, 2]], 10, 5], [[0, 2], [1, 1]],
       [[[10, 3], [0, 0], [5, 1], [5, 9]], 10, 5],
       [[[1, 7], [17, 7], [18, 6]], 8, 3],
       [[[6, 1], [6, 2]], 20, 2],
       [[[0, 0], [17, 3], [37, 5]], 10, 4],
       [[[8, 99], [30, 15], [35, 0], [3, 35]], 100, 7],
       [[[0, 7], [1, 4], [2, 9], [3, 8]], 10, 20],
       [[[1, 0], [10, 9007199254740995]], 10**17, 4],
       [[[2, 3], [15, 8], [23, 0], [9, 1]], 12, 3])
def meter(readings, modulus, period):
    points = sorted(dict(readings).items())
    out = defaultdict(int)
    for (s, a), (t, b) in zip(points, points[1:]):
        amount = (b - a) % modulus
        rest = amount
        ranks = []
        for k in range(s // period, (t - 1) // period + 1):
            span = min(t, (k + 1) * period) - max(s, k * period)
            q, r = divmod(amount * span, t - s)
            out[k] += q
            rest -= q
            ranks.append((-r, k))
        for _, k in sorted(ranks)[:rest]:
            out[k] += 1
    return [[k, out[k]] for k in sorted(out)]


@probe("""Implement solve(recipes, stock, orders) for batch manufacturing. recipes maps a product name to [yield, ingredients], with ingredients a dict of units per batch; missing recipes mean raw materials. All counts positive integers (stock may be zero); dependencies acyclic, depth <=30. Start from stock (missing=0) and fulfill [name,quantity] orders sequentially. To supply an item, use available units first, then make the minimum whole batches for the shortage, recursively supplying ingredients, keeping excess output for later use. Buy exact raw shortages only. Return [totalPurchases,finalStock], both dictionaries omitting zeros. Aggregate batches; counts can be large.""",
       [{'box': [3, {'sheet': 2}]}, {'sheet': 1}, [['box', 2]]], [{'sheet': 1}, {'box': 1}],
       [{'x': [2, {'a': 1}], 'y': [1, {'x': 3}]}, {}, [['y', 1], ['x', 1]]],
       [{'x': [3, {'a': 5}], 'y': [2, {'x': 2, 'a': 1}]}, {'x': 1, 'a': 2}, [['y', 3], ['a', 1]]],
       [{'z': [1, {'x': 3, 'y': 1}], 'x': [4, {'a': 2}], 'y': [2, {'x': 2}]}, {}, [['z', 1]]],
       [{}, {'a': 0, 'b': 7}, [['a', 1], ['b', 8], ['a', 2]]],
       [{'x': [3, {'a': 2}]}, {'x': 6, 'a': 2}, [['x', 6]]],
       [{'x': [7, {'a': 2}]}, {'x': 5}, [['x', 10**10], ['x', 14]]],
       [{'x': [5, {'a': 4}], 'a': [3, {'b': 5}]}, {'a': 3}, [['x', 4], ['a', 1], ['x', 2]]],
       [{'kit': [2, {'cap': 3}]}, {'kit': 1, 'cap': 6}, [['kit', 2], ['kit', 2], ['cap', 1]]])
def batches(recipes, stock, orders):
    inv = defaultdict(int, stock)
    buys = defaultdict(int)

    def take(item, n):
        inv[item] -= n
        if inv[item] >= 0:
            return
        if item not in recipes:
            buys[item] -= inv[item]
            inv[item] = 0
            return
        size, parts = recipes[item]
        count = -(inv[item] // size)
        inv[item] += count * size
        for name, qty in parts.items():
            take(name, qty * count)

    for item, n in orders:
        take(item, n)
    return [dict(buys), {k: v for k, v in inv.items() if v}]


@probe("""Implement solve(rides, passes) to minimize a commuter's fares. Rides are [minute,zone,singleCost] in nondecreasing time order (keep input order), at most 80. Each pass type [duration,maxZone,price] can be bought repeatedly just before any ride, starting at that minute t. It covers all rides with zone <= maxZone before t+duration, including the starting ride if eligible. Pay singles for uncovered rides. Only one active pass; it cannot be discarded before expiry, even on a higher-zone ride. Durations and prices are positive integers. Return [minimumCost,purchases], minimizing then number of passes then lexicographic list of [rideIndex,passIndex] purchases (zero-based).""",
       [[[0, 1, 4], [4, 3, 1], [5, 1, 4]], [[6, 1, 5]]], [6, [[0, 0]]],
       [[[0, 1, 3], [5, 1, 3], [10, 1, 3]], [[5, 1, 3], [10, 1, 5]]],
       [[[0, 1, 4], [1, 2, 9], [2, 2, 9]], [[5, 1, 1], [2, 2, 4]]],
       [[[3, 4, 2], [3, 1, 5], [3, 1, 4]], [[1, 1, 4], [1, 1, 4]]],
       [[[2, 1, 2], [3, 2, 2]], [[2, 2, 4]]],
       [[[i, i % 3 + 1, 4] for i in range(24)], [[3, 2, 3], [7, 3, 12], [4, 3, 8]]],
       [[[i, 1, 2] for i in [0, 0, 5, 5, 6]], [[1, 1, 3], [7, 1, 6]]],
       [[[i, 2, 6] for i in range(7)], [[2, 2, 7], [3, 2, 10]]],
       [[[1, 2, 2], [7, 5, 9]], []])
def commuter(rides, passes):
    @lru_cache(None)
    def best(i):
        if i == len(rides):
            return 0, 0, []
        c, n, plan = best(i + 1)
        opts = [(c + rides[i][2], n, plan)]
        for p, (duration, zone, cost) in enumerate(passes):
            j = i
            while j < len(rides) and rides[j][0] < rides[i][0] + duration:
                if rides[j][1] > zone:
                    cost += rides[j][2]
                j += 1
            c, n, plan = best(j)
            opts.append((cost + c, n + 1, [[i, p]] + plan))
        return min(opts)
    c, _, plan = best(0)
    return [c, plan]


@probe("""Implement solve(left, right, tolerance) to reconcile two scanner streams, each up to 100 [timestamp,sku] rows in recorded order (timestamps may go backwards). Match equal SKU with absolute time difference <= tolerance. Return a list of [leftIndex,rightIndex] with both indices strictly increasing, zero-based. Maximize pair count, then minimize sum of absolute time differences, then choose the lexicographically smallest pair list. Skips are free.""",
       [[[2, 'a'], [3, 'a']], [[3, 'a']], 2], [[1, 0]],
       [[[1, 'a'], [1, 'b']], [[1, 'b'], [1, 'a']], 0],
       [[[7, 'x'], [1, 'x'], [3, 'x']], [[2, 'x'], [3, 'x']], 6],
       [[[3, 'x'], [5, 'x']], [[1, 'x'], [3, 'x']], 2],
       [[[3, 'x'], [5, 'x']], [[4, 'x'], [9, 'x']], 1],
       [[[1, 'z']] * 4, [[1, 'z']] * 7, 0],
       [[[1, 'z'], [5, 'y']], [[5, 'z'], [1, 'y']], 3],
       [[[i, 'abc'[i % 3]] for i in range(32)], [[i, 'bac'[i % 3]] for i in range(30)], 2],
       [[[9, 'b'], [4, 'a'], [8, 'b'], [2, 'c']], [[4, 'a'], [9, 'b'], [0, 'c']], 2])
def reconcile(left, right, tolerance):
    @lru_cache(None)
    def best(i, j):
        if i == len(left) or j == len(right):
            return 0, 0, []
        opts = [best(i + 1, j), best(i, j + 1)]
        gap = abs(left[i][0] - right[j][0])
        if left[i][1] == right[j][1] and gap <= tolerance:
            n, cost, pairs = best(i + 1, j + 1)
            opts.append((n - 1, cost + gap, [[i, j]] + pairs))
        return min(opts)
    return best(0, 0)[2]


def neighbors(r, c):
    return [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]


@probe("""Implement solve(heights) to label drainage basins in a nonempty rectangular integer grid up to 25x25. A plateau is a maximal orthogonally connected equal-height region. Each plateau routes all water to ONE strictly lower orthogonally adjacent cell anywhere on its perimeter: minimize destination (height,row,column), ignoring off-grid. With no lower neighbor the plateau is a sink represented by its lexicographically first cell. Each cell contributes one unit. Return [sinkRow,sinkColumn,totalUnitsReachingSink] for each sink, sorted by row then column, coordinates zero-based.""",
       [[[0, 2, 2, 0]]], [[0, 0, 3], [0, 3, 1]],
       [[[1, 2], [2, 1]]],
       [[[3, 3, 2], [1, 3, 0], [3, 3, 2]]],
       [[[2, 2, 2], [2, -1, 2], [2, 2, 2]]],
       [[[1, 2, 3, 4, 3, 2, 1], [1, 9, 9, 9, 9, 9, 1]]],
       [[[1, 1, 3], [3, 3, 0], [0, 1, 0]]],
       [[[4], [3], [3], [2], [3], [0]]],
       [[[2, 1, 2], [1, 2, 1], [2, 1, 2]]],
       [[[(i * 3 + j * j) % 5 for j in range(8)] for i in range(6)]])
def drainage(heights):
    grid = {(r, c): h for r, row in enumerate(heights) for c, h in enumerate(row)}
    sink = {}
    totals = defaultdict(int)
    for start in sorted(grid, key=grid.get):
        if start in sink:
            continue
        todo = [start]
        region = {start}
        lower = []
        for cell in todo:
            for p in neighbors(*cell):
                if p not in grid or p in region:
                    continue
                if grid[p] < grid[start]:
                    lower.append((grid[p], p))
                elif grid[p] == grid[start]:
                    region.add(p)
                    todo.append(p)
        dest = sink[min(lower)[1]] if lower else min(region)
        totals[dest] += len(region)
        sink.update(dict.fromkeys(region, dest))
    return [[r, c, totals[r, c]] for r, c in sorted(totals)]


@probe("""Implement solve(text, edits, cursors) for a plain-text editor. Edits [start,end,replacement] target original half-open ranges (0 <= start < end <= len(text)), possibly deleting with ''. In input priority order accept an edit unless it overlaps a previously accepted range; touching is fine. Apply accepted edits simultaneously. Each cursor [offset,bias] is an original gap position 0..len(text). For EACH accepted edit ending at or before offset add its length change; if offset lies in an accepted [start,end), instead of its original base offset use that start plus replacement length for bias 'R', or just start for 'L', still adding the preceding changes. Return [newText,remappedOffsets,rejectedEditIndices] in original input orders (zero-based).""",
       ['abcd', [[1, 3, 'X']], [[1, 'R'], [2, 'L'], [4, 'L']]], ['aXd', [2, 1, 3], []],
       ['abcdef', [[2, 4, ''], [0, 2, 'ABCD'], [4, 6, 'x']], [[i, 'R'] for i in range(7)]],
       ['abcdef', [[1, 3, 'x'], [2, 5, 'y'], [3, 6, 'z']], [[3, 'L'], [3, 'R']]],
       ['cat', [[0, 3, ''], [0, 3, 'dog']], [[0, 'R'], [3, 'L']]],
       ['abcdefgh', [[4, 7, '12'], [2, 5, 'a'], [1, 4, 'zzz'], [0, 8, '']], [[6, 'R'], [5, 'L'], [8, 'R']]],
       ['012345', [[2, 3, 'pp'], [0, 1, ''], [3, 4, 'qqq']], [[i, 'L'] for i in range(7)]],
       ['hello', [[1, 2, 'e'], [1, 2, 'x'], [2, 4, '']], [[2, 'R'], [5, 'L']]],
       ['report', [[5, 6, 'X'], [0, 6, 'Y'], [0, 5, 'Z']], []],
       ['index', [[1, 4, 'longer']], [[i, b] for i in range(6) for b in 'LR']])
def edit_map(text, edits, cursors):
    keep, lost = [], []
    for i, (a, b, word) in enumerate(edits):
        if any(a < y and x < b for x, y, _ in keep):
            lost.append(i)
        else:
            keep.append((a, b, word))
    pos = [p for p, _ in cursors]
    for a, b, word in sorted(keep, reverse=True):
        text = text[:a] + word + text[b:]
        for i, (p, bias) in enumerate(cursors):
            if p >= b:
                pos[i] += len(word) - (b - a)
            elif p >= a:
                pos[i] = a + (len(word) if bias == 'R' else 0)
    return [text, pos, lost]


@probe("""Implement solve(requests, window, personal, globalCap) for an email dispatcher. Each [earliest,user,deadline] needs one send at an integer time in its inclusive range. Process requests in input priority order, reserving the earliest feasible time or rejecting (-1), never moving earlier reservations. In ANY window of 'window' consecutive integer timestamps, at most personal sends per user and globalCap overall are allowed, counting duplicates. Future reservations matter too. Return the times in input order. At most 40 requests, positive caps and window, times 0..10^12.""",
       [[[5, 'a', 5], [3, 'a', 10]], 4, 1, 3], [5, 9],
       [[[0, 'a', 12]] * 5, 4, 2, 3],
       [[[5, 'x', 5], [10, 'x', 10], [0, 'x', 10]], 5, 1, 1],
       [[[6, 'a', 6], [8, 'b', 8], [4, 'c', 15]], 5, 2, 2],
       [[[9, 'a', 9], [1, 'a', 1], [2, 'b', 20], [2, 'a', 20]], 8, 1, 2],
       [[[0, 'a', 10**12]] * 6, 10**11, 1, 1],
       [[[0, u, 2] for u in 'aaabbcca'], 1, 1, 2],
       [[[i, 'abc'[i % 3], i + 15] for i in range(20, -1, -1)], 6, 2, 4],
       [[[4, 'a', 4], [5, 'a', 5], [0, 'a', 3], [1, 'b', 20]], 5, 2, 2])
def dispatch(requests, window, personal, globalCap):
    booked = []
    out = []

    def ok(times, cap):
        times.sort()
        return all(y - x >= window for x, y in zip(times, times[cap:]))

    for start, user, end in requests:
        times = [t for t, _ in booked]
        mine = [t for t, u in booked if u == user]
        # A blocking group ceases to bind only at its first time + window.
        for t in sorted({start} | {x + window for x in times if start < x + window <= end}):
            if ok(times + [t], globalCap) and ok(mine + [t], personal):
                booked.append((t, user))
                out.append(t)
                break
        else:
            out.append(-1)
    return out


@probe("""Implement solve(rows, groups) for a small theater. Each string row uses '.' free and '#' unavailable. Each positive group size needs contiguous free seats in one row. Allocate any subset simultaneously, no overlapping, no spacing required. Maximize total people seated, then minimize number of final isolated free seats (both immediate horizontal neighbors unavailable, occupied or out of row), then minimize lexicographically the list of [row,startColumn] in group order, zero-based, treating unseated as larger than any seat. Return that list using [-1,-1] for unseated. At most 18 seats total and 6 groups.""",
       [['.....'], [2, 2]], [[0, 0], [0, 2]],
       [['...#..'], [2]],
       [['....', '...'], [3, 2, 2]],
       [['.#..', '#.#.'], [2, 3, 1]],
       [['.....'], [2, 4, 1]],
       [['#.#', '...'], [1, 1, 2]],
       [['..#..', '....'], [3, 2, 3, 1]],
       [['##', '#.'], [2, 4]],
       [['......', '..#..'], [2, 2, 1, 3, 2]])
def seats(rows, groups):
    free = frozenset((r, c) for r, row in enumerate(rows) for c, s in enumerate(row) if s == '.')
    skip = [len(rows), 0]

    @lru_cache(None)
    def best(i, space):
        if i == len(groups):
            singles = sum(not ({(r, c - 1), (r, c + 1)} & space) for r, c in space)
            return len(space), singles, []
        a, b, plan = best(i + 1, space)
        choices = [(a, b, [skip] + plan)]
        for r, c in space:
            block = {(r, c + j) for j in range(groups[i])}
            if block <= space:
                a, b, plan = best(i + 1, space - block)
                choices.append((a, b, [[r, c]] + plan))
        return min(choices)
    return [p if p != skip else [-1, -1] for p in best(0, free)[2]]


@probe("""Implement solve(lines, capacity, overhead) for a report printer. Each [height,section] is an indivisible line in given order. Partition into nonempty consecutive pages of height <= capacity. Within each page add overhead for the first line and every change of section, even if a section continues across pages. A page break between lines of the same section incurs ONE penalty if the trailing run of that section on the left page OR its leading run on the right page has only one line. Minimize page count first, then total penalty, then sum of squared unused heights (including last page), then lexicographic list of cumulative line counts through each page. Return this list (including total), or [] if impossible. 1..35 lines; positive integer heights and capacity, nonnegative overhead.""",
       [[[1, 'a']] * 4, 4, 1], [2, 4],
       [[[1, 'b']] * 7, 3, 0],
       [[[1, 'a'], [2, 'b'], [1, 'b'], [1, 'b'], [1, 'b']], 5, 1],
       [[[4, 'a'], [1, 'b']], 5, 2],
       [[[1, s] for s in 'abababa'], 7, 1],
       [[[2, s] for s in 'aaabbbaaa'], 9, 1],
       [[[h, 'z'] for h in [1, 1, 3, 2, 1, 1, 4]], 6, 1],
       [[[1, s] for s in 'abbbbcdddddaaa'], 5, 1],
       [[[1 + i % 3, 'abc'[(i // 5) % 3]] for i in range(30)], 10, 1])
def pagination(lines, capacity, overhead):
    labels = [s for _, s in lines]

    @lru_cache(None)
    def best(i, short):
        if i == len(lines):
            return 0, 0, 0, []
        opts = []
        room = capacity
        for j in range(i + 1, len(lines) + 1):
            room -= lines[j - 1][0]
            if j == i + 1 or labels[j - 1] != labels[j - 2]:
                room -= overhead
            if room < 0:
                break
            lead = j == i + 1 or labels[i + 1] != labels[i]
            tail = j == i + 1 or labels[j - 1] != labels[j - 2]
            penalty = bool(i and labels[i - 1] == labels[i] and (lead or short))
            rest = best(j, tail)
            if rest:
                n, p, w, plan = rest
                opts.append((n + 1, p + penalty, w + room**2, [j] + plan))
        return min(opts, default=None)
    ans = best(0, False)
    return ans[-1] if ans else []


@probe('''Implement solve(data, columns) to recover rows from a text export. data is a list of physical lines (no newline characters), joined by a single newline with no extra terminator. Empty list means no records. A comma separates fields. A field starting with a double quote is quoted: commas and newlines inside are literal, consecutive doubled quotes inside decode to one quote, and a closing quote must be followed by comma, line end or input end. Unquoted fields may not contain quotes. No trimming; empty fields count (a blank line is one empty field). Outside quotes each physical line end finishes the record. On syntax error reject the whole current record, skipping the rest of the offending physical line, then restart fresh on the next physical line. Unclosed quotes at EOF reject the pending record. Also reject complete records not having exactly columns fields. Return [validRows,rejectedStartLines], both in order, lines numbered from 1.''',
       [['a,"b,c"', 'bad'], 2], [[['a', 'b,c']], [2]],
       [['"a', 'b",c', 'x,y'], 2],
       [['"a""b",', '"",z', ','], 2],
       [['"x', 'y"z,"', 'a,b', '"u'], 2],
       [['', 'x"q', '"a" ', '""""'], 1],
       [['a,,', ',b,c,', ',,"d"'], 3],
       [['"', '', '",', '', 'b,"c', 'd'], 2],
       [['a,"b""', '"', 'x,z', 'a,"b"""'], 2],
       [['  a, b', ' "q",r', 'a,"b",c', 'a,b'], 2])
def export_rows(data, columns):
    rows, errors = [], []
    start = 1
    fields = []
    buf = ''
    quoted = False
    for line_no, line in enumerate(data, 1):
        i = 0
        bad = False
        while True:
            if not quoted and line[i:i+1] == '"':
                quoted = True
                i += 1
            if quoted:
                while True:
                    j = line.find('"', i)
                    if j < 0:
                        buf += line[i:] + '\n'
                        break
                    buf += line[i:j]
                    i = j + 1
                    if line[i:i+1] != '"':
                        quoted = False
                        break
                    buf += '"'
                    i += 1
                if quoted:
                    break
                if i < len(line) and line[i] != ',':
                    bad = True
                    break
            else:
                j = line.find(',', i)
                if j < 0:
                    j = len(line)
                buf = line[i:j]
                if '"' in buf:
                    bad = True
                    break
                i = j
            fields.append(buf)
            buf = ''
            if i == len(line):
                break
            i += 1
        if not quoted:
            if bad or len(fields) != columns:
                errors.append(start)
            else:
                rows.append(fields)
            start, fields, buf = line_no + 1, [], ''
    if quoted:
        errors.append(start)
    return [rows, errors]


@probe("""Implement solve(trips, origin, target, start, buffer) for timetable routing. Unsorted directed trips [from,to,depart,arrive,line] have integer times depart < arrive. Initially board at origin at or after start. To board another trip at your arrival stop, wait at least buffer minutes if changing line, zero otherwise; waiting longer is allowed. Return the zero-based trip index list minimizing arrival time at target, then line changes, then number of trips, then lexicographic indices. Return [] if unreachable or already there. Up to 80 trips; buffer nonnegative.""",
       [[['A','B',0,3,'x'], ['B','C',3,4,'x'], ['A','C',1,5,'y']], 'A','C',0,2], [0, 1],
       [[['B','C',5,6,'y'], ['A','B',0,4,'x'], ['A','B',2,5,'y']], 'A','C',0,2],
       [[['a','b',1,2,'x'], ['b','c',3,4,'z'], ['a','c',0,5,'x']], 'a','c',1,2],
       [[['a','b',1,2,'x'], ['b','c',4,5,'z'], ['a','c',0,6,'x']], 'a','c',1,2],
       [[['a','b',0,2,'x'], ['a','b',0,1,'x'], ['b','c',2,3,'x']], 'a','c',0,0],
       [[['a','b',0,1,'x'], ['b','c',1,4,'x'], ['a','c',1,4,'y']], 'a','c',0,0],
       [[['a','b',0,1,'x'], ['b','a',1,2,'y'], ['a','c',3,5,'y']], 'a','a',0,0],
       [[['a','b',0,1,'x'], ['b','d',3,5,'y'], ['a','c',1,2,'k'], ['c','b',2,3,'k'], ['b','d',3,5,'k']], 'a','d',0,1],
       [[[str(i),str(i+1),i,i+1,s] for i in range(20) for s in 'ab'], '0','20',0,0])
def transit(trips, origin, target, start, buffer):
    if origin == target:
        return []
    paths = {}
    results = []
    for i in sorted(range(len(trips)), key=lambda i: trips[i][2]):
        a, b, dep, arr, line = trips[i]
        opts = [(0, 1, [i])] if a == origin and dep >= start else []
        for j, (changes, n, ids) in paths.items():
            _, stop, _, t, old = trips[j]
            switch = old != line
            if stop == a and t + switch * buffer <= dep:
                opts.append((changes + switch, n + 1, ids + [i]))
        if opts:
            paths[i] = min(opts)
            if b == target:
                results.append((arr, paths[i]))
    return min(results)[1][2] if results else []


@probe("""Implement solve(requests, capacity, fresh, stale, latency) for a cache with background refresh. Process [time,key] requests in nondecreasing integer time, preserving ties. Initially empty. A cached value installed at s is fresh until s+fresh (exclusive), then stale until s+fresh+stale (exclusive), then gone. For each request return 'hit' for fresh, 'stale' for stale (serve it and launch a refresh unless pending), 'wait' for absent with pending load, or 'miss' for absent without pending (launch load). Every launch completes exactly latency later even after expiration or eviction, installing fresh data. Before each request process all due completions chronologically, ties in launch order. Purge expired data before every completion and request. Completion and serving hit/stale move key to most recently used; evict least recently used if over capacity after installation. No other recency changes. Return [listOfStatuses,keysLeastToMostRecent] immediately after last request, no further completions. Parameters positive except stale may be zero.""",
       [[[0,'a'],[1,'a'],[2,'a'],[4,'a']], 1,2,1,2], [['miss','wait','hit','stale'],['a']],
       [[[0,'a'],[0,'b'],[1,'a'],[2,'b']], 1,2,0,1],
       [[[0,'a'],[3,'a'],[4,'a'],[5,'a'],[6,'a']], 2,1,1,2],
       [[[0,'a'],[1,'b'],[2,'a'],[2,'c'],[3,'a'],[4,'b']], 2,5,1,1],
       [[[0,'x'],[4,'x'],[4,'x'],[5,'x'],[6,'x'],[7,'x']], 1,1,2,3],
       [[[0,'a'],[1,'b'],[3,'a'],[3,'b'],[9,'b']], 2,1,0,2],
       [[[0,'a'],[1,'b'],[3,'a'],[4,'a'],[5,'b']], 1,1,8,2],
       [[[0,'x'],[0,'y'],[0,'x'],[0,'z']], 3,2,2,2],
       [[[0,'a'],[2,'b'],[3,'a'],[4,'a'],[5,'a']], 1,1,9,2],
       [[[i, 'abcba'[i % 5]] for i in range(20)], 2,1,3,2])
def refresh(requests, capacity, fresh, stale, latency):
    loads = deque()
    cache = {}
    out = []

    def purge(t):
        for k in list(cache):
            if cache[k] + fresh + stale <= t:
                del cache[k]

    for t, key in requests:
        while loads and loads[0][0] <= t:
            s, k = loads.popleft()
            purge(s)
            cache.pop(k, None)
            cache[k] = s
            if len(cache) > capacity:
                del cache[next(iter(cache))]
        purge(t)
        busy = any(k == key for _, k in loads)
        if key in cache:
            cache[key] = cache.pop(key)
            status = 'hit' if t < cache[key] + fresh else 'stale'
        else:
            status = 'wait' if busy else 'miss'
        out.append(status)
        if not busy and status != 'hit':
            loads.append((t + latency, key))
    return [out, list(cache)]


@probe("""Implement solve(events) to audit promotional wallet credits. Events [time,kind,id,amount] in chronological order, ties in input order. For kind 'grant', id is instead an exclusive expiry time greater than time; record a new credit lot. For 'pay', id is a unique payment name. Spend available credits earliest expiry first, ties oldest grant first, then charge cash for the shortage. For 'refund', id names an earlier payment: undo amount units of that payment in reverse funding order (cash first, then lots in reverse draw order), continuing from prior partial refunds. Cash refunds reduce net cash paid. Restored credits retain their original expiry; expired portions are forfeited immediately. Refunds never exceed remaining payment. Return [netCashPaid,liveCreditBalance,cumulativeExpiredCredits] after EVERY event as a list of triples. Expire unspent credits before processing events at their expiry or later. All amounts positive integers.""",
       [[[0,'grant',3,5],[1,'pay','a',7],[3,'refund','a',3]]], [[0,5,0],[2,0,0],[0,0,1]],
       [[[1,'grant',8,4],[2,'grant',5,3],[3,'pay','p',5],[5,'refund','p',4]]],
       [[[0,'grant',1,4],[1,'pay','x',2],[1,'refund','x',2]]],
       [[[0,'pay','a',5],[1,'grant',2,3],[1,'refund','a',2],[2,'refund','a',3]]],
       [[[1,'grant',4,6],[1,'pay','x',6],[2,'refund','x',3],[3,'pay','y',5],[4,'refund','x',3],[5,'refund','y',5]]],
       [[[0,'grant',5,2],[1,'grant',4,3],[2,'pay','a',9],[3,'refund','a',3],[4,'refund','a',4],[5,'refund','a',1]]],
       [[[0,'grant',4,9],[0,'grant',4,8],[0,'pay','x',10],[2,'refund','x',9],[4,'grant',5,2]]],
       [[[1,'grant',7,2],[2,'grant',5,4],[3,'pay','a',3],[4,'pay','b',4],[5,'refund','a',3],[6,'refund','b',3]]],
       [[[1,'grant',3,10**10],[2,'pay','p',10**10+1],[3,'refund','p',10**10]]])
def wallet(events):
    lots, history, out = [], {}, []
    cash = expired = 0
    for t, kind, name, n in events:
        for lot in lots:
            if lot[0] <= t:
                expired += lot[1]
                lot[1] = 0
        if kind == 'grant':
            lots.append([name, n])
        elif kind == 'pay':
            history[name] = []
            for lot in sorted(lots, key=lambda lot: lot[0]):
                used = min(n, lot[1])
                if used:
                    history[name].append([lot, used])
                    lot[1] -= used
                    n -= used
            if n:
                history[name].append([None, n])
                cash += n
        else:
            while n:
                lot, used = history[name].pop()
                restored = min(n, used)
                if lot is None:
                    cash -= restored
                elif lot[0] <= t:
                    expired += restored
                else:
                    lot[1] += restored
                if used > restored:
                    history[name].append([lot, used - restored])
                n -= restored
        out.append([cash, sum(q for _, q in lots), expired])
    return out


@probe("""Implement solve(jobs, workers) for a build queue. Jobs indexed from 0 are [release,duration,priority,tool,dependencies]. Dependencies are job indices, possibly cyclic. Each job needs one numbered worker (0..workers-1) and exclusive use of its named tool for its full positive duration; empty tool name needs no tool. Starting at integer time 0, on every release or finish first process all simultaneous finishes, then repeatedly assign the highest priority eligible job (tie lowest index) to the lowest idle worker until no more possible. Eligible means released, not started, dependencies finished and tool available. No preemption. Return [startTime,worker] per job in input order, [-1,-1] for permanently blocked. Up to 80 jobs, release 0..10^12, workers positive.""",
       [[[0,3,1,'x',[]],[1,1,9,'x',[]],[1,2,2,'',[]]],2], [[0,0],[3,0],[1,1]],
       [[[0,4,1,'',[]],[0,4,2,'',[]],[4,1,8,'',[0,1]],[4,3,9,'',[]]],2],
       [[[0,3,2,'a',[]],[0,1,1,'a',[]],[0,2,0,'b',[]],[2,4,8,'a',[2]]],2],
       [[[0,1,1,'',[1]],[0,2,2,'',[0]],[0,1,4,'',[1]],[10,1,2,'',[]]],1],
       [[[2,1,0,'',[0]],[10**12,3,1,'',[]],[0,5,9,'',[1]]],2],
       [[[i,4,i,'',[]] for i in range(10)],1],
       [[[0,1,1,'xy'[i%2],[]] for i in range(8)],4],
       [[[1,3,5,'a',[2]],[0,2,3,'b',[]],[0,2,2,'a',[]],[2,4,8,'b',[1,2]]],2],
       [[[0,2,0,'',[]],[1,3,8,'',[]],[2,4,9,'',[0]],[3,1,0,'',[1]]],1])
def build(jobs, workers):
    todo = set(range(len(jobs)))
    out = [[-1, -1] for _ in jobs]
    ends = {}
    events = {j[0] for j in jobs}
    while events:
        t = min(events)
        events.remove(t)
        active = {i for i in ends if ends[i] > t}
        tools = {jobs[i][3] for i in active}
        idle = set(range(workers)) - {out[i][1] for i in active}
        for i in sorted(todo, key=lambda i: (-jobs[i][2], i)):
            release, d, _, tool, deps = jobs[i]
            if not idle or release > t or (tool and tool in tools):
                continue
            if not all(j in ends and ends[j] <= t for j in deps):
                continue
            w = min(idle)
            out[i] = [t, w]
            ends[i] = t + d
            events.add(t + d)
            idle.remove(w)
            tools.add(tool)
            todo.remove(i)
    return out


@probe("""Implement solve(image) for inspection of printed seals. A rectangular grid of strings uses '#' ink and '.' paper. Ink blobs connect in 8 directions; paper regions connect only orthogonally. A hole is a paper region not touching any border. For EACH ink blob return [inkCellCount,perimeter,adjacentHoleCount,totalAdjacentHoleArea]. Perimeter counts all exposed unit sides, including image edges and hole sides. Count a hole once for each blob sharing a side with it, even if that includes an island inside the hole. Sort blobs by their earliest ink cell in row-major order. Grid up to 50x50.""",
       [['###','#.#','###']], [[8,16,1,1]],
       [['.#.','#.#','.#.']],
       [['#####','#...#','#.#.#','#...#','#####']],
       [['##.##','#.#.#','#####']],
       [['.#..#','..#..','...##','#....']],
       [['.....','.....']],
       [['#######','#.#.#.#','#######']],
       [['#####','#...#','#.###','#...#','##.##']],
       [['###..###','#.#..#.#','###..###']])
def seals(image):
    grid = {(r,c): x for r, row in enumerate(image) for c, x in enumerate(row)}
    seen, holes, blobs = set(), {}, []
    for p, x in grid.items():
        if p in seen:
            continue
        todo = [p]
        seen.add(p)
        edge = False
        for r, c in todo:
            adj = neighbors(r, c)
            if x == '#':
                adj += [(r+i,c+j) for i,j in product((-1,1), repeat=2)]
            for q in adj:
                if q not in grid:
                    edge = True
                elif q not in seen and grid[q] == x:
                    todo.append(q)
                    seen.add(q)
        if x == '#':
            blobs.append(todo)
        elif not edge:
            holes.update(dict.fromkeys(todo, (p, len(todo))))
    result = []
    for blob in blobs:
        sides = [q for p in blob for q in neighbors(*p) if grid.get(q) != '#']
        contact = {holes[q] for q in sides if q in holes}
        result.append([len(blob), len(sides), len(contact), sum(n for _, n in contact)])
    return result


@probe("""Implement solve(sizes, snapshots, pinned, need) for backup retention. sizes maps chunk names to positive byte counts. Snapshots oldest first are [loss,chunkNames] with nonnegative integer deletion loss. Chunks are deduplicated even within a snapshot. A stored chunk frees space only when ALL snapshots referencing it are deleted. Unreferenced chunks do not count. Delete a subset of snapshots excluding pinned indices to free at least need bytes. Minimize total loss, then number deleted, then excess bytes freed, then lexicographic sorted list of deleted indices (zero-based). Return [indices,bytesFreed], or [] if impossible. At most 15 snapshots; need nonnegative.""",
       [{'a':4,'b':2}, [[1,['a']],[2,['a','b']]], [], 3], [[0,1],6],
       [{'a':5,'b':2,'c':4}, [[0,['a','b']],[1,['a']],[1,['c']]], [1], 5],
       [{'x':4,'y':3}, [[1,['x','x']],[1,['y']]], [], 3],
       [{'a':3,'b':4,'c':8}, [[1,['a']],[1,['b']],[2,['c']]], [], 7],
       [{'a':3,'b':3}, [[1,['b']],[1,['a']]], [], 3],
       [{'a':3,'unused':50}, [[0,['a']],[1,['a']]], [0], 1],
       [{'a':5}, [[0,['a']],[0,[]]], [], 0],
       [{'a':3,'b':9,'c':4}, [[0,['a','c']],[0,['b','c']],[1,['b']],[2,['a']]], [], 10],
       [{str(i):i+2 for i in range(10)}, [[i%3,[str(i),str((i+1)%10)]] for i in range(10)], [3], 25])
def retention(sizes, snapshots, pinned, need):
    eligible = sorted(set(range(len(snapshots))) - set(pinned))
    owners = defaultdict(set)
    for i, (_, chunks) in enumerate(snapshots):
        for k in chunks:
            owners[k].add(i)
    best = None
    for n in range(len(eligible) + 1):
        for ids in combinations(eligible, n):
            removed = set(ids)
            freed = sum(sizes[k] for k, refs in owners.items() if refs <= removed)
            if freed >= need:
                score = (sum(snapshots[i][0] for i in ids), n, freed, ids)
                if best is None or score < best:
                    best = score
    return [list(best[3]), best[2]] if best else []


@probe("""Implement solve(profiles, target) to resolve configuration inheritance. profiles maps names to [parentNames,localSettings], where settings map keys to strings or null (explicit deletion). Parent graph acyclic with <=60 profiles; all names referenced exist. Consider only target and all its transitive parents. Independently for each key, collect profiles explicitly defining it (including deletions); discard a definition if another defining profile has it as a direct or indirect parent. If remaining definitions agree, use the value (omit if null); otherwise omit and report conflict. Return [effectiveSettings,conflicts], conflicts a list of [key,sortedRemainingDefinerNames] sorted by key; use ordinary case-sensitive string order. Parent order irrelevant.""",
       [{'a':[[],{'x':'1'}], 'b':[[],{'x':'2'}], 'c':[['b','a'],{'y':'ok'}]},'c'], [{'y':'ok'},[['x',['a','b']]]],
       [{'a':[[],{'x':'1'}],'b':[['a'],{'x':None}],'t':[['a','b'],{}]},'t'],
       [{'a':[[],{'k':'0'}],'b':[['a'],{}],'c':[['a'],{'k':'1'}],'t':[['b','c'],{}]},'t'],
       [{'a':[[],{'k':'1'}],'b':[[],{'k':'1'}],'c':[[],{'k':None}],'t':[['a','c','b'],{}]},'t'],
       [{'a':[[],{'z':None,'x':'2'}],'b':[[],{'z':'','x':None}],'t':[['b','a'],{}]},'t'],
       [{'a':[[],{'k':'1','q':'a'}],'b':[[],{'k':'2'}],'t':[['a','b'],{'k':None}],'u':[['t'],{'q':'b'}]},'t'],
       [{'a':[[],{'z':'v'}],'b':[['a'],{}],'c':[['b'],{'z':'x'}],'t':[['a','c'],{}]},'t'],
       [{'a':[[],{'k':'1'}],'b':[[],{'k':'2'}],'m':[['a','b'],{}],'t':[['m'],{}]},'t'],
       [{'a':[[],{'k':None}],'b':[[],{'k':None}],'t':[['a','b'],{'j':''}]},'t'])
def config(profiles, target):
    @lru_cache(None)
    def ancestors(name):
        parents = profiles[name][0]
        return set(parents).union(*(ancestors(p) for p in parents))

    defines = defaultdict(set)
    for p in ancestors(target) | {target}:
        for k in profiles[p][1]:
            defines[k].add(p)
    settings, conflicts = {}, []
    for k, names in sorted(defines.items()):
        live = names.difference(*(ancestors(p) for p in names))
        values = {profiles[p][1][k] for p in live}
        if len(values) > 1:
            conflicts.append([k, sorted(live)])
        elif None not in values:
            settings[k] = values.pop()
    return [settings, conflicts]


@probe("""Implement solve(intervals, quorum, bridge, minimum) to merge monitoring alerts. Unsorted rows [sensor,start,end] mean that sensor reports a problem throughout [start,end), integer times 0 <= start < end <= 10^12. Duplicate or overlapping reports from the same sensor count only once. Find maximal continuous spans with at least quorum distinct sensors reporting. Merge successive spans across gaps of length <= bridge, transitively. Then drop merged incidents with less than minimum total time actually meeting quorum (exclude gaps). For each survivor return [start,end,timeMeetingQuorum,peakDistinctCount,firstTimeAtPeak] in chronological order as a list. Up to 200 intervals; positive quorum and minimum, bridge >=0.""",
       [[['a',0,5],['b',2,7],['c',6,8]],2,1,3], [[2,7,4,2,2]],
       [[['a',0,5],['a',1,7],['b',5,8]],2,0,1],
       [[['a',0,3],['b',3,6],['c',1,5]],2,0,1],
       [[['a',0,2],['b',4,6],['c',8,10]],1,2,7],
       [[['a',0,2],['b',4,6],['c',8,10]],1,2,6],
       [[['a',0,10**12],['b',1,9],['c',8,10],['b',9,12],['d',60,90]],2,3,5],
       [[['x',8,12],['y',1,9],['x',2,6],['z',8,10],['z',8,10]],2,2,4],
       [[['a',1,2],['a',2,5],['a',4,7],['b',7,10]],2,1,1],
       [[['abcd'[i%4],i*2,i*2+3+i%8] for i in reversed(range(30))],3,1,2])
def incidents(intervals, quorum, bridge, minimum):
    points = sorted({x for _, s, e in intervals for x in (s, e)})
    out = []
    for a, b in zip(points, points[1:]):
        n = len({key for key, s, e in intervals if s <= a < e})
        if n < quorum:
            continue
        if not out or a - out[-1][1] > bridge:
            out.append([a, b, b - a, n, a])
        else:
            row = out[-1]
            row[1] = b
            row[2] += b - a
            if n > row[3]:
                row[3:] = [n, a]
    return [r for r in out if r[2] >= minimum]


@probe("""Implement solve(catalog, required) for a software release planner. catalog maps each package name to a list of versions numbered 1..N in ascending order. Each version is a list of constraints [name,minVersion,maxVersion] requiring installation of that package within the inclusive integer range. required is the initial list of such constraints. Install exactly the packages reachable from initial requirements via selected versions, one version per package. Cycles allowed if consistent. Return a dict of installed versions or null if impossible. Prefer the lexicographically LARGEST vector of versions in sorted catalog name order, treating absent as 0. All referenced packages exist; ranges may exceed availability. At most 7 packages with 1..4 versions each.""",
       [{'a':[[],[['b',1,1]]],'b':[[],[]]},[['a',1,2]]], {'a':2,'b':1},
       [{'a':[[['b',1,2]]],'b':[[['a',1,1]],[['a',2,2]]]},[['a',1,1]]],
       [{'a':[[],[]],'z':[[['a',2,2]],[]]},[['z',1,2]]],
       [{'a':[[],[]],'z':[[['a',2,2]],[['a',1,1]]]},[['z',1,2]]],
       [{'x':[[],[]],'y':[[['x',2,3]]]},[['x',1,1],['y',1,1]]],
       [{'a':[[['a',2,2]],[['a',1,1]]]},[['a',1,2]]],
       [{'a':[[['b',1,1]]],'b':[[['a',1,1]]],'c':[[]]},[['c',1,4]]],
       [{'ui':[[['lib',1,3]],[['lib',3,4]]],'lib':[[],[],[]],'api':[[['lib',1,2]]]},[['api',1,1],['ui',1,2]]],
       [{'a':[[],[],[]],'b':[[['a',1,2]]],'c':[[['b',1,1]]]},[['a',2,3],['a',1,2],['c',1,1]]])
def releases(catalog, required):
    names = sorted(catalog)
    for vec in product(*(range(len(catalog[k]), -1, -1) for k in names)):
        versions = dict(zip(names, vec))
        queue = list(required)
        found = {}
        for key, lo, hi in queue:
            v = versions[key]
            if not v or not lo <= v <= hi:
                break
            if key not in found:
                found[key] = v
                queue.extend(catalog[key][v - 1])
        else:
            if len(found) == sum(bool(x) for x in vec):
                return found
    return None


@probe("""Implement solve(samples, limit, step) to repair telemetry for a cumulative production counter. Each sample [reading,weight] must be replaced by an integer in [0,limit]. The repaired sequence may never decrease and may rise by at most step between adjacent positions. A zero weight marks a locked reading that cannot change. Otherwise cost is weight times absolute change from reading. Minimize total cost, then minimize number of changed samples, then choose lexicographically smallest repaired sequence. Return [cost,sequence] or [] if impossible. 1..60 samples, nonnegative integer weights, readings may be outside bounds, 0 <= step <= limit <= 100.""",
       [[[0,0],[6,1],[4,0]],8,3], [3,[0,3,4]],
       [[[5,1],[1,1]],6,6],
       [[[1,0],[4,1],[8,0]],9,3],
       [[[-2,2],[5,1],[12,3]],8,2],
       [[[5,1],[2,2],[5,1],[3,2]],7,0],
       [[[4,0],[3,1],[3,0]],8,4],
       [[[2,1],[1,1],[2,1],[1,1]],3,1],
       [[[0,1],[3,1],[0,1],[4,1],[9,1]],7,2],
       [[[4,1],[4,1],[1,2]],5,0],
       [[[(i*17)%40,1+i%4] for i in range(40)],45,4])
def counter(samples, limit, step):
    states = {0: (0, 0, [])}
    for i, (value, weight) in enumerate(samples):
        new = {}
        for x in range(limit + 1):
            if weight == 0 and value != x:
                continue
            prev = [score for y, score in states.items() if not i or y <= x <= y + step]
            if prev:
                c, n, path = min(prev)
                new[x] = (c + abs(x - value) * weight, n + (x != value), path + [x])
        states = new
    if not states:
        return []
    cost, _, seq = min(states.values())
    return [cost, seq]


def tasks():
    result = []
    for oracle, description, example, answer, inputs in _specs:
        assert oracle(*deepcopy(example)) == answer, oracle.__name__
        args = ', '.join(json.dumps(value) for value in example)
        prompt = (description + '\nUse only the Python standard library. Example (values in JSON notation):\n'
                  + 'solve(' + args + ') -> ' + json.dumps(answer))
        cases = [[deepcopy(a), oracle(*deepcopy(a))] for a in inputs]
        result.append({'prompt': prompt, 'cases': cases})
    return result


if __name__ == '__main__':
    suite = tasks()
    decoded = json.loads(json.dumps(suite, allow_nan=False))
    assert decoded == suite and len(suite) == 20
    for spec, task in zip(_specs, decoded):
        assert len(task['cases']) >= 8
        for args, expected in task['cases']:
            assert spec[0](*args) == expected
    print('Verified', len(suite), 'examples and', sum(len(t['cases']) for t in suite), 'cases.')
