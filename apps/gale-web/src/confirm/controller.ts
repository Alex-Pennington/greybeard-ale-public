// The confirm flow, in one place for every screen. ask() opens a panel in place of the action
// bar and help line; yes() and no() are called with a verdict from protected.ts.
//  - ask() is the only way a screen asks. A screen that must check something with the core
//    first (compose_check) passes it as spec.check; the Confirmer marks itself busy and
//    records where the operator is BEFORE that first wait, so the whole check-then-ask flow is
//    one question in flight.
//  - One question at a time. A second ask while one is in flight (checking, waiting on the
//    core, open, or running its act) is refused with a one-line reason; it never replaces the
//    one shown.
//  - An ask is dropped when, during any of its waits, the screen, the layer or the showing of
//    the screen changed (leave Compose and come back: a new showing).
//  - Nothing that changes anything opens while the core is down, and the link is asked again
//    after the y (spec section 5).
//  - gate 'traffic': offered only on the pinned gale-tx WAV route (or loopback) and never in
//    training; asked again after the y, and refused when the route changed (gale-term mm_ask).
//    A prepared send or standing grant is also offered on the controller's SIS route.
//    Each needs its own key confirmation after the y.
//  - The store (W4 review B1): every question records which store answered when it was asked
//    (the core's status: "training": true is the practice store). After the y, before any act,
//    the status is read again; if training was turned on or off meanwhile (by this screen's
//    lag, another client or gale-term), the act is refused and the line names the store the
//    question was about. This is the one place: no act re-checks training itself.
//    The check and the act are separate requests; the act's changes go through sentFor with
//    `expect_store` (appliance-core 80f5721), so a flip by another client between them is
//    refused by the core (confirm/store.ts, CORE_STORE_GAP).
//  - Services (station design v1.9, HARD RULE; greybeard-ale roadmap #18): every traffic question
//    names the service of what it sends (spec.service). A send goes in its own service; no
//    station-wide transmit service is read. The core's services list is read inside the question's
//    flight; a send whose items are of two services, or of a service that is off or has no table,
//    or a send in a service that is LISTEN ONLY, is refused before the question and again after
//    the y (core/services.ts serviceRefusal). When the send carries text, it is checked against
//    the names of every other service whose table sets names_private (other-names.ts); a match
//    leads the question's lines, so the keyboard y is given knowing it.
//  - gale-key (the coordinator's contract of 2026-11-26, corrected by the core and gale-key owner the
//    same day; the core is gale-key's caller and the token never reaches the browser). gale-key
//    binds its token to a WAV already `written` in the outbox, so with a core that has the key
//    calls a send is three steps: (1) the service check and the names check, then the write
//    (spec.write: the request as today; the core writes the burst, `written`, and nothing is keyed;
//    no y, api.ts sendGate lets a write through only inside writeOpen); (2) key_prepare {msg_id}
//    for each message written, its summary shown in the one y question: the service, the channel
//    the station controller chose (a label, never a frequency) and whether a station ID goes out
//    (the prepare's `confirm`, summaryLines); (3) on the keyboard y,
//    key_confirm {prepare_id, confirm: Y} (held to the y). On anything else (no, Esc, a drop, a
//    refusal after the y, a link drop) key_cancel {prepare_id}, and the message stays `written`,
//    "Waiting for the key", in OUTBOX, except where the core undoes what came before the y
//    (appliance-core e582a25, spec.undoes): a QSL receipt is cancelled and its QSL mark cleared, and
//    a message released or requeued from held is held again. A mode turned on (spec.service.standing) asks
//    standing_prepare {mode} before its question and confirms after its act. Every dialog belongs
//    to the one WebSocket (core/client.ts): a reconnect (connectionLost) or the core's "no such y
//    dialog held" / "opened on another connection" closes it, "connection lost, open it again",
//    with no retry. key_confirm never goes sooner than KEY_MIN_MS after its prepare (the core
//    refuses under 0.5 s). With the station controller the core reads the controller's channel
//    again at key_confirm (the core's docs/api.md, "key_prepare, key_confirm, key_cancel"): when
//    the radio moved since the question nothing is sent, and the call answers `asked: false` with
//    the new channel and a new dialog; the old one is spent. The kiosk then asks the y again by
//    itself (askAgain): a new question, showing the new channel, for the messages not sent. The
//    first y is never carried over to the new channel: only a new keyboard y on that question
//    keys, and anything else drops the new dialog. It is asked where the first was: when the
//    screen changed meanwhile it is not asked, and the message stays written.
//    gale-web requires the core's key calls (Alex, 2026-11-26: "there are no
//    other units deployed and no older cores"): without them a send is refused and nothing is
//    written. Never an empty prepare. The tune is not a gale-key burst and never prepares.

import type { AleCallPrepare, Api } from '../core/api';
import type { CoreReply, LinkState } from '../core/types';
import { burstRoute, isControllerRoute, sendRoute } from './gate';
import { sentFor, storeMoved, storeWords } from './store';
import { autoServices, isAuto, modeOfWords, sendService, serviceName, serviceRefusal, standingLine, stationServices, type ServiceSpec } from '../core/services';
import { namesIn, otherLines, otherNames, privateOthers } from './other-names';
import { withWrite, withYes } from '../core/yes';
import { keyingOf, standingText, coreText } from '../core/scanner';
import { KEYING, prepared, STEP_ID_PREFIX, stepResult, type StepName } from '../core/steps';
import { aleKind } from '../core/ale-address';
import { ALE_ID_PREFIX, aleLines, aleResult, type FollowOnRole } from '../core/ale';
import { sheet, t } from '../sheet';

export { storeWords };

