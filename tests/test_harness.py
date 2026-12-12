"""tools/harness.py and its manifest, tools/harness_targets.json (docs/harness.md).

  python3 -I tests/test_harness.py

The manifest against what it names: every T0 check is a target, every tests/test_*.py is run by T0 or by exactly
one unit target, every T1 flag is one agent_walk takes, the station targets are scripts/test-menu.sh's steps in
choice 6's order, no target needs one that does not exist or needs itself. Then the runner with every command faked:
alone and chained plans, the path map, PASS/FAIL/HARNESS/REFUSED/NOT RUN, one rerun on a harness fault and a stop on
the second, the exit code, and the test slot held once for the whole run. No station, no build, no test is run.
"""
import contextlib
import contextlib
import glob
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import signal
import subprocess
import sys
import threading
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import agent_walk  # noqa: E402
import harness  # noqa: E402
import prekey_check  # noqa: E402

MENU = os.path.join(ROOT, 'scripts', 'test-menu.sh')


def menu_list(name):
    text = open(MENU).read()
    mt = re.search(name + r'="([^"]*)"', text)
    return mt.group(1).split()


class Manifest(unittest.TestCase):
    def setUp(self):
        self.m = harness.load()

    def test_targets_are_well_formed(self):
        kinds = {'unit', 't0', 't1', 'station', 'tier'}
        ids = [t['id'] for t in self.m['targets']]
        self.assertEqual(len(ids), len(set(ids)), 'a target id twice')
        for t in self.m['targets']:
            self.assertIn(t['kind'], kinds, t['id'])
            for n in t['needs']:
                self.assertIn(n, self.m['by_id'], f'{t["id"]} needs {n}, no such target')
            harness.expand(self.m, [t['id']], chain=True)       # raises on a needs loop

    def test_names_are_one_namespace_and_resolve(self):
        names = harness.names(self.m)
        self.assertEqual(len(names), len(set(names)), 'a component or system shares a target\'s name')
        for group in ('components', 'systems'):
            for name, members in self.m[group].items():
                self.assertTrue(members, name)
                for x in members:
                    harness.leaves_of(self.m, x)

    def test_every_t0_check_is_a_target(self):
        t0 = {t['run'] for t in self.m['targets'] if t['kind'] == 't0'}
        self.assertEqual(t0, set(agent_walk.t0_ids()))

    def test_every_test_file_runs_once(self):
        in_t0 = set()
        for _, cmd, _ in agent_walk.T0_CHECKS:
            in_t0 |= {a for a in cmd if re.fullmatch(r'tests/test_\w+\.py', a)}
        in_t0 |= {a for a in agent_walk.UI_AUDIT_TESTS if a.startswith('tests/')}
        unit = [f for t in self.m['targets'] if t['kind'] == 'unit' for f in t['run']]
        in_t0 |= {f for t in self.m['targets'] if t['kind'] == 't1' for f in t.get('files', [])}   # T1's own cases
        for f in unit:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, f)), f'{f} is in the manifest, not on disk')
        self.assertEqual(len(unit), len(set(unit)), 'a test file in two unit targets')
        on_disk = {os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, 'tests', 'test_*.py'))}
        # T0 runs only part of these two; the unit targets run them whole.
        partial = {'tests/test_gale_key.py', 'tests/test_gale_rx.py'}
        self.assertEqual(sorted(on_disk - in_t0 - set(unit)), [], 'test files no target runs')
        self.assertEqual(sorted((in_t0 - partial) & set(unit)), [], 'test files T0 and a unit target both run')

    def test_t1_flags_are_agent_walks(self):
        src = open(os.path.join(ROOT, 'tools', 'agent_walk.py')).read()
        for t in self.m['targets']:
            if t['kind'] == 't1':
                self.assertIn(f"a == '{t['run']}' and tier == 't1'", src, t['id'])

    def test_station_targets_are_the_menus_steps_in_choice6_order(self):
        steps = menu_list('STEP_NAMES')
        station = [t['run'] for t in self.m['targets'] if t['kind'] == 'station']
        self.assertEqual(station, steps)
        self.assertEqual(self.m['systems']['choice6'], ['st:' + s for s in steps])
        for s in menu_list('STEP_SETUP'):
            self.assertIn('st:' + s, self.m['by_id'])

    def test_every_target_is_in_a_component_or_is_a_tier(self):
        grouped = {x for v in self.m['components'].values() for x in v}
        for t in self.m['targets']:
            if t['kind'] != 'tier':
                self.assertIn(t['id'], grouped, t['id'])


class Plans(unittest.TestCase):
    def setUp(self):
        self.m = harness.load()

    def test_alone_runs_only_the_name(self):
        self.assertEqual(harness.expand(self.m, ['st:ale']), ['st:ale'])

    def test_chain_puts_needs_first_once(self):
        plan = harness.expand(self.m, ['st:word-label', 'st:lqa-service'], chain=True)
        self.assertEqual(plan, ['st:prekey', 'st:scan-cleanup', 'st:fresh-gangleri', 'st:fresh-har', 'st:t2-both', 'st:frontend',
                                'st:t3', 'st:ale', 'st:word-label', 'st:lqa-service'])

    def test_component_and_system(self):
        self.assertIn('unit:ale', harness.expand(self.m, ['ale']))
        self.assertEqual(harness.expand(self.m, ['roundtrip']), ['t0:build', 't1:pair', 't1:stand'])

    def test_unknown_name(self):
        with self.assertRaises(harness.UsageError):
            harness.expand(self.m, ['nothing'])

    def test_station_targets_need_stations(self):
        out = []
        self.assertEqual(harness.main(['run', 'st:ale'], out=out.append), 2)
        self.assertIn('--stations', out[-1])
        self.assertEqual(harness.main(['run', 'choice6'], out=out.append), 2)
        out = []
        self.assertEqual(harness.main(['plan', 'emcon'], out=out.append), 0)
        self.assertEqual(out, ['station targets left for the stations (--stations): st:emcon', 'unit:emcon',
                               't1:emcon'])

    def test_batches_join_t0_parts_and_station_steps(self):
        b = harness.batches(self.m, ['t0:types', 't0:build', 'unit:ale', 't1:pair', 't1:stand', 'st:ale',
                                     'st:standing'])
        self.assertEqual(b, [('t0', ['t0:types', 't0:build']), ('unit', ['unit:ale']), ('t1', ['t1:pair']),
                             ('t1', ['t1:stand']), ('station', ['st:ale', 'st:standing'])])


