# Why the station looks like a terminal

People who see the station's screen for the first time often read it as a black box: a 1980s
green-screen terminal, and nothing visible behind it. This page says what is behind it, why it
is built in layers, and why the screen looks the way it does.

## The screen is the top layer, not the station

The work of this project is in the signalling and the controllers: ALE, the data modems,
STANAG 5066, and the controllers that decide which radio, which channel and when to key. The
operator's screen is the last and thinnest layer on top of them.

The station is built in the layers of MIL-STD-187-721D, with the networking topology of
MIL-STD-188-141B Appendix D (ROADMAP.md section 2, "The layers"):

| Layer | What it does | Our programs |
|---|---|---|
| Application | message formats (ACP 127, ACP 126, plain), compose, the in-box, nets, the operator's screens | the message core, gale-web |
| Transport | delivery of a whole message: receipts, resends, duplicates | the message core |
| Network | the networking controller: address list, routing table, store and forward. Each service (amateur, MARS and later others) is its own network | the message core |
| Data link | the link controllers: 2G and 3G ALE, LQA, STANAG 5066, the channel table, each radio's claim and schedule | the station controller, the scanner, ale-link, the 5066 node |
| Physical | the radios, tuner, PTT, and the modems (110A, 110D, 110B Appendix C) | the station controller, gale-key, the modems |
| Network management | the service tables: one data file per service, holding everything that differs between services | read by every layer |

**A program talks only to the layer next to it.** The screen talks only to the message core,
through the core's own API on the station (`ws://127.0.0.1:4101/ws`,
`apps/gale-web/src/core/client.ts:10`). The core never reaches the radio's CAT or PTT. It hands a
message to the station controller over STANAG 5066 SIS, unopened, and the controller builds the
burst and keys it.

## Each layer works on its own and passes its own tests

Because the layers are split at the standards' own interfaces, each one can be proven
self-consistent by itself before anything is stacked on it:

- The modems are tested against recordings and against other implementations, with no radio
  and no screen (for example, the 110D two-way interop set, `docs/110d-appd-tx.md`).
- ALE, the 5066 node and the controllers are tested with audio in and audio out, and no radio.
- The service tables are checked by one loader that every program reads them through, and a bad
  table is refused (`docs/services.md`).
- The whole chain is tested by the tiers below.

A change in one layer is proven by that layer's tests, and the layers above it do not have to
change to take it.

## The terminal walk: one script proves a change

The screen is a terminal because that makes it scriptable. Every screen is text, driven from
the keyboard. A test script presses the same keys an operator would and reads the screen's text
back, the same way every time. It never reads a screenshot. So a change to the code is proven by
running one script again, not by someone clicking through screens and judging what they see.

The tests run in tiers, and each must pass before the next (ROADMAP.md section 4.1, rule 9):

- **T0, offline:** the static checks and the screen walk on a stub, on the development box. They gate every
  merge.
- **T1, the round trip on a stand:** two stations on one real message core, with only the core's
  boundary and the air stubbed. The screens are the deployed screens, not a copy.
- **T2, deploy and preflight:** each station is set up from blank, and every running file is
  checked against the deploy's manifest.
- **T3, on the stations:** the full test on the real stations, keyed into dummy loads.

The whole run is one command (`scripts/test-menu.sh 6`). It asks nothing and ends in one exit
code and a summary. At this stage the stations key into dummy loads or go over the air, and
either way it is the same walk on the same screens (ROADMAP.md, "Where things stand").

## Why it looks like the 1980s

Text on a terminal is the easiest way to make every screen scriptable, testable and identical
on every station. That is the only reason for the look. While the work is on the signalling and
the controllers, the screen is kept as simple as it can be, so it is never what a test depends on.

## Another interface can sit on the same cores

Nothing about the station requires this screen. The message core, the controllers and the modems
do all the work, and the screen is only one client of the core's API. Someone could write a
graphical interface that looks like any other ALE program, on the same API. It would carry all
the same messaging, ALE and modem function, at every layer, because none of that is in the
screen.
