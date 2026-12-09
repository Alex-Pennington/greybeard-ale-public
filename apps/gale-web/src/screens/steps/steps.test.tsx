// STEPS (stage 3 item 3; the core's docs/api.md, "Steps", core 6a92bde): each step is
// prepared by the core before its question, asked with its own question and typed answer, confirmed
// after the y with that answer, and cancelled on every other close. Against the stub core, both
// station profiles. Nothing keys: the stub's steps are fields.
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { keyWords, t } from '../../sheet';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { withYes } from '../../core/yes';
import { ALE_ANSWER_QUESTION, ANTENNA_CHANGED, HEAD_DRY_NOTE, HEAD_ALE_WHY, HEAD_DUMMY_WHY, HEAD_WHY } from '../../core/stub-steps';
import { ENGINEERING_STEPS, OPERATOR_STEPS, stepResult, stepsView, stepText, type StepName } from '../../core/steps';
import { forgetRemembered } from '../msg/MsgList';
import { aleService, rtLines, rtQuestion, rtTitle, rtNote, stepSpec } from './Steps';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const stepLabel = (step: StepName) => expectedSheetText(`step.label.${step}`);
const markerPattern = (result: string, name: string) => {
  const marker = t('step.marker-written', { name, written: '\u0000' });
  const literal = `${result}; ${marker}`;
  const iso = '\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?Z';
  return new RegExp('^' + literal.split('\u0000').map((part) =>
    part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join(iso) + '$');
};
const stepName = (step: StepName, engineering = false) => engineering
  ? expectedSheetText('step.named-engineering', { label: stepLabel(step), where: expectedSheetText('step.engineering') })
  : stepLabel(step);
const nextLine = (step: StepName, engineering = false, head = false) =>
  expectedSheetText(head ? 'steps-head.next' : 'steps-next.next', { step: stepName(step, engineering) });
const nextNotDone = () => expectedSheetText('steps-col.state-next', { state: expectedSheetText('step.state-not-done') });

const SVC = 'mars'; // the stub's practice service that sends

function rig(head = false) {
  const core = new StubCore();
  if (head) core.headProfile();
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask = (s: ConfirmSpec) => { last = c.ask(s); };
  const asked = () => last;
  const ops = () => core.calls.filter((x) => x.cmd.startsWith('step_')).map(({ cmd, expect_store: _e, ...f }) => ({ cmd, ...f }));
  const steps = async () => stepsView(await api.steps());
  return { core, api, c, ask, asked, notes, ops, steps };
}

/** Ask a step and answer it with the keyboard y (the typed check is the panel's, tested in protected). */
async function make(r: ReturnType<typeof rig>, step: StepName, service = SVC) {
  let done = 0;
  r.ask(stepSpec(step, service, () => void done++));
  await r.asked();
  const q = r.c.open;
  if (q) await r.c.yes(q);
  return { q, done, note: r.notes.at(-1) ?? '' };
}

describe('STEPS: one question, its typed answer, then y; the core holds the token', () => {
  it('the dummy-load step: prepared before the question, its own question and typed answer, confirmed with the answer', async () => {
    const r = rig();
    expect((await r.steps()).next).toBe('dummy_load');
    r.ask(stepSpec('dummy_load', SVC, () => undefined));
    await r.asked();
    const q = r.c.open!;
    expect(r.ops()).toEqual([{ cmd: 'step_prepare', step: 'dummy_load' }]);
    expect(q.spec.question).toBe("The radio's antenna output goes to a dummy load, now.");
    expect(q.spec.typed).toBe('DUMMY LOAD');
    expect(q.prepareIds[0]).toMatch(/^SP-/);
    expect(q.lines.join('\n')).toContain(expectedSheetText('step.attest.dummy_load'));
    await r.c.yes(q);
    expect(r.ops().slice(1)).toEqual([{ cmd: 'step_confirm', prepare_id: q.prepareIds[0], answer: 'DUMMY LOAD', confirm: 'Y' }]);
    expect(r.notes.at(-1)).toMatch(markerPattern(t('step.done', { name: stepLabel('dummy_load') }), 'DUMMY_LOAD_CONFIRMED'));
    const v = await r.steps();
    expect(v.next).toBe('bench');
    expect(v.rows.find((x) => x.step === 'dummy_load')).toMatchObject({ ok: true, attested: 'agent', left_s: null });
  });

  it('No, or a drop, sends step_cancel; nothing is written', async () => {
    const r = rig();
    r.ask(stepSpec('dummy_load', SVC, () => undefined));
    await r.asked();
    const id = r.c.open!.prepareIds[0];
    r.c.no();
    await new Promise((x) => setTimeout(x, 0));
    expect(r.ops().map((x) => x.cmd)).toEqual(['step_prepare', 'step_cancel']);
    expect(r.ops()[1]).toMatchObject({ prepare_id: id });
    expect((await r.steps()).rows[0].ok).toBe(false);
    r.ask(stepSpec('dummy_load', SVC, () => undefined));
    await r.asked();
    r.c.cancel('closed');
    await new Promise((x) => setTimeout(x, 0));
    expect(r.ops().map((x) => x.cmd).slice(-1)).toEqual(['step_cancel']);
  });

  it('first on air after the engineering kiosk\'s bench key and PTT line; it names its service and is typed ON AIR', async () => {
    const r = rig();
    // Out of order: the controller's refusal, in the core's one shape, and no question.
    let m = await make(r, 'first_on_air');
    expect(m.q).toBeNull();
    expect(m.note).toBe(t('steps-spec.refused', { label: stepLabel('first_on_air') }) +
      ": the station controller: the PTT method in use (rts) has not been confirmed on the dummy-load bench (the bench step, then the PTT line step, made in the engineering kiosk: test-menu choice e12)");
    await make(r, 'dummy_load');
    expect((await r.steps()).next).toBe('bench');
    // The bench key and the PTT line, as the engineering kiosk leaves them (tools/bench_steps.py through the core).
    r.core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    expect((await r.steps()).next).toBe('ptt_line');
    r.core.steps.pttAt = Date.now();
    let v = await r.steps();
    expect(v.next).toBe('first_on_air');
    expect(v.rows.find((x) => x.step === 'bench')!.detail).toBe(t('step.bench-detail-keyed', { result: 'keyed', ks: 5.4, unkey: 'sent', ptt: 'rts', channel: 'PRAC-A', service: SVC }));
    r.ask(stepSpec('first_on_air', SVC, () => undefined));
    await r.asked();
    const q = r.c.open!;
    expect(q.spec.typed).toBe('ON AIR');
    expect(q.lines[0]).toBe(expectedSheetText('steps-spec.keys', { service: 'mars' }));
    expect(q.lines.join('\n')).toContain(t('step.attest.first_on_air'));
    expect(r.ops().at(-1)).toEqual({ cmd: 'step_prepare', step: 'first_on_air', service: SVC });
    expect((await r.steps()).held).toMatchObject({ step: 'first_on_air', channel: 'PRAC-A', service: SVC });
    await r.c.yes(q);
    expect(r.ops().at(-1)).toMatchObject({ cmd: 'step_confirm', answer: 'ON AIR', confirm: 'Y' });
    expect(r.notes.at(-1)).toMatch(markerPattern(t('step.air-keyed-s', { name: stepLabel('first_on_air'), ks: 5.4, unkey: 'sent' }), 'ON_AIR_ENABLED'));
    v = await r.steps();
    expect(v.next).toBeNull();
    // Every step but ALE ANSWER, a grant this test does not give.
    expect(v.rows.filter((x) => x.step !== 'ale_answer').every((x) => x.ok)).toBe(true);
    m = await make(r, 'first_on_air');
    expect(m.note).toBe(t('steps-spec.refused', { label: stepLabel('first_on_air') }) + ': the station controller: the first on-air key is already recorded on this station');
    // The screen asks only its own steps: no bench or PTT line prepare went to the core.
    expect(r.ops().filter((o) => o.cmd === 'step_prepare').map((o) => (o as { step?: string }).step)).toEqual(['first_on_air', 'dummy_load', 'first_on_air', 'first_on_air']);
  });

  it("a wrong answer is the core's own refusal: the token is spent and the controller's claim released", async () => {
    const r = rig();
    await make(r, 'dummy_load');
    r.core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    r.core.steps.pttAt = Date.now();
    const p = await r.api.step_prepare({ step: 'first_on_air', service: SVC });
    expect((await r.steps()).held).not.toBeNull();
    await new Promise((x) => setTimeout(x, 600));
    const c = await withYes(() => r.api.step_confirm({ prepare_id: String(p.prepare_id), answer: 'yes', confirm: 'Y' }, true));
    expect(c.ok).toBe(false);
    expect(String(c.error)).toMatch(/^the typed answer is not the step's/);
    expect((await r.steps()).held).toBeNull();
    const again = await withYes(() => r.api.step_confirm({ prepare_id: String(p.prepare_id), answer: 'ON AIR', confirm: 'Y' }, true));
    expect(String(again.error)).toMatch(/^no such step dialog held/);
    expect(r.core.steps.onAirAt).toBeNull(); // nothing keyed
  });

  it('step_confirm goes only after the y (sendGate); training and EMCON refuse as the core says', async () => {
    const r = rig();
    const p = await r.api.step_prepare({ step: 'dummy_load' });
    expect((await r.api.step_confirm({ prepare_id: String(p.prepare_id), answer: 'DUMMY LOAD', confirm: 'Y' }, false)).no_yes).toBe(true);
    expect(r.ops().map((x) => x.cmd)).toEqual(['step_prepare']);
    r.core.emcon = true;
    const m = await make(r, 'first_on_air');
    expect(m.note).toBe(t('steps-spec.refused', { label: stepLabel('first_on_air') }) + ': EMCON is on: a step that keys is not prepared');
    r.core.emcon = false;
    r.core.training = true;
    expect((await r.api.steps()).error).toBe("training: the station's steps are not taken in practice");
  });

  it("a key that ended badly keeps exit, keyed, keyed_s and unkey at the top; an unanswered key's result is unknown", async () => {
    const r = rig();
    await make(r, 'dummy_load');
    r.core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    r.core.steps.pttAt = Date.now();
    r.core.steps.keyResult = 'cut';
    let m = await make(r, 'first_on_air');
    expect(m.note).toBe(t('step.keyed-then-s', { name: stepLabel('first_on_air'), ks: 2.1, why: 'the station controller: keyed, then cut short: EMCON is on', unkey: 'sent' }));
    r.core.steps.keyResult = 'keyed';
    r.core.steps.silent = null;
    r.ask(stepSpec('first_on_air', SVC, () => undefined));
    await r.asked();
    r.core.steps.silent = 'unanswered';
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('step.unknown-result', {
      name: stepLabel('first_on_air'),
      why: "the station controller isn't answering (no reply in 160 s): the result is unknown: read steps before stepping again",
    }));
    r.core.steps.silent = null;
    r.core.steps.held = null;
    r.ask(stepSpec('first_on_air', SVC, () => undefined));
    await r.asked();
    r.core.steps.silent = 'unreached';
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('step.not-done-why', { name: stepLabel('first_on_air'), why: "the station controller isn't answering: no reply in 45 s; not sent" }));
    m = await make(r, 'dummy_load');
    expect(m.note).toBe(t('steps-spec.refused', { label: stepLabel('dummy_load') }) + ": the station controller isn't answering: no reply in 45 s; not prepared");
  });
});

