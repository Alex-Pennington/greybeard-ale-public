---
id: T05
title: Check that a sent message arrived
track: member
task: Find a sent message in the outbox and read its receipt.
walk: task c
steps:
  - 2: o
  - 3: ArrowDown
  - 4: Enter
screens:
  - MAIN
  - MSG-OUTBOX
  - MSG-VIEW
captures:
  - 04-outbox.png
  - 17-receipt.png
blocked:
---
# T05 Check that a sent message arrived

1. On MAIN, press o for OUTBOX.
2. Press Down. Use the arrow keys to find the message. Check the destination and message ID.
3. Press Enter. Under **Arrived?**, read **Station receipt (QSL)**. Check which station sent the receipt and when.
4. If the line says **none yet**, check again later. A frame ACK alone does not confirm arrival at the destination.
