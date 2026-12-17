# CISA field operations guides (#178)

Public documents from the Cybersecurity and Infrastructure Security Agency, shipped on each
station so an operator can read them offline (Alex, 2026-12-13: "Documents to read").

| File | Title and edition, as printed on the cover | Source URL | sha256 |
|---|---|---|---|
| `NIFOG-2.02-2025-01.pdf` | NIFOG, National Interoperability Field Operations Guide, Version 2.02, January 2025 | https://www.cisa.gov/sites/default/files/2024-12/NIFOG%202.02_508%20FINAL%20VERSION%2012%2003%202024.pdf | `45c2f5d94861b3ed1b80f7ce5962a160fdd56092211586bdee711b68ca3d3142` |
| `AUXFOG-1.1.pdf` | Auxiliary Communications Field Operations Guide (AUXFOG), Version 1.1 | https://www.cisa.gov/sites/default/files/publications/AUXFOG%20June%202016%20-%20508%20Reviewed%20-%20Final%20%282-16-17%29.pdf | `9dd33816afd6e3e388532186f876f43c80258eafb77fed75e596807116dc687f` |

The NIFOG link is the one CISA's Field Operations Guides page lists
(https://www.cisa.gov/safecom/field-operations-guides). That page lists no AUXFOG. The AUXFOG
URL is CISA's own publication path.

## How they were obtained

cisa.gov refuses plain `curl` from the estate's hosts with HTTP 403. Both files were fetched
through Claude Code's web fetch from the URLs above, checked to be PDFs, and checked against
the cover text. To refresh after a CISA revision, fetch the new edition the same way, then
update this table and its checksum.