describe('steps answers while a step that keys is pending (core dbbece9: its step_confirm waits on its own thread)', () => {
  it('during a first on-air key, steps shows the step held and ordered, before the key\'s answer comes', async () => {
    const r = rig();
    await make(r, 'dummy_load');
    r.core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    r.core.steps.pttAt = Date.now();
    r.core.steps.keyMs = 800;
    r.ask(stepSpec('first_on_air', SVC, () => undefined));
    await r.asked();
    let answered = 0;
    const t0 = Date.now();
    const key = r.c.yes(r.c.open!).then(() => { answered = Date.now(); });
    // After the y's own wait (KEY_MIN_MS) the confirm is sent; the poll is answered while it waits.
    await new Promise((x) => setTimeout(x, 700));
    const v = await r.steps();
    const polled = Date.now();
    expect(answered).toBe(0);
    expect(v.held).toMatchObject({ step: 'first_on_air', state: 'ordered' });
    expect(v.rows.find((x) => x.step === 'first_on_air')!.ok).toBe(false); // the key has not ended
    // A cancel while the key runs is the controller's refusal; the claim is released when it ends.
    expect(String((await r.api.step_cancel('SP-none')).error)).toBe("the station controller: the step's key is under way: it is released when the key ends");
    await key;
    expect(answered).toBeGreaterThan(polled);
    expect(answered - t0).toBeGreaterThanOrEqual(600 + 800 - 50);
    expect(r.notes.at(-1)).toMatch(markerPattern(t('step.air-keyed-s', { name: stepLabel('first_on_air'), ks: 5.4, unkey: 'sent' }), 'ON_AIR_ENABLED'));
    const after = await r.steps();
    expect(after.held).toBeNull();
    expect(after.rows.find((x) => x.step === 'first_on_air')!.ok).toBe(true);
  });
});

