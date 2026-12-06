// TUNER, Antenna tuner (W3): a Station screen (gale-web-screens.md section 7, W3 TUNER; gale-term
// TUNER `l` as built; docs/ldg-tuner.md section 5). The LDG AT-200PC, through the message core:
// gale-web never opens the tuner's socket. The core forwards the tuner_* calls and carries the
// tuner's block in its status ("tuner"), absent when the tuner's socket is not there.
//
// Keys: r recall, b bypass, 1 and 2 antenna (plain keys: the daemon refuses a relay change while
// keyed; direct.ts), s store (asks), t tune (a transmit: protected, refused while TX is locked
// and in training; acts.ts), g read again. In training every key that changes the tuner is
// refused. A core without the tuner calls (76390b1) gets "tuner not available from this core".
//
// The channel view (rule 7, contract_rev 2 and 3; docs/ldg-tuner.md 5.4 and 5.7; gale-term
// tuner_lines as built) is a pane of its own, display only: the channel's RX and TX antennas, the
// port the tuner is on and who sent it (port_by), the port this channel's recall last ran on, the
// pending return to ant_rx after a transmit with its time, and whether the port is the
// pre-transmit switch or an override. The core sends tuner_channel, tuner_pre_tx and
// tuner_post_tx; no key here does. 1 and 2 stay the operator's override, which the next channel
// change undoes. Tune and store go on ant_tx only, so the blocked list names refused-antenna.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { trainingOn } from '../../state/frame';
import css from '../../frame/frame.module.css';
import {
  atText, checked, num, overrideWords, portByWords, rev3, rfOn, rule7, tunerNoRule7, tunerNotAvailable, tunerPlain, tunerPort, tunerTraining, type Block,
} from './common';
import { doAntenna, doBypass, doRecall } from './direct';
import { askStore, askTune } from './acts';
import { tunerFit } from '../../frame/fit';
import { t, textIdOf, tt } from '../../sheet';
import { keyed } from '../radio/words';

type Tone = 'dim' | 'error' | 'bright' | 'normal' | 'head';

/**
 * What blocks a tune now, one reason each, as the body's "Tuning blocked" lists them; empty when
 * nothing on the screen blocks it (t still checks the route, and asks). With no block: the tuner
 * is absent. t says the first reason at once instead of opening the m/f chooser (walk defect 8).
 */
export function tuneBlocks(block: Block | null, training: boolean): string[] {
  if (!block) return [t('tuner.blocks.absent-all')];
  const out: string[] = [];
  if (training) out.push(tunerTraining());
  if (block.present !== true) out.push(t('tuner.blocks.absent'));
  if (block.tx_locked !== false) out.push(t('tuner.blocks.tx-locked', { why: String(block.tx_why || t('tuner.blocks.tx-locked.default')) }));
  const { channel } = rule7(block);
  const port = tunerPort(block);
  if (channel && channel.ant_tx !== null && port !== channel.ant_tx) out.push(t('tuner.blocks.not-on-tx', { tx: channel.ant_tx }));
  return out;
}

