# Syncing greybeard-ale to greybeard-ale-public

Instructions for an agent asked to sync. They are not a script. The one tool is
`tools/public_export.sh`, and its header says exactly what it does.

## Why two repos

greybeard-ale is private. It holds CUI and OPSEC-sensitive material and licensed history. The
public repo, greybeard-ale-public, gets a clean snapshot of the tree: one new commit on top of its
`main` for each sync, and never the private history. The README says so. Development moves to
the public repo at the first release.

Alex decides when to sync and from which commit. These instructions say how.

## Standing rulings

The rulings are in issue #150 (Alex, 2026-12-06). Read them before every sync.

- `tools/public_export.allow` lists the paths eligible for export. Directory entries cover
  their descendants. The script refuses missing entries and any entry covering
  `third_party/melpe` or `sources/`.
- Every other group was ruled public, including docs, plans, ROADMAP.md, PROGRESS.md,
  `.ai-rules`, call signs and frequencies ("Leave as is").
- **The CUI/FOUO call is Alex's, never an agent's.** A group ruling covers the kind of content
  it named. It does not cover new content an agent cannot clearly class as safe to publish.

## Steps

Work in your own worktree, with scratch under your job directory (never `/tmp`). Steps 1 to 4
are local and change nothing anywhere else.

1. **Source.** Use the commit Alex named, or `saga/main` after `git fetch saga`. Call it REF.
   Find the last export: the newest commit on public `main` whose subject is
   `greybeard-ale at <sha>` (the first one was `greybeard-ale` alone). That sha is the private
   commit it was made from. Call it BASE.

2. **Classify what is new.** Review `git diff BASE REF` minus the excluded paths. Look for:
   - CUI, FOUO, OPSEC or distribution markings, and text quoted or drawn from a marked
     document. The AM 6 Net Plan Annex A and Annex J are FOUO. Annex I is Distribution A.
     Where a point has a public source, cite that (ACP 121/126/127/131, AM 6 Net Plan 4 Jan 2021); FOUO annexes by locator only.
   - Material about people: testers, members, their stations, call signs, addresses and
     correspondence. Also paths to private briefs or dossiers.
   - Credentials, keys and private hosts or addresses that are not test values.
   - Recordings, payloads and licensed or vendor code outside the excluded paths.

   Anything you cannot clearly class as safe gets **held**. Holding is file by file, so a
   held file keeps the public version of the whole file.

3. **Export.**
   `tools/public_export.sh --ref REF --onto https://github.com/Alex-Pennington/greybeard-ale-public OUT`.
   This makes one commit, `greybeard-ale at <REF short sha>`, on the branch
   `export/<REF short sha>` in OUT. The script's own checks must pass (exit 0). Exit 0 with
   "identical, no commit" means there is nothing to sync.

4. **Hold, inside the same commit.** In OUT, run `git checkout main -- <held paths>` (for a
   held path that is new and not on public `main`, run `git rm` on it). Amend the export
   commit itself. Keep its committer date with
   `GIT_COMMITTER_DATE="$(git show -s --format=%cI HEAD)" git commit --amend --no-edit`.
   **Never put the hold in a second commit.** The export commit underneath it would still carry the
   held text, and pushing the branch would publish it. Then check:
   - `git rev-list --parents -n1 HEAD` shows one parent, which is public `main`.
   - `git diff --name-only main HEAD -- <held paths>` prints nothing.
   - No blob of a held path at REF is in `git rev-list --objects main HEAD`.

5. **Drift check.** Public `main` can take commits of its own, such as fixes landed there.
   For each file in `git diff --name-only <last export commit> main`, its blob on public
   `main` must equal its blob in the export. If a file differs, the sync would undo a public
   change. Stop and get that change into private first.

6. **Report, then wait.** Tell Alex, in the question dialog: REF, the export commit, the
   files changed, every held path with the reason for each, and the drift result. Keep the
   held list in that dialog and private issue #150 only. Never put it anywhere public,
   including the PR body, commit message or branch name. Pushing is outward-facing, so
   push only on his word.

7. **Publish, on his word.** Push `export/<sha>` to the public repo and open a PR into
   `main`. Put only REF, the export commit, the file counts and confirmation that the checks
   passed in the PR body. Omit held paths, reasons and any description of held or private
   material. Record the held paths and Alex's rulings on them only in private issue #150.
   A held path stays held at the next sync until Alex rules on it.
