// BBS acts (W3): every change BBS-SETUP, BBS-GUARD and BBS-ROUTES make, each through one
// question, answered only by a keyboard y (confirm/protected.ts). Spec
// gale-term-mm-bbs-screens.md v1.2 section 3 and 5; gale-term as built (bbs_save, bbs_commit,
// guard_key, routes_key, routes_rerun, routes_switch, purge_start); docs/api.md BBS and purge.
//
// - Save (BBS-SETUP s): only the fields changed on the screen go, in one bbs_set. The act reads
//   bbs_get again first and refuses the save when it can't be read, or when a changed field was
//   changed elsewhere since the screen read it.
// - Machine mode ON and routing ON are protected (calls.ts PROTECTED_WHEN): the ask says gate:
//   'traffic' (the pinned gale-tx route or loopback, never in training, the route asked again
//   after the y), and the act reads bbs_get again after the y. Every other bbs_set field is asked
//   with no gate; such a save never carries machine_mode or routing. Machine mode OFF and routing
//   OFF go at once, and a rule moves at a press (direct.ts).
// - Purge (BBS-SETUP P) is protected (calls.ts PROTECTED): the dry run is read in the question's
//   own check, and again in the act; a different count refuses.
// - The guard list, the alias map and the rules are asked. A list replaced whole (guard_set) is
//   read again in the act and refused when it changed since the question.
// - The re-run (BBS-ROUTES R): the dry run in the check names the count; the real run is traffic.
// No call here dials, links or tunes: BBS-ROUTES only edits the ordered ALE address list, which
// the core hands to greybeard-ale's link controller.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { unknownSend } from '../../confirm/controller';
import type { CoreReply } from '../../core/types';
import { BBS_FIELDS, machineOnText, valueText, type BbsValues } from './fields';
import { fmt, t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

const err = (r: CoreReply) => String(r.error ?? t('bbs.no-reply'));
/**
 * W4 (W3 review N7): a result line says which store it changed. Every reply the practice station
 * gives carries "training": true (core/training.ts), so the act's own reply tells.
 */
export const practice = (r: CoreReply): string => (r.training === true ? t('bbs-practice') : '');
/** A lost reply after the y: the core may have acted. */
const lost = (r: CoreReply, what: string) => (r.delivery === 'unknown' ? t('bbs-acts.lost', { what: t(what), why: err(r) }) : null);

/** The fields changed on the screen: key -> new value. Fixed fields never count. */
export function bbsChanges(held: BbsValues, draft: BbsValues): BbsValues {
  const out: BbsValues = {};
  for (const f of BBS_FIELDS) {
    if (f.kind === 'fixed') continue;
    if (f.key in draft && draft[f.key] !== held[f.key]) out[f.key] = draft[f.key];
  }
  return out;
}

/** Each change in words, as the question lists them. */
export function changeLines(changes: BbsValues): string[] {
  return Object.entries(changes).map(([k, v]) => {
    const f = BBS_FIELDS.find((x) => x.key === k);
    return t('bbs-acts.change-line', { label: f?.label.trim() ?? k, value: valueText(k, v) });
  });
}

/** The changed fields someone else changed too, since the screen read them (bbs_get fresh). */
function movedSince(held: BbsValues, fresh: CoreReply, changes: BbsValues): string[] {
  return Object.keys(changes).filter((k) => fresh[k] !== held[k]).map((k) => BBS_FIELDS.find((x) => x.key === k)?.label.trim() ?? k);
}

/**
 * BBS-SETUP s: save the changed fields. Turning machine mode ON makes it the protected question
 * (gate traffic); otherwise a plain question.
 */
export function askBbsSave(ask: Ask, api: Api, held: BbsValues, draft: BbsValues, after: (reply: CoreReply) => void, say: (t: string, e?: boolean) => void): void {
  const changes = bbsChanges(held, draft);
  // Machine mode OFF is never saved here: it goes at once (direct.ts), on Enter.
  if (changes.machine_mode === false) delete changes.machine_mode;
  if (Object.keys(changes).length === 0) {
    say(t('bbs-acts.nothing-changed'));
    return;
  }
  // machine_mode and routing travel only on their own words below; plain holds the rest.
  const { machine_mode: mm, routing: _r, ...plain } = changes;
  const lines = [t('bbs-acts.save-head'), ...changeLines(changes)];
  /** After the y: bbs_get again. A refusal's words, or null to go on. */
  const doubt = async (): Promise<{ text: string; error: true } | null> => {
    const fresh = await api.bbs_get();
    if (!fresh.ok) return { text: t('bbs-acts.save-unread', { why: err(fresh) }), error: true };
    const moved = movedSince(held, fresh, changes);
    if (moved.length) return { text: t('bbs-acts.save-moved', { fields: moved.join(', ') }), error: true };
    return null;
  };
  // Review should-fix 6: each mode turned on is its own standing grant (Alex: "Standing y per
  // mode"), with its own question and gale-key grant. Machine mode and auto-QSL in one save would
  // grant one without saying so: they go in two saves.
  if (mm === true && changes.ack === 'auto') {
    say(t('bbs-acts.two-grants'), true);
    return;
  }
  if (mm === true) {
    ask({
      title: t('bbs-acts.mm-title'),
      gate: 'traffic',
      // An automatic sender is allowed where a service the station works lists the mode in its
      // table's automatic_modes (core/services.ts), and refused where none does. Its y is a
      // standing grant (Alex: "Standing y per mode"), and the question says so.
      service: { items: { auto: 'machine' }, what: t('bbs-acts.mm-service'), standing: t('bbs-acts.mm-standing') },
      lines: (modem) => [
        machineOnText(),
        t('bbs-acts.mm-obey'),
        t('bbs-acts.mm-route', { modem: String(modem) }),
        ...lines,
      ],
      question: t('bbs-acts.mm-question'),
      refused: t('bbs-acts.mm-refused'),
      act: async () => {
        const no = await doubt();
        if (no) return no;
        const r = await api.bbs_set({ ...plain, machine_mode: true });
        after(r);
        return r.ok ? { text: t('bbs-acts.mm-done', { practice: practice(r) }) } : { text: lost(r, 'bbs-acts.what-save') ?? t('bbs-acts.not-saved', { why: err(r) }), error: true };
      },
    });
    return;
  }
  // Auto-QSL turned on (ack auto) sends receipts by itself: the traffic gate, the service rule and the
  // standing grant, as machine mode and routing ON (the coordinator's ruling of 2026-11-26).
  const autoQsl = changes.ack === 'auto';
  ask({
    title: t('bbs-acts.save-title'),
    ...(autoQsl ? { gate: 'traffic' as const, service: { items: { auto: 'auto_qsl' as const }, what: t('bbs-acts.qsl-service'), standing: t('bbs-acts.qsl-standing') } } : {}),
    lines,
    question: t('bbs-acts.save-question'),
    refused: t('bbs-acts.save-refused'),
    act: async () => {
      const no = await doubt();
      if (no) return no;
      // machine_mode and routing never travel on this save: their last word is undefined.
      const r = await api.bbs_set({ ...plain, machine_mode: undefined, routing: undefined });
      after(r);
      return r.ok ? { text: t('bbs-acts.save-done', { practice: practice(r) }) } : { text: lost(r, 'bbs-acts.what-save') ?? t('bbs-acts.not-saved', { why: err(r) }), error: true };
    },
  });
}

/**
 * BBS-ROUTES o while routing is OFF: routing ON is protected (gate traffic); the act reads
 * bbs_get again after the y. Routing OFF goes at once (direct.ts doRoutingOff).
 */
export function askRoutingOn(ask: Ask, api: Api, after: () => void): void {
  ask({
    title: t('bbs-acts.ron-title'),
    gate: 'traffic',
    // Allowed where a worked service's table lists routing, refused where none does; the y is a
    // standing grant (Alex: "Standing y per mode").
    service: { items: { auto: 'routing' }, what: t('bbs-acts.ron-service'), standing: t('bbs-acts.ron-standing') },
    lines: (modem) => [
      t('bbs-acts.ron-sent'),
      t('bbs-acts.ron-obey'),
      t('bbs-acts.mm-route', { modem: String(modem) }),
    ],
    question: t('bbs-acts.ron-question'),
    refused: t('bbs-acts.ron-refused'),
    act: async () => {
      const fresh = await api.bbs_get();
      if (!fresh.ok) return { text: t('bbs-acts.ron-unread', { why: err(fresh) }), error: true };
      if (fresh.routing === true) {
        after();
        return { text: t('bbs-acts.ron-already') };
      }
      const r = await api.bbs_set({ routing: true });
      after();
      return r.ok ? { text: t('bbs-acts.ron-done', { practice: practice(r) }) } : { text: lost(r, 'bbs-acts.what-routing-on') ?? t('bbs-acts.not-changed', { why: err(r) }), error: true };
    },
  });
}

/** BBS-ROUTES B: the broadcast RI, struck from routed traffic. An asked change; no gate. */
export function askBroadcast(ask: Ask, api: Api, ri: string, after: () => void): void {
  const v = ri.trim().toUpperCase();
  ask({
    title: t('bbs-acts.bc-title'),
    lines: [v ? t('bbs-acts.bc-becomes', { ri: v }) : t('bbs-acts.bc-none')],
    question: t('bbs-acts.bc-question'),
    refused: t('bbs-acts.bc-refused'),
    act: async () => {
      const r = await api.bbs_set({ broadcast_ri: v });
      after();
      return r.ok ? { text: t(v ? 'bbs-acts.bc-done' : 'bbs-acts.bc-done-none', { ri: v, practice: practice(r) }) } : { text: t('bbs-acts.not-set', { why: err(r) }), error: true };
    },
  });
}

/** The most ids one dry run names (the limit it is asked with). */
export const PURGE_IDS = 200;

/**
 * The ids a dry run names: every one, or the first PURGE_IDS when there are more (the core's
 * limit). null when it names fewer than that, so they can't be compared.
 */
function dryIds(r: CoreReply): string[] | null {
  const items = Array.isArray(r.items) ? (r.items as { id?: unknown }[]) : null;
  if (!items || items.length !== Math.min(Number(r.count ?? -1), PURGE_IDS)) return null;
  return items.map((x) => String(x?.id ?? '')).sort();
}

/**
 * BBS-SETUP P: purge old processed and discarded messages. Protected: the dry run is the check.
 *  - W3 review N3: the age is the one the question showed. The check's dry run names the days
 *    it used (`days`, the screen's value or the core's purge_days); the act's second dry run and
 *    the purge itself send exactly that number, so a purge_days changed meanwhile is never read.
 *  - W3 review N4: the core has no purge by ids, so the act's second dry run must name the same
 *    count, and the same ids when both dry runs name every one (the first 200; the question says
 *    so above that), and the same store (its training flag). Training flipping after the y is
 *    refused for every act by the Confirmer (B1).
 */
export function askPurge(ask: Ask, api: Api, days: number | undefined, after: () => void): void {
  let count = 0;
  let training = false;
  let shownDays = 0;
  let ids: string[] | null = null;
  let dry: CoreReply = { ok: false };
  const kept = (r: CoreReply) => {
    const k = (r.kept && typeof r.kept === 'object' ? r.kept : {}) as Record<string, unknown>;
    return Object.entries(k).filter(([, v]) => Number(v) > 0).map(([n, v]) => `${n.replace(/_/g, ' ')} ${String(v)}`).join(', ') || t('bbs-acts.kept-none');
  };
  ask({
    title: t('bbs-acts.purge-title'),
    check: async () => {
      const r = await api.purge({ dry_run: true, days, limit: PURGE_IDS });
      if (!r.ok) return { ok: false, text: t('bbs-acts.purge-no', { why: err(r) }) };
      // The store this dry run counted (every reply in training says so).
      training = r.training === true;
      // The age this question names: the core's word on the days it used, else the screen's.
      const used = Number(r.days ?? days);
      if (!Number.isInteger(used) || used < 1) return { ok: false, text: t('bbs-acts.purge-no-age') };
      shownDays = used;
      count = Number(r.count ?? 0);
      if (count <= 0) return { ok: false, text: t('bbs-acts.purge-nothing', { kept: kept(r) }), error: false };
      dry = r;
      ids = dryIds(r);
      return { ok: true };
    },
    lines: () => [
      // Coordinator ruling on W3, point 1: in training the purge runs on the practice store only.
      ...(training ? [t('bbs-acts.purge-training')] : []),
      t('bbs-acts.purge-delete', { count, days: shownDays, in: String(dry.in ?? 0), out: String(dry.out ?? 0) }),
      t('bbs-acts.purge-kept', { kept: kept(dry) }),
      ...(Array.isArray(dry.items) ? (dry.items as Record<string, unknown>[]).slice(0, 5).map((x) => t('bbs-acts.purge-item', { id: String(x.id), state: String(x.state ?? ''), age: String(x.age_days ?? '?') })) : []),
      ...(count > 5 ? [t('bbs-acts.purge-more', { more: count - 5 })] : []),
      ...(count > PURGE_IDS ? [t('bbs-acts.purge-again', { limit: PURGE_IDS })] : []),
      t('bbs-acts.purge-final'),
    ],
    question: t('bbs-acts.purge-question'),
    refused: t('bbs-acts.purge-refused'),
    act: async () => {
      // The store is checked after the y for every act, in one place (confirm/controller.ts, B1).
      // Read the dry run again, at the age shown: a different count (or other ids) refuses.
      const again = await api.purge({ dry_run: true, days: shownDays, limit: PURGE_IDS });
      if (!again.ok) return { text: t('bbs-acts.not-purged', { why: err(again) }), error: true };
      // Review N2: the second dry run counted the same store as the first.
      if ((again.training === true) !== training) return { text: t('bbs-acts.purge-store', { counted: t(training ? 'bbs-acts.store-own' : 'bbs-acts.store-practice') }), error: true };
      if (Number(again.count ?? 0) !== count) return { text: t('bbs-acts.purge-count', { now: String(again.count), count }), error: true };
      const now = dryIds(again);
      if (ids && now && now.join(',') !== ids.join(',')) return { text: t('bbs-acts.purge-ids'), error: true };
      const r = await api.purge({ dry_run: false, days: shownDays });
      after();
      return r.ok ? { text: t('bbs-acts.purged', { purged: String(r.purged ?? 0), from: r.training === true ? t('bbs-acts.purged-practice') : '' }) } : { text: lost(r, 'bbs-acts.what-purge') ?? t('bbs-acts.not-purged', { why: err(r) }), error: true };
    },
  });
}

/**
 * BBS-GUARD: the guard list replaced whole (guard_set). `was` is the list the screen read; the
 * act reads it again and refuses when it changed since.
 */
export function askGuardSet(ask: Ask, api: Api, was: readonly string[], next: readonly string[], what: string, after: () => void): void {
  ask({
    title: t('bbs-acts.guard-title', { what }),
    lines: [t('bbs-acts.guard-what', { what }), t('bbs-acts.guard-becomes', { list: next.length ? next.join(', ') : t('bbs-acts.guard-empty') })],
    question: t('bbs-acts.guard-question'),
    refused: t('bbs-acts.save-refused'),
    act: async () => {
      const now = await api.guard_list();
      if (!now.ok) return { text: t('bbs-acts.guard-unread', { why: err(now) }), error: true };
      const items = Array.isArray(now.items) ? (now.items as unknown[]).map(String) : String(now.items ?? '').split(',').filter(Boolean);
      if (items.join(',') !== was.join(',')) {
        after();
        return { text: t('bbs-acts.guard-changed'), error: true };
      }
      const r = await api.guard_set(next.join(','));
      after();
      return r.ok ? { text: t('bbs-acts.guard-done', { practice: practice(r) }) } : { text: t('bbs-acts.not-saved', { why: err(r) }), error: true };
    },
  });
}

/** BBS-GUARD alias pane: set one RI alias. */
export function askAliasSet(ask: Ask, api: Api, ri: string, members: readonly string[], after: () => void): void {
  ask({
    title: t('bbs-acts.alias-title', { ri }),
    lines: [t('bbs-acts.alias-stands', { ri, members: members.join(', ') }), t('bbs-acts.alias-delivered')],
    question: t('bbs-acts.bc-question'),
    refused: t('bbs-acts.bc-refused'),
    act: async () => {
      const r = await api.alias_set({ ri, members: members.join(';') });
      after();
      return r.ok ? { text: t('bbs-acts.alias-done', { ri, practice: practice(r) }) } : { text: t('bbs-acts.not-set', { why: err(r) }), error: true };
    },
  });
}

/** BBS-GUARD alias pane, Del: remove one RI alias. */
export function askAliasDel(ask: Ask, api: Api, ri: string, after: () => void): void {
  ask({
    title: t('bbs-acts.aliasdel-title', { ri }),
    lines: [t('bbs-acts.aliasdel-line', { ri })],
    question: t('bbs-acts.remove-question'),
    refused: t('bbs-acts.remove-refused'),
    act: async () => {
      const r = await api.alias_del(ri);
      after();
      return r.ok ? { text: t('bbs-acts.aliasdel-done', { ri, practice: practice(r) }) } : { text: t('bbs-acts.not-removed', { why: err(r) }), error: true };
    },
  });
}

/** One routing rule, as route_list gives it. */
export interface Rule {
  id: number | string;
  pos?: number;
  /** The rule's service, as the core keys it: a rule routes only traffic of its own service. */
  service: string;
  match: string;
  route: string;
  ale: string[];
  key: string;
  sched: string;
  compress: boolean;
  mark_processed: boolean;
}

export function ruleText(r: Pick<Rule, 'match' | 'route' | 'ale' | 'key' | 'sched'>): string {
  return fmt('bbs-rule', { match: r.match, route: r.route, ale: r.ale.join(', ') || '?', key: r.key ? t('bbs-acts.rule-key', { key: r.key }) : '', sched: r.sched ? t('bbs-acts.rule-sched', { sched: r.sched }) : '' });
}

/**
 * BBS-ROUTES a, Enter: add a rule, or change one (id set). The ALE list is only stored.
 * The rule carries its service (the core's docs/api.md, "Services": a routing rule is refused
 * without its `service`, and a missing one is never given a default). `serviceText` is the service as the screen
 * shows it (its name, and where it came from); a rule with no service is never asked or sent.
 */
export function askRouteSet(ask: Ask, api: Api, rule: Omit<Rule, 'id' | 'pos'> & { id?: number | string }, after: () => void, serviceText: string = rule.service): void {
  const editing = rule.id !== undefined;
  ask({
    title: editing ? t('bbs-acts.rule-title-change', { id: String(rule.id) }) : t('bbs-acts.rule-title-add'),
    check: async () => (rule.service ? { ok: true } : { ok: false, text: t('bbs-acts.rule-no-service') }),
    lines: [
      t(editing ? 'bbs-acts.rule-becomes' : 'bbs-acts.rule-new', { rule: ruleText(rule) }),
      t('bbs-acts.rule-service', { service: serviceText }),
      t('bbs-acts.rule-flags', { compress: t(rule.compress ? 'bbs-acts.rule-compress-yes' : 'bbs-acts.no'), processed: t(rule.mark_processed ? 'bbs-acts.yes' : 'bbs-acts.no') }),
      t('bbs-acts.rule-ale'),
    ],
    question: t(editing ? 'bbs-acts.rule-q-change' : 'bbs-acts.rule-q-add'),
    refused: t('bbs-acts.save-refused'),
    act: async () => {
      const r = await api.route_set({
        ...(editing ? { id: String(rule.id) } : {}), service: rule.service, match: rule.match, route: rule.route, ale: rule.ale.join(','),
        key: rule.key, sched: rule.sched, compress: rule.compress, mark_processed: rule.mark_processed,
      });
      after();
      return r.ok ? { text: t('bbs-acts.rule-done', { id: String(r.id ?? rule.id ?? ''), practice: practice(r) }) } : { text: t('bbs-acts.not-saved', { why: err(r) }), error: true };
    },
  });
}

/** BBS-ROUTES Del: remove a rule. */
export function askRouteDel(ask: Ask, api: Api, rule: Rule, after: () => void): void {
  ask({
    title: t('bbs-acts.ruledel-title', { id: String(rule.pos ?? rule.id) }),
    lines: [t('bbs-acts.ruledel-line', { rule: ruleText(rule) })],
    question: t('bbs-acts.remove-question'),
    refused: t('bbs-acts.remove-refused'),
    act: async () => {
      const r = await api.route_del(String(rule.id));
      after();
      return r.ok ? { text: t('bbs-acts.ruledel-done', { practice: practice(r) }) } : { text: t('bbs-acts.not-removed', { why: err(r) }), error: true };
    },
  });
}

/**
 * BBS-ROUTES R: run the rules over held traffic not routed yet. The dry run is read in the
 * question's own check and names the count; the real run is traffic (gate), whatever the screen
 * last read (gale-term routes_rerun).
 */
export function askRerun(ask: Ask, api: Api, after: () => void): void {
  let count = 0;
  let whyNot = '';
  ask({
    title: t('bbs-acts.rerun-title'),
    gate: 'traffic',
    // One run, not a mode: no standing grant, the service rule the same.
    service: { items: { auto: 'routing' }, what: t('bbs-acts.rerun-service') },
    check: async () => {
      const r = await api.route_rerun({ dry_run: true });
      if (!r.ok) return { ok: false, text: t('bbs-acts.not-rerun', { why: err(r) }) };
      count = Number(r.count ?? 0);
      whyNot = String(r.auto_send_why_not ?? '');
      if (count <= 0) return { ok: false, text: t('bbs-acts.rerun-nothing', { auto: whyNot ? t('bbs-acts.rerun-auto-now', { why: whyNot }) : '' }), error: false };
      return { ok: true };
    },
    lines: (modem) => [
      t('bbs-acts.rerun-match', { count }),
      t('bbs-acts.rerun-air'),
      ...(whyNot ? [t('bbs-acts.rerun-auto', { why: whyNot })] : []),
      t('bbs-acts.rerun-route', { modem: String(modem) }),
    ],
    question: t('bbs-acts.rerun-question'),
    refused: t('bbs-acts.rerun-refused'),
    act: async () => {
      const r = await api.route_rerun({ dry_run: false });
      after();
      if (!r.ok) return { text: r.delivery === 'unknown' ? t('bbs-acts.rerun-lost', { unknown: unknownSend(), why: err(r) }) : t('bbs-acts.not-rerun', { why: err(r) }), error: true };
      return { text: t('bbs-acts.rerun-done', { count: String(r.count ?? '?'), auto: r.auto_send_why_not ? t('bbs-acts.rerun-done-auto', { why: String(r.auto_send_why_not) }) : '' }) };
    },
  });
}
