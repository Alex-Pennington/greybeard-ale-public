# Duty and station log capture

- Core commit `fdf8b9b4db776d39535fc2bb3208145c7476b2f7`
- Captured 2026-12-02 UTC
- Build `cmake -S "$scratch/src/appliance-core" -B "$scratch/build" -DCMAKE_BUILD_TYPE=Debug` followed by `cmake --build "$scratch/build" --target appliance-core -j 6`

The capture reuses the pinned Debug binary built from
`git archive fdf8b9b4db77 src/appliance-core`. A Python socket client wrote
each request line and copied the responding line byte for byte. The
core ran on loopback with a fresh temporary store and an empty service
directory.

```sh
"$scratch/build/appliance-core" --loopback-pair NCS-A,STA-B \
  --db-dir "$store/db" --gale-dir "$store/local" \
  --services-dir "$store/services" --controller-socket none --api-port 45472
```

The recording includes the kiosk's initial reads, an empty log,
the start of a shift, all three operator entry kinds, the end of the
shift and its turnover. It also captures three refusals. Every operator
sign, station label and entry is a placeholder.