describe('the steps reply, read', () => {
  it("the core's refusal (6a92bde) and the nested one (d158496) both give why and no state", () => {
    const top = stepsView({ ok: false, error: 'the station controller: gale-key did not answer (timed out)', reason: 'gale-key did not answer (timed out)' });
    expect(top).toMatchObject({ ok: false, why: 'the station controller: gale-key did not answer (timed out)', rows: [] });
    const nested = stepsView({ ok: true, steps: { ok: false, reason: 'gale-key did not answer (timed out)' } });
    expect(nested).toMatchObject({ ok: false, why: t('step.controller-refused', { reason: 'gale-key did not answer (timed out)' }), rows: [] });
  });
  it('no frequency or call is shown; the audio tone is', () => {
    expect(stepText('This keys the radio into the dummy load: a 1000 Hz tone for 5 s on PRAC-A (mars), PTT rts.')).toBe(
      'This keys the radio into the dummy load: a 1000 Hz tone for 5 s on PRAC-A (mars), PTT rts.');
    expect(stepText('the radio is at 14.10456 MHz')).not.toMatch(/14\.10456|MHz/);
    expect(stepText('a 14100000 Hz tone')).not.toMatch(/14100000/);
    const v = stepsView({ ok: true, steps: { ok: true, ptt: 'rts', dummy_load: { ok: false, why: 'the dial is 7102000' }, next: 'dummy_load' } });
    expect(JSON.stringify(v)).not.toMatch(/7102000/);
    expect(stepResult('dummy_load', { ok: false, error: 'the station controller: at 3.5967 MHz' }).text).not.toMatch(/3\.5967/);
  });
});

