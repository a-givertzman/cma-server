#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mensura.py — оценка оперативной памяти (RSS) бэкенда cma-server
================================================================

Назначение
----------
Скрипт читает YAML-конфигурацию приложения (те же файлы, что склеивает
`AppConfig::read`) и оценивает, сколько оперативной памяти занимает процесс
`cma-server` в двух режимах:

  * НОРМА — штатный режим эксплуатации: очереди пусты или невелики,
    сервисы успевают разбирать входящий поток;
  * ПИК   — нагруженный режим / кратковременный «завал»: очереди заполнены
    до типовой нагруженной глубины, буферы `RetainBuffer` заполнены.

Это НЕ точный расчёт, а оценка порядка величины с примерной точностью ±30–50 %,
предназначенная для подбора объёма памяти промышленного компьютера
(i5/i7 + SSD, кран на 200..300 параметров, 1..2 клиента, 1..несколько
сервисов History/Recorder).

Модель памяти
-------------
RSS процесса = базовый оверхед + ThreadPool + PointRegistry +
               сумма по экземплярам сервисов, где экземпляр сервиса:

    fixed_bytes                постоянные структуры экземпляра (struct, конфиг, буферы)
  + threads * THREAD_RSS_BYTES потоки, запущенные через scheduler/thread::spawn
  + per_point_bytes * N_points постоянные кэши на точку (DashMap, ParsePoint и т.п.)
  + per_node_bytes  * N_nodes  узлы графа Task (fn/let + кэши Point)
  + per_subscription_bytes * N_subs  записи multicast-подписок в MultiQueue
  + per_retain_key_bytes * N_keys    ключи TaskRetain
  + queue_events * queue_element_bytes   очередь (in-queue сервиса)
  + extra_peak                 пиковые буферы (RetainBuffer, store кэша и т.п.)
  + extra_peak_bytes           из профиля: пиковый буфер, не зависящий от числа точек
                               (кадры камер, FFT-буферы, WorkBook ODS)

Плюс глобальные статьи: процесс, ThreadPool, PointRegistry и ОЗУ PostgreSQL
(одна база на инстанс; включается полем `db_factor` профилей сервисов).

Очереди в приложении в основном `unbounded` (kanal::unbounded):
  * MultiQueue.in-queue           — от ProfinetClient (после threshold-фильтров);
  * Task.recv-queue               — канал подписчика MultiQueue;
  * ApiClient.in-queue            — от Task (FnToApiQueue / FnRecOpCycleMetric);
  * TcpServer / JdsConnection     — req_reply_send, TcpStreamWrite RetainBuffer;
  * TaskRetain                    — bounded(16384) канал RetainEvent.

Ограничения ёмкости (`RetainBuffer` в ApiClient и TcpStreamWrite) учтены:
глубина очереди в пике ограничивается `min(queue_peak_events, capacity)`.

Входные параметры нагруженности
-------------------------------
Задаются одной коллекцией `LOAD_PARAMS` в заголовке файла (или флагами CLI):

  load_level         общий коэффициент нагруженности:
                       1.0 — штатная работа крана;
                       2.0 — высокая активность механизмов;
                       3.0 — предельная (массовые изменения, авария).
                     Масштабирует глубину всех очередей.

  clients            число одновременно подключённых JDS-клиентов (1..2).
                     Каждый клиент — это JdsConnection: 2 потока, подписка
                     на ReqCon/ReqErr всех точек (2 × N записей), свой канал
                     и RetainBuffer в TcpStreamWrite.

  extra_tasks        число дополнительных Task-сервисов (History/Recorder)
                     сверх указанных в конфигах.

  analog_pass_ratio  доля аналоговых отсчётов, проходящих threshold-фильтр
                     (0.0..1.0). Используется только для диагностики
                     пропускной способности Task, на память не влияет.

  db_factor          учёт ОЗУ PostgreSQL (одна БД на инстанс):
                       0.0 — не учитывать (БД вынесена на другой хост);
                       1.0 — типовая оценка DB_TYPICAL_BYTES (~256 МБ);
                       >1  — увеличить оценку.
                     Фактически используется max(db_factor) по сервисам,
                     у которых это поле включено.

Справочник сервисов
-------------------
`SERVICE_PROFILES` — коллекция «тип сервиса -> профиль». Используемые в
конфигурации сервисы берут значения оттуда, а не считают их «на месте».

Ключевое поле профиля — `queue_load_events` — это и есть предполагаемый
объём очереди сервиса в нагруженном режиме (в событиях), т.е. та глубина
in-queue, которую следует закладывать в бюджет памяти. `queue_peak_events` —
глубина при пике/завале (для буферов с ёмкостью ограничивается ею).

Остальные поля профиля:
  queue_element_bytes      размер одного элемента очереди (Point/SQL-Point/кадр JDS/...)
  queue_capacity           ёмкость буфера очереди (0 — не ограничена; для
                           ApiClient/TcpServer берётся из max-length конфига)
  fixed_bytes              постоянный оверхед экземпляра
  per_point_bytes          постоянная память на одну точку
  per_node_bytes           постоянная память на один узел графа Task
  per_subscription_bytes   память на одну запись multicast-подписки в MultiQueue
  per_retain_key_bytes     память на один ключ TaskRetain
  threads                  число потоков экземпляра
  db_factor                учёт ОЗУ PostgreSQL для этого сервиса:
                             False / 0.0 — сервис не работает с БД;
                             True / 1.0  — типовая PostgreSQL (DB_TYPICAL_BYTES);
                             число       — доля/фактор от DB_TYPICAL_BYTES.
                           В расчёте берётся максимум по всем сервисам,
                           т.к. база на инстансе одна.
  extra_peak_bytes         пиковый буфер, не зависящий от числа точек
                           (кадры камер, FFT-буферы, WorkBook ODS и т.п.)
  notes                    откуда взяты цифры (файл/структура)

Как оценить профиль нового сервиса (кратко)
-------------------------------------------
1. Очередь. Найти канал, из которого сервис читает (`recv` / `Receiver<...>`),
   и тип элемента: Point (~200 Б), SQL-Point (~450 Б), кадр JDS (~300 Б),
   RetainEvent (~350 Б). Глубину в нагруженном режиме оценить как
   rate_in × (задержка обработки + длительность всплеска), а пик — как
   5–10 × нагруженной глубины либо по ёмкости буфера (bounded / RetainBuffer).
2. Постоянные структуры. Перечислить поля struct'а сервиса; для HashMap /
   DashMap — ~48–64 Б на запись + ключ + значение; для RetainBuffer —
   capacity × размер элемента; конфиг — по фактическому размеру.
3. Потоки. Посчитать вызовы `scheduler.spawn` / `std::thread::spawn`:
   каждый поток ~128 КБ RSS (стек + аллокации, запас).
