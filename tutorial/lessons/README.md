# Operator tutorials

Start with [First start](T01-first-start.md) or [Practice safely](T02-practice-safely.md).
The lessons use the new English screen layout. Start on MAIN in Operate unless a lesson says otherwise.
F10 returns to MAIN. F8 changes between Operate and Station setup.

Each lesson follows [the template](_template.md). Its front matter lists the walk steps,
screen IDs and [pictures](../captures/). The pictures use X for private fields.
T09 stops when KEYS lists a new key as held but does not show it in use.
T11 uses a practice answer. Check the live help service on the station.
Real kiosk walks remain separate from the stub checks.

## Check the lessons

    python3 -I tools/tutorial_check.py
    python3 -I tools/tutorial_walks.py
    python3 -I tools/harness.py run unit:tutorial

The static check requires T01 through T11, numbered instructions, known screens,
walk or guide steps, and a PNG for each listed capture. It checks cited blocks against
the walk record. The browser check runs the named Playwright tests against the stub.
A missing, skipped or failed walk fails the check. The harness runs both checks.

## Refresh the pictures

With dependencies installed in apps/gale-web, start the dev server there with
`npm run dev -- --port 4927 --strictPort`. From the repository root, run

    GALE_SHOT_URL='http://127.0.0.1:4927/?stub=1&profile=new' tools/kiosk_screenshots.sh --tutorial - tutorial/captures

The tutorial option uses the stub only. It selects LESSON_SHOTS in
`apps/gale-web/e2e-roundtrip/screenshots.ts` and uses the same relay capture as the station list.
Review every picture for calls, addresses, frequencies and channel IDs before staging.
