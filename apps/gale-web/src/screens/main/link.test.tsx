// MAIN's ALE link line (stage 4; greybeard-ale docs/ale-link.md, "MAIN's link line"). MIL-STD-188-141B
// Appendix A, A.5.5.3.4: the calling station "shall alert its operator that a correct response has been
// received ... [and] enter the linked state with the called station", and the called station "shall enter
// the linked state with the calling station ... [and] alert the operator (and network controller if
// present)". A.5.5.3.5: the link ends (TWAS, or Twa for an idle link) and the station returns to the
// available state. JITC's 141B conformance test procedure: Subtest 35, Protocols, Table C-35.1 steps 5
// (an individual call, both radios observed during and after it) and 6 (the link terminated, both radios
// observed); Table B-1 references 135 (A.5.5.3.4) and 136 (A.5.5.3.5).
//
// MAIN shows the link up and its end, for a call this station placed and for one it answered, with the
// peer, the channel, the service and the time, and the reason for the end when the core gives one.
// Against the stub core: nothing keys.
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { aleView } from '../../core/ale';
import { StubCore, StubTransport } from '../../core/stub';
import { forgetRemembered } from '../msg/MsgList';
import { LINK_WORDS, linkRows } from './link';
import { MAIN_ALE_MS } from '../Main';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const ALE = { radio: 'ft897d', service: 'amateur' };
const PLACED = { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A' };
const texts = (r: Parameters<typeof aleView>[0]) => linkRows(aleView(r)).map((x) => x.text);

describe("MAIN's link lines, from ale_calls", () => {
  it('a call this station placed: up, then ended with when and why', () => {
    expect(texts({ ok: true, ale: ALE, calls: [{ ...PLACED, state: 'linked', since: '2099-12-31T15:00:00Z' }],
      linked: [{ to: 'STAB1', role: 'caller', service: 'amateur', channel: 'PRAC-A', since: '2099-12-31T15:00:00Z' }] }))
      .toEqual([`${LINK_WORDS.up}: STAB1 (this station called) on PRAC-A (amateur) since 15:00:00Z`]);
    expect(texts({ ok: true, ale: ALE, calls: [{ ...PLACED, state: 'ended', why: 'TWAS sent', at: '2099-12-31T15:02:10Z' }], linked: [] }))
      .toEqual([`${LINK_WORDS.ended}: STAB1 (this station called) on PRAC-A (amateur) at 15:02:10Z: TWAS sent`]);
  });

  it('a call to this station it answered: up, then ended with when and why', () => {
    expect(texts({ ok: true, ale: ALE, calls: [],
      linked: [{ to: 'STAC1', role: 'called', service: 'amateur', channel: 'PRAC-B', since: '2099-12-31T16:00:00Z' }],
      answers: [{ from: 'STAC1', service: 'amateur', channel: 'PRAC-B', result: 'linked', why: '', at: '2099-12-31T16:00:00Z' }] }))
      .toEqual([`${LINK_WORDS.up}: STAC1 (it called this station) on PRAC-B (amateur) since 16:00:00Z`]);
    expect(texts({ ok: true, ale: ALE, calls: [], linked: [],
      answers: [
        { from: 'STAC1', service: 'amateur', channel: 'PRAC-B', result: 'released', why: 'TWAS heard', at: '2099-12-31T16:01:30Z' },
        { from: 'STAC1', service: 'amateur', channel: 'PRAC-B', result: 'linked', why: '', at: '2099-12-31T16:00:00Z' }] }))
      .toEqual([`${LINK_WORDS.ended}: STAC1 (it called this station) on PRAC-B (amateur) at 16:01:30Z: TWAS heard`]);
    // A drop by the wait-for-activity timer, or a failure: failed, with the controller's why.
    expect(texts({ ok: true, ale: ALE, linked: [],
      answers: [{ from: 'STAC1', service: 'amateur', channel: 'PRAC-B', result: 'failed', why: 'no activity (Twa)', at: '2099-12-31T16:05:00Z' }] }))
      .toEqual([`${LINK_WORDS.failed}: STAC1 (it called this station) on PRAC-B (amateur) at 16:05:00Z: no activity (Twa)`]);
  });

  it('the newest end is shown, and only while no link up now came after it', () => {
    const v = { ok: true, ale: ALE,
      calls: [{ ...PLACED, state: 'failed', why: 'no response', at: '2099-12-31T15:10:00Z' }],
      answers: [{ from: 'STAC1', service: 'amateur', channel: 'PRAC-B', result: 'released', why: '', at: '2099-12-31T15:20:00Z' }] };
    expect(texts({ ...v, linked: [] })).toEqual([`${LINK_WORDS.ended}: STAC1 (it called this station) on PRAC-B (amateur) at 15:20:00Z`]);
    expect(texts({ ...v, linked: [{ to: 'STAD1', role: 'called', service: 'amateur', channel: 'PRAC-B', since: '2099-12-31T15:30:00Z' }] }))
      .toEqual([`${LINK_WORDS.up}: STAD1 (it called this station) on PRAC-B (amateur) since 15:30:00Z`]);
  });

  it('a call still calling, nothing at all, no ALE link control, and a read that failed each say so', () => {
    expect(texts({ ok: true, ale: ALE, calls: [{ ...PLACED, state: 'calling' }], linked: [] }))
      .toEqual(['ALE calling STAB1 (this station called) on PRAC-A (amateur)']);
    expect(texts({ ok: true, ale: ALE, calls: [], linked: [], answers: [] })).toEqual([LINK_WORDS.none]);
    expect(texts({ ok: true, ale: { radio: null, why: 'no ale-link is set in gale-rx.conf' } }))
      .toEqual([`${LINK_WORDS.none}: no ALE link control: no ale-link is set in gale-rx.conf`]);
    expect(texts({ ok: false, error: 'unknown cmd' })).toEqual(['ALE link: unknown cmd']);
    // A call to this station it did not answer is not a link: BOOK shows it, MAIN does not.
    expect(texts({ ok: true, ale: ALE, answers: [{ from: 'STAC1', service: 'amateur', channel: '', result: 'refused', why: 'no standing grant', at: '2099-12-31T15:00:00Z' }] }))
      .toEqual([LINK_WORDS.none]);
  });
});

describe('MAIN shows the link come up and end (the stub core)', () => {
  // MAIN reads ale_calls every MAIN_ALE_MS: a change shows within two reads.
  const wait = { timeout: MAIN_ALE_MS * 2 + 1000 };
  const main = (core: StubCore) => render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN' }} />);

  it('a call this station placed: up on MAIN, then its end, and "no call in progress" only while no link is up', async () => {
    const core = new StubCore();
    let t = Date.parse('2099-12-31T15:00:00Z');
    core.now = () => t;
    core.ale.linkMs = 0;
    const prep = core.ale.handle('ale_call_prepare', (k) => ({ service: 'amateur', to: 'STAB1' } as Record<string, string>)[k] ?? '');
    t += 600;
    const conf = core.ale.handle('ale_call_confirm', (k) => ({ prepare_id: String(prep.prepare_id), confirm: 'Y' } as Record<string, string>)[k] ?? '');
    expect(conf.ok).toBe(true);
    main(core);
    await waitFor(() => expect(screen.getByTestId('main-ale-up').textContent).toBe(`${LINK_WORDS.up}: STAB1 (this station called) on PRAC-HFL-2 (amateur) since 15:00:00Z`), wait);
    expect(screen.queryByTestId('call-none')).toBeNull();
    t += 90_000;
    core.ale.handle('ale_call_release', (k) => (k === 'claim' ? String(conf.claim) : ''));
    await waitFor(() => expect(screen.getByTestId('main-ale-end').textContent).toBe(`${LINK_WORDS.ended}: STAB1 (this station called) on PRAC-HFL-2 (amateur) at 15:01:30Z: released`), wait);
    expect(screen.queryByTestId('main-ale-up')).toBeNull();
    expect(screen.getByTestId('call-none').textContent).toBe('no call in progress');
    expect(core.ale.sent.map((x) => x.cmd)).toEqual(['claim', 'release']);
  });

  it('a call to this station it answered: up on MAIN, then its end with the reason', async () => {
    const core = new StubCore();
    core.ale.answered = [{ to: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', since: '2099-12-31T16:00:00Z' }];
    core.ale.answers = [{ from: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', result: 'linked', why: '', at: '2099-12-31T16:00:00Z' }];
    main(core);
    await waitFor(() => expect(screen.getByTestId('main-ale-up').textContent).toBe(`${LINK_WORDS.up}: STAC1 (it called this station) on PRAC-HFL-2 (amateur) since 16:00:00Z`), wait);
    core.ale.answered = [];
    core.ale.answers.unshift({ from: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', result: 'released', why: 'TWAS heard', at: '2099-12-31T16:01:30Z' });
    await waitFor(() => expect(screen.getByTestId('main-ale-end').textContent).toBe(`${LINK_WORDS.ended}: STAC1 (it called this station) on PRAC-HFL-2 (amateur) at 16:01:30Z: TWAS heard`), wait);
    expect(screen.queryByTestId('main-ale-up')).toBeNull();
  });

  it('with no ALE call, MAIN says so under Call', async () => {
    main(new StubCore());
    await waitFor(() => expect(screen.getByTestId('main-ale-none').textContent).toBe(LINK_WORDS.none), wait);
    expect(screen.getByTestId('call-none').textContent).toBe('no call in progress');
  });
});
