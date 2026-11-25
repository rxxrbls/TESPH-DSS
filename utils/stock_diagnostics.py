"""Privacy-safe stage markers for the stock upload and decision workflow."""

from contextlib import contextmanager
import logging
from pathlib import Path
import sys
from time import perf_counter
import traceback


_logger = logging.getLogger(__name__)


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _ProcessMemory(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("remaining_counters", ctypes.c_size_t * 6)]

    _current_process = ctypes.windll.kernel32.GetCurrentProcess
    _current_process.restype = wintypes.HANDLE
    _process_memory = ctypes.windll.psapi.GetProcessMemoryInfo
    _process_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessMemory), wintypes.DWORD]
    _process_memory.restype = wintypes.BOOL


def _memory():
    if sys.platform == "win32":
        info = _ProcessMemory()
        info.size = ctypes.sizeof(info)
        if _process_memory(_current_process(), ctypes.byref(info), info.size):
            return info.working_set // 1024**2, info.peak_working_set // 1024**2
        return None, None
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            values = {line.split(":", 1)[0]: int(line.split()[1]) // 1024
                      for line in status if line.startswith(("VmRSS:", "VmHWM:"))}
        return values.get("VmRSS"), values.get("VmHWM")
    except OSError:
        return None, None


@contextmanager
def stock_stage(stage, **dimensions):
    """Log fixed stage names, aggregate dimensions and a redacted traceback."""
    started = perf_counter()
    rss, peak = _memory()
    _logger.warning("stock stage=%s start rss_mib=%s peak_rss_mib=%s dimensions=%s",
                    stage, rss, peak, dimensions)
    try:
        yield dimensions
    except Exception as exc:
        stack = " > ".join(f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                           for frame in traceback.extract_tb(exc.__traceback__))
        rss, peak = _memory()
        _logger.error(
            "stock stage=%s failed elapsed_s=%.2f rss_mib=%s peak_rss_mib=%s type=%s traceback=%s",
            stage, perf_counter() - started, rss, peak, type(exc).__name__, stack,
        )
        raise
    else:
        rss, peak = _memory()
        _logger.warning("stock stage=%s complete elapsed_s=%.2f rss_mib=%s peak_rss_mib=%s dimensions=%s",
                        stage, perf_counter() - started, rss, peak, dimensions)
