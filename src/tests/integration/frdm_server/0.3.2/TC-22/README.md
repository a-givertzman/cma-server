# TC-22 — Сброс дефекта пользователем (`acknowledged`)

**Статус отчёта:** ⏳ не выполнялся (ручная проверка через API/UI).
**Кейс:** `test-report.md` → 7.3 RopeDefect — регистрация дефектов.

## Цель

Подтвердить, что после сброса (acknowledge) дефекта пользователем через API/UI:
- поле `acknowledged` в `public.frdm_defect` заполняется (timestamp);
- `score` сбрасывается в `0`;
- UI скрывает дефект (UI показывает дефект при `score >= 3`);
- сервис корректно **продолжает** регистрацию новых дефектов.

## Почему нет ODS/конфигов в каталоге

В коде сервиса `acknowledged` **не изменяется** — сброс выполняет внешний API/UI
(сервер Crane Data Server / веб-интерфейс). Поэтому кейс является ручным:
для получения дефекта используйте эталонный прогон из `defects/` (или любой другой),
затем выполните сброс и проверьте состояние БД/UI.

Схема `public.frdm_defect` (см. `src/services/frdm_service/sql.md`):

```
slice | defect | camera | first | last | score | acknowledged
-- score: UI покажет дефект при score >= 3
-- acknowledged: момент сброса (score = 0) дефекта пользователем, timestamp null
```

## Процедура

### Шаг 1. Получить дефект

Запустите эталонный прогон дефектов (или используйте уже существующие записи):

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml \
  --config src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml
```

Дождитесь появления записи с `score >= 1` (лучше `>= 3`, чтобы дефект отображался в UI).

### Шаг 2. Зафиксировать состояние «до»

```sql
select slice, defect, camera, first, last, score, acknowledged
from public.frdm_defect
order by last desc;
```

Сохраните результат (например, `(slice, defect, camera)` и текущий `score`).

### Шаг 3. Выполнить сброс через API/UI

Выполните сброс дефекта через API или UI Crane Data Server (действие «acknowledge»/«сброс»).
Типовой SQL, который эквивалентен сбросу (для сверки; фактический вызов — через API/UI):

```sql
update public.frdm_defect
set acknowledged = current_timestamp,
    score = 0
where slice = :slice and defect = :defect and camera = :camera;
```

### Шаг 4. Проверить состояние «после»

```sql
select slice, defect, camera, first, last, score, acknowledged
from public.frdm_defect
where slice = :slice and defect = :defect and camera = :camera;
```

Ожидается: `acknowledged` заполнен (not null), `score = 0`, `first` не изменился.

### Шаг 5. Проверить UI

Убедитесь, что UI больше не отображает сброшенный дефект (порог `score >= 3`).

### Шаг 6. Проверить продолжение регистрации

Продолжите прогон (или дождитесь новых кадров). Убедитесь, что сервис по-прежнему
регистрирует дефекты (новые записи / рост `score` у других сегментов), т.е. сброс
не нарушил работу `RopeDefect`.

## Критерии прохождения

- [ ] `acknowledged` заполнен после сброса.
- [ ] `score = 0` после сброса.
- [ ] `first` не изменился.
- [ ] UI скрывает сброшенный дефект.
- [ ] Сервис продолжает регистрацию новых дефектов.

## Примечания

- Точный вызов сброса (endpoint API / действие UI) зависит от версии Crane Data Server
  и веб-интерфейса; в репозитории cma-server сброс не реализован.
- Заполните фактические значения `(slice, defect, camera)` и результаты в отчёте.
