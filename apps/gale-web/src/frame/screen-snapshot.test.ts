// The screen snapshot GUIDE's Ask sends (#167): visible text and elements, with everything that may
// carry message text, keys, recordings, frequencies, channels, call signs or serials left out.
import { afterEach, describe, expect, it } from 'vitest';
import { TESTIDS, TESTID_PATTERNS } from '../testid.gen';
import { ALLOWED_TEXT_TESTIDS, EXCLUDED_TESTID_PREFIXES, allowedTextTestId, excludedTestId, forgetScreen, rememberScreen, rememberedScreen, snapshotOf } from './screen-snapshot';

function root(html: string): HTMLElement {
  const el = document.createElement('main');
  el.innerHTML = html;
  document.body.appendChild(el);
  return el;
}

afterEach(() => {
  document.body.innerHTML = '';
  forgetScreen();
});

describe('what is left out, by testid prefix', () => {
  it('every prefix of the list names ids gale-web draws (so the list follows the screens)', () => {
    const all: string[] = [...TESTIDS, ...TESTID_PATTERNS];
    for (const p of EXCLUDED_TESTID_PREFIXES) expect(all.some((id) => id.startsWith(p)), p).toBe(true);
  });
  it('message text, key material, recordings, channels, call signs and GUIDE itself are left out', () => {
    for (const id of ['view-pane', 'shown-field-value', 'chat-cell-text', 'rxlog-list', 'keys-tape', 'captures-list', 'channels-edit', 'radio-radio-1', 'main-call', 'station-call', 'guide-page']) {
      expect(excludedTestId(id), id).toBe(true);
    }
  });
  it('a title, a label, a button and a screen id are kept', () => {
    for (const id of ['main-title', 'inbox-title', 'compose-title', 'compose-to-label', 'radio-title', 'screen-MAIN', 'action-bar']) expect(excludedTestId(id), id).toBe(false);
  });
});

describe('what gives text, by allow-list', () => {
  const all: string[] = [...TESTIDS, ...TESTID_PATTERNS];
  const hits = (rule: string): boolean => {
    if (rule.startsWith('*')) return all.some((id) => id.endsWith(rule.slice(1)));
    if (rule.endsWith('*')) return all.some((id) => id.startsWith(rule.slice(0, -1)));
    return all.includes(rule);
  };
  it('every allow-list entry names ids gale-web draws', () => {
    for (const r of ALLOWED_TEXT_TESTIDS) expect(hits(r), r).toBe(true);
  });
  it('titles, labels, hints, the action bar and tab names give text', () => {
    for (const id of ['main-title', 'compose-to-label', 'settings-hint', 'action-bar', 'action-send', 'atab-msg', 'fkey-F1', 'set-x.label']) expect(allowedTextTestId(id), id).toBe(true);
  });
  it('a row, a field value and a message cell give none', () => {
    for (const id of ['l-abc', 'r-12', 'p-3', 'inbox-row-4', 'f-name', 'main-ale', 'status-strip']) expect(allowedTextTestId(id), id).toBe(false);
  });
  it('an excluded family gives none even under an allowed name', () => {
    for (const id of ['view-title', 'keys-title', 'channels-hint', 'radio-radio-1-label', 'main-call-title', 'guide-title']) expect(allowedTextTestId(id), id).toBe(false);
  });
});

