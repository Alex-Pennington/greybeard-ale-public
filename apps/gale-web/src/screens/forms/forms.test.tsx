// Forms, traffic and keymaster (C11-C13) against the stub core: which question each form gets
// (gale_term.py:2731-2741, 3270-3300), the forms list and editor, template edit and put-back, and
// KEYS' accept with a typed fingerprint, refuse and card check (gale_term.py:3532-3583). jsdom's
// events are untrusted, so a yes is proven by running the asked act, as the other screen tests do.
import { t as expectedSheetText } from '../../sheet';
import { withYes } from '../../core/yes';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { makeApi } from '../../core/api';
import { CHANGING } from '../../core/calls';
import type { ConfirmSpec } from '../../confirm/controller';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { askSubmit, askTemplatePut, askTemplateReset, BUILT_IN_ACTION, coreValue, formDestinations, formGate, formRequest, valueLines, type FormAction, type FormField } from './gates';
import { fingerprintProblem, noPaste } from '../keys/fingerprint';
import { usableId } from '../radio/Captures';
import { checkSource } from '../../core/calls.guard';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { formRows } from './Forms';
import { resultLines, startValues } from './FormEdit';
import { askAccept, askCardCheck, askRefuse, keyRows } from '../keys/acts';
import { t as sheetT } from '../../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', layer: 'station', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const id = () => screen.getByTestId('screen-id').textContent;
const help = () => screen.getByTestId('help-line').textContent;
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));

/** An ask that keeps the question, to run its check and act as the Confirmer would after a y. */
function asker() {
  const asked: ConfirmSpec[] = [];
  return { asked, ask: (s: ConfirmSpec) => void asked.push(s) };
}
async function yes(spec: ConfirmSpec) {
  if (spec.check) {
    const c = await spec.check();
    if (!c.ok) return { checked: c.text };
  }
  // As the Confirmer runs it after the y: a burst send's write (its ids aside), else the act.
  const r = await withYes(async () => (spec.write ? spec.write() : spec.act!()));
  return 'ids' in r ? { text: r.text, ...(r.error ? { error: r.error } : {}) } : r;
}
const lines = (spec: ConfirmSpec) => (typeof spec.lines === 'function' ? spec.lines('greybeard-ale 110a 600S via gale-tx') : spec.lines);

describe('which question a form gets (gale_term.py:2731-2741, 3277-3300)', () => {
  it('queued-traffic forms take the traffic gate; net_tape only unless send goes as N', () => {
    for (const f of ['BUNDLE_SEND', 'CARD_SEND', 'PARTS_ASK', 'PARTS_REPEAT', 'PARTS_QUEUE']) expect(formGate(f, 'built in', {}).kind, f).toBe('traffic');
    expect(formGate('NET_TAPE', 'built in', { send: 'Y' }).kind).toBe('traffic');
    expect(formGate('NET_TAPE', 'built in', { send: '' }).kind).toBe('traffic');
    expect(formGate('NET_TAPE', 'built in', { send: 'n' }).kind).toBe('plain');
  });
  it('a keymaster acceptance names its station; card_check only unless keymaster goes as N', () => {
    expect(formGate('KEYMASTER', 'built in', { station: 'AAM495', answer: 'ACCEPT' })).toEqual({ kind: 'keymaster', action: 'keymaster_accept', station: 'AAM495' });
    expect(formGate('KEYMASTER', 'built in', { station: 'AAM495', answer: '' }).kind).toBe('keymaster');
    expect(formGate('KEYMASTER', 'built in', { station: 'AAM495', answer: 'REFUSE' }).kind).toBe('refuse');
    expect(formGate('CARD_CHECK', 'built in', { station: 'AAM493', keymaster: 'Y' }).kind).toBe('keymaster');
    expect(formGate('CARD_CHECK', 'built in', { station: 'AAM493', keymaster: '' }).kind).toBe('keymaster');
    expect(formGate('CARD_CHECK', 'built in', { station: 'AAM493', keymaster: 'N' }).kind).toBe('plain');
  });
  it('template changes, plain forms, and fail-closed for any form not built in', () => {
    expect(formGate('FORM_EDIT', 'built in', {}).kind).toBe('template');
    expect(formGate('FORM_RESET', 'built in', {}).kind).toBe('template');
    expect(formGate('BOOK', 'built in', {}).kind).toBe('plain');
    expect(formGate('BOOK', 'edited here', {}).kind).toBe('unknown');
    expect(formGate('BOOK', 'from bundle NCS-A', {}).kind).toBe('unknown');
    expect(formGate('WX_NET', 'built in', {}).kind).toBe('unknown');
    // Every built-in form of 0fb6c5b is named (forms/*.form).
    expect(Object.keys(BUILT_IN_ACTION).sort()).toEqual(['BACKUP', 'BOOK', 'BUNDLE_LOAD', 'BUNDLE_MAKE', 'BUNDLE_SEND', 'CARD_CHECK', 'CARD_LOAD', 'CARD_SAVE', 'CARD_SEND', 'CHANNEL', 'FORM_EDIT', 'FORM_RESET', 'HANDOUT_LOAD', 'KEYMASTER', 'KEY_OPEN', 'NET_TAPE', 'PARTS_ASK', 'PARTS_QUEUE', 'PARTS_REPEAT', 'RESTORE', 'SCHEDULE', 'SETUP']);
  });
  it('a field never overrides the request\'s own names', () => {
    expect(formRequest('BOOK', { name: 'X', cmd: 'purge', form: 'OTHER', expect_store: 'training', rid: '9' })).toEqual({ form: 'BOOK', name: 'X' });
  });
});

