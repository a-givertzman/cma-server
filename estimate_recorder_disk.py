#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CMA-Recorder | Оценка потребления дискового пространства
===============================================================================

Оценивает, сколько места занимает и сколько пишет на диск сервис
`Task RecorderTask` (конфиг `cma-recorder.yaml`): таблицы PostgreSQL,
WAL, retain-журнал и логи.

Все входные данные — константы разделов 1–7. Поправьте их под объект
и запустите:  python3 estimate_recorder_disk.py

Статьи учёта:
    1. rec_operating_cycle   — heap + PK-индекс (растёт)
    2. rec_operating_metric  — heap, индексов нет (растёт)
    3. rec_basic_metric      — не растёт (UPDATE 25 строк на цикл)
    4. rec_operating_event   — heap + PK-индекс (растёт; live-события Threshold)
    5. WAL                   — журнал предзаписи PostgreSQL (не накапливается!)
    6. Retain                — журнал TaskRetain, retain.dat (ограничен 32 МБ)
    7. Логи                  — /var/log/cma-server.log, уровень Info

Методика калибровки
-------------------
Размеры строк — по раскладке страниц PostgreSQL 15.20 (block_size = 8192),
проверены `pg_column_size` / `pg_relation_size` на живой БД; WAL — замерами
`pg_stat_wal` (wal_bytes, wal_fpi) на таблицах-эталонах с той же DDL,
что в `sql/cma-recorder/init_recorder.sql`. Опорные цифры:

    команда                        запись WAL, Б   из них commit, Б
    INSERT rec_operating_cycle          151.3              33.8
    INSERT rec_operating_metric          89.0              33.8
    INSERT rec_operating_event          174.3              33.8
    UPDATE rec_basic_metric (HOT)       119.1              33.8
    full-page image (1 страница)       7200                 —

    Разница «autocommit − одна транзакция» = 33.8 Б — это цена отдельной
    транзакции; ApiClient/api-server выполняют каждый SQL отдельно.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

# =============================================================================
# 1. ПАРАМЕТРЫ ИНТЕНСИВНОСТИ (сценарии min / avg / max)
# =============================================================================
# Номинал крана (LoadNom), т
LOAD_NOMINAL_T = 100.0


@dataclass(frozen=True)
class Scenario:
    """Сценарий интенсивности работы крана."""
    name: str
    cycles_per_hour: float   # завершённых рабочих циклов в час
    peak_rel: float          # пиковая нагрузка / номинал (0.3 = 30 т при номинале 100 т)
    speed_t_s: float         # скорость набора/сброса нагрузки, т/с
    hold_s: float            # выдержка на пике, с
    noise_t: float           # СКО шума датчика нагрузки, т
    sample_hz: float         # частота обновления точки нагрузки (цикл опроса ПЛК), Гц


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("min", cycles_per_hour=3.0,  peak_rel=0.30, speed_t_s=0.3, hold_s=5.0,  noise_t=0.05, sample_hz=20.0),
    Scenario("avg", cycles_per_hour=15.0, peak_rel=0.70, speed_t_s=1.0, hold_s=10.0, noise_t=0.10, sample_hz=20.0),
    Scenario("max", cycles_per_hour=30.0, peak_rel=1.05, speed_t_s=3.0, hold_s=20.0, noise_t=0.30, sample_hz=20.0),
)

# =============================================================================
# 2. КОНФИГУРАЦИЯ РЕГИСТРАТОРА
# =============================================================================
# Число активных лебёдок: 1 — боевой cma-recorder.yaml, 3 — тестовый конфиг
WINCHES = 3

# Число каналов live-событий (FnThreshold -> FnExport -> rec_operating_event):
#   0            — live-экспорт выключен (тестовый конфиг)
#   WINCHES + 1  — кран + все лебёдки (боевой конфиг: 2 канала при 1 лебёдке)
EVENT_CHANNELS = WINCHES + 1

# =============================================================================
# 3. THRESHOLD (сжатие live-данных)
# =============================================================================
# FnThreshold при factor > 0 — интегратор ошибки:
#   acc += (last - value) * factor;  событие при |acc| > threshold
# «Мёртвая зона» в единицах нагрузки = threshold / (factor * sample_hz)
THRESHOLD_FACTOR = 0.05

