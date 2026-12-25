# How to launch
To launch test, from the root of the project run the following command:
```bash
cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml
```

**Test target**: After test launch database tables `public.frdm_defects` and `public.frdm_defect_images` has correspoding entries, filesystem has the directory with images. Images rotation inbound.


# Stage 1
[Logs](./logs/frdm-test1-log.txt)


**Result**: **Unsuccessful**. No defect entries in the database, no images in the filesystem.


# Stage 2
**Preamble**: Renamed point names in `frdm-config.yaml` to its full paths. Also changed Winch1.Depth data in csv, to 0.01-2.00 and 3298.00-3300.00 with step 0.01 


[Logs](./logs/frdm-test2-log.txt)

**Result**: **Unsuccessful**. Rope deprecation appeared in database, but no defects (and it's images) were written. Rope-deprecation and rope defects identificators appeared in logs, but numeration logic not matching:
- RopeDefect - from hook to drum
- RopeDeprecation - from drum to hook

[Bad slices logs](./logs/bad-slices-log.txt): Also we have a strange slice indexation: with near position values `defect-detection` wrote in logs index 0 and index greater than 27500, but it can only have the maximum index of 3300. There can be one of the two problems:
 - `defect-detection` and `rope-deprecation` writing logs from one place
 - `defect-detection` has an indexation problem