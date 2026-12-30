import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from probes.gsq_reader.cleanup import CleanupError, clean


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.run = self.base / 'T354' / 'serial'
        self.run.mkdir(parents=True, mode=0o700)
        (self.run.parent).chmod(0o700)
        self.child = self.run / '0C'
        self.child.mkdir(mode=0o700)

    def test_delete_and_preserve(self):
        other = self.run / '7R'
        other.mkdir(mode=0o700)
        for child in (self.child, other):
            for name in ('gsq.bin', 'raw', 'stdout', 'receipt.json'):
                (child / name).write_text(name)
        clean(self.run)
        clean(self.run)
        for child in (self.child, other):
            self.assertEqual(sorted(p.name for p in child.iterdir()), ['receipt.json'])
            self.assertEqual((child / 'receipt.json').read_text(), 'receipt.json')

    def test_cuda_sibling(self):
        cache=self.child/'cuda';cache.mkdir(mode=0o700)
        (cache/'other').touch();(self.child/'raw').touch()
        clean(self.run)
        self.assertFalse((self.child/'raw').exists())
        self.assertTrue((cache/'other').exists())
        cache.chmod(0o755)
        with self.assertRaises(CleanupError):clean(self.run)

    def test_reject_before_deleting(self):
        target = self.child / 'raw'
        target.write_text('sensitive')
        (self.run / 'bad').mkdir()
        with self.assertRaises(CleanupError):
            clean(self.run)
        self.assertTrue(target.exists())

    def test_symlink_and_hardlink_rejected(self):
        target = self.child / 'raw'
        target.symlink_to(self.base / 'outside')
        with self.assertRaises(CleanupError):
            clean(self.run)
        target.unlink()
        outside = self.base / 'outside'
        outside.write_text('keep')
        os.link(outside, target)
        with self.assertRaises(CleanupError):
            clean(self.run)
        self.assertEqual(outside.read_text(), 'keep')

    def test_bad_modes_and_path(self):
        for path in (self.run.parent, self.run, self.child):
            path.chmod(0o755)
            with self.assertRaises(CleanupError):
                clean(self.run)
            path.chmod(0o700)
        with self.assertRaises(CleanupError):
            clean(Path('T354/serial'))
        with self.assertRaises(CleanupError):
            clean(self.run.parent / '..' / 'T354' / 'serial')
        alias = self.base / 'alias'
        alias.symlink_to(self.run.parent, target_is_directory=True)
        with self.assertRaises(CleanupError):
            clean(alias / 'serial')

    def test_verifies_absence(self):
        (self.child / 'raw').write_text('x')
        with patch('probes.gsq_reader.cleanup.os.unlink', return_value=None):
            with self.assertRaises(CleanupError):
                clean(self.run)
        self.assertTrue((self.child / 'raw').exists())

    def test_fsync_failure_fails_closed(self):
        with patch('probes.gsq_reader.cleanup.os.fsync', side_effect=OSError('failure')):
            with self.assertRaises(CleanupError):
                clean(self.run)


if __name__ == '__main__':
    unittest.main()
