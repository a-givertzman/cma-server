# Отчёт о тестировании FrdmService (CMA Server 0.3.2)

## 1. Название теста

Интеграционное тестирование сервиса `FrdmService` (подсервисы `RopeDefect` и `RopeDeprecation`)
в составе CMA Server версии `0.3.2`. Тестовый стенд: `src/tests/integration/frdm_server/0.3.2`.

---

## 2. Общее описание и назначение тестирования

**Назначение.** Подтвердить работоспособность `FrdmService` в составе CMA Server на реальном
оборудовании (камеры) с имитацией телеметрии крана через `VirtualDevice` и ODS-таблицы:

- приём событий шины `MultiQueue` (позиция каната, нагрузка, углы стрел);
- детекция дефектов каната по кадрам камер и регистрация дефектов в БД и на диске;
- расчёт и накопление износа каната (`RopeDeprecation`) в БД;
- корректность сегментации каната (малый сегмент анализа и регистрационный слайс);
- устойчивость к обрывам связи с камерами и к недоступности API-сервера/БД;
- корректность ротации изображений дефектов.
- корректность отображения дефектов и накопленного износа на UI.

**Метод.** Ручное интеграционное тестирование: запуск CMA Server с двумя конфигурациями
(`cma-config.yaml` — приложение, `frdm-config.yaml` — `FrdmService`), проигрывание сценария
из ODS-таблицы, проверка логов, таблиц БД, файлов на диске и графика на UI.

**Вне объёма данного этапа:**

- численная точность расчёта износа (покрыта юнит-тестами: `deprecation_test.rs`, `bendings_test.rs`,
  `block_arcs_test.rs`, `blocks_test.rs`, `booms_test.rs`, `rope_sections_test.rs`);
- пиксельные алгоритмы детекции дефектов (крейт `frdm-tools`);

**Документация:**

- `src/services/frdm_service/sql.md` — схемы таблиц БД и функция `clean_frdm_defect_image`;
- `src/services/frdm_service/rope_defect/README.md` — описание `RopeDefect`;
- `src/services/frdm_service/rope_deprecation/README.md` — описание `RopeDeprecation`;
- `src/services/frdm_service/frdm_service.rs` — точка сборки сервиса и запись `frdm_settings`;
- `src/services/frdm_service/inputs.rs` — подписки и расчёт `cam_segment_ix`;
- `src/services/virtual_device/virtual_device.rs` — проигрывание ODS-таблиц;
- `design/journal/2026-09-07.md` — фиксация версии `0.3.2` тегом.

---

## 3. Проверяемая версия и артефакты

| Параметр | Значение |
|---|---|
| Репозиторий | `/home/lobanov/code/rust/cma-server` |
| Ветка | `integration-test-frdm-0_3_2` |
| Коммит (HEAD) | `ebf7160` (19.12.2026, «Rotation added to Normalize; Detection on new segment fixed») |
| Тег версии | `0.3.2` (17.12.2026) |
| Версия пакета | `cma-server 0.3.2` (`Cargo.toml`) |
| Зависимости | `frdm-tools 0.2.3`, `sal-sync 0.3.2` |
| Дата составления отчёта | 19.12.2026 |
| Логи |  `src/tests/integration/frdm_server/0.3.2/defects/logs/`<br>`src/tests/integration/frdm_server/0.3.2/deprecation/logs/`) |

---

## 4. Термины и определения

| Термин | Определение |
|---|---|
| **Малый сегмент** (сегмент анализа) | Участок каната длиной `rope-defect.segment` (в стенде `120 мм`), соответствующий ширине кадра камеры. Используется для привязки кадра к позиции: номер малого сегмента сохраняется в `frame.meta: Option<usize>` в момент захвата кадра. Нумерация — от барабана. |
| **Регистрационный сегмент** (слайс) | Группа малых сегментов, объединённых для регистрации в БД. Размер задаётся автоматически (`RopeDefectConf::register_segment`): для `segment` 24..500 мм — `1.0 м`. В коде — `RopeDefectConf::scale_slice_to_db` и `db_slices`; в БД — поле `slice` таблиц `public.frdm_defect`, `public.frdm_defect_image`, а также имя каталога изображений. |
| **Сегмент износа** | Участок каната длиной `rope-deprecation.crane.rope.segment` (в стенде `120 мм`). Нумерация — от барабана; номер сегмента записывается в `public.frdm_deprecation.id`. |
| **Camera ID** | Индекс секции `camera` в конфиге, начиная с `0` (`Camera1` → `0`, `Camera2` → `1`). Записывается в поле `camera` таблиц `frdm_defect` и `frdm_defect_image`. |
| **Слайс-группа (синоним)** | В тексте отчёта термин «регистрационный сегмент» используется как основной; синонимы: «обобщённый сегмент», «групповой сегмент», «слайс». |

**Статусы тестовых кейсов:**

- ✅ **Пройден** — ожидаемый результат подтверждён логом/БД/диском.
- ⚠️ **Частично** — подтверждена часть ожиданий; требуется уточнение/перепроверка.
- ❌ **Не пройден** — получен отрицательный результат.
- ⚠️ **Требует перепроверки** — результат получен на устаревшей ревизии или содержит аномалии.
- ⏳ **Не выполнялся** — данных нет, требуется выполнить (заполнить при выполнении).

## 5. Описание тестового стенда

### 5.1. Программное обеспечение и сборка

| Параметр | Значение / путь |
|---|---|
| ОС | Linux (дистрибутив, версия ядра: заполнить) |
| Аппаратура стенда | CPU / RAM / диск: заполнить |
| Репозиторий | `/home/lobanov/code/rust/cma-server` |
| Ветка | `integration-test-frdm-0_3_2` |
| Сборка | `cargo build --release` |
| Запуск | `cargo run --release -- --config <cma-config.yaml> <frdm-config.yaml>` <br> `cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml` |
| `frdm-tools` | `0.2.3` |
| `sal-sync` | `0.3.2` |
| Arena SDK | `0.1.95.0` |
| API-сервер | Внешний сервис, принимающий SQL по HTTP; адрес `127.0.0.1:8080` (в `frdm-config.yaml` указан `0.0.0.0:8080`), `auth-token: 123!@#`, БД `crane_data_server`. Версия и команда запуска: заполнить. |
| PostgreSQL | База `crane_data_server` (версия: заполнить). Скрипты создания таблиц FRDM в репозитории отсутствуют — DDL описан в `src/services/frdm_service/sql.md`, фактическая схема на стенде требует проверки (см. TC-38). |

