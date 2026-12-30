# TC-33 — Нулевая нагрузка

**Статус отчёта:** ⏳ не выполнялся.
**Кейс:** `test-report.md` → 7.5 RopeDeprecation.

## Цель

Подтвердить, что при `Winch1.Load = 0` **прирост износа равен 0**, и зафиксировать,
записывается ли нулевая строка в `public.frdm_deprecation`.

## Формула расчёта износа (упрощённая, см. `algorithm/deprecation.rs`)

```
deprecation(slice) = load / (block.diameter * 0.001)   -- load, т;  diameter, мм -> м
```

При `load = 0` → `deprecation = 0` для каждого слайса. Запись в БД:

```sql
INSERT INTO public.frdm_deprecation (id, deprecation) VALUES (id, 0)
ON CONFLICT (id) DO UPDATE SET deprecation = frdm_deprecation.deprecation + EXCLUDED.deprecation;
```

`aggregate_sparse` **не отбрасывает нулевые** значения, поэтому для слайсов, входящих/
выходящих из зоны перегиба блока, могут записываться строки с `deprecation = 0`
(или существующие строки увеличиваются на 0). **Накопленный износ не растёт.**

## Сценарий (`load_zero_test.ods`)

Таблица скопирована из `deprecation/deprecation_test.ods`; изменено только значение
колонки `value` группы `Events` для точки `Winch1.Load` (`20` → `0`). Остальные строки
(инициализация углов и полный проход `Winch1.Depth` 0…3300 м) сохранены без изменений.
Шапка (rows 0–5, включая строку `Unit`) и формула сохранены.

> Примечание: в `deprecation/cma-config.yaml` (эталон) путь указывал на
> `defects/deffect_test.ods`, т.е. `deprecation_test.ods ранее не был подключён.
> Здесь создан отдельный cma-конфиг, указывающий на `TC-33/load_zero_test.ods`.

## Состав каталога

| Файл | Назначение |
|---|---|
| `load_zero_test.ods` | `deprecation_test.ods` с `Winch1.Load = 0` |
| `frdm-config.yaml` | конфиг (копия `defects/frdm-config.yaml`): секция `rope-deprecation` с `load: Winch1.Load` |
| `cma-config.yaml` | cma-конфиг, `path` → `TC-33/load_zero_test.ods` |

## Подготовка (очистка БД)

Чтобы измерить прирост честно, очистите таблицу износа перед прогоном:

```sql
truncate table public.frdm_deprecation;
-- либо: delete from public.frdm_deprecation;
```

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-33/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-33/frdm-config.yaml
```

## Ожидаемый результат / проверка

```sql
-- накопленный износ должен быть 0
select count(*) as rows, coalesce(sum(deprecation), 0) as total_deprecation,
       min(deprecation) as min_v, max(deprecation) as max_v
from public.frdm_deprecation;
```

Ожидания:
- `total_deprecation = 0` (прирост износа отсутствует).
- `min_v = max_v = 0` (все записи нулевые).
- Зафиксируйте **фактическое** число строк: записываются ли нулевые строки
  (ожидаемо — да, для слайсов, входящих/выходящих из зоны перегиба), или таблица пуста.

## Примечания

- Для сравнения: эталонный `deprecation_test.ods` с `Winch1.Load = 20` даёт ненулевой
  износ (см. TC-28…TC-32, `TC-38/sql-check-report.md`).
- Код: `algorithm/deprecation.rs::eval` (формула `load / (diameter * 0.001)`),
  `rope_deprecation.rs::build_sql` / `aggregate_sparse`.
