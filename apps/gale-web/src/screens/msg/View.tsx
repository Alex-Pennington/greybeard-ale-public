import { voiceProfile } from '../../core/voice';
// MSG-VIEW, Read a message (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term
// view_key as built). Tabs TEXT, DECODED, EVENTS, PROPS (Left/Right or a click). Opening marks
// the message read without a question (calls.ts UNASKED: markReadOnOpen is the one place). QSL,
// done, discard, export, tag and correct act at once (calls.ts DIRECT, direct.ts) and u undoes
// the last; K (the receipt) and T (send it again) are traffic and ask. QSL, done, discard, K, the
// tag and the corrected copy are in-box marks, offered on a message received only. The tag, the corrected
// copy and the send-again values are typed in a panel in place on this screen, never a pop-up.

import { VIEW_KEYS, VIEW_TABS } from './keys';
export { VIEW_TABS };
import { decodePcm, Player } from '../radio/player';
import { routedFor, routedText } from './routed';
import { useStationServices } from '../radio/engineering';
import { itemService } from '../../core/services';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import type { GetReply } from '../../core/core-api.gen';
import { hideFreqs } from '../../core/paths';
import { NO_HEADER } from '../check';
import { useActions, useFrame, type Action, type Keypress } from '../../state/context';
import css from '../../frame/frame.module.css';
import { askQslReceipt, askRetransmit, sendsText, type RetransmitValues } from './acts';
import { undoAction } from './common';
import { inStore } from '../../confirm/store';
import { doCorrect, doExport, doMark, doQsl, doTag, type Undo } from './direct';
import { setClip } from './clip';
import { t, textIdOf, tt } from '../../sheet';
import { dash, errText, unknown } from './text';
import { openReply } from './reply';
import {
  ackMark, arrivedOn, decodedBytes, decodeLines, deliveryMark, deliveryStateText, headingOn, precText, receiptByText, dtgText, groupLines, inStateText, isUnverified, messageLines, noHeader, outStateHelp, outStateText, PAGE_ROWS, propValue, propKeys, receiptText, receptionLines, unverifiedNote, whenText, whenTimeText, type MsgRow,
} from './rows';

/** A tab's words, the sheet's (tab-<TAB>). */
const tabWord = (x: (typeof VIEW_TABS)[number]): string => t(`tab-${x}`);

/**
 * The one place a message is marked read: opening it (`get` with read Y). calls.ts UNASKED
 * names this function, and calls.guard.ts lets only it make this change without ask().
 */
function markReadOnOpen(api: Api, k: Keypress, id: string): Promise<CoreReply> {
  // The store at this showing (W4 re-check: confirm/store.ts), as every change made at once.
  return inStore(api, k.training, () => api.get({ id, read: true }));
}

interface Viewed {
  /** Its service (`service`; `world` for one release); '' when it names none. */
  service?: string;
  id: string;
  direction: string;
  from: string;
  to: string;
  prec: string;
  body: string;
  coreState: string;
  created_at?: number;
  updated_at?: number;
  row: MsgRow | null;
  events: { seq?: number; ts?: number; text?: string }[] | null;
  props: Record<string, unknown> | null;
  decoded: string | null;
  decodedNote: string;
  corrected: string;
  /** Out: receipted and by whom (the core's receipt-back); in: the id of our message a receipt answers. */
  receipted: boolean;
  delivered: boolean;
  deliveryState: MsgRow['delivery_state'];
  receipt: MsgRow['receipt'];
  receiptFor: string;
  /** How a received message was heard (get only); null when the core sends none. */
  reception: Record<string, unknown> | null;
}

/** How a received message was heard: get's top-level reception block, or null. */
function receptionOf(r: CoreReply): Record<string, unknown> | null {
  const rec = (r as Partial<GetReply>).reception;
  return rec && typeof rec === 'object' ? (rec as Record<string, unknown>) : null;
}