4. База данных. Если сервис работает с PostgreSQL (свой ApiClient или
   запросы в БД) — поставить `db_factor=True`; если БД вынесена — 0.
5. Пиковые буферы. Кадры камер, FFT-буферы, загруженные таблицы ODS —
   в `extra_peak_bytes`.
6. Занести цифры в `SERVICE_PROFILES`, в `notes` указать источник
   (файл и структуру), чтобы через полгода было понятно, откуда число.
7. Сверить порядок: `python3 mensura.py` и `ps -o rss= -p <pid>` на стенде.

Формулы
-------
    queue_load = round(queue_load_events * load_level)
    queue_peak = min(round(queue_peak_events * load_level), queue_capacity)

    normal = fixed + threads*THREAD + per_point*N + per_node*N +
             per_sub*N + per_retain*N + queue_load*elem
    peak   = fixed + threads*THREAD + per_point*N + per_node*N +
             per_sub*N + per_retain*N + queue_peak*elem + extra_peak +
             extra_peak_bytes

    ИТОГО_normal = PROCESS_BASE + ThreadPool + PointRegistry + DB + Σ normal
    ИТОГО_peak   = PROCESS_BASE + ThreadPool + PointRegistry + DB + Σ peak
    DB           = DB_TYPICAL_BYTES * db_factor(LOAD_PARAMS) * max(db_factor сервисов)
    Рекомендуемый лимит = ближайшая степень двойки >= ИТОГО_peak * 1.5

Запуск
------
    python3 mensura.py                     # конфигурация по умолчанию (два файла)
    python3 mensura.py --scenarios         # таблица по числу клиентов/задач
    python3 mensura.py --clients 1 --load 2.0 --extra-tasks 1
    python3 mensura.py -c path1.yaml -c path2.yaml --verbose

Ограничения
-----------
* Не учитываются фрагментация кучи, виртуальная память (VSZ), файловый кэш
  ОС и страницы, вытесненные в swap.
* Оценка размера Point: enum 96 Б + куча имени (~64 Б) + запас = ~200 Б.
* Все размеры намеренно сдвинуты в сторону вероятного максимума: лучше
  переоценить, чем недооценить. Это не замер и не критический пик.
* ОЗУ PostgreSQL — типовая оценка (DB_TYPICAL_BYTES): shared_buffers
  (128 МБ по умолчанию), несколько backend-процессов, work_mem, WAL и
  буферы ОС. Если БД настроена иначе или вынесена — скорректировать
  `db_factor` в LOAD_PARAMS или в профилях сервисов.
* Если сервис отсутствует в `SERVICE_PROFILES`, используется профиль
  `_Unknown` с предупреждением.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Ошибка: требуется PyYAML (pip install pyyaml)", file=sys.stderr)
    sys.exit(2)


# ============================================================================
# 1. ВХОДНЫЕ ПАРАМЕТРЫ НАГРУЖЕННОСТИ (править здесь)
# ============================================================================

LOAD_PARAMS: Dict[str, Any] = {
    # Общий коэффициент нагруженности: 1.0 — справочный нагруженный/пиковый
    # режим, 2.0 — высокая активность, 3.0 — предельная. Масштабирует
    # глубину очередей из SERVICE_PROFILES.
    "load_level": 1.0,
    # Число одновременно подключённых JDS-клиентов (1..2).
    "clients": 2,
    # Число дополнительных Task-сервисов (History/Recorder) сверх конфигов.
    "extra_tasks": 0,
    # Доля аналоговых отсчётов, проходящих threshold-фильтр (0.0..1.0).
    # Влияет только на диагностику пропускной способности Task.
    "analog_pass_ratio": 0.05,
    # Учёт ОЗУ PostgreSQL (одна БД на инстанс):
    #   0.0 — не учитывать; 1.0 — типовая оценка (DB_TYPICAL_BYTES);
    #   >1  — увеличить пропорционально.
    "db_factor": 1.0,
}

# Конфигурация по умолчанию (два файла, склеиваемых AppConfig::read).
DEFAULT_CONFIGS: List[str] = [
    "/home/lobanov/Downloads/config-НЭС.yaml",
    "/home/lobanov/Downloads/cma-recorder-НЭС.yaml",
]


# ============================================================================
# 2. БАЗОВЫЕ РАЗМЕРЫ И ГЛОБАЛЬНЫЙ ОВЕРХЕД
# ============================================================================

KB = 1024
MB = 1024 * 1024

# Базовый RSS процесса: бинарник (release, LTO), glibc, логгер, конфиги,
# каркас сервисов и сервисный DashMap. Сдвинуто к вероятному максимуму.
PROCESS_BASE_BYTES = 24 * MB

# RSS одного потока при типовой нагрузке (стек выделяется виртуально,
# физически используются первые десятки КБ; с аллокациями — запас 128 КБ).
THREAD_RSS_BYTES = 128 * KB