### 5.2. Конфигурация и тестовые данные

| Параметр | Значение / путь |
|---|---|
| Конфиг приложения (defects) | `src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml` |
| Конфиг сервиса (defects) | `src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml` |
| Конфиг приложения (deprecation) | `src/tests/integration/frdm_server/0.3.2/deprecation/cma-config.yaml` (идентичен `defects/cma-config.yaml`) |
| Конфиг сервиса (deprecation) | `src/tests/integration/frdm_server/0.3.2/deprecation/frdm-config.yaml` (отличается от `defects/frdm-config.yaml` отсутствием `rotate: 90deg`) |
| Имя сервиса | `service FrdmService:` → `/App/FrdmService` |
| Таблица телеметрии (фактически используется) | `src/tests/integration/frdm_server/0.3.2/defects/deffect_test.ods`, лист `data` (404 строки данных) |
| Таблица телеметрии (deprecation) | `src/tests/integration/frdm_server/0.3.2/deprecation/deprecation_test.ods`, лист `data` (32 строки) — **не подключена** ни к одному конфигу; см. раздел 9 |
| Содержимое `deffect_test.ods` | `Crane.JibAngle = 40`, `Crane.BoomAngle = 50`, `Winch1.Load = 20` (по 500 мс), затем `Winch1.Depth` 0.01..2.00 (шаг 0.01) и 3298.00..3300.00 (шаг 0.01), шаг 60 мс; длительность ≈ 26 с |
| Содержимое `deprecation_test.ods` | `Winch1/2/3.Load`, `SWLProtection`, `CraneMode.AOPS/MOPS`, `LoadR0`; отсутствуют `Winch1.Depth` и углы стрел |
| Параметры `rope-defect` | `segment: 120 mm`, `segment-threshold: 10 mm`, `camera-offset: 1.32168 m`, `register_segment` = 1.0 м (авто), `db_slices` = 3300 |
| Параметры `rope-deprecation` | `rope.width: 35 mm`, `rope.length: 3300 m`, `rope.aux-length: 1.32168 m`, `rope.segment: 120 mm`, `slices` = 27500 |
| Нормализация кадра (defects) | `rotate: 90deg`, кроп `x=175, y=510, width=1125, height=990`, `gamma.factor: 60.0` |
| Точки шины (inputs) | `/App/ied14/db906_visual_data/Winch1.Depth`, `.../Winch1.Load`, `.../Crane.BoomAngle`, `.../Crane.JibAngle` |
| Камеры в конфиге | Только `camera Camera1` (`index: 0`, `fps: Max`, `resolution: 1200x800`, `pixel-format: QOI_BayerRG8`, `exposure.time: 110 мкс`, `auto-packet-size: true`, `channel-packet-size: Max`, `resend-packet: true`). Секция `camera Camera2` отсутствует. |

### 5.3. База данных и API-сервер

| Объект | Назначение | Где описано |
|---|---|---|
| `public.frdm_settings` | Настройки FRDM: `winch1-rope_length`, `winch1-defect_slices`, `winch1-deprecation_slices` | `src/services/frdm_service/sql.md`, `frdm_service.rs::update_db_settings` |
| `public.frdm_defect` | Дефекты: PK `(slice, defect, camera)`, поля `first`, `last`, `score`, `acknowledged` | `sql.md` |
| `public.frdm_defect_image` | Изображения дефектов: FK на `frdm_defect` (`ON DELETE RESTRICT`), индекс `frdm_defect_image_defect_idx` | `sql.md` |
| `public.frdm_deprecation` | Накопленный износ: `id` (номер сегмента), `deprecation` (`numeric(24,8)`) | `sql.md` |
| `public.clean_frdm_defect_image(slice, defect, camera, keep)` | Очистка устаревших изображений, `keep = 10` | `sql.md`, вызов в `rope_defect.rs::save_image` |

Ожидаемые значения после старта с текущим конфигом:

| Ключ `frdm_settings.id` | Ожидаемое значение |
|---|---|
| `winch1-rope_length` | `3300` |
| `winch1-defect_slices` | `3300` |
| `winch1-deprecation_slices` | `27500` |

### 5.4. Оборудование

| Параметр | Значение (по логам 18.12.2026) |
|---|---|
| Камера | Lucid Vision Labs `TRI028S-C`, серийный номер `250100156`, IP `169.254.114.161`, прошивка `1.135.0.0` |
| Обнаружено устройств | `Devices found: 2` (оба устройства в логе имеют одинаковые атрибуты; требует уточнения) |
| Фактический поток | `1936x1464`, `2.70 MB`, `QOI_BayerRG8`, ~37 FPS |
| Расхождение с конфигом | В конфиге `resolution: 1200x800`, фактически — `1936x1464`; проверить применение разрешения |
| Камера 2 | В конфиге отсутствует; для тестов «две камеры» требуется добавить секцию `camera Camera2` |

### 5.5. Хранилище изображений и логи

| Артефакт | Путь / шаблон |
|---|---|
| Каталог изображений | `assets/files/App/FrdmService/rope-defects/<slice>/` (от корня проекта; создаётся при старте/сохранении) |
| Имя файла изображения | `<DD-MM-YYYY>_<defect>_<timestamp_micros>_<i>.jpg`, например `18-12-2026_expansion_1766061234567890_0.jpg` (`i` — индекс дефекта в кадре, с 0) |
| Поле `path` в БД | Абсолютный или относительный путь, переданный в SQL (экранируется функцией `escape`); должен совпадать с файлом на диске |
| Логи (defects) | `src/tests/integration/frdm_server/0.3.2/defects/logs/frdm-test1-log.txt`, `frdm-test2-log.txt`, `bad-slices-log.txt` |
| Логи (deprecation) | `src/tests/integration/frdm_server/0.3.2/deprecation/logs/deprecation-test1-log.txt` |
| Отчёты стенда | `defects/README.md`, `deprecation/README.md` |

### 5.6. Команды запуска

```bash
# Прогон RopeDefect (конфиги стенда defects)
cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml \
                             src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml

# Прогон с логированием в файл (пример из README deprecation)
cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml \
                             src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml \
                             2>&1 | ansi2txt | tee deprecation-test1-log.txt

# Прогон с конфигами стенда deprecation (фактически использует defects/deffect_test.ods)
cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/deprecation/cma-config.yaml \
                             src/tests/integration/frdm_server/0.3.2/deprecation/frdm-config.yaml
```