export function viewedOf(r: CoreReply, id: string): Viewed | null {
  const ms = Array.isArray(r.messages) ? (r.messages as Record<string, unknown>[]).filter((x) => x && typeof x === 'object') : [];
  if (!r.ok || !ms.length) return null;
  const m = ms[0];
  const row = Array.isArray(r.inbox) ? ((r.inbox as MsgRow[]).find((x) => x && typeof x === 'object') ?? null) : null;
  return {
    id: String(m.id ?? id),
    direction: String(m.direction ?? row?.direction ?? 'in'),
    from: String(m.from ?? unknown()),
    to: String(m.to ?? unknown()),
    prec: String(m.prec ?? unknown()),
    body: String(m.body ?? ''),
    coreState: String(m.state ?? ''),
    // Its service: get's message, else its in-box row.
    service: itemService(m) || itemService(row),
    created_at: typeof m.created_at === 'number' ? m.created_at : row?.created_at,
    updated_at: typeof m.updated_at === 'number' ? m.updated_at : undefined,
    row,
    events: Array.isArray(r.events) ? (r.events as Viewed['events']) : null,
    props: r.props && typeof r.props === 'object' ? (r.props as Record<string, unknown>) : null,
    decoded: 'decoded' in r ? String(r.decoded ?? '') : null,
    decodedNote: String(r.decoded_note ?? ''),
    corrected: String(r.corrected_text ?? ''),
    receipted: m.receipted === true,
    delivered: m.delivered === true || row?.delivered === true,
    deliveryState: typeof m.delivery_state === 'string' ? m.delivery_state : row?.delivery_state,
    receipt: m.receipt && typeof m.receipt === 'object' ? (m.receipt as MsgRow['receipt']) : null,
    receiptFor: String(m.receipt_for ?? ''),
    // get's reception sits beside messages (core-api.json get.reception, api_inbox.cpp:1846), not in
    // messages[0]: reading it from m showed no reception on a real core (T3 run 5).
    reception: receptionOf(r),
  };
}

type Panel = null | 'tag' | 'correct' | 'transmit';

function VoicePlayback({ id, name }: { id: string; name: string }) {
  const { api, say } = useFrame();
  const player = useRef<Player | null>(null);
  const [playing, setPlaying] = useState(false);
  useEffect(() => () => player.current?.close(), []);

  const toggle = async () => {
    if (playing) {
      player.current?.stop();
      setPlaying(false);
      return;
    }
    if (!Player.available()) {
      say(t('view-voice.no-sound'), true);
      return;
    }
    player.current ??= new Player();
    const p = player.current;
    const generation = p.begin();
    setPlaying(true);
    for (let from = 0; from < 960_000;) {
      const reply = await api.voice_audio({ id, from_sample: from, max_samples: 16_000 });
      if (p.gen !== generation) return;
      const pcm = decodePcm(reply);
      if (typeof pcm === 'string') {
        setPlaying(false);
        say(pcm, true);
        return;
      }
      if (pcm.rate !== 8000 || pcm.channels !== 1 || pcm.samples.length > 16_000 ||
          (pcm.samples.length === 0 && !pcm.done)) {
        p.stop();
        setPlaying(false);
        say(t('view-voice.invalid'), true);
        return;
      }
      p.queue(pcm);
      if (pcm.done) break;
      from += pcm.samples.length;
    }
    window.setTimeout(() => {
      if (p.gen === generation) setPlaying(false);
    }, p.ahead() * 1000);
  };

  return (
    <div data-testid="view-voice">
      <span data-testid="view-voice-name" {...tt('view-voice-name', { name })} />
      <button data-testid="view-voice-play" type="button" onClick={() => void toggle()} {...tt(playing ? 'view-voice-play.stop' : 'view-voice-play')} />
    </div>
  );
}

