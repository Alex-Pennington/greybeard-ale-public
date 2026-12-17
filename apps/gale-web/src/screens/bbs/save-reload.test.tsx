// BBS-SETUP (#143): the question closes at the y, and the screen takes keys while the save and its
// reload are still on their way. An edit made in that time is kept when the reload lands, so the
// next s asks for it. jsdom keys are untrusted and the frame's question never takes a y here, so
// this frame's ask runs the act at once, as the y does (acts.test.ts proves the question itself).
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { makeApi, type Api } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import type { ConfirmSpec } from '../../confirm/controller';
import { FrameContext, type Action, type FrameCtx } from '../../state/context';
import { initialFrame } from '../../state/frame';
import { t } from '../../sheet';
import { BbsSetup } from './BbsSetup';
import { draftAfterSave } from './fields';

afterEach(() => cleanup());

/** BBS-SETUP alone in a frame whose ask is kept, and whose bbs_get after a bbs_set can be held. */
function frame() {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const held: { on: boolean; release: (() => void) | null } = { on: false, release: null };
  const wrapped: Api = {
    ...api,
    bbs_set: async (...a: Parameters<Api['bbs_set']>) => {
      const r = await api.bbs_set(...a);
      held.on = true; // the save's own reload (askBbsSave after()) is the next bbs_get
      return r;
    },
    bbs_get: async () => {
      const r = await api.bbs_get();
      if (held.on) {
        held.on = false;
        await new Promise<void>((go) => { held.release = go; });
      }
      return r;
    },
  };
  let actions: Action[] = [];
  const asked: ConfirmSpec[] = [];
  const notes: string[] = [];
  const ctx: FrameCtx = {
    state: { ...initialFrame, screen: 'BBS-SETUP', layer: 'station', link: 'up' },
    questionOpen: false,
    dispatch: () => {},
    api: wrapped,
    ask: (spec) => { asked.push(spec); },
    setActions: (a) => { actions = a; },
    say: (text) => { notes.push(text); },
    runKey: (k) => actions.find((x) => x.key === k)?.run({ training: false }),
    shown: { training: false },
  };
  render(<FrameContext.Provider value={ctx}><BbsSetup /></FrameContext.Provider>);
  const press = (k: string) => act(() => { actions.find((x) => x.key === k)!.run({ training: false }); });
  return { core, held, asked, notes, press };
}

const ack = () => screen.getByTestId('bbs-val-ack').textContent;
const marked = () => screen.getByTestId('bbs-row-ack').textContent?.includes(t('bbs-setup.changed-mark'));

describe('BBS-SETUP: a save\'s reload landing after an edit (#143)', () => {
  it.each(['before', 'after'])('asks for the edit back when s is pressed %s the reload lands', async (when) => {
    const { core, held, asked, notes, press } = frame();
    await screen.findByTestId('bbs-fields');
    expect(ack()).toBe(t('bbs-field.ack.auto'));

    // Acknowledge OFF, s, y: the save goes, and its reload is held on the way back.
    fireEvent.click(screen.getByTestId('bbs-row-ack'));
    press('Enter');
    expect(ack()).toBe(t('bbs-field.ack.off'));
    press('s');
    expect(asked).toHaveLength(1);
    await act(async () => { await asked[0].act!(); });
    expect(core.bbs.ack).toBe('off');
    await waitFor(() => expect(held.release).not.toBeNull());

    // The next edit, before the reload lands: Acknowledge back to auto QSL.
    press('Enter');
    expect(ack()).toBe(t('bbs-field.ack.auto'));

    const saveAgain = () => {
      press('s');
      expect(notes).not.toContain(t('bbs-acts.nothing-changed'));
      expect(asked).toHaveLength(2);
      expect(asked[1].question).toBe(t('bbs-acts.save-question'));
    };
    if (when === 'before') saveAgain();

    // The reload lands: the edit stays, still marked as changed here.
    await act(async () => { held.release!(); });
    await waitFor(() => expect(screen.getByTestId('bbs-changed')).toBeTruthy());
    expect(ack()).toBe(t('bbs-field.ack.auto'));
    expect(marked()).toBe(true);
    if (when === 'after') saveAgain();
  });

  it('a field saved and not touched since takes the core\'s value', () => {
    // Saved accept; the core answers with it. ack changed after the y; purge_days moved elsewhere.
    const asked = { accept: 'all', ack: 'auto', purge_days: 30 };
    const now = { accept: 'all', ack: 'off', purge_days: 30 };
    const fresh = { accept: 'all', ack: 'auto', purge_days: 45 };
    expect(draftAfterSave(fresh, asked, now)).toEqual({ accept: 'all', ack: 'off', purge_days: 45 });
  });
});
