"""Frozen synthetic holdout v1. Literal answer keys, never run a response."""

# Each program prints exactly one line. Predict Python 3 semantics.
CODE = (
    ("a = [3, 1, 4, 1, 5, 9]\nprint(sum(a[-2:0:-2]))", "9"),
    ("a = [[2]] * 3\na[1].append(5)\na[0] = []\nprint(sum(map(len, a)))", "4"),
    ("x = 2\nfor i in range(5):\n    x = (3*x + i) % 11\nprint(x)", "5"),
    ("s = 'cobalt'\nprint(s[1::2] + s[::2][::-1])", "oatlbc"),
    ("d = dict(zip('abca', '1357'))\nprint(''.join(d.values()))", "735"),
    ("a, b = 1, 3\nfor _ in range(4):\n    a, b = b, b - a\nprint(a, b)", "-3 -2"),
    ("print(divmod(-23, 6)[0] * 10 + (-23 % 6))", "-39"),
    ("s = 'abbabba'\nprint(s.replace('abba', 'Z'))", "Zbba"),
    ("g = (i*i for i in range(6))\nnext(g)\nnext(g)\nprint(sum(g))", "54"),
    ("a = [9, 1, 6, 2, 3]\na[::2] = a[1::2] + [0]\nprint(*a)", "1 1 2 2 0"),
    ("print(''.join(sorted('qxvna', key=lambda c: ord(c) % 3)))", "xvaqn"),
    ("n = 21\nprint((n ^ (n >> 1)) & 15)", "15"),
)

LOGIC = (
    ("Rotate BRONZE left two places, then reverse the result.", "RBEZNO"),
    ("Keep only the last occurrence of each letter of TACOCAT, in retained order.", "OCAT"),
    ("Interleave MINT and 4279, starting with a digit and alternating.", "4M2I7N9T"),
    ("Starting at 7, apply +4, double, -3, triple, in order. Give the decimal result.", "57"),
    ("Read rows DOG, HEN, RAT down columns from top to bottom, left column first. Concatenate.", "DHROEAGNT"),
    ("Sort N3 K1 B3 P2 by ascending digit, retaining ties in input order. Give letters only, joined.", "KPNB"),
    ("In 1101010 flip only the even positions counting from 1 at left. Keep all seven digits.", "1000000"),
    ("Four boxes A B C D are in a row. C immediately precedes A. B is last. D follows A. Give the order joined.", "CADB"),
    ("Sum the decimal digits of 805931 in odd positions from the left (first is position 1).", "16"),
    ("Simultaneously substitute X→Y, Y→Z, Z→X in XYZZYX, twice.", "ZXYYXZ"),
    ("Run-length encode KKKPPKTT as letter then decimal count for every run; concatenate.", "K3P2K1T2"),
    ("Start facing north. Turn right 90 degrees, then left 180, then right 270. Give N, E, S or W.", "S"),
)


def suite():
    tasks = {}
    for family, cases in (("code", CODE), ("logic", LOGIC)):
        for i, (question, answer) in enumerate(cases):
            prefix = ("Predict the line printed by this Python 3 program:\n" if family == "code" else "")
            prompt = "Return just the answer on one line, no quotes, formatting or explanation.\n" + prefix + question
            tasks[f"{family}-{i:02d}"] = (prompt, answer)
    return tasks