class PathMap(unittest.TestCase):
    def setUp(self):
        self.m = harness.load()

    def test_a_module_maps_to_its_tests(self):
        picked, unmapped = harness.select(self.m, ['tools/gale_key.py'])
        self.assertEqual(unmapped, [])
        self.assertIn('t0:key-path', picked)
        self.assertIn('unit:keying', picked)
        self.assertNotIn('t0', picked)

    def test_a_test_file_maps_to_its_target(self):
        picked, _ = harness.select(self.m, ['tests/test_s5066_arq.py'])
        self.assertEqual(picked, ['unit:5066'])

    def test_unmapped_runs_everything(self):
        picked, unmapped = harness.select(self.m, ['tools/gale_key.py', 'tools/new_unmapped.py'])
        self.assertEqual(unmapped, ['tools/new_unmapped.py'])
        self.assertEqual(picked, ['t0', 't1'])
        picked, _ = harness.select(self.m, ['tools/new_unmapped.py'], stations=True)
        self.assertEqual(picked, ['t0', 't1'] + self.m['systems']['choice6'])

    def test_the_runners_run_everything_on_purpose(self):
        for path in ('tools/harness.py', 'tools/agent_walk.py', 'tools/t1_inputs.py', 'tools/test_slot.py', 'scripts/test-menu.sh'):
            self.assertEqual(harness.select(self.m, [path]), (['t0', 't1'], []), path)
        out = []
        self.assertEqual(harness.main(['select', '--paths', 'tools/test_slot.py'], out=out.append), 0)
        self.assertEqual(out, ['run_everything: tools/test_slot.py (runs everything)', 't0', 't1'])

    def test_run_everything_glob_wins_over_a_target(self):
        self.m['run_everything'] = ['tools/gale_*.py']
        self.assertEqual(harness.select(self.m, ['tools/gale_key.py']), (['t0', 't1'], []))
        picked, unmapped = harness.select(self.m, ['tools/gale_key.py', 'tools/new_unmapped.py'], stations=True)
        self.assertEqual(picked, ['t0', 't1'] + self.m['systems']['choice6'])
        self.assertEqual(unmapped, ['tools/new_unmapped.py'])

    def test_path_map_check_accepts_covered_tracked_paths(self):
        tracked = b'tools/gale_key.py\0tests/test_harness.py\0README.md\0tools/test_slot.py\0'
        out = []
        with mock.patch.object(harness.subprocess, 'check_output', return_value=tracked) as git:
            self.assertEqual(harness.main(['check-path-map'], out=out.append), 0)
        git.assert_called_once_with(['git', 'ls-files', '-z'], cwd=harness.REPO)
        self.assertEqual(out, [])

    def test_path_map_check_lists_every_gap_including_broad_only_paths(self):
        tracked = b'tools/new_unmapped.py\0new file.cpp\0tools/gale_key.py\0'
        out = []
        with mock.patch.object(harness.subprocess, 'check_output', return_value=tracked):
            self.assertEqual(harness.main(['check-path-map'], out=out.append), 1)
        self.assertEqual(out, ['unmapped: tools/new_unmapped.py', 'unmapped: new file.cpp'])

    def test_stand_program_and_import_need_t1_even_with_unit_coverage(self):
        files = {
            'tests/rt_stand.py': 'units.start("fake", [sys.executable, "-I", os.path.join(TOOLS, "fake.py")])',
            'tools/fake.py': 'from helper import thing',
            'tools/helper.py': 'import fake',
        }
        self.m['by_id']['unit:5066']['paths'].extend(['tools/fake.py', 'tools/helper.py'])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(harness, 'REPO', tmp), \
                mock.patch.object(harness.subprocess, 'check_output', return_value='\0'.join(files).encode()):
            for name, source in files.items():
                path = Path(tmp, name)
                path.parent.mkdir(exist_ok=True)
                path.write_text(source)
            out = []
            self.assertEqual(harness.check_path_map(self.m, out.append), 1)
            self.assertEqual(out, ['unmapped in t1: tools/fake.py', 'unmapped in t1: tools/helper.py'])
            self.m['by_id']['t1:stand']['paths'].append('tools/fake.py')
            self.m['run_everything'].append('tools/helper.py')
            self.assertEqual(harness.check_path_map(self.m), 0)

    def test_t1_follows_walk_helpers_without_t0_commands(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(harness, 'REPO', tmp):
            Path(tmp, 'tools').mkdir()
            Path(tmp, 'tools/agent_walk.py').write_text(
                'T0_CHECKS = ["tools/other.py"]\n'
                'def run_t1(): phase()\n'
                'def phase():\n'
                '    import helper as h\n'
                '    subprocess.run(["python3", "tools/case.py"])\n'
                'def run_t2(): import other\n')
            for name in ('helper', 'case', 'other'):
                Path(tmp, 'tools', name + '.py').touch()
            tracked = {'tools/agent_walk.py', 'tools/helper.py', 'tools/case.py', 'tools/other.py'}
            self.assertEqual(harness.t1_sources(tracked), tracked - {'tools/other.py'})

    def test_arq_stand_and_whole_t1_selection(self):
        picked, gaps = harness.select(self.m, ['tools/arq_ctl.py'])
        self.assertFalse(gaps)
        self.assertIn('unit:5066', picked)
        self.assertIn('t0:path-map', picked)
        self.assertIn('t0:path-map', harness.select(self.m, ['tests/rt_stand.py'])[0])
        self.assertEqual([t for t in picked if t.startswith('t1')], ['t1:appa-tx', 't1:stand'])
        picked, gaps = harness.select(self.m, ['tools/arq_ctl.py', 'tools/ale_leg.py'])
        self.assertFalse(gaps)
        self.assertEqual([t for t in picked if t.startswith('t1')], ['t1'])

    def test_no_tests_paths_run_nothing(self):
        self.assertEqual(harness.select(self.m, ['PROGRESS.md', 'plans/x.md']), ([], []))
        # The SimpleCase review cites ROADMAP lines, so a ROADMAP change runs its checks (2026-12-11).
        self.assertIn('t0:ui-audit-tools-ui-audit-simplecase-py-check', harness.select(self.m, ['ROADMAP.md'])[0])
        # docs/: only the STE check (broad) reads them.
        self.assertEqual(harness.select(self.m, ['docs/briefs/x.md']), (['t0:ste-check-warnings-only'], []))

    def test_mapped_wins_over_no_tests(self):
        picked, _ = harness.select(self.m, ['docs/ui-review/keymap.md'])
        self.assertIn('t0:ui-audit-tests', picked)

    def test_globs(self):
        self.assertTrue(harness.glob_re('apps/gale-web/**').match('apps/gale-web/src/a/b.ts'))
        self.assertTrue(harness.glob_re('src/s5066_*').match('src/s5066_arq.h'))
        self.assertFalse(harness.glob_re('tools/*.py').match('tools/ui_audit/x.py'))

    def test_select_leaves_station_targets_out(self):
        out = []
        self.assertEqual(harness.main(['select', '--paths', 'tools/gale_key.py'], out=out.append), 0)
        self.assertIn('st:key-order', ' '.join(x for x in out if x.startswith('station targets left')))
        self.assertNotIn('st:key-order', [x for x in out if not x.startswith('station')])


class FakeRunner(harness.Runner):
    """Every command answered from a script: a list of (rc, text) per command kind, in call order."""

    def __init__(self, m, script, t0_steps=None, summary=None):
        super().__init__(m, 'worker', out=lambda *_: None, env={})
        self.script, self.calls, self.t0_steps, self.summary = script, [], t0_steps or {}, summary

    def call(self, cmd, timeout=None, cwd=harness.REPO):
        self.calls.append(cmd)
        if cmd[0] == 'bash':
            key = 'station'
        elif 'agent_walk.py' in cmd[2]:
            key = cmd[3] + (' ' + cmd[6] if len(cmd) > 6 else '')
        else:
            key = cmd[2]
        if key.startswith('t0 --only') or key == 't0 --only':
            ids = cmd[7].split(',')
            steps = [{'label': lbl, 'result': self.t0_steps.get(i, 'pass'), 'seconds': 1, 'evidence': ['log: x']}
                     for i, lbl in self.labels(ids)]
            with open(self.summary, 'w') as f:
                json.dump({'phases': [{'steps': steps}]}, f)
            return (1 if 'fail' in [s['result'] for s in steps] else 0), '', 1.0
        queue = self.script.get(key) or self.script.get('*') or [(0, '')]
        rc, text = queue.pop(0) if len(queue) > 1 else queue[0]
        return rc, text, 1.0

    def unit_files(self, files):
        return {(tid, f): self.call([sys.executable, '-I', f], timeout=harness.UNIT_TIMEOUT)
                for tid, f in files}

    @staticmethod
    def labels(ids):
        labels = [lbl for lbl, _, _ in agent_walk.T0_CHECKS] + [agent_walk.T0_E2E]
        by = {agent_walk.t0_check_id(lbl): lbl for lbl in labels}
        return [(i, by[i]) for i in ids]


class Running(unittest.TestCase):
    def setUp(self):
        self.m = harness.load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.summary = os.path.join(self.tmp.name, 't0-only.json')
        patches = [mock.patch.object(harness, 'T0_ONLY_SUMMARY', self.summary),
                   mock.patch.object(harness, 'SUMMARY_DIR', os.path.join(self.tmp.name, 'harness'))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def go(self, plan, script=None, t0_steps=None):
        r = FakeRunner(self.m, script or {}, t0_steps, self.summary)
        held = []

        @contextlib.contextmanager
        def acquire(kind, label, out=print):
            held.append((kind, label))
            yield 99
        with mock.patch.object(harness.test_slot, 'acquire', acquire):
            rc = harness.do_run(self.m, plan, plan, 'worker', out=lambda *_: None, runner=r)
        with open(os.path.join(harness.SUMMARY_DIR, 'last.json')) as f:
            res = {x['target']: x['result'] for x in json.load(f)['targets']}
        return rc, res, r, held

    def test_t0_parts_run_as_one_call_and_report_each(self):
        rc, res, r, held = self.go(['t0:types', 't0:build'], t0_steps={'build': 'fail'})
        self.assertEqual(rc, 1)
        self.assertEqual(res, {'t0:types': 'PASS', 't0:build': 'FAIL'})
        self.assertEqual(len(r.calls), 1)
        self.assertEqual(r.calls[0][3:8], ['t0', '--slot', 'worker', '--only', 'types,build'])
        self.assertEqual(len(held), 1)
        self.assertEqual(r.env[harness.test_slot.SLOT_FD], '99')
        self.assertEqual(r.fds, (99,))

    def test_station_targets_take_no_slot(self):
        """Alex, 2026-12-11: station legs take only the station lock (test-menu.sh steps), never the test slot."""
        rc, res, r, held = self.go(['st:voice'])
        self.assertEqual(held, [])

    def test_unit_targets_take_no_slot(self):
        rc, res, r, held = self.go(['unit:emcon'])
        self.assertEqual((rc, res, held), (0, {'unit:emcon': 'PASS'}, []))

    def test_t1_exit_codes(self):
        for code, want, rc_want in ((0, 'PASS', 0), (1, 'FAIL', 1), (2, 'REFUSED', 2)):
            rc, res, _, _ = self.go(['t1:pair'], {'t1 --pair': [(code, 'x')]})
            self.assertEqual((rc, res['t1:pair']), (rc_want, want))

    def test_harness_fault_runs_once_more(self):
        rc, res, r, _ = self.go(['t1:pair', 't1:stand'], {'t1 --pair': [(3, 'driver'), (0, '')]})
        self.assertEqual((rc, res), (0, {'t1:pair': 'PASS', 't1:stand': 'PASS'}))
        self.assertEqual(len(r.calls), 3)

    def test_second_harness_fault_stops_the_run(self):
        rc, res, r, _ = self.go(['t1:pair', 't1:stand'], {'t1 --pair': [(3, 'driver')]})
        self.assertEqual((rc, res), (5, {'t1:pair': 'HARNESS', 't1:stand': 'NOT RUN'}))
        self.assertEqual(len(r.calls), 2)

    def test_a_failed_need_holds_its_dependents(self):
        text = '== steps (name: exit code, or - when not run: outcome)\nprekey: 0: exit 0\nscan-cleanup: 1: FAIL x\n'
        plan = harness.expand(self.m, ['st:fresh-gangleri'], chain=True)
        rc, res, _, _ = self.go(plan, {'station': [(1, text)]})
        self.assertEqual(rc, 1)
        self.assertEqual(res, {'st:prekey': 'PASS', 'st:scan-cleanup': 'FAIL', 'st:fresh-gangleri': 'NOT RUN'})
        # A station that fails the pre-key check (#228) stops the run before scan cleanup or any setup.
        text = '== steps (name: exit code, or - when not run: outcome)\nprekey: 1: exit 1\n'
        rc, res, _, _ = self.go(plan, {'station': [(1, text)]})
        self.assertEqual(rc, 1)
        self.assertEqual(res, {'st:prekey': 'FAIL', 'st:scan-cleanup': 'NOT RUN', 'st:fresh-gangleri': 'NOT RUN'})
        # Apart, as two runs would be: the need's failure holds the next one without calling the stations.
        r = FakeRunner(self.m, {'station': [(1, text)]}, summary=self.summary)
        got = r.run(['st:scan-cleanup', 'unit:emcon', 'st:fresh-gangleri'])
        self.assertEqual(got['st:fresh-gangleri'][0], 'NOT RUN')
        self.assertEqual(sum(1 for c in r.calls if c[0] == 'bash'), 1)

    def test_station_steps_parse(self):
        text = ('== step ale\n...\n== harness faults (x)\nnone\n== steps (name: exit code, or - when not run: '
                'outcome)\nale: 0: PASS ale\nword-label: 0: not run: it reads this run\'s ALE call\nstanding: 5: '
                'HARNESS\nemcon: -: not run\nEMCON off on both stations: yes\n')
        got = harness.parse_steps(text)
        self.assertEqual(sorted(got), ['ale', 'emcon', 'standing', 'word-label'])
        rc, res, _, _ = self.go(['st:ale', 'st:word-label'], {'station': [(0, text)]})
        self.assertEqual(res, {'st:ale': 'PASS', 'st:word-label': 'NOT RUN'})
        self.assertEqual(rc, 2)

    def test_refused_station_run(self):
        rc, res, _, _ = self.go(['st:ale'], {'station': [(2, 'refused: Gangleri busy; nothing was changed')]})
        self.assertEqual((rc, res), (2, {'st:ale': 'REFUSED'}))


class GateReuse(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.results = self.repo / 'local/test-results'
        self.git('init', '-q')
        self.base = self.commit('README.md')
        self.tested = self.commit('tools/test_slot.py')
        for patch in (mock.patch.object(harness, 'REPO', str(self.repo)),
                      mock.patch.object(harness, 'SUMMARY_DIR', str(self.results / 'harness')),
                      mock.patch.object(harness.test_slot, 'acquire'),
                      mock.patch.object(harness.RemoteT1, 'execute', side_effect=AssertionError('cloud run'))):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.org',
                                        *args], cwd=self.repo, text=True).strip()

    def commit(self, name):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
        self.git('add', '--', name)
        self.git('commit', '-qm', name)
        return self.git('rev-parse', 'HEAD')

    def record(self, directory='T1', **fields):
        path = self.results / directory
        path.mkdir(parents=True, exist_ok=True)
        doc = dict(tier='T1', result='pass', tested_commit=self.tested, run_id='original', ended='20261212T010203Z')
        doc.update(fields)
        (path / 'last.json').write_text(json.dumps(doc))

    def gate(self, *args, expected=0, fail_t0=False):
        calls, output = [], []

        def batch(kind, tids):
            calls.extend(tids)
            return {t: ('FAIL' if fail_t0 and t == 't0' else 'PASS', 1, '') for t in tids}

        with mock.patch.object(harness.Runner, 'run_batch', side_effect=batch):
            self.assertEqual(harness.main(['gate', '--base', self.base, *args], out=output.append), expected)
        self.output = output
        return calls

    def test_ui_fix_reuses_only_t1_even_with_remote(self):
        self.record()
        self.record('T0', tier='T0')
        self.commit('docs/ui-review/fix.md')
        self.assertEqual(self.gate('--remote'), ['t0'])
        self.assertTrue(any('PASS' in line and f't1 (0 s): reused from {self.tested} (run original, age ' in line
                            for line in self.output))
        self.assertEqual(self.gate('--no-reuse'), ['t0', 't1'])

    def test_clean_head_can_reuse_both_without_a_slot(self):
        self.record('T0', tier='T0')
        self.record()
        self.assertEqual(self.gate(), [])
        harness.test_slot.acquire.assert_not_called()
        self.assertEqual(sum('reused from' in line for line in self.output), 2)

    def test_dirty_tracked_file_forces_fresh_gate(self):
        self.record()
        (self.repo / 'README.md').write_text('uncommitted')
        self.assertEqual(self.gate(), ['t0', 't1'])

    def test_failed_gate_keeps_original_t1_across_fixes(self):
        self.gate(fail_t0=True, expected=1)
        for name in ('one', 'two'):
            self.commit(f'docs/ui-review/{name}.md')
            self.assertEqual(self.gate('--head', 'HEAD'), ['t0'])
            self.assertTrue(any(f'reused from {self.tested}' in line for line in self.output))

    def test_t1_target_invalidates_pass(self):
        self.record()
        self.commit('tools/station_tables.py')
        self.assertEqual(self.gate(), ['t0', 't1'])

    def test_run_everything_invalidates_both(self):
        self.record()
        self.record('T0', tier='T0')
        self.commit('tools/harness.py')
        self.assertEqual(self.gate(), ['t0', 't1'])

    def test_sibling_with_identical_tree_is_not_an_ancestor(self):
        sibling = self.git('commit-tree', 'HEAD^{tree}', '-p', self.base, '-m', 'sibling')
        self.record(tested_commit=sibling)
        self.assertEqual(self.gate(), ['t0', 't1'])

    def test_pass_before_merge_base_is_ineligible(self):
        self.base = self.commit('docs/ui-review/later.md')
        self.commit('docs/ui-review/fix.md')
        self.record()
        self.assertFalse(harness.reusable_tiers(harness.load(), ['t1'], self.base, self.git('rev-parse', 'HEAD')))

    def test_non_pass_and_partial_results(self):
        for fields in ({'result': 'fail'}, {'result': 'harness'}, {'result': 'passed'}, {'partial': True},
                       {'skip_station_tables': True}, {'tested_commit': None}):
            with self.subTest(fields=fields):
                self.record('harness/remote/t1', **fields)
                self.assertEqual(self.gate(), ['t0', 't1'])
                (self.results / 'harness/last.json').unlink()

    def test_combined_remote_summary(self):
        rows = [{'target': 't1', 'result': 'PASS'}, {'target': 't1:station-tables', 'result': 'PASS'}]
        self.record('harness/remote', targets=rows)
        self.commit('docs/ui-review/fix.md')
        self.assertEqual(self.gate('--remote'), ['t0'])


class Remote(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.calls, self.output = [], []
        self.rc = 0
        self.live = {}
        self.omit_summary = False
        self.on_run = lambda: None
        self.local_call = mock.Mock(return_value=(0, '', 1))
        for patch in (mock.patch.object(harness, 'SUMMARY_DIR', tmp.name),
                      mock.patch.object(harness.Runner, 'call', self.local_call),
                      mock.patch.object(harness.RemoteT1, 'compute', self.compute),
                      mock.patch.object(harness.test_slot, 'clean_commit', return_value='a' * 40),
                      mock.patch.object(harness.subprocess, 'run', side_effect=self.archive),
                      mock.patch.object(harness.test_slot, 'acquire')):
            patch.start()
            self.addCleanup(patch.stop)

    def archive(self, cmd, **kwargs):
        self.assertEqual(cmd[:2], ['git', 'archive'])
        self.calls.append(cmd)

    def compute(self, verb, *args, check=True):
        self.calls.append([verb, *args])
        job = harness.RemoteT1.job.replace(' ', '_')
        text, rc = '', 0
        if verb == 'list':
            text = ''.join(f'{name} 123 c-8\n' for name in self.live)
        elif verb == 'report':
            text = f'ondemand-1 c-8 munin old {job} 0.1 $0.25 stopped\n'
            for name, tag in self.live.items():
                text += f'{name} c-8 munin worker {tag} 0.1 $0.25 running\n'
        elif verb == 'up':
            self.assertNotIn(args[0], self.live)
            self.assertEqual(args[args.index('--job') + 1], harness.RemoteT1.job)
            self.assertEqual(args[args.index('--size') + 1], 'c-8')
            self.assertEqual(args[args.index('--ttl') + 1], '3h')
            self.live[args[0]] = job
        elif verb == 'down':
            self.assertEqual(self.live.pop(args[0]), job)
        elif verb == 'run' and 'agent_walk.py' in args[1]:
            self.on_run()
            rc = self.rc
        elif verb == 'pull' and not self.omit_summary:
            with open(os.path.join(args[2], os.path.basename(args[1])), 'w') as f:
                json.dump({'result': 'fail' if self.rc else 'pass'}, f)
        return subprocess.CompletedProcess(args, rc, text, '')

    def remote(self, *args):
        return harness.main([*(args or ('run', 't1:appa-tx')), '--remote'], out=self.output.append)

    def test_unit_only_stays_local(self):
        with mock.patch.object(harness.Runner, 'run_unit', return_value={'unit:ale': ('PASS', 1, '')}) as unit:
            self.assertEqual(self.remote('run', 'unit:ale'), 0)
        unit.assert_called_once_with(['unit:ale'])
        harness.test_slot.acquire.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_missing_summary_is_a_harness_fault(self):
        self.omit_summary = True
        self.assertEqual(self.remote(), 5)
        self.assertEqual(self.live, {})

    def test_cases_share_one_host_and_no_slot(self):
        self.assertEqual(self.remote('run', 't1:appa-tx', 't1:pair'), 0)
        harness.test_slot.acquire.assert_not_called()
        self.assertEqual(self.live, {})
        self.assertEqual([c[0] for c in self.calls].count('up'), 1)
        self.assertEqual([c[0] for c in self.calls].count('pull'), 4)
        self.assertTrue(any('--appa-tx' in c[-1] for c in self.calls))
        self.assertEqual(self.calls[-1], ['down', 'ondemand-1'])

    def test_failure_and_leftover(self):
        self.live = {'ondemand-1': 'someone_else', 'ondemand-3': harness.RemoteT1.job.replace(' ', '_')}
        self.rc = 1
        self.assertEqual(self.remote(), 1)
        self.assertEqual([c for c in self.calls if c[0] == 'down'],
                         [['down', 'ondemand-3'], ['down', 'ondemand-2']])
        self.assertTrue(any('leftover' in line for line in self.output))
        self.assertEqual(self.live, {'ondemand-1': 'someone_else'})

    def test_interrupts(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            self.on_run = lambda: signal.raise_signal(sig)
            with self.assertRaises(KeyboardInterrupt):
                self.remote()
            self.assertEqual(self.calls[-1], ['down', 'ondemand-1'])
            self.assertEqual(self.live, {})

    def test_interrupted_up_only_deletes_our_host(self):
        for ours in (True, False):
            def interrupted(verb, *args, **kwargs):
                if verb == 'up':
                    self.live[args[0]] = harness.RemoteT1.job.replace(' ', '_') if ours else 'other'
                    raise KeyboardInterrupt
                return self.compute(verb, *args, **kwargs)

            with mock.patch.object(harness.RemoteT1, 'compute', side_effect=interrupted):
                with self.assertRaises(KeyboardInterrupt):
                    self.remote()
            self.assertEqual(self.live, {} if ours else {'ondemand-1': 'other'})

    def test_setup_exception(self):
        with mock.patch.object(harness.RemoteT1, 'prepare', side_effect=OSError('push failed')):
            self.assertEqual(self.remote(), 5)
        self.assertEqual(self.calls[-1], ['down', 'ondemand-1'])

    def test_harness_retries_then_stops(self):
        self.rc = 5
        self.assertEqual(self.remote('run', 't1:pair', 't1:appa-tx'), 5)
        self.assertEqual(sum('--pair' in c[-1] for c in self.calls), 2)
        self.assertFalse(any('--appa-tx' in c[-1] for c in self.calls))
        self.assertEqual(self.live, {})

    def test_station_tables_alone_never_starts_a_host(self):
        self.assertEqual(self.remote('run', 't1:station-tables'), 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.local_call.call_args.args[0][-1], '--station-tables')

    def test_whole_t1_requires_both_parts(self):
        for local_rc, remote_rc, expected, status in (
                (0, 0, 0, 'PASS'), (1, 0, 1, 'FAIL'), (0, 1, 1, 'FAIL'),
                (5, 0, 5, 'HARNESS'), (0, 5, 5, 'HARNESS'), (1, 5, 1, 'FAIL')):
            with self.subTest(local=local_rc, remote=remote_rc):
                self.rc = remote_rc
                self.output.clear()
                self.local_call.return_value = (local_rc, 'local diagnostics', 1)
                self.assertEqual(self.remote('run', 't1'), expected)
                with open(os.path.join(harness.SUMMARY_DIR, 'last.json')) as f:
                    rows = json.load(f)['targets']
                self.assertEqual({r['target']: r['result'] for r in rows},
                                 {'t1': status, 't1:station-tables': harness.rc_result(local_rc)})
                self.assertEqual([line.split()[0] for line in self.output if ' t1 (' in line], [status])

    def test_whole_t1_remote_not_run_keeps_local_seconds(self):
        remote = {'t1': ('NOT RUN', None, 'host failed to start')}
        with mock.patch.object(harness.RemoteT1, 'execute', return_value=remote):
            self.assertEqual(self.remote('run', 't1'), 2)
        with open(os.path.join(harness.SUMMARY_DIR, 'last.json')) as f:
            rows = json.load(f)['targets']
        self.assertEqual({r['target']: (r['result'], r['seconds']) for r in rows},
                         {'t1': ('NOT RUN', 1), 't1:station-tables': ('PASS', 1)})

    def test_station_tables_overlap_remote_t1(self):
        local, remote = threading.Event(), threading.Event()

        def tables(cmd):
            self.assertEqual(cmd[-1], '--station-tables')
            local.set()
            self.assertTrue(remote.wait(5))
            return 0, '', 1

        def cloud():
            remote.set()
            self.assertTrue(local.wait(5))

        self.local_call.side_effect = tables
        self.on_run = cloud
        self.assertEqual(self.remote('run', 't1'), 0)
        commands = [c[-1] for c in self.calls if c[0] == 'run' and 'agent_walk.py' in c[-1]]
        self.assertEqual(len(commands), 1)
        self.assertIn('--skip-station-tables', commands[0].split())
        self.assertNotIn('--station-tables', commands[0].split())

    def test_gate_overlaps_local_t0_and_remote_whole_t1(self):
        local, remote = threading.Event(), threading.Event()

        def run_t0(tid, tier):
            self.assertEqual((tid, tier), ('t0', 't0'))
            local.set()
            self.assertTrue(remote.wait(5))
            return {tid: ('PASS', 1, '')}

        def run_t1():
            remote.set()
            self.assertTrue(local.wait(5))

        self.on_run = run_t1
        with mock.patch.object(harness.Runner, 'run_whole', side_effect=run_t0):
            self.assertEqual(self.remote('gate', '--paths', 'tools/test_slot.py'), 0)
        harness.test_slot.acquire.assert_called_once()
        self.assertEqual(self.live, {})


class PreKeyCheck(unittest.TestCase):
    """tools/prekey_check.py (#228): the station script runs here against a fake line API and a fake core binary; the
    stations are this machine twice. Green, a table the core refuses, a stopped core, and a station not asked."""

    def setUp(self):
        base = os.environ.get('TMPDIR') or os.path.join(ROOT, '.tmp')
        os.makedirs(base, exist_ok=True)
        self.tmp = tempfile.mkdtemp(prefix='prekey.', dir=base)
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)
        self.core = os.path.join(self.tmp, 'core')
        self.write_core(0, '')

    def write_core(self, rc, err):
        with open(self.core, 'w') as fh:
            fh.write(f'#!/bin/sh\necho "{err}" >&2\nexit {rc}\n')
        os.chmod(self.core, 0o755)

    def serve(self, reply):
        srv = socket.socket()
        srv.bind(('127.0.0.1', 0))
        srv.listen(4)
        self.addCleanup(srv.close)

        def loop():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                c.recv(1024)
                c.sendall(reply + b'\n')
                c.close()
        threading.Thread(target=loop, daemon=True).start()
        return srv.getsockname()[1]

    def on_for(self, port, core, dead=()):
        def on(station, script, argv):
            if station in dead:
                return 255, '', 'ssh: connect timed out'
            r = subprocess.run([sys.executable, '-I', '-', str(port), argv[1], core], input=script,
                               capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout, r.stderr
        return on

    def run_main(self, **kw):
        lines = []
        rc = prekey_check.main(['--quick'], out=lines.append, **kw)
        return rc, '\n'.join(lines)

    def test_both_stations_pass(self):
        port = self.serve(b'{"ok":true}')
        rc, out = self.run_main(on=self.on_for(port, self.core))
        self.assertEqual(rc, 0, out)
        for st in ('gangleri', 'har'):
            self.assertIn(f'PASS {st} line-api', out)
            self.assertIn(f'PASS {st} check-services', out)
        self.assertTrue(out.endswith('prekey: PASS'), out)

    def test_a_table_the_core_refuses_fails_naming_the_station_and_the_check(self):
        port = self.serve(b'{"ok":true}')
        self.write_core(1, 'services/amateur.json: payload mode 110D-3G is not known')
        rc, out = self.run_main(on=self.on_for(port, self.core))
        self.assertEqual(rc, 1, out)
        self.assertIn('FAIL gangleri check-services', out)
        self.assertIn('FAIL har check-services', out)
        self.assertIn('payload mode 110D-3G is not known', out)
        self.assertIn('prekey: FAIL gangleri check-services, har check-services; nothing was changed', out)

    def test_a_stopped_core_fails_fast_on_the_line_api(self):
        if subprocess.run(['pgrep', '-x', 'appliance-core'], capture_output=True).returncode == 0:
            self.skipTest('a real appliance-core runs here')
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        dead = s.getsockname()[1]
        s.close()
        rc, out = self.run_main(on=self.on_for(dead, ''))
        self.assertEqual(rc, 1, out)
        self.assertIn('FAIL gangleri line-api: no answer on the line API', out)
        self.assertIn('prekey: FAIL gangleri line-api, har line-api', out)

    def test_one_bad_station_is_named_and_the_other_passes(self):
        port = self.serve(b'{"ok":false}')
        rc, out = self.run_main(on=self.on_for(port, self.core))
        self.assertEqual(rc, 1, out)
        self.assertIn('FAIL har line-api: status ok is not true', out)

    def test_a_station_that_cannot_be_asked_exits_2(self):
        port = self.serve(b'{"ok":true}')
        rc, out = self.run_main(on=self.on_for(port, self.core, dead=('har',)))
        self.assertEqual(rc, 2, out)
        self.assertIn('FAIL har ask: cannot be asked', out)
        self.assertIn('PASS gangleri check-services', out)

    def test_the_t2_preflight_is_t3_s_own_checks_only(self):
        src = open(os.path.join(ROOT, 'tools', 'agent_walk.py')).read()
        self.assertIn("run_preflight(ios, v, rt_service(ios, v, stations), summary, out, t2=not preflight_only", src)
        # T3's preflight list holds none of the readings that only hold after --fresh and a run's setup
        names = {c[1] for c in agent_walk.preflight_checks({'GANGLERI_ADDR': 'a', 'HAR_ADDR': 'b'}, 's', t2=False)}
        self.assertFalse(names & {'dummy', 'ale', 'timesync', 'frontend', 'store', 'recorded', 'munin-decode'}, names)
        self.assertTrue({'manifest', 'core', 'tables'} <= names)
class ParallelUnits(unittest.TestCase):
    def test_parallel_units_keep_order_results_notes_and_per_file_scratch(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            files = {}
            for name, source in {
                'pass1': "while not (root / 'pass2.ready').exists(): time.sleep(0.01)",
                'pass2': "while not (root / 'pass1.ready').exists(): time.sleep(0.01)",
                'extra_pass': "time.sleep(0.25)",
                'fail': "sys.exit('failure detail')",
                'timeout': "time.sleep(60)",
            }.items():
                path = directory / (name + '.py')
                path.write_text(
                    "import os, sys, time\nfrom pathlib import Path\n"
                    f"root = Path({tmp!r})\n"
                    f"(root / '{name}.ready').write_text(str(Path(os.environ['TMPDIR']).resolve()))\n"
                    f"{source}\n")
                files[name] = str(path)
            runs = {'first': [files['pass1'], files['extra_pass']], 'second': [files['pass2'], files['fail']],
                    'third': [files['timeout']]}
            m = {'by_id': {t: {'run': run, 'kind': 'unit', 'needs': []} for t, run in runs.items()},
                 'order': {t: i for i, t in enumerate(runs)}}
            runner = harness.Runner(m, env=dict(os.environ, TMPDIR=tmp))
            with mock.patch.object(harness, 'UNIT_TIMEOUT', 2), mock.patch.object(harness.os, 'cpu_count', return_value=4):
                results = runner.run_unit(['third', 'second', 'first'])
            self.assertEqual(list(results), list(runs))
            self.assertEqual(results['first'][::2], (harness.PASS, ''))
            self.assertGreaterEqual(results['first'][1], 0.3)
            self.assertEqual(results['second'][::2], (harness.FAIL, f"{files['fail']} exit 1: failure detail"))
            self.assertEqual(results['third'][::2], (harness.HARNESS, f"{files['timeout']} timed out"))
            self.assertGreaterEqual(results['third'][1], 2)
            paths = [Path((directory / f'{name}.ready').read_text()) for name in files]
            self.assertEqual(len(set(paths)), len(files))
            self.assertTrue(all(path.parent.resolve() == directory.resolve() for path in paths))
            self.assertTrue(all(not path.exists() for path in paths))
            self.assertEqual(harness.batches(m, list(reversed(runs))), [('unit', list(runs))])
            m['by_id']['second']['needs'] = ['first']
            self.assertEqual(harness.batches(m, list(runs)), [('unit', ['first']), ('unit', ['second', 'third'])])


class SlotProcesses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.slot = self.root / '.local/state/greybeard-ale/test-slot.lock'
        self.slot.parent.mkdir(parents=True)
        self.env = dict(os.environ, HOME=tmp.name, GALE_STATION_LOCK=str(self.root / 'station.lock'))
        for field in (harness.test_slot.SLOT_FD, harness.test_slot.STATION_FD):
            self.env.pop(field, None)
        self.cli = [sys.executable, '-I', str(Path(ROOT, 'tools', 'test_slot.py'))]

    def launch(self, command):
        p = subprocess.Popen(command, cwd=ROOT, env=self.env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(p.wait, 5)
        self.addCleanup(p.kill)
        return p

    def wait_for(self, condition):
        until = time.monotonic() + 5
        while not condition():
            if time.monotonic() > until:
                self.fail('condition did not become true in five seconds')
            time.sleep(0.02)

    def acquired(self, path):
        if not path.exists():
            return False
        with path.open() as lock:
            return harness.test_slot.try_lock(lock.fileno())

    def fake_tree(self, fd_var):
        ready = self.root / 'ready'
        source = """
import os, pathlib, signal, subprocess, sys, time
fd = int(os.environ[sys.argv[2]])
signal.signal(signal.SIGTERM, signal.SIG_IGN)
p = subprocess.Popen(['sleep', '60'], pass_fds=(fd,), start_new_session=True)
ready = pathlib.Path(sys.argv[1])
ready.with_suffix('.new').write_text(f'{os.getpid()} {p.pid}')
ready.with_suffix('.new').replace(ready)
time.sleep(60)
"""
        return ready, [sys.executable, '-c', source, str(ready), fd_var]

    def assert_tree_cleaned(self, parent, ready, lock, signum):
        self.wait_for(ready.exists)
        pids = [int(pid) for pid in ready.read_text().split()]
        for pid in pids:
            def cleanup(pid=pid):
                if harness.test_slot.pid_alive(pid):
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(pid, signal.SIGKILL)
            self.addCleanup(cleanup)
        self.assertFalse(self.acquired(lock))
        parent.send_signal(signum)
        parent.wait(5)
        self.wait_for(lambda: self.acquired(lock) and
                      not any(harness.test_slot.pid_alive(pid) for pid in pids))

    def test_fake_gate_releases_slot_on_term_kill_and_interrupt(self):
        ready, command = self.fake_tree(harness.test_slot.SLOT_FD)
        driver = """
import signal, sys
sys.path.insert(0, 'tools')
import harness
signal.signal(signal.SIGTERM, harness.terminate)
signal.signal(signal.SIGINT, harness.terminate)
harness.Runner.walk = lambda *args: sys.argv[1:]
raise SystemExit(harness.main(['gate', '--paths', 'tools/harness.py']))
"""
        for signum in (signal.SIGTERM, signal.SIGKILL, signal.SIGINT):
            with self.subTest(signum=signum):
                ready.unlink(missing_ok=True)
                parent = self.launch([sys.executable, '-c', driver, *command])
                self.assert_tree_cleaned(parent, ready, self.slot, signum)

    def test_both_slot_wrappers_release_the_fixture_lock_after_kill(self):
        for args, lock, fd_var in (
            (['run', 'worker', 'fixture'], self.slot, harness.test_slot.SLOT_FD),
            (['station-run', 'fixture'], Path(self.env['GALE_STATION_LOCK']), harness.test_slot.STATION_FD),
        ):
            with self.subTest(command=args[0]):
                ready, command = self.fake_tree(fd_var)
                ready.unlink(missing_ok=True)
                parent = self.launch([*self.cli, *args, *command])
                self.assert_tree_cleaned(parent, ready, lock, signal.SIGKILL)

    def test_a_successful_call_reaps_a_detached_child(self):
        source = """
import subprocess
print(subprocess.Popen(['sleep', '60'], start_new_session=True).pid, flush=True)
"""
        rc, text, _ = harness.Runner(harness.load(), env=self.env).call(
            [sys.executable, '-c', source], timeout=5)
        self.assertEqual(rc, 0, text)
        self.assertFalse(harness.test_slot.pid_alive(int(text)))

    def test_an_adopted_exit_is_reaped_while_the_command_is_still_running(self):
        source = """
from pathlib import Path
import subprocess, sys, time
pid = int(subprocess.check_output(
    [sys.executable, '-c',
     "import subprocess; print(subprocess.Popen(['true'], stdout=subprocess.DEVNULL).pid)"]))
deadline = time.monotonic() + 2
while Path(f'/proc/{pid}').exists() and time.monotonic() < deadline:
    time.sleep(0.01)
assert not Path(f'/proc/{pid}').exists(), pid
"""
        rc, text, _ = harness.Runner(harness.load(), env=self.env).call(
            [sys.executable, '-c', source], timeout=5)
        self.assertEqual(rc, 0, text)

    def test_status_lists_the_orphan_holding_an_inherited_lock_fd(self):
        ready = self.root / 'ready'
        locker = """
import os, pathlib, subprocess, sys
sys.path.insert(0, 'tools')
import test_slot
with test_slot.acquire('worker', 'fixture') as fd:
    child = subprocess.Popen(['sleep', '60'], pass_fds=(fd,))
    path = pathlib.Path(sys.argv[1])
    path.with_suffix('.new').write_text(f'{os.getpid()} {child.pid}')
    path.with_suffix('.new').replace(path)
"""
        driver = """
import subprocess, sys, time
subprocess.run([sys.executable, '-c', *sys.argv[1:]], check=True)
time.sleep(60)
"""
        # Keep a subreaper up while the locker exits so cleanup can reap
        # the deliberate orphan after status sees its inherited lock.
        process = harness.test_slot.start_command([sys.executable, '-c', driver, locker, str(ready)],
                                                  cwd=ROOT, env=self.env)
        self.addCleanup(harness.test_slot.stop_command, process)
        self.wait_for(ready.exists)
        pid, orphan = map(int, ready.read_text().split())
        self.wait_for(lambda: not harness.test_slot.pid_alive(pid))
        # The fixture tests the slot only. Keep status away from the host's systemctl.
        out = subprocess.check_output([*self.cli, 'status'], env=dict(self.env, PATH=str(self.root)), text=True, timeout=5)
        self.assertIn(f'holder pid {pid} is dead; the slot is held by an orphan: {orphan}', out)


if __name__ == '__main__':
    unittest.main()