export interface ConfirmSpec {
  /** One line naming the act, e.g. "Send to AAM492". */
  title: string;
  /** The act in words: what happens on this route (gate.ts keyingLine), recipient, key name. */
  lines: string[] | ((modem: string | null) => string[]);
  /** The one question. */
  question: string;
  /** 'traffic': queues traffic for the air or turns an automatic sender on. */
  gate?: 'traffic';
  /**
   * Why this act queues nothing for the air, said to the guard (calls.ts TRAFFIC_UNLESS_SAID):
   * a form_submit with no traffic gate must carry it. Not shown to the operator.
   */
  notTraffic?: string;
  /**
   * A typed check (N10): this exact text must be typed on the keyboard on the panel, then Enter,
   * before a keyboard y counts (confirm/protected.ts judgeTyping).
   */
  typed?: string;
  /**
   * release and requeue (second review should-fix 5): the core keeps a message's key_mode, so a
   * message an automatic mode sent may be keyed by its standing grant before this y. The core's
   * replies don't say a message's key_mode (appliance-core 270063f), so while any grant is on the
   * question says so for every such message.
   */
  standingMayKey?: true;
  /** The act, after the y. Resolves to the note to show. A burst send gives `write` instead. */
  act?: () => Promise<{ text: string; error?: boolean }>;
  /**
   * A send that writes a burst for gale-key to key (compose, retransmit, QSL receipt, release,
   * requeue, resend, a form that queues traffic): the request, resolving to the note and the ids
   * of the messages it wrote. With a core that has the key calls it runs before the question (it
   * writes, never keys) and the question keys what it wrote; with an older core it is the act.
   */
  write?: () => Promise<WriteResult>;
  /**
   * What the core undoes when this send's y is answered n (appliance-core e582a25, docs/api.md
   * key_cancel): 'receipt', a qsl receipt is cancelled and the QSL mark its qsl set is cleared;
   * 'held', a message release or requeue took from held is held again. After the n the kiosk reads
   * each message back and says what it is now (#28 items 1 and 2).
   */
  undoes?: 'receipt' | 'held';
  /**
   * The write holds its traffic for later (a resend at the net slot) and keys nothing now: it is
   * asked as any change, y then the write, with no prepare. Keying it later is its own y (OUTBOX
   * release, which writes and prepares).
   */
  holds?: boolean;
  /** Prefix for a refusal: "not sent", "not marked". */
  refused?: string;
  /**
   * A station step (the core's docs/api.md, "Steps"; STEPS): step_prepare runs before the question,
   * and its question, typed answer and summary are what the panel shows (the typed check is the
   * step's answer; bench's answer is the y itself). After the typed answer and the keyboard y,
   * step_confirm with the answer; every other close sends step_cancel. `done` runs after the act.
   */
  step?: { step: StepName; service?: string; channel?: string; done?: () => void };
  /**
   * The operator's ALE call (the core's docs/api.md, "ALE calls"; BOOK l): ale_call_prepare runs
   * before the question (the core holds the y; there is no token), its summary is shown, and after
   * the keyboard y ale_call_confirm places the call, an operator claim whose frames gale-key keys
   * under control local. Every other close sends ale_call_cancel. `done` runs after the act.
   */
  ale?: Omit<AleCallPrepare, 'follow_on'> & { followOn?: FollowOnRole; done?: () => void };
  /**
   * Run first, inside the question's own flight: e.g. compose_check. ok false stops here and
   * shows `text`; nothing opens.
   */
  check?: () => Promise<{ ok: true } | { ok: false; text: string; error?: boolean }>;
  /**
   * gate 'traffic' only: the service of what is sent (core/services.ts). 'none' (or left out): the act
   * carries no item (a tune, a setting); only LISTEN ONLY refuses it then.
   */
  service?: ServiceSpec | 'none';
}

/** What a burst send wrote: the note, and the messages now `written` for gale-key. */
export interface WriteResult {
  text: string;
  error?: boolean;
  ids: string[];
}

export interface OpenConfirm {
  spec: ConfirmSpec;
  lines: string[];
  modem: string | null;
  /** The store the question was asked about: true the practice store (training on). */
  training: boolean;
  /** gale-key's prepares, held by the core; confirmed only after the y, else cancelled. */
  prepareIds: string[];
  /** The messages written before the question (the key step): the y keys these, nothing else runs. */
  written: string[];
  /** What the write said (the key step's note starts with it: what was queued, to whom). */
  writeText: string;
  /** When the last prepare came back (ms): key_confirm waits until KEY_MIN_MS after it. */
  preparedAt: number;
  /** The connection the prepares belong to (Confirmer.connectionLost bumps it). */
  conn: number;
  /** A step's typed answer, as its prepare gave it (spec.step). */
  answer?: string;
  /** New for every question shown: the panel re-arms on it. */
  seq: number;
}

export interface ConfirmDeps {
  api: Api;
  link: () => LinkState;
  show: (c: OpenConfirm | null) => void;
  /** A result on the help line; `detail` is core text for its hover (the core's note after a send). */
  say: (text: string, error?: boolean, detail?: string) => void;
  /** Where the operator is now (screen, layer and the screen's showing): an ask is dropped when it changes. */
  where: () => string;
  /** Tests: how long to wait without a recognized write state (default WRITTEN_WAIT_MS). */
  writtenWaitMs?: number;
}

/**
 * gale-web requires the core's key calls (Alex, 2026-11-26: "there are no other units deployed and
 * no older cores"). A send that finds them missing is refused, and nothing is written.
 */
// The words are the sheet's, read at each use, so the profile applies.
export const noKeyCalls = (): string => t('confirm.no-key-calls');
export const oneAtATime = (): string => t('confirm.one-at-a-time');
export const droppedText = (): string => t('confirm.dropped');
export const connLost = (): string => t('confirm.conn-lost');
export const waitingKey = (): string => t('confirm.waiting-key');
const idsWaiting = (ids: readonly string[]): string => `${ids.join(', ')} ${waitingKey()}`;
const noReply = (): string => t('confirm.no-reply');

/**
 * The probe's reply (key_cancel of an id no prepare has): the key calls are there only when it is
 * ok and carries `dropped` (their documented shape). Anything else, an unknown cmd or any other
 * reply, refuses the send (failing closed), and nothing is written.
 */
export function keyCallsMissing(r: CoreReply): string | null {
  if (r.ok && 'dropped' in r) return null;
  const e = String(r.error ?? '').trim();
  return /^unknown (cmd|command)/i.test(e) || !e ? noKeyCalls() : t('confirm.no-key-calls-answered', { base: noKeyCalls(), error: coreText(e) });
}

/** The id the capability probe cancels: no prepare has it (key_cancel of an unknown id does nothing). */
export const KEY_PROBE_ID = 'gale-web-probe';



/** After the y: training is not what it was when asked. */
export function storeChanged(refused: string, wasTraining: boolean): string {
  return t(wasTraining ? 'confirm.training-flipped-off' : 'confirm.training-flipped-on', { refused, store: storeWords(wasTraining) });
}

function trafficRoute(spec: ConfirmSpec, status: Parameters<typeof sendRoute>[0]) {
  const service = spec.service;
  const standing = service && service !== 'none' && service.standing;
  return spec.write || standing ? sendRoute(status) : burstRoute(status);
}

let seq = 0;

export class Confirmer {
  private inflight = false;
  /** An act is running after its y (W4: a change of store leaves it to finish). */
  private actRunning = false;
  /** Bumped by every ask and by cancel(): an older flight finds itself stale. */
  private flight = 0;
  private current: OpenConfirm | null = null;