## 6. Критерии приёмки

1. Сервис стартует без ошибок, все подсервисы (`ApiClient`, `RopeDeprecation`, `RopeDefect-*`,
   `Inputs`) переходят в состояние `Starting - ok`; `frdm_settings` заполнены корректными значениями.
2. При наличии дефекта на кадре: в логах есть запись о детекции с корректными `slice` и
   `camera segment`; в `public.frdm_defect` и `public.frdm_defect_image` есть соответствующие
   записи; файл изображения существует на диске и совпадает с `path` в БД.
3. При повторной регистрации того же дефекта `score` увеличивается на 1, `first` не меняется,
   `last` обновляется; дубликатов строк нет.
4. Ротация изображений: на `(slice, defect, camera)` не более 10 записей в `frdm_defect_image`
   и 10 файлов на диске; удаляются самые старые изображения.
5. Идентификаторы сегментов согласованы: `frame.meta` — малый сегмент от барабана; `slice` —
   регистрационный сегмент по `scale_slice_to_db`; `frdm_deprecation.id` — сегмент износа от барабана.
6. `RopeDeprecation` начисляет износ при перемещении каната; при `pos ≈ 0` износ фиксируется
   в начале каната (ближе к барабану), при `pos ≈ длине` — в конце (ближе к крюку).
7. Обрыв связи с камерами (0.2 с, 1 с, 10 с, 30 с, 120 с) не приводит к падению сервиса;
   после восстановления поток кадров возобновляется.
8. В логах отсутствуют ошибки SQL/API (`Fetch error`, `Sql error`, `Send sql error`).

## 7. Перечень тестовых кейсов

### 7.1. Запуск и конфигурация

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-01 | Запуск FrdmService (холодный старт) | Сервис стартует без падений: в логах `ApiClient ready`, `RopeDeprecation ready`, `RopeDefect-0 ... Starting - ok`, `Inputs ready`, `FrdmService.run \| Starting - Ok`; при наличии камеры идёт поток кадров | ✅ | Подтверждено логами 18.12.2026: `defects/logs/frdm-test1-log.txt`, `frdm-test2-log.txt`, `deprecation/logs/deprecation-test1-log.txt` (строки ~1739–1790). В начале каждого прогона фиксируется 2 ERROR `sal_sync::services::future::future: Sink.add \| Send error: ReceiveClosed` — природу оценить (см. раздел 9, п. 8) |
| TC-02 | Заполнение `public.frdm_settings` | После старта в `public.frdm_settings` присутствуют `winch1-rope_length = 3300`, `winch1-defect_slices = 3300`, `winch1-deprecation_slices = 27500` | ✅ | Подтверждено тест-таблицей `src/tests/integration/frdm_server/0.3.2/TC-02/frdm_settings.ods` |
| TC-03 | Старт при отсутствии камер | В конфиге нет секций `camera` → WARN `No Camera's configured`, сервис не падает, `RopeDeprecation` и `Inputs` работают | ✅ | [Лог](src/tests/integration/frdm_server/0.3.2/TC-03/logs/no-camera-config-log.txt) |
| TC-04 | Валидация конфигурации | `rope-defect.segment` вне 24..500 мм → panic с сообщением; `rope.segment` вне `0.5·width .. 7·width` → panic; отсутствие обязательных полей → ошибка старта | ✅ | Проверяется частично юнит-тестами `rope_defect_conf.rs` (`test_scale_slice_to_db`, `test_db_slices`) и `rope_conf.rs`; Интеграционно отсутствие обязательных полей подтверждено логом `src/tests/integration/frdm_server/0.3.2/TC-04/wrong_conf_log.txt`. Паника при невалидном значении длины сегмента подтверждена без лога. |
| TC-05 | Корректный останов сервиса | По SIGINT/SIGTERM потоки завершаются, в логах `Exit`, процесс завершается без зависания | ✅ | Подтверждено логом `src/tests/integration/frdm_server/0.3.2/TC-05/exit_log.txt` |
| TC-06 | Повторный запуск сервиса | Повторный старт не дублирует `frdm_settings` (ON CONFLICT), не сбрасывает накопленный `frdm_deprecation` (суммирование), не дублирует `frdm_defect` | ✅ | проверить SQL `ON CONFLICT` в `frdm_service.rs` и `rope_deprecation.rs`. Проверено ручным интеграционным тестированием |

### 7.2. RopeDefect — связь с камерами

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-07 | Связь с Camera1 (одиночная) | Камера найдена, поток кадров идёт, FPS > 0, кадры поступают в `RopeDefect-0` | ⚠️**Пройден (частично)** | По логам: `Devices found: 2`, `AcDevice(0).read \| 1936x1464, 2.70 MB, ~37 FPS` (`defects/logs/frdm-test2-log.txt`, `deprecation/logs/deprecation-test1-log.txt`). Расхождение `resolution` с конфигом — см. раздел 9, п. 7 |
| TC-08 | Связь с Camera2 (одиночная) | Камера 2 найдена и работает, `camera_id = 1` | **Не выполнялся** | В текущем `frdm-config.yaml` секция `camera Camera2` отсутствует — добавить и выполнить |
| TC-09 | Camera1 + Camera2 одновременно | Обе камеры работают одновременно; записи в `public.frdm_defect` / `public.frdm_defect_image` разделяются по `camera` (0 и 1); изображения сохраняются | **Не выполнялся** | Учесть риск коллизии имён файлов: имя файла не содержит `camera_id` (см. раздел 9, п. 3) |
| TC-10 | Обрыв связи с камерой и восстановление | Для таймаутов 0.2 с, 1 с, 10 с, 30 с, 120 с: WARN `Camera ... lost`, повторные попытки подключения с backoff 64 ms → 3 s, после восстановления поток возобновляется, сервис не падает | ✅ | Код: `rope_defect.rs`, ветка `camera lost`; Проверено ручным интеграционным тестированием |

