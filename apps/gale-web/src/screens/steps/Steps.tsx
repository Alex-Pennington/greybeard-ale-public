// STEPS, the station's steps (Station layer; stage 3 item 3): the dummy load confirmed, the first
// on-air key and ALE ANSWER, in place of the root CLI steps (greybeard-ale docs/gale-tx.md, "The steps
// on the screen"; the core's docs/api.md, "Steps"). Each row shows whether the step holds, why not, who
// attested it and how old it is; the dummy load when it was confirmed (it holds until cleared). The
// next step is marked.
//
// The bench key and the PTT line (Alex, 2026-12-04: "Move bench and PTT only") are made in the
// engineering kiosk (greybeard-ale scripts/test-menu.sh e12), not here: the core keeps both steps, and
// when one of them is next or not done, the line under the title names it and says where it is made.
//
// Enter on a row asks the step: the core prepares it (for first on-air the station controller claims
// and tunes the radio), the question is the step's own, its answer is typed (DUMMY LOAD, ON AIR,
// ALE ANSWER), then the keyboard y. Every other
// close sends step_cancel (confirm/controller.ts). A step is never asked by itself: no timer, no
// default, nothing on opening the screen. Alex, 2026-11-29: an agent attests the steps, by walk.
//
// On air (the first on-air key recorded), the dummy-load row and the bench step are bench work only:
// they read "for bench work only" when not done, next skips them, and the line says the station is on
// air (docs/gale-tx.md, "The state reported up").
//
// v picks the service a step that keys is made in, among the services this station sends in.
//
// ALE ANSWER (ale_answer; Alex, 2026-11-30: "it should grant ale like we grant dummy load") grants the
// standing mode ale for one service: the station then answers individual ALE calls to its own address,
// under automatic control. Its question and typed answer (ALE ANSWER) are the controller's, as DUMMY
// LOAD's are. Where the row does not apply (the 857Draws unit, no ALE link control), it says why, in
// the controller's words. Its service is aleService's: v's pick when the row names it.
//
// A radio head (the 857Draws unit, #30): it keys itself through draws-send and has no gale-key. The
// station controller makes the dummy-load step in gale-key's place, and its interlock opens the
// unit's gate (tx-enabled on the Pi) until it is cleared or the antenna setup changes; the other rows do not apply there, each with
// its why (greybeard-ale docs/station-controller.md, "Local requests: the steps"). Enter makes the
// dummy-load step; v is not offered, since no step that keys applies.
//
// The round-trip test (Run test, r; ROADMAP 4.1 rule 9, Alex 2026-11-30): one question, "Start the
// round-trip test? It keys both radios into their dummy loads.", then the keyboard y starts
// gale-roundtrip.service through the core (roundtrip_start). It never asks for the dummy load: the
// operator confirms that once on this screen, and it holds until cleared. Not confirmed, r says so and
// points at the row, and nothing starts. The last preflight and the last run show below, as the harness
// wrote them (roundtrip_status).

import { useCallback } from 'react';
import type { ConfirmSpec } from '../../confirm/controller';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, tt } from '../../sheet';
import { act } from '../settings/keytab';
import { readAgain } from '../../frame/read-again';
import { keyingFit, keyingWords } from '../../frame/fit';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { useBackoffPolled } from '../rxlog/poll';
import { sendable, stationServices } from '../../core/services';
import { ageText, BENCH_ONLY, dummyHolds, FOR_SERVICE, GRANTS, KEYING, onAir, OPERATOR_STEPS, STEP_LABEL, STEP_NAMES, stateText, stepNamed, stepsView, type StepName, type StepRow } from '../../core/steps';

/** How often STEPS reads the steps (the ages count up, and a confirmation can be voided). */
export const STEPS_POLL_MS = 5_000;

type Row = StepRow & { id: string; next: boolean; air: boolean };

const COLS = (): Column<Row>[] => [
  { head: t('steps-col.step'), cell: (r) => (r.next ? t('steps-col.step-next', { label: r.label }) : r.label) },
  { head: t('steps-col.state'), cell: (r) => (r.next ? t('steps-col.state-next', { state: stateText(r, r.air) }) : stateText(r, r.air)) },
  { head: t('steps-col.attested'), cell: (r) => r.attested || t('settings.none') },
  { head: t('steps-col.when'), cell: (r) => r.when || t('settings.none') },
  { head: t('steps-col.age'), cell: (r) => ageText(r.age_s), right: true },
  { head: t('steps-col.why'), cell: (r) => (r.ok ? r.detail || t('settings.none') : r.why || t('settings.none')) },
];

/** The question for one step. Its words are the core's prepare's (confirm/controller.ts spec.step). */
export function stepSpec(step: StepName, service: string, done: () => void): ConfirmSpec {
  return {
    title: t('steps-spec.title', { label: STEP_LABEL[step] }),
    lines: KEYING.includes(step) ? [t('steps-spec.keys', { service })]
      : step === 'ale_answer' ? [t('steps-spec.ale', { service })]
        : [t('steps-spec.records')],
    question: '',
    refused: t('steps-spec.refused', { label: STEP_LABEL[step] }),
    step: { step, ...(FOR_SERVICE.includes(step) ? { service } : {}), done },
  };
}

