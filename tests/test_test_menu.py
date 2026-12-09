"""scripts/test-menu.sh: its own checkout brought to saga's main before anything runs, and choice 6: --fresh
Gangleri, --fresh Har, T2 on both stations, then T3, stopping at the first step that is not 0 and exiting with
its code; the log lists each step's exit.

  python3 -I tests/test_test_menu.py

No station and no ssh: the menu runs from a clone of a bare "saga" repository made here, which holds the menu,
a fake deploy_station.sh and a fake tools/fresh_station.py; a fake ssh is first on PATH. No fake reaches
anything; each only records what it was asked.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FAKE_DEPLOY = """#!/usr/bin/env bash
# fake deploy_station.sh: record the call, exit with FRESH_RC_<station>
st=${@: -1}
echo "deploy $*" >> "$CALLS"
v=FRESH_RC_$st
[ -n "${FRESH_KILL:-}" ] && kill -TERM "$PPID"   # FRESH_KILL=1: the menu is signalled while --fresh runs
exit "${!v:-0}"
"""

FAKE_FRESH = """# fake fresh_station.py: record the call, exit with T2_BOTH_RC
import os, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("fresh " + " ".join(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("T2_BOTH_RC") or 0))
"""

FAKE_LEG = """# fake ale_leg.py: record the call; exit with LEG_RC; LEG_KILL=1 signals the menu (TERM) first
import os, signal, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("leg " + " ".join(sys.argv[1:]) + "\\n")
if os.environ.get("LEG_OUT"):
    print(os.environ["LEG_OUT"])
if os.environ.get("LEG_KILL"):
    os.kill(os.getppid(), signal.SIGTERM)
sys.exit(int(os.environ.get("LEG_RC") or 0))
"""

FAKE_VOICE = """# fake voice_leg.py: record the call; print VOICE_OUT; exit with VOICE_RC
import os, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("voice " + " ".join(sys.argv[1:]) + "\\n")
if os.environ.get("VOICE_OUT"):
    print(os.environ["VOICE_OUT"])
sys.exit(int(os.environ.get("VOICE_RC") or 0))
"""

FAKE_STEP = """# fake __NAME___leg.py: record the call; print __UP___OUT; exit with __UP___RC
import os, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("__NAME__ " + " ".join(sys.argv[1:]) + "\\n")
if os.environ.get("__UP___OUT"):
    print(os.environ["__UP___OUT"])
sys.exit(int(os.environ.get("__UP___RC") or 0))
"""

# fake scan_services_leg.py: as FAKE_STEP; with --cleanup (choice 6's first step) SCAN_CLEANUP_OUT and SCAN_CLEANUP_RC
FAKE_SCAN = """# fake scan_services_leg.py: record the call; print and exit as its step, or as the cleanup with --cleanup
import os, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("scan_services " + " ".join(sys.argv[1:]) + "\\n")
up = "SCAN_CLEANUP" if "--cleanup" in sys.argv[1:] else "SCAN_SERVICES"
if os.environ.get(up + "_OUT"):
    print(os.environ[up + "_OUT"])
sys.exit(int(os.environ.get(up + "_RC") or 0))
"""
CLEANUP = "scan_services --cleanup"   # choice 6's first call, before the deploys

# Choice 6's unattended steps, in the order it runs them (after the voice step, before the transmit-path steps)
UNATTENDED = ("scan_services", "word_label", "payload_modes")
# Choice 6's last step, after the transmit-path steps: LQA by service (Tyr, 2026-12-08)
LQA = "lqa_service"
LQA_STEP = ("LQA kept and reported per service, a test service beside the run's (last; one ALE call in the run's "
            "service, into the dummy loads)")

FAKE_KEY_ROOM = """# fake key_room.py: record the call; print KEYROOM_OUT; exit with KEYROOM_RC
import os, sys, time
with open(os.environ["CALLS"], "a") as fh:
    fh.write("keyroom " + " ".join(sys.argv[1:]) + "\\n")
if os.environ.get("KEYROOM_OUT"):
    print(os.environ["KEYROOM_OUT"])
release = os.environ.get("KEYROOM_RELEASE")
if release:
    until = time.monotonic() + 10
    while not os.path.exists(release) and time.monotonic() < until:
        time.sleep(0.02)
sys.exit(int(os.environ.get("KEYROOM_RC") or 0))
"""

FAKE_PAIR = """# fake eng_pair.py: record the call; exit with PAIR_RC
import os, sys
with open(os.environ["CALLS"], "a") as fh:
    fh.write("pair " + " ".join(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("PAIR_RC") or 0))
"""

FAKE_LOGS = """# fake station_logs_compare.py: record the call and what its stdin held; exit with LOGS_RC
import os, sys
data = sys.stdin.read()
with open(os.environ["CALLS"], "a") as fh:
    fh.write("logs " + " ".join(sys.argv[1:]) + ("" if not data else " <stdin>") + "\\n")
sys.exit(int(os.environ.get("LOGS_RC") or 0))
"""

FAKE_SSH = """#!/usr/bin/env bash
# fake ssh: skip the options, record host and command, answer as a quiet station would
while [ "${1:-}" = -o ]; do shift 2; done
host=$1; shift
cmd="$*"
echo "ssh $host $cmd" >> "$CALLS"
case $cmd in
  "systemctl is-active"*) [ "$host" = "${RT_ACTIVE_HOST:-}" ] && echo active || echo inactive; echo inactive ;;
  "python3 -I - on") cat > /dev/null; [ "${ALE_ON_RC:-0}" = 0 ] && echo "ALE answers ON" || echo "not turned on: refused"; exit "${ALE_ON_RC:-0}" ;;
  "python3 -I - off 4100")
    # FAKE_CORE_PORT: run the menu's own script here, against the test's fake core on that port
    if [ -n "${FAKE_CORE_PORT:-}" ]; then exec python3 -I - off "$FAKE_CORE_PORT"; fi
    cat > /dev/null; [ "${ALE_OFF_RC:-0}" = 0 ] && echo "ALE answers OFF" || echo "not turned off: no answer"; exit "${ALE_OFF_RC:-0}" ;;
  "python3 -I - emcon 4100")
    if [ -n "${FAKE_CORE_PORT:-}" ]; then exec python3 -I - emcon "$FAKE_CORE_PORT"; fi
    cat > /dev/null; [ "${EMCON_OFF_RC:-0}" = 0 ] && echo "EMCON OFF" || echo "not turned off: no answer"; exit "${EMCON_OFF_RC:-0}" ;;
  "python3 -I - grants 4100")
    if [ -n "${FAKE_CORE_PORT:-}" ]; then exec python3 -I - grants "$FAKE_CORE_PORT"; fi
    cat > /dev/null; [ "${GRANTS_OFF_RC:-0}" = 0 ] && echo "standing grants OFF (machine mode, auto-QSL, routing)" || echo "not turned off: no answer"; exit "${GRANTS_OFF_RC:-0}" ;;
  "python3 -I -") cat > /dev/null; echo "${HAR_DUMMY-ok 2026-11-30T00:00:00Z}" ;;
  "cd ~/greybeard-ale && "*)
    # the engineering kiosk: a script in the station's own checkout; the script on stdin is kept in ENG_STDIN
    echo "eng $host ${cmd#"cd ~/greybeard-ale && "}" >> "$CALLS"
    if [ -n "${ENG_STDIN:-}" ]; then cat > "$ENG_STDIN"; fi
    echo "fake $host script"; exit "${ENG_RC:-0}" ;;
  "test ! -e /run/greybeard-eng/active")  # the engineering take-over's marker: ENG_ACTIVE_HOST has it, ENG_ASK_FAIL_HOST is unreachable
    [ "$host" = "${ENG_ASK_FAIL_HOST:-}" ] && exit 255
    [ "$host" = "${ENG_ACTIVE_HOST:-}" ] && exit 1
    exit 0 ;;
  "T=~/greybeard-ale/tools/eng_takeover.py;"*)  # the after-reboot step before an engineering choice
    echo "after-reboot $host" >> "$CALLS"; echo "${ENG_REBOOT_OUT:-}" ;;
  "sudo -n systemctl start gale-roundtrip") ;;
  *"ExecMainStatus --value gale-roundtrip") echo "${T3_RC:-0}" ;;
  "cat "*) echo "PASS T3 run" ;;
  *) echo "fake ssh: unexpected $cmd" >&2; exit 99 ;;
