# TC-34 — Изменение углов стрел и `deflector-angle`

**Статус отчёта:** ⏳ не выполнялся.
**Кейс:** `test-report.md` → 7.5 RopeDeprecation.

## Цель

Подтвердить, что при изменении `Crane.BoomAngle` / `Crane.JibAngle`:
- геометрия блоков пересчитывается;
- блок 6 (`deflector-angle: 90 deg`, bind `Boom 1`) включается/выключается при
  проходе стрелой положения перекидывания;
- начисление износа соответствует эталону (учитывает включение/выключение блока 6).

## Механизм `deflector-angle` (см. `algorithm/blocks.rs`, `algorithm/block.rs`)

```rust
if let Some(deflection) = next.deflector && rope_alpha_fwd.abs() > deflection {
    next.skipped = true;   // блок исключается из расчёта
}
```

- У блока, у которого задан `deflector-angle`, состояние `skipped` зависит от угла каната
  `rope_alpha_fwd` (вычисляется из углов стрел и геометрии блоков).
- Если блок `skipped`, его слайсы **не получают износ**
  (`algorithm/deprecation.rs`: `let current = if block.skipped { Ok(vec![]) } else { ... }`).
- `deflector-angle: 90 deg` означает положение «вертикально вниз»
  (см. `rope_deprecation/README.md`, строка про `deflector-angle`).

Конфигурация в каталоге — кран YSZ (2 стрелы, 7 блоков, `deflector-angle` на блоке 6),
аналог юнит-конфига `ysz-deprecation_test.yaml` (см. `rope_deprecation/README.md`).
Блок 6 привязан к `Boom 1` (Rotary-Boom, угол — `Crane.JibAngle`);
главная стрела (Main-Boom) использует `Crane.BoomAngle` (parking 68.36°),
поворотная (Rotary-Boom) — `Crane.JibAngle` (parking 21.64°).

## Сценарий (`angles_test.ods`)

Таблица скопирована из `deprecation/deprecation_test.ods`; перегенерирована только
data-секция (шапка rows 0–5 и формула сохранены). Изменены значения колонок
`time`/`name`/`value` группы `Events`:

- `Winch1.Depth`: плавный проход 0 → 100 м (шаг 2 м).
- `Crane.JibAngle`: последовательное изменение, проходящее положение перекидывания
  (21.64 → 45 → 68.36 → **90** → 110 → 90 → 68.36 → 45 → 21.64 → …), каждые ~10 м хода.
- `Crane.BoomAngle`: изменение 68.36 → 50 → 68.36 → 80 → … (соотносительно с JibAngle).

Цель — изменить `rope_alpha_fwd` так, чтобы блок 6 переключался между `skipped` и активным
состоянием при пересечении угла перекидывания.

## Состав каталога

| Файл | Назначение |
|---|---|
| `angles_test.ods` | Depth 0…100 м + переменные `Crane.BoomAngle` / `Crane.JibAngle` |
| `frdm-config.yaml` | конфиг YSZ (копия `defects/frdm-config.yaml`): блок 6 `deflector-angle: 90 deg`, bind `Boom 1` |
| `cma-config.yaml` | cma-конфиг, `path` → `TC-34/angles_test.ods` |

## Подготовка (очистка БД)

```sql
truncate table public.frdm_deprecation;
```

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-34/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-34/frdm-config.yaml
```

## Ожидаемый результат / проверка

- В логах `RopeDeprecation` / `Blocks.eval` фиксируется пересчёт геометрии при смене углов;
  для блока 6 меняется состояние `skipped` (включение/выключение) при проходе угла перекидывания.
- Распределение износа по `id` меняется синхронно с вкл/выкл блока 6: слайсы блока 6
  получают износ только в активном состоянии.

```sql
-- распределение износа по сегментам
select id, deprecation
from public.frdm_deprecation
where deprecation <> 0
order by id;
```

Сравните фактическое распределение с эталоном (расчёт для заданной геометрии и углов).
Зафиксируйте, при каких углах блок 6 включается/выключается и как это отражается на `deprecation`.

## Примечания

- Точные углы, при которых `rope_alpha_fwd` пересекает 90°, зависят от геометрии (l1–l4, len,
  lf блоков). При необходимости скорректируйте последовательность углов в `angles_test.ods`
  на стенде, чтобы гарантированно пересечь положение перекидывания.
- Первый `eval` выполняется для парковочной геометрии (`parking`: Main-Boom 68.36°,
  Rotary-Boom 21.64°), далее — по входным углам из таблицы.
- Код: `algorithm/blocks.rs` (`skipped` по `deflector`), `algorithm/block.rs` (`deflector`),
  `algorithm/deprecation.rs` (износ только для нескипнутых блоков), `block_conf.rs`
  (чтение `deflector-angle`).