describe.each([false, true])('the STEPS screen, head profile %s', (head) => {
  it('opens from SETTINGS with p, lists the operator\'s three steps (not bench or the PTT line), and on the head profile each says why', async () => {
    const core = new StubCore();
    if (head) core.headProfile();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'SETTINGS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('action-p')).toBeTruthy());
    fireEvent.keyDown(window, { key: 'p' });
    await waitFor(() => expect(screen.getByTestId('screen-STEPS')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('steps').textContent).toContain(expectedSheetText('step.label.dummy_load')));
    // The labels are listed before the first read too (each with the not-read-yet why), so wait for the read itself.
    await waitFor(() => expect(screen.queryByTestId('steps-why')).toBeNull());
    const t = screen.getByTestId('steps').textContent ?? '';
    for (const n of OPERATOR_STEPS) expect(t).toContain(stepLabel(n));
    // Alex, 2026-12-04: bench and the PTT line are the engineering kiosk's, not rows here.
    for (const n of ENGINEERING_STEPS) expect(t).not.toContain(stepLabel(n));
    expect(screen.getByTestId('steps').querySelectorAll('[data-id]').length).toBe(3);
    if (head) {
      // #30 (Har): the controller makes the dummy-load step itself; the other rows do not apply, each with its why
      // (ALE ANSWER's in the controller's words: the radio keys no ALE).
      expect(screen.queryByTestId('steps-why')).toBeNull();
      expect(t).toContain(HEAD_DUMMY_WHY);
      expect(t).toContain(HEAD_WHY.first_on_air);
      expect(t).not.toContain(HEAD_WHY.bench);
      expect(t).not.toContain(HEAD_WHY.ptt_line);
      expect(t).toContain(HEAD_ALE_WHY);
      expect(t.split(expectedSheetText('step.not-here')).length - 1).toBe(2);
      await waitFor(() => expect(screen.getByTestId('steps-head').textContent).toContain(expectedSheetText('steps-head')));
      expect(screen.getByTestId('steps-head').textContent).toContain(nextLine('dummy_load', false, true));
      expect(screen.queryByTestId('steps-next')).toBeNull();
      expect(screen.getByTestId('action-Enter')).toBeTruthy();
      expect(screen.queryByTestId('action-v')).toBeNull();
      expect(screen.queryByTestId('steps-note')).toBeNull();
    } else {
      expect(screen.getByTestId('steps-next').textContent).toContain(nextLine('dummy_load'));
      expect(t).toContain(nextNotDone());
    }
    // Opening the screen asks nothing of the controller but steps.
    expect(core.calls.filter((c) => c.cmd.startsWith('step_'))).toEqual([]);
  });
});

