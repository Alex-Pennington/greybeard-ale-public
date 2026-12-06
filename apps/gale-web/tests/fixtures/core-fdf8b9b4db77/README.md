# Core net capture

- Core commit `fdf8b9b4db776d39535fc2bb3208145c7476b2f7`
- Captured 2026-12-02 UTC
- Build `cmake -S "$scratch/src/appliance-core" -B "$scratch/build" -DCMAKE_BUILD_TYPE=Debug` followed by `cmake --build "$scratch/build" --target appliance-core -j 6`

The source came from `git archive fdf8b9b4db77 src/appliance-core`. The fixture alternates one raw JSON request line and one raw JSON reply line. Every line is present in wire order, including setup calls and refusals. The core ran with a fresh temporary store and an isolated copy of its amateur test service table, with the identity file unset so the core used the placeholder station name.

```sh
"$scratch/build/appliance-core" --loopback-pair NCS-A,STA-B \
  --db-dir "$store" --gale-dir "$scratch/local" \
  --services-dir "$scratch/services" --services-unlocked \
  --controller-socket none --api-port 45420
```

The first net uses the placeholder channel designator `CH01`. The call-up records its refusal for `CH01`, a success for the three-letter designator `ABC`, and a success when only the service is explicit. The succeeding `key_prepare` request captures the loopback core's controller-unavailable refusal. The schedule opens and closes a second net. The check-in is manual, and the later close captures its checkout timestamp.

The recapture includes a manual check-in from `STA-Z`, which is outside
the roster, and snapshots after each operator action. The core's
`tests/test_ops.cpp:163` at the pinned commit covers `via: "radio"`.

`handoff.jsonl` is a separate raw capture on the same build and date. It
uses a fresh store and the core's controller mode, with both local
controller paths pointing at absent scratch sockets. The core can write
the outgoing frame locally in that mode and report it as `written`. The
service table also sets `listen_only_without_call` to false for the
placeholder station. The recording contains the capability probe and
ends at the `get` reply that shows the written message. The kiosk's
hand-off test observes the next `key_prepare` request without replaying
a reply to it.

```sh
"$scratch/build/appliance-core" --station NCS-A --link controller \
  --db-dir "$store" --gale-dir "$scratch/local" \
  --services-dir "$scratch/services" --services-unlocked \
  --controller-socket "$scratch/absent.sock" \
  --controller-sis-dir "$scratch/no-sis" --captures "$scratch/captures" \
  --api-port 45422
```
