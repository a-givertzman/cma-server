--- Request:
-- select count(*) as rows, coalesce(sum(deprecation), 0) as total
-- from public.frdm_deprecation;
INSERT INTO public.frdm_deprecation ("rows",total) VALUES
	 (0,0);