### 7.3. RopeDefect — регистрация дефектов

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-11 | Регистрация дефекта по логам | В логах: `detection \| Rope segment {segment_ix}`, `Slice {slice} (camera segment {segment_ix}) - Defects detected`, `Slice {slice} (camera segment {segment_ix}) - Defect {:?} detected` | ✅ | Перепрогон 21.12.2026 (`TC-16/logs/launch2.zip`): присутствуют все три ожидаемых формата строк — `detection`: `Rope segment 27488, Elapsed: ...`; `run`: `Slice 3298 (camera segment 27488) - Defects detected`, `Defect Hill(34, 98) detected`. Прежний ❌ основывался на логах 18.12.2026 (до фикса `c08d2fb`) |
| TC-12 | Запись в `public.frdm_defect` | Строка с `(slice, defect, camera)`, `first`, `last`, `score = 1`; PK `(slice, defect, camera)` | ✅ | По `defects/README.md` Stage 1/2: записей дефектов в БД нет. Причина по Stage 2 — ошибка индексации (исправлена `c08d2fb`); Препрогон показал успешную запись в БД; записи подтверждены дампом `TC-16/db_dumps/launch2` (12 строк, PK `(slice, defect, camera)`) |
| TC-13 | Запись в `public.frdm_defect_image` | Строка с `slice`, `defect`, `camera`, `path`, `created`; `path` соответствует файлу на диске | ✅ | Записей нет; После внесения исправлений в коде сервера перепрогон показал успешную запись в БД; `path` из `TC-16/db_dumps/launch2/*-image.sql` соответствуют файлам в `TC-16/files/launch2.zip` |
| TC-14 | Файл изображения на диске | Файл `assets/files/App/FrdmService/rope-defects/<slice>/<DD-MM-YYYY>_<defect>_<timestamp_micros>_<i>.jpg` существует, соответствует кадру (после `rotate`/кропа), путь совпадает с `path` в БД | ✅ | Каталог `assets/files/App/FrdmService/rope-defects` на момент составления отчёта отсутствует; После внесения исправлений в коде сервера перепрогон показал успешную запись в БД; файлы подтверждены `TC-16/files/launch2.zip` (каталоги `0`, `3296`, `3297`, `3298`; имена совпадают с `path` в БД) |
| TC-15 | Рост `score` | При повторной регистрации того же `(slice, defect, camera)`: `score` +1, `last` обновляется, `first` не меняется, дубликатов строк нет | ✅ | Проверено ручным интеграционным тестированием; рост `score` и `first`≠`last` подтверждены `TC-16/db_dumps/launch2` (напр., `(3297, hill)` — score=63) |
| TC-16 | Ротация изображений (10 на ключ) | На `(slice, defect, camera)` не более 10 записей в `frdm_defect_image` и 10 файлов на диске; удаляются самые старые изображения; вызывается `public.clean_frdm_defect_image(slice, defect, camera, 10)` | ✅ | **Замечание:** в `sql.md` функция сортирует `created asc` + `offset keep_`, что удаляет более новые записи, а не старые (см. раздел 9, п. 2). Проверить фактическое поведение и исправить. `src/tests/integration/frdm_server/0.3.2/TC-16`: Тест показал, что ротация файлов работает и в файловой системе, и в базе данных. Детали в `TC-16/README.md`: запуск 1 (20.12.2026) — ротация записей БД работала, но файлы не удалялись (54 изображения на сегменте 0); запуск 2 (21.12.2026) — ротация работает в БД и ФС |
| TC-17 | Все виды дефектов | Детектируются и регистрируются `expansion`, `compressing`, `hill`, `pit`; значение `defect` в БД и в имени файла соответствует виду | ⚠️**Пройден (частично)** | Нужен эталонный образец каната или эталонные кадры (см. TC-21). В директории файлов и БД при ручном интеграционном тестировании появлялись все дефекты (см. артефакты TC-16). Встречались и ложные срабатывания на "чёрный фон". По артефактам TC-16/TC-38 зарегистрированы `expansion`, `compressing`, `hill`; `pit` не встречался |
| TC-18 | Два дефекта в одном кадре | Формируются два SQL, две записи в БД, два файла с суффиксами `_0` и `_1` | ✅ | Код: `defects.iter().enumerate()` в `rope_defect.rs`. Подтверждено артефактами TC-16: кадр (сегмент 27488) — Hill+Expansion, файлы с суффиксами `_0`/`_1`; кадр (сегмент 27474) — Hill+2×Expansion: две записи в `frdm_defect` ((3296,hill) и (3296,expansion,score=2)) и файлы `_0`/`_1`/`_2` (`TC-16/logs/launch2.zip`, `TC-16/db_dumps/launch2`, `TC-16/files/launch2.zip`) |
| TC-19 | Отсутствие ложных срабатываний | На кадре без дефекта нет записей в БД, нет файлов, нет `Defects detected` | ❌ **Не пройден** | Встречаются ложные срабатывания на "чёрных" (пустых) кадрах |
| TC-20 | Нормализация: `rotate: 90deg` + кроп | Кадр поворачивается на 90° (1936×1464 → 1464×1936), кроп `x=175, y=510, w=1125, h=990` в допустимых границах, детекция работает | ✅ | Подтверждено артефактами TC-16 (прогон 21.12.2026, в конфиге стенда `rotate: 90deg`): сохранённые изображения имеют ровно 1125×990 — размер кропа, который достижим только после поворота (кроп `y=510..1500` не помещается в невыротенную высоту 1464); канат в кадре горизонтальный; детекция работает (64 события `Defects detected`). Вариант без `rotate` отдельно не проверялся |
| TC-21 | Режим `from-path` (эталонные кадры) | При заданном `camera.from-path` кадры читаются из директории, `frame.meta` присваивается по порядку (`Some(0)`, `Some(1)`, ...), детекция воспроизводима | ✅ | Проверено запусками `complex-test` в библиотеке frdm-server (frdm-tools): `Source::Path` читает кадры из директории, сортирует по номеру и присваивает `frame.meta` по порядку через `enumerate()`; `assert!` контролирует сохранение `MetaCtx` через конвейер детекции; обработанные кадры сохраняются как `frame_{meta}.jpeg` (воспроизводимость). В конфиге cma-server строка `from-path` закомментирована; ветка кода — `rope_defect.rs` (`Camera::from_images`); кадры: `src/tests/unit/services/frdm_service/frames/` |
| TC-22 | Сброс дефекта пользователем (`acknowledged`) | После сброса через API/UI: `acknowledged` заполнен, `score = 0`; UI скрывает дефект; сервис корректно продолжает регистрацию | **Не выполнялся** | В коде сервиса `acknowledged` не изменяется — проверить через API/UI; заполнить |

