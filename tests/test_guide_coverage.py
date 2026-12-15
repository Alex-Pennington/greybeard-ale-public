#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""T0 guide-coverage (#196). Check shipped pages, independent of a core checkout.

Only copied pages count. A MAIN fallback or a generated form page does not
supply a dedicated page for a screen. Alex owns the wording.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / 'apps/gale-web'


def screen_ids(source, pattern):
    source = re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S)
    ids = set(re.findall(pattern + r"""\s*['"]([^'"]+)['"]""", source))
    if not ids:
        raise ValueError(f'no screen IDs matched {pattern}')
    return ids - {'DEV-CONFIRM'}


def inventory(web, groups):
    src = web / 'src'
    screens = screen_ids((src / 'screens/index.tsx').read_text(), r'\bid\s*===')
    screens |= screen_ids((src / 'screens.ts').read_text(), r'\bid\s*:')
    features = set()
    bindings = set()
    for path in sorted((web / 'sheets').glob('*/*.json')):
        sheet = json.loads(path.read_text())
        screens.update(sheet.get('layout', {}).get('rail', []))
        for table, actions in sheet.get('keys', {}).items():
            if table == 'screens':
                screens.update(actions)
            elif table == 'fkeys':
                if actions:
                    features.add('FKEYS')
            elif table not in ('dev-confirm', 'placeholder'):
                bindings.update((table, action) for action in actions)

    for line in groups.splitlines():
        if not line or line.startswith('#'):
            continue
        feature, table, *actions = line.split()
        for action in actions:
            if (table, action) not in bindings:
                raise ValueError(f'stale or repeated guide_features.txt binding: {table}.{action}')
            bindings.remove((table, action))
        features.add(feature)
    if bindings:
        raise ValueError(f'assign new key actions in guide_features.txt: {sorted(bindings)}')
    return {s.upper() for s in screens}, features


def page_index(paths):
    # Like stub-guide.ts, resolve SCREENS aliases (including GW-* pages)
    # and PAGE ids. Ignore examples and prose that look like directives.
    pages, lookup = set(), {}
    for path in paths:
        source = path.read_text()
        header = re.sub(r'(?ms)^BEGIN_(?:TEXT|EXAMPLE)\s*$.*?^END\s*$', '', source)
        page = re.findall(r'(?m)^PAGE[ \t]+([A-Z0-9_-]+)\s*$', header)
        if len(page) != 1 or page[0] in pages or not re.search(r'(?m)^TITLE[ \t]+\S', header):
            raise ValueError(f'invalid or duplicate guide page: {path.name}')
        pages.add(page[0])
        for names in re.findall(r'(?m)^SCREENS[ \t]+(.+)$', header):
            for name in names.upper().split():
                lookup[name] = page[0]
    for name in pages:
        lookup.setdefault(name, name)
    return pages, lookup


def problems(shipped, lookup, pending):
    missing = shipped - lookup.keys()
    for name in sorted(missing - pending.keys()):
        yield f'{name} needs a guide page or a tracked entry in guide_pending.json'
    for name, target in pending.items():
        if name not in missing:
            yield f'{name}: remove stale pending entry'
        if not re.fullmatch(r'(?:[\w.-]+/)?[\w.-]*#[1-9]\d*|ROADMAP stage [1-9]', target):
            yield f'{name}: pending needs an issue or ROADMAP stage'


class GuideCoverage(unittest.TestCase):
    def test_shipped(self):
        screens, features = inventory(WEB, (HERE / 'guide_features.txt').read_text())
        pages, lookup = page_index(sorted((WEB / 'src/core/core-guide').glob('*.page')))
        pending = json.loads((HERE / 'guide_pending.json').read_text())
        for label, ids in [('Screens', screens), ('Features', features), ('Pages', pages)]:
            print(f'{label} ({len(ids)}):', ' '.join(sorted(ids)))
        for name in sorted(screens | features):
            print(name, '->', lookup.get(name) or f'pending {pending.get(name, "UNTRACKED")}')
        errors = list(problems(screens | features, lookup, pending))
        self.assertFalse(errors, '\n'.join(errors))

    def test_pending_is_exact_and_tracked(self):
        self.assertEqual(list(problems({'A'}, {}, {'A': '#123'})), [])
        self.assertTrue(list(problems({'A'}, {}, {})))
        self.assertTrue(list(problems({'A'}, {}, {'A': 'later'})))
        self.assertTrue(list(problems({'A'}, {'A': 'GW-A'}, {'A': '#123'})))
        self.assertTrue(list(problems(set(), {}, {'A': '#123'})))

    def test_independent_sources_and_unassigned_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / 'src/screens').mkdir(parents=True)
            (web / 'src/screens/index.tsx').write_text("if (id === 'ONLY-REGISTRY') return <X />")
            (web / 'src/screens.ts').write_text("{ id: 'ONLY-DEF' } // id: 'OLD'")
            for profile in ('classic', 'new'):
                path = web / 'sheets' / profile / 'frame.json'
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({'keys': {'screens': {profile: {}}, 'guide': {'ask': {}}},
                                            'layout': {'rail': ['ONLY-RAIL']}}))
            screens, features = inventory(web, 'GUIDE-ASK guide ask')
            self.assertEqual(screens, {'ONLY-REGISTRY', 'ONLY-DEF', 'CLASSIC', 'NEW', 'ONLY-RAIL'})
            self.assertEqual(features, {'GUIDE-ASK'})
            with self.assertRaisesRegex(ValueError, 'assign new key actions'):
                inventory(web, '')

    def test_fkey_target_can_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / 'src/screens').mkdir(parents=True)
            (web / 'src/screens/index.tsx').write_text("if (id === 'RESENDS') return <X />")
            (web / 'src/screens.ts').write_text("{ id: 'RESENDS' }")
            frame = web / 'sheets/new/frame.json'
            frame.parent.mkdir(parents=True)
            keys = {'screens': {'RESENDS': {'key': 'e'}}}
            for target in ('resends', 'emcon'):
                keys['fkeys'] = {target: {'key': 'F11'}}
                frame.write_text(json.dumps({'keys': keys}))
                self.assertEqual(inventory(web, ''), ({'RESENDS'}, {'FKEYS'}))
            keys['fkeys'] = {}
            frame.write_text(json.dumps({'keys': keys}))
            self.assertEqual(inventory(web, ''), ({'RESENDS'}, set()))

    def test_alias_and_topic(self):
        root = WEB / 'src/core/core-guide'
        _, lookup = page_index([root / 'GW-BOOK.page', root / 'GUIDE-ASK.page'])
        self.assertEqual(lookup['BOOK'], 'GW-BOOK')
        self.assertEqual(lookup['GUIDE-ASK'], 'GUIDE-ASK')
        self.assertNotIn('GUIDE', lookup)


if __name__ == '__main__':
    unittest.main()
