# CMA Server

Handling data on fly

- Designed to collect any kind of data from connected devices via any kind of communication protocols
- Make some declarative computation on the data received from connected devices
- Share collected / computed data to the clients
- Stores collected / computed data to the disk / database

## Basic functions (embedded)

- [ ] receives data points from the connected devices:
  - [x] `ProfinetClient` - connectivity with the Siemens devices via profinet
- [X] `MultiQueue` service - destribute data points to the intrnal serveces suscribed on
- [ ] destribute data points to the external clients:
  - [x] `TcpServer` - released
  - [ ] `UdpServer`
  - [ ] Additional protocols...
    - [x] `ProfinetClient`
    - [x] `SlmpClient`
    - [ ] `ModbusTcp`
- [x] [Task](#1-task-service) service - configurable computation
- [x] `ApiClient` service - stores some data into the database
- [x] `Plot` - Displaying values of the `Task` service on the Y(t) diagram, useful in the testing

  To activate fn `Plot` use:

  - `cargo test --features=plot` or
  - `cargo run --features=plot`

---

## Additional functions (built on basic)

- [History service](#2-history-service) - simple storing events into the database
- [Fault Recorder Service](#3-fault-recorder-service) - store operating cycle and standart fault recorder information into the database

---

## CLI

`cma-server [OPTIONS]`

| Argument | Description |
| --- | --- |
| `-c, --config <FILE>...` | Paths to configuration files separated by spaces. Defaults to `config.yaml` in the current directory |
| `--clear` | Clear the terminal at startup |
| `--log-level <LEVEL>` | Logging level: `info` (default), `debug`, `trace`, `warn`, `error`, `off` |
| `-h, --help` | Print help |
| `-V, --version` | Print version |

Examples:

- `cma-server --config my-conf.yaml`
- `cma-server --config my-conf.yaml cma-recorder.yaml`
- `cma-server --log-level debug --clear`
- `cargo run --release -- --log-level debug`
- `cargo run --release -- --config my-conf.yaml cma-recorder.yaml`

---


## Threshold | Рекомендации по подбору значений

### Принципы классификации (3 вопроса)

1. **Критична ли потеря единичного изменения?** Если да (счётчики, дискретные позиции, коды состояний, команды), то фильтр отключаем.
2. **Какой характер у шума и шкалы** Шум аддитивный (постоянный по уровню) или мультипликативный (растёт со значением)?
  - Шум постоянный по всей шкале (аддитивный) или сигнал переходит через ноль → абсолютный порог от полного диапазона (threshold = pct / 100 * span).
  - Шум растёт пропорционально значению (мультипликативный) и диапазон широкий (на порядки) → относительный порог от текущего значения с защитным минимумом.
  - Если сигнал меняет знак (например, температура -20…+20 °C или переток мощности), даже при мультипликативном шуме лучше брать абсолютный порог от span, иначе около нуля понадобится очень тщательный подбор «пола»
3. **Какова роль сигнала в системе?**
  - Защиты и блокировки: максимальная чувствительность, `tau` не задавать (мгновенная фиксация без накопления), `pct = 0.1–0.3 %`.
  - Регулирование и оперативный контроль: высокая чувствительность, `tau = 0.5–2 с`, `pct = 0.2–0.5 %`.
  - Общий мониторинг и архив трендов: средняя/низкая чувствительность, `tau = 2–100 с`, `pct = 0.5–2.0 %` (по таблице ниже).

    $$ threshold = span · pct/100 $$

  - **Span**: Размах или полный диапазон измерения. Разность между верхним и нижним пределом измерения. Важно учитывать именно алгебраическую разность с учетом знака, например, для шкалы от -50℃ до +150℃ размах span = 150 - (-50) = 200℃.
  - **pct**: Процентная апертура / Относительный порог. Безразмерная величина в процентах `0 %` до `100 %`, определяющая требуемую чувствительность фильтрации. В метрологии этот показатель напрямую соотносится с классом точности измерительного канала (например, если погрешность датчика составляет `0.5 %`, нет смысла ставить порог фильтрации меньше.
  - Пример: давление 0–250 бар, 0.4 % → `threshold: 1.0`; скорость 0–1500 об/мин, 1.5 % → `threshold: 22.5`.


### Сигналы по чувствительности

| Чувствительность | `threshold` | `tau` | `factor,<br>1/сек` | Примеры | Поведение |
|---|---|---|---|---|---|
| **G0<br>Точное значение, без фильтра** | `filters` не задавать (или `threshold: 0.0`) | — | — | Значения `Bool`, счётчики циклов/штук/метров, позиция энкодера, номер шага программы, регистры команд/уставок, коды состояний, флаги |проходит любое изменение; `FilterEmpty` |
| **G1<br>Высокая чувствительность** | 0.1–0.5 % span | 0.5 .. 2 с | 0.5–2.0 | давление/момент/ток/скорость в контуре, положение штока, усилие, угол LVDT | значимые изменения — мгновенно; шум ниже порога отсекается |
| **G2<br>Средняя** | 0.5–1 % span | 2 .. 10 с | 0.1–0.5 | температуры, расход, уровень, обороты, RMS вибрации | большие — сразу; малые устойчивые — через `T = tau · threshold / \|d\|` |
| **G3<br>Низкая / сжатие трендов** | 1–2 % span (или адаптивно, как в `cma-recorder.yaml`) | 10 .. 100 с | 0.01–0.1 | медленные температуры, уровни, тренды | сильное подавление шума; устойчивые изменения доставляются с задержкой |
| G4<br>Относительный порог<br>(не реализован) | пол 0.1–0.5 % span + `relative` 0.005–0.02 (0.5–2 %) | как в G1–G3 | как в G1–G3 | момент/скорость/расход/вибрация в % от уровня, давление при широком диапазоне | `limit = max(threshold, relative·\|last\|)` |

### Признаки сигналов по чувствительности

- **G0. Точное значение, без фильтра**: единичный отсчёт — факт; целочисленное/кодированное; шума по природе нет
- **G1. Высокая чувствительность**: участвует в управлении/защите; задержка недопустима; аддитивный шум мал
- **G2. Средняя**: технологический мониторинг и тренд; шум заметен; задержка 0.5–2 с допустима
- **G3. Низкая / сжатие трендов**: только история/мониторинг; задержка в секунды допустима
- **G4. Относительный порог**: шум пропорционален значению; широкий диапазон; есть околонулевые значения

### Как понимать `tau` и `factor`

> в конфигурации сервиса `Task` параметр `tau` пока не поддерживается, все еще используем `factor = 1 / tau`.

- `tau` не задан (или `0s`) — только абсолютный порог: значение проходит сразу при `|Δ| > threshold`.
- `tau > 0` — добавляется интегратор: большие изменения (`|Δ| > threshold`) проходят сразу,
  малое устойчивое отклонение накапливается и проходит, когда интеграл превысит `threshold`.
- `tau` задаётся длительностью: `500ms`, `1s`, `2m` (единицы `ns / us / ms / s / m / h`).
- `factor = 1 / tau` — скорость накопления, 1/с (устарел, вычисляется из `tau` везде кроме сервиса `Task`).

$ T = \frac{tau \cdot threshold}{|d|}\ \text{с} $

`tau` — время, за которое отклонение, равное порогу (`|d| = threshold`), накопится до срабатывания.

| Категория | `tau` | `T`<br>при `d = 0.5·threshold` | `T`<br>при `d = 0.1·threshold` |
|---|---|---|---|
| Высокая | 0.5..2 с | 1..4 с | 5..20 с |
| Средняя | 2..10 с | 4..20 с | 20..100 с |
| Низкая | 10..100 с | 20..200 с | 100..1000 с |

- Предел: `tau > 600 с` — `max_dt` срезается до 240 с; `tau` не должна быть меньше 5–10 шагов опроса.
- Шум `|Δ| ≤ 0.05·threshold` не накапливается; возврат сигнала в эту зону сбрасывает накопленное.
- После паузы в накопление засчитывается не более `0.4 · tau` с (защита от всплесков).
- Для `Int`-сигналов задавать целое `threshold` (иначе `22.5` даёт фактический порог 23).

---

## Function diagram

```mermaid
flowchart LR;
    subgraph Backend
        subgraph CMA
            cmaServer[CMA Server];
        end

        subgraph Database
            apiServer((API Server</p>));
            db[(Database)];
        end

        subgraph FaultRecorder[Fault Recorder]
            subgraph Interfaces
                cmaServerRust[CMA Server];
                cmaClient[CMA Client];
                apiClient[API Client];
                profinetClient[Profinet<br>Client];
                udtClient[UDP<br>Client];
            end

            dataCache(("Poont Queue<br>Point Pipe"));
            subgraph Task
                task1[Task<br>Operating Cycle];
                task2[Task<br>Fault Detection];
                task3[Task<br>Additional];
                faultDetectionMetrics1[Metrics];
                faultDetectionMetrics2[Metrics];
                operatingCycleMetrics1[Metrics];
                operatingCycleMetrics2[Metrics];
                additionalMetrics1[Metrics];
                additionalMetrics2[Metrics];
                faultDetectionFunctions1[Functions];
                faultDetectionFunctions2[Functions];
                operatingCycleFunctions1[Functions];
                operatingCycleFunctions2[Functions];
                additionalfunctions1[Functions];
                additionalfunctions2[Functions];
            end
        end

        db <--> apiServer;
        apiClient<--->|point|task1;
        apiClient<--->|point|task2;

        cmaServer --> cmaClient;
        cmaClient --> dataCache;
        apiClient <--> |json|apiServer;

        dataCache <--> |point| task1;
        dataCache <--> |point| task2;
        dataCache <--> |point| task3;
        task1 <--> |sql| operatingCycleMetrics1;
        task1 <--> |sql| operatingCycleMetrics2;
        task2 <--> |sql| faultDetectionMetrics1
        task2 <--> |sql| faultDetectionMetrics2
        task3 <--> |sql| additionalMetrics1
        task3 <--> |sql| additionalMetrics2
        additionalMetrics1 <--> |value| additionalfunctions1
        additionalMetrics2 <--> |value| additionalfunctions2
        faultDetectionMetrics1 <--> |value| faultDetectionFunctions1
        faultDetectionMetrics2 <--> |value| faultDetectionFunctions2
        operatingCycleMetrics1 <--> |value| operatingCycleFunctions1
        operatingCycleMetrics2 <--> |value| operatingCycleFunctions2
    end
classDef gray fill:#DCDCDC,stroke:#DCDCDC,stroke-width:2px;
classDef lightBlue fill:#D3DCFF,stroke:#DCDCDC,stroke-width:2px;
classDef green fill:#DEFFD3,stroke:#333,stroke-width:2px;
classDef orange fill:#f96,stroke:#333,stroke-width:4px;
class Backend gray
class Interfaces lightBlue
class CMA green
%% class di orange    
```

---

## 1 Task service

### Overview

Service provides configurable in the yaml computations.  
Consists of number of computation nodes. Each node consists of number of functions.  
The computation value - is point {type, value, tumestamp, status}  
Each computation cycle sequentally calls computation nodes of the task
in the order defined in the configuration.
So variables used in the task must be defined earlier then used.  
The computations can be executed:

- periodically with configured cycle time (min 10ms for now)
- event-trigger, computation node will be performed if at least one if it's input received new point

### Coverage

#### Ready to use functions

- **Математика:**
    - ✅ `Add`
    - ✅ `Sub`
    - ✅ `Mul`
    - ✅ `Div`
    - ✅ `Pow`
- **Логика и сравнение:**
    - ✅ `Ge` (>=)
    - ✅ `Gt` (>)
    - ✅ `Le` (<=)
    - ✅ `Lt` (<)
    - ✅ `Eq` (==)
    - ✅ `Ne` (!=)
    - ✅ `Or` (||)
    - ✅ `And` (&&)
    - NotImpl `BitOr`
    - NotImpl `BitAnd`
    - ✅`Not`
- **Таймеры и триггеры:**
    - ✅ `Timer`
    - ✅ `TimerOnDelay`
    - ✅ `TimerOffDelay`
    - ✅ `RisingEdge`
    - ✅ `FallingEdge`.
- **Обработка сигналов и фильтрация:**
    - ✅ `Threshold`
    - ✅ `Select` (`Filter`)
    - ✅ `IsChangedValue`
    - ✅ `Hold` (`KeepValid`).
    - ✅ `FnPointId`
- **Агрегация и приведение типов:**
    - ✅ `Average`
    - ✅ `Max`
    - ✅ `Min`
    - ✅ `Acc`
    - ✅ `PiecewiseLineApprox`.
    - ✅ `ToInt`
- **Состояние (State):**
    - ✅ `Retain`.
        - ✅ `TaskRetain`
        - ✅ `RetainRead`
        - ✅ `RetainWrite`
- **Потребители:**
    - ✅ `Sql` (SqlMetric)
    - ✅ `Export`
    - ✅ `ToApiQueue`
    - ✅ `RecOpCycleMetric`

#### Full list of defined functions, no in the refactoring stage
<details>
  <summary>Expand</summary>

- **Базовая математика и логика (Math & Logic)**
    - ✅ `Add`, `Sub`, `Mul`, `Div`, `Pow`, `Max` — базовые арифметические операции.
    - ✅ `Gt`, `Ge`, `Eq`, `Le`, `Lt`, `Ne` — компараторы.
    - ✅ `BitAnd`, `BitOr`, `BitXor`, `BitNot` — битовые операции.
    - ✅ `Min`, `Max` — поиск минимума, максимума
    - ❌ `Mod` — остаток от деления (критично для циклических расчетов).
    - ❌ `Abs` — модуль числа.
    - ❌ `Sqrt` — квадратный корень.
    - ❌ `Sin`, `Cos`, `Tan`, `Asin`, `Acos`, `Atan` — базовая тригонометрия (нужна для сложной кинематики, например, кранов).
    - ❌ `Log`, `Ln`, `Exp` — логарифмы и экспоненты.
    - ❌ `Select` / `Mux` — мультиплексор (переключение входов по условию).
    - ❌ `LogicalAnd`, `LogicalOr` — строгие логические операторы для Bool (если битовые не делают короткое замыкание).
- **Триггеры, память и состояния (State & Triggers)**
    - ✅ `RisingEdge` (R_TRIG), `FallingEdge` (F_TRIG) — детекторы фронтов.
    - ✅ `Retain` — энергонезависимая память в рамках узла.
    - ✅ `Acc` — аккумулятор (накопитель).
    - ✅ `IsChangedValue`, `KeepValid` — удержание статуса.
    - ✅ `Count` — счетчик срабатываний.
    - ❌ `RS_FlipFlop` / `SR_FlipFlop` — триггеры с приоритетом сброса или установки.
    - ❌ `Latch` — фиксация значения по управляющему сигналу до явного сброса.
- **Таймеры и время (Timers)**
    - ✅ `Timer`, `TimerOnDelay` (TON), `TimerOffDelay` (TOF).
    - ❌ `TimerPulse` (TP) — генератор импульса заданной длины.
    - ❌ `RTC` (Real-Time Clock) — извлечение текущего системного времени (часы, минуты, день недели) для вычислений.
    - ❌ `Cron` — срабатывание узла по расписанию.
- **Обработка сигналов (Signal Processing)**
    - ✅ `Filter`, `Smooth`, `Average`.
    - ✅ `PiecewiseLineApprox` — кусочно-линейная аппроксимация (отличная вещь для калибровки датчиков).
    - ✅ `Threshold` — пороговые фильтры.
    - ❌ `Integral` — интегрирование по времени (например, расчет кубов из текущего расхода м3/ч).
    - ❌ `Derivative` — дифференцирование по времени (например, расчет скорости изменения давления).
    - ❌ `RateLimiter` — ограничение скорости нарастания/спада сигнала (защита от скачков).
    - ❌ `Deadband` — мертвая зона (сигнал не меняется, пока вход не выйдет за пределы коридора).
    - ❌ `PID` — полноценный ПИД-регулятор прямо в графе.
- **Работа со строками (Strings)**
    - ✅ `ToString`.
    - ❌ `Concat` — склейка строк (динамическое формирование сообщений).
    - ❌ `Substr` — обрезка строк (например, извлечение кода ошибки из сырого ответа ПЛК).
- **Интеграция, БД и специфичные операции (Routing & Domain)**
    - ✅ `ToApiQueue`, `Export` — маршрутизация.
    - ✅ Sql — Формирование SQL запросов.
    - ❌ `SqlRequest` — прямой запрос в БД.
    - ✅ RecOpCycleMetric, PointId — доменные регистраторы.
    - ✅ Input, Const, Var, Debug, Plot — системные узлы и отладка.
    - ✅ ToBool, ToInt, ToReal, ToDouble — касты типов.
    - ❓ HttpRequest / Webhook — возможность пнуть внешнее API прямо из графа по событию (опасно для потока, требует асинхронности).

</details>


### Basic entities and principles of the Tasck service computations

- **Definitions**
  - let VarName - allows to define a variable
  - const - allows to define a constant, typed
  - input - alows to define an input, typed
  - fn FunctionName - allows to use a function by it's name

- **Inputs**
  - VariableName - read point from defined earlier variable
  - const - read point from constant
  - input - read point from input

- **Variable**

The result of the computation node can be stored in the variable, wich can be used late in the any computation node.

```yaml
# Syntax
let <VariableName>:
    input...
```

For example variable 'Var' defined. And used late in the function 'Add':

```yaml
service Task ExampleTask:
    cycle: 1s
    let Var:
        input: ...
    fn Add:
        input1: const int 3
        input2: Var
# returns 3 + Var on each step
```

- **Constant**

Always returns configured constant value, can be used in the any input of the any function.

```yaml
# Syntax
const <type> <value>
```

For example constant used on the inputs of the 'Add' function:

```yaml
service Task ExampleTask:
    cycle: 1s
    fn Add:
        input1: const int 3
        input2: const int 7
# returns 10 on each step
```

- **Input**

Returns latest received point

```yaml
# Syntax
input <type> <'/path/PointName'>
```

> 
> **`every` - Input wildcard**. Подстановка любого сигнала
> ```yaml
> fn PointId
>   input any every # рекция на любое входное сорбытие
> fn PointId
>   input int every # рекция на любое входное сорбытие указанного типа
> ```
> - **Назначение**: `every` работает как wildcard (подстановочный знак) или глобальный триггер. Если узел подписан на `point type every` (например, `point any every` или `point int every`), то любое входящее событие (`Point`), переданное в `Task`, должно вызвать перерасчёт этого узла.
> - **Типизация**: Дополнительный фильтр по типу (например, `point int every`) означает, что узел среагирует на любое событие, только если его значение имеет тип `int`. `point any every` реагирует вообще на всё.
> - **Ограничение**: Все вычисления, зависящие от `every`, должны сводиться к одному корню (или одному выходному узлу).


## 2 History Service

- collect configured data points
- stores number of configured metrics into the database

## 3 Fault Recorder Service

- collect configured data points
- stores number of configured metrics into the database

### Storeing following information into the API Server

- operating cycle
  - start timestamp
  - stop timestamp
  - alarm class
  - avarage load
  - max load

- operating cycle metrics
  - list of all metrics...
  - to be added...

- process metrics
  - process values
  - faults values

#### Configuration fo the tasks, metrics, functions

<details>
    <summary>...</summary>

```yaml
service CmaClient:
    addres: 127.0.0.1:8881  # Self local addres
    cycle: 1 ms             # operating cycle time of the module
    auth:                   # some auth credentials
    in queue in-queue:
        max-length: 10000
    send-to: MultiQueue.in-queue

service ProfinetClient Ied01:
    cycle: 1 ms          # read cycle time, 0 or ommit to disable
    in queue in-queue:
        max-length: 10000
    send-to: MultiQueue.in-queue
    protocol: 'profinet'
    description: 'S7-IED-01'
    ip: '192.168.100.243'
    rack: 0
    slot: 1
    diagnosis:                  # internal diagnosis, delete to disable
        point Status:           # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
        point Connection:       # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r    
    db db899:                   # many DB blocks allowed, name must be unique
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 8
        point Drive.Speed: 
            type: 'Real'
            offset: 0
        point Drive.OutputVoltage: 
            type: 'Real'
            offset: 4
    db db999:                   # many DB blocks allowed, name must be unique
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 6
        point Drive.positionFromHoist: 
            type: 'Real'
            offset: 0
        point Capacitor.Capacity: 
            type: 'Int'
            offset: 4

service ProfinetClient Ied02:
    cycle: 1 ms          # read cycle time, 0 or ommit to disable
    in queue in-queue:
        max-length: 10000
    send-to: MultiQueue.in-queue
    protocol: 'profinet'
    description: 'S7-IED-02'
    ip: '192.168.100.243'
    rack: 0
    slot: 1
    diagnosis:                  # internal diagnosis, delete to disable
        point Status:           # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
        point Connection:       # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r    
    db db899:                   # many DB blocks allowed, name must be unique
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point ChargeIn.On: 
            type: 'Bool'
            offset: 30
            bit: 0
        point ChargeOut.On: 
            type: 'Bool'
            offset: 32
            bit: 0


service ApiClient:
    cycle: 1 ms
    reconnect: 1 s  # default 3 s
    address: 127.0.0.1:8080
    in queue api-link:
        max-length: 10000

service MultiQueue:
    in queue in-queue:
        max-length: 10000
    send-to:
        - task1.recv-queue
        - CmaClient.in-queue
        - CmaServer.in-queue

service Task CoreTask:
    cycle: 1 ms
    in queue api-link:
        max-length: 10000

    fn ToMultiQueue:            # points will be produced to the MultiQueue
        point CraneMovement.BoomDown:
            type: 'Int'
            offset: 14
            comment: 'Индикация опускания рукояти'
            input:
                const real 0.05


service Task OperatingCycle:
    cycle: 500 ms       # operating cycle time of the task
    in queue api-link:
        max-length: 10000

    fn ToApiQueue:              # Metric 1
        queue: api-queue
        input fn SqlMetric:
            initial: 0.123      # начальное значение
            table: table_name
            sql: "insert into {table} (id, value, timestamp) values ({id}, {input.value}, {input3.value});"
            input let Var3:
                    input fn Add:
                        input1 fn Add:
                            input1: const real 0.2
                            input2: point real '/path/Point.Name'
                        input2:
                            const real 0.05
            input3 fn Add:
                input1:
                    var0
                input2: point real '/path/Point.Name'

    fn ToApiQueue:              # Metric 2
        queue: api-queue
        input fn SqlMetric:
            initial: 0.123      # начальное значение
            table: table_name
            sql: "insert into {table} (id, value, timestamp) values ({id}, {input.value}, {input3.value});"
            input: point real '/path/Point.Name'

    fn ToApiQueue:              # Metric 3
        queue: api-queue
        input fn SqlMetric:
            initial: 0.123      # начальное значение
            table: table_name
            sql: "insert into {table} (id, value, timestamp) values ({id}, {input.value}, {input3.value});"
            input fn or:
                input1: point real '/path/Point.Name1'
                input1: point real '/path/Point.Name2'
                input1: point real '/path/Point.Name3'

service Task FaultDetection:
    cycle: 100 ms       # operating cycle time of the module
    outputQueue: operatingCycleQueue
    fn ToApiQueue:              # Metric 1
        input1: ...
            ...
        input2: ...
            ...
```

</details>

#### Complit configuration example

<details>
    <summary>...</summary>

```yaml
name: ApplicationName
description: Short explanation / purpose etc.
retain:
    path: assets/retain/
    point:
        path: point/id.json
        api:
            table: public.tags
            address: 0.0.0.0:8080
            auth_token: 123!@#
            database: crane_data_server

service MultiQueue:
    in queue in-queue:
        max-length: 10000
    send-to:
        - TaskTestReceiver.queue

service Task Task1:
    cycle: 1 ms
    in queue recv-queue:
        max-length: 10000
    let var0: 
        input: const real 2.224

    fn ToMultiQueue:
        in1 point CraneMovement.BoomUp: 
            type: 'Int'
            comment: 'Some indication'
            input fn Add:
                input1 fn Add:
                    input1: const real 0.2
                    input2: point real '/path/Point.Name'
        in2 point CraneMovement.BoomDown: 
            type: 'real'
            history: r
            comment: 'Some indication'
            input: const real 0.07

        in3 point CraneMovement.WinchUp: 
            type: 'real'
            history: r
            comment: 'Some indication'
            input: var0

service ApiClient:
    cycle: 1 ms
    reconnect: 1 s  # default 3 s
    address: 127.0.0.1:8080
    database: test_api_query
    in queue api-link:
        max-length: 10000
    auth_token: 123!@#
    # debug: true

service TcpServer:
    cycle: 1 ms
    reconnect: 1 s  # default 3 s
    address: {}
    auth: none      # auth: none / auth-secret: pass: ... / auth-ssh: path: ...
    in queue link:
        max-length: 10000
    send-to: MultiQueue.in-queue

service TcpClient:
    cycle: 1 ms
    reconnect: 1 s  # default 3 s
    address: 127.0.0.1:8080
    in queue link:
        max-length: 10000
    send-to: MultiQueue.queue

service ProfinetClient Ied01:
    cycle: 1 ms                         # operating cycle time of the module, if 0 or ommited, module read cycle will be disable
    in queue in-queue:
        max-length: 10000
    send-to: MultiQueue.in-queue
    protocol: 'profinet'
    description: 'S7-IED-01'
    ip: '192.168.100.243'
    rack: 0
    slot: 1
    diagnosis:                          # internal diagnosis, delete/comment to disable
        point Status:                   # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
        point Connection:               # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r    
    db db899:                       # multiple DB blocks are allowed, must have unique namewithing parent device
        # description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point Drive.Speed: 
            type: 'Real'
            offset: 0
        point Drive.OutputVoltage: 
            type: 'Real'
            offset: 4
        point Drive.DCVoltage: 
            type: 'Real'
            offset: 8
        point Drive.Current: 
            type: 'Real'
            offset: 12
            history: r
        point Drive.Torque: 
            type: 'Real'
            offset: 16
    db db999:                       # multiple DB blocks are allowed, must have unique namewithing parent device
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point Drive.positionFromMru: 
            type: 'Real'
            offset: 20
        point Drive.positionFromHoist: 
            type: 'Real'
            offset: 24
        point Capacitor.Capacity: 
            type: 'Int'
            offset: 28
        point ChargeIn.On: 
            type: 'Bool'
            offset: 30
            bit: 0
        point ChargeOut.On: 
            type: 'Bool'
            offset: 32
            bit: 0

service ProfinetClient Ied02:
    cycle: 1 ms                         # operating cycle time of the module, if 0 or ommited, module read cycle will be disable
    in queue in-queue:
        max-length: 10000
    send-to: MultiQueue.in-queue
    protocol: 'profinet'
    description: 'S7-IED-02'
    ip: '192.168.100.243'
    rack: 0
    slot: 1
    diagnosis:                          # internal diagnosis, delete/comment to disable
        point Status:                   # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
        point Connection:               # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
    db db899:                       # multiple DB blocks are allowed, must have unique namewithing parent device
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point Drive.Speed: 
            type: 'Real'
            offset: 0
        point Drive.OutputVoltage: 
            type: 'Real'
            offset: 4
        point Drive.DCVoltage: 
            type: 'Real'
            offset: 8
        point Drive.Current: 
            type: 'Real'
            offset: 12
        point Drive.Torque: 
            type: 'Real'
            offset: 16
        point Drive.positionFromMru: 
            type: 'Real'
            offset: 20
        point Drive.positionFromHoist: 
            type: 'Real'
            offset: 24
        point Capacitor.Capacity: 
            type: 'Int'
            offset: 28
        point ChargeIn.On: 
            type: 'Bool'
            offset: 30
            bit: 0
        point ChargeOut.On: 
            type: 'Bool'
            offset: 32
            bit: 0
```

</details>

#### Point

The Entity of the information. Contains fallowing:

- name
- type
- value
- status
- cot
- timestamp

<details>
    <summary>...</summary>

##### Point.name

Unique within all the system (similar to the linux system full file path).

- Begins with "/",
- consists of the path divided by the "/",
- Ends with the name (name can be divided by the dot / multiple dots)

Examples:

```js
'/AppName/Service/Point.Name'
'/AppName/Device/Point.Name'
'/AppName/SubAppName/Device/Point.Name'
```

##### Point.type

The type of the containing information stored in the Point.value field. Fallowing types are supported:

- Bool - true / false
- Int - i64 - The 64-bit signed integer type.
- Real - f32 - A 32-bit floating point type (specifically, the "binary32" type defined in IEEE 754-2008).
- Double - f64 - A 64-bit floating point type (specifically, the "binary64" type defined in IEEE 754-2008).
- String - string of the variable length

##### Point.value

Contains the information of the type corresponding with the Point.type field

##### Point.status

The status of the containing information:

- Ok = 0 - Information was successfully updated from the source device;
- Obsolete = 2 - For example system was jast started and information stored from the prevouse session;
- TimeInvalid = 3 - The time of the server / Device is not synchronized with precision time source;
- Invalid = 10 - Information was read from the device but currently connection with that device is lost;

##### Point.cot

Cause and direction of the transmission:

- Inf - Information - common information basically comming from the Device / Server to the Client
- Act - Activation - the command comming from the Client to the Device / Server
- ActCon - Activation | Confirmation - the confirmation of the successfully executed command
- ActErr - Activation | Error - the information about falied command
- Req - Request - the request to the server, besicaly contains some specific json
- ReqCon - Request | Confirmation reply - the confirmation of the successfully performed request
- ReqErr - Request | Error reply - the information about falied request

##### Point.timestamp

Contains a timestamp in the format corresponding with RFC 3339 and ISO 8601 date and time string:

- Includes milliseconds and microseconds,
- Local time zone offset can be included

Such as:
`2024-02-19T12:16:57.648504907Z`

</details>

#### PointConfig

```yaml
    Point.Name:
        type: Bool                  # Bool / Int / Real / Double / String / Json
        alarm: 0                    # 0..15 (Optional)
        history: r                  # ommit - None / r - Read / w - Write / rw - ReadWrite (Optional)
        address:                    # Protocol-specific address in the source device (Optional)
            offset: 0               #   0..65535
            bit: 0                  #   0..255 (Optional)
        filters:                    # Filter conf, using such filter, point can be filtered immediately after input's parser
            threshold: 5.0          #   Absolute deadband: passes if |last - value| > threshold (1..5 % of span)
            tau: 1s                 #   Integration time constant: 500ms / 1s / 2m; absent or 0s - absolute threshold only. (0.5..100 s)
        comment: Test Point Bool,   # Description to the point (Optional)
```

<details>
    <summary>...</summary>

##### PointConfig.type

The type of the containing information stored in the Point.value field.
Corresponding with Point.Value.
Fallowing types are supported:

- Bool - true / false
- Int - i64 - The 64-bit signed integer type.
- Real - f32 - A 32-bit floating point type (specifically, the "binary32" type defined in IEEE 754-2008).
- Double - f64 - A 64-bit floating point type (specifically, the "binary64" type defined in IEEE 754-2008).
- String - string of the variable length
- Json - coming soon

##### PointConfig.alarm

The alarm class of the point, determains how it will be shown in the Alarm List of the Client application:

- 0 - alarm disabled (can be omitted)
- 1 - Emergency Alarm (State when equipment can't work anymore)
- 2 - Not in use (Sub class of Emergency Alarm)
- 3 - Not in use (Sub class of Emergency Alarm)
- 4 - Warning (Important events to pay attention)
- 5 - Not in use
- 6 - Not in use
- 7 - Not in use
- 8 - Not in use
- 9 - Not in use
- 10 - Not in use
- 11 - Not in use
- 12 - Not in use
- 13 - Not in use
- 14 - Not in use
- 15 - Not in use

##### PointConfig.history

Point config history option, determines for which direction will be enabled history option:

- None - history parameter was omitted / deactivated
- r / read / Read - history parameter active for points coming from devicec to the clients
- w / write / Write - history parameter active for points (commands) coming from clients to the devices
- rw / readwrite / ReadWrite - history parameter active for points & points (commands) both directions

##### PointConfig.address

General implementation of the PointConfig.address
For specific protocols can have custom implementations

```yaml
    address:                    # Protocol-specific address in the source device (Optional)
        offset: 0               # 0..65535 - Some address / ofset withing the device
        bit: 0                  # 0..255 (Optional) - can be used for boolean bits stored in some address / offset
```

##### PointConfig.filters

Sequence of the prefilters - executed during parsing data points from the protocol line.
Allows to avoid unnecessary transmissions of the same value.

- `threshold` - absolute deadband:
    $$\Delta = \mid value - last \mid;$$
    $$\Delta > threshold :\quad value\ updated$$
    $$\Delta \leq threshold :\quad value\ ignored$$

- `tau` - integration time constant, duration (`500ms`, `1s`, `2m`; optional; absent or `0s` - absolute threshold only).
  Deviation from `last` is accumulated over time:
    $acc \mathrel{+}= (last - prev) \cdot \frac{dt}{tau}$
    $\mid acc \mid > threshold :\quad value\ updated$
    $\mid acc \mid \leq threshold :\quad value\ ignored$
  Response time at steady deviation `d`: `T = tau * threshold / |d|`, s.
  Noise `|Δ| <= 0.05 * threshold` is not accumulated; returning into the noise zone resets `acc`.
- `factor` - deprecated, use `tau` (`factor = 1 / tau`, 1/s).

</details>

#### JDS Protocol

<details>
    <summary>...</summary>

##### Request "Points"

- Req

```json
{
    "type":"String",    Bool / Int / Real/ Double / String
    "value":"",
    "name":"/App/Jds/Points",
    "status":0,
    "cot":"Req",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

- ReqCon

```json
{
    "type":"String",    Bool / Int / Real / Double / String
    "value":"{
        "Point.Name.0":{"address":{"bit":0,"offset":0},"alarm":0,"comment":"Test Point Bool","filters":{"threshold":5.0},"type":"Bool"},
        "Point.Name.1":{"address":{"bit":0,"offset":0},"alarm":0,"comment":"Test Point Bool","filters":{"tau":1s,"threshold":5.0},"type":"Bool"},
        "PointName1":{"address":{"offset":0},"comment":"Test Point","history":"r","type":"Int"},
        "PointName2":{"address":{"offset":0},"alarm":4,"comment":"Test Point","type":"Int"},
        "PointName3":{"address":{"offset":12},"comment":"Test Point","history":"w","type":"Int"},
        "PointName4":{"address":{"offset":12},"comment":"Test Point","history":"rw","type":"Int"}
    }",
    "name":"/App/Jds/Points",
    "status":0,
    "cot":"RecCon",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

- ReqErr

```json
{
    "type":"String",    Bool / Int / Real / Double / String
    "value":"",
    "name":"/App/Jds/Points",
    "status":0,
    "cot":"ReqErr",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

##### Request "Subscribe"

- Req

```json
{
    "type":"String",    Bool / Int / Real / Double / String
    "value":"[]",
    "name":"/App/Jds/Subscribe",
    "status":0,
    "cot":"Req",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

- ReqCon

```json
{
    "type":"String",    Bool / Int / Real / Double / String
    "value":"",
    "name":"/App/Jds/Subscribe",
    "status":0,
    "cot":"RecCon",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

ReqErr

```json
{
    "type":"String",    Bool / Int / Real / Double / String
    "value":"",
    "name":"/App/Jds/Subscribe",
    "status":0,
    "cot":"ReqErr",    Inf / Act / ActCon / ActErr / Req / ReqCon / ReqErr
    "timestamp":"2024-03-11T14:33:19.510314994+00:00"
}
```

</details>

#### ProfinetClient

Service provides connectivity with S7 Siemens deviceы via Profinet protocol over ethernet

- Read from Profinet - only periodic read of data blocks

- Write to Profinet - implemented in the separate thread
    with independent tcp connection, wich is allow to send
    commands immediatelly, no need to wait complition read cycle

- Configuration
  - cycle - read cycle, readind disabled if zero or ommited
  - subscribe - Enables the subscription where from commands
  will be received, for subscribe configuration
  refer to [doc](src/conf/conf_subscribe.rs) for details
  - in queue - Enables direct input queue,
  define the name of the input queue and queue length limitation
  - send-to - (old: out queue) The name of the input queue of the service,
  where all points will be sent such as 'ServiceName.in-queue'
  - protocol - 'profinet' - always, reserved for protocol options
  - description - Free text description
  - ip - The IPV4 address
  - rack - rack address configured in the S7 device
  - clot - slot address configured in the S7 device
  - diagnosis - Specific diagnosis points can be enabled by definition of it configurations
    - General status
      - Ok(0) - service in normal operation
      - Invalid(10) - service has some Error-level events
    - Connection status
      - Ok(0) - subordinated Profinet device connected
      - Invalid(10) - subordinated Profinet device is disconnected
  - db db_name - The definition of the S7 DB block configuration
    - number - The address number of the DB block
    - offset - initial address offset
    - size of the entair block (last address + it length)
    - point Point.Name - The point configuration
      - type: data type of it address
      - address
        - offset - point value will be read from address: db block offset + point offset
        - bit - applicable for bool type only, defines number of the bit in the current offset
        - history - refer to the [doc](src/conf/point_config/point_config.rs)
        - alarm - refer to the [doc](src/conf/point_config/point_config.rs)
        - filters - refer to the [doc](src/conf/point_config/point_config.rs)
        - comment - refer to the [doc](src/conf/point_config/point_config.rs)

<details>
    <summary>Config example</summary>

```yaml
service ProfinetClient Ied01:
    cycle: 500 ms                         # operating cycle time of the module
    # in queue in-queue:
        # max-length: 10000
    subscribe: MultiQueue
    send-to: MultiQueue.in-queue
    protocol: 'profinet'
    description: 'S7-IED-01'
    ip: '192.168.130.243'
    rack: 0
    slot: 1
    diagnosis:                          # internal diagnosis
        point Status:                   # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
        point Connection:               # Ok(0) / Invalid(10)
            type: 'Int'
            # history: r
    db db_name:                         # multiple DB blocks are allowed, must have unique namewithing parent device
        # description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point Drive.Speed: 
            type: 'Real'
            address:
                offset: 0
        point Drive.OutputVoltage: 
            type: 'Real'
            address:
                offset: 4
    db db_name_:                        # multiple DB blocks are allowed, must have unique namewithing parent device
        description: 'db899 | Exhibit - drive data'
        number: 899
        offset: 0
        size: 34
        point Capacitor.Capacity: 
            type: 'Int'
            address:
                offset: 28
        point Capacitor.ChargeIn.On: 
            type: 'Bool'
            address:
                offset: 30
                bit: 0
        point Capacitor.ChargeOut.On: 
            type: 'Bool'
            address:
                offset: 32
                bit: 0
```

</details>

#### [FrdmService](src/services/frdm_service)

##### Description

Crane rope diagnosis

- [Rope defect](src/services/frdm_service/rope_defect) detection using frames from the Camera
   - Whole rope divided by the segments equal size 85..95% of the image width (along thr rope)
   - Imagees receivings from the camera with the required FPS
   - If by changing the position of the rope, relative position of the camera fitts rope segment the frame wil be passed to the analisys
      - Rope contours will be detected
      - Contour line wil be analised in terms of the diviation, sufficent for the guess th deffect
- [Rope deprecation](src/services/frdm_service/rope_deprecation) calculated by the bends on the enter and exit the winch drum and blocks ([algoritm discrobed and implemented in the python](design/frdm-service))
   - Whole rope divided by the segments equal size
   - Calculated the position of each block located on the booms and the relative position of the winch drum
   - If some of the rope segments enter/exit the winch drum or block, the segment has been bended and it's deprecation increased and stored to the DB

##### [Configuration](src/services/frdm_service/frdm_service_conf.rs)