/**
 * The service ALE ANSWER is granted in: among the services the controller's row names (each table
 * that lists ale), the one picked with v when it is one of them, else the first not yet granted, else
 * the first. A row that names none: the picked service.
 */
export function aleService(r: StepRow, picked: string): string {
  if (!r.services.length) return picked;
  if (r.services.includes(picked)) return picked;
  return r.services.find((x) => !r.granted.includes(x)) ?? r.services[0];
}

/** How often STEPS reads the round-trip test's summaries. */
export const ROUNDTRIP_POLL_MS = 5_000;
export const rtQuestion = () => t('rt.question');
/** The unit is running in either state systemd reports for it: activating (Type=oneshot, while the run
 *  goes) or active. The core refuses a start in both (phoenix_nest_mars #8), so both show running (#40). */
export const rtRunning = (unit: unknown) => unit === 'active' || unit === 'activating';

interface RtSummary { run_id?: string; result?: string; text?: string }
export const rtTitle = () => t('rt.title');
export const rtLines = () => [t('rt.l1'), t('rt.l2')];
/** The note after the y: started, or the core's refusal. */
export const rtNote = (r: { ok: boolean; error?: unknown }) => (r.ok ? { text: t('rt.started') }
  : { text: t('rt.not-started-why', { why: String(r.error ?? t('rt.refused')) }), error: true });