# ThreadPool: ёмкость по умолчанию (Scaling::new -> 64), стартовое число
# воркеров = capacity / 4 (ThreadPool::new).
THREAD_POOL_DEFAULT_CAPACITY = 64
THREAD_POOL_BASE_WORKERS = max(1, THREAD_POOL_DEFAULT_CAPACITY // 4)  # 16

# PointRegistry (sal-sync Services::prepare_point_registry):
#   DashMap<String, Vec<PointConf>>; при записи читается/пишется
#   assets/retain/point/id.json.
POINT_REGISTRY_FIXED_BYTES = 32 * KB
POINT_CONF_BYTES = 400

# --- Размеры элементов очередей -------------------------------------------
# enum Point: 96 Б (тег + PointHlr<String>) + куча имени (~64 Б) + запас = ~200 Б.
POINT_BYTES = 200
# Point::String с SQL-запросом: Point 96 + имя 64 + строка SQL ~250 = ~450 Б.
SQL_POINT_BYTES = 450
# Кадр JDS (JSON на точку) + Vec<u8> + запас.
WIRE_FRAME_BYTES = 300
# RetainEvent: String key (~40) + Point (200) + накладные ~100.
RETAIN_EVENT_BYTES = 350

# --- Внутренние структуры JdsConnection (TcpServer) ------------------------
# Одно соединение: struct JdsConnection, Shared, receivers, 2 канала, TcpStream.
JDS_CONNECTION_FIXED_BYTES = 32 * KB
JDS_CONNECTION_THREADS = 2

# --- TaskRetain (создаётся у каждого Task) ---------------------------------
# FxSccHashMap + буфер журнала 16 КБ + структуры; канал bounded(16384)
# элементов RetainEvent (TaskRetain::BUFFER_SIZE = 16 * 1024).
TASK_RETAIN_FIXED_BYTES = 64 * KB
TASK_RETAIN_CHANNEL_CAPACITY = 16 * 1024

# --- PostgreSQL --------------------------------------------------------------
# Типовая оценка ОЗУ одного экземпляра PostgreSQL: shared_buffers (128 МБ по
# умолчанию) + несколько backend-процессов (~10 МБ каждый) + work_mem/WAL +
# буферы ОС под файлы БД. Одна база на инстанс.
DB_TYPICAL_BYTES = 256 * MB

# --- Эталонный Task (для extra_tasks и оценок) -----------------------------
TYPICAL_TASK_NODES = 300
TYPICAL_TASK_SUBS = 5
TYPICAL_TASK_CYCLE_MS = 10.0


# ============================================================================
# 3. СПРАВОЧНИК ПРОФИЛЕЙ СЕРВИСОВ
# ============================================================================

@dataclass(frozen=True)
class ServiceProfile:
    """Справочное потребление одного экземпляра сервиса."""

    title: str
    queue_kind: str
    queue_element_bytes: int
    queue_load_events: int       # предполагаемый объём очереди в нагруженном режиме
    queue_peak_events: int       # глубина при пике / завале
    queue_capacity: int          # 0 — без ограничения (иначе min(peak, capacity))
    fixed_bytes: int
    per_point_bytes: int
    per_node_bytes: int
    per_subscription_bytes: int
    per_retain_key_bytes: int
    threads: int
    db_factor: Any               # False/0 — без БД; True/1.0 — типовая PostgreSQL; число — доля
    extra_peak_bytes: int        # пиковый буфер, не зависящий от числа точек
    notes: str


SERVICE_PROFILES: Dict[str, ServiceProfile] = {
    # ------------------------------------------------------------------ MultiQueue
    "MultiQueue": ServiceProfile(
        title="MultiQueue",
        queue_kind="Point (in-queue, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=1500,
        queue_peak_events=20000,
        queue_capacity=0,
        fixed_bytes=16 * KB,
        per_point_bytes=0,
        per_node_bytes=0,
        per_subscription_bytes=260,
        per_retain_key_bytes=0,
        threads=1,
        db_factor=False,
        extra_peak_bytes=0,
        notes="sal-sync multi_queue.rs: rx_send HashMap<String, Sender<Point>>, "
              "Subscriptions (multicast FxDashMap<dest, Arc<Vec<(id, Sender)>>>), "
              "receiver_dictionary; 1 поток. На подписку: ключ dest (String ~84) + "
              "Arc<Vec<(usize, Sender)>> (~40 + 16 на получателя) + запись DashMap "
              "(~56) + запись в receiver_dictionary (~64) = ~260 Б. Пик in-queue — "
              "массовый выброс при восстановлении связи / смене режима (все точки "
              "разом) плюс несколько секунд предельного потока.",
    ),
    # ---------------------------------------------------------------- CacheService
    "CacheService": ServiceProfile(
        title="CacheService",
        queue_kind="Point (канал подписки MultiQueue, unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=1000,
        queue_peak_events=10000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=360,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=1,
        db_factor=False,
        extra_peak_bytes=0,
        notes="cache_service.rs: cache FxDashMap<String, Point> (dest -> Point). "
              "На точку: ключ String (~84) + Point (200) + запись DashMap (~56) "
              "= ~360 Б. Раз в retain-dely (30 s) store() делает sorted() (клон всех "
              "точек в Vec<(String, Point)> + FxIndexMap) и повторный клон в "
              "Vec<Point> — пик ~3x к кэшу (учтён в extra_peak в estimate). 1 поток. "
              "Пик очереди — пока идёт store()/запись файла, события копятся.",
    ),
    # --------------------------------------------------------------- ProfinetClient
    "ProfinetClient": ServiceProfile(
        title="ProfinetClient",
        queue_kind="Point (write-подписка Act, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=150,
        queue_peak_events=2000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=600,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=2,
        db_factor=False,
        extra_peak_bytes=0,
        notes="profinet_client.rs / profinet_db.rs: ProfinetDb.points "
              "IndexMap<String, Box<dyn ParsePoint>>; на точку — PointConf в "
              "конфиге (~400 с name/comment/address) + S7Parse* + FilterThreshold "
              "(~64) + FilterEmpty + запись IndexMap (~48) = ~600 Б. 2 потока "
              "(read/write) через scheduler. write-подписка на свои точки (Act) — "
              "multicast в MultiQueue. Пик очереди — пачка команд записи, пока "
              "S7-запрос выполняется.",
    ),
    # ------------------------------------------------------------------------ Task
    "Task": ServiceProfile(
        title="Task",
        queue_kind="Point (recv-queue, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=1000,
        queue_peak_events=15000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=0,
        per_node_bytes=700,
        per_subscription_bytes=260,
        per_retain_key_bytes=400,
        threads=1,
        db_factor=False,
        extra_peak_bytes=0,
        notes="task.rs / task_nodes.rs: nodes IndexMap<String, Rc<RefCell<TaskEvalNode>>>; "
              "на узел — fn-структура + Rc<RefCell<...>> + Dbg + кэш Point "
              "(FnInput/FnVar/FnChange/FnHold/FnSql/FnRecOpCycleMetric) = ~700 Б. "
              "Цикл обрабатывает 1 Point за итерацию; recv-queue — канал подписчика "
              "MultiQueue. Пик — Task с большим cycle (HistoryTask 1 s) не успевает "
              "разбирать поток подписанных точек за минуты. TaskRetain учитывается "
              "отдельно в estimate (+64 КБ, +1 поток, bounded-канал 16384).",
    ),
    # -------------------------------------------------------------------- ApiClient
    "ApiClient": ServiceProfile(
        title="ApiClient",
        queue_kind="SQL-Point (in-queue unbounded + RetainBuffer)",
        queue_element_bytes=SQL_POINT_BYTES,
        queue_load_events=500,
        queue_peak_events=15000,
        queue_capacity=0,  # фактически берётся max-length из конфига (10000)
        fixed_bytes=32 * KB,
        per_point_bytes=0,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=1,
        db_factor=True,
        extra_peak_bytes=0,
        notes="api_client.rs: unbounded recv; RetainBuffer<Point> с capacity = "
              "rx_max_len (10000, вытесняет с фронта); read_queue до 1000 точек "
              "за цикл (100 ms); SQL отправляется по одному через api-tools "
              "ApiRequest (TcpSocket.buf = 4 КБ, keep-alive). Пик — буфер "
              "заполнен целиком (10000) + очередь recv сверх буфера. Работает "
              "с PostgreSQL (db_factor=True).",
    ),
    # -------------------------------------------------------------------- TcpServer
    "TcpServer": ServiceProfile(
        title="TcpServer",
        queue_kind="JDS-кадр (TcpStreamWrite RetainBuffer, capacity = max-length)",
        queue_element_bytes=WIRE_FRAME_BYTES,
        queue_load_events=500,
        queue_peak_events=10000,
        queue_capacity=0,  # фактически берётся max-length из конфига (10000)
        fixed_bytes=32 * KB,
        per_point_bytes=0,
        per_node_bytes=0,
        per_subscription_bytes=260,
        per_retain_key_bytes=0,
        threads=1,  # поток listener'а; соединения учитываются отдельно
        db_factor=False,
        extra_peak_bytes=0,
        notes="tcp_server.rs / jds_cnnection.rs: listener + TcpServerConnections "
              "(DashMap). На каждое соединение: JdsConnection (2 потока: "
              "TcpReadAlive/TcpWriteAlive), req_reply_send unbounded, "
              "TcpStreamWrite RetainBuffer<Vec<u8>> capacity = rx_max_length "
              "(10000), подписка на ReqCon/ReqErr всех точек (2 x N записей "
              "multicast на клиента, ~260 Б каждая).",
    ),
    # ----------------------------------------------------------- Прочие из фабрики
    "TcpClient": ServiceProfile(
        title="TcpClient",
        queue_kind="Point (in_recv unbounded + TcpStreamWrite RetainBuffer)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=300,
        queue_peak_events=5000,
        queue_capacity=0,  # фактически берётся max-length из конфига
        fixed_bytes=32 * KB,
        per_point_bytes=0,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=3,
        db_factor=False,
        extra_peak_bytes=0,
        notes="tcp_client.rs: in_recv unbounded (channel::unbounded), 1 поток run "
              "(scheduler.spawn) + TcpReadAlive и TcpWriteAlive (каждый — свой "
              "поток через scheduler/thread::Builder), TcpStreamWrite "
              "RetainBuffer<Vec<u8>> capacity = rx_max_len. Своих точек не держит "
              "(points() пуст), подписки не поддерживает (panic).",
    ),
    "SlmpClient": ServiceProfile(
        title="SlmpClient",
        queue_kind="Point (write-подписка Act, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=150,
        queue_peak_events=2000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=600,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=3,
        db_factor=False,
        extra_peak_bytes=0,
        notes="slmp_client.rs / slmp_read.rs / slmp_write.rs / slmp_db.rs: "
              "3 потока (run + SlmpRead + SlmpWrite, каждый scheduler.spawn); "
              "SlmpDb.points IndexMap<String, Box<dyn ParsePoint>> — как "
              "ProfinetDb (~600 Б/точка); diagnosis FxIndexMap<DiagKeywd, "
              "DiagPoint> (Mutex).",
    ),
    "FrdmService": ServiceProfile(
        title="FrdmService",
        queue_kind="Point (канал подписки Inputs, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=300,
        queue_peak_events=5000,
        queue_capacity=0,
        fixed_bytes=128 * KB,
        per_point_bytes=400,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=12,
        db_factor=True,
        extra_peak_bytes=8 * MB,
        notes="frdm_service.rs + tasks (DashMap): infra::ApiClient (1 поток, "
              "unbounded канал, БД), update_db_settings (1 поток), Inputs (1 поток, "
              "inputs/listeners FxDashMap, ~400 Б/вход), RopeDeprecation (1 поток, "
              "unbounded канал Vec<(usize, f64)>, SQL ~4 КБ), RopeDefect на камеру "
              "(поток + FastUnion/FineUnion/FineScan спавнят ещё ~4–5 потоков; "
              "Image = OpenCV Mat ~1.3 МБ на кадр Gray 1280x1024 + копии Cropping/"
              "Gray — заложено 8 МБ на 2 камеры). Потоки: 4 базовых + 4 на камеру "
              "(заложено 12).",
    ),
    "VirtualDevice": ServiceProfile(
        title="VirtualDevice",
        queue_kind="Point (канал подписки MultiQueue, kanal::unbounded)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=500,
        queue_peak_events=10000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=400,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=2,
        db_factor=True,
        extra_peak_bytes=8 * MB,
        notes="virtual_device.rs / table.rs: 1 поток run (scheduler.spawn) + "
              "внутренний infra::ApiClient (1 поток, БД); Table хранит целиком "
              "WorkBook ODS (header/inputs/results FxIndexMap, ~400 Б/точка; "
              "WorkBook — заложено 8 МБ на типовую таблицу); api_client: "
              "Owner<Arc<ApiClient>>.",
    ),
    "VibroMonitor": ServiceProfile(
        title="VibroMonitor",
        queue_kind="Point (канал подписки EventValues + api_queue bounded(4096))",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=300,
        queue_peak_events=5000,
        queue_capacity=0,
        fixed_bytes=64 * KB,
        per_point_bytes=400,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=5,
        db_factor=True,
        extra_peak_bytes=8 * MB,
        notes="vibro_monitor.rs / vibro_adc.rs / vibro-core: infra::ApiClient "
              "(1 поток, БД), поток api_link (bounded(4096), String SQL ~300 Б), "
              "EventValues (1 поток, FxSccHashMap), VibroAdc на ADC IP (1 поток, "
              "блокирующий UdpClient без своего потока, samples chunk_size u16, "
              "VibroSensor в том же потоке). На датчик: ac_samples "
              "MirroredBuffer<u16> (2 x capacity, capacity = 3*Fs*60/200 — до "
              "1.15 МБ при 320 кГц), fft_buff MirroredBuffer<Complex<f32>> "
              "(2 x 8192 x 8 = 128 КБ), fft_window/order_samples (~64 КБ), окно "
              "Кайзера; заложено 8 МБ на несколько датчиков. Потоки: 3 + ADC IP "
              "(заложено 5).",
    ),
    "ProducerService": ServiceProfile(
        title="ProducerService",
        queue_kind="нет входящей очереди (источник точек)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=0,
        queue_peak_events=0,
        queue_capacity=0,
        fixed_bytes=16 * KB,
        per_point_bytes=200,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=1,
        db_factor=False,
        extra_peak_bytes=0,
        notes="history/producer_service.rs: 1 поток (scheduler.spawn), "
              "gen_points IndexMap<String, Box<PointGen>> (~200 Б/точка), "
              "отправка через send_to в MultiQueue. Входящей очереди нет.",
    ),
    # ------------------------------------------------------------ Профиль-заглушка
    "_Unknown": ServiceProfile(
        title="Неизвестный сервис",
        queue_kind="Point (оценка)",
        queue_element_bytes=POINT_BYTES,
        queue_load_events=500,
        queue_peak_events=5000,
        queue_capacity=0,
        fixed_bytes=32 * KB,
        per_point_bytes=0,
        per_node_bytes=0,
        per_subscription_bytes=0,
        per_retain_key_bytes=0,
        threads=1,
        db_factor=False,
        extra_peak_bytes=0,
        notes="Профиль по умолчанию для сервиса, не описанного в справочнике. "
              "Добавьте его в SERVICE_PROFILES (см. 'Как оценить профиль нового сервиса').",
    ),
}


# ============================================================================
# 4. ПАРСИНГ КОНФИГУРАЦИИ
# ============================================================================

def _freeze(value: Any) -> Any:
    """Делает значение hashable (для нескалярных ключей YAML)."""
    if isinstance(value, dict):
        return tuple(sorted((str(k), _freeze(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(x) for x in value)
    if isinstance(value, set):
        return tuple(sorted(_freeze(x) for x in value))
    return value


def _node_to_py(node: Any) -> Any:
    """Преобразует узел PyYAML в Python-структуру.

    Скаляры остаются строками (так проще разбирать "10 ms", "10000",
    "true", "rw" и т.п.). Нескалярные ключи (встречаются в config-НЭС.yaml:
    `{cot: Inf, history: rw}: []`) превращаются в кортеж — hashable.
    """
    if isinstance(node, yaml.MappingNode):
        result: Dict[Any, Any] = {}
        for k_node, v_node in node.value:
            key = _node_to_py(k_node)
            if isinstance(key, (dict, list, set)):
                key = _freeze(key)
            result[key] = _node_to_py(v_node)
        return result
    if isinstance(node, yaml.SequenceNode):
        return [_node_to_py(x) for x in node.value]
    # ScalarNode
    if node.tag == "tag:yaml.org,2002:null":
        return None
    return node.value


def load_yaml(path: str) -> Dict[str, Any]:
    """Читает YAML без падения на нескалярных ключах.

    Обычный `yaml.safe_load` падает на `{cot: Inf, history: rw}: []`
    с ошибкой "found unhashable key", поэтому используется `yaml.compose`.
    """
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    node = yaml.compose(text, Loader=yaml.SafeLoader)
    if node is None:
        return {}
    data = _node_to_py(node)
    return data if isinstance(data, dict) else {}


def _walk_keys(obj: Any) -> Iterable[Tuple[Any, Any]]:
    """Рекурсивно обходит все пары ключ-значение словарей."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from _walk_keys(x)


def _parse_cycle_ms(text: Any) -> Optional[float]:
    """'10 ms' -> 10.0, '1 s' -> 1000.0."""
    if text is None:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(ms|s|m)\b", str(text))
    if not m:
        return None
    value = float(m.group(1))
    unit = m.group(2)
    if unit == "ms":
        return value
    if unit == "s":
        return value * 1000.0
    return value * 60000.0


def _profinet_points(conf: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Точки ProfinetClient: блоки `db ...` -> `point ...`."""
    pts: List[Dict[str, Any]] = []
    for key, val in conf.items():
        if isinstance(key, str) and key.startswith("db ") and isinstance(val, dict):
            for pkey, pval in val.items():
                if isinstance(pkey, str) and pkey.startswith("point ") and isinstance(pval, dict):
                    pts.append(pval)
    return pts


def _profinet_diagnosis_points(conf: Dict[str, Any]) -> int:
    """Диагностические точки: блок `diagnosis` -> `point ...`."""
    diag = conf.get("diagnosis")
    if not isinstance(diag, dict):
        return 0
    return sum(1 for k in diag if isinstance(k, str) and k.startswith("point "))


def _in_queue_max_length(conf: Dict[str, Any]) -> int:
    """Возвращает max-length из любого блока `in queue <name>`."""
    for key, val in conf.items():
        if isinstance(key, str) and key.startswith("in queue ") and isinstance(val, dict):
            ml = val.get("max-length")
            if ml is not None:
                try:
                    return int(str(ml))
                except ValueError:
                    pass
    return 0


def _criteria_is_history_rw(criteria: Any) -> bool:
    """Проверяет критерий подписки на history: rw (в т.ч. нескалярный ключ)."""
    if isinstance(criteria, tuple):
        for k, v in criteria:
            if str(k) == "history" and str(v).lower() in ("rw", "readwrite"):
                return True
        return False
    if isinstance(criteria, str):
        return "history" in criteria and "rw" in criteria
    return False


@dataclass
class TaskInfo:
    name: str
    cycle_ms: Optional[float]
    nodes: int
    let_count: int
    retain_keys: int
    sql_nodes: int
    rec_op_nodes: int
    subscribed_points: int
    broadcast: bool


@dataclass
class ServiceInfo:
    kind: str
    name: str
    conf: Dict[str, Any]
    points: List[Dict[str, Any]] = field(default_factory=list)
    diagnosis_points: int = 0
    task: Optional[TaskInfo] = None
    queue_capacity: int = 0


@dataclass
class Model:
    paths: List[str]
    services: List[ServiceInfo]
    total_points: int = 0
    profinet_points: int = 0
    diagnosis_points: int = 0
    task_points: int = 0
    history_rw_points: int = 0
    # В конфиге задан services.retain.point.api -> PointRegistry пишет в БД.
    retain_point_api: bool = False


_FN_RE = re.compile(r"(?:^|\s)fn\s+(\S+)")


def _task_graph(conf: Dict[str, Any]) -> Tuple[int, int, int, int, int]:
    """Обходит граф Task и возвращает:
    (всего узлов, let-переменных, уникальных ключей Retain, Sql, RecOpCycleMetric).
    """
    nodes = 0
    lets = 0
    retains: set = set()
    sql_nodes = 0
    rec_op_nodes = 0
    for key, val in _walk_keys(conf):
        if not isinstance(key, str):
            continue
        text = key.strip()
        m = _FN_RE.search(text)
        if m:
            nodes += 1
            fn_name = m.group(1)
            if fn_name == "Retain" and isinstance(val, dict) and "key" in val:
                retains.add(str(val["key"]))
            elif fn_name == "Sql":
                sql_nodes += 1
            elif fn_name == "RecOpCycleMetric":
                rec_op_nodes += 1
        elif text.startswith("let "):
            nodes += 1
            lets += 1
    return nodes, lets, len(retains), sql_nodes, rec_op_nodes


def _task_subscribed_points(
    conf: Dict[str, Any], total_points: int, history_rw: int
) -> Tuple[int, bool]:
    """Возвращает (число multicast-записей подписки, broadcast-флаг)."""
    sub = conf.get("subscribe")
    if sub is None or isinstance(sub, str):
        return 0, True
    if not isinstance(sub, dict):
        return 0, True
    total = 0
    for _service, spec in sub.items():
        if isinstance(spec, list):
            # [] — подписка на всё (broadcast), multicast-записей нет
            continue
        if isinstance(spec, dict):
            for criteria, names in spec.items():
                if isinstance(names, list) and len(names) > 0:
                    total += len(names)
                elif _criteria_is_history_rw(criteria):
                    total += history_rw
                else:
                    total += total_points
    return total, total == 0


def _task_export_points(conf: Dict[str, Any]) -> int:
    """Число точек, объявленных в графе Task (`conf point <Name>`)."""
    count = 0
    for key, _val in _walk_keys(conf):
        if isinstance(key, str) and key.strip().startswith("conf point "):
            count += 1
    return count


def build_model(paths: List[str]) -> Model:
    """Читает конфиги и строит модель приложения."""
    services: List[ServiceInfo] = []
    retain_point_api = False
    for path in paths:
        doc = load_yaml(path)
        services_conf = doc.get("services")
        if isinstance(services_conf, dict):
            retain = services_conf.get("retain")
            if (
                isinstance(retain, dict)
                and isinstance(retain.get("point"), dict)
                and retain["point"].get("api")
            ):
                retain_point_api = True
        for key, val in doc.items():
            if isinstance(key, str) and key.startswith("service "):
                parts = key.split()
                kind = parts[1] if len(parts) > 1 else "Unknown"
                name = parts[2] if len(parts) > 2 else kind
                if not isinstance(val, dict):
                    val = {}
                services.append(ServiceInfo(kind=kind, name=name, conf=val))

    model = Model(paths=paths, services=services, retain_point_api=retain_point_api)

    # Первый проход: точки Profinet + диагностика + точки Task (Export).
    for svc in services:
        if svc.kind == "ProfinetClient":
            svc.points = _profinet_points(svc.conf)
            svc.diagnosis_points = _profinet_diagnosis_points(svc.conf)
            model.profinet_points += len(svc.points)
            model.diagnosis_points += svc.diagnosis_points
            model.history_rw_points += sum(
                1 for p in svc.points if str(p.get("history", "")).lower() == "rw"
            )
        elif svc.kind == "Task":
            model.task_points += _task_export_points(svc.conf)
        elif svc.kind in ("ApiClient", "TcpServer"):
            svc.queue_capacity = _in_queue_max_length(svc.conf)

    model.total_points = (
        model.profinet_points + model.diagnosis_points + model.task_points
    )

    # Второй проход: графы и подписки Task.
    for svc in services:
        if svc.kind != "Task":
            continue
        nodes, lets, retain_keys, sql_nodes, rec_op_nodes = _task_graph(svc.conf)
        subscribed, broadcast = _task_subscribed_points(
            svc.conf, model.total_points, model.history_rw_points
        )
        svc.task = TaskInfo(
            name=svc.name,
            cycle_ms=_parse_cycle_ms(svc.conf.get("cycle")),
            nodes=nodes,
            let_count=lets,
            retain_keys=retain_keys,
            sql_nodes=sql_nodes,
            rec_op_nodes=rec_op_nodes,
            subscribed_points=subscribed,
            broadcast=broadcast,
        )
    return model


# ============================================================================
# 5. РАСЧЁТ
# ============================================================================

@dataclass
class Row:
    name: str
    kind: str
    normal: int
    peak: int
    queue_load: int
    queue_peak: int
    threads: int


@dataclass
class Report:
    rows: List[Row]
    globals: List[Tuple[str, int, int]]  # (название, норма, пик)
    normal: int
    peak: int
    recommended: int
    service_threads: int
    thread_pool_workers: int


def _profile(kind: str) -> ServiceProfile:
    return SERVICE_PROFILES.get(kind, SERVICE_PROFILES["_Unknown"])


def _db_factor(value: Any) -> float:
    """Приводит поле db_factor к числу: False/None -> 0, True -> 1.0, число -> float."""
    if value is True:
        return 1.0
    if value is False or value is None:
        return 0.0
    return max(0.0, float(value))


def _next_pow2(value: float) -> int:
    if value <= 1:
        return 1
    return int(2 ** math.ceil(math.log2(value)))


def _make_extra_task(index: int) -> ServiceInfo:
    """Типовой дополнительный Task (History/Recorder) для extra_tasks."""
    return ServiceInfo(
        kind="Task",
        name="ExtraTask#%d" % index,
        conf={},
        task=TaskInfo(
            name="ExtraTask#%d" % index,
            cycle_ms=TYPICAL_TASK_CYCLE_MS,
            nodes=TYPICAL_TASK_NODES,
            let_count=0,
            retain_keys=0,
            sql_nodes=10,
            rec_op_nodes=0,
            subscribed_points=TYPICAL_TASK_SUBS,
            broadcast=False,
        ),
    )


def estimate(model: Model, params: Dict[str, Any]) -> Report:
    load = max(0.0, float(params.get("load_level", 1.0)))
    clients = max(0, int(params.get("clients", 0)))
    extra = max(0, int(params.get("extra_tasks", 0)))

    services: List[ServiceInfo] = list(model.services)
    for i in range(extra):
        services.append(_make_extra_task(i + 1))

    # Суммарное число записей multicast в MultiQueue:
    #   ProfinetClient.write — подписка на свои точки (Act);
    #   Task — число подписанных точек (если не broadcast);
    #   TcpServer/JdsConnection — 2 x N (ReqCon, ReqErr) на каждого клиента.
    multicast_entries = 0
    for svc in services:
        if svc.kind == "ProfinetClient":
            multicast_entries += len(svc.points)
        elif svc.kind == "Task" and svc.task is not None and not svc.task.broadcast:
            multicast_entries += svc.task.subscribed_points
        elif svc.kind == "TcpServer":
            multicast_entries += 2 * model.total_points * clients

    rows: List[Row] = []
    total_threads = 0

    for svc in services:
        prof = _profile(svc.kind)
        cap = svc.queue_capacity if svc.queue_capacity > 0 else prof.queue_capacity
        q_load = int(round(prof.queue_load_events * load))
        q_peak = int(round(prof.queue_peak_events * load))
        if cap > 0:
            q_peak = min(q_peak, cap)

        base = prof.fixed_bytes + prof.threads * THREAD_RSS_BYTES
        n_points = 0
        n_nodes = 0
        n_subs = 0
        n_retain = 0
        extra_peak = 0
        threads = prof.threads

        if svc.kind == "ProfinetClient":
            n_points = len(svc.points) + svc.diagnosis_points
            n_subs = len(svc.points)
        elif svc.kind == "Task":
            task = svc.task
            if task is not None:
                n_nodes = task.nodes
                n_retain = task.retain_keys
                if not task.broadcast:
                    n_subs = task.subscribed_points
            # TaskRetain создаётся у каждого Task: постоянная часть + поток.
            # Bounded-канал на 16384 события закладываем в пик только если
            # в графе есть `fn Retain` (иначе в канал никто не пишет).
            base += TASK_RETAIN_FIXED_BYTES + THREAD_RSS_BYTES
            threads += 1
            if n_retain > 0:
                extra_peak += TASK_RETAIN_CHANNEL_CAPACITY * RETAIN_EVENT_BYTES
        elif svc.kind == "CacheService":
            n_points = model.total_points
            # store(): sorted() + повторный клон всех точек (пик ~3x к кэшу)
            extra_peak = 2 * prof.per_point_bytes * n_points
        elif svc.kind == "MultiQueue":
            n_subs = multicast_entries
        elif svc.kind == "TcpServer":
            # Слушатель (fixed + threads) + соединения по числу клиентов.
            conn_base = (
                JDS_CONNECTION_FIXED_BYTES
                + JDS_CONNECTION_THREADS * THREAD_RSS_BYTES
                + 2 * model.total_points * prof.per_subscription_bytes
            )
            conn_normal = conn_base + q_load * prof.queue_element_bytes
            conn_peak = conn_base + q_peak * prof.queue_element_bytes
            normal = base + clients * conn_normal
            peak = base + clients * conn_peak + prof.extra_peak_bytes
            threads += clients * JDS_CONNECTION_THREADS
            total_threads += threads
            rows.append(
                Row(
                    name=svc.name,
                    kind=svc.kind,
                    normal=normal,
                    peak=peak,
                    queue_load=q_load,
                    queue_peak=q_peak,
                    threads=threads,
                )
            )
            continue

        common = (
            base
            + prof.per_point_bytes * n_points
            + prof.per_node_bytes * n_nodes
            + prof.per_subscription_bytes * n_subs
            + prof.per_retain_key_bytes * n_retain
        )
        normal = common + q_load * prof.queue_element_bytes
        peak = (
            common
            + q_peak * prof.queue_element_bytes
            + extra_peak
            + prof.extra_peak_bytes
        )

        total_threads += threads
        rows.append(
            Row(
                name=svc.name,
                kind=svc.kind,
                normal=normal,
                peak=peak,
                queue_load=q_load,
                queue_peak=q_peak,
                threads=threads,
            )
        )

    # Глобальные статьи.
    workers = THREAD_POOL_BASE_WORKERS
    while workers < total_threads and workers < THREAD_POOL_DEFAULT_CAPACITY:
        workers *= 2
    thread_pool_bytes = workers * THREAD_RSS_BYTES
    point_registry_bytes = (
        POINT_REGISTRY_FIXED_BYTES + POINT_CONF_BYTES * model.total_points
    )

    globals_: List[Tuple[str, int, int]] = [
        ("Процесс (бинарник, glibc, логгер, каркас)", PROCESS_BASE_BYTES, PROCESS_BASE_BYTES),
        ("ThreadPool, воркеров: %d" % workers, thread_pool_bytes, thread_pool_bytes),
        ("PointRegistry (%d точек)" % model.total_points, point_registry_bytes, point_registry_bytes),
    ]

    # ОЗУ PostgreSQL: одна база на инстанс, берётся максимальный db_factor
    # среди используемых сервисов и умножается на глобальный LOAD_PARAMS["db_factor"].
    # PointRegistry тоже пишет в БД, если в конфиге задан retain.point.api.
    db_mult = 1.0 if model.retain_point_api else 0.0
    for svc in services:
        db_mult = max(db_mult, _db_factor(_profile(svc.kind).db_factor))
    db_scale = max(0.0, float(params.get("db_factor", 1.0)))
    db_bytes = int(DB_TYPICAL_BYTES * db_scale * db_mult)
    if db_bytes > 0:
        globals_.append(
            (
                "PostgreSQL (типовая оценка x %.2f)" % (db_scale * db_mult),
                db_bytes,
                db_bytes,
            )
        )

    normal = sum(g[1] for g in globals_) + sum(r.normal for r in rows)
    peak = sum(g[2] for g in globals_) + sum(r.peak for r in rows)
    recommended = _next_pow2(peak * 1.5)

    return Report(
        rows=rows,
        globals=globals_,
        normal=normal,
        peak=peak,
        recommended=recommended,
        service_threads=total_threads,
        thread_pool_workers=workers,
    )


# ============================================================================
# 6. ВЫВОД
# ============================================================================

def _mb(value: float) -> str:
    return "%.1f" % (value / MB)


def _estimate_analog_rate(model: Model, ratio: float) -> float:
    """Оценка потока событий от аналоговых точек после threshold-фильтра, соб/с.

    Частота опроса точки = 1000 / cycle_ms Profinet-клиента.
    Доля отсчётов, проходящих фильтр, задаётся analog_pass_ratio.
    """
    rate = 0.0
    for svc in model.services:
        if svc.kind != "ProfinetClient":
            continue
        cycle_ms = _parse_cycle_ms(svc.conf.get("cycle")) or 100.0
        freq = 1000.0 / cycle_ms
        analog = sum(
            1
            for p in svc.points
            if str(p.get("type", "")).lower() in ("real", "double")
        )
        rate += analog * freq * ratio
    return rate


def print_report(
    model: Model,
    report: Report,
    params: Dict[str, Any],
    verbose: bool = False,
) -> None:
    print("=" * 96)
    print("  cma-server: оценка оперативной памяти")
    print("=" * 96)
    print("Конфигурация: %s" % " + ".join(os.path.basename(p) for p in model.paths))
    kinds = Counter(svc.kind for svc in model.services)
    print(
        "Сервисов: %d (%s)"
        % (
            len(model.services),
            ", ".join("%s: %d" % (k, v) for k, v in sorted(kinds.items())),
        )
    )
    print(
        "Точек: %d (Profinet: %d, диагностика: %d, Task: %d; history rw: %d)"
        % (
            model.total_points,
            model.profinet_points,
            model.diagnosis_points,
            model.task_points,
            model.history_rw_points,
        )
    )
    print(
        "Нагруженность: load_level=%.1f, clients=%d, extra_tasks=%d, "
        "analog_pass_ratio=%.2f, db_factor=%.2f"
        % (
            params.get("load_level", 1.0),
            params.get("clients", 0),
            params.get("extra_tasks", 0),
            params.get("analog_pass_ratio", 0.0),
            params.get("db_factor", 1.0),
        )
    )
    print()

    header = "%-22s %-14s %10s %10s %14s %8s" % (
        "Сервис", "Тип", "Норма,МБ", "Пик,МБ", "Очередь(норм/пик)", "Потоки"
    )
    print("-" * 96)
    print(header)
    print("-" * 96)
    for row in report.rows:
        print(
            "%-22s %-14s %10s %10s %14s %8d"
            % (
                row.name[:22],
                row.kind[:14],
                _mb(row.normal),
                _mb(row.peak),
                "%d / %d" % (row.queue_load, row.queue_peak),
                row.threads,
            )
        )
    print("-" * 96)
    print("Глобальные статьи:")
    for name, g_normal, g_peak in report.globals:
        print(
            "  %-44s %10s %10s"
            % (name, _mb(g_normal), _mb(g_peak))
        )
    print("-" * 96)
    print()
    print("ИТОГО по процессу:")
    print("  Норма (штатный режим):            %8s МБ" % _mb(report.normal))
    print("  Пик (нагруженный режим/завал):    %8s МБ" % _mb(report.peak))
    print("  Запас (пик x 1.5):                %8s МБ" % _mb(report.peak * 1.5))
    print(
        "  Рекомендуемый лимит (степень 2):  %8d МБ"
        % (report.recommended // MB)
    )
    print()

    # Диагностика пропускной способности Task и ApiClient.
    ratio = float(params.get("analog_pass_ratio", 0.0))
    total_rate = _estimate_analog_rate(model, ratio)
    print(
        "Оценка потока от аналоговых точек (после threshold): ~%.0f соб/с "
        "(analog_pass_ratio=%.2f)" % (total_rate, ratio)
    )
    print("Проверка пропускной способности (справочно):")
    for svc in model.services:
        if svc.kind == "Task" and svc.task is not None and svc.task.cycle_ms:
            budget = 1000.0 / svc.task.cycle_ms
            share = (
                svc.task.subscribed_points / model.total_points
                if model.total_points
                else 0.0
            )
            expected = total_rate * share
            print(
                "  %-14s cycle=%-8s бюджет ~%.0f соб/с, подписка: %d точек, "
                "ожидаемый поток ~%.1f соб/с"
                % (
                    svc.name,
                    ("%.0f ms" % svc.task.cycle_ms),
                    budget,
                    svc.task.subscribed_points,
                    expected,
                )
            )
            if expected > budget:
                print(
                    "    ВНИМАНИЕ: оценка потока выше бюджета Task. При частых "
                    "изменениях подписанных точек очередь будет расти."
                )
        elif svc.kind == "ApiClient":
            cycle_ms = _parse_cycle_ms(svc.conf.get("cycle"))
            if cycle_ms:
                budget = 1000.0 / cycle_ms * 1000.0  # до 1000 точек за цикл
                print(
                    "  %-14s cycle=%-8s до ~%.0f SQL/с (фактически ограничено БД), "
                    "буфер %d"
                    % (
                        svc.name,
                        "%.0f ms" % cycle_ms,
                        budget,
                        svc.queue_capacity,
                    )
                )
    print()

    if verbose:
        print("Справочник очередей (нагруженный режим / пик), из SERVICE_PROFILES:")
        print("-" * 96)
        print(
            "%-16s %-10s %-10s %-10s %-8s %-8s %s"
            % ("Тип", "Элемент", "Норма", "Пик", "Потоки", "БД", "Очередь")
        )
        print("-" * 96)
        for kind, prof in sorted(SERVICE_PROFILES.items()):
            print(
                "%-16s %-10d %-10d %-10d %-8d %-8s %s"
                % (
                    kind,
                    prof.queue_element_bytes,
                    prof.queue_load_events,
                    prof.queue_peak_events,
                    prof.threads,
                    "%.1f" % _db_factor(prof.db_factor),
                    prof.queue_kind[:40],
                )
            )
        print()


SCENARIOS: List[Tuple[str, Dict[str, Any]]] = [
    ("1 клиент", {"clients": 1}),
    ("2 клиента", {"clients": 2}),
    ("2 клиента + 1 Task", {"clients": 2, "extra_tasks": 1}),
    ("2 клиента + 2 Task", {"clients": 2, "extra_tasks": 2}),
    ("пик: 2 клиента, load=2.0", {"clients": 2, "load_level": 2.0}),
    ("2 клиента, БД не учитывать", {"clients": 2, "db_factor": 0.0}),
]


def print_scenarios(model: Model, params: Dict[str, Any]) -> None:
    print("=" * 96)
    print("  Сценарии (разное число сервисов и нагруженность)")
    print("=" * 96)
    print(
        "%-28s %10s %10s %12s"
        % ("Сценарий", "Норма,МБ", "Пик,МБ", "Лимит,МБ")
    )
    print("-" * 96)
    for title, overrides in SCENARIOS:
        p = dict(params)
        p.update(overrides)
        rep = estimate(model, p)
        print(
            "%-28s %10s %10s %12d"
            % (
                title,
                _mb(rep.normal),
                _mb(rep.peak),
                rep.recommended // MB,
            )
        )
    print()


# ============================================================================
# 7. ТОЧКА ВХОДА
# ============================================================================

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Оценка оперативной памяти cma-server по YAML-конфигурации.",
    )
    parser.add_argument(
        "-c",
        "--config",
        action="append",
        help="YAML-конфиг (можно несколько). По умолчанию — два файла НЭС.",
    )
    parser.add_argument(
        "--load",
        type=float,
        default=LOAD_PARAMS["load_level"],
        help="Коэффициент нагруженности (1.0 — штатно, 2.0 — высокая, 3.0 — предел).",
    )
    parser.add_argument(
        "--clients",
        type=int,
        default=LOAD_PARAMS["clients"],
        help="Число JDS-клиентов (1..2).",
    )
    parser.add_argument(
        "--extra-tasks",
        type=int,
        default=LOAD_PARAMS["extra_tasks"],
        help="Число дополнительных Task-сервисов (History/Recorder).",
    )
    parser.add_argument(
        "--analog-pass",
        type=float,
        default=LOAD_PARAMS["analog_pass_ratio"],
        help="Доля аналоговых отсчётов, проходящих threshold-фильтр (0..1).",
    )
    parser.add_argument(
        "--db-factor",
        type=float,
        default=LOAD_PARAMS["db_factor"],
        help="Учёт ОЗУ PostgreSQL: 0 — не учитывать, 1.0 — типовая оценка, >1 — увеличить.",
    )
    parser.add_argument(
        "--scenarios",
        "-s",
        action="store_true",
        help="Показать таблицу сценариев (1/2 клиента, доп. Task, пик).",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Показать справочник очередей.",
    )
    args = parser.parse_args(argv)

    paths = args.config if args.config else DEFAULT_CONFIGS
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        print("Ошибка: файл(ы) не найдены:", ", ".join(missing), file=sys.stderr)
        return 2

    params: Dict[str, Any] = {
        "load_level": args.load,
        "clients": args.clients,
        "extra_tasks": args.extra_tasks,
        "analog_pass_ratio": args.analog_pass,
        "db_factor": args.db_factor,
    }

    model = build_model(paths)
    report = estimate(model, params)
    print_report(model, report, params, verbose=args.verbose)
    if args.scenarios:
        print_scenarios(model, params)
    return 0


if __name__ == "__main__":
    sys.exit(main())
