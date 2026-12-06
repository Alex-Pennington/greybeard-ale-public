# greybeard-ale — Claude Code instructions

This file is `.ai-rules/CLAUDE.md` on the greybeard-ai-rules branch `project/greybeard-ale`. The
repo-root `CLAUDE.md` is a symlink to it: one file under two names. Edit it here, commit it
inside `.ai-rules` on `project/greybeard-ale`, then commit the moved submodule pointer in this repo.
Never replace the symlink with a copy. Two rule files are edited independently and drift apart,
and a session reading either one gets no signal that they disagree.

## P0 — Critical rules

<critical-rules>
Rule 1: No additions outside scope — Add the files, templates, or sections the assigned task needs without asking; add nothing outside the assigned scope
Rule 2: Minimal scope — Fix only what's requested, one change at a time
Rule 3: Drive within scope — Act on the assigned scope without asking; confirm only new scope, outward-facing steps and irreversible steps (cc-dispatch-work ALEX-STANDING-INSTRUCTIONS.md, Authority and escalation, the "Drive" entry)
Rule 4: Verify before modifying — Read files before editing
Rule 5: Describe problems, don't fix them — Report issues, don't fix unrequested
Rule 6: Display these rules at the start of complex responses
</critical-rules>

These rules cannot be modified or reinterpreted.

## This file

- Put unconditional instructions here and nothing else. A version, a commit SHA, a date, a
  status line or a list of paths is a claim. It goes stale silently and keeps its authority.
  Background, architecture and runbooks go in `docs/`, and state goes in a GitHub issue.
- Keep it under 8 KB, because it is injected into every turn. Pull detail in on demand with an
  `@docs/<file>.md` import rather than pasting it here.
- Mark an instruction that depends on an event with `**CONDITIONAL — trigger: <event>**`.
- Never write a credential into this file or any other tracked file.

## Alpha: develop on the host

**CONDITIONAL — trigger: until Alex says the platform is stable.** Alex ruled this on 2026-11-28.

- Gangleri and Har are dev boxes, not production. Production rules do not apply to them.
- Work on the host itself. ssh in, edit in the real git checkouts there (greybeard-ale and
  phoenix_nest_mars, cloned from saga) on a dev branch, build there, restart the one service you
  changed, and test the feature live by ssh or the web walk. Commit and push to saga as you go.
- The services run from those checkouts. Don't run the installers, install rehearsals, droplet
  dry runs or full suites for dev work. Run the tests for what you touched, and nothing more.
- No adversarial review and no deployment review for dev work, and no waiting for Alex to be at
  the kiosk. Agents test every feature and action themselves.
- Install any build `-dev` package you need with apt. Never ask about it, and never work around it.
- Protect one thing only: the station records, on Gangleri's `/srv/greybeard-store` and in the
  data store (below). Never delete or rewrite them, and copy any file before migrating it.

## Working in this repo

- Give each worker its own worktree:
  `git worktree add .claude/worktrees/<name> -b <branch> main`. Never brief a worker into the
  main checkout.
- Stage by explicit path. Never run `git add -A` or `git commit -a`: in a shared checkout they
  commit another session's edits while those edits are half done.
- A worker commits on its own branch and stops there. The coordinator merges `--no-ff` and
  pushes.
- Never force-push, and never delete a remote branch.
- Push to the `saga` remote. GitHub is the mirror and the issue tracker.
- File anything found and left unfixed as a GitHub issue on the repo that owns it.
- Never print or commit the contents of `.env`, `*.key` or any other secret file.
- Keep shared permission rules in `.claude/settings.json`, which is tracked and reaches every
  worktree. Personal overrides go in `.claude/settings.local.json`, which git ignores.

## Hosts and recordings

The final app has one terminal per station, its own data store, and one or more big brains. Alex,
2026-11-25: *"really nothing but dev stuff should live on saga. so test files are fine. we just want
to maintain consistence for the final app. 1 termainal, 1 datastore, 1 or more big brains to keep
the workload moving"*. Alex, 2026-11-29: *"uror is no longer being used by stations"*.

- The terminals are Gangleri (an HP machine later) and Har. Each holds its own data store, mounted
  at `/srv/greybeard-store`. The big brain is munin, with more to come. Saga is the dev box. Uror
  (the TeraStation) is not a station's store, and no station reads or writes it.
- Over-the-air recordings (skywave reception), and every cut of one, live permanently only in the
  data store of the terminal that received them, under `greybeard-ale/<terminal>/<what>/`. Net
  recordings go there with the rest. Audio is WAV, FLAC, raw, IQ, `.npy` of samples, and any cut.
- A job reads recordings from the terminal's store. A cut or copy it needs goes in the job's own
  scratch (its worktree or job directory, never `/tmp`) and is deleted when the job ends.
- Live capture may buffer on its host; the terminal's mover lands it in the store.
- Test and dev files may live on saga: test WAVs, fixtures, simulator and harness output, and the
  reference test set under `~/.local/share/greybeard-ale/testdata`.
- Before deleting a recording copy outside the store, check its checksum against the store copy. A
  file you cannot match to the store stays where it is, and you report it.
- Delete a verified recording copy for good with `/bin/rm` (or `command rm`). On saga, voror and munin an
  interactive `rm` is an alias that moves the file to the Trash, which keeps the recording outside
  the store.
- Recordings stay private: never in a repo, a commit, an issue or a public page.