export function Steps() {
  const { api, ask, dispatch, say, state } = useFrame();
  const read = useBackoffPolled(useCallback(() => api.steps(), [api]), STEPS_POLL_MS, state.link);
  const rt = useBackoffPolled(useCallback(() => api.roundtrip_status(), [api]), ROUNDTRIP_POLL_MS, state.link);
  const view = stepsView(read.reply);
  const next = view.next;
  // The operator's rows only: bench and the PTT line are the engineering kiosk's. With no state (a
  // refusal), each row is still listed, with that why.
  const rows: Row[] = (view.ok ? view.rows.filter((r) => OPERATOR_STEPS.includes(r.step)) : OPERATOR_STEPS.map((step) => ({
    step, label: STEP_LABEL[step], ok: false, why: view.why, when: '', age_s: null, left_s: null, attested: '', detail: '', services: [], granted: [], applies: true,
  }))).map((r) => ({ ...r, id: r.step, next: r.step === next, air: onAir(view) }));
  // From the rows, never from next alone: a row not done is never under "Every step is done."
  // A grant (ALE ANSWER) is not a step keying needs: it is never counted here.
  const allDone = view.ok && view.rows.length === STEP_NAMES.length && view.rows.every((r) => r.ok || !r.applies || GRANTS.includes(r.step));
  const air = onAir(view);
  // On air, the dummy-load and bench steps are bench work only: they are not named as not done.
  // Every step is counted, the engineering kiosk's too: they are named with where they are made.
  const notDone = view.rows.filter((r) => !r.ok && r.applies && !GRANTS.includes(r.step) && !(air && BENCH_ONLY.includes(r.step))).map((r) => stepNamed(r.step)).join(', ');
  const benchOnly = air ? view.rows.filter((r) => !r.ok && BENCH_ONLY.includes(r.step)).map((r) => stepNamed(r.step)).join(', ') : '';
  const sv = sendable(stationServices(state.radio.services).list);
  const [svc, setSvc] = useRemembered<string>('steps.service', '');
  const service = sv.some((x) => x.service === svc) ? svc : sv[0]?.service ?? '';
  const [selId, setSelId] = useRemembered<string | null>('steps.sel', null);
  const sel = rows.findIndex((r) => r.id === (selId ?? (next && OPERATOR_STEPS.includes(next) ? next : 'dummy_load')));
  const cur = sel >= 0 ? rows[sel] : undefined;
  const after = () => void read.load();
  // A radio head keys itself and has no gale-key (status keying.gale_key_fitted false): the
  // controller makes the dummy-load step itself, and says why each other step does not apply (#30).
  const keyFit = keyingFit(state.radio.receivers, state.status);
  const head = !keyFit.viaGaleKey;
  const dummy = view.rows.find((r) => r.step === 'dummy_load');

  const go = (r: Row | undefined) => {
    if (!r) return say(t('steps-say.pick'), true);
    if (!r.applies) return say(t('steps-say.no-apply', { label: r.label, why: r.why || keyingWords(keyFit) }));
    if (state.status?.training === true) return say(t('steps-say.training', { label: r.label }), true);
    if (KEYING.includes(r.step) && !service) return say(t('steps-say.no-service', { label: r.label }), true);
    if (r.step === 'ale_answer') {
      const s = aleService(r, service);
      if (!s) return say(t('steps-say.no-ale', { label: r.label }), true);
      return ask(stepSpec(r.step, s, after));
    }
    ask(stepSpec(r.step, service, after));
  };
  // The entry shows only where the core reports the unit (Gangleri); Har has none (phoenix_nest_mars #8).
  const rtHere = rt.reply?.ok === true && rt.reply.unit !== null && rt.reply.unit !== undefined;
  const runTest = () => {
    if (state.status?.training === true) return say(t('rt-say.training'), true);
    if (!view.ok) return say(t('rt-say.unread', { why: view.why }), true);
    if (!dummy?.ok) return say(t('rt-say.no-dummy'), true);
    if (rt.reply?.ok && rtRunning(rt.reply.unit)) return say(t('rt-say.running'), true);
    // One question, one y, no typed answer: the dummy load is the operator's, confirmed above.
    ask({
      title: rtTitle(), lines: rtLines(), question: rtQuestion(), refused: t('rt.not-started'),
      gate: 'traffic',
      // The run carries no item of a service: each leg's message is the harness's own.
      service: 'none',
      act: async () => {
        const r = await api.roundtrip_start({ confirm: 'Y' });
        await rt.load();
        return rtNote(r);
      },
    });
  };
  const pickService = () => {
    if (!sv.length) return say(t('steps-say.sends-none'), true);
    const i = sv.findIndex((x) => x.service === service);
    const n = sv[(i + 1) % sv.length];
    setSvc(n.service);
    say(t('steps-say.service', { name: n.name }));
  };
  const actions: Action[] = [
    act('steps', 'make', () => go(cur), { changes: true }),
    ...(head ? [] : [act('steps', 'service', pickService)]),
    ...(rtHere ? [act('steps', 'run-test', runTest, { changes: true })] : []),
    act('steps', 'reread', () => void readAgain(say, t('steps-say.what'), [read.load(), rt.load()])),
    act('steps', 'back', () => dispatch({ type: 'back' })),
    ...moveActions(sel, rows.length, (i) => setSelId(rows[i]?.id ?? null)),
  ];
  useActions(actions);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-STEPS">
      <h1 data-testid="steps-title" className={css.h1} {...tt('steps-title')} />
      {!view.ok && <p className={css.errorText} data-testid="steps-why">{view.why}</p>}
      {head && (
        <p className={css.dim} data-testid="steps-head">
          {t('steps-head')}
          {view.ok && (dummy?.ok ? t('steps-head.holds', { holds: dummyHolds(dummy) }) : next ? t('steps-head.next', { step: stepNamed(next) }) : '')}
        </p>
      )}
      {view.ok && view.note && <p className={css.errorText} data-testid="steps-note">{view.note}</p>}
      {view.ok && !head && (
        <p className={css.dim} data-testid="steps-next">
          {air && t('steps-next.air')}
          {next ? t('steps-next.next', { step: stepNamed(next) }) : allDone ? t('steps-next.all-done') : notDone ? t('steps-next.not-done', { steps: notDone }) : t('steps-next.holds')}
          {benchOnly && t('steps-next.bench', { steps: benchOnly })} {t('steps-next.ptt', { ptt: view.ptt || t('settings.none') })}
          {' '}{t('steps-next.service', { service: service ? (sv.find((x) => x.service === service)?.name ?? service) : t('steps-next.no-service') })}
        </p>
      )}
      {view.held && (
        <p className={css.dim} data-testid="steps-held" {...tt('steps-held', { step: view.held.step, channel: view.held.channel || '?', service: view.held.service || '?', state: view.held.state, left: ageText(view.held.left_s) })} />
      )}
      <MsgList testid="steps" rows={rows} columns={COLS()} sel={sel} onSelect={(i) => setSelId(rows[i]?.id ?? null)}
        onOpen={(i) => { setSelId(rows[i]?.id ?? null); go(rows[i]); }} empty={t('steps.empty')} />
      {rtHere && <h2 data-testid="steps-rt-title" className={css.h1} {...tt('steps-rt-title')} />}
      {!rtHere ? null
        : (
            <div data-testid="roundtrip">
              <p className={css.dim} data-testid="rt-unit">
                {rtRunning(rt.reply?.unit) ? t('rt-unit.running') : rt.reply?.unit === 'failed' ? t('rt-unit.failed') : t('rt-unit.idle')}
                {dummy?.ok ? t('rt-unit.dummy-ok') : t('rt-unit.dummy-no')}
              </p>
              {(['preflight', 'last'] as const).map((k) => {
                const x = rt.reply?.[k] as RtSummary | null | undefined;
                return (
                  <div key={k} data-testid={`rt-${k}`}>
                    <p data-testid="steps-rt-when" className={css.dim} {...tt('steps-rt-when', { which: k === 'last' ? t('steps-rt-when.last') : t('steps-rt-when.preflight'), what: x ? t('steps-rt-when.result', { result: x.result ?? '?', run: x.run_id ?? '?' }) : String(rt.reply?.[`${k}_why`] ?? t('act.none')) })} />
                    {x?.text && <pre data-testid={`rt-${k}-text`}>{x.text}</pre>}
                  </div>
                );
              })}
            </div>
        )}
      <p data-testid="steps-hint" className={css.dim} {...tt('steps-hint')} />
    </section>
  );
}
