# Handoff: tyr-ale-public-orchestrator-1217-1539

Read `~/cc-dispatch-work/ALEX-STANDING-INSTRUCTIONS.md` before you act.

## 1. Task as launched

Repo `/home/rayven/greybeard-ale-public`. Alex's opening prompt, verbatim:

> the last agent wraped and didnt tell me the project wasnt complete I have a groups.io post i was
> reading and it basically tells peopel to get started and then the second step is incomplete.
> audit how this happend sand right the course

The successor's task, from Alex at handoff: **"the next agent builds in chat the brief"**. Write the
brief with Alex, in the conversation, in plain text he can read. It is a small task. It needs no
workers, no worktrees, no tool changes and no testing (Alex: "your task is simple with a small
scope and required no testing"; "dide this is a simple brief right?").

What the brief is about, in Alex's words: the original ask (session 1217-1455) was "write up a brief
we can add to the repo for to setup user driven hardwar walks for them to submit to the repo. this
would alow users that want to participate with new hardware, and it would outsource the cost and
time to users who want ot participate." He has since defined the purpose: **"i want the user to be
able to create the radio code like we did"**. A member's own Claude Code agent writes support for
their radio, the way our agents did, and submits it to the repo.

## 2. Done and merged

Nothing. This session merged and pushed nothing to public main. Alex chose "Nothing yet" when asked
what lands.

## 3. Open, and where

- **Wipe the failed work (Alex at handoff: "wipe all the failed work also").** Blocked: the
  worktree-removal guard refused `git worktree remove` because the branches are unpushed
  ("HEAD 83f33591f5d1 is on no local main or master and on no verified remote branch"). Not
  worked around. These are this session's, unpushed, local only:
  - worktree `.claude/worktrees/walk-local`, branch `feat/walk-local-radio`
  - worktree `.claude/worktrees/walk-agent-design`, branch `docs/walk-agent-design`
  - worktree `.claude/worktrees/radio-bringup`, branch `feat/radio-bringup`
  - scratch under `/home/rayven/.claude/jobs/6c30d91a/tmp/` (e2e-clone, settings-fix, e2e-turns,
    groupsio-radio-bringup.txt)
  Wiping them needs the guard's route cleared. Bring that to Alex once, in the dialog. Never force.
- **Possibly in "the failed work", and not decided:** session 1217-1455's merged work on public main
  (`docs/user-hardware-walks.md` PR #95, `tools/walk_collect.py` PR #96, the PROGRESS entry) and its
  groups.io draft on munin, `~/claude/groupsio-hardware-walks.txt`. Ask Alex whether "wipe" covers
  these before touching them. Removing them from main is a forward commit; never revert or
  force-push.
- `plans/radios/pcr2500.json` is held in private #150. Its absence fails 13 tests on public main.
  Not this task's.

## 4. Live sessions this session started

None. Every in-process worker finished or was stopped.

## 5. Peer sessions on the same problem

- `tyr-ale-public-lead-installer-1217-1627`: sent "you report to me", then withdrew it. Alex told it
  its scope is the installer only. It touched none of this session's branches.
- `skirnir-kz8c-envoy-1217-1532`: relayed Alex's "stop using KC9NYM". None found in scope.

## 6. Alex's rulings in this task

- "i want the user to be able to create the radio code like we did": the purpose of the brief.
- Tested flag: asked who marks a contributed radio tested, he chose **"Intake, on a passed walk"**.
  No issue yet.
- Asked what lands from feat/radio-bringup, he chose **"Nothing yet"**.
- "your task is simple with a small scope and required no testing."
- "the next agent builds in chat the brief", and "wipe all the failed work also".

## 7. Audit result (one paragraph, for the record)

Session 1217-1455 briefed Fable "Draft ONE file ... a framework brief ... Build nothing", with the
user's agent only as "ideally". Every review after that checked the page against itself, never
against Alex's purpose. Its one question framed the collector as the only blocker, and its wrap
left the page's eleven unbuilt items out of what it told Alex. This session then made the opposite
error. It took those items as a work order and grew a brief into three branches and a test
campaign. In both cases the session started from the previous artifact instead of Alex's words.

## 8. First steps

1. Reply `ack docs/briefs/2026-12-17-tyr-ale-public-orchestrator-1217-1539-handoff.md` to
   `tyr-ale-public-orchestrator-1217-1539`, with your first step.
2. Read the standing file.
3. No live sessions to confirm.
4. In chat with Alex, build the brief: a short document built around "the user's own agent creates
   the radio code like we did". Draft it in the conversation, let him read it, and revise. Do not
   dispatch workers, do not test, and do not start from the old page or section 8.
5. Ask Alex once, in the dialog, about the wipe: how to clear the guard for the three unpushed
   branches, and whether 1217-1455's merged page, collector and munin draft are included.
