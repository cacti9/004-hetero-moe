"""T425 offline stripe geometry checks (not a runtime patch generator).

This module never opens model files.  It describes the physical mapping only;
using it does not enable striped inference.
"""

BASE = 14680064
RECORD = 18800640
SPAN = 288777830400
ODD_SIZE = 144388915200
STRIPE = '/home/thebe/ResourceVol/p150-serving/v1/mxfp4-stripe/odd-experts.bin'


def segments(offset: int, length: int):
    """Split an entirely in-range logical read into (drive, offset, length).

    Drive 0 offsets remain absolute in part 01; drive 1 offsets are relative to
    the odd-expert stripe. Zero-length reads produce no segments.
    """
    if not isinstance(offset, int) or not isinstance(length, int):
        raise TypeError('offset and length must be integers')
    if length < 0 or offset < BASE or offset > BASE + SPAN or length > BASE + SPAN - offset:
        raise ValueError('read outside expert span')
    while length:
        rel = offset - BASE
        index, intra = divmod(rel, RECORD)
        n = min(length, RECORD - intra)
        yield (index & 1, (index // 2) * RECORD + intra if index & 1 else offset, n)
        offset += n
        length -= n
