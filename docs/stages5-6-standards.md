# Standards reading for stages 5 and 6

## Stage 5 ground routing

ACP 193(A), October 2009, §§101–106 defines the interoperable HF request
from a mobile to a ground station. The receiving ground station chooses
how to route on the ground network. Sections 301–306 specify AMD carriage
with 141B Appendix A ALE and LDL carriage immediately after 3G link setup.
Keep this ground-routing request distinct from an appliance message and
its delivery receipt.

Read ACP 193(A) Chapter 2 for the input format, destination and verification
requirements. Paragraphs 307–312 require validating the request before
routing. The receive design should distinguish ordinary AMD text from
a recognized ground-routing request and refuse malformed or disallowed
requests before they reach a route action.

MIL-STD-188-141B (1 March 1999) §D.5.2.4 describes CONEX, in which relay
stations exchange path-quality information. A report represents a direct
or relayed path and includes the relay count, voice and data path quality,
and the age of the oldest input. The section describes static routes with
notifications as the normal starting point and reserves CONEX for
higher-level HF network controllers where normal maintenance is unsuitable.

Section D.5.2.6 defines HRMP, a connectionless relay-management protocol.
The control station and relay exchange messages about a third station,
the distant endpoint. Section D.5.2.6.2 correlates requests and replies.
Sections D.5.2.6.6.1–3 cover routing queries, repeater control and
connectivity monitoring. Keep relay management and path reporting separate
from ACP 193(A) request parsing when Stage 5 design begins.

Sources are the October 2009 ACP 193(A) and March 1999 MIL-STD-188-141B
copies in the project publication register.
[Public MIL-STD-188-141B copy](https://hflink.com/standards/ALE_standard_188_141B.pdf)

## Stage 6 single-channel 3G ALE

Use Robust Link Setup (RLSU) for the roadmap's Stage 6 fixed-channel link.
MIL-STD-188-141B Appendix C specifies the link procedures, and Notice 1
§C.4.6.5 identifies them as RLSU. Roadmap R3 expressly excludes FLSU.
MIL-STD-188-141C Change 1 and 141D §C.5.1 require FLSU and its integrated
traffic management when implementing their Appendix C profiles. Both
make RLSU optional.

The Stage 6 bench checks RLSU link establishment and the applicable
reply windows on one channel, followed by STANAG 5066 ARQ delivery.
Scope interoperability claims to the RLSU link-setup profile and identify
the peer's edition and profile. 141B Notice 1 §C.4.6.5 describes both
schemes as mandatory for a full STANAG 4538 implementation. The existing
[burst tooling](ale3g.md) uses STANAG 4538 Edition 1 Annex C.

- [MIL-STD-188-141D (2017), Appendix C](https://studylib.net/doc/28621659/mil-std-188-141d)
- [MIL-STD-188-141 revision register](https://quicksearch.dla.mil/qsDocDetails.aspx?ident_number=67563)
- [MIL-STD-188-141C Change 1, §C.5.1](https://hflink.com/standards/MIL_STD_188-141C.pdf#page=260)
- [MIL-STD-188-141B Notice 1, §C.4.6.5](https://ham.zmailer.org/oh2mqk/HF-data/MIL-STD-188-141B-Change1.pdf#page=58)
