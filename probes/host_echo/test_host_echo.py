"""Offline tests: no ctypes hardware libraries loaded, no sysfs/device discovery."""

import argparse
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import ctypes as C
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import echo
import host_echo


class FakeBuffers:
    def __init__(self, n, mode, trace, corrupt=None):
        self.n, self.mode, self.trace, self.corrupt = n, mode, trace, corrupt
        self.storage = [C.create_string_buffer(n) for _ in range(7)]
        (self.cuda_out, self.cuda_in, self.tt_src, self.tt_dst,
         self.cuda_src, self.cuda_dst, self.dram) = map(C.addressof, self.storage)
        self.trial = -1

    def prepare(self, data):
        self.trace.append("prepare")
        self.trial += 1
        C.memmove(self.cuda_src, data, self.n)
        for ptr in (self.cuda_out, self.cuda_in, self.tt_src, self.tt_dst, self.cuda_dst):
            C.memset(ptr, echo.POISON, self.n)

    def cuda_d2h(self):
        self.trace.append("cuda_d2h")
        C.memmove(self.cuda_out, self.cuda_src, self.n)

    def tt_write(self, src):
        self.trace.append("tt_h2d")
        assert src == (self.cuda_out if self.mode == "shared" else self.tt_src)
        if self.corrupt != ("stale", self.trial):
            C.memmove(self.dram, src, self.n)

    def tt_read(self, dst):
        self.trace.append("tt_d2h")
        assert dst == (self.cuda_in if self.mode == "shared" else self.tt_dst)
        C.memmove(dst, self.dram, self.n)
        if self.corrupt == ("flip", self.trial):
            C.c_uint8.from_address(dst + self.n - 1).value ^= 1

    def cuda_h2d(self):
        self.trace.append("cuda_h2d")
        if self.corrupt != ("drop", self.trial):
            C.memmove(self.cuda_dst, self.cuda_in, self.n)

    def readback(self):
        self.trace.append("verify_cuda_destination")
        return C.string_at(self.cuda_dst, self.n)


class WorkloadTests(unittest.TestCase):
    def workload(self, mode, corrupt=None):
        trace = []
        case = None
        now = 0

        @contextmanager
        def buffers(size, mode):
            nonlocal case
            trace.append(("alloc", size))
            case = FakeBuffers(size, mode, trace, corrupt)
            yield case
            trace.append("free")

        def clock():
            nonlocal now
            trace.append("clock")
            now += 10_000 if case.trial == 0 else (case.trial + 1) * 10
            return now

        return echo.benchmark(buffers, 1, 2, mode, clock=clock), trace

    def test_both_paths_sizes_times_validation_and_copy_counts(self):
        names = ["cuda_d2h", "tt_h2d", "tt_d2h", "cuda_h2d"]
        for mode in ("shared", "staged"):
            with self.subTest(mode=mode):
                reports, trace = self.workload(mode)
                self.assertEqual([r["rows"] for r in reports], [1, 2, 4, 6, 8, 32, 128])
                steps = ["prepare", "clock"]
                for index, name in enumerate(names):
                    steps += [name, "clock"]
                    if mode == "staged" and index in (0, 2):
                        steps += ["clock"]
                steps += ["verify_cuda_destination"]
                wanted = []
                for case in reports:
                    n = 10240 * case["rows"]
                    self.assertEqual(case["bytes_per_leg"], n)
                    self.assertEqual(case["validated_trials"], 3)
                    count = 2 if mode == "staged" else 0
                    self.assertEqual(case["application_cpu_copy_calls"], count)
                    self.assertEqual(case["application_cpu_copy_bytes"], n * count)
                    self.assertEqual(len(case["samples_ns"]), 2)
                    for dt, samples in zip((20, 30), case["samples_ns"], strict=True):
                        cpu = dt if mode == "staged" else 0
                        self.assertEqual(samples, (dt, cpu, dt, dt, cpu, dt, cpu * 2, dt * 4 + cpu * 2))
                    self.assertEqual(case["quantiles_ns"]["roundtrip"],
                                     {"p50": (4 + count) * 20, "p95": (4 + count) * 30,
                                      "p99": (4 + count) * 30})
                    wanted += [("alloc", n), *steps * 3, "free"]
                self.assertEqual(trace, wanted)

    def test_quantiles_use_nearest_rank(self):
        self.assertEqual(echo.quantiles_ns(range(100, 0, -1)), {"p50": 50, "p95": 95, "p99": 99})

    def test_first_and_last_bf16_words_change_between_trials(self):
        p = echo.Payloads(10240)
        for trial in (1, 255, 256, 8191):
            a, b = p(trial - 1), p(trial)
            self.assertTrue(all(0x40 <= high < 0x60 for high in b[1::2]))
            self.assertTrue(all(a[i:i+2] != b[i:i+2] for i in range(0, len(a), 2)))

    def test_corruption_warmup_stale_tt_and_missing_final_copy_all_abort(self):
        with self.assertRaisesRegex(RuntimeError, "warmup trial=0 offset=10239"):
            self.workload("shared", ("flip", 0))
        with self.assertRaisesRegex(RuntimeError, "measured trial=1"):
            self.workload("shared", ("stale", 1))
        with self.assertRaisesRegex(RuntimeError, "measured trial=2"):
            self.workload("staged", ("drop", 2))

    def test_bad_trial_counts_fail_before_allocation(self):
        for pair in ((0, 2), (1, 0), (1, 8192)):
            with self.assertRaises(ValueError):
                echo.benchmark(lambda *args: self.fail("allocated"), *pair, "shared")

    def test_descriptor_uses_bus_not_pci_minor(self):
        bdf = "0000:49:00.0"
        self.assertEqual(echo.logical_id_for_bus({7: "0x49"}, bdf), 7)
        for mapping in ({}, {7: "0x19"}, {0: "0x49", 1: "0x19"}, {True: "0x49"}, {0: 0x49}):
            with self.assertRaises(RuntimeError):
                echo.logical_id_for_bus(mapping, bdf)


