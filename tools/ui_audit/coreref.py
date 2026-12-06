"""The core the UI audits read, pinned to one commit (docs/ui-review/PLAN.md, Task 2.1).

editable.py and keymap.py cite phoenix_nest_mars's appliance-core. They read it with
`git -C <repo> show <sha>:<path>`, never from the checkout's working tree, so a run gives the same
bytes whatever that checkout has out. The commit is --core-ref; by default it is the one the committed
output records (core_ref in docs/ui-review/<audit>.json), and failing that PINNED. The full SHA read is
written into the output. Changing it is a deliberate act: rerun with the new ref, read the diff, commit.

Python 3 standard library only.
"""

import json
import os
import subprocess

DEFAULT_REPO = os.path.join(os.path.expanduser("~"), "phoenix_nest_mars")
# saga/feat/appliance-core at 84aa5dd: the core the committed UI review cites (docs/ui-review/SUMMARY.md).
PINNED = "84aa5dd3e3d3a89eb6201117f5a8654857bf80e2"
CORE_DIR = "src/appliance-core"


def recorded(json_path):
    """The core_ref a committed output records, or None."""
    try:
        with open(json_path, encoding="utf-8") as f:
            return json.load(f).get("core_ref")
    except (OSError, ValueError, AttributeError):
        return None


def default_ref(*json_paths):
    for p in json_paths:
        r = recorded(p)
        if r:
            return r
    return PINNED


class Core:
    """appliance-core at one commit of a phoenix_nest_mars repository, read only."""

    def __init__(self, repo, ref):
        self.repo = repo
        r = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("core ref %r is not a commit of %s" % (ref, repo))
        self.sha = r.stdout.strip()
        self._cache = {}

    def text(self, path):
        """The file at CORE_DIR/path at the pinned commit, or None when it is not there."""
        if path not in self._cache:
            r = subprocess.run(["git", "-C", self.repo, "show", "%s:%s/%s" % (self.sha, CORE_DIR, path)],
                               capture_output=True, text=True)
            self._cache[path] = r.stdout if r.returncode == 0 else None
        return self._cache[path]

    def lines(self, path):
        t = self.text(path)
        return t.split("\n") if t is not None else None


def open_core(repo, ref, no_core=False):
    """A Core, or None with --no-core or when the repository is absent."""
    if no_core or not os.path.isdir(repo):
        return None
    return Core(repo, ref)
