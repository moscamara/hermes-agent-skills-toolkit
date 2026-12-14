import contextlib
import io
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from scripts import process_limits as limits


class ProcessLimitsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="skillguard-process-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def run_python(self, source, *arguments, **options):
        options.setdefault("timeout", 5)
        options.setdefault("max_output_bytes", 100_000)
        return limits.run_bounded([sys.executable, "-I", "-c", source, *arguments],
                                  cwd=self.root, **options)

    def assert_no_readers(self):
        self.assertFalse(any(thread.name.startswith("skillguard-pipe-")
                             for thread in threading.enumerate()))

    def test_exact_combined_limit_and_nonzero_status(self):
        result = self.run_python(
            "import os,sys; os.write(1,b'A'*10); os.write(2,b'B'*10); sys.exit(7)",
            max_output_bytes=20,
        )
        self.assertEqual(result, (7, b"A" * 10, b"B" * 10))
        self.assert_no_readers()

    def test_stdout_and_stderr_are_drained_concurrently(self):
        result = self.run_python(
            "import os; os.write(1,b'A'*200000); os.write(2,b'B'*200000)",
            max_output_bytes=400_000,
        )
        self.assertEqual(result, (0, b"A" * 200_000, b"B" * 200_000))
        self.assert_no_readers()

    def test_combined_overflow_is_rejected_and_reaped(self):
        original = subprocess.Popen
        processes = []
        def recorded(*arguments, **options):
            process = original(*arguments, **options)
            processes.append(process)
            return process
        with patch.object(subprocess, "Popen", recorded):
            with self.assertRaises(limits.ProcessFailure):
                self.run_python("import os; os.write(1,b'A'*10); os.write(2,b'B'*10)",
                                max_output_bytes=19)
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())
        self.assert_no_readers()

    def test_continuous_output_stops_at_capture_limit(self):
        with self.assertRaises(limits.ProcessFailure):
            self.run_python("import os\nwhile True: os.write(1,b'X'*8192)",
                            timeout=3, max_output_bytes=16_384)
        self.assert_no_readers()

    def test_timeout_reaps_child(self):
        original = subprocess.Popen
        processes = []
        def recorded(*arguments, **options):
            process = original(*arguments, **options)
            processes.append(process)
            return process
        started = time.monotonic()
        with patch.object(subprocess, "Popen", recorded):
            with self.assertRaises(limits.ProcessFailure):
                self.run_python("import time; time.sleep(5)", timeout=0.2)
        self.assertLess(time.monotonic() - started, 4)
        self.assertIsNotNone(processes[0].poll())
        self.assert_no_readers()

    def _assert_descendant_cleanup(self, parent_stays_alive):
        marker, ready = self.root / "late-output", self.root / "ready"
        child = ("import pathlib,sys,time; time.sleep(2); "
                 "pathlib.Path(sys.argv[1]).write_text('late fixture')")
        source = (
            "import pathlib,subprocess,sys,time; "
            "child=subprocess.Popen([sys.executable,'-I','-c',sys.argv[1],sys.argv[2]],"
            "stdout=sys.stdout,stderr=sys.stderr); "
            "pathlib.Path(sys.argv[3]).write_text(str(child.pid)); "
            + ("time.sleep(5)" if parent_stays_alive else "sys.exit(0)")
        )
        with self.assertRaises(limits.ProcessFailure):
            self.run_python(source, child, str(marker), str(ready), timeout=1)
        self.assertTrue(ready.exists(), "Synthetic descendant was not started")
        # The fixture would write after two seconds if process-tree cleanup failed.
        time.sleep(1.3)
        self.assertFalse(marker.exists())
        self.assert_no_readers()

    def test_timeout_terminates_descendants(self):
        self._assert_descendant_cleanup(True)

    def test_descendant_pipes_cannot_outlive_exited_parent(self):
        self._assert_descendant_cleanup(False)

    def test_start_errors_and_failures_never_echo_commands_or_output(self):
        marker = "bounded-process-private-marker"
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            with self.assertRaises(limits.ProcessFailure) as failure:
                limits.run_bounded([str(self.root / marker)], cwd=self.root)
            self.assertNotIn(marker, str(failure.exception))
            with self.assertRaises(limits.ProcessFailure) as failure:
                self.run_python("import sys; print(sys.argv[1])", marker, max_output_bytes=1)
            self.assertNotIn(marker, str(failure.exception))
        self.assertEqual(output.getvalue() + errors.getvalue(), "")
        self.assert_no_readers()

    def test_invalid_limits_fail_before_start(self):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Unexpected process")):
            for timeout in (0, -1, math.inf, math.nan, True):
                with self.subTest(timeout=timeout), self.assertRaises(limits.ProcessFailure):
                    self.run_python("pass", timeout=timeout)
            for maximum in (-1, True, 1.5):
                with self.subTest(maximum=maximum), self.assertRaises(limits.ProcessFailure):
                    self.run_python("pass", max_output_bytes=maximum)

    def test_zero_capture_budget_allows_silent_command(self):
        self.assertEqual(self.run_python("pass", max_output_bytes=0), (0, b"", b""))
        self.assert_no_readers()

    @unittest.skipUnless(os.name == "nt", "Windows job assignment only")
    def test_windows_job_assignment_failure_is_closed(self):
        original = subprocess.Popen
        processes = []
        def recorded(*arguments, **options):
            process = original(*arguments, **options)
            processes.append(process)
            return process
        with patch.object(subprocess, "Popen", recorded), \
                patch.object(limits._WindowsJob, "assign", side_effect=limits.ProcessFailure):
            with self.assertRaises(limits.ProcessFailure):
                self.run_python("import time; time.sleep(5)")
        self.assertIsNotNone(processes[0].poll())
        self.assert_no_readers()


if __name__ == "__main__":
    unittest.main()