  constructor(private readonly d: ConfirmDeps) {}

  /** A question is being asked of the core, or is on screen. */
  get busy(): boolean {
    return this.inflight || this.current !== null;
  }

  get open(): OpenConfirm | null {
    return this.current;
  }

  /** An act is running, after its y. */
  get acting(): boolean {
    return this.actRunning;
  }

  async ask(spec: ConfirmSpec, emconKey?: { training: boolean }): Promise<void> {
    const refused = spec.refused ?? t('confirm.not-done');
    if (this.busy) {
      this.d.say(t('confirm.refused', { refused, why: oneAtATime() }), true);
      return;
    }
    if (this.d.link() !== 'up') {
      this.d.say(t('confirm.refused-down-nochange', { refused }), true);
      return;
    }
    this.retryCancels();
    // From here until the question shows (or is refused), this ask is the one in flight.
    const where = this.d.where();
    const flight = ++this.flight;
    this.inflight = true;
    // EMCON applies to the whole station, even if the operator moves to another screen.
    const stale = () => flight !== this.flight || (!emconKey && this.d.where() !== where);
    // Second review should-fix 2: the connection this question was probed on. A reconnect (a core
    // restart) before the write refuses it: the core it would write to was never probed.
    const conn0 = this.conn;
    try {
      if (spec.check) {
        const c = await spec.check();
        if (stale()) {
          if (flight === this.flight) this.d.say(droppedText());
          return;
        }
        if (!c.ok) {
          this.d.say(c.text, c.error ?? true);
          return;
        }
      }
      let modem: string | null = null;
      // Every question: the store it is about (B1), and for traffic the route too.
      const st = await this.d.api.status();
      if (stale()) {
        if (flight === this.flight) this.d.say(droppedText());
        return;
      }
      if (this.d.link() !== 'up') {
        this.d.say(t('confirm.refused-core-down', { refused }), true);
        return;
      }
      if (!st.ok) {
        this.d.say(t('confirm.refused-status-unread', { refused, error: coreText(st.error ?? noReply()) }), true);
        return;
      }
      const training = st.training === true;
      // The frame bypasses confirmation only to enter EMCON. Keep the store check and
      // stamp the change, without opening a yes window for any send.
      if (emconKey && spec.act) {
        if (training !== emconKey.training) {
          this.d.say(storeMoved(emconKey.training), true);
          return;
        }
        if (st.emcon) return;
        const done = await sentFor(training, spec.act);
        this.d.say(done.text, done.error);
        return;
      }
      if (spec.gate === 'traffic') {
        const g = trafficRoute(spec, st);
        if (!g.ok) {
          this.d.say(t('confirm.refused', { refused, why: g.why }), true);
          return;
        }
        modem = g.modem;
      }
      let first: string[] = [];
      let service: string | null = null;
      if (spec.gate === 'traffic') {
        const sv = stationServices(await this.d.api.services_list());
        if (stale()) {
          if (flight === this.flight) this.d.say(droppedText());
          return;
        }
        const why = serviceRefusal(sv, spec.service);
        if (why) {
          this.d.say(t('confirm.refused', { refused, why }), true);
          return;
        }
        // The service this send goes in: its own (core/services.ts sendService), never a station-wide one.
        service = sendService(sv, spec.service);
        const w = spec.service;
        if (service && w && w !== 'none' && privateOthers(sv, service).length) {
          // Review should-fix 8: a send whose text gale-web doesn't hold says so, never silently.
          if (w.text) {
            const known = await otherNames(this.d.api, sv, service, await this.d.api.scanner_status());
            if (stale()) {
              if (flight === this.flight) this.d.say(droppedText());
              return;
            }
            first = otherLines(namesIn(w.text(), known.names), known.unread, serviceName(sv, service), (k) => serviceName(sv, k));
          } else first = [t('others.not-held', { what: w.what })];
        }
        // A mode turned on: its y is a standing grant (Alex: "Standing y per mode"), said first.
        if (w && w !== 'none' && w.standing) {
          const names = isAuto(w.items) ? autoServices(sv, w.items.auto).map((x) => x.name) : service ? [serviceName(sv, service)] : [];
          first = [standingLine(w.standing, names), ...first];
        }
        // gale-web requires the core's key calls: a burst send or a mode turned on is refused, and
        // nothing is written, when they are missing (Alex's ruling of 2026-11-26).
        if (spec.write || (w && w !== 'none' && w.standing)) {
          const missing = await this.keyServed();
          if (stale()) {
            if (flight === this.flight) this.d.say(droppedText());
            return;
          }
          if (missing) {
            this.d.say(t('confirm.refused', { refused, why: missing }), true);
            return;
          }
        }
      }
      const w = spec.service;
      const standing = spec.gate === 'traffic' && w && w !== 'none' && w.standing ? w.standing : '';
      const prepareIds: string[] = [];
      /** A step's question and typed answer (spec.step), from its prepare. */
      let stepAsk: { question: string; answer: string } | null = null;
      const written: string[] = [];
      let writeText = '';
      let preparedAt = 0;
      const keyLines: string[] = [];
      if (spec.write && spec.gate !== 'traffic') {
        this.d.say(t('confirm.refused-burst-gate', { refused }), true);
        return;
      }
      if (spec.write && !spec.holds) {
        // Step 1: the write. It writes the burst (`written`) and keys nothing: no y yet.
        if (this.conn !== conn0 || this.d.link() !== 'up') {
          this.d.say(t('confirm.refused', { refused, why: connLost() }), true);
          return;
        }
        const wr = await withWrite(() => sentFor(training, spec.write!));
        // Nothing written (refused, or nothing to send): no prepare, no question (review nit: never
        // confirm a send that queued nothing).
        if (!wr.ids.length) {
          this.d.say(wr.text, wr.error);
          return;
        }
        if (stale()) {
          if (flight === this.flight) this.d.say(`${wr.text}; ${idsWaiting(wr.ids)}`, wr.error);
          return;
        }
        // Part of it went wrong, part was written: say both; what was written is keyed by the y.
        if (wr.error) keyLines.push(t('confirm.not-all-written', { text: wr.text }));
        else keyLines.push(wr.text);
        writeText = wr.text;
        // The core writes on its own tick (core.cpp handle_tx_done): wait for each to be `written`
        // before it is prepared (second review should-fix 3).
        // A write the core has not made one poll on is said, so the wait is never silent: the form
        // is already empty (the message is queued) and no question shows until it is written (choice 6,
        // 2026-12-04: the core took 16 s to write a stage-5 send while receiving, and the screen said nothing).
        const writeAbandoned = () => stale() || this.conn !== conn0;
        const notYet = await this.waitWritten(wr.ids, writeAbandoned, (left, gap) => {
          if (!writeAbandoned()) this.d.say(`${wr.text}; ${writePending(left, gap)}`);
        });
        if (stale()) {
          if (flight === this.flight) this.d.say(`${droppedText()}; ${t('confirm.ids-stay-outbox', { ids: wr.ids.join(', ') })}`);
          return;
        }
        if (this.conn !== conn0) {
          this.d.say(`${wr.text}; ${connLost()}; ${t('confirm.ids-stay-outbox', { ids: wr.ids.join(', ') })}`, true);
          return;
        }
        if (notYet) {
          this.d.say(`${wr.text}; ${notYet}`, true);
          return;
        }
        written.push(...wr.ids);
        keyLines.push(t('confirm.written-line', { ids: wr.ids.join(', ') }));
        // Step 2: one prepare per message written, by its msg_id.
        for (const id of wr.ids) {
          const p = await this.d.api.key_prepare({ msg_id: id });
          if (!p.ok || p.prepare_id === undefined) {
            for (const x of prepareIds) this.keyCancel(x);
            this.d.say(`${t('confirm.refused-prepare', { refused, id, error: coreText(p.error ?? noReply()) })}; ${idsWaiting(written)}`, true);
            return;
          }
          prepareIds.push(String(p.prepare_id));
          keyLines.push(...summaryLines(p, modem));
          preparedAt = Date.now();
        }
      } else if (standing) {
        const mode = modeOfWords(standing);
        if (!mode) {
          this.d.say(t('confirm.refused-no-mode', { refused, mode: standing }), true);
          return;
        }
        // A grant is for one service (the core's docs/api.md: `service` is required, and a missing one is never given a default).
        if (!service) {
          this.d.say(t('confirm.refused-one-service', { refused }), true);
          return;
        }
        const p = await this.d.api.standing_prepare(mode, service);
        if (!p.ok || p.prepare_id === undefined) {
          this.d.say(t('confirm.refused-prepare-grant', { refused, error: coreText(p.error ?? noReply()) }), true);
          return;
        }
        prepareIds.push(String(p.prepare_id));
        keyLines.push(...summaryLines(p));
        preparedAt = Date.now();
      } else if (spec.step) {
        // A station step: the core asks the controller to prepare it (for bench and first_on_air the
        // controller claims and tunes the radio), holds gale-key's token, and gives the question.
        const { step, service, channel } = spec.step;
        const p = await this.d.api.step_prepare({ step, ...(service ? { service } : {}), ...(channel ? { channel } : {}) });
        if (p.ok && typeof p.prepare_id === 'string') prepareIds.push(p.prepare_id);
        const q = p.ok ? prepared(step, p) : null;
        if (!q) {
          for (const x of prepareIds) this.keyCancel(x);
          this.d.say(t('confirm.refused', { refused, why: p.ok ? t('confirm.no-step-question') : coreText(p.error ?? noReply()) }), true);
          return;
        }
        keyLines.push(...q.lines);
        preparedAt = Date.now();
        stepAsk = { question: q.question, answer: q.phrase };
      } else if (spec.ale) {
        // An ALE call: the core reads the controller's status and holds the y; the summary names the
        // address, the service and the channel the call goes on.
        const { done: _done, followOn, ...rest } = spec.ale;
        const request: AleCallPrepare = { ...rest, ...(followOn ? { follow_on: followOn } : {}) };
        const kind = aleKind(request.to);
        if (kind !== 'individual' && (followOn || request.lqa_poll || request.lqa_select)) {
          this.d.say(t('ale.options'), true);
          return;
        }
        const p = await this.d.api.ale_call_prepare(request);
        if (!p.ok || typeof p.prepare_id !== 'string' || !p.prepare_id.startsWith(ALE_ID_PREFIX)) {
          if (p.ok && typeof p.prepare_id === 'string') this.keyCancel(p.prepare_id);
          this.d.say(t('confirm.refused', { refused, why: p.ok ? t('confirm.no-ale-dialog') : coreText(p.error ?? noReply()) }), true);
          return;
        }
        const summary = p.confirm as Record<string, unknown> | undefined;
        if (kind !== 'individual' && (summary?.call !== kind || summary?.to !== request.to)) {
          this.keyCancel(p.prepare_id);
          this.d.say(t('confirm.refused', { refused, why: t('confirm.no-ale-dialog') }), true);
          return;
        }
        if (followOn && summary?.follow_on !== followOn) {
          this.keyCancel(p.prepare_id);
          this.d.say(t('confirm.refused', { refused, why: t('ale.follow-on.unconfirmed') }), true);
          return;
        }
        if ((request.lqa_poll && summary?.lqa_poll !== true) ||
            (request.lqa_select && summary?.lqa_select !== true)) {
          this.keyCancel(p.prepare_id);
          this.d.say(t('confirm.refused', { refused, why: t('confirm.no-ale-dialog') }), true);
          return;
        }
        prepareIds.push(p.prepare_id);
        keyLines.push(...aleLines(p));
        preparedAt = Date.now();
      }
      if (stale()) {
        const cancels = prepareIds.map((x) => this.keyCancel(x));
        if (flight === this.flight) this.sayAfterNo(droppedText(), written, spec, cancels);
        return;
      }
      if (this.d.link() !== 'up') {
        for (const x of prepareIds) this.keyCancel(x);
        this.d.say(`${t('confirm.refused-core-down', { refused })}${written.length ? `; ${idsWaiting(written)}` : ''}`, true);
        return;
      }
      const grants = keyingOf(st)?.standing ?? [];
      if (spec.standingMayKey && grants.length) {
        keyLines.unshift(t(grants.length === 1 ? 'confirm.standing-may-key-is' : 'confirm.standing-may-key-are', { grants: standingText(keyingOf(st)) }));
      }
      const lines = [...first, ...(typeof spec.lines === 'function' ? spec.lines(modem) : spec.lines), ...keyLines];
      // A step's question is its prepare's, and its typed check is the step's answer (bench's is the y itself).
      const shown: ConfirmSpec = stepAsk ? { ...spec, question: stepAsk.question, ...(stepAsk.answer !== 'y' ? { typed: stepAsk.answer } : {}) } : spec;
      this.current = { spec: shown, lines, modem, training, prepareIds, written, writeText, preparedAt, conn: this.conn, seq: ++seq,
        ...(stepAsk ? { answer: stepAsk.answer } : {}) };
      this.d.show(this.current);
    } finally {
      if (flight === this.flight) this.inflight = false;
    }
  }

