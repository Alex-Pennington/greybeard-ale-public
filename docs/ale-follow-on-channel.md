# ALE follow-on channels

[Issue #154](https://github.com/Alex-Pennington/greybeard-ale/issues/154) asks
the controller to transfer an established call to a voice or data channel
in the same net and to resume scanning when the link ends.

## Protocol

The controller currently associates a link claim with the channel used for
the call. The linked view in `tools/ale_ctl.py` reads that claim's channel.
`tools/gale_rx.py` offers a queued send to the link only when their service,
radio and channel match. Changing a dial on only one end would leave the
other end listening on the calling channel.

MIL-STD-188-141B (1 March 1999), Appendix A §A.5.8.3.2.2 and Figure A-61
define the AQC-ALE Channel Definition and meet-me function. Channel index
zero applies to the remainder of the link. A nonzero index updates the
channel table. The receive and transmit dials are encoded in 100 Hz units.
For this feature use the temporary form and require the received pair and
modes to agree with a channel already in the local table. Congestion on
the assigned traffic channel returns the stations to their normal scan
and requires reestablishing the call. The local reference is
`references/MIL STD 188-141B.pdf`, printed pages 212–213.
[Public copy of MIL-STD-188-141B](https://www.udxf.nl/MIL-STD-188-141B.pdf)

Implement the Appendix A control exchange with #155. The existing plain
2G link does not implement that command. The current fixed-channel RLSU
path in `tools/ale_rlsu.py` is a separate procedure. Appendix C
§C.5.2.4.5.4 carries a traffic channel in asynchronous unicast setup, and
§C.4.8 identifies Relink and Restart for changes after establishment.
That path should stay on its current fixed-channel profile until its
traffic channel selection or maintenance procedure is implemented.

## ALE daemon exchange

On an established AQC link, its caller can issue
`CHANNEL PEER RX_UNITS TX_UNITS RX_MODE TX_MODE`. The called daemon
reports `CHANNEL_OFFER PEER RX_UNITS TX_UNITS RX_MODE TX_MODE` to its
local controller. Units are 100 Hz and modes are USB or LSB. The local
controller can send `CHANNEL-REPLY PEER ACK` or `CHANNEL-REPLY PEER NAK`
for that pending offer. The daemon emits `CHANNEL_RESULT PEER RESULT`
when the exchange ends. An unsolicited reply is ignored. The reply uses
a bare INLINK event as described in Appendix A §A.5.8.2.7.4 and Table
A-XLIV. The acceptance result records the exchange on the calling
channel. Each controller then tunes through its claim and verifies its
local readback. The caller repeats the same Channel Definition on the
traffic channel. The receiver acknowledges it there only when it
matches the pending move. Traffic is admitted after this confirmation.

## Channel table

A row can declare `ale_net` and `ale_role` together. The net is a label
of up to 32 letters, digits, underscores or hyphens and starts with a
letter. The role is `calling`, `voice` or `data`. The caller chooses
from eligible traffic rows in the calling row's service and net, in
table order. The receiving station needs exactly one eligible match
to the proposed dials and sidebands. A row in the current channel table
declares one dial and sideband, so it cannot match a split offer.
Omitting both fields leaves the row available under existing rules.

## Controller contract

- Select from the calling service's own channel table, within the same
  net and matching the caller's voice or data intent. A table must
  explicitly mark the calling and traffic roles. A legacy table with no
  mapping keeps its existing linked behavior. Once a call requests the
  follow-on feature, it holds traffic until the move succeeds.
- Validate the candidate before sending Channel Definition and again
  before accepting it. Resolve the dials and modes against local
  configuration, validate each emission type for its intended use, and
  apply the current service passband checks to the actual dial. For
  automatic digital transmission use the service's automatic-control
  segment, including the calling-channel control transmission when
  applicable. A voice designation does not authorize unattended keying
  under the digital rule. [47 CFR §97.221(b)](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-D/part-97/subpart-C/section-97.221)
- Retain the radio claim during the exchange. Use the AQC transaction
  completion rules before committing the move, then verify CAT readback.
  Withhold traffic until the procedure establishes that both endpoints
  have moved. Preserve the claim's service and peer and update its
  active channel. The final send path rechecks the traffic channel
  through the existing keying gates.
- Lost control, an unavailable or busy target, CAT failure, or an expired
  transaction fails the move. Fail pending traffic clearly and release
  the claim so scanning can resume. Apply the existing TWAS and inactivity
  termination behavior from Appendix A §§A.5.5.3.5–A.5.5.3.5.2 to the
  active channel. An operator release follows the same claim cleanup.

The local controller claim request can set `follow_on` to `data` or
`voice` with an AQC peer. The calling channel must already have an eligible
traffic row of that role. While the exchange is in progress the controller
reports the move status and keeps the claim unavailable to traffic. Automatic
voice requests are refused.

A called station's automatic follow-on reply uses the separate
`ale_follow_on` standing grant. The service table must list that mode
and the grant must be active. The initial ALE answer continues to use
`ale`. The follow-on reply still passes the calling channel's regular
automatic-control checks.

In BOOK, the ALE call picker lists an extra data or voice choice next
to eligible calling channels. The confirmation displays the selected
role before the operator's y. SETTINGS offers the follow-on reply
grant when a worked service lists `ale_follow_on`.

## Live follow-on step (#184, #186)

MIL-STD-188-141B Appendix A §A.5.8.1.3.1 limits AQC-ALE addresses to
one through six characters. Section A.5.8.1.3.2 specifies ASCII-38.
The step checks the sending address each core actually uses, including
the station call when the service has no identity file. It never switches
to a receive alias, shortens an address or changes an identity.

The step considers services both cores report as worked and enabled for
transmit. It tries `GALE_RT_SERVICE` first, then the remaining services
in name order. It announces the first service whose two addresses fit.
If none fits, it reports the reason without printing addresses and exits
2 before installing tables or keying. Both `steps` and choice 6 retain
the refusal and continue independent steps if the station check passes.

## Bench acceptance

Drive real controller and ALE modules in both directions, with fakes at
the core line API and the air. Prove a successful move with distinct
calling and traffic channels, actual controller tune readback, and
payload admission on the traffic channel. Cover both traffic roles and
check that neither end sends a payload on the old channel. Drop the
control response and separately exercise a busy target, an ineligible
automatic data target, a mismatched peer table, and a failed tune.
Verify refusal, claim cleanup and resumed scan. Cover normal TWAS and
inactivity release after a successful move. Integration into the walk
belongs to the coordinator under ROADMAP §4.1.

For a simulated-air case, give each station the same synthetic calling
and traffic rows, enable AQC for that service, and grant the called
station both `ale` and `ale_follow_on` through the kiosk. The air relay
must deliver audio only between radios on the same simulated dial.
Watch the caller's status pass through `moving`. No linked entry may
appear for the claim during that state. Verify both radios read back
the traffic channel, then check both linked entries name that channel
and a payload can ride the same claim. Swap the caller and repeat.

Drop the confirmation after the first ACK in a separate run. The caller
must never advertise the link ready for traffic and the claim must
release on timeout. A release before the first proposal keys must send
only the existing directed termination. A damaged proposal can produce
a NAK under the reply grant, and its dial and mode must never reach
the tune path.