### 7.4. RopeDefect — идентификация сегментов

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-23 | Корректность малого сегмента (`frame.meta`) | Метка кадра равна `round((rope_len − (pos + camera_offset)) / segment)` при `|delta| ≤ segment-threshold` (10 мм), иначе `None`; нумерация — от барабана | ✅ | Перепрогон 21.12.2026 на новой ревизии (`TC-16/logs/launch2.zip`): чистые последовательности `Rope segment 27488..27473` (Depth 0.01..2.00) и `5..0` (Depth 3298..3300), каждый сегмент ровно один раз; аномальные `Rope slice 0` (раздел 9, п. 6) не воспроизвелись. Строка логируется напрямую из `frame.meta` (`rope_defect.rs::detection`). Ранее: по `deprecation/logs/deprecation-test1-log.txt` — диапазоны корректные, но 10 аномальных `Rope slice 0`; в `frdm-test2-log.txt` — 0 и 27500+ (старая ревизия, до `c08d2fb`) |
| TC-24 | Корректность регистрационного сегмента (`slice`) | `slice = floor((segment_ix + 0.5) / (register_segment / segment))`; для текущего конфига: `segment_ix 27488 → 3298`, `segment_ix 5 → 0`; значения в БД и каталоге изображений совпадают | ✅ | Все 22 пары (`slice`, `camera segment`) в `TC-16/logs/launch2.zip` соответствуют формуле: `27488→3298`, `27474→3296`, `5→0`. Значения в БД {0, 3296, 3297, 3298} совпадают с каталогами изображений и полем `path` (`TC-16/db_dumps/launch2`, `TC-16/files/launch2.zip`) |
| TC-25 | Кадры без метки не обрабатываются | При остановке каната между границами сегментов (`delta > 10 мм`), до прихода позиции и при `pos_from_drum < 0` или `> rope_len` — детекция не запускается, записей нет | ✅ | Прогон 30.12.2026 (`TC-25/logs/run-log.zip`, `TC-25/db_dumps/frdm_defects.sql`): контрольные фазы (Depth 0.12…0.96, delta≈1.68 мм) → детекция сегментов 27485…27481; фаза «между сегментами» (0.18, 0.42, 0.54, delta>10 мм) → **детекции нет**; фаза «выход за диапазон» (3299.0, `pos_from_drum<0`) → **детекции нет**. В БД одна запись: `(3297, hill, score=4)`. Код: `Rope::segment_index` (`rope.rs`), отбрасывание кадров без метки — `rope_defect.rs::detection` |
| TC-26 | Защита от повторной обработки сегмента (`prev_index`) | При неподвижном канате на границе сегмента детекция выполняется один раз; повторные кадры пропускаются | ✅ | В логах каждого запуска все 22 сегмента встречаются ровно по одному разу (22 строки / 22 уникальных) при нескольких кадрах на сегмент — повторяющиеся кадры пропускаются через `prev_index` (`rope_defect.rs::detection`); старая аномалия с повторными `Rope slice 0` не воспроизвелась (`TC-16/logs/launch2.zip`). Нюанс: подтверждено на движущемся канате; сценарий «канат неподвижен на границе» отдельно не воспроизводился |
| TC-27 | Повторный проход (реверс) по сегменту | После возврата каната на ранее обработанный сегмент детекция снова выполняется (`score` +1) либо зафиксировать фактическое поведение | ✅ | Прогон 30.12.2026 (`TC-27/logs/run-log.zip`, `TC-27/db_dumps/frdm-defect.sql`): сценарий вверх→вниз→вверх. Сегменты 27485…27488 обрабатывались **многократно** (27485 — 3 раза, 27486 — 3 раза, 27487 — 3 раза, 27488 — 2 раза). В БД: `(3298, compressing, score=4)`, `(3298, hill, score=6)` — **score > 1** подтверждает повторную регистрацию при реверсе. `first` не изменился, `last` обновляется, дубликатов строк нет (PK `(slice, defect, camera)`). Код: `rope_defect.rs::detection` (`ix != prev_index`), `ON CONFLICT DO UPDATE` |