  /**
   * Poll each message until it is written, reaches a final state, or stops giving a recognized
   * write state. A queued message can wait through repeated turnaround gaps.
   * null when every one is written. pending runs once, with what is not written yet, when the second
   * look (one WRITTEN_POLL_MS on, past the core's usual write tick) still finds any not written.
   */
  private async waitWritten(ids: string[], stale: () => boolean, pending?: (left: string[], gap: boolean) => void): Promise<string | null> {
    const waitMs = this.d.writtenWaitMs ?? WRITTEN_WAIT_MS;
    const left = new Map(ids.map((id) => [id, Date.now() + waitMs]));
    // The core says a queued write waits for the turnaround gap (held_for_gap_s, docs/api.md queue):
    // the screen learns it from the core, and says so; it is told again when that changes.
    const gapHeld = new Set<string>();
    let said: boolean | undefined;
    for (let look = 0; !stale(); look++) {
      for (const [id, end] of left) {
        const g = await this.d.api.get({ id });
        if (stale()) return null;
        const m = g.ok && Array.isArray(g.messages) ? (g.messages[0] as Record<string, unknown> | undefined) : undefined;
        const st = String(m?.state ?? '').toLowerCase();
        if (st === 'written') { left.delete(id); gapHeld.delete(id); }
        else if (st === 'queued') {
          left.set(id, Date.now() + waitMs);
          if (Number(m?.held_for_gap_s) > 0) gapHeld.add(id); else gapHeld.delete(id);
        }
        else if (['failed', 'cancelled', 'expired', 'sent', 'acked', 'held', 'unacked'].includes(st)) return t('confirm.wait-not-written', { id, state: coreText(st) });
        else if (Date.now() >= end) return t('confirm.wait-not-confirmed', { id });
      }
      if (!left.size) return null;
      if (look >= 1 && said !== gapHeld.size > 0) {
        said = gapHeld.size > 0;
        pending?.([...left.keys()], said);
      }
      await new Promise((r) => setTimeout(r, WRITTEN_POLL_MS));
    }
    return null;
  }

