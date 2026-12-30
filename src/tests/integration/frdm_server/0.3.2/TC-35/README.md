# TC-35 — Износ не начисляется при неподвижном канате

**Статус отчёта:** ⏳ не выполнялся.
**Кейс:** `test-report.md` → 7.5 RopeDeprecation.

## Цель

Подтвердить, что при **неизменной позиции** каната новые пары `(id, deprecation)`
не формируются (износ не начисляется).

## Механизм (см. `algorithm/deprecation.rs::eval`)

Новое значение износа отправляется в БД только для слайсов, которые **вошли** или
**вышли** из зоны перегиба блока между двумя соседними `eval` (сравнение `self.blocks[ix]`
и `current`). Если позиция каната неизменна, геометрия и набор слайсов не меняются →
входа/выхода нет → колбэк `results(slice, deprecation)` не вызывается → новых строк нет.

Дополнительно: первый `eval` (когда впервые доступны `pos` и `load`) выполняет инициализацию
`self.blocks` с флагом `is_first_time = true` и тоже **не** отправляет колбэк.

## Сценарий (`static_test.ods`)

Таблица скопирована из `deprecation/deprecation_test.ods`; перегенерирована только data-секция
(шапка rows 0–5 и формула сохранены). Изменены только значения колонки `value` группы `Events`:

- `Winch1.Depth`: **все** значения приведены к константе `1500` м (канат неподвижен).
- `Crane.JibAngle = 40`, `Crane.BoomAngle = 50`, `Winch1.Load = 20` — заданы один раз (как в эталоне).

Таким образом, позиция и углы постоянны на всём протяжении прогона.

## Состав каталога

| Файл | Назначение |
|---|---|
| `static_test.ods` | `deprecation_test.ods` с константным `Winch1.Depth = 1500` |
| `frdm-config.yaml` | конфиг (копия `defects/frdm-config.yaml`): секция `rope-deprecation` |
| `cma-config.yaml` | cma-конфиг, `path` → `TC-35/static_test.ods` |

## Подготовка (очистка БД)

```sql
truncate table public.frdm_deprecation;
```

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-35/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-35/frdm-config.yaml
```

## Ожидаемый результат / проверка

```sql
select count(*) as rows, coalesce(sum(deprecation), 0) as total
from public.frdm_deprecation;
```

Ожидания:
- `rows = 0` (или `total = 0`) — новые пары `(id, deprecation)` не сформированы.
- В логах `RopeDeprecation.eval` присутствует инициализация (первый `eval`), но нет
  отправленных пар `(slice, deprecation)` (колбэк не вызывается при неизменной позиции).

## Примечания

- В отличие от TC-27 (реверс: позиция меняется → слайсы входят/выходят → износ начисляется),
  здесь позиция постоянна → начисления нет.
- Код: `algorithm/deprecation.rs::eval` (вход/выход слайсов, `is_first_time`),
  `rope_deprecation.rs::run` (вызов `eval` на каждое входное событие).