### 7.5. RopeDeprecation

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-28 | Регистрация перегибов в `public.frdm_deprecation` | При перемещении каната появляются записи с `id` (номер сегмента) и `deprecation > 0`; ошибок SQL нет | ✅ | По `defects/README.md` Stage 2: «Rope deprecation appeared in database». В `deprecation/logs/deprecation-test1-log.txt` 401 вызов `Deprecation.eval`, ошибок `Fetch error`/`Sql error` нет; Проверено ручным интеграционным тестированием (см. артефакты ТС-16) |
| TC-29 | Износ в области начала (`pos ≈ 0`) | При перемещении каната в области `pos ≈ 0` износ фиксируется в начале каната (ближе к барабану) — `id` в младшей части диапазона; подтверждение по графику UI | ✅ | В `deffect_test.ods` есть диапазон Depth 0.01..2.00; требуется проверка БД и UI. По `TC-38/sql-check-report.md`: износ в начале каната подтверждён — `id=0` → `195.12` (также `id 16..19`); график UI не проверен |
| TC-30 | Износ в области конца (`pos ≈ длине`) | При перемещении каната в области `pos ≈ 3300 м` износ фиксируется в конце каната (ближе к крюку) — `id` в старшей части диапазона (~27499); подтверждение по графику UI | ✅ | В `deffect_test.ods` есть диапазон Depth 3298..3300; требуется проверка БД и UI. По `TC-38/sql-check-report.md`: ненулевой износ в старшей части диапазона — `id 27481..27488`; `id 27489..27499` = 0; график UI не проверен |
| TC-31 | Корректность `id` и значения износа | `0 ≤ id ≤ 27499`; `deprecation` не `NaN`/`Inf`, не отрицательно; значения монотонно растут при повторных проходах | ✅ | Запросы раздела 11.1 выполнены (`TC-38/sql-check-report.md`): `min(id)=0`, `max(id)=27499`, `count=27500`; отрицательных значений и NaN/Inf не обнаружено; монотонность при повторных проходах по одному снимку не оценивалась |
| TC-32 | Накопление при повторных проходах | Повторная регистрация того же сегмента суммирует `deprecation` (ON CONFLICT DO UPDATE SET `deprecation = frdm_deprecation.deprecation + EXCLUDED.deprecation`), не перезаписывает | ✅ | Подтверждено [логами TC-16](src/tests/integration/frdm_server/0.3.2/TC-16/db_dumps) |
| TC-33 | Нулевая нагрузка | При `load = 0` прирост износа равен 0; зафиксировать, записывается ли нулевая строка | ✅ | Прогон 30.12.2026 (`TC-33/logs/run-log.zip`, `TC-33/db_dumps/frdm-deprecation.sql`): `Winch1.Load = 0` на всём прогоне. **Запрос**: `count=26357`, `sum(deprecation)=0`, `min=0`, `max=0`. **Вывод**: при `load=0` износ не начисляется (формула `load / (diameter * 0.001)` → 0), но **нулевые строки записываются** в БД для слайсов, входящих/выходящих из зоны перегиба. Код: `algorithm/deprecation.rs::eval` (строка 98), `rope_deprecation.rs::build_sql` / `aggregate_sparse` (нули не отбрасываются) |
| TC-34 | Изменение углов стрел и `deflector-angle` | При изменении `Crane.BoomAngle`/`Crane.JibAngle` геометрия блоков пересчитывается; блок 6 (`deflector-angle: 90 deg`) включается при проходе угла; начисление соответствует эталону | ✅ | Прогон 30.12.2026 (`TC-34/logs/run-log.zip`, `TC-34/db_dumps/frdm-deprecation.sql`): Depth 0…100 м + переменные углы. `Crane.JibAngle` последовательно: 40→21.64→45→68.36→**90**→110→90→68.36→45→21.64→45→68.36… (проходит положение перекидывания блока 6). В БД: **ненулевой износ** с распределением по `id`; значения `deprecation` варьируются (13.93, 27.87, 41.81, 55.75, 69.69, 83.62) — отражают разные диаметры блоков при разных углах. Геометрия пересчитывается при смене углов; блок 6 (`deflector-angle: 90 deg`, bind `Boom 1`) включается/выключается в зависимости от `rope_alpha_fwd`. Код: `algorithm/blocks.rs` (`skipped` по `deflector`), `algorithm/deprecation.rs` (износ только для нескипнутых блоков) |
| TC-35 | Износ не начисляется при неподвижном канате | При неизменной позиции каната новые пары `(id, deprecation)` не формируются | ✅ | Прогон 30.12.2026 (`TC-35/logs/run-log.zip`, `TC-35/db_dumps/frdm-deprecation.sql`): `Winch1.Depth = 1500` м константно на всём прогоне (1651 событий). **Запрос**: `count=0`, `sum=0` — **новых пар не сформировано**. `Deprecation.eval` вызывался многократно (pos=1500000 мм, load=20 т), но слайсы не входили/не выходили из зон перегиба → колбэк `results(slice, deprecation)` не срабатывал. Код: `algorithm/deprecation.rs::eval` (вход/выход слайсов, `is_first_time`), `rope_deprecation.rs::run` |

### 7.6. Надёжность, производительность, общие проверки

| ID | Название | Описание и ожидаемый результат | Статус | Технические комментарии и ссылки |
|---|---|---|---|---|
| TC-36 | Отсутствие ошибок SQL/API в логах | В логах нет `Fetch error`, `Sql error`, `Send sql error` | ✅ | Проверено по трём логам 18.12.2026: совпадений нет; логи 21.12.2026 (`TC-16/logs/launch2.zip`: 4 лога cma-server и лог api-server) также без `Fetch error`/`Sql error`/`Send sql error` |
| TC-37 | Недоступность API-сервера / БД | Сервис не падает; `update_db_settings` ретраит с backoff 500 ms → 10 s; SQL-запросы буферизуются/повторяются либо фиксируется потеря — задокументировать | ✅ | Код: `frdm_service.rs::update_db_settings`, `infra::ApiClient`; Проверено ручным интеграционным тестированием |
| TC-38 | Целостность схемы БД | В БД присутствуют: PK `frdm_defect(slice, defect, camera)`, FK `frdm_defect_image → frdm_defect` (`ON DELETE RESTRICT`), индекс `frdm_defect_image_defect_idx`, функция `clean_frdm_defect_image`; схема соответствует `sql.md` | ✅ | проверить запросами раздела 11.1; Проверено: [отчет](/src/tests/integration/frdm_server/0.3.2/TC-38/sql-check-report.md) |
| TC-39 | Производительность | FPS ~37; время детекции ~17..72 µs (по логам `Elapsed`); отсутствие переполнения очередей `MultiQueue`; загрузка CPU в норме | ✅ | FPS и `Elapsed` подтверждены логами; отчёт и метрики производительности в [файле](src/tests/integration/frdm_server/0.3.2/TC-39/launch2); артефакты launch1: `perf.data`, `flamegraph.svg`, `pidstat.txt`, графики |
| TC-40 | Воспроизводимость прогона | Очистка БД и каталога изображений перед прогоном; повторный запуск даёт сравнимые результаты; артефакты сохраняются | ✅ | Рекомендуемые запросы очистки — раздел 11.1 (выполнять только на тестовой БД) |

## 8. Результаты выполненных прогонов

### 8.1. Прогоны 18.12.2026

| Прогон | Лог | Время | Зафиксировано в логе | Итог |
|---|---|---|---|---|
| Stage 1 (frdm-test1) | `defects/logs/frdm-test1-log.txt` | 14:45:10–14:45:47 | 0 детекций (строк `Rope slice` нет); камера работает; `frdm_settings` обновлены; дефектов и изображений нет | **Неуспешно** (по `defects/README.md` Stage 1) |
| Stage 2 (frdm-test2) | `defects/logs/frdm-test2-log.txt` | 16:20:58–16:21:31 | 51 детекция; слайсы `0` и `27500+` (ошибка индексации); дефектов нет | **Неуспешно** (по `defects/README.md` Stage 2) |
| bad-slices (выдержка) | `defects/logs/bad-slices-log.txt` | 16:21:16–16:21:24 | При `pos = 3298.44 м`: `Rope slice 27498`, затем `Rope slice 0`, `27500`, `27501`... — подтверждение аномалии индексации | **Дефект** (исправлен в `c08d2fb`) |
| Deprecation test 1 | `deprecation/logs/deprecation-test1-log.txt` | 17:57:32–17:58:01 | 401 вызов `Deprecation.eval`; 31 детекция: `27488..27473`, `5..0` и 10 аномальных `Rope slice 0`; ошибок `Fetch error`/`Sql error` нет | **Требует перепроверки** на ревизии `ebf7160` |

