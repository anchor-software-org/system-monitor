"""Shows CPU, memory, disk and uptime. Linux only, standard library only."""

import json
import os
import select
import shutil
import time

INTERVALS = {"0.5": "Twice a second", "1": "Every second", "2": "Every 2 seconds", "5": "Every 5 seconds"}


def cpu_times():
    with open("/proc/stat") as stat:
        # user nice system idle iowait irq softirq steal (guest time is already in user)
        values = [int(v) for v in stat.readline().split()[1:9]]
    return sum(values), values[3] + values[4]


def cpu_usage(before, after):
    total = after[0] - before[0]
    idle = after[1] - before[1]
    return min(max(1 - idle / total, 0.0), 1.0) if total > 0 else 0.0


def memory():
    with open("/proc/meminfo") as info:
        kib = {key: int(rest.split()[0]) for key, rest in (line.split(":", 1) for line in info)}
    total = kib["MemTotal"] * 1024
    return total - kib["MemAvailable"] * 1024, total


def uptime():
    with open("/proc/uptime") as source:
        minutes = int(float(source.read().split()[0])) // 60
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    return f"{days}d {hours}h" if days else f"{hours}h {minutes}m"


def bar(label, share):
    tone = "danger" if share >= 0.9 else "warning" if share >= 0.75 else "primary"
    return {"type": "progress", "label": label, "value": share, "tone": tone}


def gib(size):
    return f"{size / 2**30:.1f}"


def render(cpu, interval):
    mem_used, mem_total = memory()
    disk = shutil.disk_usage(os.path.expanduser("~"))
    tree = {"type": "vstack", "gap": 12, "children": [
        bar("CPU", cpu),
        bar("Memory", mem_used / mem_total),
        bar("Home disk", disk.used / (disk.used + disk.free)),
        {"type": "grid", "columns": 3, "children": [
            {"type": "metric", "label": "Memory used", "value": gib(mem_used), "unit": "GiB"},
            {"type": "metric", "label": "Disk free", "value": gib(disk.free), "unit": "GiB"},
            {"type": "metric", "label": "Uptime", "value": uptime()},
        ]},
        {"type": "select", "id": "interval", "label": "Refresh", "selected": interval,
         "options": [{"value": value, "label": label} for value, label in INTERVALS.items()]},
    ]}
    print(json.dumps({"type": "ui", "tree": tree}), flush=True)


def main():
    interval = "0.5"
    before = cpu_times()
    time.sleep(0.2)  # CPU use is a change over time, so the first reading needs a moment
    after = cpu_times()
    cpu = cpu_usage(before, after)
    render(cpu, interval)
    due = time.monotonic() + float(interval)
    pending = b""
    while True:
        ready, _, _ = select.select([0], [], [], max(due - time.monotonic(), 0))
        if ready:
            data = os.read(0, 65536)
            if not data:
                return
            *lines, pending = (pending + data).split(b"\n")
            for line in filter(None, lines):
                message = json.loads(line)
                if message.get("action_id") == "interval" and message.get("select") in INTERVALS:
                    interval = message["select"]
                    due = min(due, time.monotonic() + float(interval))
                    # Keep the last reading: measuring early would cover too short a time.
                    render(cpu, interval)
        if time.monotonic() >= due:
            before, after = after, cpu_times()
            cpu = cpu_usage(before, after)
            render(cpu, interval)
            due = time.monotonic() + float(interval)


if __name__ == "__main__":
    main()
