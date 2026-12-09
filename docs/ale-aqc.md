# AQC-ALE implementation notes

[Issue #155](https://github.com/Alex-Pennington/greybeard-ale/issues/155)
tracks AQC-ALE. The reference is MIL-STD-188-141B, 1 March 1999,
in the local references folder. [Public copy](https://www.udxf.nl/MIL-STD-188-141B.pdf)

Appendix A §A.4.5.1 requires an AQC implementation to continue listening
for and answering baseline ALE. Section A.5.8.1 carries over the baseline
signaling structure with changes to word encoding and optional PSK insertion.
Transmit may omit the optional PSK sequence. Receive must still process the
AQC address words when the sequence is present.

`src/ale_aqc.h` implements individual address packing and validation from
§§A.5.8.1.1–A.5.8.1.3, Table A-XXXVI and Figure A-52. Its test uses the
standard's base-40 examples and checks stuffing, PART2, the differentiation
flag and rejection of a baseline address. The word decoder is a building
block. The unit frame parser follows §§A.5.8.2.1–A.5.8.2.2 and
Figure A-53 for a call's inclusive DE(2) countdown, the response, and the
bare conclusion. The optional receive validator admits AQC address words after the existing
Golay checks and tags them separately from baseline words. A synthetic audio
test runs both paths through the same modulator and demodulator, including
the optional PSK insertion after PART2.

The shared link controller can establish an individual AQC link in the
simulator and can still answer an ordinary 2G call. The test exchanges
four-word calls, four-word responses, and two-word acknowledgements using
simulated audio in both directions. The controller selects the requested
resource or an available alternate from Table A-XXXIX and records the
agreement at both peers. It reports no measurement in the AQC quality
fields.
A complete AQC frame can finish without the baseline last-word wait. The
controller allows the optional 56 ms PSK tail and retains its configured
decode allowance. At the default bench settings the response and
acknowledgement can start at the first redundant-word boundary.

## Daemon interface

Repeat `--aqc-resource CODE` on `ale-link` to enable receive support and
declare the resources the daemon may offer. Its own address must then fit
the one-to-six-character AQC address form. A local control client can
request `LINK ADDR [SCAN MS] AQC CODE`. The `LINKED` event carries the
agreed `aqc_resource`. A regular `LINK` still uses baseline 2G. Frames
use the daemon's existing audio output or TX spool and completion protocol.

The MARS-ALE reference copy entered this repository in commit `1563576e`.
The checked ReadMe is a project file guide, and the license source describes
application activation. Neither establishes permission to redistribute the
source. The new code uses the published standard and copies no MARS-ALE
implementation.

## Service tables

AQC-ALE is an option of each service, in its table: list `aqc-ale` beside
`ale` in `radio.waveforms` (`tools/services.py`, `AQC_ALE_WAVEFORM`). A
service that lists `ale` alone works basic 2G only. `aqc-ale` without
`ale` turns nothing on: §A.4.5.1 makes AQC-ALE an addition to basic 2G
("may be implemented in addition to the basic ALE functionality"), and the
controller runs ale-link only for a service that lists `ale`. No code
names a service. Neither table loader restricts the waveform names, so the
option needs no new column. The core loads the same tables and takes
nothing from `aqc-ale`.

## Station controller

For a service that lists `aqc-ale`, the controller starts ale-link with
`--aqc-resource 15` (undeclared, Table A-XXXIX) and requests resource 15
on each call it places. The daemon also listens and responds to baseline
2G, as §A.4.5.1 requires. Each service still needs the usual link and
keying permissions. Use individual local and remote addresses within the
AQC six-character limit. A station using the separate RLSU driver
continues to use RLSU. The negotiated resource appears as
`aqc_resource` in the controller's active link and link outcome. The
controller reads the tables at its start, so a change to `aqc-ale`
takes effect when the controller restarts.

## Coverage of MIL-STD-188-141B

Built:

- §A.4.5.1: the AQC station listens for and answers the basic 2G call.
  T1's AQC stand links A (basic 2G) to B (AQC), with no AQC resource at
  either end.
- §A.4.5.2 a–f and §A.5.8.1.1–§A.5.8.1.3: three characters packed into
  16 bits by Table A-XXXVI, addresses of one to six characters stuffed
  with `@` and always sent as two words (TO, TIS, TWAS or INLINK, then
  PART2), and the differentiation flag. `tests/ale_aqc_test.cpp` checks
  every Table A-XXXVI ordinal, the worked `ABC` example, the `000` and
  `ZZZ` bounds, and the Figure A-52 bit layout.
- §A.4.5.3 b and §A.5.8.2.1–§A.5.8.2.2: the individual (unit) call, with
  the DE(2) countdown over the scanning cycle, the response and the
  bare conclusion. T1's AQC stand links two AQC stations with the
  resource agreed at both ends.
- §A.5.8.1.5.3 with Table A-XXXIX: the in-link resource offer and its
  fallback.
- §A.5.8.1.6: the optional PSK tone sequence is tolerated on receive and
  omitted on transmit.
- §A.5.8.2.7 and §A.5.8.3.2.2: the directed INLINK release, and the
  channel definition that moves a linked pair to the follow-on channel
  (`docs/ale-follow-on-channel.md`, #154).

Left out:

- §A.4.5.3 a: linking protection. ale-link has none in basic 2G either.
- §A.4.5.3 c–e and §A.5.8.1.4.2–§A.5.8.1.4.5, §A.5.8.2.3–§A.5.8.2.5:
  star net calls, AllCalls and AnyCalls. ale-link places individual
  calls only.
- §A.4.5.3 f and §A.5.8.1.5.4–§A.5.8.1.5.6: the LQA exchange in the
  handshake. The AQC fields carry DE(1), no data, and the controller
  reports no AQC link quality.
- §A.4.5.3 g and §A.5.8.3.1, §A.5.8.3.2.1: orderwire in a link (AMD,
  DTM, DBM, UUF, relay, time of day and network management), and the
  operator ACK/NAK section. The channel definition above is the one
  orderwire function built.
- §A.4.5.3 h, §A.5.8.1.5.7 and §A.5.8.2.6: AQC sounding.
- §A.5.8.1.3.3: the ISDN 15-to-6 character address map.
- §A.5.8.2.7.4: slotted responses in an in-link state.

§A.4.5.4 lists what AQC-ALE does not provide at all: group calls, AMD,
DTM and DBM during link setup, and early identification of the
transmitter in orderwire.

Decisions where the standard is silent:

- **The per-service option.** The standard has no notion of a service.
  AQC-ALE is a waveform name in the table, so that every service
  remains a template and the option needs no new column in either loader.
- **Requested resource.** The controller requests resource 15, the
  undeclared value of Table A-XXXIX, because the service tables declare no
  resource list.
- **Address set.** Station addresses use the ASCII-38 set of
  §A.5.8.1.3.2. `*` and `_` (Table A-XXXVI note) are refused, because an
  AQC station also works basic 2G and so always interoperates with it.

Interoperability with external AQC equipment is not verified.