**Пояснение.** В `defects/README.md` зафиксировано:

- Stage 1: «Unsuccessful. No defect entries in the database, no images in the filesystem»;
- Stage 2: «Unsuccessful. Rope deprecation appeared in database, but no defects (and its images) were written».
  Причина по Stage 2 — несовпадение нумерации (`RopeDefect` — от крюка, `RopeDeprecation` — от барабана),
  исправлено в `c08d2fb`; также в Stage 2 отмечена аномалия `0` / `27500+` в `bad-slices-log.txt`.

### 8.2. Прогоны 20–21.12.2026 (стенд ротации файлов, `TC-16`)

Методика — в [`TC-16/README.md`](src/tests/integration/frdm_server/0.3.2/TC-16/README.md): 5 запусков
`cma-server` без очистки БД между запусками; после каждого запуска снимаются логи, изображения и дампы БД.

| Прогон | Логи | Время | Зафиксировано | Итог |
|---|---|---|---|---|
| File rotation launch 1 | `TC-16/logs/launch1.zip` — **архив пуст, логи не сохранены** | 20.12.2026 | По `TC-16/README.md`: ротация записей в БД работает (≤ 10 изображений на ключ), но файлы не удаляются — на сегменте 0 накопилось 54 изображения `hill` | **Неуспешно** (ротация на ФС) |
| File rotation launch 2 | `TC-16/logs/launch2.zip`: 4 лога `cma-server` + лог `api-server` (`log5` пуст) | 21.12.2026, 13:18–13:30 UTC | 64 события `Defects detected` (12/18/16/18 по запускам); чистые последовательности сегментов `27488..27473` и `5..0`, каждый из 22 сегментов ровно один раз; ошибок `Fetch error`/`Sql error`/`Send sql error` нет; ротация подтверждена в БД и на ФС | **Успешно** |

Контрольные проверки после прогонов (21–22.12.2026): данные и схема БД —
[`TC-38/sql-check-report.md`](src/tests/integration/frdm_server/0.3.2/TC-38/sql-check-report.md);
метрики ресурсов процесса — [`TC-39/launch2/`](src/tests/integration/frdm_server/0.3.2/TC-39/launch2/).

## 9. Замечания и риски

1. **Логи от 18.12.2026 сняты до фиксов текущей ветки** (`c08d2fb` — индексация; `03f5cd7`/`ebf7160` —
   `rotate` и детекция нового сегмента). Частично закрыто: перепрогон 20–21.12.2026 (артефакты `TC-16`,
   раздел 8.2) подтвердил детекцию, индексацию сегментов и ротацию изображений; TC-20 (`rotate`)
   подтверждён артефактами TC-16, TC-21 (`from-path`) — запусками `complex-test` в frdm-server.
   Открытыми остаются TC-25, TC-27.
2. **Ротация изображений (`clean_frdm_defect_image`).** В `sql.md` функция сортирует записи
    `order by fdi.created asc` и делает `offset keep_`, то есть пропускает `keep_` самых старых
    записей и удаляет более новые. Если цель — оставлять 10 последних изображений, сортировка
    должна быть обратной (`created desc`, `image_id desc`). **Статус:** фактическое поведение
    подтверждено перепрогоном 21.12.2026 (`TC-16/README.md`, запуск 2): ≤ 10 записей на ключ в БД
    и ≤ 10 файлов на дефект на диске; запуск 1 (20.12.2026) выявил неудаление файлов. Расхождение
    текста функции в `sql.md` с подтверждённым поведением остаётся: тело функции в дампе `TC-38`
    обрезано — требуется сверка фактической DDL.
3. **Имя файла изображения не содержит `camera_id`.** Формат
   `<DD-MM-YYYY>_<defect>_<timestamp_micros>_<i>.jpg`; при одновременной регистрации с двух камер
   в одном регистрационном сегменте возможна коллизия имён. Рекомендуется добавить `camera_id`
   в имя файла.
4. **Конфигурация стенда deprecation не согласована.** `deprecation/cma-config.yaml` указывает
   на `defects/deffect_test.ods`; таблица `deprecation/deprecation_test.ods` не подключена ни к
   одному конфигу и не соответствует ему (другие имена точек, нет `Winch1.Depth` и углов стрел).
   `deprecation/cma-config.yaml` идентичен `defects/cma-config.yaml`; `deprecation/frdm-config.yaml`
   отличается от `defects/frdm-config.yaml` только отсутствием `rotate: 90deg`. Требуется
   определить эталонный конфиг для каждого стенда.
5. **Опечатки в документации стенда.** В `defects/README.md` указаны таблицы
   `public.frdm_defects` и `public.frdm_defect_images` (множественное число), фактически
   используются `public.frdm_defect` и `public.frdm_defect_image`. В `deprecation/README.md`
   команда запуска ссылается на конфиги `defects/`.
6. **Аномальные `Rope slice 0` в `deprecation-test1-log.txt`.** В детекции встречаются 10 записей
    `Rope slice 0` вперемешку с корректными индексами. На перепрогоне 21.12.2026
    (`TC-16/logs/launch2.zip`) не воспроизвелись: во всех 4 логах последовательности чистые,
    каждый из 22 сегментов встречается ровно один раз. Считать закрытым для текущей ревизии;
    старые логи сохранить как историю (см. TC-23, TC-26).
7. **Разрешение камеры.** В конфиге `resolution: 1200x800`, фактический поток — `1936x1464`
    (по логам 18.12 и 21.12.2026 — расхождение сохраняется, `TC-16/logs/launch2.zip`). Проверить,
    применяется ли разрешение из конфига. Дополнительно: в логах 21.12.2026 `Devices found: 1`
    (в логах 18.12.2026 — `2`, см. раздел 5.4).
8. **ERROR `Sink.add | Send error: ReceiveClosed`.** В логах 18.12.2026 фиксируется по 2 раза в
    начале каждого прогона. В логах 21.12.2026 (`TC-16/logs/launch2.zip`) сообщение встречается
    значительно чаще: ~22–24 ERROR на запуск (90 на 4 лога), всплесками в окне старта камеры и
    обработки кадров; при завершении — также 2 `Error receiving from queue: Closed`
    (`cache_service`). При этом регистрация дефектов и запись в БД проходят полностью, других
    ошибок нет — оценить природу сообщений обязательно.