esac
"""

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t.invalid", "GIT_CONFIG_NOSYSTEM": "1"}


def _write(path, text, exe=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if exe:
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class Menu(unittest.TestCase):
    """A bare saga with main, the menu's checkout cloned from it (remote saga), and the fakes."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test-menu.", dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = dict(GIT_ENV, PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ.get("PATH", ""),
                        HOME=self.tmp, CALLS=os.path.join(self.tmp, "calls"))
        _write(os.path.join(self.tmp, "bin", "ssh"), FAKE_SSH, exe=True)
        open(self.env["CALLS"], "w").close()
        self.saga = os.path.join(self.tmp, "saga.git")
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.saga)
        self.src = os.path.join(self.tmp, "src")
        self.git(self.tmp, "init", "-q", "-b", "main", self.src)
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            _write(os.path.join(self.src, "scripts", "test-menu.sh"), f.read(), exe=True)
        _write(os.path.join(self.src, "scripts", "deploy_station.sh"), FAKE_DEPLOY, exe=True)
        _write(os.path.join(self.src, "tools", "fresh_station.py"), FAKE_FRESH)
        _write(os.path.join(self.src, "tools", "ale_leg.py"), FAKE_LEG)
        _write(os.path.join(self.src, "tools", "voice_leg.py"), FAKE_VOICE)
        _write(os.path.join(self.src, "tools", "key_room.py"), FAKE_KEY_ROOM)
        _write(os.path.join(self.src, "tools", "eng_pair.py"), FAKE_PAIR)
        _write(os.path.join(self.src, "tools", "station_logs_compare.py"), FAKE_LOGS)
        for name in ("standing", "emcon", "rlsu", "idle_cpu", "key_order", "air_steps", *UNATTENDED, LQA):
            _write(os.path.join(self.src, "tools", f"{name}_leg.py"),
                   FAKE_STEP.replace("__NAME__", name).replace("__UP__", name.upper()))
        _write(os.path.join(self.src, "tools", "scan_services_leg.py"), FAKE_SCAN)
        _write(os.path.join(self.src, ".gitignore"), "local/\n")
        self.setup_src()
        self.git(self.src, "add", "-A")
        self.git(self.src, "commit", "-q", "-m", "A")
        self.git(self.src, "push", "-q", self.saga, "main")
        self.repo = os.path.join(self.tmp, "repo")
        self.clone()

    def setup_src(self):
        pass

    def clone(self):
        self.git(self.tmp, "clone", "-q", "-o", "saga", self.saga, self.repo)

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", cwd, *args], env=dict(os.environ, **GIT_ENV, HOME=self.tmp),
                              capture_output=True, text=True, check=True).stdout.strip()

    def saga_moves(self, path="news.txt", text="B\n"):
        """A commit on saga's main that the menu's checkout does not have."""
        _write(os.path.join(self.src, path), text, exe=path.endswith(".sh"))
        self.git(self.src, "add", "-A")
        self.git(self.src, "commit", "-q", "-m", f"B: {path}")
        self.git(self.src, "push", "-q", self.saga, "main")
        return self.git(self.src, "rev-parse", "HEAD")

    def menu(self, choice="6", answer=None, **env):
        e = dict(self.env, **env)
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh"), choice],
                           env=e, capture_output=True, text=True, timeout=60,
                           **({"input": answer} if answer is not None else {"stdin": subprocess.DEVNULL}))
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines() if not ln.startswith("ssh") or "start" in ln]
        return r, calls

    def head(self):
        return self.git(self.repo, "rev-parse", "HEAD")


