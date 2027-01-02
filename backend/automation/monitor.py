"""Read-only queries. No port probes, active wireless scans or process arguments."""
from collections import defaultdict
import os
from pathlib import Path
import time

from backend.system_metrics import metrics
from .applications import processes, running
from .common import Unavailable, executable, run


def ranks(cpu):
    def sample():
        result = {}
        for pid, name in processes():
            try:
                stats = Path("/proc", pid, "stat").read_text().rsplit(")", 1)[1].split()
                result[pid, name, stats[19]] = (int(stats[11]) + int(stats[12]) if cpu else int(stats[21]))
            except (ValueError, OSError, IndexError):
                continue
        return result
    start = time.monotonic()
    first = sample()
    if cpu:
        time.sleep(.16)
        second = sample()
        unit = 100 / (os.sysconf("SC_CLK_TCK") * (time.monotonic()-start))
    else:
        second = first
        unit = os.sysconf("SC_PAGE_SIZE")/2**20
    totals = defaultdict(float)
    for key, value in second.items():
        totals[key[1]] += (value - first.get(key, value) if cpu else value)*unit
    leaders = sorted(totals.items(), key=lambda x: -x[1])[:5]
    suffix = "% of a core" if cpu else " MiB RSS"
    return "\n".join(f"{name} · {value:.1f}{suffix}" for name, value in leaders)


def network(wifi):
    if not executable("nmcli"):
        raise Unavailable("NetworkManager's nmcli is unavailable. Internet access is unverified.")
    if wifi:
        # Report only the active SSID from cached NetworkManager data.
        rows = run("nmcli", "-t", "--escape", "no", "-f", "IN-USE,SSID", "device", "wifi", "list", "--rescan", "no")
        active = next((row[2:] for row in rows.splitlines() if row.startswith("*:")), "")
        return f"Current Wi-Fi: {active}" if active else "No active Wi-Fi was reported."
    connectivity = run("nmcli", "-t", "-f", "CONNECTIVITY", "general", "status")
    devices = run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device", "status")
    active = [row.split(":")[0] for row in devices.splitlines() if row.endswith(":connected")]
    addresses = run("nmcli", "-g", "IP4.ADDRESS", "device", "show")
    return f"NetworkManager connectivity: {connectivity}. Interfaces: {', '.join(active) or 'none'}. IPv4: {', '.join(addresses.splitlines()[:4]) or 'unavailable'}."


def report(action):
    what = action.value
    if what == "apps":
        return "Detected running apps: " + (", ".join(running()) or "none in the approved registry")
    if what in {"network", "wifi"}:
        return network(what == "wifi")
    if what in {"top_cpu", "top_ram"}:
        return ranks(what == "top_cpu")
    data = metrics()
    h, remainder = divmod(data["uptime"], 3600)
    if what == "slow":
        suggestions = []
        if data["available_mib"] < 2048:
            suggestions.append("Memory is low. Unload the AI model or check top memory.")
        if data["cpu"] >= 75:
            suggestions.append("CPU load is high. Try Eco mode and check top CPU.")
        if data["free_gib"] < 10:
            suggestions.append("Disk space is low. Review large files in Downloads.")
        if not suggestions:
            suggestions.append("No obvious bottleneck in this sample. Check top CPU and top memory during the slowdown.")
        return f"CPU {data['cpu']}%, RAM {data['ram']}%, {data['free_gib']} GiB free. " + " ".join(suggestions)
    return {
        "system": (f"CPU {data['cpu']}%, RAM {data['ram']}% ({data['available_mib']} MiB available), "
                   f"disk {data['disk']}% ({data['free_gib']} GiB free)."),
        "battery": (f"Battery {data['battery']}% · {data['charging']}" if data["battery"] is not None
                    else "No battery reading available."),
        "temperature": f"CPU package {data['temperature']} °C." if data["temperature"] is not None else "No CPU temperature sensor available.",
        "uptime": f"Uptime {h} hours and {remainder//60} minutes.",
        "memory": f"RAM {data['ram']}% used, {data['available_mib']} MiB available.",
        "storage": f"Storage {data['disk']}% used, {data['free_gib']} GiB free on /.",
        "jarvis": f"JARVIS Python server RSS {data['jarvis_mib']} MiB, excluding separate model workers.",
    }[what]