describe('the STEPS screen reads "every step is done" from the rows; on air, the bench rows are bench work only', () => {
  const hour = 3600_000;
  const shown = () => screen.getByTestId('steps-next').textContent ?? '';
  const row = (id: string) => screen.getByTestId('steps').querySelector(`[data-id="${id}"]`)?.textContent ?? '';

  it('before the first on-air key: a voided interlock, then a stale bench, is next, and every step is never said done above them', async () => {
    const core = new StubCore();
    core.steps.dummyAt = Date.now() - 2 * hour;
    core.steps.antennaChanged = true; // void
    core.steps.bench = { at: Date.now() - 60_000, result: 'keyed', service: SVC, channel: 'PRAC-A' };
    core.steps.pttAt = Date.now() - hour;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(shown()).toContain(nextLine('dummy_load')));
    expect(shown()).not.toMatch(/Every step is done|On air/);
    expect(row('dummy_load')).toContain(nextNotDone());
    expect(stepsView(await makeApi(new StubTransport(core, 0)).steps()).next).toBe('dummy_load');
    core.steps.dummyAt = Date.now();
    core.steps.antennaChanged = false;
    core.steps.bench = { at: Date.now() - hour - 60_000, result: 'keyed', service: SVC, channel: 'PRAC-A' };
    fireEvent.keyDown(window, { key: 'g' });
    // The bench key is next, and is not a row here: the line says where it is made.
    await waitFor(() => expect(shown()).toContain(nextLine('bench', true)));
    expect(row('bench')).toBe('');
    expect(screen.getByTestId('steps').textContent).not.toContain('NEXT:');
    core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    core.steps.pttAt = null;
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(shown()).toContain(nextLine('ptt_line', true)));
    core.steps.pttAt = Date.now();
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(shown()).toContain(nextLine('first_on_air')));
    expect(row('first_on_air')).toContain(nextNotDone());
  });

  it('on air: next skips the dummy-load and bench steps, which read "for bench work only", and the line says on air', async () => {
    const core = new StubCore();
    core.steps.dummyAt = Date.now() - 2 * hour;
    core.steps.antennaChanged = true; // void
    core.steps.bench = { at: Date.now() - 2 * hour, result: 'keyed', service: SVC, channel: 'PRAC-A' }; // stale
    core.steps.pttAt = Date.now() - hour;
    core.steps.onAirAt = Date.now() - hour;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(shown()).toContain(expectedSheetText('steps-next.air').trim()));
    expect(shown()).toContain(expectedSheetText('steps-next.holds'));
    expect(shown()).toContain(expectedSheetText('steps-next.bench', {
      steps: [stepName('dummy_load'), stepName('bench', true)].join(', '),
    }).trim());
    expect(shown()).not.toMatch(/Every step is done|Next:|Not done/);
    expect(row('dummy_load')).toContain(expectedSheetText('step.bench-only'));
    expect(row('bench')).toBe(''); // not a row here
    expect(row('first_on_air')).toContain(expectedSheetText('step.state-done'));
    expect(stepsView(await makeApi(new StubTransport(core, 0)).steps()).next).toBeNull();
    // Every row holds: then, and only then, every step is done.
    core.steps.dummyAt = Date.now();
    core.steps.antennaChanged = false;
    core.steps.bench = { at: Date.now(), result: 'keyed', service: SVC, channel: 'PRAC-A' };
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(shown()).toContain(expectedSheetText('steps-next.all-done')));
    expect(shown()).toContain(expectedSheetText('steps-next.air').trim());
    expect(row('dummy_load')).not.toContain('for bench work only');
  });
});