class StandingGrantsReadyStep(Menu):
    def test_menu_lists_no_operator_step_and_dispatches_nothing(self):
        """Alex, 2026-12-03 ("Script both"): stage 5's watched follow-up is choice 6's own step now."""
        result = subprocess.run(
            ["bash", os.path.join(self.repo, "scripts", "test-menu.sh")],
            input="q\n", env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("follow-up", result.stdout)
        self.assertIn("the station runs itself (stage 5),\n     EMCON revokes every grant (stage 5), RLSU (stage 6), "
                      "the station voice step", result.stdout)
        with open(self.env["CALLS"]) as calls:
            self.assertEqual(calls.read(), "")


ENTER = "sudo -n python3 -I tools/eng_takeover.py enter -- python3 -I tools/eng_direct.py"


class Engineering(Menu):
    """Alex, 2026-12-04: the engineering kiosk is choices of this menu, each on one station from its own checkout,
    ending in the script's exit code. It asks nothing. Design v2 section D: every choice but e12 runs inside the
    take-over (eng_takeover.py enter -- eng_direct.py eN); e12 stays on the appliance path after key room; e15 (#133)
    runs both stations from saga (tools/eng_pair.py)."""

    def run_menu(self, *args, **env):
        open(self.env["CALLS"], "w").close()
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh"), *args],
                           env=dict(self.env, **env), capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
        with open(self.env["CALLS"]) as f:
            lines = f.read().splitlines()
        return r, lines

    @staticmethod
    def ran(lines):
        return [ln for ln in lines if ln.startswith(("eng", "keyroom", "pair", "logs"))]

    def test_the_menu_lists_the_engineering_kiosk(self):
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh")], input="q\n", env=self.env,
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Engineering kiosk", r.stdout)
        for line in ("e1   PC checks (scripts/m4_measure.sh --pc)", "e12  Bench key, then PTT line",
                     "e13  LDG tune walk (tools/ldg_tune_walk.py --take-over)", "e14  Sweep leak check, #132",
                     "e15  Har's sweep leak on Har's own SDR, else Gangleri's, #133", "takes the\n  station over from the appliance",
                     "e16  Every dev and tester station's ALE word logs compared over the last 24h "
                     "(tools/station_logs_compare.py)", '"e16 --since 6h" for another delta'):
            self.assertIn(line, r.stdout)

    def test_read_only_choices_run_inside_the_take_over(self):
        for choice, st in (("e1", "gangleri"), ("e2", "har"), ("e3", "gangleri"), ("e4", "har"), ("e5", "gangleri"),
                           ("e6", "gangleri")):
            r, lines = self.run_menu(choice, st)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), [f"eng {st} {ENTER} {choice}"])
            self.assertFalse([ln for ln in lines if "systemctl is-active" in ln], "a read-only choice keys nothing")
            self.assertIn(f"choice {choice}: exit 0; log ", r.stdout)
            self.assertTrue(any(n.endswith(f"-{choice}-{st}.log") for n in os.listdir(os.path.join(self.repo, "local",
                                                                                                  "test-menu"))))

    def test_the_script_s_exit_is_the_choice_s(self):
        r, calls = self.menu("e2", ENG_RC="1")
        self.assertEqual(r.returncode, 2, "no station named")
        self.assertIn("refused: name the station: e2 gangleri or e2 har; nothing was run", r.stdout)
        self.assertEqual(calls, [])
        r, _ = self.run_menu("e2", "har", ENG_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Radio identify on har: exit 1", r.stdout)
        r, _ = self.run_menu("e9", "gangleri", ENG_RC="5")
        self.assertEqual(r.returncode, 5, "PTT off not confirmed is the choice's exit")

    def test_the_front_end_runs_inside_the_take_over_with_nothing_on_stdin(self):
        script = os.path.join(self.tmp, "frontend.py")
        r, lines = self.run_menu("e5", "gangleri", ENG_STDIN=script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ran(lines), [f"eng gangleri {ENTER} e5"])
        with open(script) as f:
            self.assertEqual(f.read(), "", "no script goes on stdin now")

    def test_keyed_choices_check_for_a_round_trip_then_run_inside_the_take_over(self):
        for choice in ("e7", "e8", "e9", "e10", "e11", "e13", "e14"):
            r, lines = self.run_menu(choice, "gangleri")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), [f"eng gangleri {ENTER} {choice}"], "no key room: eng_gates holds the cap")
            self.assertIn("ssh gangleri systemctl is-active gale-roundtrip.service gale-roundtrip-preflight.service; true",
                          lines)
            self.assertNotIn("ssh har systemctl is-active gale-roundtrip.service gale-roundtrip-preflight.service; true",
                             lines)

    def test_a_round_trip_running_refuses_a_keyed_choice(self):
        r, lines = self.run_menu("e8", "gangleri", RT_ACTIVE_HOST="gangleri")
        self.assertEqual(r.returncode, 2)
        self.assertIn("nothing was keyed", r.stdout)
        self.assertEqual(self.ran(lines), [])

    def test_e12_stays_on_the_appliance_path_after_key_room(self):
        r, lines = self.run_menu("e12", "gangleri")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ran(lines), ["keyroom --station gangleri --need 1",
                                           "eng gangleri python3 -I tools/bench_steps.py both"])
        self.assertFalse([ln for ln in lines if "eng_takeover.py enter" in ln])

    def test_no_key_room_refuses_e12_and_nothing_runs(self):
        r, lines = self.run_menu("e12", "har", KEYROOM_RC="2", KEYROOM_OUT="refused: har: no room")
        self.assertEqual(r.returncode, 2)
        self.assertIn("refused: no key room on har (key_room exit 2); nothing was keyed", r.stdout)
        self.assertFalse([ln for ln in lines if ln.startswith("eng")])

    def test_a_keyed_script_s_refusal_is_the_choice_s_exit(self):
        r, _ = self.run_menu("e7", "har", ENG_RC="2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("TX passband on har: exit 2", r.stdout)

    def test_e4_passes_since_through_and_nothing_else(self):
        r, lines = self.run_menu("e4", "gangleri", "--since", "2026-12-04T18:00Z")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ran(lines), [f"eng gangleri {ENTER} e4 --since 2026-12-04T18:00Z"])
        for args in (["e4", "gangleri", "--count", "3"], ["e2", "gangleri", "--since", "2026-12-04T18:00Z"],
                     ["e4", "gangleri", "--since"]):
            r, lines = self.run_menu(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("nothing was run", r.stdout)
            self.assertFalse([ln for ln in lines if ln.startswith("eng")])

    def test_e3_passes_input_a_or_c_through_and_nothing_else(self):
        for x in ("A", "C"):
            r, lines = self.run_menu("e3", "gangleri", "--input", x)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), [f"eng gangleri {ENTER} e3 --input {x}"])
        for args in (["e3", "gangleri", "--input", "B"], ["e3", "gangleri", "--input", "H"],
                     ["e3", "gangleri", "--input"], ["e4", "gangleri", "--input", "A"]):
            r, lines = self.run_menu(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("nothing was run", r.stdout)
            self.assertFalse([ln for ln in lines if ln.startswith("eng")])

    def test_e15_runs_the_pair_from_saga_after_both_after_reboot_steps(self):
        for args in (["e15"], ["e15", "both"]):
            r, lines = self.run_menu(*args, PAIR_RC="1")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), ["pair "])
            self.assertEqual([ln for ln in lines if ln.startswith("after-reboot")],
                             ["after-reboot gangleri", "after-reboot har"])
            for host in ("gangleri", "har"):
                self.assertIn(f"ssh {host} systemctl is-active gale-roundtrip.service gale-roundtrip-preflight.service; "
                              "true", lines)
            self.assertIn("#133 on both stations: exit 1", r.stdout)

    def test_e15_cross_runs_the_pair_with_the_keyer_named(self):
        for st in ("har", "gangleri"):
            r, lines = self.run_menu("e15", "--cross", st)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), [f"pair --cross {st}"])
            self.assertEqual([ln for ln in lines if ln.startswith("after-reboot")],
                             ["after-reboot gangleri", "after-reboot har"])
        for args in (["e15", "--cross"], ["e15", "--cross", "voror"], ["e15", "--cross", "har", "x"]):
            r, lines = self.run_menu(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("nothing was run", r.stdout)
            self.assertEqual(self.ran(lines), [])
        r, lines = self.run_menu("e15", "--cross", "har", RT_ACTIVE_HOST="gangleri")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.ran(lines), [])

    def test_e15_refuses_one_station_and_a_round_trip(self):
        r, lines = self.run_menu("e15", "gangleri")
        self.assertEqual(r.returncode, 2)
        self.assertIn("e15 runs on both stations", r.stdout)
        self.assertEqual(self.ran(lines), [])
        r, lines = self.run_menu("e15", RT_ACTIVE_HOST="har")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.ran(lines), [])

    def test_e16_compares_the_station_logs_from_saga_and_keys_nothing(self):
        """Alex, 2026-12-06: tools/station_logs_compare.py in the engineering kiosk's toolkit. It runs on saga with
        nothing on its stdin: no ssh from the menu, no round-trip check, no key room, no take-over."""
        for args, want, rc in ((["e16"], "logs ", "0"), (["e16", "--since", "6h"], "logs --since 6h", "1"),
                               (["e16", "--since", "6h; x"], "logs --since 6h; x", "2")):
            r, lines = self.run_menu(*args, LOGS_RC=rc)
            self.assertEqual(r.returncode, int(rc), r.stdout + r.stderr)
            self.assertEqual(self.ran(lines), [want], "one argument, passed through whole; the tool checks it")
            self.assertFalse([ln for ln in lines if ln.startswith(("ssh", "after-reboot"))], "nothing asked of a station")
            self.assertIn(f"station logs compared: exit {rc}", r.stdout)
            self.assertIn(f"choice e16: exit {rc}; log ", r.stdout)

    def test_e16_refuses_a_station_and_extra_arguments(self):
        for args in (["e16", "gangleri"], ["e16", "har"], ["e16", "both"], ["e16", "--since"],
                     ["e16", "--since", ""], ["e16", "--since", "6h", "x"], ["e16", "--station", "har"]):
            r, lines = self.run_menu(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("refused: e16 takes no ", r.stdout)
            self.assertIn("nothing was run", r.stdout)
            self.assertEqual(lines, [], args)

    def test_an_unknown_engineering_choice(self):
        r, calls = self.menu("e17")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no choice e17", r.stdout)

    def test_the_interactive_menu_takes_the_choice_and_the_station_on_one_line(self):
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh")], input="e2 gangleri\nq\n",
                           env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("choice e2: exit 0", r.stdout)
        with open(self.env["CALLS"]) as f:
            self.assertIn(f"eng gangleri {ENTER} e2", f.read())


class EngineeringTakeOver(Menu):
    """design-v2 A: choices 5 and 6 refuse (exit 2) while either station is in the engineering take-over (its marker
    /run/greybeard-eng/active), or when that cannot be asked; before an engineering choice the menu runs the
    after-reboot step (tools/eng_takeover.py status, then leave --after-reboot when a saved state waits)."""

    def test_choice_6_refuses_before_anything_while_a_station_is_taken_over(self):
        for host in ("gangleri", "har"):
            open(self.env["CALLS"], "w").close()
            r, calls = self.menu("6", ENG_ACTIVE_HOST=host)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn(f"refused: {host}: the engineering take-over is active (/run/greybeard-eng/active); "
                          "nothing was run", r.stdout)
            self.assertEqual(calls, [], "no key room, no --fresh, no round trip")

    def test_choice_5_refuses_while_a_station_is_taken_over(self):
        r, calls = self.menu("5", ENG_ACTIVE_HOST="har")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("refused: har: the engineering take-over is active", r.stdout)
        self.assertNotIn("ssh gangleri sudo -n systemctl start gale-roundtrip-preflight", calls)

    def test_a_station_that_cannot_be_asked_refuses(self):
        r, calls = self.menu("6", ENG_ASK_FAIL_HOST="gangleri")
        self.assertEqual(r.returncode, 2)
        self.assertIn("gangleri: cannot be asked whether the engineering take-over is active", r.stdout)
        self.assertEqual(calls, [])

    def test_no_marker_runs_as_before(self):
        r, calls = self.menu("6")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls[:2], [CLEANUP, "deploy --fresh --host gangleri"])
        with open(self.env["CALLS"]) as f:
            raw = f.read()
        for host in ("gangleri", "har"):
            self.assertIn(f"ssh {host} test ! -e /run/greybeard-eng/active", raw)

    def test_an_engineering_choice_runs_the_after_reboot_step_first(self):
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh"), "e2", "har"],
                           env=dict(self.env, ENG_REBOOT_OUT="eng-takeover: dial set back to channel X (amateur)"),
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines() if ln.startswith(("after-reboot", "eng "))]
        self.assertEqual(calls, ["after-reboot har", f"eng har {ENTER} e2"])
        self.assertIn("har: engineering take-over, after a reboot: eng-takeover: dial set back", r.stdout)


