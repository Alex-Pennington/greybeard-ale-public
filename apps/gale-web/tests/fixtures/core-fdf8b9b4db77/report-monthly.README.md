# Monthly report capture

- Core commit `fdf8b9b4db776d39535fc2bb3208145c7476b2f7`
- Captured 2026-12-02 UTC
- Build `cmake -S "$scratch/src/appliance-core" -B "$scratch/build" -DCMAKE_BUILD_TYPE=Debug` followed by `cmake --build "$scratch/build" --target appliance-core -j 6`

The capture uses the pinned Debug binary built from
`git archive fdf8b9b4db77 src/appliance-core`. A Python socket client wrote
each request line and copied its reply byte for byte. The store was empty
at startup and the client added one placeholder COMSPOT.

```sh
"$scratch/build/appliance-core" --loopback-pair NCS-A,STA-B \
  --db-dir "$store/db" --gale-dir "$store/local" \
  --services-dir "$store/services" --controller-socket none --api-port 45476
```

The capture covers the default UTC month, an explicitly requested month,
and the core's refusal for an invalid month. The browser test replays
the corresponding replies at the line API boundary.
