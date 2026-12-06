"""The one normalisation the UI audits share: matching ignores data-testid and data-text-id attributes.

Every input and output gale-web draws carries a data-testid (docs/ui-review/PLAN.md, Phase 0,
Task 0.1). The audits read the JSX and match its structure (`<th>Label</th><td>`, an `<h1>` heading
anchor), so a tag on an element must not change what they find. `untag` removes the tags from a
line before it is matched, except a tag the pattern itself names: an anchor such as
`data-testid="shown-class"><th>Classification</th>` keeps that one tag and loses the `<th>`'s.

An output that shows sheet text also carries data-text-id, the sheet entry it shows (PLAN.md, Phase 0,
design point 4). It is a tag too, and is taken out the same way.

A tag is never operator text: naming.py reads the source with the tags taken out, so its string
count and its value snippets hold no tag. The other audits use it for matching only.
"""

import re

# ` data-testid="x"` (or data-text-id), ` data-testid={'x'}`, ` data-testid={`x-${y}`}` or ` data-testid={expr}` (one
# level of nested braces). The leading blanks go with it, never a newline, so line numbers hold.
TESTID_ATTR = re.compile(r"""[ \t]*data-(?:testid|text-id)=("[^"]*"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\})""")


def untag(text, keep=""):
    """text with every data-testid attribute removed, except one keep names (its value, or the whole
    attribute): a pattern that names a tag still finds it."""
    def one(m):
        value = m.group(1).strip("{}").strip("\"'`")
        return m.group(0) if keep and (m.group(0).strip() in keep or value in keep) else ""
    return TESTID_ATTR.sub(one, text)
