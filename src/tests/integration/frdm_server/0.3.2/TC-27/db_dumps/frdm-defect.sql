-- Request:
-- select slice, defect, camera, first, last, score
-- from public.frdm_defect
-- order by slice, defect;
INSERT INTO public.frdm_defect (slice,defect,camera,"first","last",score) VALUES
	 (3298,'compressing'::public."frdm_defect_kind",0,'2026-12-30 19:57:50.428419','2026-12-30 19:57:50.926945',4),
	 (3298,'hill'::public."frdm_defect_kind",0,'2026-12-30 19:57:50.761452','2026-12-30 19:57:50.98031',6);
