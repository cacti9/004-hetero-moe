#!/usr/bin/env python3
"""Validate rejection before the timer allocates or starts the pool."""
import pathlib, subprocess, tempfile
binary = pathlib.Path('.scratch/T288/timer').resolve()
base = [f'{i} 99 0 1 0' for i in range(512)]
cases = {'short': base[:-1], 'long': base + ['512 99 0 1 0'],
         'header': ['index trace sole tt n'] + base[1:],
         'index': ['1 99 0 1 0'] + base[1:],
         'trace': ['0 42 0 1 0'] + base[1:],
         'sole': ['0 99 2 1 0'] + base[1:],
         'tt': ['0 99 0 9 0'] + base[1:],
         'count': ['0 99 0 1 48'] + base[1:],
         'width': ['0 99 0 1 1 0'] + base[1:],
         'missing': ['0 99 0 1 1'] + base[1:],
         'extra': ['0 99 0 1 0 1'] + base[1:],
         'blank': [''] + base[1:]}
with tempfile.TemporaryDirectory(dir='.scratch/T288') as d:
    d = pathlib.Path(d); out = d/'out'; out.mkdir()
    for name, rows in cases.items():
        shape = d/'shapes'; shape.write_text('\n'.join(rows)+'\n')
        p = subprocess.run([str(binary), '--full', str(shape), str(out)], capture_output=True, text=True)
        assert p.returncode != 0 and p.stderr.startswith('FAIL:') and not list(out.iterdir()), (name, p.stderr)
        print(name, p.stderr.strip())
