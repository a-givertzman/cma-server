# Проверка целостности БД

Тест выполняется запросами п. 11.1 из [test-report.md](/src/tests/integration/frdm_server/0.3.2/test-report.md)

---
Запрос:
```sql
select id, value, unit from public.frdm_settings order by id;
```
Ответ:
```
id                       |value|unit|
-------------------------+-----+----+
winch1-defect_slices     |3300 |    |
winch1-deprecation_slices|27500|    |
winch1-rope_length       |3300 |    |
```
---
Запрос:
```sql
select slice, defect, camera, first, last, score, acknowledged
from public.frdm_defect
order by first desc
limit 100;
```
Ответ:
```
slice|defect     |camera|first                  |last                   |score|acknowledged|
-----+-----------+------+-----------------------+-----------------------+-----+------------+
 3296|compressing|     0|2026-12-21 16:30:09.359|2026-12-21 16:30:09.359|    1|            |
 3297|compressing|     0|2026-12-21 16:22:53.669|2026-12-22 11:50:10.813|    4|            |
 3297|expansion  |     0|2026-12-21 16:22:50.525|2026-12-21 16:30:07.232|   11|            |
 3298|compressing|     0|2026-12-21 16:22:46.152|2026-12-21 16:30:02.154|    8|            |
 3298|expansion  |     0|2026-12-21 16:22:44.654|2026-12-21 16:29:59.230|    3|            |
 3298|hill       |     0|2026-12-21 16:22:44.643|2026-12-21 16:30:02.888|   22|            |
    0|expansion  |     0|2026-12-21 16:18:46.260|2026-12-21 16:18:46.260|    1|            |
    0|compressing|     0|2026-12-21 16:18:45.635|2026-12-21 16:30:13.978|    5|            |
    0|hill       |     0|2026-12-21 16:18:43.960|2026-12-22 11:50:15.920|   45|            |
 3296|expansion  |     0|2026-12-21 16:18:41.674|2026-12-21 16:18:41.682|    2|            |
 3296|hill       |     0|2026-12-21 16:18:41.665|2026-12-22 11:50:14.008|   12|            |
 3297|hill       |     0|2026-12-21 16:18:35.951|2026-12-21 16:30:08.606|   63|            |
```
---
Запрос:
```sql
select slice, defect, camera, count(*) as images
from public.frdm_defect_image
group by slice, defect, camera
having count(*) > 10;
```
Ответ:
```
slice|defect|camera|images|
-----+------+------+------+
```
---
Запрос:
```sql
select image_id, slice, defect, camera, path, created
from public.frdm_defect_image
order by created desc
limit 100;
```
Ответ:
```
image_id|slice|defect     |camera|path                                                                                        |created                |
--------+-----+-----------+------+--------------------------------------------------------------------------------------------+-----------------------+
     445|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/22-12-2026_hill_1797929415919994_0.jpg          |2026-12-22 11:50:15.920|
     444| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/22-12-2026_hill_1797929414007547_0.jpg       |2026-12-22 11:50:14.008|
     443| 3297|compressing|     0|assets/files/App/FrdmService/rope-defects/3297/22-12-2026_compressing_1797929410813174_0.jpg|2026-12-22 11:50:10.813|
     442|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859814652713_2.jpg          |2026-12-21 16:30:14.653|
     441|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859814643122_1.jpg          |2026-12-21 16:30:14.643|
     440|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859814636150_0.jpg          |2026-12-21 16:30:14.636|
     439|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859814006864_3.jpg          |2026-12-21 16:30:14.007|
     438|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859813997103_2.jpg          |2026-12-21 16:30:13.997|
     437|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859813987579_1.jpg          |2026-12-21 16:30:13.988|
     436|    0|compressing|     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_compressing_1797859813978150_0.jpg   |2026-12-21 16:30:13.978|
     435|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859813865623_0.jpg          |2026-12-21 16:30:13.866|
     434|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859811796382_0.jpg          |2026-12-21 16:30:11.796|
     433|    0|hill       |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_hill_1797859811072794_0.jpg          |2026-12-21 16:30:11.073|
     432| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859810089358_1.jpg       |2026-12-21 16:30:10.089|
     431| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859810083940_0.jpg       |2026-12-21 16:30:10.084|
     430| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859809376181_2.jpg       |2026-12-21 16:30:09.376|
     429| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859809367401_1.jpg       |2026-12-21 16:30:09.367|
     428| 3296|compressing|     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_compressing_1797859809358749_0.jpg|2026-12-21 16:30:09.359|
     427| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859808605899_0.jpg       |2026-12-21 16:30:08.606|
     426| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859807232177_0.jpg  |2026-12-21 16:30:07.232|
     425| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859805719546_0.jpg  |2026-12-21 16:30:05.719|
     424| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859805028031_1.jpg  |2026-12-21 16:30:05.028|
     423| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859805018975_0.jpg  |2026-12-21 16:30:05.019|
     422| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859804300988_1.jpg       |2026-12-21 16:30:04.301|
     421| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859804291174_0.jpg       |2026-12-21 16:30:04.291|
     420| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859803539705_3.jpg  |2026-12-21 16:30:03.539|
     419| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859803534409_2.jpg  |2026-12-21 16:30:03.534|
     418| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859803525247_1.jpg       |2026-12-21 16:30:03.525|
     417| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859803518981_0.jpg       |2026-12-21 16:30:03.519|
     416| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859802888422_0.jpg       |2026-12-21 16:30:02.888|
     415| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859802162849_1.jpg       |2026-12-21 16:30:02.163|
     414| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859802154167_0.jpg|2026-12-21 16:30:02.154|
     413| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859801372830_1.jpg       |2026-12-21 16:30:01.373|
     412| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859801363212_0.jpg       |2026-12-21 16:30:01.363|
     411| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859800787214_1.jpg       |2026-12-21 16:30:00.787|
     410| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859800778021_0.jpg|2026-12-21 16:30:00.778|
     409| 3298|expansion  |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_expansion_1797859799230617_0.jpg  |2026-12-21 16:29:59.230|
     402| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859701285866_1.jpg       |2026-12-21 16:28:21.286|
     401| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859701279791_0.jpg       |2026-12-21 16:28:21.280|
     400| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859699040674_3.jpg       |2026-12-21 16:28:19.040|
     399| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859699031835_2.jpg       |2026-12-21 16:28:19.032|
     398| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859699023187_1.jpg       |2026-12-21 16:28:19.023|
     397| 3297|compressing|     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_compressing_1797859699014964_0.jpg|2026-12-21 16:28:19.015|
     396| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859698340530_4.jpg       |2026-12-21 16:28:18.340|
     395| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859698332632_3.jpg  |2026-12-21 16:28:18.332|
     394| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859698324397_2.jpg  |2026-12-21 16:28:18.324|
     393| 3297|hill       |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_hill_1797859698315950_1.jpg       |2026-12-21 16:28:18.316|
     391| 3297|compressing|     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_compressing_1797859697599957_0.jpg|2026-12-21 16:28:17.600|
     386| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859695505675_0.jpg  |2026-12-21 16:28:15.506|
     385| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859693972917_1.jpg       |2026-12-21 16:28:13.973|
     384| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859693964191_0.jpg|2026-12-21 16:28:13.964|
     383| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859693634742_1.jpg|2026-12-21 16:28:13.634|
     382| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859693624814_0.jpg|2026-12-21 16:28:13.625|
     381| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859692569325_0.jpg       |2026-12-21 16:28:12.569|
     380| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859691810294_1.jpg       |2026-12-21 16:28:11.810|
     379| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859691803369_0.jpg       |2026-12-21 16:28:11.803|
     378| 3298|hill       |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_hill_1797859691203598_1.jpg       |2026-12-21 16:28:11.203|
     377| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859691195226_0.jpg|2026-12-21 16:28:11.195|
     372|    0|compressing|     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_compressing_1797859605870616_1.jpg   |2026-12-21 16:26:45.870|
     366| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859602663993_0.jpg       |2026-12-21 16:26:42.664|
     356| 3297|expansion  |     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_expansion_1797859597619534_0.jpg  |2026-12-21 16:26:37.619|
     342|    0|compressing|     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_compressing_1797859379434047_0.jpg   |2026-12-21 16:22:59.434|
     338|    0|compressing|     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_compressing_1797859378049081_2.jpg   |2026-12-21 16:22:58.049|
     335| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859375493720_1.jpg       |2026-12-21 16:22:55.494|
     334| 3296|hill       |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_hill_1797859375484337_0.jpg       |2026-12-21 16:22:55.484|
     325| 3297|compressing|     0|assets/files/App/FrdmService/rope-defects/3297/21-12-2026_compressing_1797859373669133_0.jpg|2026-12-21 16:22:53.669|
     308| 3298|expansion  |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_expansion_1797859368371546_1.jpg  |2026-12-21 16:22:48.371|
     305| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859367563011_0.jpg|2026-12-21 16:22:47.563|
     303| 3298|compressing|     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_compressing_1797859366152276_0.jpg|2026-12-21 16:22:46.152|
     302| 3298|expansion  |     0|assets/files/App/FrdmService/rope-defects/3298/21-12-2026_expansion_1797859364653966_1.jpg  |2026-12-21 16:22:44.654|
     298|    0|expansion  |     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_expansion_1797859126259633_2.jpg     |2026-12-21 16:18:46.260|
     295|    0|compressing|     0|assets/files/App/FrdmService/rope-defects/0/21-12-2026_compressing_1797859125635574_2.jpg   |2026-12-21 16:18:45.635|
     285| 3296|expansion  |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_expansion_1797859121681900_2.jpg  |2026-12-21 16:18:41.682|
     284| 3296|expansion  |     0|assets/files/App/FrdmService/rope-defects/3296/21-12-2026_expansion_1797859121673786_1.jpg  |2026-12-21 16:18:41.674|
```
---
Запрос:
```sql
select min(id), max(id), count(*) from public.frdm_deprecation;
```
Ответ:
```
min|max  |count|
---+-----+-----+
  0|27499|27500|
```
---
Запрос:
```sql
select id, deprecation from public.frdm_deprecation order by deprecation desc limit 50;
```
Ответ:
```
id   |deprecation |
-----+------------+
27462|878.04878049|
27461|864.11149826|
27460|836.23693380|
27459|822.29965157|
27458|808.36236934|
27457|780.48780488|
27448|668.98954704|
27447|668.98954704|
27467|668.98954704|
27390|668.98954704|
27466|668.98954704|
27391|668.98954704|
27464|641.11498258|
27465|641.11498258|
27463|613.24041812|
27389|529.61672474|
27388|529.61672474|
27442|473.86759582|
27406|473.86759582|
27472|473.86759582|
27471|473.86759582|
27387|473.86759582|
27441|473.86759582|
27405|473.86759582|
27386|459.93031359|
27404|445.99303136|
27403|445.99303136|
27439|445.99303136|
27470|445.99303136|
27440|445.99303136|
27469|432.05574913|
27385|418.11846690|
27468|418.11846690|
27402|418.11846690|
27438|418.11846690|
27437|404.18118467|
27401|404.18118467|
27384|404.18118467|
27436|390.24390244|
27400|390.24390244|
27381|390.24390244|
27453|390.24390244|
27398|390.24390244|
27455|390.24390244|
27377|390.24390244|
27429|390.24390244|
27450|390.24390244|
27397|390.24390244|
27434|390.24390244|
27454|390.24390244|
```
---
Запрос:
```sql
select id, deprecation from public.frdm_deprecation where id < 20 order by id;
```
Ответ:
```
id|deprecation |
--+------------+
 0|195.12195122|
 1|  0.00000000|
 2|  0.00000000|
 3|  0.00000000|
 4|  0.00000000|
 5|  0.00000000|
 6|  0.00000000|
 7|  0.00000000|
 8|  0.00000000|
 9|  0.00000000|
10|  0.00000000|
11|  0.00000000|
12|  0.00000000|
13|  0.00000000|
14|  0.00000000|
15|  0.00000000|
16|195.12195122|
17|195.12195122|
18|195.12195122|
19|195.12195122|
```
---
Запрос:
```sql
select id, deprecation from public.frdm_deprecation where id > 27480 order by id;
```
Ответ:
```
id   |deprecation |
-----+------------+
27481|195.12195122|
27482|195.12195122|
27483|195.12195122|
27484|222.99651568|
27485|236.93379791|
27486|250.87108014|
27487|278.74564460|
27488|278.74564460|
27489|  0.00000000|
27490|  0.00000000|
27491|  0.00000000|
27492|  0.00000000|
27493|  0.00000000|
27494|  0.00000000|
27495|  0.00000000|
27496|  0.00000000|
27497|  0.00000000|
27498|  0.00000000|
27499|  0.00000000|
```
---
Запрос:
```sql
select conname, pg_get_constraintdef(oid)
from pg_constraint
where conrelid in ('public.frdm_defect'::regclass, 'public.frdm_defect_image'::regclass);
```
Ответ:
```
conname               |pg_get_constraintdef                                                                                |
----------------------+----------------------------------------------------------------------------------------------------+
frdm_defect_pkey      |PRIMARY KEY (slice, defect, camera)                                                                 |
frdm_defect_image_pkey|PRIMARY KEY (image_id)                                                                              |
fk_frdm_defect        |FOREIGN KEY (slice, defect, camera) REFERENCES frdm_defect(slice, defect, camera) ON DELETE RESTRICT|
```
---
Запрос:
```sql
select indexname, indexdef from pg_indexes
where tablename in ('frdm_defect', 'frdm_defect_image');
```
Ответ:
```
indexname                   |indexdef                                                                                                          |
----------------------------+------------------------------------------------------------------------------------------------------------------+
frdm_defect_pkey            |CREATE UNIQUE INDEX frdm_defect_pkey ON public.frdm_defect USING btree (slice, defect, camera)                    |
frdm_defect_image_pkey      |CREATE UNIQUE INDEX frdm_defect_image_pkey ON public.frdm_defect_image USING btree (image_id)                     |
frdm_defect_image_defect_idx|CREATE INDEX frdm_defect_image_defect_idx ON public.frdm_defect_image USING btree (slice, defect, camera, created)|
```
---
Запрос:
```sql
select proname, pg_get_functiondef(oid)
from pg_proc where proname = 'clean_frdm_defect_image';
```
Ответ:
```
proname                |pg_get_functiondef                                                                                                                                                                                                                                             |
-----------------------+---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------+
clean_frdm_defect_image|CREATE OR REPLACE FUNCTION public.clean_frdm_defect_image(slice_ bigint, defect_ frdm_defect_kind, camera_ integer, keep_ integer DEFAULT 10)¶ RETURNS TABLE(path text)¶ LANGUAGE plpgsql¶AS $function$¶begin¶    return query¶    with to_delete as (¶        |
```
