# TC-08 — Связь с Camera2 (одиночная)

**Статус отчёта:** ⏳ не выполнялся (требуется физический стенд с Camera2).
**Кейс:** `test-report.md` → 7.2 RopeDefect — связь с камерами.

## Цель

Подтвердить, что вторая камера (`Camera2`) обнаружена и работает, а её кадры
регистрируются с `camera_id = 1` в `public.frdm_defect` / `public.frdm_defect_image`.

## Важное замечание про `camera_id`

`camera_id` — это **порядковый индекс секции `camera`** в `frdm-config.yaml`
(см. `rope_defect_conf.rs`: сборка `Vec<(CameraId, CameraConf)>` через `.enumerate()`),
а не номер из имени секции. Поэтому:

- `Camera1` — первая секция → `camera_id = 0`;
- `Camera2` — вторая секция → `camera_id = 1`.

Чтобы `Camera2` получила `camera_id = 1`, она должна остаться **второй** секцией
`camera` (т.е. `Camera1` в конфиге присутствует). Если оставить только `Camera2`,
она получит `camera_id = 0`. В каталоге `defects/` (эталон) была только `Camera1` —
в этот конфиг добавлена секция `camera Camera2`.

## Состав каталога

| Файл | Назначение |
|---|---|
| `frdm-config.yaml` | `defects/frdm-config.yaml` + добавленная секция `camera Camera2` (вторая, `index: 1`) |
| `cma-config.yaml` | cma-конфиг, `path` указывает на `TC-08/camera_test.ods` |
| `camera_test.ods` | телеметрия: инициализация углов/нагрузки + проход `Winch1.Depth` 0.12…1.08 м (сегменты 27488…27479, реєстрируются) |

## Подготовка

1. В `frdm-config.yaml` в секции `camera Camera2` укажите **реальный MAC/IP** второй
   камеры (сейчас `mac`/`address` закомментированы, выбран по `index: 1`).
   Убедитесь, что `Camera1` и `Camera2` маппятся на **разные** физические устройства
   (приоритет выбора: `mac` → `address` → `index`).
2. При необходимости задайте `resolution`/`pixel-format`/`exposure` под вторую камеру.

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-08/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-08/frdm-config.yaml
```

## Ожидаемый результат

- В логах: `Devices found: 2`, запуск `RopeDefect-0 [Camera1]` и `RopeDefect-1 [Camera2]`.
- Кадры `Camera2` обрабатываются; при обнаружении дефекта создаётся запись с `camera = 1`.
- Изображения сохраняются в `assets/files/App/FrdmService/rope-defects/<slice>/...`.

## Проверка (SQL)

```sql
-- записи, зарегистрированные второй камерой
select slice, defect, camera, first, last, score
from public.frdm_defect
where camera = 1
order by last desc;

-- образы второй камеры
select image_id, slice, defect, camera, path, created
from public.frdm_defect_image
where camera = 1
order by created desc;
```

## Примечания

- Тест зависит от наличия двух физических камер на стенде; на виртуальном стенде
  без второй камеры `Camera2` не будет инициализирована.
- См. также TC-09 (одновременная работа двух камер) и раздел 9 п. 3 отчёта
  (риск коллизии имён файлов — имя файла не содержит `camera_id`).
