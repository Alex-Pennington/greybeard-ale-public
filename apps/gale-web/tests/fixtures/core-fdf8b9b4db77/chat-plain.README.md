# Plain chat capture

- Core commit `fdf8b9b4db776d39535fc2bb3208145c7476b2f7`
- Captured 2026-12-02 UTC
- Build `cmake -S "$scratch/src/appliance-core" -B "$scratch/build" -DCMAKE_BUILD_TYPE=Debug` and `cmake --build "$scratch/build" --target appliance-core -j 6`

Each pair contains the raw request line followed by the raw reply.
The source came from `git archive fdf8b9b4db77 src/appliance-core`.
Both runs used separate throwaway stores and a copy of the core's
amateur test service table configured to use the placeholder station
address.

`chat-plain.jsonl` came from the core's in-process loopback pair
`NCS-A,STA-B` on ports 45480–45481. Most calls go to NCS-A. The
send addressed to NCS-A goes to the peer. The final list at NCS-A
contains the peer's reply. The fixture also contains refusals for an
empty chat line and a nonnumeric list limit.

The captures retain the original request and reply bytes for each
included pair. They omit the link-setting operations used to prepare
the scratch stations. The browser tests replay the recorded reads
for a peer with or without a plain link already configured.

`chat-plain-handoff.jsonl` came from the same core using
`--station NCS-A --link controller` and loopback API port 45482.
The controller and SIS socket paths pointed at absent paths in the
throwaway directory. The core reported the frame as written locally.
The browser test observes the next prepare request and leaves it
unanswered. Existing kiosk tests cover the rest of the y flow.