/** The body's lines: [text, tone]. */
export function tunerLines(block: Block | null, where: string, training: boolean, lastError: string): [string, Tone][] {
  const out: [string, Tone][] = [];
  if (!block) {
    out.push([t('tuner.line.absent', { where }), 'error']);
    if (lastError) out.push([t('tuner.line.last-reply', { why: lastError }), 'error']);
    out.push([t('tuner.line.blocked-head'), 'head'], [t('tuner.line.absent-all'), 'error']);
    return out;
  }
  const present = block.present === true;
  const ver = Array.isArray(block.version) && block.version.length === 2 ? t('tuner.line.version', { a: String(block.version[0]), b: String(block.version[1]) }) : '';
  out.push(present ? [t('tuner.line.present', { port: String(block.port ?? '?'), ver }), 'normal'] : [t(block.port_error ? 'tuner.line.absent-port.why' : 'tuner.line.absent-port', { port: String(block.port ?? '?'), why: String(block.port_error ?? '') }), 'error']);
  const rl = (block.relays && typeof block.relays === 'object' ? block.relays : {}) as Record<string, unknown>;
  const rv = (k: string) => (rl[k] === null || rl[k] === undefined ? '-' : String(rl[k]));
  out.push([t('tuner.line.relays', { L: rv('L'), C: rv('C'), hilo: rv('hilo'), antenna: rv('antenna'), bypass: rl.bypass === true ? t('tuner.yes') : rl.bypass === false ? t('tuner.no') : '-' }), 'bright']);
  const mt = block.meter && typeof block.meter === 'object' ? (block.meter as Record<string, unknown>) : null;
  out.push(mt
    ? [t('tuner.line.meter', { fwd: num(mt.fwd_w, 2), ref: num(mt.ref_w, 2), swr: num(mt.swr_from_fwd_ref, 2), at: atText(mt.at) }), 'normal']
    : [t('tuner.line.meter.none'), 'dim']);
  const lt = block.last_tune && typeof block.last_tune === 'object' ? (block.last_tune as Record<string, unknown>) : null;
  out.push(lt
    ? [t('tuner.line.tune', { kind: String(lt.kind ?? '?'), result: lt.ok === true ? t('tuner.tune.result.ok') : t('tuner.tune.result.failed', { why: String(lt.reason ?? '?') }), bypass: lt.bypass ? t('tuner.tune.bypass', { bypass: String(lt.bypass) }) : '', at: atText(lt.at) }), lt.ok === true ? 'normal' : 'error']
    : [t('tuner.line.tune.none'), 'dim']);
  const le = block.last_error && typeof block.last_error === 'object' ? (block.last_error as Record<string, unknown>) : null;
  if (le) {
    out.push([t('tuner.line.error', { code: String(le.code ?? '?'), reason: String(le.reason ?? ''), at: atText(le.at) }), 'error']);
    const plain = typeof le.code === 'string' ? tunerPlain(le.code) : null;
    if (plain) out.push([t('tuner.line.plain', { plain }), 'error']);
  }
  if (block.busy) out.push([t('tuner.line.busy', { busy: String(block.busy) }), 'bright']);
  if (where !== t('tuner.where.core')) out.push([t('tuner.line.from', { where }), 'dim']);
  const blocked = tuneBlocks(block, training).map((b) => `  ${b}`);
  out.push([t(blocked.length ? 'tuner.line.blocked-head' : 'tuner.line.tuning-head'), 'head']);
  for (const b of blocked) out.push([b, 'error']);
  if (!blocked.length) out.push([t('tuner.line.not-blocked'), 'normal']);
  out.push([t('tuner.line.relays-head'), 'head']);
  if (training) out.push([t('tuner.line.relays.training'), 'error']);
  else if (block.keyed !== false) out.push([t('tuner.line.relays.keyed', { why: String(block.keyed_why || t('tuner.line.relays.cant-tell')) }), 'error']);
  else if (rfOn(block) !== null) out.push([t('tuner.line.relays.rf', { w: num(rfOn(block), 2), at: atText((block.meter as Record<string, unknown>).at) }), 'error']);
  else out.push([t('tuner.line.relays.allowed', { why: String(block.keyed_why ?? '') }), 'normal']);
  return out;
}

/**
 * The channel view: per-channel antennas (rule 7), display only. Empty with no block. Never a
 * frequency: the block has none.
 */
export function channelLines(block: Block | null): [string, Tone][] {
  if (!block) return [];
  const out: [string, Tone][] = [];
  const { served, rev, channel } = rule7(block);
  const port = tunerPort(block);
  const r3 = rev3(block);
  const pv = (v: number | null) => (v === null ? '-' : String(v));
  if (r3) out.push([t('tuner.ch.antenna', { port: pv(port), by: portByWords(r3.portBy) }), r3.portBy === 'unknown' ? 'dim' : 'normal']);
  if (!served) {
    out.push([t('tuner.ch.no-rule7', { why: tunerNoRule7(rev === null ? t('tuner.ch.rev-absent') : String(rev)) }), 'error']);
    return out;
  }
  if (!channel) {
    out.push([t('tuner.ch.none'), 'dim']);
    return out;
  }
  const ro = channel.recalled_on !== null ? t('tuner.ch.recalled', { port: channel.recalled_on }) : t('tuner.ch.not-recalled');
  out.push([t('tuner.ch.line', { rx: pv(channel.ant_rx), tx: pv(channel.ant_tx), port: pv(port), recalled: ro }), 'bright']);
  if (r3?.pending) {
    // Section 5.7's line: why the receiver is still on ant_tx. The body's Error row says why.
    const role = port !== null && port === channel.ant_tx ? t('tuner.ch.role-tx') : '';
    out.push([t('tuner.ch.pending', { port: pv(port), role, since: atText(r3.since) }), 'error']);
  } else {
    const ov = overrideWords(channel, port, r3 ? r3.portBy : null);
    if (ov) out.push([t('tuner.ch.override', { words: ov }), 'bright']);
  }
  return out;
}

const ABSENT_KEYS: ReadonlySet<string> = new Set(['r', 'b', '1', '2', 's', 't']);