class Choice6(Menu):
    def test_all_pass_runs_both_fresh_then_t2_on_both_then_t3(self):
        r, calls = self.menu()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, [CLEANUP, "deploy --fresh --host gangleri", "deploy --fresh --host har", "fresh t2",
                                 "ssh gangleri sudo -n systemctl start gale-roundtrip",
                                 "leg --caller har --called gangleri --scanning --reply-windows --sis-delivery",
                                 "standing ", "emcon ", "rlsu ", "voice ", *(f"{n} " for n in UNATTENDED),
                                 "key_order ", "air_steps ", f"{LQA} "])
        self.assertIn("--fresh gangleri (deploy, T2 on gangleri): exit 0", r.stdout)
        self.assertIn("--fresh har (deploy, T2 on har): exit 0", r.stdout)
        self.assertIn("T2 on both stations: exit 0", r.stdout)
        self.assertIn("T3 round trip: exit 0", r.stdout)
        self.assertIn("choice 6: exit 0", r.stdout)

    def test_choice_6_does_not_run_the_idle_cpu_check(self):
        """Alex, 2026-12-06 ("Idle CPU check on its own"): choice 6 ends at the standing grants step."""
        r, calls = self.menu(IDLE_CPU_RC="3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("idle_cpu ", calls)
        self.assertNotIn("Idle CPU", r.stdout)
        self.assertIn("Standing grants off on both stations: exit 0", r.stdout)

    def test_gangleri_fresh_fails_stops_before_har_t2_and_t3(self):
        r, calls = self.menu(FRESH_RC_gangleri="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls, [CLEANUP, "deploy --fresh --host gangleri"])
        self.assertIn("--fresh har (deploy, T2 on har): not run", r.stdout)
        self.assertIn("T2 on both stations: not run", r.stdout)
        self.assertIn("T3 round trip: not run", r.stdout)

    def test_har_fresh_refused_stops_before_t2_on_both_and_t3(self):
        r, calls = self.menu(FRESH_RC_har="2")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(calls, [CLEANUP, "deploy --fresh --host gangleri", "deploy --fresh --host har"])
        self.assertIn("T2 on both stations: not run", r.stdout)
        self.assertIn("T3 round trip: not run", r.stdout)

    def test_t2_on_both_fails_stops_before_t3_with_its_code(self):
        r, calls = self.menu(T2_BOTH_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls, [CLEANUP, "deploy --fresh --host gangleri", "deploy --fresh --host har", "fresh t2"])
        self.assertIn("T2 on both stations: exit 1", r.stdout)
        self.assertIn("T3 round trip: not run", r.stdout)

    def test_t3_exit_code_is_the_menu_exit_code(self):
        r, _ = self.menu(T3_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("T3 round trip: exit 1", r.stdout)

    def test_dummy_load_not_confirmed_refuses_without_asking(self):
        r, calls = self.menu(HAR_DUMMY="none")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("ssh gangleri sudo -n systemctl start gale-roundtrip", calls)
        self.assertIn("T3 round trip: exit 2", r.stdout)

    def test_log_holds_the_steps(self):
        self.menu()
        logdir = os.path.join(self.repo, "local", "test-menu")
        logs = [f for f in os.listdir(logdir) if f.endswith("-6.log")]
        self.assertEqual(len(logs), 1)
        with open(os.path.join(logdir, logs[0])) as f:
            text = f.read()
        self.assertIn("T2 on both stations: exit 0", text)
        self.assertIn("T3 round trip: exit 0", text)

    def test_choice_6_does_not_wait_for_key_room(self):
        """Alex, 2026-12-07: "during dev there is no key limit on dummy loads". Choice 6 runs no key room step, even when
        key_room.py would refuse, and its steps list says so."""
        r, calls = self.menu(KEYROOM_RC="2", KEYROOM_OUT="refused: gangleri: no room")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("keyroom ", calls)
        self.assertEqual(calls[:2], [CLEANUP, "deploy --fresh --host gangleri"])
        self.assertNotIn("== key room", r.stdout)
        steps = r.stdout[r.stdout.index("== steps"):].splitlines()[1:]
        self.assertEqual(steps[0], "Key room this hour on both stations (no hourly key cap in dev): not waited for")
        self.assertEqual(steps[1], "--fresh gangleri (deploy, T2 on gangleri): exit 0")


class Choice10IdleCpu(Menu):
    """Alex, 2026-12-06 ("Idle CPU check on its own"): choice 10 runs tools/idle_cpu_leg.py alone."""

    def test_runs_the_leg_after_turning_emcon_answers_and_grants_off(self):
        r, calls = self.menu("10")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c for c in calls if not c.startswith("ssh")], ["idle_cpu "])
        self.assertIn("Idle CPU notice raises and clears on both kiosks: exit 0", r.stdout)
        with open(self.env["CALLS"]) as log:
            lines = log.read().splitlines()
        cleanup = [i for i, line in enumerate(lines) if line.endswith(" grants 4100")]
        self.assertEqual(len(cleanup), 2)
        self.assertGreater(lines.index("idle_cpu "), max(cleanup))

    def test_a_round_trip_running_refuses_and_runs_nothing(self):
        r, calls = self.menu("10", RT_ACTIVE_HOST="har")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("refused", r.stdout)
        self.assertNotIn("idle_cpu ", calls)

    def test_failure_reaches_the_summary_and_the_exit_code(self):
        r, _ = self.menu("10", IDLE_CPU_RC="3")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("Idle CPU notice raises and clears on both kiosks: exit 3", r.stdout)

    def test_not_measured_is_reported_as_not_measured_with_its_reasons(self):
        out = "NOT MEASURED gangleri: no 120 s quiet window within 90 min: batch decode in progress\nPASS har: x"
        r, _ = self.menu("10", IDLE_CPU_RC="2", IDLE_CPU_OUT=out)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Idle CPU notice raises and clears on both kiosks: not measured (exit 2): gangleri: no 120 s "
                      "quiet window within 90 min: batch decode in progress", r.stdout)

    def test_menu_lists_it_and_choice_6_no_longer_mentions_it(self):
        r = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh")], input="q\n", env=self.env,
                           capture_output=True, text=True, timeout=10)
        self.assertIn("10 Idle CPU notice raises and clears on both kiosks (tools/idle_cpu_leg.py)", r.stdout)
        self.assertNotIn("check the idle CPU notice", r.stdout)


class OwnCheckout(Menu):
    """Alex, 2026-11-30: "The menu must bring its own checkout to current main before it runs anything." An
    earlier run from the stale station-tests worktree ran 2aa7a87e with none of that day's merges."""

    def test_already_current_runs(self):
        r, calls = self.menu("7")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"at saga/main {self.head()[:12]}", r.stdout)
        self.assertNotIn("moved", r.stdout)
        self.assertIn("choice 7: exit 0", r.stdout)

    def test_a_stale_clean_checkout_is_moved_and_runs_saga_s_menu(self):
        old = self.head()
        with open(os.path.join(self.src, "scripts", "test-menu.sh")) as f:
            menu = f.read().replace("set -uo pipefail\n", "set -uo pipefail\necho \"menu: saga's main\"\n", 1)
        new = self.saga_moves("scripts/test-menu.sh", menu)
        r, calls = self.menu()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.head(), new)
        self.assertEqual(self.git(self.repo, "symbolic-ref", "--short", "HEAD"), "main")
        self.assertIn(f"moved {old[:12]} -> saga/main {new[:12]}", r.stdout)
        self.assertIn("menu: saga's main", r.stdout, "the moved menu is the one that runs the choice")
        self.assertIn("choice 6: exit 0", r.stdout)
        self.assertEqual(calls[:2], [CLEANUP, "deploy --fresh --host gangleri"])

    def test_a_stale_detached_checkout_is_moved_detached(self):
        self.git(self.repo, "checkout", "-q", "--detach", "HEAD")
        new = self.saga_moves()
        r, _ = self.menu("7")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.head(), new)
        self.assertNotEqual(subprocess.run(["git", "-C", self.repo, "symbolic-ref", "-q", "HEAD"],
                                           capture_output=True).returncode, 0, "still detached")

    def assert_refused(self, r, calls, why, head):
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("refused: ", r.stdout)
        self.assertIn(why, r.stdout)
        self.assertIn("nothing was run", r.stdout)
        self.assertEqual(calls, [], "no choice ran")
        logdir = os.path.join(self.repo, "local", "test-menu")
        self.assertFalse(os.path.isdir(logdir) and os.listdir(logdir), "no choice log")
        self.assertEqual(self.head(), head, "the checkout was not moved")

    def test_a_dirty_checkout_is_refused(self):
        old = self.head()
        self.saga_moves()
        with open(os.path.join(self.repo, "scripts", "deploy_station.sh"), "a") as f:
            f.write("# a hand edit\n")
        r, calls = self.menu()
        self.assert_refused(r, calls, "a tracked file is changed", old)
        # an untracked file is not a change
        self.git(self.repo, "checkout", "-q", "--", ".")
        _write(os.path.join(self.repo, "scratch.txt"), "x\n")
        r, _ = self.menu("7")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_another_branch_is_refused(self):
        self.git(self.repo, "checkout", "-q", "-b", "fix/other")
        old = self.head()
        self.saga_moves()
        r, calls = self.menu()
        self.assert_refused(r, calls, "is on branch fix/other, not main", old)

    def test_a_local_commit_not_on_main_is_refused(self):
        _write(os.path.join(self.repo, "local-only.txt"), "x\n")
        self.git(self.repo, "add", "local-only.txt")
        self.git(self.repo, "commit", "-q", "-m", "local only")
        old = self.head()
        self.saga_moves()
        r, calls = self.menu()
        self.assert_refused(r, calls, "local commit not on saga's main", old)

    def test_no_saga_is_refused(self):
        self.git(self.repo, "remote", "rename", "saga", "elsewhere")
        r, calls = self.menu()
        self.assert_refused(r, calls, "cannot fetch saga's main", self.head())