describe('form_submit after one question, against the stub', () => {
  const api = (core = new StubCore()) => ({ core, api: makeApi(new StubTransport(core, 0)) });
  const fieldsOf = async (a: ReturnType<typeof makeApi>, form: string) => (await a.form_get({ form })).fields as FormField[];
  it('CARD_SEND: the traffic gate, the core\'s check first, then the card is queued', async () => {
    const { core, api: a } = api();
    const fields = await fieldsOf(a, 'CARD_SEND');
    const { asked, ask } = asker();
    let res: unknown = null;
    askSubmit(ask, a, { form: 'CARD_SEND', title: 'Send your card', origin: 'built in', fields, values: { to: 'AAM492' }, fixed: {}, service: 'mars', serviceText: 'MARS (picked: AAM492 is not in the address book)', refuse: () => {}, after: (r) => { res = r; } });
    expect(asked[0].gate).toBe('traffic');
    // The send's service is named in the question, and is the service the Confirmer judges.
    expect(lines(asked[0])).toContain(sheetT('forms-gates.service-line', { service: 'MARS (picked: AAM492 is not in the address book)' }));
    expect((asked[0].service as unknown as { items: unknown[] }).items).toEqual(['mars']);
    expect(lines(asked[0]).join('\n')).toContain(`card_send queues traffic for the air, ${sheetT('forms-gates.wav-not-keyed')}`);
    expect(asked[0].question).toBe(sheetT('forms-gates.queue-question'));
    const out = await yes(asked[0]);
    expect(out).toMatchObject({ text: sheetT('forms-gates.traffic-done', { form: 'CARD_SEND', action: 'card_send', wav: sheetT('forms-gates.wav-not-keyed') }) });
    expect(res).toMatchObject({ ok: true, action: 'card_send' });
    expect(core.outbox[0].to).toBe('AAM492');
    expect(core.calls.filter((c) => c.cmd === 'form_check' || c.cmd === 'form_submit').map((c) => c.cmd)).toEqual(['form_check', 'form_submit']);
    // form_submit carries the service (the core passes it to the call the form runs); the check is a read and carries none.
    expect(core.calls.find((c) => c.cmd === 'form_submit')).toMatchObject({ form: 'CARD_SEND', to: 'AAM492', service: 'mars' });
    expect(core.calls.find((c) => c.cmd === 'form_check')).not.toHaveProperty('service');
    expect(core.outbox[0].service).toBe('mars');
  });
  it('a form that queues traffic and names no service is refused before any question: none is ever assumed', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    const said: string[] = [];
    for (const [form, origin] of [['CARD_SEND', 'built in'], ['WX_NET', 'edited here']]) {
      askSubmit(ask, a, { form, title: form, origin, fields: await fieldsOf(a, form), values: { to: 'AAM492', name: 'X' }, fixed: {}, refuse: (t) => said.push(t), after: () => {} });
    }
    expect(asked).toEqual([]);
    expect(said).toEqual([
      sheetT('forms-gates.refuse-service', { form: 'CARD_SEND', verb: sheetT('forms-gates.queues') }),
      sheetT('forms-gates.refuse-service', { form: 'WX_NET', verb: sheetT('forms-gates.may-queue') }),
    ]);
    expect(core.calls.filter((c) => c.cmd === 'form_submit')).toEqual([]);
  });
  it("a form that queues nothing gets no service of the kiosk's: only its own Service field (the core's @services) is sent", async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    const fields = await fieldsOf(a, 'BOOK');
    expect(fields.find((f) => f.key === 'service')).toMatchObject({ source: '@services', required: true });
    askSubmit(ask, a, { form: 'BOOK', title: 'Station book entry', origin: 'built in', fields, values: { name: 'PRACTICE NINE', call: 'AAM499', service: 'amateur' }, fixed: {}, service: 'mars', refuse: () => {}, after: () => {} });
    await yes(asked[0]);
    expect(core.calls.find((c) => c.cmd === 'form_submit')).toMatchObject({ service: 'amateur' });
    expect(core.forms.ran.at(-1)).toMatchObject({ action: 'book_put', fields: { service: 'amateur' } });
  });
  it('the stations a form names: its station picks and its To, as the core reads them', async () => {
    const { api: a } = api();
    expect(formDestinations(await fieldsOf(a, 'CARD_SEND'), { to: 'aam492' }, {})).toBe('AAM492');
    expect(formDestinations(await fieldsOf(a, 'BUNDLE_SEND'), { to: 'AAM492 AAM493', text: 'AAM494' }, {})).toBe('AAM492 AAM493');
    expect(formDestinations(await fieldsOf(a, 'NET_TAPE'), { net: 'PRACTICE-NET', members: 'AAM493 AAM494' }, {})).toBe('AAM493 AAM494');
    expect(formDestinations(await fieldsOf(a, 'CARD_SEND'), { to: 'AAM492' }, { to: 'AAM495' })).toBe('AAM495');
    expect(formDestinations(await fieldsOf(a, 'BACKUP'), { passphrase: 'X' }, {})).toBe('');
  });
  it('a form the core says is not ready is refused inside the question, and nothing runs', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    askSubmit(ask, a, { form: 'CARD_SEND', title: 'Send your card', origin: 'built in', fields: await fieldsOf(a, 'CARD_SEND'), values: { to: '' }, fixed: {}, service: 'mars', refuse: () => {}, after: () => {} });
    expect(await yes(asked[0])).toEqual({ checked: sheetT('forms-gates.not-run', { why: sheetT('forms-gates.problem-field', { field: 'to' }) + 'To is empty.' }) });
    expect(core.forms.ran).toEqual([]);
  });
  it('KEYMASTER ACCEPT: the question names the one station; the fingerprint is the one typed', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    askSubmit(ask, a, { form: 'KEYMASTER', title: 'Accept or refuse a keymaster', origin: 'built in', fields: await fieldsOf(a, 'KEYMASTER'), values: { station: 'AAM495', answer: 'ACCEPT', fingerprint: 'M2NX 7QPL 4TRS 9WYZ', how: 'BY VOICE' }, fixed: {}, refuse: () => {}, after: () => {} });
    expect(asked[0].gate).toBeUndefined();
    expect(asked[0].question).toBe(sheetT('keys-acts.accept-question', { station: "AAM495" }));
    expect(lines(asked[0])[0]).toBe(sheetT('keys-acts.accept-line', { station: "AAM495" }));
    await yes(asked[0]);
    expect(core.forms.cards.find((c) => c.station === 'AAM495')).toMatchObject({ checked: true, keymaster: true });
  });
  it('a form changed on this box is fail-closed: the traffic gate, and it says why', async () => {
    const { api: a } = api();
    const { asked, ask } = asker();
    const got = await a.form_get({ form: 'WX_NET' });
    askSubmit(ask, a, { form: 'WX_NET', title: 'Weather net report', origin: 'edited here', fields: got.fields as FormField[], values: { name: 'X', note: '' }, fixed: { note: 'SET BY THE FORM' }, actions: got.actions as FormAction[], service: 'mars', refuse: () => {}, after: () => {} });
    expect(asked[0].gate).toBe('traffic');
    expect(lines(asked[0])[0]).toMatch(/can't tell what it runs/);
    expect(lines(asked[0])[1]).toMatch(/The core names: book_put\. Any form may queue traffic for the air, accept a keymaster, delete stored messages \(purge\) or drop traffic \(cancel\)/);
    // Review N10: the strongest kind: the traffic gate and the core's check inside the question.
    expect(asked[0].check).toBeTypeOf('function');
  });
  it('BACKUP: a secret is never in the question, and the backup text never in the result', async () => {
    const { api: a } = api();
    const fields = await fieldsOf(a, 'BACKUP');
    const { asked, ask } = asker();
    let res: Parameters<typeof resultLines>[0] = null;
    askSubmit(ask, a, { form: 'BACKUP', title: 'Back up', origin: 'built in', fields, values: { passphrase: 'correct horse battery', passphrase2: 'correct horse battery', out: '' }, fixed: {}, refuse: () => {}, after: (r) => { res = r; } });
    expect(lines(asked[0]).join('\n')).not.toMatch(/horse/);
    expect(lines(asked[0]).join('\n')).toContain('Passphrase: ' + sheetT('forms-gates.set-hidden'));
    await yes(asked[0]);
    expect(resultLines(res)).toEqual([sheetT('form-edit.blob-chars', { k: 'backup', n: 32 }), sheetT('form-edit.result-line', { k: 'cards', v: '3' })]);
    expect(startValues(fields)).toEqual({ passphrase: '', passphrase2: '', out: '' });
  });
  it("HANDOUT_LOAD: the opened tape's CNSA 2.0 label shows once, in the core's words", async () => {
    const { api: a } = api();
    const fields = await fieldsOf(a, 'HANDOUT_LOAD');
    const { asked, ask } = asker();
    let res: Parameters<typeof resultLines>[0] = null;
    askSubmit(ask, a, { form: 'HANDOUT_LOAD', title: 'Load a handout', origin: 'built in', fields, values: { file: '/media/stick/handout.txt' }, fixed: {}, refuse: () => {}, after: (r) => { res = r; } });
    await yes(asked[0]);
    const got = resultLines(res);
    expect(got).toContain('tape_opened: true');
    expect(got).toContain('compliance: not CNSA 2.0 compliant');
    expect(got.filter((l) => l.startsWith('cnsa2_compliant'))).toEqual([]);
  });
  it('template edit and put-back each ask once', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    askTemplatePut(ask, a, 'BOOK', 'FORM BOOK\nTITLE Station book entry\nACTION book_put\n', () => {});
    expect(asked[0].question).toBe('Change it?');
    expect(await yes(asked[0])).toEqual({ text: 'template BOOK: replaced' });
    expect(core.forms.edited.BOOK).toMatch(/^FORM BOOK/);
    askTemplateReset(ask, a, 'BOOK', () => {});
    expect(await yes(asked[1])).toEqual({ text: 'template BOOK: built in again' });
    expect(core.forms.edited.BOOK).toBeUndefined();
  });
});