# Кусочно-линейная кривая из конфига: доля от номинала -> доля порога
THRESHOLD_POINTS: tuple[tuple[float, float], ...] = (
    (0.0, 0.30), (0.7, 0.10), (0.85, 0.05), (0.95, 0.01), (1.0, 0.005), (1.1, 0.001),
)

# =============================================================================
# 4. КАЛИБРОВКА POSTGRESQL (PostgreSQL 15.20, block_size = 8192)
# =============================================================================
# Размер строки с индексами, байт/строка (асимптотика):
#   heap  = кортеж + 4 Б line pointer, строк на страницу = (8192-24)//(кортеж+4)
#   btree = (8 + ключ + 4) при fillfactor 90
ROW_BYTES = {
    "cycle": 77.6,    # heap 55.3 + PK 22.3   (кортеж 51 Б)
    "metric": 62.5,   # heap 62.5, индексов нет (кортеж 58 Б)
    "event": 101.1,   # heap 78.8 + PK 22.3   (кортеж 74 Б)
    "basic": 0.0,     # не растёт: 150 строк, heap 4 страницы (32 КБ) + 2 индекса
}

# WAL одной команды: records (без commit и FPI) и commit, байт
WAL_RECORD_BYTES = {
    "cycle": 151.3,
    "metric": 89.0,
    "event": 174.3,
    "basic_update": 119.1,
}
WAL_COMMIT_BYTES = 33.8

# full-page image: при full_page_writes=on первая модификация страницы после
# checkpoint пишет её образ в WAL. Измерено: 7188 Б на страницу.
FPI_PAGE_BYTES = 7200.0

# Интервал checkpoint (checkpoint_timeout в БД), с
CHECKPOINT_INTERVAL_S = 300.0

# Страниц rec_basic_metric, модифицируемых за цикл (HOT-UPDATE, heap)
BASIC_PAGES = 4   # 150 строк = 4 страницы; при раздувании (autovacuum не успел) до 9

# =============================================================================
# 5. RETAIN (TaskRetain, режим Release, postcard)
# =============================================================================
# Формат: u32(len key) + key + u32(len state) + state
# Измерено на assets/retain/App/RecorderTask/retain.dat (71.5 Б/запись в среднем)
RETAIN_RECORD_BYTES = {
    "OperatingCycleId": 58,              # ключ 16 Б, state 34 Б
    "crane-characteristic-number": 72,   # ключ 27 Б, state 37 Б
    "winch-characteristic-number": 77,   # ключ 28 Б, state 41 Б
}
RETAIN_COMPACTION_LIMIT_MB = 32   # compaction_limit_mb (по умолчанию)
RETAIN_FLUSH_BYTES = 16 * 1024    # bytes_limit буфера сброса

# =============================================================================
# 6. ЛОГИ (/var/log/cma-server.log, уровень Info)
# =============================================================================
# Строка tracing-subscriber: RFC3339 (27) + уровень (5) + target + сообщение
LOG_LINE_BYTES = 200.0
# Горячий путь на уровне Info молчит (в коде log::debug / log::trace),
# ChangeNotify в retain пишет info только при смене состояния (не происходит).
LOG_LINES_PER_CYCLE = 0.0
LOG_LINES_PER_EVENT = 0.0
LOG_STARTUP_LINES = 120          # однократно при старте сервиса
LOG_ROTATE_LIMIT_MB = 100.0      # внешняя ротация (logrotate), 0 — не ограничено

# Справочно: api-server в текущем config.yaml имеет level: debug и логирует
# каждый SQL («preparing sql: …» + «result: N rows fetched») ~ 320 Б на SQL
API_SERVER_DEBUG_LOG_BYTES_PER_SQL = 320.0

# =============================================================================
# 7. ГОРИЗОНТЫ
# =============================================================================
HORIZONS: tuple[tuple[str, float], ...] = (
    ("сутки", 1.0),
    ("месяц", 30.4),
    ("год", 365.0),
    ("5 лет", 365.0 * 5),
)


# =============================================================================
# 8. МОДЕЛЬ
# =============================================================================
def piecewise(points: tuple[tuple[float, float], ...], x: float) -> float:
    """PiecewiseLinear::eval — линейная интерполяция, константа за границами."""
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if x1 <= x <= x2:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return points[-1][1]


