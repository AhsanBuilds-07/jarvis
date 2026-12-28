"""Read-only Linux metrics shared by HTTP, WebSocket and command handlers."""

import shutil
import time
from pathlib import Path


def _cpu_sample() -> tuple[int, int]:
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), sum(values[3:5])


def metrics() -> dict[str, int]:
    total_before, idle_before = _cpu_sample()
    time.sleep(0.08)
    total_after, idle_after = _cpu_sample()
    memory = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    disk = shutil.disk_usage("/")
    return {
        "cpu": round(100 * (1 - (idle_after - idle_before) / max(1, total_after - total_before))),
        "ram": round(100 * (1 - memory["MemAvailable"] / max(1, memory["MemTotal"]))),
        "disk": round(100 * disk.used / max(1, disk.total)),
    }
