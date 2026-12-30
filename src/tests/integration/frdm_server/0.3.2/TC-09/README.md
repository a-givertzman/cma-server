# TC-09 — Camera1 + Camera2 одновременно

**Статус отчёта:** ⏳ не выполнялся (требуется физический стенд с двумя камерами).
**Кейс:** `test-report.md` → 7.2 RopeDefect — связь с камерами.

## Цель

Подтвердить, что обе камеры (`Camera1` и `Camera2`) работают **одновременно**:
кадры обеих камер обрабатываются, записи в `public.frdm_defect` / `public.frdm_defect_image`
разделяются по `camera` (0 и 1), изображения сохраняются.

## Состав каталога

| Файл | Назначение |
|---|---|
| `frdm-config.yaml` | `defects/frdm-config.yaml` + секция `camera Camera2` (две камеры: `Camera1`→`camera_id=0`, `Camera2`→`camera_id=1`) |
| `cma-config.yaml` | cma-конфиг, `path` указывает на `TC-09/camera_test.ods` |
| `camera_test.ods` | телеметрия: инициализация углов/нагрузки + проход `Winch1.Depth` 0.12…1.08 м |

Конфигурация идентична `TC-08/frdm-config.yaml` (две камеры). Отличие кейса — в фокусе
проверки: здесь валидируется **одновременная** работа обеих камер и разделение записей
по `camera`, а не только факт работы `Camera2`.

## Подготовка

1. В `frdm-config.yaml` секция `camera Camera2` — укажите реальный MAC/IP второй камеры.
2. Убедитесь, что обе камеры обнаружены (`Devices found: 2`) и маппятся на разные устройства.

## Запуск

```bash
cargo run --release -- \
  --config src/tests/integration/frdm_server/0.3.2/TC-09/cma-config.yaml \
  src/tests/integration/frdm_server/0.3.2/TC-09/frdm-config.yaml
```

## Ожидаемый результат

- В логах запускаются оба сервиса: `RopeDefect-0 [Camera1]` и `RopeDefect-1 [Camera2]`.
- Кадры обеих камер обрабатываются параллельно.
- Записи дефектов разделяются по `camera`: `0` (Camera1) и `1` (Camera2).
- Изображения сохраняются для обеих камер.

## Проверка (SQL)

```sql
-- разделение записей по камерам
select camera, count(*) as defects
from public.frdm_defect
group by camera
order by camera;

-- образы обеих камер
select camera, count(*) as images
from public.frdm_defect_image
group by camera
order by camera;

-- детализация
select slice, defect, camera, first, last, score
from public.frdm_defect
order by camera, last desc;
```

Ожидается presence строк и с `camera = 0`, и с `camera = 1`.

## Примечания

- **Риск коллизии имён файлов** (раздел 9 п. 3 отчёта): имя файла изображения
  `<DD-MM-YYYY>_<defect>_<timestamp_micros>_<i>.jpg` **не содержит `camera_id`**.
  При одновременной работе двух камер возможны коллизии имён, если кадры попадают
  в один и тот же `<slice>` и микросекунды совпадут. Зафиксируйте фактическое поведение
  и проверьте, что образы обеих камер не перезаписывают друг друга.
- Тест зависит от наличия двух физических камер на стенде.
