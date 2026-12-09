// Copy groups when the system clipboard does not work (coordinator ruling on W1, point 6): y
// on MSG-VIEW keeps the groups in the app's own buffer, and Compose's Ctrl+Shift+V pastes them.
import { t as expectedSheetText } from '../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import { forgetRemembered } from './msg/MsgList';
import { getClip, setClip } from './msg/clip';

afterEach(() => {
  cleanup();
  forgetRemembered();
  setClip('');
  Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
});

const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const groupsCore = () => {
  const core = new StubCore();
  core.inbox[0].body = 'VZCZC\r\r\nABCD 1234 WXYZ 5678\r\r\nEFGH 9012 STUV\r\r\nBT\r\r\nNNNN';
  return core;
};

async function copyFromView(core: StubCore) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-INBOX' }} />);
  await screen.findByTestId('inbox-row-0');
  key('ArrowDown'); // nothing is selected until the operator selects (B1)
  key('Enter');
  await screen.findByTestId('view-head');
  key('y');
}

describe('copy groups without a system clipboard', () => {
  it('no clipboard at all: the groups go to the app buffer, and Ctrl+Shift+V pastes them into Text', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    await copyFromView(groupsCore());
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('view-copy.in-app', {
      what: expectedSheetText('view-copy.what', { n: 2, kind: expectedSheetText('view-copy.groups') }),
    })));
    expect(getClip()).toBe('ABCD 1234 WXYZ 5678\nEFGH 9012 STUV');
    key('Escape');
    await screen.findByTestId('inbox-row-0');
    key('n');
    await screen.findByTestId('shown-routing');
    const text = screen.getByTestId('f-text') as HTMLTextAreaElement;
    fireEvent.focus(text);
    text.focus();
    fireEvent.keyDown(text, { key: 'V', ctrlKey: true, shiftKey: true });
    expect(text.value).toBe('ABCD 1234 WXYZ 5678\nEFGH 9012 STUV');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('compose-say-pasted', { lines: 2, label: 'Text' }));
  });

  it('a clipboard that refuses the write: still in the app buffer, said the same way', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('denied')) }, configurable: true });
    await copyFromView(groupsCore());
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/Ctrl\+Shift\+V pastes them into a compose field/));
    expect(getClip()).toContain('EFGH 9012 STUV');
  });

  it('a one-line field takes only the first line; a hidden field takes nothing', async () => {
    setClip('ABCD 1234 WXYZ\nEFGH 9012 STUV');
    const core = new StubCore();
    const base = core.formFields.bind(core);
    core.formFields = () => base().map((f) => (f.key === 'remarks' ? { ...f, secret: true } : f)) as ReturnType<StubCore['formFields']>;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-routing');
    const subj = screen.getByTestId('f-subject') as HTMLInputElement;
    fireEvent.focus(subj);
    subj.focus();
    fireEvent.keyDown(subj, { key: 'V', ctrlKey: true, shiftKey: true });
    expect(subj.value).toBe('ABCD 1234 WXYZ');
    const text = screen.getByTestId('f-text') as HTMLTextAreaElement;
    fireEvent.focus(text);
    text.focus();
    fireEvent.keyDown(text, { key: 'V', ctrlKey: true, shiftKey: true });
    expect(text.value).toBe('');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('compose-say-paste-hidden', { label: 'Text' }));
  });

  it('nothing copied yet says so', async () => {
    render(<App transport={new StubTransport(new StubCore(), 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-routing');
    fireEvent.keyDown(screen.getByTestId('f-to_station'), { key: 'V', ctrlKey: true, shiftKey: true });
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('compose-say-nothing-copied'));
  });
});