describe('FORMS and FORM-EDIT on screen', () => {
  it('f lists the forms (not SETUP); Enter opens one drawn from form_get; ? is its FORM- page', async () => {
    const { core } = setup();
    key('f');
    expect(id()).toBe('FORMS');
    await screen.findByTestId('forms-list-row-0');
    expect(screen.getByTestId('forms-list').textContent).not.toMatch(/SETUP/);
    key('ArrowDown');
    key('Enter');
    expect(id()).toBe('FORM-EDIT');
    await screen.findByTestId('ff-to');
    expect(screen.getByTestId('form-gate').getAttribute('data-gate')).toBe('traffic');
    fireEvent.change(screen.getByTestId('ff-to'), { target: { value: 'AAM493' } });
    fireEvent.blur(screen.getByTestId('ff-to'));
    await waitFor(() => expect(screen.getByTestId('form-ready').textContent).toBe(sheetT('form-ready.ready')));
    key('F1');
    await waitFor(() => expect(screen.getByTestId('guide-page').getAttribute('data-page')).toBe('FORM-CARD_SEND'));
    expect(changes(core)).toEqual([]);
  });
  it('a block of text is typed in the browser; the secret fields are password boxes', async () => {
    setup({ screen: 'FORM-EDIT', form: 'BUNDLE_SEND' });
    const box = await screen.findByTestId('ff-text');
    expect(box.tagName).toBe('TEXTAREA');
    cleanup();
    setup({ screen: 'FORM-EDIT', form: 'BACKUP' });
    expect((await screen.findByTestId('ff-passphrase')).getAttribute('type')).toBe('password');
  });
  it('Ctrl+Enter on a traffic form in training is refused before any question', async () => {
    const core = new StubCore();
    core.training = true;
    setup({ screen: 'FORM-EDIT', form: 'CARD_SEND', training: true }, core);
    fireEvent.change(await screen.findByTestId('ff-to'), { target: { value: 'AAM492' } });
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(help()).toContain(sheetT('gate.training-refused')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.forms.ran).toEqual([]);
  });
  it("a traffic form shows its service: the address book's for the station it names, else the operator's pick, and form_submit carries it", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.settings.book.push({ name: 'PRACTICE THREE', kind: 'station', call: 'AAM493', ri: '', ale: '', members: [], note: '', source: 'local', service: 'mars' });
    setup({ screen: 'FORM-EDIT', form: 'CARD_SEND' }, core);
    // A station the book holds: its entry's service, and no pick.
    fireEvent.change(await screen.findByTestId('ff-to'), { target: { value: 'AAM493' } });
    await waitFor(() => expect(screen.getByTestId('form-service').textContent).toBe(sheetT('form-service', { text: sheetT('compose-service-book', { name: 'MARS' }) })));
    expect(screen.queryByTestId('ff-service')).toBeNull();
    // One it does not hold: nothing runs until the operator picks.
    fireEvent.change(screen.getByTestId('ff-to'), { target: { value: 'AAM492' } });
    key('Enter', { ctrlKey: true });
    expect(help()).toBe(sheetT('form-edit.none', { notHeld: sheetT('form-edit.not-held', { dest: 'AAM492' }), rest: sheetT('form-edit.none-pick') }));
    expect(core.calls.filter((c) => c.cmd === 'form_check' || c.cmd === 'form_submit')).toEqual([]);
    fireEvent.change(screen.getByTestId('ff-service'), { target: { value: 'mars' } });
    expect(screen.getByTestId('form-service').textContent).toBe(sheetT('form-service', { text: sheetT('compose-service-picked', { name: 'MARS', why: sheetT('form-edit.not-held', { dest: 'AAM492' }) }) }));
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('forms-gates.service-line', { service: sheetT('compose-service-picked', { name: 'MARS', why: sheetT('form-edit.not-held', { dest: 'AAM492' }) }) })));
    expect(core.calls.find((c) => c.cmd === 'form_submit')).toMatchObject({ form: 'CARD_SEND', to: 'AAM492', service: 'mars' });
  });
  it('a form that queues nothing shows no service; a traffic form says "still loading" until the address book and the services list answer', async () => {
    setup({ screen: 'FORM-EDIT', form: 'BOOK' });
    await screen.findByTestId('ff-name');
    expect(screen.queryByTestId('form-service')).toBeNull();
    cleanup();
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    t.muteReplies = true;
    t.muteCmds = ['book_list', 'services_list'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'FORM-EDIT', layer: 'station', form: 'CARD_SEND' }} />);
    fireEvent.change(await screen.findByTestId('ff-to'), { target: { value: 'AAM492' } });
    expect(screen.getByTestId('form-service').textContent).toBe(sheetT('form-service', { text: sheetT('form-edit.service-reading') }));
    key('Enter', { ctrlKey: true });
    expect(help()).toBe(sheetT('form-edit.loading'));
    expect(core.calls.filter((c) => c.cmd === 'form_submit')).toEqual([]);
  });
  it('FORM-EDIT: the bar says the first Esc checks and leaves the field and the second goes back', async () => {
    setup({ screen: 'FORMS' });
    await screen.findByTestId('forms-list-row-0');
    key('ArrowDown');
    key('Enter');
    expect(id()).toBe('FORM-EDIT');
    await screen.findByTestId('form-gate');
    const esc = screen.getByTestId('action-Escape');
    expect(esc.textContent).toMatch(/Esc Back/);
    fireEvent.mouseEnter(esc);
    expect(help()).toMatch(/first Esc checks the form.*second goes back/);
  });
  it('E opens the template in a box; R on a built-in template says there is nothing to put back', async () => {
    const { core } = setup({ screen: 'FORMS' });
    await screen.findByTestId('forms-list-row-0');
    key('ArrowDown');
    key('E');
    expect(((await screen.findByTestId('f-template')) as HTMLTextAreaElement).value).toMatch(/^FORM CARD_SEND/);
    key('Escape');
    key('R');
    expect(help()).toMatch(/CARD_SEND is the built-in template: nothing to put back/);
    expect(changes(core)).toEqual([]);
  });
  it('formRows sorts by order and leaves SETUP out', () => {
    expect(formRows({ forms: [{ id: 'B', order: 2 }, { id: 'SETUP', order: 0 }, { id: 'A', order: 1 }] }).map((f) => f.id)).toEqual(['A', 'B']);
  });
});