  /**
   * Whether the core has gale-key's calls: a key_cancel of an id no prepare has (it cancels
   * nothing): null when they are there, else why the send is refused (keyCallsMissing).
   */
  private async keyServed(): Promise<string | null> {
    return keyCallsMissing(await this.d.api.key_cancel(KEY_PROBE_ID));
  }

  /**
   * Close whatever is asked or asking, saying nothing was done (first start, for one). A
   * flight in progress is abandoned: when its wait ends it finds itself stale.
   */
  cancel(why: string): void {
    const had = this.busy;
    this.flight++;
    this.inflight = false;
    let w: string[] = [];
    let cancels: Promise<void>[] = [];
    const spec = this.current?.spec;
    if (this.current) {
      cancels = this.current.prepareIds.map((x) => this.keyCancel(x));
      w = this.current.written;
      this.current = null;
      this.d.show(null);
    }
    if (had) {
      if (spec) this.sayAfterNo(why, w, spec, cancels);
      else this.d.say(why);
    }
  }

  /**
   * Training flipped (W4): close a question that is open or being checked, saying why. An act
   * already running after its y is left to finish and say what it did (the training act is one,
   * and its own reply flips the store); it stays the one question in flight until then.
   */
  storeChanged(on: boolean): void {
    if (this.actRunning) return;
    this.cancel(t(on ? 'confirm.closed-training-on' : 'confirm.closed-training-off'));
  }

