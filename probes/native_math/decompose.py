"""Split pooled relative L2 into a scalar-rescaling floor and a scale gap.

Aggregate-only: no model or activation access. The optimal scalar is a
geometric diagnostic, never fitted or applied to the model.
"""
import json
import math
from pathlib import Path
import sys


def components(rel, cos):
    if not (math.isfinite(rel) and rel >= 0 and -1 <= cos <= 1):
        raise ValueError('invalid relative error or cosine')
    # c = cos(y,z), r = norm(z)/norm(y): rel² = (r-c)² + 1-c².
    # Both vectors must be nonzero. The sign of (r-c) is not identifiable.
    floor2 = (1.0 - cos) * (1.0 + cos)
    gap2 = rel * rel - floor2
    if gap2 < -1e-12 or (cos <= 0 and rel <= 1):
        raise ValueError('inconsistent relative error and cosine')
    return math.sqrt(floor2), math.sqrt(max(0.0, gap2))


def test():
    # Teacher (1,0), candidate (3,4); optimal rescaled length .6, actual 5.
    floor, gap = components(math.sqrt(20), .6)
    assert math.isclose(floor, .8) and math.isclose(gap, 4.4)
    assert components(.25, 1.) == (0., .25)
    assert components(2., -1.) == (0., 2.)
    for bad in ((-.1, 1), (.1, .5), (.9, -.9), (1, 2), (math.nan, .7)):
        try:
            components(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print('decomposition: three geometric controls and five rejections passed')


def main():
    root = Path(__file__).resolve().parents[2]
    policies = json.loads((root/'.scratch/T180/results.json').read_text())['policies']
    print('seed rms method rel% cosine floor% gap%')
    for seed in ('54001', '180'):
        for index, rms in enumerate((.25, 1, 4)):
            for method in ('rne', 'neutral', 'joint'):
                row = policies[method][seed][index]
                rel, cos = row['rel'], row['cos']
                floor, gap = components(rel, cos)
                print(seed, rms, method, f'{100*rel:.4f} {cos:.7f} {100*floor:.4f} {100*gap:.4f}')


if __name__ == '__main__':
    test() if sys.argv[1:] == ['--test'] else main()
