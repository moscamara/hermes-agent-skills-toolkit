"""Bound captured output and lifetime of trusted, noninteractive tool processes.

This is resource management, not a sandbox for hostile executable programs. Each
POSIX child starts a session; ordinary descendants share its process group. On
Windows a kill-on-close Job Object is assigned immediately after process creation.
The gate's isolated Python runner does not create worker processes.
"""
import math
import os
import signal
import subprocess
import threading
import time


CHUNK_BYTES = 8192
CLEANUP_TIMEOUT = 2.0


class ProcessFailure(ValueError):
    """A process failed to start, finish, or stay within configured bounds."""


def _failure():
    return ProcessFailure("Bounded process could not complete.")


class _WindowsJob:
    """Windows job lifecycle; only instantiated on Windows."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimits), ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        definitions = {
            "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
            "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int,
                                          ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
            "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
            "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        }
        for name, (arguments, result) in definitions.items():
            function = getattr(self.api, name)
            function.argtypes, function.restype = arguments, result
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise _failure()
        limits = ExtendedLimits()
        # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; no breakaway permission is set.
        # https://learn.microsoft.com/windows/win32/procthread/job-objects
        limits.BasicLimitInformation.LimitFlags = 0x00002000
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits),
                                                ctypes.sizeof(limits)):
            self.close()
            raise _failure()

    def assign(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise _failure()

    def terminate(self):
        if self.handle and not self.api.TerminateJobObject(self.handle, 1):
            raise _failure()

    def close(self):
        if self.handle:
            handle, self.handle = self.handle, None
            if not self.api.CloseHandle(handle):
                raise _failure()


def _stop_process_tree(process, job):
    success = True
    try:
        if job is not None:
            job.terminate()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    except (OSError, ValueError):
        success = False
    try:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=CLEANUP_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        success = False
    return success


def run_bounded(command, *, cwd, env=None, timeout=60, max_output_bytes=4_000_000):
    """Return ``(returncode, stdout, stderr)`` with a combined byte limit.

    Both pipes are drained concurrently into bounded memory. No child output is
    spooled to disk or included in exception messages. The deadline includes pipe
    EOF, so descendants cannot keep inherited pipes open indefinitely after their
    parent exits. Cleanup has a separate short deadline.
    """
    if (type(max_output_bytes) is not int or max_output_bytes < 0
            or type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0):
        raise _failure()
    process = job = None
    threads = []
    buffers = (bytearray(), bytearray())
    lock, failed = threading.Lock(), threading.Event()
    total = [0]
    result = None
    cleanup_ok = True
    deadline = time.monotonic() + timeout

    def drain(stream, buffer):
        try:
            while True:
                chunk = stream.read(CHUNK_BYTES)
                if not chunk:
                    return
                with lock:
                    available = max_output_bytes - total[0]
                    buffer.extend(chunk[:available])
                    total[0] += min(len(chunk), available)
                    if len(chunk) > available:
                        failed.set()
                        return
        except Exception:
            # Thread exceptions must not produce tracebacks containing tool data.
            failed.set()
        finally:
            try:
                stream.close()
            except (OSError, ValueError):
                failed.set()

    try:
        if os.name == "nt":
            job = _WindowsJob()
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            shell=False, close_fds=True, start_new_session=(os.name != "nt"),
        )
        if job is not None:
            job.assign(process)
        for number, (stream, buffer) in enumerate(zip((process.stdout, process.stderr), buffers)):
            thread = threading.Thread(target=drain, args=(stream, buffer),
                                      name=f"skillguard-pipe-{number}", daemon=True)
            thread.start()
            threads.append(thread)
        while not failed.is_set():
            if process.poll() is not None and all(not thread.is_alive() for thread in threads):
                result = (process.returncode, bytes(buffers[0]), bytes(buffers[1]))
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failed.set()
                break
            failed.wait(min(0.02, remaining))
    except Exception:
        failed.set()
    finally:
        if process is not None:
            cleanup_ok = _stop_process_tree(process, job)
        if job is not None:
            try:
                job.close()
            except (OSError, ValueError):
                cleanup_ok = False
        join_deadline = time.monotonic() + CLEANUP_TIMEOUT
        for thread in threads:
            thread.join(max(0, join_deadline - time.monotonic()))
        if process is not None:
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    stream.close()
        if any(thread.is_alive() for thread in threads):
            cleanup_ok = False
    if failed.is_set() or result is None or not cleanup_ok:
        raise _failure()
    return result
