# Plan: stations with more than one SDR, scanner and radio (mars-suite #41)

This is a plan for Alex's review. It builds nothing. Citations are to this repository at `a57d42a`
unless marked. Standards are the copies in the project's standards library on saga.

**How to read it.**
- A line in quotes with a date is Alex's ruling, in his words, with spelling corrected.
- A line marked **RECOMMENDATION** is the author's. It is for his review. It is not a decision.
- A line marked *Inference* is the author's reading of the files.
- **NOT DETERMINABLE** means the files cannot answer.

## 1. What Alex asked

Alex, 2026-12-17 (Alex-Pennington/mars-suite#41): "some stations will have multiple sdr, scr, and
radios for now we only support one sdr and one trx, in the future we will support multiples by
implementing those STANAG standards".

*Inference:* the issue reads "scr" as "scanner". That reading is the issue author's, not his.

Alex, 2026-12-17, while this plan was being written: "note we have a 'radio head' draws857".
Section 2 covers it.

Alex, 2026-12-17, the same session: "our appliance made a choice along the way to have multiple
receivers that could run in parallel, a scanner and a radio, and one transmitter. There is a style
where a station can have more than one tx/rx pair, like in the application or networking layers.
Find the standards I'm describing. Could be ALE, 5066, SIS, I can't remember, and include why it's
in that layer in your report". Section 3 is that report. Asked which passage it was, he answered:
"probably 1 but as I'm reading all of these none really would apply to our situation I think."
His "1" is section 3.1 below.

The issue was filed in the context of the member radio-side install,
Alex-Pennington/greybeard-ale-public#93.

## 2. What the station supports today

**The design already counts radios as rows.** Rulings and rules that stand:

- Roadmap decision D9, "More than one radio": "One station controller over a table of radios. The
  scanner becomes the RSP2's driver under it." (`ROADMAP.md:556`)
- Roadmap decision D6: the layer terms are "the topology of MIL-STD-188-141B Appendix D: a
  networking controller over link controllers" (`ROADMAP.md:553`).
- Roadmap rule "Never one radio": "No request, table or screen assumes a single radio. A radio is
  a row in the radio table." (`ROADMAP.md:413`)
- Roadmap decision D17: Har uses the 857Draws unit as its radio, a radio head at the Physical
  layer. The controller orders and the Pi writes CAT, through radio-table driver `draws-unit`
  (`ROADMAP.md:563`, `:854`; `docs/station-controller.md`, "A radio head: the 857Draws unit").

**Each station has exactly one transmitter and one SDR today.**

| Station | Radio table | Transmitter row | Receiver row |
|---|---|---|---|
| Gangleri | `plans/radios.json` | `ft897d`, driver `gale-rx`, `simplex` | `rsp2`, driver `ale-scan`, `listen` |
| Har | `plans/radios-har.json` | `draws857`, driver `draws-unit` (the radio head), `simplex` | `rsp2`, driver `ale-scan`, `listen` |

So "one SDR and one TRX" matches both stations as they are. The radio head counts as the one
transceiver. It sits behind the same table row as a directly attached radio.

**The places that hold the count at one.** The table format is plural, but these parts are
singular. Each one is a step for later, not a defect today.

1. **One keyed radio.** "Any number of rows may have driver `gale-rx`, and at most one of them
   transmits, because gale-key keys one radio" (`docs/station-controller.md:109`).
2. **One recorded radio.** The recorder records "the radio the receive schedule drives (... the one
   that transmits, else the first by name)" (`docs/station-controller.md:130-131`).
3. **One word file per service in the core.** "a second file for a second radio would be read only
   if its name sorted last ... So the core supports one shared day file per service, not a file per
   radio" (`docs/station-controller.md:247-250`; the code is in phoenix_nest_mars).
4. **One schedule radio.** gale-rx's channel rule starts from "The radio has one receiver"
   (`docs/rx-scheduler.md:40`).
5. **One SCU-17 port.** The schedule radio is the SCU-17's interface 00, by pinned serial. Another
   CAT radio's port is `cat-port.<radio>` (`docs/station-controller.md`, "Ports").
6. **One channel claim.** "Channel access: the claim on the one radio" (`docs/services.md:72`).
7. **The member install.** #93's plan writes one radio and one receiver (branch
   `plan/93-member-radio-install`, `docs/proposals/93-member-radio-install.md`).

A second *receiver* is already proven as a row: "the harness adds a second receiver as a row in the
radio table with a simulated driver, with no change to the core or the kiosk" (`ROADMAP.md:637`;
`tests/test_radio_drivers.py`, `SecondReceiver`). A second *transmitter* and a second *SDR* are not.

## 3. What the standards say about more than one transmit and receive pair

Three passages describe a station with more than one transmit and receive pair. Each sits in a
different layer. Alex named the first as the one he was describing. He also judged that none of
them really applies to this station (section 1).

### 3.1 A networking controller over several radios (network layer)

**MIL-STD-188-141B Appendix D, HF networking controller (HFNC)** [2, pp. 449-487].

- D.4.2: "In the simplest case, the network layer functions reside within a radio and have access
  only to the links achievable by that radio. ... A still more sophisticated networking controller
  could manage several radios in a major communications hub, routing traffic through the radio
  that has the best path to the destination."
