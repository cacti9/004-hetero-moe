# GSQ348 independent reader

`probes/gsq_reader/decode.py` provides `load(path: pathlib.Path, case: int)`. It accepts an absolute canonical path named `gsq.bin`; opens every component without following symlinks; and checks that the containing directory is owned by the effective user with mode 0700 and that the regular file is owned by that user with mode 0600 and one link. It checks the exact length, header, requested case, Adler-32, trailer and every record before returning a tuple of 128 namedtuple rows. Each row contains the position, ordered ID and weight tuples, and a read-only native FP32 memoryview of 5120 values. Validation failures use a generic `ValueError` and do not log payloads.

`probes/gsq_reader/test_decode.py` constructs CPU-only synthetic fixtures and tests malformed headers, size, checksum, trailer, cases, positions, IDs, weights, feature values, permissions, hard links, symlinks and paths. Semantic fault cases carry recomputed checksums. Run with `python -m unittest probes.gsq_reader.test_decode -v`.

Verification: the command above passed all four test methods. No model, network, engine, or device was used. The reader requires POSIX directory-descriptor and no-follow support. Filesystem checks are a point-in-time validation, not a lock against a privileged or same-owner concurrent writer; private-directory isolation is expected.
