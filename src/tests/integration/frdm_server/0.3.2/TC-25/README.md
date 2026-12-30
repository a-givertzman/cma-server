# TC-25 — Кадры без метки не обрабатываются

**Статус отчёта:** ⏳ не выполнялся.
**Кейс:** `test-report.md` → 7.4 RopeDefect — идентификация сегментов.

## Цель

Подтвердить, что детекция **не запускается**, если позиция каната не даёт метку сегмента
(`Rope::segment_index` возвращает `None`), а именно:
- канат остановлен **между границами сегментов** (`delta > segment-threshold = 10 мм`);
- позиция **до прихода** в допустимый диапазон;
- `pos_from_drum < 0` или `pos_from_drum > rope_len` (выход за диапазон).

В этих случаях кадры не обрабатываются, записей в БД и файлов нет.

## Формула (стенд: `rope_len=3300 м`, `camera-offset=1.32168 м`, `segment=120 мм`, `threshold=10 мм`)

```
pos_mm          = Depth * 1000
pos_from_hook   = pos_mm + camera_offset
pos_from_drum   = rope_len - pos_from_hook          -- мм
если pos_from_drum < 0 или > rope_len  ->  None     -- выход за диапазон
slices          = pos_from_drum / segment
ix              = round(slices)
delta           = |slices - ix| * segment            -- мм
если delta <= 10 мм  ->  Some(ix), иначе None
```

Границы сегментов: `pos_from_drum = 120·k`, т.е. `Depth = 3298.67832 - 0.12·k` (м).
Окно регистрации: `±10 мм` вдоль каната вокруг границы (≈ `±0.01 м` по `Depth`).

## Сценарий (`boundary_test.ods`)

Таблица скопирована из `defects/deffect_test.ods`; изменены только значения
колонок `time`/`name`/`value` группы `Events` (шапка rows 0–5 и формула сохранены).

| Фаза | `Winch1.Depth`, м | `segment_index` | Ожидание |
|---|---|---|---|
| 1. Контроль (регистрация) | 0.12, 0.24, 0.36, 0.48, 0.60 | `27488…27484` (delta ≈ 1.68 мм) | детекция выполняется |
| 2. Между сегментами (пропуск) | 0.18, 0.30, 0.42, 0.54 | `None` (delta ≈ 28…58 мм > 10) | детекции НЕТ |
| 3. Контроль (регистрация) | 0.72, 0.84, 0.96 | `27483…27481` (delta ≈ 1.68 мм) | детекция выполняется |
| 4. Выход за диапазон (пропуск) | 3299.0, 3299.5, 3300.0 | `None` (`pos_from_drum < 0`) | детекции НЕТ |

Перед строками данных — инициализация `Crane.JibAngle=40`, `Crane.BoomAngle=50`, `Winch1.Load=20`
(как в эталонной таблице).

## Состав каталога

| Файл | Назначение |
|---|---|
| `boundary_test.ods` | сценарий границ (копия `defects/deffect_test.ods`, изменены `Events`) |
| `frdm-config.yaml` | стандартный конфиг (копия `defects/frdm-config.yaml`): `segment=120 мм`, `segment-threshold=10 мм` |
| `cma-config.yaml` | cma-конфиг, `path` → `TC-25/boundary_test.ods` |

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-25/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-25/frdm-config.yaml
```

## Ожидаемый результат / проверка

**Логи** (`detection | Rope segment {ix}` появляется только для фаз 1 и 3):
- Присутствуют `Rope segment 27488…27484` и `27483…27481`.
- **Отсутствуют** строки детекции для фаз 2 (0.18/0.30/0.42/0.54) и фазы 4 (3299/3300).
- Для фаз 2/4 в логах `Rope::segment_index` уходит в ветку `None` (см. `rope.rs`).

**БД** — записи только для сегментов фаз 1 и 3:

```sql
select slice, defect, camera, first, last, score
from public.frdm_defect
order by slice;
```

Ожидаемые `slice` (через `slice = floor((segment_ix + 0.5) / 8.333)`):
`27488…27483 → 3298`, `27482, 27481 → 3297`. Значений, соответствующих фазам 2 и 4, быть не должно.

## Примечания

- Код: `Rope::segment_index` (`rope.rs`), обработка метки кадра — `Inputs` (`inputs.rs`:
  `cam_segment_ix`), отбрасывание кадров без метки — `rope_defect.rs::detection`
  (`frame.meta = Some(ix)` и `ix != prev_index`).
- Юнит-тест формулы: `rope.rs::tests::test_segment_index`.
