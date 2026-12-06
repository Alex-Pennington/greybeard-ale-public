# Agent walk

This page holds only what Alex has said about the agent walk, and what is still to be asked. Each
design point is added when he rules on it. The walk driver that has since been built is
`tools/agent_walk.py`. Stage 1 was walked with it on Gangleri (`ROADMAP.md`, record,
2026-11-28 22:53Z), so the code, not this page, says how it works.

How the round-trip test's tiers run: `docs/gale-web-walk.md`.

## What Alex asked for

- 2026-11-28, 17:50Z: *"consider how an agent could walk the gale-web terminal in the most token
  efficient way possible. to test the application end to end driving two appliances ... playwrite
  was the first agent s suggentiosn but rendering and scraping an image of text seems silly."*
- 2026-11-28, 18:51Z, answering a six-point reasoning summary: *"i think this makes sense to me also.
  1-5 no need for 6 if 1-5 satisfys the testing requirements."*
- 2026-11-28, reading the first version of this page: *"the walk is intended for live on ait testing
  no other harness, just the agents ability to drive the test."*
- 2026-11-28, on the stations: the FT-897D is connected to Gangleri, and the B station is Har driving
  the FT-857D through the DRAWS. *"The host that sits at the center and how that works can be decided
  later."*
- 2026-11-29, in tyr-ale-orchestrator-1129-1412's session (`ROADMAP.md`, record, 2026-11-29 19:00Z):
  *"while your working on that i'm going to spin up an agent to work specificall on the
  gale-web-walk, it needs to be so simple a script can drive it."*
- 2026-11-29, to ymir-gale-web-walk-coordinator-1129-1818: *"streamline and cannonize the
  gale-web-walk. it needs to be text only, repetable in scripts and easy for the agent to build a
  test harnest against, not rely on screenshots or agent interactions on every turn."*

## The five points he approved (18:51Z)

1. The agent reads the screen as text, not as screenshots.
2. A real browser is kept only to press keys, because a protected answer needs a real `y` keypress.
3. Keys go in batches, and only what changed on the screen comes back.
4. Station B is driven through its line API (the core's command connection), and both directions are
   still checked on A's screens.
5. No second screen for B, because one would mean loosening the app's port, CSP or origin check.

Point 6, an experiment to give B a screen of its own, is not wanted.

## Removed

The first version (in git history) added things Alex had not said and had not been asked. They are
withdrawn:

- a loopback test pair, and checks that refuse to start unless the core is one;
- rules that stop the agent answering a question that keys the radio;
- a list of allowed core commands;
- five build phases, scripted scenarios and a sweep of every screen;
- a start-up script, host choices and a duty to file issues;
- a stage 3 placement.

## His answers in the question dialog (2026-11-28)

- **Who presses y when a screen asks to put a transmission on the air:** "The agent".
- **How the agent drives station B, Har:** "Har through its API". The agent drives Gangleri's web
  terminal and talks to Har's core through its line API.

Those are the planner's option labels, which he chose.

## Still to ask Alex

Any further open point goes to him in the question dialog, not into this page.

## Roadmap

An entry in `ROADMAP.md`'s record, 2026-11-28. The walk needs both stations on the air: Gangleri with the FT-897D, and Har
with the FT-857D and the DRAWS. Har has arrived and is not set up.
