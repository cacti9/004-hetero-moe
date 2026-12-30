"""Offline T169/T170 result comparison. Never uses evaluation scores to pick a method."""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
BITS = ('2', '4')
TILES = ('gate', 'up', 'down')
COLUMNS = ('train', 'same', 'white', 'shift')


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate result key')
    return obj


def require(condition, what):
    if not condition:
        raise ValueError(what)


def validate(table):
    require(isinstance(table, dict) and 'mse' in table and len(table) > 1, 'missing comparison')
    for method, by_bit in table.items():
        require(isinstance(method, str) and method.isprintable() and '|' not in method, 'method name')
        require(set(by_bit) == set(BITS), 'bit widths')
        for by_tile in by_bit.values():
            require(set(by_tile) == set(TILES), 'tile pairing')
            for metrics in by_tile.values():
                require(set(metrics) == set(COLUMNS), 'metrics')
                for value in metrics.values():
                    require(type(value) in (int, float) and math.isfinite(value) and value >= 0, 'loss')
    return table


def compare(a, b):
    validate(a)
    validate(b)
    for bit in BITS:
        for tile in TILES:
            for col in COLUMNS:
                left, right = (t['mse'][bit][tile][col] for t in (a, b))
                require(left > 0 and math.isclose(left, right, rel_tol=1e-9, abs_tol=1e-13),
                        f'unpaired MSE {bit}/{tile}/{col}')
    rows = []
    for bit in BITS:
        for source, table in [('T169', a), ('T170', b)]:
            for method, results in table.items():
                if source == 'T170' and method == 'mse':
                    continue
                # Each tile gets equal weight regardless of teacher magnitude. RMS of relative errors.
                values = [100 * math.sqrt(math.fsum(results[bit][tile][col] for tile in TILES)/3)
                          for col in COLUMNS]
                wins = sum(results[bit][tile]['same'] < a['mse'][bit][tile]['same'] - 1e-13
                           for tile in TILES)
                rows.append([bit, source, method, *[f'{v:.4f}' for v in values], f'{wins}/3'])
    return rows


def test():
    def example():
        return {m: {b: {t: dict.fromkeys(COLUMNS, loss) for t in TILES} for b in BITS}
                for m, loss in [('mse', .04), ('candidate', .01)]}
    assert compare(example(), example())[1][3:] == ['10.0000']*4 + ['3/3']
    for bad in (None, True, float('inf'), float('nan'), -1., .07):
        other = example()
        other['mse']['2']['down']['shift'] = bad
        try:
            compare(example(), other)
        except ValueError:
            continue
        raise AssertionError('accepted mismatch')
    print('paired baseline, equal-tile RMS and six invalid inputs checked')


if __name__ == '__main__':
    if sys.argv[1:] == ['--test']:
        test()
    else:
        rows = compare(*(json.loads((ROOT/'.scratch'/task/'results.json').read_text(),
                                    object_pairs_hook=unique) for task in ('T169', 'T170')))
        print('|bits|source|method|train %|same %|white %|shift %|same wins vs MSE|')
        print('|---|---|---|---:|---:|---:|---:|---:|')
        for row in rows:
            print('|' + '|'.join(row) + '|')
