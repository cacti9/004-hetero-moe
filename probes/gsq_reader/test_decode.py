import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from probes.gsq_reader.decode import load

HEADER = struct.Struct('<8s4I')
RECORD = struct.Struct('<I6i6f5120f')


def fixture():
    records = b''.join(RECORD.pack(i, 5, 4, 3, 2, 1, 0, *([0.25] * 6), *([1.0] + [0.0] * 5119)) for i in range(128))
    return bytearray(HEADER.pack(b'GSQ348v1', 3, 128, RECORD.size, zlib.adler32(records)) + records + b'END348\r\n')


def recheck(data):
    struct.pack_into('<I', data, 20, zlib.adler32(data[24:-8]))


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.path = self.directory / 'gsq.bin'
        self.data = fixture()
        self.save()

    def tearDown(self):
        os.chmod(self.directory, 0o700)
        self.temp.cleanup()

    def save(self):
        self.path.write_bytes(self.data)
        os.chmod(self.path, 0o600)

    def rejected(self, case=3):
        with self.assertRaisesRegex(ValueError, '^invalid GSQ file$'):
            load(self.path, case)

    def test_valid(self):
        rows = load(self.path, 3)
        self.assertIsInstance(rows, tuple)
        self.assertEqual(len(rows), 128)
        self.assertEqual(rows[127].position, 127)
        self.assertEqual(rows[0].ids, (5, 4, 3, 2, 1, 0))
        self.assertEqual(rows[0].weights, (0.25,) * 6)
        self.assertEqual((rows[0].x.format, len(rows[0].x), rows[0].x[0]), ('f', 5120, 1.0))
        self.assertTrue(rows[0].x.readonly)

    def test_header_trailer_size_checksum_and_case(self):
        for offset, value in [(0, 0), (8, 4), (12, 127), (16, 0), (20, 0), (-1, 0)]:
            with self.subTest(offset=offset):
                original = self.data[:]
                self.data[offset] = value
                self.save(); self.rejected()
                self.data = original
        for data in (self.data[:-1], self.data + b'X'):
            self.path.write_bytes(data); self.rejected()
        self.save()
        for case in (-1, 8, 2, True, '3'):
            self.rejected(case)

    def test_records(self):
        # Mutations have valid checksums, so semantic checks are exercised.
        for relative, fmt, value in [(0, '<I', 1), (4, '<i', -1), (4, '<i', 384),
                                     (8, '<i', 5), (28, '<f', 0.0), (28, '<f', float('nan')),
                                     (28, '<f', float('inf')), (28, '<f', 0.3),
                                     (52, '<f', float('nan')), (52, '<f', float('inf'))]:
            with self.subTest(relative=relative, value=value):
                original = self.data[:]
                struct.pack_into(fmt, self.data, 24 + relative, value)
                recheck(self.data); self.save(); self.rejected()
                self.data = original
        struct.pack_into('<f', self.data, 24 + 52, 0.0)
        recheck(self.data); self.save(); self.rejected()

    def test_filesystem(self):
        os.chmod(self.path, 0o644); self.rejected(); os.chmod(self.path, 0o600)
        os.chmod(self.directory, 0o755); self.rejected(); os.chmod(self.directory, 0o700)
        link = self.directory / 'link'
        os.link(self.path, link); self.rejected(); link.unlink()
        target = self.directory / 'target'
        self.path.rename(target); self.path.symlink_to(target); self.rejected()
        self.path.unlink(); target.rename(self.path)
        alias = self.directory.parent / (self.directory.name + '-alias')
        alias.symlink_to(self.directory, target_is_directory=True)
        try:
            with self.assertRaises(ValueError):
                load(alias / 'gsq.bin', 3)
        finally:
            alias.unlink()
        with self.assertRaises(ValueError):
            load(self.directory / 'other.bin', 3)
        with self.assertRaises(ValueError):
            load(Path('gsq.bin'), 3)


if __name__ == '__main__':
    unittest.main()