describe('STEPS on a radio head (#30): the dummy-load step opens the unit gate; the other steps do not apply', () => {
  const row = (id: string) => screen.getByTestId('steps').querySelector(`[data-id="${id}"]`)?.textContent ?? '';

  it('the dummy-load step is made as on a gale-key station: prepared, its own question and typed answer, then the interlock holds', async () => {
    const r = rig(true);
    expect((await r.steps()).next).toBe('dummy_load');
    const { q, note } = await make(r, 'dummy_load');
    expect(q?.spec.question).toBe("The radio's antenna output goes to a dummy load, now.");
    expect(q?.spec.typed).toBe('DUMMY LOAD');
    expect(q?.lines.join('\n')).toContain(expectedSheetText('step.attest.dummy_load'));
    expect(r.ops().map((o) => o.cmd)).toEqual(['step_prepare', 'step_confirm']);
    expect(note).toMatch(markerPattern(t('step.done', { name: stepLabel('dummy_load') }), 'DUMMY_LOAD_CONFIRMED'));
    const v = await r.steps();
    expect(v.next).toBeNull();
    const d = v.rows.find((x) => x.step === 'dummy_load')!;
    expect([d.ok, d.applies, d.attested, d.left_s]).toEqual([true, true, 'agent', null]);
  });

  it('a step that does not apply is never prepared: Enter on its row says why, and asks the core nothing', async () => {
    const core = new StubCore();
    core.headProfile();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(row('first_on_air')).toContain(expectedSheetText('step.not-here')));
    fireEvent.click(screen.getByTestId('steps').querySelector('[data-id="first_on_air"]')!);
    fireEvent.keyDown(window, { key: 'Enter' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.filter((c) => c.cmd.startsWith('step_'))).toEqual([]);
    expect(row('first_on_air')).toContain(HEAD_WHY.first_on_air);
    expect(row('bench')).toBe('');
    // The stub's own refusal, had a prepare been sent: the controller's why, as the core passes it.
    const api = makeApi(new StubTransport(core, 0));
    const p = await api.call('step_prepare', { step: 'bench', service: SVC });
    expect(p.ok).toBe(false);
    expect(String(p.error)).toBe(`the station controller: ${HEAD_WHY.bench}`);
  });

  it('the interlock holding past the hour, voided by an antenna change, and the dry-run note read on the screen', async () => {
    const hour = 3600_000;
    const core = new StubCore();
    core.headProfile();
    core.steps.dummyAt = Date.parse('2026-11-30T06:00:00Z');
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('steps-head').textContent).toContain(expectedSheetText('steps-head.holds', {
      holds: expectedSheetText('step.dummy-holds-when', { when: '2026-11-30 06:00Z' }),
    }).trim()));
    expect(row('dummy_load')).toContain(expectedSheetText('step.dummy-holds-when', { when: '2026-11-30 06:00Z' }));
    expect(row('dummy_load')).not.toMatch(/left/);
    const older = Date.now() - 30 * hour;
    core.steps.dummyAt = older; // a day and more: it still holds
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(row('dummy_load')).not.toContain('2026-11-30 06:00Z'));
    expect(row('dummy_load')).toContain(t('step.dummy-holds-when', { when: new Date(older).toISOString().slice(0, 16).replace('T', ' ') + 'Z' }));
    core.steps.antennaChanged = true; // void
    core.steps.headDry = true;
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(screen.getByTestId('steps-head').textContent).toContain(nextLine('dummy_load', false, true)));
    expect(row('dummy_load')).toContain(nextNotDone());
    expect(row('dummy_load')).toContain(ANTENNA_CHANGED);
    expect(screen.getByTestId('steps-note').textContent).toBe(HEAD_DRY_NOTE);
  });
});

