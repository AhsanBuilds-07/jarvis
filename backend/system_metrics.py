"""Shared, short-lived Linux readings. Expensive process rankings are opt-in."""
import os
from pathlib import Path
import shutil
from threading import Lock
import time

_lock = Lock()
_sample = None
_last = 0
_cache = {}
_sensors = None
_next_probe = 0


def _cpu_sample():
    with open("/proc/stat") as handle:
        values = list(map(int, handle.readline().split()[1:9]))
    return sum(values), sum(values[3:5])


def _devices(now):
    """Discover Linux sensor paths at most once a minute, only on a metrics read."""
    global _sensors, _next_probe
    if _sensors is None or now >= _next_probe:
        battery = next(Path("/sys/class/power_supply").glob("BAT*/capacity"), None)
        temperature = None
        for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
            try:
                if (zone / "type").read_text().strip() in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal"}:
                    temperature = zone / "temp"
                    break
            except OSError:
                continue
        _sensors = battery, temperature
        _next_probe = now + 60
    return _sensors


def _read(path, numeric=True):
    if path is not None:
        try:
            value = path.read_text().strip()
            return int(value) if numeric else value
        except (OSError, ValueError):
            pass
    return None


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
        capacity, sensor = _devices(now)
        battery = _read(capacity)
        charging = _read(capacity.with_name("status"), False) if capacity else None
        temp = _read(sensor)
        _cache = dict(cpu=round(cpu), ram=round(100*(1-memory["MemAvailable"]/max(1, memory["MemTotal"]))),
                      disk=round(100*disk.used/max(1, disk.total)), free_gib=round(disk.free/2**30, 1),
                      available_mib=memory["MemAvailable"]//1024, battery=battery, charging=charging,
                      uptime=int(float(Path("/proc/uptime").read_text().split()[0])), temperature=round(temp / 1000) if temp is not None else None,
                      jarvis_mib=round(int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")/2**20, 1))
        _last = now
        return dict(_cache)
