// Nothing on screen ever shows key material, passphrases, frequencies or secrets (spec
// section 4; gale-term "Secret fields"). No reply key containing these words is drawn by
// gale-term, whatever the form. gale-web goes further: the client removes such keys from
// every reply before it reaches screen state, so no screen can draw one by mistake.
// The radio side (appliance-core 80f5721 docs/api.md, "Channels go by name, never by
// frequency") promises no reply key with khz, hz or freq in it; the client holds the core to it.

import { t } from '../sheet';

export const HIDDEN_WORDS = ['freq', 'hz', 'passphrase', 'secret'] as const;

export function hiddenKey(key: string): boolean {
  const k = key.toLowerCase();
  return HIDDEN_WORDS.some((w) => k.includes(w));
}

/** A copy of `value` with every object key holding a hidden word removed, at any depth. */
export function scrub<T>(value: T): T {
  if (Array.isArray(value)) return value.map((v) => scrub(v)) as unknown as T;
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      // A field's `secret: true` flag says what to hide and carries no secret itself. channel_put's
      // `frequency_changed` (the core's docs/api.md, "Station files") is a yes or no, never a value.
      if ((k === 'secret' || k === 'frequency_changed') && typeof v === 'boolean') out[k] = v;
      else if (!hiddenKey(k)) out[k] = scrub(v);
    }
    return out as T;
  }
  return value;
}

/**
 * No reply carries a frequency, CHANNELS' included. The core keeps every frequency in the channel
 * plan's file and never puts one in a reply or the log (appliance-core 18d33ed docs/api.md,
 * "Station files": channels_list is "Never a frequency"; channel_put's frequency "never comes back
 * in a reply"). So the client lets none through: scrubReply is scrub for every call. A frequency
 * shows only in CHANNELS' own box, as the operator types it, and in nothing the core sends.
 */
export function scrubReply<T>(_cmd: string | undefined, value: T): T {
  return scrub(value);
}

// gale-term's field_secret (tools/gale_term.py:2766), mirrored. A field's value is never
// shown when: the template marks it secret; its check is frequency or passphrase; its key is
// frequency or passphrase; the template sends it as=frequency or as=passphrase; it is typed
// again (again=) to match a secret field; or the template could not be read (blind), in
// which case every typed field is treated as secret.

export const SECRET_CHECKS = ['frequency', 'passphrase'] as const;
/** The note for a template whose every typed field is hidden. */
export const blindNote = (): string => t('secret.blind-note');

export interface FieldLike {
  key?: unknown;
  secret?: unknown;
  check?: unknown;
  as?: unknown;
  _as?: unknown;
  again?: unknown;
  _blind?: unknown;
}

const isSecretWord = (v: unknown) => (SECRET_CHECKS as readonly string[]).includes(String(v ?? '').toLowerCase());

export function fieldSecret(f: FieldLike, fields: readonly FieldLike[] = [], seen: Set<FieldLike> = new Set()): boolean {
  if (f.secret === true || isSecretWord(f.check)) return true;
  if (isSecretWord(f.key) || isSecretWord(f.as) || isSecretWord(f._as)) return true;
  if (f._blind) return true;
  const again = f.again;
  if (!again || seen.has(f)) return false;
  seen.add(f);
  return fields.some((g) => g !== f && g.key === again && fieldSecret(g, fields, seen));
}