- Table D-I lists "Controls multiple radios and modems (optional)" as a Level 2 (Basic HFNC)
  capability.
- D.4.2.7, Link selection: the controller "shall use data from the path quality matrix to select
  among available data link controllers for data transfer to the distant station."
- D.4.2.8 sets the interface to the link controllers: request and end links, and report link
  quality. D.5.4 gives an optional station data bus from the HFNC "to one or more external link
  controllers".

**Why it is in the network layer.** Choosing which radio carries a message is a routing decision.
Each radio, with its ALE controller and modem, is one data link controller, and it sees only its
own links. Only the layer above all of them sees every path and can pick the best one (D.4.2,
D.4.2.7). Roadmap D6 already uses this topology: a networking controller over link controllers
(`ROADMAP.md:553`).

**Its standing.** MIL-STD-188-141D keeps Appendix D "for information only" (D.1.2). It says "The
specifications previously contained in this appendix have been removed due to obsolescence and
absence of use in fielded systems" (D.4). For routing it recommends OLSR (RFC 3626) [1, pp.
256-259].

### 3.2 A STANAG 5066 node with several links (subnetwork and data link layers)

- Annex C, C.5.4, Table C-9: a node advertises "full duplex supported" and "split frequency
  supported". Note 4: "A full duplex node must have split frequency operation available." [3]
- Annex C, C.6.1: "If multiple links, as defined by the Channel Access or Subnetwork Interface
  sublayers, must be maintained simultaneously, then a set of DTS State Variables must be
  maintained for each of the links." [3]
- Annex B, B.2, rule 3: a node may hold "at most two Exclusive Physical Links", and Nonexclusive
  Physical Links "with more than one other node at a time, one ... per remote node". [3]
- Annex H, H.6 names "multiple modems (in a half or full duplex system)". [3]

**Why it is in these layers.** STANAG 5066 does not define the radios. Its main document leaves
the "Radio Equipment Sublayer" (transmitters, receivers, transceivers, antennas) undefined [4,
main]. So a node states what it can do (full duplex, split frequency) and keeps state per link.
The SIS above it sees the node and its links, never a radio.

### 3.3 ALE full-duplex linking (ALE link layer)

- MIL-STD-188-141B and 141D, A.5.6.3.3, "Full-duplex independent link establishment (optional)":
  the transmit and receive frequencies for one link are negotiated independently in the call and
  response [1], [2].
- MIL-STD-188-141B Appendix C (3G ALE): to "set up a full duplex circuit using a second
  frequency, the ALM protocol shall be employed on the traffic channel" [2].

**Why it is in the ALE layer.** Link establishment is where frequencies are chosen, so the
separate send and receive frequencies are agreed in the handshake.

### 3.4 Not in the library

STANAG 4538 and later editions of STANAG 5066 are not in the standards library. Whether they
describe more than one pair per station is **NOT DETERMINABLE** from the files here.

## 4. Proposed path

**RECOMMENDATION.** Each phase starts only on Alex's word.

**Now (Alex's "for now"): one SDR, one transceiver.**
- Keep the radio table plural, as the "Never one radio" rule requires. Supporting one of each is a
  limit on what is offered. Neither the table format nor any request assumes one radio.
- #93's member install writes one transmitter row and one SDR row. A transceiver may be a
  directly attached radio or a radio head (the 857Draws unit's driver `draws-unit`).
- The member documentation states the supported set: one SDR and one transceiver.
- No code changes come from this issue in this phase.

**Later, phase A: more than one receiver.** This is the direction the appliance already took:
receivers that run in parallel.
- More than one SDR, each an `ale-scan` row with its own `recordings_dir`
  (`docs/station-controller.md:114`). One scanner process per SDR, each row with its own scan set
  (`radioScanSet`).
- The core reads a word file per radio, not one per service (limit 3 above). That change is in
  phoenix_nest_mars, and its own repo owns it.
- Done when: the harness adds a second SDR as a row and both feed their words to the core, with
  no kiosk change. This follows the existing second-receiver test.

**Later, phase B: more than one transmitter.** Not planned further here. Alex judged that none of
the passages in section 3 really applies to this station, so no standard is chosen for it. The
limits in section 2 (items 1, 2, 4, 5, 6) are what such a phase would have to lift.

## 5. Open for Alex

1. Which standard, if any, the "more than one transmitter" phase follows. Section 3 lists what the
   library holds. He judged none of it a real fit (section 1). Nothing in this plan depends on the
   answer until that phase starts.

## Sources

[1] Department of Defense, *Interoperability and Performance Standards for Medium and High Frequency
Radio Systems*, MIL-STD-188-141D. Appendix A, A.5.6.3.3; Appendix D, "HF radio networking".

[2] Department of Defense, *Interoperability and Performance Standards for Medium and High Frequency
Radio Systems*, MIL-STD-188-141B. Appendix A, A.5.6.3.3; Appendix C, C.5.2.4.4.2; Appendix D, D.4.2,
Table D-I, D.4.2.7, D.4.2.8, D.5.4.

[3] NATO, *Profile for High Frequency (HF) Radio Data Communication*, STANAG 5066 Ed. 1.2: main
document (sublayer model); Annex B, B.2; Annex C, C.5.4 (Table C-9) and C.6.1; Annex H, H.6.