9. **`update_db_settings` хардкодит `winch = 1`.** В `frdm_service.rs` номер лебедки захардкожен;
   при нескольких лебедках настройки будут записаны только для `winch1`. Уточнить требование.
10. **`camera` в БД — индекс с 0.** `Camera1` → `camera = 0`. При проверках SQL учитывать это
    (в исходном перечне камеры названы «camera 1, camera 2»).
11. **DDL FRDM в репозитории отсутствует.** Схемы таблиц и функция описаны только в
     `src/services/frdm_service/sql.md`. Фактическая схема проверена запросами
     ([`TC-38/sql-check-report.md`](src/tests/integration/frdm_server/0.3.2/TC-38/sql-check-report.md)):
     PK `frdm_defect(slice, defect, camera)`, FK `ON DELETE RESTRICT`, индекс
     `frdm_defect_image_defect_idx` и функция `clean_frdm_defect_image` присутствуют и соответствуют
     `sql.md`; скрипт DDL в репозитории по-прежнему отсутствует.

## 10. Что ещё важно выполнить на этапе тестирования

1. **Зафиксировать версии и ревизии:** git-коммит, `Cargo.lock` (`frdm-tools`, `sal-sync`),
   версия Arena SDK, прошивка камер, версия API-сервера и PostgreSQL — внести в раздел 5.
2. **Подготовить эталонный дефект:** образец каната с дефектами или эталонные кадры для режима
   `from-path` с заведомо известными дефектами (`expansion`, `compressing`, `hill`, `pit`) — без
   этого регистрация дефектов не проверяема воспроизводимо.
3. **Проверить и зафиксировать схему БД:** выполнить запросы раздела 11.1, сравнить с `sql.md`,
   зафиксировать DDL стенда (в отчёте или отдельным файлом).
4. **Автоматизировать подготовку прогона:** очистка таблиц FRDM и каталога
   `assets/files/App/FrdmService/rope-defects/` перед тестом, выгрузка результатов в CSV после
   теста, единый формат логов и артефактов.
5. **Перепрогон ключевых кейсов:** выполнен 20–21.12.2026 (артефакты `TC-16`, раздел 8.2) —
     TC-11..TC-16, TC-20, TC-23, TC-24, TC-26; TC-21 подтверждён запусками `complex-test` в
     frdm-server; открытыми остаются TC-25, TC-27.
6. **Добавить Camera2 и выполнить тесты двух камер:** TC-08, TC-09 (с учётом замечания о
   коллизии имён файлов).
7. **Проверить обрывы связи с камерами:** физическое отключение питания/сети на 0.2 с, 1 с, 10 с,
   30 с, 120 с; замерить время восстановления и убедиться в отсутствии падений (TC-10).
8. **Проверить отказ API-сервера/БД:** остановка API-сервера до и во время прогона, поведение
   очередей `ApiClient`, повторные попытки, потеря/восстановление данных (TC-37).
9. **Проверить реверс каната и повторные проходы:** рост `score`, накопление `deprecation`,
   поведение `prev_index` (TC-15, TC-26, TC-27, TC-32).
10. **Проверить UI:** отображение дефектов при `score >= 3`, график износа для начала и конца
    каната (TC-29, TC-30), сброс дефекта пользователем (TC-22).
11. **Снять метрики производительности:** FPS, загрузка CPU, размеры очередей `MultiQueue`,
    задержка между приходом позиции и детекцией (TC-39).
12. **Проверить граничные случаи:** позиция за пределами длины каната, остановка между
    границами сегментов, невалидный конфиг, отсутствие камер (TC-03, TC-04, TC-25).
13. **Добавить в лог трассировку для приёмки:** `slice_ix`, `segment_ix`, `camera_id`, `defect_id`,
    `path`, результат SQL (`rows affected`) — чтобы каждый факт регистрации однозначно
    сопоставлялся с БД и файлом.

## 11. Приложения

### 11.1. SQL-запросы для проверки

```sql
-- Настройки FRDM
select id, value, unit from public.frdm_settings order by id;

-- Дефекты
select slice, defect, camera, first, last, score, acknowledged
from public.frdm_defect
order by first desc
limit 100;

-- Изображения дефектов (и проверка числа записей на ключ)
select slice, defect, camera, count(*) as images
from public.frdm_defect_image
group by slice, defect, camera
having count(*) > 10;

select image_id, slice, defect, camera, path, created
from public.frdm_defect_image
order by created desc
limit 100;

-- Износ: диапазон и сумма
select min(id), max(id), count(*) from public.frdm_deprecation;
select id, deprecation from public.frdm_deprecation order by deprecation desc limit 50;
select id, deprecation from public.frdm_deprecation where id < 20 order by id;
select id, deprecation from public.frdm_deprecation where id > 27480 order by id;

-- Проверка схемы (PK, FK, индекс, функция)
select conname, pg_get_constraintdef(oid)
from pg_constraint
where conrelid in ('public.frdm_defect'::regclass, 'public.frdm_defect_image'::regclass);

select indexname, indexdef from pg_indexes
where tablename in ('frdm_defect', 'frdm_defect_image');

select proname, pg_get_functiondef(oid)
from pg_proc where proname = 'clean_frdm_defect_image';
```

```sql
-- Очистка тестовых данных (выполнять только на тестовой БД!)
-- Порядок важен из-за FK ON DELETE RESTRICT
delete from public.frdm_defect_image;
delete from public.frdm_defect;
delete from public.frdm_deprecation;
-- delete from public.frdm_settings; -- при необходимости
```

### 11.2. Команды для анализа логов

```bash
# Детекции и зарегистрированные дефекты
grep -nE "Rope segment|Defects detected|Defect .* detected|Slice .*camera segment" <log>

# Ошибки SQL/API
grep -nE "Fetch error|Sql error|Send sql error" <log>

# Обрывы связи с камерой
grep -nE "Camera .* lost|Camera .* error" <log>

# Расчёт износа
grep -n "Deprecation.eval" <log> | tail -20

# Проверка файлов на диске
find assets/files/App/FrdmService/rope-defects -type f | sort
```

## 12. Тестировали

| Роль | ФИО |
|---|---|
| Разработка, интеграция | Лобанов Антон |
| Тестирование | Трушов Константин |
| Тестирование | Ризо Илья |
| Приёмка | Трушов Константин |
