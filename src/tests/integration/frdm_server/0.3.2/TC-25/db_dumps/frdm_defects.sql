-- Request:
-- select slice, defect, camera, first, last, score
-- from public.frdm_defect
-- order by slice;
INSERT INTO public.frdm_defect (slice,defect,camera,"first","last",score) VALUES
	 (3297,'hill'::public."frdm_defect_kind",0,'2026-12-30 19:50:35.333183','2026-12-30 19:50:35.454353',4);
