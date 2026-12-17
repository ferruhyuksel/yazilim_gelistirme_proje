"""
judge/runner.py
Derlenmiş öğrenci programını çalıştırır; süre (duvar saati) ve en yüksek bellek ölçer.

- Girdi dosyadan verilir, çıktı dosyaya yazılır (boru tamponu kilitlenmesi olmaz).
- Süre aşımında süreç öldürülür.
- Çıktı üst sınırı aşılırsa kesilir.
- Bellek: Windows'ta GetProcessMemoryInfo (PeakPagefileUsage = en yüksek ayrılan bellek),
  Linux/macOS'ta wait4 ile ru_maxrss. Windows'ta ayrıca bir Job Object ile bellek üst
  sınırı (MEMORY_LIMIT_MB) konur; aşan program ölür.

NOT: Bu bir güvenlik kum havuzu DEĞİLDİR. Öğrenci kodu eğitmen bilgisayarında kendi
yetkisiyle çalışır. Süre, bellek ve çıktı sınırları yalnızca kazara/aşırı kaynak kullanımına
karşı korur (bkz. README "Bilinen sınırlar").
"""

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

MEMORY_LIMIT_MB = 512
OUTPUT_LIMIT = 1024 * 1024     # 1 MB
DEFAULT_TIMEOUT = 2.0          # sn

STATUS_OK = "ok"
STATUS_TIMEOUT = "timeout"
STATUS_CRASH = "crash"         # çalışma zamanı hatası (segfault, sıfıra bölme...)
STATUS_MEMORY = "memory"
STATUS_OUTPUT = "output_limit"

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class RunResult:
    status: str
    stdout: str = ""
    returncode: int = 0
    wall_ms: float = 0.0
    peak_kb: float = 0.0


# ---------------------------------------------------------------------------
# Windows yardımcıları (ctypes)
# ---------------------------------------------------------------------------

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    class _BASIC_LIMIT(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _EXT_LIMIT(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BASIC_LIMIT), ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                              ctypes.c_void_p, wintypes.DWORD]
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]

    _JOB_LIMIT_PROCESS_MEMORY = 0x00000100
    _JOB_LIMIT_KILL_ON_CLOSE = 0x00002000
    _JOB_EXTENDED_LIMIT_INFO = 9

    def _make_job():
        """Bellek sınırlı bir Job Object oluşturur. Başarısızsa None."""
        try:
            job = _k32.CreateJobObjectW(None, None)
            if not job:
                return None
            info = _EXT_LIMIT()
            info.BasicLimitInformation.LimitFlags = (
                _JOB_LIMIT_PROCESS_MEMORY | _JOB_LIMIT_KILL_ON_CLOSE)
            info.ProcessMemoryLimit = MEMORY_LIMIT_MB * 1024 * 1024
            if not _k32.SetInformationJobObject(job, _JOB_EXTENDED_LIMIT_INFO,
                                                ctypes.byref(info), ctypes.sizeof(info)):
                _k32.CloseHandle(job)
                return None
            return job
        except OSError:
            return None

    def _peak_kb(handle):
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(pmc)
        if _psapi.GetProcessMemoryInfo(int(handle), ctypes.byref(pmc), pmc.cb):
            return pmc.PeakPagefileUsage / 1024.0
        return 0.0


def _read_limited(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = f.read(OUTPUT_LIMIT)
    return data.decode("utf-8", errors="replace"), size > OUTPUT_LIMIT


# ---------------------------------------------------------------------------
# Çalıştırma
# ---------------------------------------------------------------------------

def run_program(exe_path, stdin_text="", timeout=DEFAULT_TIMEOUT):
    """exe_path programını stdin_text girdisiyle çalıştırır, RunResult döner."""
    workdir = os.path.dirname(exe_path)
    in_fd, in_path = tempfile.mkstemp(suffix=".in", dir=workdir)
    out_fd, out_path = tempfile.mkstemp(suffix=".out", dir=workdir)
    try:
        with os.fdopen(in_fd, "wb") as f:
            f.write((stdin_text or "").encode("utf-8"))
        os.close(out_fd)
        with open(in_path, "rb") as fin, open(out_path, "wb") as fout:
            if os.name == "nt":
                return _run_windows(exe_path, fin, fout, out_path, workdir, timeout)
            return _run_posix(exe_path, fin, fout, out_path, workdir, timeout)
    finally:
        for p in (in_path, out_path):
            try:
                os.remove(p)
            except OSError:
                pass


def _finish(status, out_path, returncode, wall_ms, peak_kb):
    stdout, truncated = _read_limited(out_path)
    if status == STATUS_OK and truncated:
        status = STATUS_OUTPUT
    return RunResult(status=status, stdout=stdout, returncode=returncode,
                     wall_ms=wall_ms, peak_kb=peak_kb)


def _run_windows(exe, fin, fout, out_path, workdir, timeout):
    job = _make_job()
    started = time.perf_counter()
    proc = subprocess.Popen(
        [exe], stdin=fin, stdout=fout, stderr=subprocess.DEVNULL, cwd=workdir,
        creationflags=_CREATE_NO_WINDOW,
    )
    if job:
        _k32.AssignProcessToJobObject(job, int(proc._handle))
    status = STATUS_OK
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        status = STATUS_TIMEOUT
    wall_ms = (time.perf_counter() - started) * 1000.0
    peak_kb = _peak_kb(proc._handle)
    rc = proc.returncode
    if status == STATUS_OK and rc != 0:
        # 0xC0000017 = bellek ayrılamadı, 0xC00000FD = yığın taşması
        status = STATUS_MEMORY if (rc & 0xFFFFFFFF) == 0xC0000017 or \
            peak_kb >= MEMORY_LIMIT_MB * 1024 * 0.95 else STATUS_CRASH
    if job:
        _k32.CloseHandle(job)
    return _finish(status, out_path, rc, wall_ms, peak_kb)


def _run_posix(exe, fin, fout, out_path, workdir, timeout):
    import resource  # yalnızca POSIX
    limit = MEMORY_LIMIT_MB * 1024 * 1024

    def _limits():
        try:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        except (ValueError, OSError):
            pass

    started = time.perf_counter()
    proc = subprocess.Popen([exe], stdin=fin, stdout=fout, stderr=subprocess.DEVNULL,
                            cwd=workdir, preexec_fn=_limits)
    status = STATUS_OK
    deadline = started + timeout
    rusage = None
    while True:
        pid, wait_status, rusage = os.wait4(proc.pid, os.WNOHANG)
        if pid:
            break
        if time.perf_counter() > deadline:
            proc.kill()
            _, wait_status, rusage = os.wait4(proc.pid, 0)
            status = STATUS_TIMEOUT
            break
        time.sleep(0.001)
    wall_ms = (time.perf_counter() - started) * 1000.0
    peak_kb = float(rusage.ru_maxrss) / (1024.0 if sys.platform == "darwin" else 1.0)
    rc = os.waitstatus_to_exitcode(wait_status)
    proc.returncode = rc
    if status == STATUS_OK and rc != 0:
        status = STATUS_CRASH
    return _finish(status, out_path, rc, wall_ms, peak_kb)
