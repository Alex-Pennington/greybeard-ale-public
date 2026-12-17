#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/public_export.sh, the public repo's export (issue #150), run on a stand-in repo made in
a temporary directory: a few files, a sources/ and a third_party/melpe/ to leave out, a rules
submodule at .ai-rules and a CLAUDE.md symlink into it. The baseline test compares the
tracked entries selected by both policies at the issue #192 base commit.

  python3 -I tests/test_public_export.py
"""
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "tools", "public_export.sh")
ALLOW = os.path.join(REPO, "tools", "public_export.allow")
BASE = "a451ecd460e5d11bd8bccb50735ad318f43d5e1b"
TMP = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
# The stand-in repos see no global or system git config, so a host's hooks or defaults cannot
# change what the script does.
ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")


def git(cwd, *args):
    return subprocess.run(["git", "-c", "protocol.file.allow=always", *args], cwd=cwd, env=ENV,
                          check=True, capture_output=True, text=True).stdout


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def entries(path):
    with open(path) as f:
        return [l.strip().rstrip("/") for l in f if l.strip() and not l.lstrip().startswith("#")]


class PublicExportBaseline(unittest.TestCase):
    def test_allow_list_matches_legacy_snapshot_at_base(self):
        if subprocess.run(["git", "cat-file", "-e", BASE + "^{commit}"], cwd=REPO, env=ENV,
                          capture_output=True).returncode:
            self.skipTest(f"Legacy export commit {BASE} is absent from this checkout")
        legacy = git(REPO, "show", BASE + ":tools/public_export.exclude")
        excluded = [line.strip() for line in legacy.splitlines() if line.strip() and not line.startswith("#")]
        excluded.append(".gitmodules")  # The old exporter stripped this after archiving.
        tree_args = ("ls-tree", "-r", "-z", "--full-tree", BASE)
        old = []
        for record in git(REPO, *tree_args).split("\0")[:-1]:
            path = record.split("\t", 1)[1]
            if not any(path == entry or path.startswith(entry + "/") for entry in excluded):
                old.append(record)
        new = git(REPO, "--literal-pathspecs", *tree_args, "--", *entries(ALLOW)).split("\0")[:-1]
        self.assertEqual(new, old)


class StandIn(unittest.TestCase):
    """The stand-in repo and the helpers both test classes share. It holds no tests."""

    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="pubexp.", dir=os.path.realpath(TMP))
        self.addCleanup(shutil.rmtree, self.d)
        rules = os.path.join(self.d, "rules")
        os.makedirs(rules)
        git(rules, "init", "-q", "-b", "main")
        git(rules, "config", "user.name", "Test Author")
        git(rules, "config", "user.email", "author@example.invalid")
        write(rules, "CLAUDE.md", "# rules\n")
        write(rules, "rules/P0.md", "rule\n")
        git(rules, "add", "CLAUDE.md", "rules/P0.md")
        git(rules, "commit", "-q", "-m", "rules")

        self.src = src = os.path.join(self.d, "src")
        os.makedirs(src)
        git(src, "init", "-q", "-b", "main")
        git(src, "config", "user.name", "Test Author")
        git(src, "config", "user.email", "author@example.invalid")
        write(src, "README.md", "readme\n")
        write(src, "docs/a b.md", "a file name with a space\n")
        write(src, "third_party/keep/k.c", "int k;\n")
        write(src, "third_party/melpe/m.c", "int private_melpe;\n")
        write(src, "sources/external/x.txt", "private source\n")
        write(src, "tools/public_export.allow", ".ai-rules\nCLAUDE.md\nREADME.md\ndocs\nthird_party/keep\ntools\n")
        os.symlink(".ai-rules/CLAUDE.md", os.path.join(src, "CLAUDE.md"))
        git(src, "submodule", "add", "-q", rules, ".ai-rules")
        git(src, "add", "README.md", "docs/a b.md", "third_party", "sources", "tools", "CLAUDE.md")
        git(src, "commit", "-q", "-m", "stand-in")
        self.out = os.path.join(self.d, "out")

    def export(self, *extra, out=None):
        return subprocess.run(["bash", SCRIPT, "--repo", self.src, *extra, out or self.out],
                              env=ENV, capture_output=True, text=True, timeout=120)

    def files(self):
        return sorted(git(self.out, "ls-files").splitlines())

    def refused(self, r, why):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stderr)
        self.assertIn(why, r.stderr)


class PublicExport(StandIn):
    """The first export: one parentless commit."""

    def test_exports_only_allowed_paths(self):
        r = self.export()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.files(), [".ai-rules/CLAUDE.md", ".ai-rules/rules/P0.md", "CLAUDE.md", "README.md",
                                        "docs/a b.md", "third_party/keep/k.c", "tools/public_export.allow"])
        for p in ("sources", "third_party/melpe", ".gitmodules"):
            self.assertFalse(os.path.lexists(os.path.join(self.out, p)), p)

    def test_unlisted_top_level_path_stays_out(self):
        write(self.src, "unreviewed.txt", "unreviewed\n")
        git(self.src, "add", "unreviewed.txt")
        git(self.src, "commit", "-q", "-m", "unreviewed path")
        r = self.export()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("unreviewed.txt", self.files())
        self.assertFalse(os.path.lexists(os.path.join(self.out, "unreviewed.txt")))

    def test_submodule_is_plain_files_and_claude_md_resolves(self):
        r = self.export()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("160000", git(self.out, "ls-files", "-s"))
        with open(os.path.join(self.out, "CLAUDE.md")) as f:
            self.assertEqual(f.read(), "# rules\n")

    def test_one_commit_no_history(self):
        r = self.export()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.out, "rev-list", "--all", "--count").strip(), "1")
        self.assertEqual(len(git(self.out, "rev-list", "--parents", "-n", "1", "HEAD").split()), 1)
        self.assertEqual(git(self.out, "for-each-ref", "--format=%(refname)").split(), ["refs/heads/main"])
        self.assertEqual(git(self.out, "remote").strip(), "")
        self.assertEqual(git(self.out, "log", "-1", "--format=%an <%ae>").strip(), "Test Author <author@example.invalid>")

    def test_rerun_gives_the_same_commit(self):
        self.assertEqual(self.export().returncode, 0)
        first = git(self.out, "rev-parse", "HEAD")
        r = self.export()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.out, "rev-parse", "HEAD"), first)

    # ---- refusals -----------------------------------------------------------------------------
    def test_refuses_a_misspelt_entry(self):
        """An entry absent from the ref is refused before writing an export."""
        bad = os.path.join(self.d, "bad.allow")
        write(self.d, "bad.allow", "README.md\nsource\n")
        r = self.export("--allow", bad)
        self.refused(r, "allow entry 'source' is not in")
        self.assertFalse(os.path.exists(os.path.join(self.out, ".git")))

    def test_refuses_a_glob_or_absolute_entry(self):
        for entry in ("sources/*", "/sources", "../sources"):
            write(self.d, "bad.allow", entry + "\n")
            self.refused(self.export("--allow", os.path.join(self.d, "bad.allow")), "plain repo-relative path")

    def test_refuses_private_paths_and_their_parents(self):
        for path in ("station_private", "station_private/config.json", "third_party/melpe", "third_party/melpe/m.c", "third_party"):
            with self.subTest(path=path):
                write(self.d, "bad.allow", path + "\n")
                self.refused(self.export("--allow", os.path.join(self.d, "bad.allow")), "covers a forbidden path")
                self.assertFalse(os.path.exists(self.out))

    def test_refuses_a_symlink_into_an_excluded_path(self):
        """A symlink to a file under sources/ would point at what was left out: refused."""
        os.symlink("../sources/external/x.txt", os.path.join(self.src, "docs/link"))
        git(self.src, "add", "docs/link")
        git(self.src, "commit", "-q", "-m", "link")
        r = self.export()
        self.refused(r, "symlink docs/link dangles")
        self.assertEqual(subprocess.run(["git", "-C", self.out, "rev-parse", "--verify", "-q", "HEAD"], env=ENV,
                                        capture_output=True).returncode, 1, "a refused export has no commit")

    def test_refuses_to_write_over_a_directory_it_did_not_make(self):
        write(self.out, "keep.txt", "someone else's\n")
        self.refused(self.export(), "not an earlier export")
        with open(os.path.join(self.out, "keep.txt")) as f:
            self.assertEqual(f.read(), "someone else's\n")

    def test_refuses_without_an_allow_list(self):
        self.refused(self.export("--allow", os.path.join(self.d, "none.allow")), "no allow-list")


class PublicExportOnto(StandIn):
    """--onto: one new commit on top of the public repo's main (Alex, 2026-12-06, issue #150:
    "Export onto the last public commit"). The public repo is a local bare repo seeded with a
    first export of the stand-in."""

    def setUp(self):
        super().setUp()
        first = os.path.join(self.d, "first")
        r = self.export(out=first)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.pub = os.path.join(self.d, "pub.git")
        git(self.d, "clone", "-q", "--bare", first, self.pub)
        self.pub_main = git(self.pub, "rev-parse", "refs/heads/main").strip()

    def commit_src(self, rel, text):
        write(self.src, rel, text)
        git(self.src, "add", rel)
        git(self.src, "commit", "-q", "-m", "change " + rel)
        return git(self.src, "rev-parse", "--short=12", "HEAD").strip()

    def onto(self, *extra):
        return self.export("--onto", self.pub, *extra)

    def test_onto_gives_one_child_of_public_main(self):
        short = self.commit_src("docs/new.md", "new\n")
        r = self.onto()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.out, "symbolic-ref", "HEAD").strip(), "refs/heads/export/" + short)
        self.assertEqual(git(self.out, "rev-list", "--parents", "-n", "1", "HEAD").split()[1:], [self.pub_main])
        self.assertEqual(git(self.out, "rev-parse", "refs/heads/main").strip(), self.pub_main)
        self.assertEqual(git(self.out, "rev-list", "--all", "--count").strip(), "2")
        self.assertEqual(sorted(git(self.out, "for-each-ref", "--format=%(refname)").split()),
                         ["refs/heads/export/" + short, "refs/heads/main"])
        self.assertEqual(git(self.out, "remote").strip(), "")
        self.assertIn("docs/new.md", self.files())
        self.assertEqual(git(self.out, "diff", "--name-only", "main", "HEAD").split(), ["docs/new.md"])
        self.assertEqual(git(self.out, "log", "-1", "--format=%s").strip(), "greybeard-ale at " + short)
        date = git(self.src, "log", "-1", "--format=%cI").strip()
        self.assertIn(date, git(self.out, "log", "-1", "--format=%b"))
        self.assertEqual(git(self.out, "log", "-1", "--format=%an <%ae>").strip(), "Test Author <author@example.invalid>")
        self.assertEqual(git(self.pub, "rev-parse", "refs/heads/main").strip(), self.pub_main, "the public repo is untouched")

    def test_onto_unchanged_tree_makes_no_commit(self):
        """A change only under an excluded path leaves the public tree as it is: no commit."""
        self.commit_src("sources/external/y.txt", "more private source\n")
        r = self.onto()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("identical, no commit", r.stderr)
        self.assertEqual(git(self.out, "for-each-ref", "--format=%(refname)").split(), ["refs/heads/main"])
        self.assertEqual(git(self.out, "rev-parse", "HEAD").strip(), self.pub_main)
        self.assertEqual(git(self.out, "rev-list", "--all", "--count").strip(), "1")
        self.assertEqual(git(self.out, "status", "--porcelain", "--ignored", "--untracked-files=all"), "")

    def test_onto_no_excluded_path_in_any_object(self):
        """Changes inside and outside the excluded paths: nothing private reaches the output."""
        self.commit_src("third_party/melpe/m2.c", "int private_melpe2;\n")
        self.commit_src("sources/external/z.txt", "private source z\n")
        self.commit_src("README.md", "readme 2\n")
        r = self.onto()
        self.assertEqual(r.returncode, 0, r.stderr)
        for line in git(self.out, "rev-list", "--objects", "--all").splitlines():
            path = line.partition(" ")[2]
            for bad in ("sources", "third_party/melpe"):
                self.assertFalse(path == bad or path.startswith(bad + "/"), line)
            self.assertNotEqual(os.path.basename(path), ".gitmodules", line)
        blobs = git(self.out, "cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)")
        for line in blobs.splitlines():
            oid, kind = line.split()
            if kind == "blob":
                text = git(self.out, "cat-file", "blob", oid)
                for marker in ("private_melpe", "private source"):
                    self.assertNotIn(marker, text, oid)
        for c in git(self.src, "rev-list", "--all").split():
            self.assertNotEqual(subprocess.run(["git", "-C", self.out, "cat-file", "-e", c], env=ENV).returncode, 0,
                                "private commit " + c + " is in the output")

    def test_onto_rerun_gives_the_same_commit(self):
        self.commit_src("docs/new.md", "new\n")
        self.assertEqual(self.onto().returncode, 0)
        first = git(self.out, "rev-parse", "HEAD")
        r = self.onto()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.out, "rev-parse", "HEAD"), first)

    def test_onto_refuses_a_missing_branch(self):
        self.refused(self.onto("--branch", "nope"), "no branch nope at")

    def test_onto_refuses_a_source_inside_the_output(self):
        os.makedirs(self.out)
        nested = os.path.join(self.out, "pub.git")
        shutil.move(self.pub, nested)
        self.pub = nested
        self.refused(self.onto(), "which this run empties")
        self.assertTrue(os.path.isdir(nested), "the public repo is left alone")

    def test_onto_fails_when_public_history_holds_melpe(self):
        """A tree copied from an allowed path still cannot appear at the MELPe path."""
        work = os.path.join(self.d, "work")
        git(self.d, "clone", "-q", self.pub, work)
        git(work, "config", "user.name", "Test Author")
        git(work, "config", "user.email", "author@example.invalid")
        os.makedirs(os.path.join(work, "third_party"), exist_ok=True)
        shutil.copytree(os.path.join(work, "docs"), os.path.join(work, "third_party/melpe"))
        git(work, "add", "third_party/melpe")
        git(work, "commit", "-q", "-m", "forbidden copy")
        git(self.pub, "fetch", "-q", work, "main:main")
        self.commit_src("docs/new.md", "new\n")
        r = self.onto()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("CHECK FAILED: third_party/melpe", r.stderr)

    def test_branch_needs_onto(self):
        self.assertEqual(self.export("--branch", "main").returncode, 2)


if __name__ == "__main__":
    unittest.main()