class AiRules(Menu):
    """.ai-rules, the submodule: a pointer that differs from main's is not a change, and the menu sets it to the
    commit main records; a changed file inside it, when it must move, is refused."""

    def setup_src(self):
        self.rules = os.path.join(self.tmp, "rules")
        self.git(self.tmp, "init", "-q", "-b", "project/greybeard-ale", self.rules)
        for n in ("R1", "R2"):
            _write(os.path.join(self.rules, "CLAUDE.md"), f"{n}\n")
            self.git(self.rules, "add", "-A")
            self.git(self.rules, "commit", "-q", "-m", n)
        self.r2 = self.git(self.rules, "rev-parse", "HEAD")
        self.r1 = self.git(self.rules, "rev-parse", "HEAD~1")
        self.git(self.src, "-c", "protocol.file.allow=always", "submodule", "add", "-q", "-b", "project/greybeard-ale",
                 self.rules, ".ai-rules")
        self.git(os.path.join(self.src, ".ai-rules"), "checkout", "-q", self.r1)

    def clone(self):
        self.git(self.tmp, "-c", "protocol.file.allow=always", "clone", "-q", "--recurse-submodules", "-o", "saga",
                 self.saga, self.repo)
        self.sub = os.path.join(self.repo, ".ai-rules")
        self.assertEqual(self.git(self.sub, "rev-parse", "HEAD"), self.r1)

    def test_a_moved_pointer_is_not_a_change_and_is_set_to_main_s(self):
        self.git(self.sub, "checkout", "-q", self.r2)             # " M .ai-rules"
        self.assertTrue(self.git(self.repo, "status", "--porcelain"))
        r, _ = self.menu("7")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.git(self.sub, "rev-parse", "HEAD"), self.r1)
        self.assertIn(f".ai-rules set to {self.r1[:12]}, the commit main records", r.stdout)
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_a_pointer_already_main_s_is_left(self):
        r, _ = self.menu("7")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn(".ai-rules set", r.stdout)

    def test_a_changed_file_inside_it_is_refused_when_it_must_move(self):
        self.git(self.sub, "checkout", "-q", self.r2)
        _write(os.path.join(self.sub, "CLAUDE.md"), "a rule being edited\n")
        r, calls = self.menu("7")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("a tracked file is changed inside", r.stdout)
        self.assertEqual(calls, [])
        self.assertEqual(self.git(self.sub, "rev-parse", "HEAD"), self.r2, "left where it was")


