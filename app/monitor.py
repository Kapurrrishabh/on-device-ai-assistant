"""How much memory does the whole assistant use? Counts this process and every Ollama process.

On Apple Silicon the model sits in memory shared with the GPU, which the usual "RSS" number can miss.
macOS also reports a "physical footprint" (the figure Activity Monitor shows). For each process we take
the larger of the two, which can only overstate our use, never hide it.
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading

import psutil

MB = 1024 * 1024


class _RUsage(ctypes.Structure):                    # struct rusage_info_v0 from <sys/resource.h>
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size",
        "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]


_libproc = ctypes.CDLL("/usr/lib/libproc.dylib") if sys.platform == "darwin" else None


def _footprint(pid: int) -> int:
    if _libproc is None:
        return 0
    info = _RUsage()
    return info.phys_footprint if _libproc.proc_pid_rusage(pid, 0, ctypes.byref(info)) == 0 else 0


def _ollama_processes() -> list[psutil.Process]:
    found: dict[int, psutil.Process] = {}
    for process in psutil.process_iter(["name"]):
        name = (process.info["name"] or "").lower()
        if name.startswith(("ollama", "llama-server")):
            found[process.pid] = process
    return list(found.values())


def snapshot(processes: list[psutil.Process] | None = None) -> dict:
    own, model = 0, 0
    for process in [psutil.Process(os.getpid()), *(processes if processes is not None else _ollama_processes())]:
        try:
            size = max(process.memory_info().rss, _footprint(process.pid))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if process.pid == os.getpid():
            own += size
        else:
            model += size
    return {"app_mb": round(own / MB), "ollama_mb": round(model / MB), "total_mb": round((own + model) / MB)}


def system() -> dict:
    memory = psutil.virtual_memory()
    return {"ram_total_mb": round(memory.total / MB), "ram_available_mb": round(memory.available / MB),
            "swap_used_mb": round(psutil.swap_memory().used / MB), "load_1min": round(os.getloadavg()[0], 2)
            if hasattr(os, "getloadavg") else None}


class MemoryWatch:
    """Samples memory in the background while a question is answered and keeps the highest reading."""

    def __init__(self, interval: float = 0.25):
        self.interval, self.peak, self._stop = interval, {"app_mb": 0, "ollama_mb": 0, "total_mb": 0}, threading.Event()

    def _run(self) -> None:
        while True:
            now = snapshot()
            if now["total_mb"] > self.peak["total_mb"]:
                self.peak = now
            if self._stop.wait(self.interval):
                return

    def __enter__(self) -> "MemoryWatch":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def report(self) -> dict:
        return {f"peak_{k}": v for k, v in self.peak.items()}