export function Tuner() {
  const { api, ask, dispatch, state, say } = useFrame();
  const [served, setServed] = useState<boolean | null>(null);
  const [replyBlock, setReplyBlock] = useState<Block | null>(null);
  const [lastError, setLastError] = useState('');
  const [choosing, setChoosing] = useState(false);
  const live = useRef(true);

  const seen = useCallback((s: boolean, b: Block | null) => {
    if (!live.current) return;
    setServed(s);
    if (b) setReplyBlock(b);
  }, []);

  const load = useCallback(async () => {
    const c = checked(await api.tuner_status());
    if (!live.current) return;
    seen(c.served, c.block);
    setLastError(c.ok ? '' : c.why);
    return c.served;
  }, [api, seen]);

  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load]);

  const st = state.status;
  const statusBlock = st?.tuner && typeof st.tuner === 'object' && 'present' in st.tuner ? (st.tuner as Block) : null;
  const block = statusBlock ?? replyBlock;
  const where = statusBlock ? t('tuner.where.core') : replyBlock ? t('tuner.where.reply') : st?.ok ? t('tuner.where.no-block') : t('tuner.where.unreadable');
  const training = trainingOn(state);
  // The core says whether a tuner is fitted at all (frame/fit.ts): with none the screen says so and has no tuner keys.
  const fit = tunerFit(state.radio.tuner, state.status);
  // Known absent once the status or a reply has said so: no block at all, or a block with no tuner behind it.
  const absent = served === true && (!block || block.present !== true);

  const back: Action = { ...keyed('radio-TUNER', choosing ? 'close' : 'back'), run: () => (choosing ? (setChoosing(false), say(t('tuner.no-tune'))) : dispatch({ type: 'back' })) };
  const again: Action = { ...keyed('radio-TUNER', served === false ? 'ask-again' : 'again'), run: () => void load().then((s) => s === false && say(tunerNotAvailable(), true)) };
  let actions: Action[];
  if (!fit.fitted) actions = [back];
  else if (served === false) actions = [again, back];
  else if (choosing) {
    actions = [
      { ...keyed('radio-TUNER', 'memory'), changes: true, run: () => { setChoosing(false); askTune(ask, api, 'memory', seen); } },
      { ...keyed('radio-TUNER', 'full'), changes: true, run: () => { setChoosing(false); askTune(ask, api, 'full', seen); } },
      back,
    ];
  } else {
    actions = [
      { ...keyed('radio-TUNER', 'recall'), changes: true, run: (k) => void doRecall(api, k, null, say, seen) },
      { ...keyed('radio-TUNER', 'bypass'), changes: true, run: (k) => void doBypass(api, k, say, seen) },
      { ...keyed('radio-TUNER', 'antenna-1'), changes: true, run: (k) => void doAntenna(api, k, 1, say, seen) },
      { ...keyed('radio-TUNER', 'antenna-2'), changes: true, run: (k) => void doAntenna(api, k, 2, say, seen) },
      { ...keyed('radio-TUNER', 'store'), changes: true, run: () => askStore(ask, api, seen) },
      { ...keyed('radio-TUNER', 'tune'), changes: true,
        run: () => {
          if (training) return say(t('tuner.tune.training', { why: tunerTraining() }), true);
          const why = tuneBlocks(block, false);
          return why.length ? say(t('tuner.tune.blocked', { why: why.join('; ') }), true) : setChoosing(true);
        } },
      again,
      back,
    ];
    // No tuner daemon: r, b, 1, 2, s and t are drawn as unavailable with the reason, not as live
    // keys that each answer "tuner absent". Nothing is asked of the core for them.
    if (absent) actions = actions.map((a) => (ABSENT_KEYS.has(a.key) ? { ...a, unavailable: t('tuner.absent-why') } : a));
  }
  useActions(actions);

  const lines = served === false || !fit.fitted ? [] : tunerLines(block, where, training, lastError);
  const chLines = served === false || !fit.fitted ? [] : channelLines(block);
  const tone = { dim: css.dim, error: css.errorText, bright: css.panelTitle, normal: undefined, head: css.panelTitle };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-TUNER">
      <h1 data-testid="tuner-title" className={css.h1} {...tt('tuner-title')} />
      <p data-testid="tuner-about" className={css.dim} {...tt('tuner-about')} />
      {!fit.fitted && <p className={css.dim} data-testid="tuner-not-fitted" {...tt('tuner-not-fitted', { why: fit.why })} />}
      {fit.fitted && served === false && <p className={css.errorText} data-testid="tuner-not-served" data-text-id={textIdOf(tunerNotAvailable())}>{tunerNotAvailable()}</p>}
      {fit.fitted && served === null && <p data-testid="tuner-reading" className={css.dim} {...tt('tuner-reading')} />}
      {choosing && (
        <div className={css.panel} data-testid="panel-tune">
          <div data-testid="panel-tune-title" className={css.panelTitle} {...tt('panel-tune-title')} />
        </div>
      )}
      {chLines.length > 0 && (
        <pre className={css.pane} data-testid="tuner-channel" aria-label={t('tuner-channel.aria')}>
          {chLines.map(([text, k], i) => <div key={i} className={tone[k]} data-testid={`tuner-channel-line-${i}`}>{text}</div>)}
        </pre>
      )}
      {lines.length > 0 && (
        <pre className={css.pane} data-testid="tuner-body">
          {lines.map(([text, k], i) => <div key={i} className={tone[k]} data-testid={`tuner-line-${i}`}>{text}</div>)}
        </pre>
      )}
    </section>
  );
}
