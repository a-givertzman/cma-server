#!/usr/bin/env python3
"""CLI utility: poll target process stats (%cpu, %memory, net throughput).

Usage:
    python3 proc_stat.py <process_name> [--interval SECONDS]

Requires: psutil  (pip install psutil)

Behavior:
- Waits for the target process to appear if it is not running yet.
- Keeps running after the target process exits (prints a notice and continues).
- Stops only on SIGINT (Ctrl+C) / SIGTERM.
"""

import argparse
import os
import signal
import sys
import time

try:
    import psutil
except ImportError:
    sys.exit("psutil is required: pip install psutil")

_running = True


def _handle_signal(signum, frame):
    global _running
    _running = False


def find_processes(name):
    """Return list of PIDs whose process name matches `name` (substring)."""
    me = os.getpid()
    result = []
    for proc in psutil.process_iter(["pid", "name"]):
        if proc.info["pid"] == me:
            continue
        try:
            if proc.info["name"] and name in proc.info["name"]:
                result.append(proc.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return result


def format_net(bytes_per_sec):
    for unit in ("B/s", "KiB/s", "MiB/s", "GiB/s"):
        if bytes_per_sec < 1024:
            return f"{bytes_per_sec:.1f} {unit}"
        bytes_per_sec /= 1024
    return f"{bytes_per_sec:.1f} TiB/s"


def main():
    parser = argparse.ArgumentParser(description="Poll process stats (cpu, mem, net throughput).")
    parser.add_argument("process", help="target process name (substring match on name/cmdline)")
    parser.add_argument("--interval", "-i", type=float, default=1.0,
                        help="polling interval in seconds (default: 1.0)")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if args.interval <= 0:
        sys.exit("interval must be positive")

    # Net throughput is a system-wide metric (per-process network counters
    # are not exposed by psutil), so we track global NIC counters deltas.
    prev_net = psutil.net_io_counters()
    prev_time = time.monotonic()
    # Cache Process objects: cpu_percent(interval=None) needs the same object
    # across iterations to compute a meaningful delta.
    proc_cache = {}

    print(f"Watching for process: {args.process} (interval={args.interval}s)")

    # Print "not found, waiting..." once per absence, not on every poll.
    notified_missing = False

    while _running:
        pids = find_processes(args.process)

        if not pids:
            if not notified_missing:
                print(f"[{time.strftime('%H:%M:%S')}] process '{args.process}' not found, waiting...")
                notified_missing = True
            # Drop cache: target is gone.
            proc_cache.clear()
            # Sleep in small chunks so we react to signals quickly.
            deadline = time.monotonic() + args.interval
            while _running and time.monotonic() < deadline:
                time.sleep(0.1)
            continue

        # Target is back: allow the notice to be printed again next absence.
        notified_missing = False

        now = time.monotonic()
        net = psutil.net_io_counters()
        dt = now - prev_time
        net_throughput = (net.bytes_sent + net.bytes_recv - prev_net.bytes_sent - prev_net.bytes_recv) / dt if dt > 0 else 0.0
        prev_net, prev_time = net, now

        for pid in pids:
            proc = proc_cache.get(pid)
            if proc is None:
                try:
                    proc = psutil.Process(pid)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                proc_cache[pid] = proc
            try:
                cpu = proc.cpu_percent(interval=None)
                mem = proc.memory_percent()
                status = proc.status()
                print(f"[{time.strftime('%H:%M:%S')}] pid={pid} status={status} "
                      f"cpu={cpu:.1f}% mem={mem:.1f}% net={format_net(net_throughput)}")
            except psutil.NoSuchProcess:
                print(f"[{time.strftime('%H:%M:%S')}] pid={pid} disappeared")
                proc_cache.pop(pid, None)
            except psutil.AccessDenied:
                print(f"[{time.strftime('%H:%M:%S')}] pid={pid} access denied")

        # cpu_percent(interval=None) needs a second call shortly after the first
        # to produce a meaningful delta; sleep handles that naturally.
        deadline = time.monotonic() + args.interval
        while _running and time.monotonic() < deadline:
            time.sleep(0.1)

    print("Stopping.")


if __name__ == "__main__":
    main()