class AleLeg(Menu):
    """The ALE leg (Alex, 2026-11-30). No question anywhere ("No user gates"): --fresh grants ALE answers through
    the steps; choice 6 runs the leg after T3 and turns ALE answers off on both stations when the run ends, pass
    or fail (a trap covers a signal). Choice 6 requires timing evidence from both stations. Choice 9 may skip a
    station without ALE keying and still turns ALE answers off."""

    OFF = ["ssh gangleri python3 -I - off 4100", "ssh har python3 -I - off 4100"]
    LEG = "leg --caller har --called gangleri --scanning"
    WINDOWS = LEG + " --reply-windows --sis-delivery"
    WINDOWS_STEP = "Live reply windows and SIS delivery both ways"

    def run_(self, choice="6", answer=None, **env):
        r, _ = self.menu(choice, answer=answer, **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("leg", "deploy", "fresh")) or ln.endswith((" off 4100", "start gale-roundtrip"))]
        return r, calls

    def test_choice_6_runs_the_leg_after_t3_then_turns_ale_answers_off_on_both(self):
        r, calls = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls[-3:], [self.WINDOWS] + self.OFF)
        self.assertIn(f"{self.WINDOWS_STEP}: exit 0", r.stdout)
        self.assertIn("ALE answers off on both stations: exit 0", r.stdout)
        self.assertIn("gangleri: ALE answers OFF", r.stdout)
        self.assertIn("har: ALE answers OFF", r.stdout)

    def test_a_failed_step_before_the_leg_still_turns_them_off(self):
        r, calls = self.run_(FRESH_RC_har="1")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn(self.WINDOWS, calls)
        self.assertEqual(calls[-2:], self.OFF)
        self.assertIn(f"{self.WINDOWS_STEP}: not run", r.stdout)

    def test_the_leg_fails_and_they_still_go_off(self):
        r, calls = self.run_(LEG_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls[-3:], [self.WINDOWS] + self.OFF)
        self.assertIn(f"{self.WINDOWS_STEP}: exit 1", r.stdout)

    def test_choice_6_fails_missing_timing_and_choice_9_can_skip(self):
        line = "not run: har: not applicable: draws-ssh-hold is not yes in gale-rx.conf: without the held-open connection the 857Draws unit cannot start an answer inside Twr"
        r, calls = self.run_(LEG_RC="4", LEG_OUT=line)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn(f"{self.WINDOWS_STEP}: exit 4", r.stdout)
        self.assertEqual(calls[-2:], self.OFF)
        r, _ = self.run_("9", LEG_RC="4", LEG_OUT=line)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"ALE leg: {line}", r.stdout)
        r, _ = self.run_(LEG_RC="4", LEG_OUT=line, T3_RC="1")
        self.assertEqual(r.returncode, 1, "T3's exit stands")

    def test_off_that_fails_fails_the_run_and_says_so(self):
        r, calls = self.run_(ALE_OFF_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ALE ANSWERS MAY STILL BE ON at gangleri", r.stdout)
        self.assertIn("ALE answers off on both stations: exit 1", r.stdout)

    def core(self, row_after):
        """A fake core on a free port for the off step's own script: standing_off answers off, and steps then
        reads the ALE ANSWER row row_after (granted before standing_off). Returns the port; requests in self.asked."""
        import socketserver
        self.asked = []
        state = {"off": False}
        test = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                req = json.loads(self.rfile.readline())
                test.asked.append(req["cmd"])
                if req["cmd"] == "standing_off":
                    state["off"] = True
                    rep = {"ok": True, "on": False}
                elif req["cmd"] == "emcon":   # the run's end: EMCON off first
                    rep = {"ok": True, "emcon": False}
                elif req["cmd"] == "status" and not test.asked.count("standing_off"):
                    rep = {"ok": True, "emcon": False}
                else:
                    row = row_after if state["off"] else {"ok": True, "applies": True, "granted": ["svc"]}
                    rep = {"ok": True, "steps": {"ale_answer": row}}
                self.wfile.write(json.dumps(rep).encode() + b"\n")
        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_off_reads_the_row_back_granted_then_off(self):
        port = self.core({"ok": False, "applies": True, "granted": [], "why": "not granted"})
        r, _ = self.run_(choice="9", FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("gangleri: ALE answers OFF", r.stdout)
        self.assertIn("har: ALE answers OFF", r.stdout)
        self.assertEqual(self.asked[:4], ["emcon", "status"] * 2, "each station: EMCON off first, read back")
        self.assertEqual(self.asked[4:8], ["standing_off", "steps"] * 2, "each station: off, then the row read back")
        self.assertEqual(self.asked[8:], (["standing_off"] * 3 + ["status"]) * 2, "then the standing grants' off")

    def test_off_that_still_reads_granted_fails_the_run(self):
        port = self.core({"ok": True, "applies": True, "granted": ["svc"]})
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("har: ALE answers still granted after standing_off", r.stdout)
        self.assertIn("gangleri: ALE answers still granted after standing_off", r.stdout)
        self.assertIn("ALE answers off on both stations: exit 1", r.stdout)

    def test_a_row_that_does_not_apply_counts_as_off(self):
        port = self.core({"ok": False, "applies": False, "why": "not applicable: draws-ssh-hold is not yes"})
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("har: ALE answers OFF", r.stdout)

    def test_a_signal_during_the_leg_still_turns_them_off_once(self):
        r, calls = self.run_(LEG_KILL="1", LEG_RC="1")
        self.assertEqual(r.returncode, 130, r.stdout + r.stderr)
        self.assertEqual(calls[-3:], [self.WINDOWS] + self.OFF, "off once, from the trap")
        self.assertEqual(calls.count(self.OFF[0]), 1)

    def test_the_run_never_asks_anything(self):
        """ROADMAP 4.1 rule 13: no y, no consent flag, no read in the run; an answer on stdin changes nothing."""
        for answer in (None, "n\n", "y\n"):
            open(self.env["CALLS"], "w").close()
            r, calls = self.run_(answer=answer)
            self.assertEqual(r.returncode, 0, (answer, r.stdout + r.stderr))
            self.assertEqual(calls[-3:], [self.WINDOWS] + self.OFF, answer)
            self.assertNotRegex(r.stdout + r.stderr, r"(?i)consent|y to go on|\? y")
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        for fn in ("c_update_t3", "c_ale_leg", "c_ale", "ale_off_all", "ale_off", "c_fresh", "c_t2_both", "c_t3",
                   "c_voice"):
            body = menu[menu.index(f"\n{fn}() {{"):]
            body = body[:body.index("\n}\n")]
            self.assertNotRegex(body, r"(^|[\s;&|(])read -", f"{fn} reads nothing from a person")
        self.assertNotIn("--yes-ale", menu)

    def test_choice_9_is_the_leg_then_off(self):
        r, calls = self.run_("9")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, [self.LEG] + self.OFF)
        r, calls = self.run_("9", LEG_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls[-2:], self.OFF)

    def test_dummy_load_not_confirmed_refuses_the_leg_and_still_turns_them_off(self):
        r, calls = self.run_("9", HAR_DUMMY="none")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(calls, self.OFF)


class FreshEnd(Menu):
    """Choices 2, 3 and 4, --fresh alone: its T2 grants ALE ANSWER, so each run ends with choice 6's end step
    (ale_off_all) for the stations it deployed: EMCON, ALE answers and standing grants off, pass or fail, on every
    exit path. A station whose --fresh never started is left alone."""

    @staticmethod
    def end(*stations):
        return ([f"ssh {st} python3 -I - emcon 4100" for st in stations]
                + [f"ssh {st} python3 -I - off 4100" for st in stations]
                + [f"ssh {st} python3 -I - grants 4100" for st in stations])

    def run_(self, choice, **env):
        open(self.env["CALLS"], "w").close()
        r, _ = self.menu(choice, **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines() if ln.startswith("deploy") or ln.endswith(" 4100")]
        return r, calls

    def steps(self, r):
        return [ln for ln in r.stdout[r.stdout.rindex("== steps\n") + 9:].splitlines()
                if not ln.startswith("choice ")]

    def test_each_fresh_choice_ends_with_the_end_step_on_the_stations_it_deployed(self):
        for choice, sts, where in (("3", ["gangleri"], "gangleri"), ("4", ["har"], "har"),
                                   ("2", ["gangleri", "har"], "both stations")):
            r, calls = self.run_(choice)
            self.assertEqual(r.returncode, 0, (choice, r.stdout + r.stderr))
            self.assertEqual(calls, [f"deploy --fresh --host {st}" for st in sts] + self.end(*sts), choice)
            self.assertEqual(self.steps(r), [f"--fresh {st}: exit 0" for st in sts]
                             + [f"EMCON off on {where}: exit 0", f"ALE answers off on {where}: exit 0",
                                f"Standing grants off on {where}: exit 0"], choice)
            self.assertIn(f"== ALE answers off on {where} (the run's end", r.stdout)

    def test_a_failed_fresh_still_turns_them_off_and_keeps_its_exit(self):
        for choice, st in (("3", "gangleri"), ("4", "har")):
            r, calls = self.run_(choice, **{f"FRESH_RC_{st}": "3"})
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertEqual(calls, [f"deploy --fresh --host {st}"] + self.end(st))
            self.assertEqual(self.steps(r)[0], f"--fresh {st}: exit 3")

    def test_choice_2_stopped_at_gangleri_leaves_har_alone(self):
        r, calls = self.run_("2", FRESH_RC_gangleri="1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(calls, ["deploy --fresh --host gangleri"] + self.end("gangleri"))
        self.assertEqual(self.steps(r)[:3], ["--fresh gangleri: exit 1", "--fresh har: not run",
                                             "EMCON off on gangleri: exit 0"])

    def test_choice_2_har_failed_turns_both_off(self):
        r, calls = self.run_("2", FRESH_RC_har="4")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertEqual(calls[-6:], self.end("gangleri", "har"))
        self.assertIn("ALE answers off on both stations: exit 0", r.stdout)

    def test_an_off_that_fails_fails_the_run_and_says_so(self):
        for choice, st in (("3", "gangleri"), ("4", "har")):
            r, calls = self.run_(choice, ALE_OFF_RC="1")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertEqual(calls[-3:], self.end(st))
            self.assertIn(f"ALE ANSWERS MAY STILL BE ON at {st}", r.stdout)
            self.assertIn(f"ALE answers off on {st}: exit 1", r.stdout)

    def test_a_signal_during_fresh_still_turns_them_off_once(self):
        for choice, sts in (("3", ["gangleri"]), ("4", ["har"]), ("2", ["gangleri"])):
            r, calls = self.run_(choice, FRESH_KILL="1")
            self.assertEqual(r.returncode, 130, (choice, r.stdout + r.stderr))
            self.assertEqual(calls, [f"deploy --fresh --host {sts[0]}"] + self.end(*sts), choice)

    def test_the_menu_says_so(self):
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        self.assertIn("2 to 4 end with EMCON, ALE answers and standing grants off on each station deployed", menu)
        for line in ("2) c_fresh_end gangleri har ;;", "3) c_fresh_end gangleri ;;", "4) c_fresh_end har ;;"):
            self.assertIn(line, menu)


class VoiceStep(Menu):
    """Stage 7's station voice step (Alex, 2026-12-03: "Script it into choice 6", "But i provide the voice files, me
    recording myself identifying"): choice 6 runs tools/voice_leg.py after the ALE leg and the stage 5 and 6 steps
    (Alex, 2026-12-04: "Run 5 and 6 first") and before ALE answers go off,
    its exit is the step line, and its exit 2 (no source clip) is reported as refused, not failed."""

    STEP = "Stage 7 voice both directions (Codec2 700C and MELPe, the source clip)"
    LEG = "leg --caller har --called gangleri --scanning --reply-windows --sis-delivery"
    OFF = ["ssh gangleri python3 -I - off 4100", "ssh har python3 -I - off 4100"]

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines() if ln.startswith(("leg", "voice")) or ln.endswith(" off 4100")]
        return r, calls

    def test_the_step_runs_after_the_leg_and_before_ale_answers_go_off(self):
        r, calls = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, [self.LEG, "voice "] + self.OFF)
        self.assertIn(f"{self.STEP}: exit 0", r.stdout)
        steps = r.stdout[r.stdout.index("== steps"):].splitlines()[1:14]
        self.assertEqual([ln.split(":")[0] for ln in steps][5:],
                         ["Live reply windows and SIS delivery both ways", StationSteps.STANDING, EmconStep.STEP,
                          StationSteps.RLSU, self.STEP, "EMCON off on both stations", "ALE answers off on both stations",
                          "Standing grants off on both stations"])

    def test_the_supervised_walk_line_is_gone(self):
        r, _ = self.run_()
        self.assertNotIn("Stage 7 Codec2 and MELPe voice", r.stdout)
        self.assertNotIn("supervised", r.stdout.split("== steps")[1])
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            self.assertNotIn("ready for supervised dummy-load walk (docs/gale-voice.md)", f.read())

    def test_no_source_clip_is_refused_not_failed(self):
        why = "no source clip in /home/x/.local/share/greybeard-ale/testdata/voice"
        r, calls = self.run_(VOICE_RC="2", VOICE_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(f"{self.STEP}: refused (exit 2): {why}", r.stdout)
        self.assertNotIn(f"{self.STEP}: exit", r.stdout)
        self.assertEqual(calls[-2:], self.OFF, "ALE answers still go off")

    def test_a_failed_step_is_its_exit(self):
        for code in ("1", "3"):
            r, calls = self.run_(VOICE_RC=code)
            self.assertEqual(r.returncode, int(code))
            self.assertIn(f"{self.STEP}: exit {code}", r.stdout)
            self.assertEqual(calls[-2:], self.OFF)

    def test_a_failed_leg_stops_before_the_step(self):
        r, calls = self.run_(LEG_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("voice ", calls)
        self.assertIn(f"{self.STEP}: not run", r.stdout)

    def test_dummy_load_not_confirmed_refuses_the_step(self):
        """c_voice reads Har's DUMMY LOAD itself, as c_ale_leg does: the step is refused, never run."""
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        body = menu[menu.index("\nc_voice() {"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("har_dummy", body)
        self.assertIn("busy", body)
        self.assertRegex(body, r'VOICE="refused \(exit 2\)')


class StationSteps(Menu):
    """Stages 5 and 6 (Alex, 2026-12-03: "Script both"): choice 6 runs tools/standing_leg.py, then tools/rlsu_leg.py,
    after the ALE leg and before the voice step (Alex, 2026-12-04: "Run 5 and 6 first"), and before ALE answers and
    the standing grants go off; each exit is its step line, an exit 2
    is refused with its reason, and the supervised-walk line is gone."""

    STANDING = "Stage 5 the station runs itself, both directions (machine mode and auto-QSL)"
    RLSU = "Stage 6 RLSU and 5066 ARQ, both directions"
    OFF = ["ssh gangleri python3 -I - off 4100", "ssh har python3 -I - off 4100",
           "ssh gangleri python3 -I - grants 4100", "ssh har python3 -I - grants 4100"]

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("voice", "standing", "rlsu")) or ln.endswith((" off 4100", " grants 4100"))]
        return r, calls

    def test_the_steps_run_before_voice_then_everything_goes_off(self):
        r, calls = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, ["standing ", "rlsu ", "voice "] + self.OFF)
        self.assertIn(f"{self.STANDING}: exit 0", r.stdout)
        self.assertIn(f"{self.RLSU}: exit 0", r.stdout)
        self.assertIn("Standing grants off on both stations: exit 0", r.stdout)

    def test_the_supervised_walk_line_is_gone(self):
        r, _ = self.run_()
        self.assertNotIn("ready for the supervised dummy-load walk", r.stdout)
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        self.assertNotIn("supervised dummy-load walk", menu)
        self.assertNotIn("6 follow-up", menu)

    def test_a_refusal_names_its_reason(self):
        why = "har: no receive floor measured: status.ale.rx_level is empty (the ALE leg runs first)"
        r, calls = self.run_(RLSU_RC="2", RLSU_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(f"{self.RLSU}: refused (exit 2): {why}", r.stdout)
        self.assertEqual(calls[-4:], self.OFF)

    def test_a_failed_standing_step_stops_before_rlsu_and_still_turns_everything_off(self):
        for code in ("1", "3"):
            open(self.env["CALLS"], "w").close()
            r, calls = self.run_(STANDING_RC=code)
            self.assertEqual(r.returncode, int(code))
            self.assertIn(f"{self.STANDING}: exit {code}", r.stdout)
            self.assertIn(f"{self.RLSU}: not run", r.stdout)
            self.assertIn(f"{VoiceStep.STEP}: not run", r.stdout)
            self.assertNotIn("rlsu ", calls)
            self.assertNotIn("voice ", calls)
            self.assertEqual(calls[-4:], self.OFF)

    def test_a_failed_rlsu_step_stops_before_voice(self):
        r, calls = self.run_(RLSU_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls, ["standing ", "rlsu "] + self.OFF)
        self.assertIn(f"{VoiceStep.STEP}: not run", r.stdout)

    def test_a_failed_voice_step_comes_after_both(self):
        r, calls = self.run_(VOICE_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls, ["standing ", "rlsu ", "voice "] + self.OFF)
        self.assertIn(f"{self.STANDING}: exit 0", r.stdout)
        self.assertIn(f"{self.RLSU}: exit 0", r.stdout)

    def test_grants_that_do_not_go_off_fail_the_run(self):
        r, _ = self.run_(GRANTS_OFF_RC="2")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("STANDING GRANTS MAY STILL BE ON at har", r.stdout)
        self.assertIn("Standing grants off on both stations: exit 1", r.stdout)

    def core(self, left):
        """A fake core for the grants' off script: standing_off answers off; status then reads `left` standing."""
        import socketserver
        self.asked = []
        test = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                req = json.loads(self.rfile.readline())
                test.asked.append(req.get("mode") or req["cmd"])
                if req["cmd"] == "standing_off":
                    rep = {"ok": True, "on": False, "mode": req["mode"]}
                elif req["cmd"] == "emcon":   # the run's end: EMCON off first
                    rep = {"ok": True, "emcon": False}
                elif req["cmd"] == "status":
                    rep = {"ok": True, "emcon": False, "keying": {"standing": left}}
                else:  # the ALE off script's steps read
                    rep = {"ok": True, "steps": {"ale_answer": {"ok": False, "applies": True}}}
                self.wfile.write(json.dumps(rep).encode() + b"\n")
        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_the_off_script_turns_each_mode_off_and_reads_status_back(self):
        port = self.core([])
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("har: standing grants OFF (machine mode, auto-QSL, routing)", r.stdout)
        grants = [x for x in self.asked if x in ("machine", "auto_qsl", "routing", "status")]
        self.assertEqual(grants, ["status"] * 2 + ["machine", "auto_qsl", "routing", "status"] * 2,
                         "EMCON off read back on both, then each mode off and status on both")

    def test_a_mode_still_on_after_the_off_script_fails(self):
        port = self.core(["auto_qsl"])
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("gangleri: standing grants still on after standing_off: auto_qsl", r.stdout)

    def test_the_steps_ask_nothing(self):
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        for fn in ("leg_step", "grants_off", "ale_off_all"):
            body = menu[menu.index(f"\n{fn}() {{"):]
            body = body[:body.index("\n}\n")]
            self.assertNotRegex(body, r"(^|[\s;&|(])read -", f"{fn} reads nothing from a person")
        body = menu[menu.index("\nleg_step() {"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("har_dummy", body)
        self.assertIn("busy", body)




class EmconStep(Menu):
    """Stage 5's EMCON step (Alex, 2026-12-04: "EMCON on revokes every grant, checked by a step of choice 6"):
    tools/emcon_leg.py runs after stage 5's station step and before the RLSU step; its exit is its step line, an exit 2
    is refused with its reason; and EMCON goes off on both stations at the run's end, pass or fail."""

    STEP = "Stage 5 EMCON revokes every grant, both stations (SETTINGS e)"
    EMCON_OFF = ["ssh gangleri python3 -I - emcon 4100", "ssh har python3 -I - emcon 4100"]

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("standing", "emcon", "rlsu", "voice")) or ln.endswith(" emcon 4100")]
        return r, calls

    def test_the_step_runs_after_stage_5_and_before_rlsu_then_emcon_goes_off(self):
        r, calls = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, ["standing ", "emcon ", "rlsu ", "voice "] + self.EMCON_OFF)
        self.assertIn(f"{self.STEP}: exit 0", r.stdout)
        self.assertIn("EMCON off on both stations: exit 0", r.stdout)

    def test_a_failed_step_stops_before_rlsu_and_emcon_still_goes_off(self):
        for code in ("1", "3"):
            open(self.env["CALLS"], "w").close()
            r, calls = self.run_(EMCON_RC=code)
            self.assertEqual(r.returncode, int(code), r.stdout)
            self.assertEqual(calls, ["standing ", "emcon "] + self.EMCON_OFF)
            self.assertIn(f"{self.STEP}: exit {code}", r.stdout)
            self.assertIn(f"{StationSteps.RLSU}: not run", r.stdout)

    def test_a_refusal_names_its_reason(self):
        why = "har: EMCON is on already: the grants cannot be given to be revoked"
        r, _ = self.run_(EMCON_RC="2", EMCON_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(f"{self.STEP}: refused (exit 2): {why}", r.stdout)

    def test_a_failed_standing_step_skips_it_and_emcon_still_goes_off(self):
        r, calls = self.run_(STANDING_RC="1")
        self.assertEqual(calls, ["standing "] + self.EMCON_OFF)
        self.assertIn(f"{self.STEP}: not run", r.stdout)

    def test_emcon_that_does_not_go_off_fails_the_run(self):
        r, _ = self.run_(EMCON_OFF_RC="2")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("EMCON MAY STILL BE ON at gangleri", r.stdout)
        self.assertIn("EMCON off on both stations: exit 1", r.stdout)

    def test_emcon_goes_off_from_the_trap_on_a_signal(self):
        r, calls = self.run_(LEG_KILL="1", LEG_RC="1")
        self.assertEqual(r.returncode, 130, r.stdout + r.stderr)
        self.assertEqual(calls, self.EMCON_OFF, "off once, from the trap")

    def core(self, emcon_after):
        """A fake core for the EMCON off script: emcon N answers ok; status then reads emcon `emcon_after`."""
        import socketserver
        self.asked = []
        test = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                req = json.loads(self.rfile.readline())
                test.asked.append(f"{req['cmd']} {req.get('on') or req.get('mode') or ''}".strip())
                if req["cmd"] == "emcon":
                    rep = {"ok": True, "emcon": emcon_after}
                elif req["cmd"] == "status":
                    rep = {"ok": True, "emcon": emcon_after, "keying": {"standing": []}}
                elif req["cmd"] == "standing_off":
                    rep = {"ok": True, "on": False}
                else:
                    rep = {"ok": True, "steps": {"ale_answer": {"ok": False, "applies": True}}}
                self.wfile.write(json.dumps(rep).encode() + b"\n")
        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_the_off_script_sends_emcon_n_and_reads_status_back(self):
        port = self.core(False)
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("gangleri: EMCON OFF", r.stdout)
        self.assertEqual(self.asked[:4], ["emcon N", "status"] * 2)

    def test_emcon_still_on_after_the_off_script_fails(self):
        port = self.core(True)
        r, _ = self.run_(FAKE_CORE_PORT=str(port))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("har: EMCON still on after emcon N", r.stdout)

    def test_choice_9_turns_emcon_off_too_and_says_so(self):
        """Choice 9 ends through the same path as choice 6: EMCON, ALE answers and the standing grants off on both."""
        r, calls = self.menu("9")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.env["CALLS"]) as f:
            ends = [ln for ln in f.read().splitlines() if ln.endswith((" emcon 4100", " off 4100", " grants 4100"))]
        self.assertEqual(ends, self.EMCON_OFF + ["ssh gangleri python3 -I - off 4100", "ssh har python3 -I - off 4100",
                                                "ssh gangleri python3 -I - grants 4100", "ssh har python3 -I - grants 4100"])
        steps = r.stdout[r.stdout.index("== steps"):].splitlines()[1:5]
        self.assertEqual(steps, ["ALE leg: exit 0", "EMCON off on both stations: exit 0",
                                 "ALE answers off on both stations: exit 0", "Standing grants off on both stations: exit 0"])
        menu = subprocess.run(["bash", os.path.join(self.repo, "scripts", "test-menu.sh")], input="q\n", env=self.env,
                              capture_output=True, text=True, timeout=10).stdout
        self.assertIn("then EMCON, ALE answers and standing grants\n     off on both stations, pass or fail", menu)

    def test_the_step_and_the_off_script_ask_nothing(self):
        with open(os.path.join(ROOT, "scripts", "test-menu.sh")) as f:
            menu = f.read()
        for fn in ("c_emcon", "emcon_off"):
            body = menu[menu.index(f"\n{fn}() {{"):]
            body = body[:body.index("\n}\n")]
            self.assertNotRegex(body, r"(^|[\s;&|(])read -", f"{fn} reads nothing from a person")


class TxPathSteps(Menu):
    """Choice 6's transmit-path steps, after the voice step: gale-key refuses an order not from the station controller
    (tools/key_order_leg.py), then the bench key, PTT line and first on-air step (tools/air_steps_leg.py). Each exit is
    its step line, a refusal names its reason, a failure stops the run there, and the end steps still run."""

    KEY_ORDER = "gale-key refuses an order not from the station controller, both stations (keys nothing)"
    AIR_STEPS = "Bench key, PTT line and first on-air step into the dummy load (Step 0 service)"
    ENDS = ("ssh gangleri python3 -I - emcon 4100", "ssh har python3 -I - emcon 4100")

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("voice", "key_order", "air_steps")) or ln.endswith(self.ENDS)]
        steps = [ln for ln in r.stdout[r.stdout.rindex("== steps\n") + 9:].splitlines()
                 if not ln.startswith(("choice 6:", LQA_STEP + ":"))]
        return r, calls, steps

    def test_both_run_after_the_voice_step_and_are_listed(self):
        r, calls, steps = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, ["voice ", "key_order ", "air_steps ", *self.ENDS])
        self.assertEqual(steps[-2:], [f"{self.KEY_ORDER}: exit 0", f"{self.AIR_STEPS}: exit 0"])

    def test_a_failed_order_step_stops_before_the_air_steps_and_the_ends_still_run(self):
        for code in ("1", "3"):
            open(self.env["CALLS"], "w").close()
            r, calls, steps = self.run_(KEY_ORDER_RC=code)
            self.assertEqual(r.returncode, int(code), r.stdout)
            self.assertEqual(calls, ["voice ", "key_order ", *self.ENDS])
            self.assertEqual(steps[-2:], [f"{self.KEY_ORDER}: exit {code}", f"{self.AIR_STEPS}: not run"])

    def test_the_air_steps_exit_is_the_run_s_and_a_refusal_names_its_reason(self):
        r, _, steps = self.run_(AIR_STEPS_RC="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(steps[-1], f"{self.AIR_STEPS}: exit 1")
        why = "the opted-in Step 0 service is not amateur: the air stays amateur only, so nothing is keyed"
        r, _, steps = self.run_(AIR_STEPS_RC="2", AIR_STEPS_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(steps[-1], f"{self.AIR_STEPS}: refused (exit 2): {why}")

    def test_an_earlier_failure_runs_neither(self):
        r, calls, steps = self.run_(VOICE_RC="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(calls, ["voice ", *self.ENDS])
        self.assertEqual(steps[-2:], [f"{self.KEY_ORDER}: not run", f"{self.AIR_STEPS}: not run"])

    def test_har_s_dummy_load_not_confirmed_refuses_the_steps_and_keys_nothing(self):
        r, calls, steps = self.run_(HAR_DUMMY="none")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertNotIn("key_order ", calls)
        self.assertNotIn("air_steps ", calls)


class UnattendedSteps(Menu):
    """Choice 6's unattended steps, after the voice step and before the transmit-path steps: services leave and rejoin
    the scan (tools/scan_services_leg.py), LQA by service (tools/lqa_service_leg.py), word rows carry the channel label
    (tools/word_label_leg.py), payload modes both ways (tools/payload_modes_leg.py). Each exit is its step line, a
    refusal names its reason, a failure stops the run there, and the end steps still run."""

    STEPS = {"scan_services": "Services leave and rejoin the scan, each station with a scanner (keys nothing)",
             "word_label": "Received ALE word rows carry their channel's label, both stations (read only)",
             "payload_modes": "Payload modes both directions, decoded and content checked (Step 0 service, into the dummy loads)"}
    ENDS = ("ssh gangleri python3 -I - emcon 4100", "ssh har python3 -I - emcon 4100")

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("voice", *UNATTENDED, "key_order")) or ln.endswith(self.ENDS)]
        listed = r.stdout[r.stdout.rindex("== steps\n") + 9:].splitlines()
        steps = {n: next((ln[len(t) + 2:] for ln in listed if ln.startswith(t + ": ")), None) for n, t in self.STEPS.items()}
        return r, calls, steps

    def test_each_runs_after_the_voice_step_in_order_and_is_listed(self):
        r, calls, steps = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, [CLEANUP, "voice ", *(f"{n} " for n in UNATTENDED), "key_order ", *self.ENDS])
        self.assertEqual(steps, {n: "exit 0" for n in UNATTENDED})

    def test_a_failed_step_stops_the_run_there_and_the_ends_still_run(self):
        for n, name in enumerate(UNATTENDED):
            open(self.env["CALLS"], "w").close()
            r, calls, steps = self.run_(**{f"{name.upper()}_RC": "1"})
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertEqual(calls, [CLEANUP, "voice ", *(f"{x} " for x in UNATTENDED[:n + 1]), *self.ENDS])
            self.assertEqual(steps[name], "exit 1")
            for later in UNATTENDED[n + 1:]:
                self.assertEqual(steps[later], "not run")
            self.assertIn("gale-key refuses an order not from the station controller, both stations (keys nothing): "
                          "not run", r.stdout)

    def test_a_refusal_names_its_reason(self):
        why = "the two stations opt in different services for Step 0"
        r, _, steps = self.run_(PAYLOAD_MODES_RC="2", PAYLOAD_MODES_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(steps["payload_modes"], f"refused (exit 2): {why}")

    def test_an_earlier_failure_runs_none(self):
        r, calls, steps = self.run_(VOICE_RC="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(calls, [CLEANUP, "voice ", *self.ENDS])
        self.assertEqual(steps, {n: "not run" for n in UNATTENDED})

    def test_the_scan_cleanup_runs_first_and_a_failure_stops_the_run_before_the_deploys(self):
        r, calls = self.menu()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls[0], CLEANUP)
        self.assertIn("Test service left by an earlier scan step taken out, each station (first; keys nothing): exit 0",
                      r.stdout)
        open(self.env["CALLS"], "w").close()
        r, calls = self.menu(SCAN_CLEANUP_RC="1", SCAN_CLEANUP_OUT="FAIL gangleri: test service q not cleanly removed")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(calls, [CLEANUP])
        self.assertIn("FAIL gangleri: test service q not cleanly removed", r.stdout)
        self.assertIn("Test service left by an earlier scan step taken out, each station (first; keys nothing): exit 1",
                      r.stdout)
        self.assertIn("--fresh gangleri (deploy, T2 on gangleri): not run", r.stdout)
        self.assertIn(f"{self.STEPS['scan_services']}: not run", r.stdout)

    def test_har_s_dummy_load_not_confirmed_refuses_and_keys_nothing(self):
        r, calls, _ = self.run_(HAR_DUMMY="none")
        self.assertEqual(r.returncode, 2, r.stdout)
        for n in UNATTENDED:
            self.assertNotIn(f"{n} ", calls)



class LqaStepLast(Menu):
    """Choice 6's LQA step runs last, after the transmit-path steps (Tyr, 2026-12-08: the other new steps get their run
    even when it fails): its exit is its step line and the run's, a refusal names its reason, an earlier failure runs
    it not, and the end steps still run."""

    ENDS = ("ssh gangleri python3 -I - emcon 4100", "ssh har python3 -I - emcon 4100")

    def run_(self, **env):
        r, _ = self.menu("6", **env)
        with open(self.env["CALLS"]) as f:
            calls = [ln for ln in f.read().splitlines()
                     if ln.startswith(("air_steps", LQA, *UNATTENDED)) or ln.endswith(self.ENDS)]
        listed = r.stdout[r.stdout.rindex("== steps\n") + 9:].splitlines()
        step = next((ln[len(LQA_STEP) + 2:] for ln in listed if ln.startswith(LQA_STEP + ": ")), None)
        return r, calls, step, listed

    def test_it_runs_after_the_air_steps_and_is_listed_last(self):
        r, calls, step, listed = self.run_()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, [CLEANUP, *(f"{n} " for n in UNATTENDED), "air_steps ", f"{LQA} ", *self.ENDS])
        self.assertEqual(step, "exit 0")
        steps = [ln for ln in listed if not ln.startswith("choice 6:")]
        self.assertTrue(steps[-1].startswith(LQA_STEP + ": "), steps[-1])

    def test_its_failure_is_the_run_s_and_the_ends_still_run(self):
        r, calls, step, _ = self.run_(LQA_SERVICE_RC="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(calls[-3:], [f"{LQA} ", *self.ENDS])
        self.assertEqual(step, "exit 1")
        why = "no station's core lists a service other than the run's"
        r, _, step, _ = self.run_(LQA_SERVICE_RC="2", LQA_SERVICE_OUT=f"refused: {why}")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(step, f"refused (exit 2): {why}")

    def test_a_failed_air_step_or_word_label_step_runs_it_not(self):
        for env in ({"AIR_STEPS_RC": "1"}, {"WORD_LABEL_RC": "1"}):
            open(self.env["CALLS"], "w").close()
            r, calls, step, _ = self.run_(**env)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertNotIn(f"{LQA} ", calls)
            self.assertEqual(step, "not run")


if __name__ == "__main__":
    unittest.main()
