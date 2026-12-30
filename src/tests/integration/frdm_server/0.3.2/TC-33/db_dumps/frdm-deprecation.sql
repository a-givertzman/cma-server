--- Request:
-- select count(*) as rows, coalesce(sum(deprecation), 0) as total_deprecation,
--        min(deprecation) as min_v, max(deprecation) as max_v
-- from public.frdm_deprecation;
INSERT INTO public.frdm_deprecation ("rows",total_deprecation,min_v,max_v) VALUES
	 (26357,0.00000000,0.00000000,0.00000000);