  /** y was pressed on the question `c` (verdict 'yes'): the link and route again, then the act. */
  async yes(c: OpenConfirm): Promise<void> {
    if (this.current !== c) return; // not the question on screen: nothing
    this.current = null;
    this.d.show(null);
    // Where the y was given: a question asked again (the radio moved) opens only there.
    const where = this.d.where();
    /** The question to ask again, when the radio moved since this one (askAgain). */
    const next: { again: OpenConfirm | null } = { again: null };
    const flight = this.flight;
    const refused = c.spec.refused ?? t('confirm.not-done');
    const waiting = c.written.length ? `; ${idsWaiting(c.written)}` : '';
    this.inflight = true;
    this.actRunning = true;
    let confirmed = false;
    try {
      // Review blocker 1: a link down at the y is inside the try, so the finally cancels the prepare.
      if (this.d.link() !== 'up') {
        this.d.say(`${t('confirm.refused-core-down', { refused })}${waiting}`, true);
        return;
      }
      // B1: the store is read again after the y, for every act.
      const st = await this.d.api.status();
      if (!st.ok) {
        this.d.say(`${t('confirm.refused-status-unread-now', { refused, error: coreText(st.error ?? noReply()) })}${waiting}`, true);
        return;
      }
      if ((st.training === true) !== c.training) {
        this.d.say(`${storeChanged(refused, c.training)}${waiting}`, true);
        return;
      }
      if (c.spec.gate === 'traffic') {
        const g = trafficRoute(c.spec, st);
        if (!g.ok) {
          this.d.say(`${t('confirm.refused', { refused, why: g.why })}${waiting}`, true);
          return;
        }
        if (g.modem !== c.modem) {
          this.d.say(`${t('confirm.route-changed', { refused })}${waiting}`, true);
          return;
        }
        // The service again, after the y (HARD RULE): the send's items against what the station works now.
        const why = serviceRefusal(stationServices(await this.d.api.services_list()), c.spec.service);
        if (why) {
          this.d.say(`${t('confirm.refused', { refused, why })}${waiting}`, true);
          return;
        }
      }
      // The act goes through the one hook for the expected store (confirm/store.ts sentFor).
      // The keyboard y is open for this act only (core/yes.ts): api.ts sendGate lets its sends go.
      const r = await withYes(() => sentFor(c.training, async () => {
        if (c.spec.step) {
          // A station step: its act is step_confirm with the typed answer; nothing else runs.
          const k = await this.stepConfirm(c);
          if (k.ok) confirmed = true;
          c.spec.step.done?.();
          return { text: k.text, error: !k.ok };
        }
        if (c.spec.ale) {
          // An ALE call: its act is ale_call_confirm; nothing else runs.
          const k = await this.aleConfirm(c);
          if (k.ok) confirmed = true; // else the finally drops a dialog the core may still hold
          c.spec.ale.done?.();
          return { text: k.text, error: !k.ok };
        }
        if (c.written.length) {
          // The key step: what was written before the question; nothing else runs.
          const out: string[] = [];
          /** The core's notes for the hover, when the profile's words do not draw them. */
          const details: string[] = [];
          let bad = false;
          /** The messages the core did not send because the radio moved, each with its new dialog. */
          const moved: Moved[] = [];
          for (const [i, id] of c.prepareIds.entries()) {
            const k = await this.keyConfirm(c, id);
            if (k.lost) {
              confirmed = true; // the core dropped them: nothing to cancel
              for (const m of moved) this.keyCancel(m.prepareId);
              // Second review nit: say which were asked before the connection went, and which stay.
              const rest = c.written.slice(i);
              return { text: `${out.length ? t('confirm.lost-then', { done: out.join('; '), lost: connLost(), why: k.text }) : t('confirm.lost-why', { lost: connLost(), why: k.text })}; ${idsWaiting(rest)}`, error: true };
            }
            if (k.moved) {
              moved.push({ ...k.moved, msg: c.written[i] ?? k.moved.msg });
              continue;
            }
            if (!k.ok) bad = true;
            out.push(k.text);
            if (k.detail) details.push(k.detail);
          }
          confirmed = true;
          const head = `${c.writeText ? `${c.writeText}. ` : ''}${out.join('; ')}`;
          if (moved.length) {
            const ids = moved.map((m) => m.msg);
            const notSent = moved.map((m) => t('confirm.not-keyed-moved', { what: m.msg, ...fromTo(m) })).join('; ');
            // The core's dialogs for the new channel are held on this connection, to be asked here.
            const why = this.conn !== c.conn ? t('confirm.conn-lost-long') : this.d.link() !== 'up' ? t('confirm.why-core-down') : this.d.where() !== where ? t('confirm.why-screen-changed') : '';
            if (why) {
              for (const m of moved) this.keyCancel(m.prepareId);
              return { text: `${head}${out.length ? '; ' : ''}${notSent}${t('confirm.not-asked-again', { why })}; ${idsWaiting(ids)}`, error: true };
            }
            next.again = this.askAgain(c, moved, out, head, bad);
            return null;
          }
          // What was queued first (the write's own words), then what gale-key was asked.
          return { text: `${head}${bad ? `; ${idsWaiting(c.written)}` : ''}`, error: bad, ...(details.length ? { detail: details.join('; ') } : {}) };
        }
        // A held write (spec.holds) runs here, after the y, and keys nothing now.
        const done = c.spec.holds && c.spec.write ? await c.spec.write() : c.spec.act ? await c.spec.act() : { text: t('confirm.nothing-to-do', { refused }), error: true };
        // A standing mode: gale-key's grant, only after the act turned the mode on.
        if (done.error || !c.prepareIds.length) return done;
        confirmed = true;
        const k = await this.keyConfirm(c, c.prepareIds[0]);
        // A standing grant names no channel: an answer that says the radio moved grants nothing.
        if (k.moved) this.keyCancel(k.moved.prepareId);
        if (k.lost) return { text: t('confirm.mode-lost', { done: done.text, lost: connLost(), why: k.text }), error: true };
        return k.ok ? { text: `${done.text}; ${k.text}` } : { text: `${done.text}; ${k.text}`, error: true };
      }));
      if (r) this.d.say(r.text, r.error, 'detail' in r && typeof r.detail === 'string' ? r.detail : undefined);
    } finally {
      if (!confirmed) for (const x of c.prepareIds) this.keyCancel(x);
      this.inflight = false;
      this.actRunning = false;
      // The radio moved: the y is asked again, in place of the question it answered. Not when
      // every question was closed meanwhile (cancel: first start): the new dialogs are dropped.
      if (next.again) {
        if (flight === this.flight) {
          this.current = next.again;
          this.d.show(next.again);
        } else for (const x of next.again.prepareIds) this.keyCancel(x);
      }
    }
  }

  /**
   * The radio moved since the question (key_confirm answered `asked: false`): the question asked
   * again, for the messages the core did not send, each with the core's new dialog and its summary
   * (the new channel). A new question (a new seq), so the panel arms afresh and only a new keyboard
   * y keys; No, Esc or a drop cancels the new dialogs and the messages stay written. `said` is
   * what the first y did for the other messages, kept for the last line.
   */
  private askAgain(c: OpenConfirm, moved: readonly Moved[], said: readonly string[], head: string, bad: boolean): OpenConfirm {
    const ids = moved.map((m) => m.msg);
    const lines = [
      ...moved.map((m) => t('confirm.moved-line', { ...fromTo(m), msg: m.msg })),
      ...(said.length ? [t('confirm.first-y-stands', { said: said.join('; ') })] : []),
      ...moved.flatMap((m) => summaryLines(m.reply, c.modem)),
    ];
    // The messages the first y left unkeyed for another reason stay named in the last line.
    const others = bad ? c.written.filter((x) => !ids.includes(x)) : [];
    return {
      spec: c.spec, lines, modem: c.modem, training: c.training, prepareIds: moved.map((m) => m.prepareId), written: ids,
      writeText: `${head}${others.length ? `; ${idsWaiting(others)}` : ''}`.replace(/\. $/, ''), preparedAt: Date.now(), conn: this.conn, seq: ++seq,
    };
  }

