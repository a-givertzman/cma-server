#!/usr/bin/env python3
"""Анализ proc-stat.txt: статистика метрик cpu/mem/net и графики от времени."""
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

BASE = Path(__file__).parent
SRC = BASE / "proc-stat.txt"
OUT = BASE / "proc-stat-metrics.png"

LINE = re.compile(
    r"\[(?P<time>\d{2}:\d{2}:\d{2})\].*cpu=(?P<cpu>[\d.]+)%\s+"
    r"mem=(?P<mem>[\d.]+)%\s+net=(?P<net>[\d.]+)\s*(?P<unit>[KMGT]?i?B)/s"
)

UNIT_TO_KIB = {"B": 1 / 1024, "KiB": 1, "MiB": 1024, "GiB": 1024**2, "TiB": 1024**3}

def parse(path):
    rows = []
    for line in path.read_text().splitlines():
        m = LINE.search(line)
        if not m:
            continue
        h, mi, s = map(int, m["time"].split(":"))
        t = h * 3600 + mi * 60 + s
        rows.append({
            "t": t,
            "cpu": float(m["cpu"]),
            "mem": float(m["mem"]),
            "net_kib": float(m["net"]) * UNIT_TO_KIB[m["unit"]],
        })
    return rows

def stats(values):
    return min(values), sum(values) / len(values), max(values)

def main():
    rows = parse(SRC)
    if not rows:
        sys.exit("Нет строк с данными")

    t0 = rows[0]["t"]
    ts = [r["t"] - t0 for r in rows]

    metrics = {
        "CPU, %": [r["cpu"] for r in rows],
        "MEM, %": [r["mem"] for r in rows],
        "NET, KiB/s": [r["net_kib"] for r in rows],
    }

    print(f"Всего точек: {len(rows)}")
    print(f"Длительность: {ts[-1]} c\n")
    print(f"{'Метрика':<12} {'Мин':>10} {'Среднее':>10} {'Макс':>10}")
    for name, vals in metrics.items():
        mn, avg, mx = stats(vals)
        print(f"{name:<12} {mn:>10.2f} {avg:>10.2f} {mx:>10.2f}")

    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    colors = ["tab:blue", "tab:green", "tab:orange"]
    for ax, (name, vals), c in zip(axes, metrics.items(), colors):
        ax.plot(ts, vals, lw=0.8, color=c)
        mn, avg, mx = stats(vals)
        ax.axhline(avg, ls="--", lw=0.8, color="red", label=f"avg = {avg:.2f}")
        ax.set_ylabel(name)
        ax.legend(loc="upper right")
        ax.grid(True, alpha=0.3)
    axes[0].set_title("cma-server resource usage (proc-stat.txt, launch2)")
    axes[-1].set_xlabel("Время от старта прогона, с")
    fig.tight_layout()
    fig.savefig(OUT, dpi=150)
    print(f"\nГрафик сохранён: {OUT}")

if __name__ == "__main__":
    main()