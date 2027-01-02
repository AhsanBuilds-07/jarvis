"""Shared, short-lived Linux readings. One sample serves commands and dashboard tabs."""
import os
from pathlib import Path
import shutil
from threading import Lock
import time

_lock = Lock()
_sample = None
_last = 0
_cache = {}


def _cpu_sample():
    with open("/proc/stat") as handle:
        values = list(map(int, handle.readline().split()[1:9]))
    return sum(values), sum(values[3:5])


def metrics():
    global _last, _sample, _cache
    with _lock:
        now = time.monotonic()
        if now - _last < .75 and _cache:
            return dict(_cache)
        if _sample is None or now - _last > 15:
            _sample = _cpu_sample()
            time.sleep(.08)
        total, idle = _cpu_sample()
        cpu = 100 * (1 - (idle - _sample[1]) / max(1, total - _sample[0]))
        _sample = total, idle
        memory = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
        disk = shutil.disk_usage("/")
        _cache = dict(cpu=round(cpu), ram=round(100*(1-memory["MemAvailable"]/max(1, memory["MemTotal"]))),
                      disk=round(100*disk.used/max(1, disk.total)), free_gib=round(disk.free/2**30, 1),
                      available_mib=memory["MemAvailable"]//1024,
                      jarvis_mib=round(int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")/2**20, 1))
        _last = now
        return dict(_cache)