  /**
   * key_confirm for one prepare, after the y, never sooner than KEY_MIN_MS after the prepare (the
   * core refuses one under 0.5 s; this waits the rest, it never confirms without the y). The
   * result in words: gale-key's reason when it refused; `lost` when the core no longer holds the
   * dialog on this connection (its exact words, api.md 270063f / gale_key.cpp take()).
   */
  private async keyConfirm(c: OpenConfirm, id: string): Promise<{ ok: boolean; lost: boolean; text: string; moved?: Moved; detail?: string }> {
    const wait = KEY_MIN_MS - (Date.now() - c.preparedAt);
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    if (c.conn !== this.conn) return { ok: false, lost: true, text: t('confirm.conn-lost-long') };
    const k = await this.d.api.key_confirm({ prepare_id: id, confirm: 'Y' });
    if (!k.ok) {
      const e = coreText(k.error ?? noReply());
      return { ok: false, lost: CORE_DIALOG_GONE_ERRORS.some((g) => String(k.error ?? '').startsWith(g)), text: t('confirm.not-keyed', { error: e }) };
    }
    // `controller` is the station controller's reply; for one release the core gives the same object as `gale_key`.
    const reply = k.controller && typeof k.controller === 'object' ? k.controller : k.gale_key;
    const g = reply && typeof reply === 'object' ? (reply as Record<string, unknown>) : {};
    const what = k.kind === 'standing' ? t('confirm.standing-grant-for', { mode: coreText(k.mode) }) : `${coreText(k.msg_id || k.burst)}`;
    // The radio moved on its schedule since the question (the controller link): the core sent
    // nothing, the dialog confirmed is spent, and the answer holds a new one for the new channel.
    // The caller asks the y again with it (askAgain); a y is never carried over to a channel it
    // was not given for. An answer with no new dialog leaves nothing to ask with.
    if (k.asked === false) {
      const m = { msg: coreText(k.msg_id || k.burst), was: coreText(k.channel_was), now: coreText(k.channel) };
      const text = t('confirm.not-keyed-moved', { what, ...fromTo(m) });
      if (k.kind === 'standing' || k.prepare_id === undefined || k.prepare_id === null || String(k.prepare_id) === '') return { ok: false, lost: false, text };
      return { ok: false, lost: false, text, moved: { ...m, prepareId: String(k.prepare_id), reply: k } };
    }
    // On the controller route the frame goes to the station controller over SIS, not to gale-key.
    const viaController = isControllerRoute(c.modem) && k.kind !== 'standing';
    const who = t(viaController ? 'confirm.who-controller' : 'confirm.who-gale-key');
    if (g.ok === false) return { ok: false, lost: false, text: t('confirm.refused-what', { who, what, reason: coreText(g.reason || t('confirm.no-reason')) }) };
    if (g.answered === false) return { ok: true, lost: false, text: t('confirm.took-it', { what, who }) };
    if (k.kind === 'standing') return { ok: true, lost: false, text: t('confirm.granted', { what }) };
    // The send result. The core's note is the core's text: a profile whose words draw no {note} shows
    // it, unchanged, as the help line's hover instead (ui-review PLAN.md, Task 1.3 step 1).
    const sent = viaController ? 'confirm.handed-to-controller' : 'confirm.asked-of-gale-key';
    const detail = k.note && !String(sheet().text[sent] ?? '').includes('{note}') ? coreText(k.note) : undefined;
    return { ok: true, lost: false, text: t(viaController ? 'confirm.handed-to-controller' : 'confirm.asked-of-gale-key', { what, note: coreText(k.note || t('confirm.outbox-shows', { who })) }), ...(detail ? { detail } : {}) };
  }

  /**
   * step_confirm for a station step, after the y, never sooner than KEY_MIN_MS after its prepare
   * (the core refuses one under 0.5 s), with the answer the prepare asked for. A step that keys is
   * answered when its key ends.
   */
  private async stepConfirm(c: OpenConfirm): Promise<{ ok: boolean; text: string }> {
    const step = c.spec.step!.step;
    const wait = KEY_MIN_MS - (Date.now() - c.preparedAt);
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    if (c.conn !== this.conn) return { ok: false, text: t('confirm.refused', { refused: t('confirm.not-done'), why: connLost() }) };
    const r = await this.d.api.step_confirm({ prepare_id: c.prepareIds[0], answer: c.answer ?? '', confirm: 'Y' }, KEYING.includes(step));
    return stepResult(step, r);
  }

  /**
   * ale_call_confirm for an ALE call, after the y, never sooner than KEY_MIN_MS after its prepare
   * (the core refuses one under 0.5 s). Placed means asked of the controller: BOOK shows the link.
   */
  private async aleConfirm(c: OpenConfirm): Promise<{ ok: boolean; text: string }> {
    const to = c.spec.ale!.to;
    const wait = KEY_MIN_MS - (Date.now() - c.preparedAt);
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    if (c.conn !== this.conn) return { ok: false, text: t('confirm.ale-not-placed-lost', { to, lost: connLost() }) };
    return aleResult(to, await this.d.api.ale_call_confirm({ prepare_id: c.prepareIds[0], confirm: 'Y' }));
  }

  /** Bumped when the connection to the core is lost: a dialog held on it is gone. */
  private conn = 0;

  /**
   * The WebSocket to the core went down or reconnected (App.tsx): every y dialog held on it is
   * gone in the core (api.md 270063f: dropped when its connection closes). An open question that
   * holds one is closed, "connection lost, open it again"; nothing is confirmed or retried.
   */
  connectionLost(): void {
    this.conn++;
    this.unsentCancels.clear();
    const c = this.current;
    if (!c || !c.prepareIds.length) return;
    this.flight++;
    this.current = null;
    this.d.show(null);
    this.d.say(`${connLost()}${c.written.length ? `; ${idsWaiting(c.written)}` : ''}`, true);
  }

  /** Cancels whose request never left (the link was down): sent again before the next question. */
  private unsentCancels = new Set<string>();

  /** gale-key's prepare is dropped: the question closed any way but a y that keyed. A step's goes by step_cancel. */
  private keyCancel(id: string | undefined): Promise<void> {
    if (id === undefined) return Promise.resolve();
    const cancel = id.startsWith(STEP_ID_PREFIX) ? this.d.api.step_cancel(id)
      : id.startsWith(ALE_ID_PREFIX) ? this.d.api.ale_call_cancel(id) : this.d.api.key_cancel(id);
    return cancel.then((r) => {
      if (!r.ok && r.delivery === 'not-sent') this.unsentCancels.add(id);
      else this.unsentCancels.delete(id);
    });
  }

  /**
   * After an n, or a question dropped with its y dialog held: what each written message is now.
   * A send whose n the core undoes (spec.undoes) is read back once its key_cancel is answered,
   * until the core shows the undo (at most UNDO_WAIT_MS), and the line says what it is. Every
   * other send stays written, as the line has always said, with no read.
   */
  private sayAfterNo(prefix: string, written: string[], spec: ConfirmSpec, cancels: Promise<void>[], error = false): void {
    if (!written.length) return this.d.say(prefix, error);
    if (!spec.undoes) return this.d.say(`${prefix}; ${idsWaiting(written)}`, error);
    const want = spec.undoes === 'receipt' ? 'cancelled' : 'held';
    void Promise.all(cancels).then(async () => {
      const end = Date.now() + UNDO_WAIT_MS;
      const words: string[] = [];
      let notUndone = false;
      for (const id of written) {
        let st = '';
        for (;;) {
          const g = await this.d.api.get({ id });
          const m = g.ok && Array.isArray(g.messages) ? (g.messages[0] as Record<string, unknown> | undefined) : undefined;
          st = String(m?.state ?? '').toLowerCase();
          if (st === want || Date.now() >= end) break;
          await new Promise((r) => setTimeout(r, WRITTEN_POLL_MS));
        }
        const u = undone(id, st, spec.undoes!);
        words.push(u.text);
        if (!u.ok) notUndone = true;
      }
      this.d.say(`${prefix}; ${words.join('; ')}`, error || notUndone);
    });
  }