export function View() {
  const { api, ask, dispatch, state, say, runKey, shown } = useFrame();
  const services = useStationServices();
  const id = state.msg;
  const [m, setM] = useState<Viewed | null>(null);
  /** route_list as read when this message opened: its routed state and ALE position (audit A). */
  const [routes, setRoutes] = useState<CoreReply | null>(null);
  const [error, setError] = useState('');
  const [tab, setTab] = useState(0);
  const [panel, setPanel] = useState<Panel>(null);
  const [tagText, setTagText] = useState('');
  const [fix, setFix] = useState('');
  const [tx, setTx] = useState<RetransmitValues>({ to: '', de: '', ale: '', key: '', compress: false, lines: '' });
  const [keys, setKeys] = useState<string[]>([]);
  const pane = useRef<HTMLPreElement>(null);
  const live = useRef(true);
  const [undo, setUndo] = useState<Undo | null>(null);
  const took = (p: Promise<Undo | null>) => void p.then((u) => live.current && setUndo(u));

  // Opening: get with read Y (marks it read). Reading it again after an act: get without read.
  const reload = useCallback(async (opening = false) => {
    if (!id) return;
    const r = opening ? await markReadOnOpen(api, shown, id) : await api.get({ id });
    if (!live.current) return;
    const v = viewedOf(r, id);
    if (!v) {
      setError(r.ok ? t('view-error.none', { id }) : t('view-error.open', { id, error: errText(r) }));
      return;
    }
    setError('');
    setM(v);
  }, [api, id, shown]);

  useEffect(() => {
    let on = true;
    // A read: the routing rules and the last routed messages (6397d05 route_list).
    void api.route_list().then((r) => { if (on) setRoutes(r); });
    return () => {
      on = false;
    };
  }, [api, id]);

  useEffect(() => {
    live.current = true;
    void reload(true);
    return () => {
      live.current = false;
    };
  }, [reload]);

  // A panel opens with the cursor in its first field (data-first).
  useEffect(() => {
    if (panel) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [panel]);

  const after = () => void reload(false);
  const msg = m ? { id: m.id, from: m.from, to: m.to, state: m.row?.state, read: m.row?.read, processed: m.row?.processed, discarded: m.row?.discarded, tag: m.row?.tag, service: m.service } : null;
  const inbound = m?.direction !== 'out';
  // A modem decode (80f5721): no content check (check.ts says why), every byte shown.
  const unverified = !!m && (isUnverified({ core_state: m.coreState }) || (m.row ? isUnverified(m.row) : false));
  // A decode with no header: its UNKNOWN sender and recipient say so (check.ts NO_HEADER).
  const partyText = (v: string | undefined) => (unverified && noHeader({ unverified: true }, v) ? t('view-party.no-header', { mark: NO_HEADER.mark, detail: NO_HEADER.detail }) : String(v ?? unknown()));
  const need = (f: (x: NonNullable<typeof msg>, k: Keypress) => void) => (k: Keypress) => (msg ? f(msg, k) : say(t('view-not-open'), true));
  const scroll = (by: number) => () => {
    const p = pane.current;
    if (!p) return;
    const line = parseFloat(getComputedStyle(p).lineHeight) || 20;
    p.scrollTop += by * line;
  };
  const closePanel = () => setPanel(null);

  // y: the groups go to the app's own paste buffer always (Compose's Ctrl+Shift+V reads it), and
  // to the system clipboard when it takes them: in the kiosk it may not (W5 checks it).
  const copyGroups = () => {
    if (!m) return;
    const g = groupLines(m.body);
    const text = g.lines.join('\n');
    const what = t('view-copy.what', { n: g.lines.length, kind: t(g.groups ? 'view-copy.groups' : 'view-copy.text') });
    setClip(text);
    const inApp = t('view-copy.in-app', { what });
    const clip = typeof navigator !== 'undefined' ? navigator.clipboard : undefined;
    if (!clip?.writeText) {
      say(inApp);
      return;
    }
    clip.writeText(text).then(
      () => say(t('view-copy.clipboard', { what })),
      () => say(inApp),
    );
  };

  const openTransmit = async () => {
    if (!m) return;
    setTx({ to: m.from, de: String(state.status?.station ?? ''), ale: '', key: '', compress: false, lines: '' });
    setPanel('transmit');
    const r = await api.keys_list();
    // The nets of the keys held (keys_list's KeyRow has no name: its net is what a send names).
    if (live.current && r.ok && Array.isArray(r.keys)) setKeys([...new Set((r.keys as { net?: unknown }[]).map((k) => String(k?.net ?? '')).filter(Boolean))]);
  };

  let actions: Action[];
  if (panel === 'tag') {
    actions = [
      { ...VIEW_KEYS.setTheTag, run: need((x, k) => { took(doTag(api, k, x, tagText, say, after)); closePanel(); }) },
      { ...VIEW_KEYS.close, run: closePanel },
    ];
  } else if (panel === 'correct') {
    actions = [
      { ...VIEW_KEYS.saveTheCopy, run: need((x, k) => { took(doCorrect(api, k, x, fix, m?.corrected ?? '', say, after)); closePanel(); }) },
      { ...VIEW_KEYS.close2, run: closePanel },
    ];
  } else if (panel === 'transmit') {
    actions = [
      { ...VIEW_KEYS.sendItAgain, run: need((x) => { askRetransmit(ask, api, x, tx, after, Boolean(m?.corrected)); closePanel(); }) },
      { ...VIEW_KEYS.close3, run: closePanel },
    ];
  } else {
    actions = [
      ...(inbound ? [
        { ...VIEW_KEYS.gotItQsl, run: need((x, k) => took(doQsl(api, k, x, say, after))) },
        // A modem decode takes no receipt (the core marks it QSL and sends none, with no y): no K (#28).
        ...(unverified ? [] : [{ ...VIEW_KEYS.gotItReceipt, run: need((x) => askQslReceipt(ask, api, x, after)) }]),
        { ...VIEW_KEYS.done, run: need((x, k) => took(doMark(api, k, x, 'processed', say, after))) },
        { ...VIEW_KEYS.discard, run: need((x, k) => took(doMark(api, k, x, 'discarded', say, after))) },
      ] as Action[] : []),
      { ...VIEW_KEYS.export, run: need((x, k) => took(doExport(api, k, x, say))) },
      undoAction(undo, setUndo, say),
      { ...VIEW_KEYS.copyGroups, run: copyGroups },
      { ...VIEW_KEYS.sendAgain, run: () => void openTransmit() },
      // The tag and the corrected copy are in-box marks: the core keeps them for messages received
      // only (api_inbox.cpp incoming, "the in-box marks are for messages received"; #28 item 3).
      ...(inbound ? [
        { ...VIEW_KEYS.tag, run: () => { setTagText(m?.row?.tag ?? ''); setPanel('tag'); } },
        { ...VIEW_KEYS.correct, run: () => { setFix(m?.corrected || messageLines(m?.body).join('\n')); setPanel('correct'); } },
      ] as Action[] : []),
      ...(inbound ? [{ ...VIEW_KEYS.reply, run: need((x) => void openReply(api, dispatch, say, { ...x, unverified: unverified || undefined }, services)) }] as Action[] : []),
      { ...VIEW_KEYS.nextTab, run: () => setTab((tab + 1) % VIEW_TABS.length), bar: false },
      { ...VIEW_KEYS.previousTab, run: () => setTab((tab + VIEW_TABS.length - 1) % VIEW_TABS.length), bar: false },
      { ...VIEW_KEYS.down, run: scroll(1), bar: false },
      { ...VIEW_KEYS.up, run: scroll(-1), bar: false },
      { ...VIEW_KEYS.pageDown, run: scroll(PAGE_ROWS), bar: false },
      { ...VIEW_KEYS.pageUp, run: scroll(-PAGE_ROWS), bar: false },
      { ...VIEW_KEYS.back, run: () => dispatch({ type: 'back' }) },
    ];
  }
  useActions(actions);

  const cur = VIEW_TABS[tab];
  let lines: string[] = [];
  if (m) {
    if (cur === 'TEXT') {
      // A modem decode: every byte, as the core escaped it, every line kept (nothing trimmed).
      lines = unverified ? decodeLines(m.body) : messageLines(m.body);
      if (m.corrected) lines = [...lines, '', t('view-corrected-rule'), ...messageLines(m.corrected)];
    } else if (cur === 'DECODED') {
      lines = m.decoded === null ? [t('view-no-decoded')] : m.decoded ? messageLines(m.decoded) : [m.decodedNote || t('view-no-key')];
    } else if (cur === 'EVENTS') {
      lines = m.events === null ? [t('view-no-events-given')] : m.events.length
        ? m.events.map((e) => t('view-event-line', { time: whenTimeText(e.ts), text: hideFreqs(e.text) }))
        : [t('view-no-events')];
    } else {
      lines = m.props === null ? [t('view-no-details')] : propKeys().filter(([k]) => k in m.props!).map(([k, label]) => `${label.padEnd(14)}${propValue(m.props![k])}`);
      const heard = receptionLines(m.reception);
      if (heard.length) lines = [...lines, '', ...heard];
    }
  }

  const row = m?.row;
  /** The out message as the row helpers read it: the link's state and the receipt, kept apart. */
  const sent = (x: Viewed): MsgRow => ({ id: x.id, core_state: x.coreState, receipted: x.receipted, receipt: x.receipt, delivered: x.delivered, delivery_state: x.deliveryState });
  const linkHelp = (x: Viewed) => outStateHelp(sent(x));
  const field = (label: string, value: string, onChange: (v: string) => void, testid: string, firstField = false, width = '24ch') => (
    <label data-testid="view-field-label" className={css.fieldLabel}>
      {label}{' '}
      <input data-first={firstField ? '1' : undefined} className={css.input} style={{ width }} data-testid={testid} value={value} spellCheck={false} autoComplete="off"
        onChange={(e) => onChange(e.target.value)} />
    </label>
  );

  const routed = m ? routedFor(routes, m.id) : null;
  const recordedVoice = m?.reception?.voice;
  const voice = recordedVoice != null && typeof recordedVoice === 'object' && 'profile' in recordedVoice
    ? voiceProfile(recordedVoice.profile) : undefined;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-VIEW">
      <h1 data-testid="view-title" className={css.h1} {...(m ? tt(inbound ? 'view-title.from' : 'view-title.to', { party: partyText(inbound ? m.from : m.to), id: m.id }) : tt('view-title.open', { id: id ?? '' }))} />
      {error && <p className={css.errorText} data-testid="view-error" data-text-id="view-error">{error}</p>}
      {m && voice && <VoicePlayback key={m.id} id={m.id} name={voice.name} />}
      {m && unverified && <p className={`${css.panelTitle} ${css.tHeld}`} data-testid="view-unverified" {...tt('view-unverified', { note: unverifiedNote(), bytes: decodedBytes(m.body) })} />}
      {m && (
        <>
          {headingOn() && (
            // The head as the message's heading, in the order of the standard's: precedence and DTG,
            // then from, then to (E16; AM 6 Net Plan Annex J, J.1.3, Table J-1, format lines 5 to 7).
            <div className={css.heading} data-testid="view-heading">
              <span className={css.headingLabel} data-testid="view-head-prec-label" {...tt('view-head-prec-label')} /><span className={css.headingValue} data-testid="view-head-prec">{precText(m.prec)}</span>
              <span className={css.headingLabel} data-testid="view-head-dtg-label" {...tt('view-head-dtg-label')} /><span className={css.headingValue} data-testid="view-head-dtg">{row ? dtgText(row) : dash()}</span>
              <span className={css.headingLabel} data-testid="view-head-from-label" {...tt('view-head-from-label')} /><span className={`${css.headingValue} ${css.headingWide}`} data-testid="view-from">{partyText(m.from)}</span>
              <span className={css.headingLabel} data-testid="view-head-to-label" {...tt('view-head-to-label')} /><span className={`${css.headingValue} ${css.headingWide}`} data-testid="view-to">{partyText(m.to)}</span>
            </div>
          )}
          <div className={css.head} data-testid="view-head">
            <span data-testid="view-head-record-label" {...tt('view-head-record-label')} /><span data-testid="view-head-record">{String(row?.record ?? dash())}</span>
            {!headingOn() && <><span data-testid="view-head-dtg-label" {...tt('view-head-dtg-label')} /><span data-testid="view-head-dtg">{row ? dtgText(row) : dash()}</span></>}
            <span data-testid="view-head-received-label" {...tt('view-head-received-label')} /><span data-testid="view-head-received">{whenText(m.created_at)}</span>
            <span data-testid="view-head-stored-label" {...tt('view-head-stored-label')} /><span data-testid="view-head-stored">{whenText(m.updated_at)}</span>
            {!headingOn() && <>
              <span data-testid="view-head-from-label" {...tt('view-head-from-label')} /><span data-testid="view-from">{partyText(m.from)}</span>
              <span data-testid="view-head-to-label" {...tt('view-head-to-label')} /><span data-testid="view-to">{partyText(m.to)}</span>
            </>}
            <span data-testid="view-head-state-label" {...tt('view-head-state-label')} /><span data-testid="view-state" data-text-id={inbound && row ? textIdOf(inStateText(row)) : undefined}>{inbound && row ? inStateText(row) : <>{outStateText({ id: m.id, core_state: m.coreState })}{linkHelp(m) ? t('view-state.help', { help: linkHelp(m) }) : ''}</>}</span>
            {!inbound && !arrivedOn() && <><span data-testid="view-head-receipt-label" {...tt('view-head-receipt-label')} /><span data-testid="view-receipt">{receiptText(sent(m), t('view-receipt.none'))}{sent(m).receipt?.receipt_id ? t('view-receipt.row', { row: sent(m).receipt!.receipt_id ?? '' }) : ''}</span></>}
            {inbound && m.receiptFor && <><span data-testid="view-head-receipt-for-label" {...tt('view-head-receipt-for-label')} /><span data-testid="view-receipt-for" {...tt('view-receipt-for', { id: m.receiptFor })} /></>}
            <span data-testid="view-head-tag-label" {...tt('view-head-tag-label')} /><span data-testid="view-tag">{row?.tag || dash()}</span>
            <span data-testid="view-head-qsl-label" {...tt('view-head-qsl-label')} /><span data-testid="view-head-qsl">{row?.qsl?.length ? row.qsl.join(', ') : dash()}</span>
            {!inbound && !arrivedOn() && <><span data-testid="view-head-delivery-label" {...tt('view-head-delivery-label')} /><span data-testid="view-delivery">{deliveryStateText({ delivered: row?.delivered, delivery_state: m.deliveryState }) || dash()}</span></>}
            {row?.corrected && <><span data-testid="view-head-corrected-label" {...tt('view-head-corrected-label')} /><span data-testid="view-head-corrected" {...tt('view-head-corrected')} /></>}
            {routed && <><span data-testid="view-head-routed-label" {...tt('view-head-routed-label')} /><span data-testid="view-routed" className={routed.failed ? css.errorText : undefined}>{routedText(routed)}</span></>}
          </div>
          {!inbound && arrivedOn() && (
            // A message sent: did it arrive? The three facts kept apart, each from its own core field (E4).
            <div className={css.arrived} data-testid="view-arrived">
              <span className={css.arrivedTitle} data-testid="view-arrived-title" {...tt('arrived-col')} />
              <span className={css.arrivedLabel} data-testid="view-mark-ack-label" {...tt('arrived-ack')} /><span data-testid="view-mark-ack">{ackMark(sent(m))}</span>
              <span className={css.arrivedLabel} data-testid="view-mark-delivery-label" {...tt('arrived-delivery')} /><span data-testid="view-mark-delivery">{deliveryMark(sent(m))}</span>
              <span className={css.arrivedLabel} data-testid="view-mark-receipt-label" {...tt('arrived-receipt')} /><span data-testid="view-mark-receipt">{receiptByText(sent(m)) ? `${receiptByText(sent(m))}${sent(m).receipt?.receipt_id ? t('view-receipt.row', { row: sent(m).receipt!.receipt_id ?? '' }) : ''}` : t('view-receipt.none')}</span>
            </div>
          )}
        </>
      )}

      {panel === 'tag' && (
        <div className={css.panel} data-testid="panel-tag">
          <div data-testid="panel-tag-title" className={css.panelTitle} {...tt('panel-tag-title')} />
          <input data-first="1" className={css.input} style={{ width: '60ch' }} maxLength={80} data-testid="f-tag" value={tagText} spellCheck={false} autoComplete="off"
            onChange={(e) => setTagText(e.target.value)}
            onKeyDown={(e) => {
              // Enter goes through the frame's checks, as the action's own key does (review N5).
              if (e.key === 'Enter' && !e.ctrlKey) {
                e.preventDefault();
                runKey(VIEW_KEYS.setTheTag.key);
              }
            }} />
        </div>
      )}
      {panel === 'correct' && (
        <div className={css.panel} data-testid="panel-correct">
          <div data-testid="panel-correct-title" className={css.panelTitle} {...tt('panel-correct-title')} />
          <textarea data-first="1" className={css.textarea} style={{ width: '100%' }} rows={8} data-testid="f-correct" value={fix} spellCheck={false}
            onChange={(e) => setFix(e.target.value)} />
        </div>
      )}
      {panel === 'transmit' && m && (
        <div className={css.panel} data-testid="panel-transmit">
          <div data-testid="panel-transmit-title" className={css.panelTitle} {...tt('panel-transmit-title')} />
          <div data-testid="tx-sends">{sendsText(Boolean(m.corrected))}</div>
          <div data-testid="panel-transmit-to-bar" className={css.bar}>
            {field(t('f-tx-to'), tx.to, (v) => setTx({ ...tx, to: v.toUpperCase() }), 'f-tx-to', true, '16ch')}
            {field(t('f-tx-de'), tx.de, (v) => setTx({ ...tx, de: v.toUpperCase() }), 'f-tx-de', false, '12ch')}
            {field(t('f-tx-ale'), tx.ale, (v) => setTx({ ...tx, ale: v.toUpperCase() }), 'f-tx-ale', false, '12ch')}
          </div>
          <div data-testid="panel-transmit-lines-bar" className={css.bar}>
            <label data-text-id="f-tx-key" data-testid="panel-transmit-key-label" className={css.fieldLabel}>
              {t('f-tx-key')}{' '}
              <select className={css.input} data-testid="f-tx-key" value={tx.key} onChange={(e) => setTx({ ...tx, key: e.target.value })}>
                <option value="" {...tt('f-tx-key.none')} />
                {keys.map((k) => <option key={k} value={k}>{k}</option>)}
              </select>
            </label>
            <label data-text-id="f-tx-compress" data-testid="panel-transmit-compressed-label" className={css.fieldLabel}>
              <input type="checkbox" data-testid="f-tx-compress" checked={tx.compress} onChange={(e) => setTx({ ...tx, compress: e.target.checked })} /> {t('f-tx-compress')}
            </label>
            {field(t('f-tx-lines'), tx.lines, (v) => setTx({ ...tx, lines: v }), 'f-tx-lines', false, '12ch')}
          </div>
          <div data-testid="panel-transmit-route" className={css.dim} {...tt('panel-transmit-route', { modem: String(state.status?.modem ?? unknown()) })} />
        </div>
      )}

      <div className={css.tabs} role="tablist">
        {VIEW_TABS.map((x, i) => (
          <button type="button" role="tab" key={x} aria-selected={i === tab} className={i === tab ? `${css.tab} ${css.tabOn}` : css.tab}
            data-testid={`tab-${x}`} onClick={() => setTab(i)}
            onMouseEnter={() => dispatch({ type: 'hover', help: t('tab.help', { label: tabWord(x) }) })}
            onMouseLeave={() => dispatch({ type: 'hover', help: null })}>
            {tabWord(x)}
          </button>
        ))}
      </div>
      <pre ref={pane} className={css.pane} data-testid="view-pane" data-tab={cur} data-text-id="core">{lines.join('\n')}</pre>
    </section>
  );
}
