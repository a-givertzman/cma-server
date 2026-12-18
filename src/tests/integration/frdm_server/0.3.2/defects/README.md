# How to launch
To launch test, from the root of the project run the following command:
```bash
cargo run --release -- --config src/tests/integration/frdm_server/0.3.2/defects/cma-config.yaml src/tests/integration/frdm_server/0.3.2/defects/frdm-config.yaml
```

**Test target**: After test launch database tables `public.frdm_defects` and `public.frdm_defect_images` has correspoding entries, filesystem has the directory with images. Images rotation inbound.


# Launch 1
[Logs](./logs/frdm-test1-log.txt)


**Result**: Unsuccessful. No defect entries in the database, no images in the filesystem.