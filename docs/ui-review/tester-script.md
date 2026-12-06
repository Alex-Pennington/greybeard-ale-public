# Tester script: eight tasks on the screen mockups

For alpha testers. Run it on the mockups (`docs/ui-review/mockups/index.html`) before any layout is built. Each
screen's mockup is the layout chosen for it. The mockups are static pages with made-up data. Nothing you press
sends anything, keys a radio or changes a station.

**Tester:** ______ (a code, not a name or call sign) **Date (UTC):** ______

**For the person running it:** read each task aloud, exactly as written. Do not name keys or screens, and do not
help. Start every task on the start screen. Record a **hesitation** wherever the tester stops to look for the
next step, asks, or says they are unsure. Record **gave up** when they stop or ask to move on. Note the screen and
what they looked at or said.

Each task runs on the chosen layout of the screens it uses (`PLAN.md`, "Choices made"). The baseline is the task
walk's record (`docs/ui-review/walk-tasks.classic.md`: keys and screens per task), not a second tester run.

| Task | Read aloud | Done when | Chosen layout under test | Keys | Hesitated where (screen, what they looked for) | Gave up? (where) |
|---|---|---|---|---|---|---|
| a | "Read the newest message this station received." | The message's text is on screen. | MSG-VIEW head B; rail A | | | |
| b | "Send a routine message to station AAM492: subject NET CHECK-IN, text ALL WELL HERE." | The question before sending is answered yes, and the message is waiting to send. | MSG-COMPOSE A | | | |
| c | "Find out whether the message you sent earlier reached the other station." | The tester names what shows the far station's receipt. | MSG-OUTBOX B; rail A | | | |
| d | "Is this station linked to another station right now? With which one?" | The tester answers from the screen. | MAIN B | | | |
| e | "Turn radio silence on." | The screen shows radio silence on. | SETTINGS A; rail A | | | |
| f | "Find a station this station heard today." | The tester names a station and when it was heard. | rail A | | | |
| g | "Load the key tape in the box provided, and show that it is the key in use." | The tester points to where the screen shows the loaded key in use. | KEYS B; rail A | | | |
| h | "Change 'Tries before a message fails' to 5, and show that it was saved and when it takes effect." | The tester points to the saved value and to when it takes effect. | SETTINGS A; rail A | | | |

**Words the tester did not understand** (the word, and the screen it was on): ______________________________

**What the tester expected to find, and where** (one line each): ______________________________

**What they would change on a screen, and why** (their words): ______________________________

Keep this sheet out of the repository with the tester's name on it. Bring back only the counts and the notes.