describe('the round-trip test (Run test, r): one question, then y; the dummy load is only read', () => {
  const rt = (r: ReturnType<typeof rig>) => r.core.calls.filter((x) => x.cmd === 'roundtrip_start');

  it('y starts the run through roundtrip_start; no DUMMY LOAD is asked or typed; the summary shows when it ends', async () => {
    const r = rig();
    r.core.steps.dummyAt = Date.now();
    r.core.roundtrip.runMs = 50;
    let done = 0;
    // The spec Steps.tsx asks (the screen test below opens it from r).
    r.ask({ title: rtTitle(), lines: rtLines(), question: rtQuestion(), gate: 'traffic', service: 'none',
      act: async () => { done++; return rtNote(await r.api.roundtrip_start({ confirm: 'Y' })); } });
    await r.asked();
    const q = r.c.open!;
    expect(q.spec.question).toBe(expectedSheetText('rt.question'));
    expect(q.spec.typed).toBeUndefined();
    expect(rt(r)).toEqual([]);                       // nothing before the y
    await r.c.yes(q);
    expect(rt(r)).toHaveLength(1);
    expect(r.notes.at(-1)).toBe(expectedSheetText('rt.started'));
    expect(done).toBe(1);
    expect(r.ops()).toEqual([]);                     // no step is made: the dummy load is never asked
    expect((await r.api.roundtrip_status()).unit).toBe('activating');
    await new Promise((x) => setTimeout(x, 80));
    const st = await r.api.roundtrip_status();
    expect(st.unit).toBe('inactive');
    expect((st.last as { result: string; text: string }).result).toBe('pass');
    expect((st.last as { text: string }).text).toMatch(/^PASS stage3-roundtrip.suite T3 run /);
  });

  it('without the y, roundtrip_start never reaches the core', async () => {
    const r = rig();
    r.core.steps.dummyAt = Date.now();
    const refused = await r.api.roundtrip_start({ confirm: 'Y' });
    expect(refused.ok).toBe(false);
    expect(refused.no_yes).toBe(true);
    expect(rt(r)).toEqual([]);
  });

  it('the core refuses a start while the dummy load is not confirmed, in training and under EMCON', async () => {
    const r = rig();
    const start = () => withYes(() => r.api.roundtrip_start({ confirm: 'Y' }));
    expect(String((await start()).error)).toContain('the dummy load is not confirmed on this station');
    r.core.steps.dummyAt = Date.now();
    r.core.emcon = true;
    expect(String((await start()).error)).toContain('EMCON');
    r.core.emcon = false;
    r.core.training = true;
    expect(String((await start()).error)).toContain('training');
  });

  it('on the screen: r with the dummy load not confirmed points at STEPS and asks nothing; confirmed, r asks the one question', async () => {
    const core = new StubCore();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('rt-unit').textContent).toContain(expectedSheetText('rt-unit.dummy-no')));
    expect(screen.getByTestId('rt-last').textContent).toContain(expectedSheetText('steps-rt-when', { which: expectedSheetText('steps-rt-when.last'), what: 'no run yet' }));
    fireEvent.keyDown(window, { key: 'r' });
    await waitFor(() => expect(document.body.textContent).toContain(expectedSheetText('rt-say.no-dummy')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    core.steps.dummyAt = Date.now();
    core.roundtrip.last = { run_id: '20261130T120000Z', tier: 'T3', result: 'pass', started: 's', ended: 'e', first_failure: null, text: 'PASS stage3-roundtrip.suite T3 run 20261130T120000Z (160 s)\n' };
    fireEvent.keyDown(window, { key: 'g' });
    await waitFor(() => expect(screen.getByTestId('rt-unit').textContent).toContain(expectedSheetText('rt-unit.dummy-ok')));
    expect(screen.getByTestId('rt-last-text').textContent).toContain('PASS stage3-roundtrip.suite T3 run 20261130T120000Z');
    fireEvent.keyDown(window, { key: 'r' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(rtQuestion()));
    expect(core.calls.filter((x) => x.cmd === 'roundtrip_start')).toEqual([]);
  });

  it("on Har (no round-trip unit): no Run test entry and no panel; r does nothing; the core refuses a start in its words", async () => {
    const core = new StubCore();
    core.headProfile();
    core.steps.dummyAt = Date.now();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(core.calls.some((x) => x.cmd === 'roundtrip_status')).toBe(true));
    await waitFor(() => expect(screen.getByTestId('steps-head').textContent).toContain(t('step.dummy-holds-when', { when: new Date(core.steps.dummyAt!).toISOString().slice(0, 16).replace('T', ' ') + 'Z' })));
    expect(screen.queryByTestId('roundtrip')).toBeNull();
    expect(document.body.textContent).not.toContain(keyWords('steps', 'run-test').label);
    fireEvent.keyDown(window, { key: 'r' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    const api = makeApi(new StubTransport(core, 0));
    const st = await api.roundtrip_status();
    expect([st.unit, st.unit_why]).toEqual([null, 'this station has no round-trip unit']);
    expect(String((await withYes(() => api.roundtrip_start({ confirm: 'Y' }))).error)).toBe('this station has no round-trip unit');
    expect(core.calls.filter((x) => x.cmd === 'roundtrip_start')).toHaveLength(1);
  });

  // #40: systemd reports the running unit as activating (Type=oneshot) or active; both are running.
  it.each(['active', 'activating'] as const)('unit %s: the panel says running, r says so and asks nothing', async (unit) => {
    const core = new StubCore();
    core.steps.dummyAt = Date.now();
    core.roundtrip.unit = unit;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('rt-unit').textContent).toContain(expectedSheetText('rt-unit.running')));
    expect(screen.getByTestId('rt-unit').textContent).not.toContain(expectedSheetText('rt-unit.idle'));
    fireEvent.keyDown(window, { key: 'r' });
    await waitFor(() => expect(document.body.textContent).toContain(expectedSheetText('rt-say.running')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.filter((x) => x.cmd === 'roundtrip_start')).toEqual([]);
  });

  it.each(['active', 'activating'] as const)('unit %s: the stub core refuses a start, as the core does', async (unit) => {
    const r = rig();
    r.core.steps.dummyAt = Date.now();
    r.core.roundtrip.unit = unit;
    const got = await withYes(() => r.api.roundtrip_start({ confirm: 'Y' }));
    expect([got.ok, got.error]).toEqual([false, 'a round-trip test is already running']);
    expect(r.core.roundtrip.unit).toBe(unit);
  });

  it('on Gangleri the entry is offered: Run test is on the screen', async () => {
    const core = new StubCore();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('roundtrip')).toBeTruthy());
    expect(document.body.textContent).toContain(keyWords('steps', 'run-test').label);
  });
});

