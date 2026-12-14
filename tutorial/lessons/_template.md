---
id: T00
title: Short name of the tutorial
track: member
task: One sentence: what the operator can do after this lesson.
walk: task a
steps:
  - 1: (no key)
screens:
  - MAIN
captures:
  - 01-main.png
blocked:
---
# T00 Short name of the tutorial

Lesson text waits until after stage 8 (roadmap D2); nothing is written here yet.

<!--
Fields (tools/tutorial_check.py checks every one; this file is not a lesson and is not checked):

id        T01 to T11; the file is named <id>-<slug>.md.
title     The tutorial's name.
track     member or keymaster.
task      One sentence: what the operator can do after it.
walk      The walk the lesson follows, one of:
            task <letter>          a section of docs/ui-review/walk-tasks.new.md
            page <NAME>            a core guide page (apps/gale-web/src/core/core-guide/NAME.page)
            to add page <NAME>     no walk yet; the steps are named from that guide page
steps     The walk steps it follows, one per line:
            task <letter>:  "N: key"   row N of that section holds that key (or "(no key)" or "typed")
            page <NAME>:    a literal fragment of a line of the page
            to add:         "to add: " then a literal fragment of a line of the page
screens   Screen ids in order, each defined in apps/gale-web/src/screens.ts.
captures  Screen shots needed: a file name from SHOTS in apps/gale-web/e2e-roundtrip/screenshots.ts
            (taken only through tools/kiosk_screenshots.sh), or "to add: <screen>".
            A shot's screen must be one of the lesson's screens.
blocked   Empty, or the reason. A cited block reads "FILE:LINE: text", and that line must hold the text.
note      Optional.
-->