describe('KEYS: keymasters and cards', () => {
  const api = (core = new StubCore()) => ({ core, api: makeApi(new StubTransport(core, 0)) });
  it('keyRows: undecided first, then accepted, refused, then the cards', () => {
    const c = new StubCore();
    const km = c.forms.handle({ cmd: 'keymaster_list' });
    const cards = c.forms.handle({ cmd: 'cards_list' });
    expect(keyRows(km, cards).map((r) => `${r.kind} ${r.station}`)).toEqual(['undecided AAM495', 'accepted AAM492', 'card AAM492', 'card AAM493', 'card AAM495']);
  });
  it('accept: the typed fingerprint goes as typed; a wrong one is refused by the core and nothing changes', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    askAccept(ask, a, 'AAM495', 'XXXX XXXX XXXX XXXX', 'by voice', () => {});
    expect(asked[0].question).toBe(sheetT('keys-acts.accept-question', { station: "AAM495" }));
    expect(await yes(asked[0])).toMatchObject({ text: sheetT('keys-acts.accept-failed', {
      why: "the fingerprint doesn't match the card held for AAM495: nothing was accepted",
    }), error: true });
    expect(core.forms.undecided).toHaveLength(1);
    askAccept(ask, a, 'AAM495', 'M2NX 7QPL 4TRS 9WYZ', 'in person', () => {});
    expect(lines(asked[1])).toContain('  checked: in person');
    expect(await yes(asked[1])).toEqual({ text: sheetT('keys-acts.accepted', { station: 'AAM495', handouts: '' }) });
    expect(core.calls.filter((c) => c.cmd === 'keymaster_accept').at(-1)).toMatchObject({ station: 'AAM495', fingerprint: 'M2NX 7QPL 4TRS 9WYZ', how: expectedSheetText('keys.how-person') });
  });
  it('refuse and card check each ask once; card_check never accepts a keymaster', async () => {
    const { core, api: a } = api();
    const { asked, ask } = asker();
    askRefuse(ask, a, 'AAM495', () => {});
    expect(await yes(asked[0])).toEqual({ text: sheetT('keys-acts.refused', { station: 'AAM495', dropped: sheetT('keys-acts.handouts-dropped', { n: 1 }) }) });
    askCardCheck(ask, a, 'AAM493', 'P4ZT 8WQN 3LKM 6RVB', () => {});
    expect(await yes(asked[1])).toEqual({ text: sheetT('keys-acts.checked', { station: 'AAM493' }) });
    expect(core.calls.filter((c) => c.cmd === 'card_check').at(-1)).toMatchObject({ keymaster: 'N' });
    expect(core.forms.cards.find((c) => c.station === 'AAM493')).toMatchObject({ checked: true, keymaster: false });
  });
  it('on screen: j from the start screen; a asks for the fingerprint, never filled in from the list', async () => {
    const { core } = setup();
    key('j');
    expect(id()).toBe('KEYS');
    await screen.findByTestId('keys-list-row-0');
    expect(screen.getByTestId('keys-rally').textContent).toMatch(/1 keymaster\(s\) wait for your answer/);
    key('a');
    expect(help()).toMatch(/pick a station first/);
    key('ArrowDown');
    key('a');
    expect((screen.getByTestId('f-fingerprint') as HTMLInputElement).value).toBe('');
    key('Enter', { ctrlKey: true });
    expect(help()).toBe(sheetT('keys.go-not-accepted', { why: sheetT('keys-fp.none') }));
    expect(changes(core)).toEqual([]);
  });
});


