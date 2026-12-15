---
id: T09
title: Load a key tape and confirm it is in use
track: member
task: Load a key tape and confirm on screen which key is in use.
walk: task g
steps:
  - 2: F8
  - 3: j
  - 4: L
  - 6: Control+Enter
  - 9: y
screens:
  - MAIN
  - KEYS
captures:
  - 12-keys.png
blocked: docs/ui-review/walk-tasks.new.md:133: KEYS offers no key that puts a held key into use
note: The plan's line 133 is the section's Status line: "stopped: KEYS after the load: the loaded key shows under the keys held, and the keys in use still name the earlier key." Step 9 (line 148) reads the same on screen.
---
# T09 Load a key tape and confirm it is in use

1. From MAIN in Operate, press F8. Press j for KEYS. Read **In use now** before you load the tape.
2. Press uppercase L. Paste the tape into the box. The box hides the text.
3. Press Ctrl+Enter. At the prompt, type LOAD. Press Enter. Check the question before you press y.
4. Read the result. Find the new entry under **Keys held**. Compare it with **In use now**.

Stop if the new entry appears only under Keys held. KEYS has no command to put it into use. The stub stops here. On the real kiosk, check In use now with a current tape.
