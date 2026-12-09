// A modem decode's details as the in box reports them (the core's `heard` block on a decode row,
// docs/api.md): the words MAIN's Received line and popup, and the in box's id tag, draw from it.
// Only what the core reports is shown: a field it leaves empty reads "?", never a guess, and a
// channel is a table label, never a frequency (hideFreqs).
import { hideFreqs } from '../core/paths';
import { sheet, t } from '../sheet';
import { NO_CHECK_WHY, checkDetail } from './check';

export interface Heard {
  waveform: string;
  mode: string;
  channel: string;
  radio: string;
  bytes: number;
  text: boolean;
}

/** The `heard` block of a core row, or null for a core that sends none. */
export function heardOf(row: unknown): Heard | null {
  const o = row && typeof row === 'object' ? (row as Record<string, unknown>) : null;
  const h = o?.heard && typeof o.heard === 'object' ? (o.heard as Record<string, unknown>) : null;
  if (!h) return null;
  const s = (v: unknown): string => hideFreqs(v).trim();
  return { waveform: s(h.waveform), mode: s(h.mode), channel: s(h.channel), radio: s(h.radio), bytes: typeof h.bytes === 'number' ? h.bytes : -1, text: h.text === true };
}

const unknown = (): string => t('compose-unknown');
const or = (v: string): string => v || unknown();

/** "1 byte", "23 bytes". */
export function sizeText(n: number): string {
  return t(n === 1 ? 'decode-size.one' : 'decode-size.other', { n });
}

/**
 * Whether this profile words a decode's line (the new profile). Both profiles carry the line's entries (the
 * sheets hold the same tags); classic's switch, decode-line.on, is empty and classic keeps its own line.
 */
export const namesDecode = (): boolean => !!sheet().text['decode-line.on'];

/** The slots of a decode's line (waveform, channel label, size), for a tag ending "no content check". */
export function heardSlots(h: Heard, extra: Record<string, string | number> = {}): Record<string, string | number> {
  return { waveform: or(h.waveform), channel: or(h.channel), size: h.bytes >= 0 ? sizeText(h.bytes) : unknown(), ...extra };
}

/** The popup's lines, one per fact, from the row and its heard block (service already a label). */
export function popupLines(id: string, h: Heard | null, service: string, when: string, check = checkDetail(undefined, NO_CHECK_WHY.decode)): { key: string; text: string }[] {
  const modem = h ? (h.mode ? t('main-decode-modem.mode', { waveform: or(h.waveform), mode: h.mode }) : or(h.waveform)) : unknown();
  const size = h && h.bytes >= 0 ? sizeText(h.bytes) : unknown();
  const content = h && h.bytes >= 0 ? t(h.text ? 'main-decode-content.text' : 'main-decode-content.bytes', { size }) : unknown();
  return [
    { key: 'title', text: t('main-decode-title', { id }) },
    { key: 'modem', text: t('main-decode-modem', { value: modem }) },
    { key: 'channel', text: t('main-decode-channel', { value: or(h?.channel ?? '') }) },
    { key: 'service', text: t('main-decode-service', { value: or(service) }) },
    { key: 'radio', text: t('main-decode-radio', { value: or(h?.radio ?? '') }) },
    { key: 'time', text: t('main-decode-time', { value: when }) },
    { key: 'content', text: t('main-decode-content', { value: content }) },
    { key: 'check', text: check },
  ];
}
