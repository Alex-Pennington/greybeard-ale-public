"""tools/ui_audit/untag.py: the audits' one normalisation, matching ignores data-testid."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "ui_audit"))
from untag import untag  # noqa: E402


class Untag(unittest.TestCase):
    def test_removes_every_form_of_the_attribute(self):
        line = ('<tr data-testid="a"><th data-testid={\'b\'}>Call</th>'
                '<td data-testid={`c-${r.id}`}>{x}</td><td data-testid={r.testid}>y</td></tr>')
        self.assertEqual(untag(line), "<tr><th>Call</th><td>{x}</td><td>y</td></tr>")

    def test_removes_the_text_id_too(self):
        line = ('<p data-testid="a" data-text-id="a">x</p><td data-text-id={typeof v === \'string\' ? textIdOf(v) : undefined}>{v}</td>'
                '<p data-text-id={textIdOf(keyingWords(fit))}>y</p>')
        self.assertEqual(untag(line), "<p>x</p><td>{v}</td><p>y</p>")

    def test_keeps_the_newlines(self):
        text = "<button\n        data-testid={`rail-${id}`}\n        onClick={go}>"
        self.assertEqual(untag(text).count("\n"), 2)

    def test_keeps_a_tag_the_pattern_names(self):
        line = '<tr data-testid="shown-class"><th data-testid="shown-class-label">Classification</th>'
        self.assertEqual(untag(line, keep='data-testid="shown-class"><th>Classification</th>'),
                         '<tr data-testid="shown-class"><th>Classification</th>')
        self.assertIn('data-testid="screen-id"', untag('<span data-testid="screen-id">', keep="screen-id"))


if __name__ == "__main__":
    unittest.main()
