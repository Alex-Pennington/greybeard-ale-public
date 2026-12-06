// The confirm panel: replaces the action bar and help line in place (no pop-up). It takes
// focus when it opens; its keydown handler is the only place a yes can come from, and it
// asks judgeKey() about the native event, so isTrusted is the browser's own flag.

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent } from 'react';
import { judgeClick, judgeKey, judgeTyping, type Verdict } from './protected';
import { keysOf, t, textIdOf, tt } from '../sheet';
import type { OpenConfirm } from './controller';
import css from '../frame/frame.module.css';

export interface ConfirmPanelProps {
  confirm: OpenConfirm;
  onAnswer: (v: 'yes' | 'no') => void;
  /** The verdict rules: judgeKey, always, outside tests. */
  judge?: typeof judgeKey;
  /** The typed check's rules: judgeTyping, always, outside tests. */
  judgeType?: typeof judgeTyping;
}

export function ConfirmPanel({ confirm, onAnswer, judge = judgeKey, judgeType = judgeTyping }: ConfirmPanelProps) {
  const keys = keysOf('confirm');
  const ref = useRef<HTMLDivElement>(null);
  const openedAt = useRef<number>(Number.POSITIVE_INFINITY);
  const [flash, setFlash] = useState<string | null>(null);
  // The typed check (N10): until the asked text is typed and Enter pressed, no y counts.
  const expect = confirm.spec.typed ?? null;
  const [typed, setTyped] = useState('');
  const [typedDone, setTypedDone] = useState(expect === null);

  // Armed from the moment it is on screen and focused, on the event.timeStamp clock. A panel
  // shows one question for its whole life: Question remounts it for every new one, so the arm
  // window and the flash always start fresh (one mechanism, review G16/G17).
  useLayoutEffect(() => {
    ref.current?.focus();
    openedAt.current = performance.now();
  }, []);

  useEffect(() => {
    if (!flash) return;
    const t = setTimeout(() => setFlash(null), 1500);
    return () => clearTimeout(t);
  }, [flash]);

  const act = (v: Verdict) => {
    if (v === 'yes' || v === 'no') onAnswer(v);
    else if (v === 'press-y') setFlash(t('confirm.press-y'));
    else if (v === 'early') setFlash(t('confirm.too-soon'));
  };

  const onKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    const n = e.nativeEvent;
    // Text-size keys still work under a question; nothing else leaves the panel.
    if (n.ctrlKey && ['=', '+', '-', '0'].includes(n.key)) return;
    e.preventDefault();
    e.stopPropagation();
    if (!typedDone && expect !== null) {
      const step = judgeType(n, typed, expect);
      if (step.kind === 'no') return onAnswer('no');
      if (step.kind === 'done') {
        setTypedDone(true);
        // Armed afresh: a y typed together with the text is dropped as early.
        openedAt.current = performance.now();
        return;
      }
      if (step.kind === 'untrusted') setFlash(t('confirm.type-it'));
      if (step.kind === 'mismatch') setFlash(t('confirm.not-exact'));
      setTyped(step.buffer);
      return;
    }
    act(judge(n, openedAt.current));
  };

  const click = (target: 'yes' | 'no') => (e: ReactMouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (target === 'yes' && !typedDone) return setFlash(t('confirm.type-it'));
    act(judgeClick(target));
  };

  return (
    <div
      ref={ref}
      className={css.confirm}
      role="group"
      aria-label={t('confirm.aria-label')}
      data-testid="confirm"
      tabIndex={-1}
      onKeyDown={onKeyDown}
      onBlur={() => setTimeout(() => ref.current?.focus(), 0)}
      onContextMenu={click('no')}
    >
      <div data-testid="confirm-title" data-text-id={textIdOf(confirm.spec.title)} className={css.confirmTitle}>{confirm.spec.title}</div>
      {confirm.lines.map((l, i) => (
        <div data-testid="confirm-line" data-text-id={textIdOf(l)} key={i} className={css.confirmLine}>{l}</div>
      ))}
      {expect !== null && (
        <div className={css.confirmLine} data-testid="confirm-typed" data-done={typedDone} {...(typedDone ? tt('confirm.typed-done', { expect }) : tt('confirm.typed-ask', { expect, typed }))} />
      )}
      <div className={css.confirmAsk}>
        <span data-testid="confirm-question" data-text-id={textIdOf(confirm.spec.question)} className={css.confirmQuestion}>{confirm.spec.question}</span>
        <button type="button" tabIndex={-1} className={css.btnNo} data-testid="confirm-no" onMouseDown={click('no')}>
          <b>{keys.no.key}</b> {keys.no.label}
        </button>
        <button type="button" tabIndex={-1} className={css.btnYes} data-testid="confirm-yes" onMouseDown={click('yes')}>
          <b>{keys.yes.key}</b> {keys.yes.label}
        </button>
        <span className={css.confirmFlash} data-testid="confirm-flash" data-text-id={textIdOf(flash)} role="status">{flash ?? ''}</span>
      </div>
    </div>
  );
}

/**
 * The confirm panel as the frame shows it: one panel per question. A new question (a new seq)
 * is a new panel, so nothing of the last one (its arm time, its flash) carries over.
 */
export function Question(props: ConfirmPanelProps) {
  return <ConfirmPanel key={props.confirm.seq} {...props} />;
}