def load_profile(t: float, peak: float, speed: float, hold: float, idle: float = 5.0) -> float:
    """Профиль нагрузки за цикл: простой -> подъём -> выдержка -> спуск -> простой."""
    t_up = peak / speed
    t1 = idle
    t2 = t1 + t_up
    t3 = t2 + hold
    t4 = t3 + t_up
    if t < t1:
        return 0.0
    if t < t2:
        return (t - t1) * speed
    if t < t3:
        return peak
    if t < t4:
        return peak - (t - t3) * speed
    return 0.0


def simulate_cycle(sc: Scenario, nom_t: float) -> tuple[float, float]:
    """
    Порт FilterThreshold<f64> + PiecewiseLinear из конфига.

    Возвращает (событий на канал за цикл, длительность цикла, с).
    """
    peak = sc.peak_rel * nom_t
    t_up = peak / sc.speed_t_s
    idle = 5.0
    total = 2 * idle + 2 * t_up + sc.hold_s
    n = int(total * sc.sample_hz)
    rng = random.Random(42)
    last = None
    acc = 0.0
    events = 0
    for i in range(n):
        t = i / sc.sample_hz
        v = load_profile(t, peak, sc.speed_t_s, sc.hold_s, idle)
        v = max(0.0, v + rng.gauss(0.0, sc.noise_t))
        thr = nom_t * piecewise(THRESHOLD_POINTS, v / nom_t)
        if last is None:
            last = v
            continue
        acc += (last - v) * THRESHOLD_FACTOR
        if abs(acc) > thr:
            events += 1
            last = v
            acc = 0.0
    return float(events), total


@dataclass
class Result:
    sc: Scenario
    winches: int
    event_channels: int
    cycle_duration_s: float
    events_per_channel: float
    events_per_cycle: float
    basic_updates: int
    # байт на цикл
    db_cycle: float
    db_metric: float
    db_basic: float
    db_event: float
    wal_records: float
    wal_commit: float
    wal_fpi: float
    retain: float
    logs: float

    @property
    def wal(self) -> float:
        return self.wal_records + self.wal_commit + self.wal_fpi

    @property
    def data_total(self) -> float:
        """Накопленные данные (без WAL — WAL не накапливается)."""
        return self.db_cycle + self.db_metric + self.db_basic + self.db_event + self.retain + self.logs

    @property
    def total(self) -> float:
        return self.data_total + self.wal


def fpi_pages(sc: Scenario, events_per_cycle: float) -> int:
    """Страниц, модифицируемых за интервал checkpoint (если в нём есть цикл)."""
    cycles_in_interval = max(1.0, sc.cycles_per_hour * CHECKPOINT_INTERVAL_S / 3600.0)
    pages = 2                                  # cycle: heap + PK
    pages += max(1, math.ceil(2 * cycles_in_interval * ROW_BYTES["metric"] / 8192))  # metric heap
    pages += BASIC_PAGES                       # basic heap
    ev = events_per_cycle * cycles_in_interval
    pages += max(1, math.ceil(ev * 78.8 / 8192)) + max(1, math.ceil(ev * 22.3 / 8192))
    return pages


def compute(sc: Scenario, winches: int = WINCHES, event_channels: int = EVENT_CHANNELS) -> Result:
    ev_ch, cycle_duration = simulate_cycle(sc, LOAD_NOMINAL_T)
    events = ev_ch * event_channels
    n_basic = 7 + 6 * winches

    n_stmts = 1 + 2 + n_basic + events
    wal_records = (
        WAL_RECORD_BYTES["cycle"]
        + 2 * WAL_RECORD_BYTES["metric"]
        + n_basic * WAL_RECORD_BYTES["basic_update"]
        + events * WAL_RECORD_BYTES["event"]
    )
    wal_commit = n_stmts * WAL_COMMIT_BYTES

    active_intervals = min(3600.0 / CHECKPOINT_INTERVAL_S, sc.cycles_per_hour)
    wal_fpi_per_hour = active_intervals * fpi_pages(sc, events) * FPI_PAGE_BYTES
    wal_fpi = wal_fpi_per_hour / sc.cycles_per_hour

    retain = (
        RETAIN_RECORD_BYTES["OperatingCycleId"]
        + RETAIN_RECORD_BYTES["crane-characteristic-number"]
        + winches * RETAIN_RECORD_BYTES["winch-characteristic-number"]
    )
    logs = (LOG_LINES_PER_CYCLE + LOG_LINES_PER_EVENT * events) * LOG_LINE_BYTES

    return Result(
        sc=sc, winches=winches, event_channels=event_channels,
        cycle_duration_s=cycle_duration,
        events_per_channel=ev_ch, events_per_cycle=events, basic_updates=n_basic,
        db_cycle=ROW_BYTES["cycle"],
        db_metric=2 * ROW_BYTES["metric"],
        db_basic=ROW_BYTES["basic"],
        db_event=events * ROW_BYTES["event"],
        wal_records=wal_records, wal_commit=wal_commit, wal_fpi=wal_fpi,
        retain=retain, logs=logs,
    )


