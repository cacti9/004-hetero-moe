import os
import subprocess
import sys
import tempfile
import time
import unittest

import fixture


@unittest.skipUnless(sys.platform.startswith('linux'), 'requires Linux procfs')
class TerminalFixtureTest(unittest.TestCase):
    def test_poll_cannot_pin_exe(self):
        before, missing = fixture.race()
        self.assertIsNone(before)
        self.assertTrue(missing)

    def run_case(self, mode, expected, timeout=1):
        with tempfile.TemporaryFile() as inode:
            # Reopen the same inode via procfs only within this owned fixture.
            child = fixture.spawn(mode, f'/proc/{os.getpid()}/fd/{inode.fileno()}')
            try:
                start = time.monotonic()
                self.assertEqual(fixture.terminal(child, inode.fileno(), 8, timeout), expected)
                self.assertLess(time.monotonic() - start, timeout + 1)
            finally:
                fixture.cleanup(child)

    def test_exact_success(self):
        self.run_case('good', True)

    def test_short(self):
        self.run_case('short', False)

    def test_oversize(self):
        self.run_case('large', False)

    def test_nonzero_rc(self):
        self.run_case('bad_rc', False)

    def test_eof_without_exit(self):
        self.run_case('eof_alive', False, 0.2)

    def test_no_eof_even_after_exit(self):
        with tempfile.TemporaryFile() as inode:
            read_fd, write_fd = os.pipe()
            child = subprocess.Popen(
                [sys.executable, '-c', fixture.CHILD, 'good',
                 f'/proc/{os.getpid()}/fd/{inode.fileno()}'],
                stdin=subprocess.PIPE, stdout=write_fd, stderr=subprocess.DEVNULL)
            child.stdout = os.fdopen(read_fd, 'rb', buffering=0)
            try:
                self.assertEqual(child.wait(timeout=1), 0)
                start = time.monotonic()
                self.assertFalse(fixture.terminal(child, inode.fileno(), 8, 0.2))
                self.assertLess(time.monotonic() - start, 1.2)
            finally:
                os.close(write_fd)
                fixture.cleanup(child)

    def test_timeout_with_open_pipe(self):
        self.run_case('timeout', False, 0.2)


if __name__ == '__main__':
    unittest.main()
