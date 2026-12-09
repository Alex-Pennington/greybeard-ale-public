// A Message Machine list as a real table (spec section 1): click selects a row, double click
// opens it (as Enter), the wheel scrolls, hover puts the row's help on the help line, and the
// selected row is shown inverse and kept in view. Keys come from the screen's actions.

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useFrame } from '../../state/context';
import { t, textIdOf, tt } from '../../sheet';
import css from '../../frame/frame.module.css';
import { isUnverified, noHeader, stateTone, type MsgRow } from './rows';
import { rowState } from './keys';
import { unknown } from './text';
import { decodeSource, NO_HEADER } from '../check';
import { heardOf, heardSlots, namesDecode } from '../decode';

/** A row's message id; a modem decode carries a compact dim tag (check.ts decodeSource()), as MAIN shows. */
export function idCell(m: MsgRow): ReactNode {
  if (!isUnverified(m)) return m.id;
  // The new profile names the waveform, channel label and size; classic keeps its short tag (decode.ts).
  const h = heardOf(m);
  if (h && namesDecode()) return <>{m.id} <span className={css.dim} data-testid="decode-tag" {...tt('msg-list.decode-heard', heardSlots(h))} /></>;
  return <>{m.id} <span className={css.dim} data-testid="decode-tag" {...tt('msg-list.decode-tag', { source: decodeSource() })} /></>;
}

/** A row's From or To cell: a decode with no header shows a dim mark, never UNKNOWN. */
export function partyCell(m: MsgRow, party: 'from' | 'to'): ReactNode {
  const v = m[party];
  return noHeader(m, v) ? <span className={css.dim} data-testid="no-header">{NO_HEADER.mark}</span> : (v ?? unknown());
}

/** A row's state as the core names it (core_state, else state), lower case; '' for a row with none. */
// rowState lives in keys.ts (plain data the harness imports): re-exported for the screens.
export { rowState } from './keys';

export interface Column<T> {
  head: string;
  cell: (row: T, n: number) => ReactNode;
  /** Narrow columns line up right (#, attempts). */
  right?: boolean;
  /** The cell's hover text, when it has one (HEARD's last heard: its age). */
  title?: (row: T) => string | undefined;
  /**
   * A group's name: the neighbouring columns with the same group share one head over their own
   * (OUTBOX's Arrived? over its three marks). Columns with none span both head rows.
   */
  group?: string;
  /** A tag for tests and the harness, set on the column's head and cells (data-mark). */
  mark?: string;
}

const TONE: Record<string, string | undefined> = {
  new: css.tNew, failed: css.tFailed, qsl: css.tQsl, held: css.tHeld, onair: css.tOnAir,
};

export function MsgList<T extends MsgRow | { id: string }>({
  rows, columns, sel, onSelect, onOpen, testid, empty, active = true, rowClass, scrollOn,
}: {
  rows: T[];
  columns: Column<T>[];
  sel: number;
  onSelect: (n: number) => void;
  onOpen: (n: number) => void;
  testid: string;
  empty: string;
  /** Off for the list that does not have the keys (MSG-PENDING's other list): no inverse row. */
  active?: boolean;
  /** A class of the screen's own for a row (RX LOG's colours), beside the message tones. */
  rowClass?: (row: T) => string | undefined;
  /**
   * When given, the pick is scrolled into view only when this changes (RX LOG passes the pick's
   * key), so rows arriving above it never pull a list scrolled by hand back to it.
   */
  scrollOn?: unknown;
}) {
  const { dispatch, questionOpen } = useFrame();
  const body = useRef<HTMLTableSectionElement>(null);

  const grouped = columns.some((c) => c.group);
  const follow = scrollOn === undefined;
  useEffect(() => {
    const tr = body.current?.children[sel] as HTMLElement | undefined;
    tr?.scrollIntoView?.({ block: 'nearest' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [follow ? sel : scrollOn, follow ? rows.length : 0]);

  return (
    <div className={css.listWrap} data-testid={testid}>
      <table className={css.list}>
        <thead>
          <tr>
            {columns.map((c, i) => {
              if (!c.group) return <th data-testid="msg-list-head" data-text-id={textIdOf(c.head)} key={c.head} rowSpan={grouped ? 2 : undefined} className={c.right ? css.right : undefined}>{c.head}</th>;
              if (columns[i - 1]?.group === c.group) return null;
              const span = columns.slice(i).findIndex((x) => x.group !== c.group);
              return <th data-testid="msg-list-group" data-text-id={textIdOf(c.group)} key={`group-${c.group}`} colSpan={span < 0 ? columns.length - i : span} className={css.groupHead}>{c.group}</th>;
            })}
          </tr>
          {grouped && (
            <tr>
              {columns.map((c, i) => c.group ? <th data-testid="msg-list-head" data-text-id={textIdOf(c.head)} data-mark={c.mark} key={c.head} className={columns[i - 1]?.group !== c.group ? css.groupStart : undefined}>{c.head}</th> : null)}
            </tr>
          )}
        </thead>
        <tbody ref={body}>
          {rows.map((r, n) => {
            const tone = 'state' in r || 'core_state' in r ? stateTone(r as MsgRow) : null;
            const cls = [n === sel && active ? css.selRow : '', tone ? TONE[tone] ?? '' : '', rowClass?.(r) ?? ''].filter(Boolean).join(' ');
            return (
              <tr
                key={`${r.id}-${n}`}
                className={cls || undefined}
                aria-selected={n === sel && active}
                data-testid={`${testid}-row-${n}`}
                data-id={r.id}
                // For tests and the harness: the core's own state, whether it is selected and whether its
                // receipt came back, read from the row rather than its words.
                data-state={rowState(r)}
                data-selected={n === sel && active ? 'true' : 'false'}
                data-receipted={'receipted' in r ? String((r as MsgRow).receipted === true) : undefined}
                onClick={() => !questionOpen && onSelect(n)}
                onDoubleClick={() => !questionOpen && onOpen(n)}
                onMouseEnter={() => dispatch({ type: 'hover', help: t('msg-list.row-help', { id: r.id }) })}
                onMouseLeave={() => dispatch({ type: 'hover', help: null })}
              >
                {columns.map((c, i) => {
                  // A cell whose words are one sheet entry names it (src/sheet.ts textIdOf).
                  const v = c.cell(r, n);
                  return <td data-testid="msg-list-cell" data-text-id={typeof v === 'string' ? textIdOf(v) : undefined} data-mark={c.mark} key={c.head} className={[c.right ? css.right : '', c.group && columns[i - 1]?.group !== c.group ? css.groupStart : ''].filter(Boolean).join(' ') || undefined} title={c.title?.(r)}>{v}</td>;
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
      {rows.length === 0 && <p className={css.dim} data-testid={`${testid}-empty`} data-text-id={textIdOf(empty)}>{empty}</p>}
    </div>
  );
}

/**
 * State kept for a screen across its showings (Esc back from MSG-VIEW finds the same row, the
 * same toggles, the same filter). In memory only: a reload starts fresh.
 */
const memory = new Map<string, unknown>();

export function useRemembered<T>(key: string, init: T): [T, (v: T) => void] {
  const [v, setV] = useState<T>(() => (memory.has(key) ? (memory.get(key) as T) : init));
  const set = (x: T) => {
    memory.set(key, x);
    setV(x);
  };
  return [v, set];
}

/** Set a remembered value from outside its screen (HEARD Enter sets CALLS's station filter). */
export function remember<T>(key: string, v: T): void {
  memory.set(key, v);
}

/** Tests start each case fresh. */
export function forgetRemembered(): void {
  memory.clear();
}