  /** Every cancel that didn't leave, once more (at the next question). */
  private retryCancels(): void {
    for (const id of [...this.unsentCancels]) this.keyCancel(id);
  }

  no(): void {
    if (!this.current) return;
    const c = this.current;
    const cancels = c.prepareIds.map((x) => this.keyCancel(x));
    this.current = null;
    this.d.show(null);
    if (!c.written.length) this.d.say(t('confirm.no-nothing-done'));
    else this.sayAfterNo(t('confirm.no-not-keyed'), c.written, c.spec, cancels);
  }
}

/** A message the core did not send because the radio moved since the question, with the core's new dialog. */
interface Moved {
  /** The message. */
  msg: string;
  /** The channel the question showed, and the one the controller chooses now (labels). */
  was: string;
  now: string;
  /** The new dialog the core holds for it, and the answer that carries its summary (`confirm`, `expires_s`). */
  prepareId: string;
  reply: CoreReply;
}

/** The two channel labels of a radio that moved, as the sheet's slots {was} and {now}. */
const fromTo = (m: { was: string; now: string }) => ({ was: m.was || t('confirm.unknown'), now: m.now || t('confirm.unknown') });

/** The question when its y dialog is gone in the core (a reconnect, or the core says so). */

/** How long to wait without a recognized write state, and how often to poll. */
export const WRITTEN_WAIT_MS = 10_000;
export const WRITTEN_POLL_MS = 250;

/** The line while a burst send waits for the core to write what it queued: the question comes after. */
export function writePending(ids: readonly string[], gap = false): string {
  return t(gap ? 'confirm.write-held-gap' : 'confirm.write-pending', { ids: ids.join(', ') });
}

/** The least time from a prepare to its key_confirm (the core refuses under 0.5 s). */
export const KEY_MIN_MS = 600;

/**
 * The core's words when it no longer holds the y dialog on this connection (appliance-core 270063f,
 * src/gale_key.cpp GaleKey::take): the question is lost, as on a reconnect.
 */
// The key_confirm API returns these errors from gale_key.cpp. They are wire values.
const CORE_DIALOG_GONE_ERRORS = [
  'no such y dialog held (cancelled, used or expired): open it again',
  "that y dialog has expired (gale-key's token lasts 120 s): open it again",
  'that y dialog was opened on another connection: confirm it there, or open it again here',
];

/** The modes gale-web turns on, by the words its questions use, as the core names them. */

/** A message written and not keyed: where it waits. */

/** How long an n waits for the core to show its undo (the core undoes at key_cancel, or on its next 100 ms pass). */
export const UNDO_WAIT_MS = 2000;

/** What a message is after an n the core undoes (ConfirmSpec.undoes); "not undone: ..." when the core did not undo it. */
export function undoneText(id: string, state: string, undoes: 'receipt' | 'held'): string {
  return undone(id, state, undoes).text;
}

/** undoneText, with whether the core undid it (ok) or not ("not undone: ..."). */
function undone(id: string, state: string, undoes: 'receipt' | 'held'): { text: string; ok: boolean } {
  if (undoes === 'receipt' && state === 'cancelled') return { text: t('confirm.undone-receipt', { id }), ok: true };
  if (undoes === 'held' && state === 'held') return { text: t('confirm.undone-held', { id }), ok: true };
  if (state === 'written') return { text: t('confirm.not-undone-written', { id, waiting: waitingKey() }), ok: false };
  return { text: t('confirm.not-undone', { id, state: state ? coreText(state) : t('confirm.not-read') }), ok: false };
}

/**
 * The summary for the y, from the prepare's `confirm` (the core's docs/api.md, "key_prepare,
 * key_confirm, key_cancel"): what is keyed, its `service`, the `channel` the station controller
 * chose (a label, never a frequency) and `id`, whether a station ID goes out. `control` and `ptt`
 * are shown when the core gives them (it has none with the controller link). A standing grant
 * names its mode and its service. `world` is read where `service` is missing, for one release.
 * Each value through safeText; the core already replaces any frequency in the text it passes on.
 */
export function summaryLines(p: CoreReply, modem: string | null = null): string[] {
  const c = p.confirm && typeof p.confirm === 'object' ? (p.confirm as Record<string, unknown>) : null;
  const exp = typeof p.expires_s === 'number' ? ` ${t('confirm.answer-within', { s: p.expires_s })}` : '';
  // With no summary, the line names who keys: on the controller route the station controller does
  // (gate.ts controllerKeys()), elsewhere gale-key. A standing grant is gale-key's (no modem given).
  if (!c) return [t(isControllerRoute(modem) ? 'confirm.prepared-controller' : 'confirm.prepared-gale-key', { exp })];
  const tv = (v: unknown) => coreText(v) || t('confirm.unknown');
  const service = tv(c.service ?? c.world).toUpperCase();
  if (c.kind === 'standing') return [t('confirm.standing-grant', { mode: tv(c.mode), service, exp })];
  const id = t(c.id === true ? 'confirm.id-goes' : c.id === false ? 'confirm.id-none' : 'confirm.id-unsaid');
  const more = [c.control !== undefined ? t('confirm.control', { value: tv(c.control) }) : '', c.ptt !== undefined ? t('confirm.ptt', { value: tv(c.ptt).toUpperCase() }) : ''].join('');
  return [
    t('confirm.keys-line', { msg: tv(c.msg_id ?? c.burst), service, channel: tv(c.channel) }),
    t('confirm.station-id', { id, more, exp }),
  ];
}

/**
 * The messages a send wrote (gale-key prepares each by its msg_id): the reply's `ids`, else the
 * one id in `field`. None when the send was refused.
 */
export function writtenIds(r: CoreReply, field: string): string[] {
  if (!r.ok) return [];
  if (Array.isArray(r.ids) && r.ids.length) return (r.ids as unknown[]).map(String).filter(Boolean);
  const one = r[field];
  return one !== undefined && one !== null && String(one) !== '' ? [String(one)] : [];
}

export const unknownSend = (): string => t('confirm.unknown-send');

/**
 * The note for a reply to a call that queues traffic. A timeout or a link lost after the
 * request went out leaves the outcome unknown (the core may already have queued it), so it
 * never says "not sent" then.
 */
export function sendNote(r: CoreReply, ok: string, refused: string = t('confirm.not-sent')): { text: string; error?: boolean } {
  if (r.ok) return { text: ok };
  if (r.delivery === 'unknown') return { text: t('confirm.refused', { refused: t('confirm.unknown-send'), why: coreText(r.error ?? noReply()) }), error: true };
  return { text: t('confirm.refused', { refused, why: coreText(r.error ?? noReply()) }), error: true };
}