describe('the review of cb303b7', () => {
  const api = (core = new StubCore()) => ({ core, api: makeApi(new StubTransport(core, 0)) });
  it('N4: an empty or short fingerprint is refused before any question, in a form as in KEYS', async () => {
    const { core, api: a } = api();
    const fields = (await a.form_get({ form: 'CARD_CHECK' })).fields as FormField[];
    for (const fp of ['', 'P4ZT 8WQN', 'P4ZT 8WQN 3LKM 6RV']) {
      const { asked, ask } = asker();
      let why = '';
      askSubmit(ask, a, { form: 'CARD_CHECK', title: 'Check a card', origin: 'built in', fields, values: { station: 'AAM493', fingerprint: fp, keymaster: 'N' }, fixed: {}, refuse: (t) => { why = t; }, after: () => {} });
      expect(asked, fp).toEqual([]);
      const n = fp.replaceAll(' ', '').length;
      expect(why, fp).toBe(sheetT('forms-gates.refuse-field', {
        label: 'Fingerprint read to you',
        why: n ? sheetT('keys-fp.short', { n, max: 16 }) : sheetT('keys-fp.none'),
      }));
    }
    expect(fingerprintProblem('P4ZT 8WQN 3LKM 6RVB')).toBeNull();
    expect(fingerprintProblem('p4zt8wqn3lkm6rvb')).toBeNull();
    expect(core.forms.ran).toEqual([]);
  });
  it('N5: a fingerprint box takes no paste and no drop, in KEYS and on a form', async () => {
    setup({ screen: 'FORM-EDIT', form: 'CARD_CHECK' });
    const box = await screen.findByTestId('ff-fingerprint');
    expect(fireEvent.paste(box, { clipboardData: { getData: () => 'P4ZT 8WQN 3LKM 6RVB' } })).toBe(false);
    expect(help()).toBe(noPaste());
    expect(fireEvent.drop(box)).toBe(false);
    cleanup();
    setup({ screen: 'KEYS' });
    await screen.findByTestId('keys-list-row-0');
    key('ArrowDown');
    key('a');
    expect(fireEvent.paste(screen.getByTestId('f-fingerprint'))).toBe(false);
    expect(help()).toBe(noPaste());
    fireEvent.change(screen.getByTestId('f-fingerprint'), { target: { value: 'M2NX 7QPL' } });
    key('Enter', { ctrlKey: true });
    expect(help()).toBe(sheetT('keys.go-not-accepted', { why: sheetT('keys-fp.short', { n: 8, max: 16 }) }));
  });
  it('N6: the question shows what form_submit acts on: SET wins, typed-again and WHEN fields are not sent', async () => {
    const { core, api: a } = api();
    const got = await a.form_get({ form: 'WX_NET' });
    expect(got.fixed).toEqual([{ key: 'note', value: 'SET BY THE FORM' }]);
    const { asked, ask } = asker();
    askSubmit(ask, a, { form: 'WX_NET', title: 'Weather net report', origin: String(got.origin), fields: got.fields as FormField[], values: { name: 'pr1', note: 'TYPED', service: 'mars' }, fixed: { note: 'SET BY THE FORM' }, actions: got.actions as FormAction[], service: 'mars', refuse: () => {}, after: () => {} });
    const ls = lines(asked[0]);
    expect(ls).toContain(sheetT('forms-gates.fixed-line', { label: 'Note', value: 'SET BY THE FORM', typed: sheetT('forms-gates.fixed-typed') }));
    expect(ls).toContain('  Name: PR1');
    expect(ls.join('\n')).not.toMatch(/TYPED/);
    await yes(asked[0]);
    // A form gale-web can't tell apart from a send goes with its service; the core passes it to the form's call.
    expect(core.forms.ran.at(-1)).toEqual({ action: 'book_put', fields: { note: 'SET BY THE FORM', name: 'pr1', service: 'mars' } });
    const km = (await a.form_get({ form: 'KEYMASTER' })).fields as FormField[];
    expect(valueLines(km, { station: 'AAM495', answer: 'accept', fingerprint: '', how: '' }, {}, 'answer')).toEqual([
      sheetT('forms-gates.value-line', { label: 'Station', value: 'AAM495' }),
      sheetT('forms-gates.when-line', { label: 'Your answer', value: 'ACCEPT' }),
      sheetT('forms-gates.empty-line', { label: 'Fingerprint read to you', rest: sheetT('forms-gates.empty-keeps') }),
      sheetT('forms-gates.empty-line', { label: 'How you checked it', rest: sheetT('forms-gates.empty-default', { value: 'BY VOICE' }) }),
    ]);
    const bk = (await a.form_get({ form: 'BACKUP' })).fields as FormField[];
    expect(valueLines(bk, { passphrase: 'x'.repeat(12), passphrase2: 'x'.repeat(12), out: '' }, {})[1]).toBe(sheetT('forms-gates.again-line', { label: 'Passphrase again', value: sheetT('forms-gates.typed-again'), again: 'passphrase' }));
    expect(coreValue({ key: 'k', label: 'K', kind: 'yesno' }, ' yes ')).toBe('Y');
  });
  it('N6: a built-in form whose calls the core names differently is unknown', () => {
    expect(formGate('BOOK', 'built in', {}, {}, [{ cmd: 'book_put' }]).kind).toBe('plain');
    expect(formGate('BOOK', 'built in', {}, {}, [{ cmd: 'bundle_send' }]).kind).toBe('unknown');
    expect(formGate('KEYMASTER', 'built in', { answer: 'REFUSE' }, {}, [{ cmd: 'keymaster_accept', when: 'answer=ACCEPT' }, { cmd: 'keymaster_refuse', when: 'answer=REFUSE' }]).kind).toBe('refuse');
  });
  it('N7: form_submit is traffic to the guard unless its ask says why not, and always carries a check', () => {
    const bad = (src: string) => checkSource('x.tsx', src).map((v) => v.what);
    const act = 'act: async () => { await api.form_submit({ form: "X" }); return { text: "" }; }';
    expect(bad(`ask({ title: "t", check: c, ${act} });`)).toEqual([expect.stringMatching(/queues traffic: the ask\(\) around it must say gate: 'traffic'/)]);
    expect(bad(`ask({ title: "t", gate: 'traffic', check: c, ${act} });`)).toEqual([]);
    expect(bad(`ask({ title: "t", notTraffic: 'it queues nothing', check: c, ${act} });`)).toEqual([]);
    expect(bad(`ask({ title: "t", notTraffic: '', check: c, ${act} });`)).toHaveLength(1);
    expect(bad(`ask({ title: "t", notTraffic: why, check: c, ${act} });`)).toHaveLength(1);
    expect(bad(`ask({ title: "t", gate: 'traffic', ${act} });`)).toEqual([expect.stringMatching(/must carry a check/)]);
    // gates.ts as written passes; without its traffic gate it fails.
    const file = join(import.meta.dirname, 'gates.ts');
    const text = readFileSync(file, 'utf8');
    const traffic = (t: string) => checkSource(file, t).filter((v) => /queues traffic/.test(v.what));
    expect(traffic(text)).toEqual([]);
    // Two traffic asks since gale-key (a built-in traffic form writes first; an unknown one runs
    // after its typed ID and y): each carries the gate, and taking either away is caught.
    expect(text.match(/gate: 'traffic',\n/g)).toHaveLength(2);
    expect(traffic(text.replace("gate: 'traffic',\n", ''))).toHaveLength(1);
    const i = text.lastIndexOf("gate: 'traffic',\n");
    expect(traffic(text.slice(0, i) + text.slice(i + "gate: 'traffic',\n".length))).toHaveLength(1);
  }, 60_000); // a TypeScript-program check: more than 5 s while other runs load the host
  it('N9: a capture id with a run of 4 digits or "hz" in any case is never used', () => {
    for (const id of ['cap1', 'c-12', 'rec_007']) expect(usableId(id), id).toBe(true);
    for (const id of ['7074', 'x1234y', 'HZ1', 'a-hZ', 'w1.wav', 'a/b', '']) expect(usableId(id), id).toBe(false);
  });
});