describe('snapshotOf', () => {
  it('sends an allowed element with its text and the lines from allowed elements only', () => {
    const r = root('<h1 data-testid="main-title">Station</h1><div><p>Loose line</p></div><button data-testid="action-send">Send</button><button data-testid="inbox-chips">Inbox</button>');
    expect(snapshotOf(r, 'MAIN')).toEqual({
      id: 'MAIN',
      lines: ['Station', 'Send'],
      elements: [{ testid: 'main-title', text: 'Station' }, { testid: 'action-send', text: 'Send' }, { testid: 'inbox-chips', text: '' }],
    });
  });
  it('an element outside the allow-list, a message row with text, sends its testid with no text and no line', () => {
    const r = root('<h1 data-testid="inbox-title">Inbox</h1><div data-testid="inbox-row-1"><span data-testid="l-1">Message body text</span></div>');
    const s = snapshotOf(r, 'MSG-INBOX');
    expect(s.lines).toEqual(['Inbox']);
    expect(s.elements).toEqual([{ testid: 'inbox-title', text: 'Inbox' }, { testid: 'inbox-row-1', text: '' }, { testid: 'l-1', text: '' }]);
  });
  it('an element not on the list inside an allowed one adds no text to it', () => {
    const r = root('<div data-testid="action-bar">Keys <span data-testid="l-9">secret</span><b>ok</b></div>');
    const s = snapshotOf(r, 'MAIN');
    expect(s.lines).toEqual(['Keys ok']);
    expect(s.elements[0]).toEqual({ testid: 'action-bar', text: 'Keys ok' });
  });
  it('an excluded family under an allowed name sends its testid with no text, and nothing under it gives text', () => {
    const r = root('<h2 data-testid="view-title">Message from X<span data-testid="main-title">inner</span></h2><p data-testid="keys-title">key words</p>');
    const s = snapshotOf(r, 'MSG-VIEW');
    expect(s.lines).toEqual([]);
    expect(s.elements).toEqual([{ testid: 'view-title', text: '' }, { testid: 'main-title', text: '' }, { testid: 'keys-title', text: '' }]);
  });
  it('leaves out GUIDE\'s own elements', () => {
    const r = root('<section data-testid="screen-guide"><h1 data-testid="guide-title">Guide</h1><pre data-testid="guide-page">page</pre></section>');
    expect(snapshotOf(r, 'MAIN')).toEqual({ id: 'MAIN', lines: [], elements: [{ testid: 'screen-guide', text: '' }] });
  });
  it('never reads what the operator typed or a choice list: an input has its testid and no text', () => {
    const r = root('<label data-testid="f-name-label">Call <input data-testid="f-name" value="typed secret"></label><textarea data-testid="f-text">body words</textarea><select data-testid="f-service"><option>ONE</option></select>');
    const s = snapshotOf(r, 'SETTINGS');
    expect(s.lines).toEqual(['Call']);
    expect(s.elements).toEqual([{ testid: 'f-name-label', text: 'Call' }, { testid: 'f-name', text: '' }, { testid: 'f-text', text: '' }, { testid: 'f-service', text: '' }]);
  });
  it('leaves out hidden elements', () => {
    const r = root('<div data-testid="main-title"><p hidden>gone</p><p aria-hidden="true">gone</p><p style="display:none">gone</p><p style="visibility:hidden">gone</p><p>here</p></div>');
    expect(snapshotOf(r, 'MAIN').lines).toEqual(['here']);
  });
  it('drops a line or an element text that holds a frequency, whatever element draws it', () => {
    const r = root('<div data-testid="main-title"><p>Tuned to 7.074000 MHz</p><p>Dial 14,070,000</p><p>Plain 12 words</p></div><p data-testid="radio-title">Radio 7.100000</p>');
    const s = snapshotOf(r, 'RADIO');
    expect(s.lines).toEqual(['Plain 12 words']);
    expect(s.elements).toEqual([{ testid: 'main-title', text: 'Plain 12 words' }, { testid: 'radio-title', text: '' }]);
  });
  it('splits a pane on its newlines and a table row on one line', () => {
    const r = root('<pre data-testid="activity-title">one\ntwo</pre><table data-testid="main-title"><tbody><tr><td>a</td><td>b</td></tr></tbody></table>');
    expect(snapshotOf(r, 'ACTIVITY').lines).toEqual(['one', 'two', 'a b']);
  });
  it('an empty page is an empty snapshot', () => {
    expect(snapshotOf(null, 'MAIN')).toEqual({ id: 'MAIN', lines: [], elements: [] });
  });
});

describe('the snapshot kept for Ask', () => {
  it('is the one taken as GUIDE opened from that screen; another screen gets an empty one', () => {
    rememberScreen('MAIN', root('<h1 data-testid="main-title">Station</h1>'), 'MAIN');
    expect(rememberedScreen('MAIN', 'MAIN').elements).toEqual([{ testid: 'main-title', text: 'Station' }]);
    expect(rememberedScreen('MSG-INBOX', 'MSG-INBOX')).toEqual({ id: 'MSG-INBOX', lines: [], elements: [] });
  });
});
