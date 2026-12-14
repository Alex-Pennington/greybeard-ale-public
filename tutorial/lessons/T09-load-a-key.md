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
  - to add: KEYS
blocked: docs/ui-review/walk-tasks.new.md:133: KEYS offers no key that puts a held key into use
note: The plan's line 133 is the section's Status line: "stopped: KEYS after the load: the loaded key shows under the keys held, and the keys in use still name the earlier key." Step 9 (line 148) reads the same on screen.
---
# T09 Load a key tape and confirm it is in use

Lesson text waits until after stage 8 (roadmap D2); nothing is written here yet.