// ALE ANSWER (Alex, 2026-11-30: "it should grant ale like we grant dummy load"): the sixth step of the
// core, a row of STEPS walked as DUMMY LOAD is: Enter on the row, the controller's question, the typed
// answer ALE ANSWER, then y; it grants the standing mode ale in one service. Where the row does not
// apply, it says why in the controller's words.
describe('STEPS: ALE ANSWER, granted as DUMMY LOAD is confirmed', () => {
  it('its question and typed answer are the controller\'s; the y grants ale in the service the row names', async () => {
    const r = rig();
    const row = (await r.steps()).rows.find((x) => x.step === 'ale_answer')!;
    expect(row).toMatchObject({ ok: false, applies: true, services: ['amateur'], granted: [] });
    r.ask(stepSpec('ale_answer', 'amateur', () => undefined));
    await r.asked();
    const q = r.c.open!;
    expect(r.ops()).toEqual([{ cmd: 'step_prepare', step: 'ale_answer', service: 'amateur' }]);
    expect(q.spec.question).toBe(ALE_ANSWER_QUESTION);
    expect(q.spec.typed).toBe('ALE ANSWER');
    expect(q.lines[0]).toBe(expectedSheetText('steps-spec.ale', { service: 'amateur' }));
    expect(q.lines.join('\n')).toContain(expectedSheetText('step.attest.ale_answer'));
    await r.c.yes(q);
    expect(r.ops().at(-1)).toEqual({ cmd: 'step_confirm', prepare_id: q.prepareIds[0], answer: 'ALE ANSWER', confirm: 'Y' });
    expect(r.notes.at(-1)).toBe(t('step.done', { name: stepLabel('ale_answer') }));
    expect(r.core.standing.has('ale')).toBe(true);
    const now = (await r.steps()).rows.find((x) => x.step === 'ale_answer')!;
    expect(now).toMatchObject({ ok: true, granted: ['amateur'], detail: 'granted in amateur' });
  });

  it('the service: the one picked with v when the row names it, else the first not granted', () => {
    const base = (f: Partial<Parameters<typeof aleService>[0]>) => ({ ...stepsView(null).rows[0], step: 'ale_answer', label: '', ok: false, why: '', when: '', age_s: null, left_s: null, attested: '', detail: '', services: [], granted: [], applies: true, ...f }) as Parameters<typeof aleService>[0];
    expect(aleService(base({ services: ['amateur', 'mars'] }), 'mars')).toBe('mars');
    expect(aleService(base({ services: ['amateur', 'mars'], granted: ['amateur'] }), 'other')).toBe('mars');
    expect(aleService(base({ services: [] }), 'mars')).toBe('mars');
  });

  it('EMCON refuses it, and nothing is asked', async () => {
    const r = rig();
    r.core.emcon = true;
    r.ask(stepSpec('ale_answer', 'amateur', () => undefined));
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain('EMCON is on: the ALE answer is not granted until it is off');
    expect(r.core.standing.has('ale')).toBe(false);
  });

  it.each([false, true])('on the screen (head profile %s): the row, and Enter on it', async (head) => {
    const core = new StubCore();
    if (head) core.headProfile();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'STEPS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('steps').textContent).toContain(expectedSheetText('step.label.ale_answer')));
    fireEvent.keyDown(window, { key: 'End' });
    fireEvent.keyDown(window, { key: 'Enter' });
    if (head) {
      // The row does not apply: the controller's why, and no question.
      await waitFor(() => expect(document.body.textContent).toContain(t('steps-say.no-apply', { label: stepLabel('ale_answer'), why: HEAD_ALE_WHY })));
      expect(screen.queryByTestId('confirm')).toBeNull();
      expect(core.calls.some((x) => x.cmd === 'step_prepare')).toBe(false);
    } else {
      await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(ALE_ANSWER_QUESTION));
      expect(screen.getByTestId('confirm-typed')).toBeTruthy();
      expect(core.calls.filter((x) => x.cmd === 'step_prepare').map((x) => x.service)).toEqual(['amateur']);
    }
  });
});