# =============================================================================
# 9. ВЫВОД
# =============================================================================
def fmt_bytes(x: float) -> str:
    if x < 1024:
        return f"{x:.0f} Б"
    for unit, k in (("КБ", 1024), ("МБ", 1024 ** 2), ("ГБ", 1024 ** 3)):
        if x < k * 1024:
            return f"{x / k:.1f} {unit}"
    return f"{x / 1024 ** 4:.1f} ТБ"


ARTICLES = (
    ("rec_operating_cycle", lambda r: r.db_cycle, True),
    ("rec_operating_metric", lambda r: r.db_metric, True),
    ("rec_basic_metric", lambda r: r.db_basic, True),
    ("rec_operating_event", lambda r: r.db_event, True),
    ("Retain", lambda r: r.retain, True),
    ("Логи (Info)", lambda r: r.logs, True),
    ("WAL (запись)", lambda r: r.wal, False),
)


def main() -> None:
    results = [compute(sc) for sc in SCENARIOS]

    print("=" * 100)
    print("CMA-Recorder | Оценка потребления дискового пространства")
    print("=" * 100)
    print(f"Номинал: {LOAD_NOMINAL_T:.0f} т; лебёдок: {WINCHES}; "
          f"UPDATE rec_basic_metric на цикл: {7 + 6 * WINCHES}; "
          f"каналов live-событий: {EVENT_CHANNELS}")
    print()

    print("Таблица 1. Сценарии интенсивности")
    print()
    print("| Сценарий | Циклов/час | Длительность цикла, с | Событий/цикл на канал | Событий/цикл всего | Нагрузка |")
    print("|---|---:|---:|---:|---:|---|")
    for r in results:
        print(f"| {r.sc.name} | {r.sc.cycles_per_hour:.0f} | {r.cycle_duration_s:.0f} | "
              f"{r.events_per_channel:.0f} | {r.events_per_cycle:.0f} | "
              f"{r.sc.peak_rel * 100:.0f} % номинала, {r.sc.speed_t_s} т/с, шум {r.sc.noise_t} т |")
    print()

    print("Таблица 2. Удельные величины, байт на цикл")
    print()
    print("| Статья | min | avg | max |")
    print("|---|---:|---:|---:|")
    for name, fn, _ in ARTICLES:
        vals = [fn(r) for r in results]
        print(f"| {name} | {fmt_bytes(vals[0])} | {fmt_bytes(vals[1])} | {fmt_bytes(vals[2])} |")
    print(f"| **Итого** | **{fmt_bytes(results[0].total)}** | "
          f"**{fmt_bytes(results[1].total)}** | **{fmt_bytes(results[2].total)}** |")
    print()

    print("Таблица 3. Структура WAL, байт на цикл")
    print()
    print("| Компонент | min | avg | max |")
    print("|---|---:|---:|---:|")
    for label, attr in (("записи команд (records)", "wal_records"),
                        ("фиксация транзакций (commit)", "wal_commit"),
                        ("full-page image (FPI)", "wal_fpi")):
        vals = [getattr(r, attr) for r in results]
        print(f"| {label} | {fmt_bytes(vals[0])} | {fmt_bytes(vals[1])} | {fmt_bytes(vals[2])} |")
    print(f"| **Итого WAL** | **{fmt_bytes(results[0].wal)}** | "
          f"**{fmt_bytes(results[1].wal)}** | **{fmt_bytes(results[2].wal)}** |")
    print()

    print("Таблица 4. Накопленный объём (растущие статьи, занимаемое место)")
    print()
    print("| Статья | Сценарий | " + " | ".join(h for h, _ in HORIZONS) + " |")
    print("|---|---|" + "---:|" * len(HORIZONS))
    growing = ("rec_operating_cycle", "rec_operating_metric", "rec_operating_event")
    for name, fn, _ in ARTICLES:
        if name not in growing:
            continue
        for r in results:
            cells = [fmt_bytes(fn(r) * r.sc.cycles_per_hour * 24.0 * days) for _, days in HORIZONS]
            print(f"| {name} | {r.sc.name} | " + " | ".join(cells) + " |")
    for r in results:
        data = r.db_cycle + r.db_metric + r.db_event
        cells = [fmt_bytes(data * r.sc.cycles_per_hour * 24.0 * days) for _, days in HORIZONS]
        print(f"| **Итого** | **{r.sc.name}** | " + " | ".join(f"**{c}**" for c in cells) + " |")
    print()

    print("Таблица 5. Ограниченные статьи: объём записи и потолок на диске")
    print()
    print("| Статья | Сценарий | сутки | месяц | год | потолок |")
    print("|---|---|---:|---:|---:|---|")
    for r in results:
        cells = [fmt_bytes(r.retain * r.sc.cycles_per_hour * 24.0 * days) for _, days in HORIZONS[:3]]
        print(f"| Retain | {r.sc.name} | " + " | ".join(cells)
              + f" | {RETAIN_COMPACTION_LIMIT_MB} МБ (компактация; пик 2×) |")
    for r in results:
        cells = [fmt_bytes(r.logs * r.sc.cycles_per_hour * 24.0 * days) for _, days in HORIZONS[:3]]
        print(f"| Логи (Info) | {r.sc.name} | " + " | ".join(cells)
              + f" | {LOG_ROTATE_LIMIT_MB:.0f} МБ (ротация) |")
    for r in results:
        cells = [fmt_bytes(r.wal * r.sc.cycles_per_hour * 24.0 * days) for _, days in HORIZONS[:3]]
        print(f"| WAL | {r.sc.name} | " + " | ".join(cells) + " | 1 ГБ (max_wal_size) |")
    print()

    print("Таблица 6. Постоянные объёмы")
    print()
    print("| Объект | Объём | Примечание |")
    print("|---|---:|---|")
    print("| Каталог WAL | 80 МБ … 1 ГБ | min_wal_size / max_wal_size; archive_mode=off |")
    print(f"| retain.dat | ≤ {RETAIN_COMPACTION_LIMIT_MB} МБ | compaction_limit_mb |")
    print("| rec_basic_metric | ~160 КБ | 150 строк; HOT-UPDATE, размер не растёт |")
    print(f"| /var/log/cma-server.log | ≤ {LOG_ROTATE_LIMIT_MB:.0f} МБ | лимит внешней ротации (logrotate) |")
    print("| Лог PostgreSQL | ~0 | logging_collector=off, log_min_duration_statement=-1 |")
    print()

    print("Таблица 7. Влияние конфигурации (сценарий avg, за год)")
    print()
    print("| Лебёдок | Live-каналы | UPDATE/цикл | Событий/цикл | Таблицы БД, год | WAL, год |")
    print("|---:|---:|---:|---:|---:|---:|")
    for w in (1, 3):
        for ch in (0, w + 1):
            r = compute(SCENARIOS[1], winches=w, event_channels=ch)
            hours = 24 * 365 * r.sc.cycles_per_hour
            db = r.db_cycle + r.db_metric + r.db_event
            print(f"| {w} | {ch} | {r.basic_updates} | {r.events_per_cycle:.0f} | "
                  f"{fmt_bytes(db * hours)} | {fmt_bytes(r.wal * hours)} |")
    print()

    print("Справочно: api-server при level=debug пишет ~2 строки на каждый SQL.")
    for r in results:
        n_sql = r.basic_updates + 3 + r.events_per_cycle
        per_cycle = n_sql * API_SERVER_DEBUG_LOG_BYTES_PER_SQL
        print(f"  {r.sc.name}: {n_sql:.0f} SQL/цикл → {fmt_bytes(per_cycle * r.sc.cycles_per_hour)}/час → "
              f"{fmt_bytes(per_cycle * r.sc.cycles_per_hour * 24 * 365)}/год")
    print()

    print("Проверка:")
    for r in results:
        duty = r.sc.cycles_per_hour * r.cycle_duration_s / 3600.0
        warn = "  <-- циклов/час не помещается в час!" if duty > 1.0 else ""
        print(f"  {r.sc.name}: загрузка по времени {duty * 100:.0f} %, "
              f"данные/цикл {fmt_bytes(r.data_total)}, WAL/цикл {fmt_bytes(r.wal)}, "
              f"отношение WAL/данные {r.wal / max(r.data_total, 1):.1f}{warn}")


if __name__ == "__main__":
    main()
