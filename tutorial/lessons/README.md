# Tutorial lessons: the scaffolding

This directory holds the scaffolding for the operator tutorials (helpdesk plan, phase H3): the task list, the lesson template and, for each lesson, the walk steps and screens it follows. It holds no lesson text. Every lesson body is one placeholder line.

Decision D2 of the helpdesk plan: "Tutorials: build the scaffolding now (task list, template, walk mapping); write lesson text after stage 8." Alex moved stage 9 ahead of stage 8 on 2026-12-13 for the scaffolding only.

## Files

- `_template.md`: the fields every lesson carries (id, title, track, task, walk, steps, screens, captures, blocked) and what each one means. It is not a lesson.
- `T01-first-start.md` to `T11-ask-for-help.md`: one file per tutorial of the plan's table. T11 has no walk yet: its steps are marked "to add" and named from `apps/gale-web/src/core/core-guide/GUIDE-ASK.page`. T09 is blocked: the walk stops because KEYS offers no key that puts a held key into use (`docs/ui-review/walk-tasks.new.md` line 133).
- K1 (the keymaster track, Ground Zero keymaster frames) is deferred: Ground Zero (#125) deferred by Alex on 2026-12-10 until phase 8.1. There is no K1 file.

## Run the check

    python3 -I tools/tutorial_check.py
    python3 -I tools/tutorial_walks.py
    python3 -I tools/harness.py run unit:tutorial

The check fails when a lesson misses a field, names a screen id that `apps/gale-web/src/screens.ts` does not define, names a walk-tasks section or step, or a guide-page step, that does not exist, or names a capture that is not in `apps/gale-web/e2e-roundtrip/screenshots.ts` and is not marked "to add: <screen>". Per lesson it reports the existing stub e2e test or walk that covers it.

`tutorial_walks.py` runs the named tests together against the stub core with the same Playwright configuration, browser setup and task record checks as the stub e2e gate. Every matching profile and language must pass. T01 needs both first start and the guide. T09 checks the recorded stop at KEYS. T11 reports `none (to add)` because the existing Ask test does not walk the lesson. A missing, skipped or failed walk fails the command. The `unit:tutorial` target runs both the static checks and the browser walks.

## Captures

Screen shots go only through `tools/kiosk_screenshots.sh` (its shot list is `SHOTS` in `apps/gale-web/e2e-roundtrip/screenshots.ts`). A shot a lesson needs that is not in `SHOTS` is marked "to add: <screen>" in the lesson, and is added to that list. There is no second capture path.