class LaunchTests(unittest.TestCase):
    def test_requires_idle_attestation_before_run(self):
        args = ["host_echo", "run", "--tt-bdf", "0000:49:00.0", "--adapter", "missing"]
        with patch("sys.argv", args), patch.object(host_echo, "run") as run, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                host_echo.main()
            run.assert_not_called()

    def test_candidate_is_not_published_on_worker_crash(self):
        if host_echo.SCRATCH.resolve() != host_echo.SCRATCH:
            self.fail(f"refusing symlinked scratch path: {host_echo.SCRATCH}")
        host_echo.SCRATCH.mkdir(parents=True, exist_ok=True)
        for status in (-11, 0):
            with self.subTest(status=status), tempfile.TemporaryDirectory(dir=host_echo.SCRATCH) as tmp:
                root = Path(tmp)
                adapter = root / "build-fake/libhost_echo.so"
                adapter.parent.mkdir()
                adapter.touch()
                python = root / "python_env/bin/python"
                python.parent.mkdir(parents=True)
                python.touch()
                args = argparse.Namespace(tt_bdf="0000:49:00.0", adapter=adapter, warmup=1, samples=2,
                                          host_path="shared")
                preflight = dict(cuda_uuid="GPU-mock", cuda_driver="mock", tt_node="mock")

                def fake_process(cmd, *, cwd, env, **kwargs):
                    self.assertEqual(cmd[3], "_worker")
                    self.assertEqual(env["CUDA_VISIBLE_DEVICES"], "GPU-mock")
                    self.assertEqual(env["TT_VISIBLE_DEVICES"], args.tt_bdf)
                    (cwd / "candidate.json").write_text(json.dumps({"sizes": []}))
                    return subprocess.CompletedProcess(cmd, status)

                with (patch.object(host_echo, "SCRATCH", root), patch.object(host_echo, "TT_ROOT", root),
                      patch.object(host_echo, "no_core_dumps"),
                      patch.object(host_echo, "preflight", return_value=preflight) as check,
                      patch.object(host_echo.subprocess, "run", side_effect=fake_process),
                      redirect_stdout(io.StringIO())):
                    if status:
                        with self.assertRaisesRegex(RuntimeError, "worker exit -11"):
                            host_echo.run(args)
                    else:
                        host_echo.run(args)
                (work,) = root.glob("run-*")
                self.assertEqual((work / "result.json").is_file(), status == 0)
                self.assertEqual((work / "candidate.json").is_file(), status != 0)
                self.assertEqual(check.call_count, 1 if status else 2)


if __name__ == "__main__":
    unittest.main()
