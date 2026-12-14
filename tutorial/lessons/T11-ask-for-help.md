---
id: T11
title: Ask for help (GUIDE Ask)
track: member
task: Ask the help agent a question from any screen and follow its answer back to the screen.
walk: to add page GUIDE-ASK
steps:
  - to add: KEY Enter Asks the question you typed.
  - to add: KEY Esc Leaves the box.
  - to add: KEY Left Goes to the topic before.
  - to add: KEY 1-9 Picks a numbered choice the help offers.
  - to add: KEY N Starts a new conversation.
screens:
  - MAIN
  - guide
captures:
  - to add: guide
blocked: 
note: The conversation keys (N, 1-9, Enter to ask more) are on main: feat/ask-thread-167, merged in 35460b05 (batch 7). No walk yet, so the steps stay to add. The stub e2e guide-ask.spec.ts drives Ask but is not a walk.
---
# T11 Ask for help (GUIDE Ask)

Lesson text waits until after stage 8 (roadmap D2); nothing is written here yet.
