// The 15 s trim (station design v1.9 section 7: "A full scan cycle over 15 s: the kiosk offers to
// trim to the automatic-control channels"; the scanner's status fields cycle_long, trim_available,
// trim_channels; the kiosk talks only to the core).
//
// scanner_trim {on}: the core forwards `trim on|off` to the scanner's control socket, and status
// gains trim_active, which persists. Which services the trim covers, and by what rule, is each
// table's `trim` (services_list; the core's docs/api.md, "scanner_trim"): the trim keeps the
// channels of a service with a trim rule that the rule keeps, and never drops a channel of a
// service with no trim rule or a net slot. It is asked, both ways: it changes every window the
// scanner visits and stays until turned off (as a recording is asked). The question says what is
// sent, word for word.
//
// Offered on MAIN and RADIO while the scanner says so; asked only on T (independent review nit:
// a question never opens by itself).

import type { Ask } from './acts';
import type { Api } from '../../core/api';
import { trimOf, trimOffered, coreText } from '../../core/scanner';
import { noReply } from './common';
import { stationServices, worked, type StationServices } from '../../core/services';
import { sheet, t } from '../../sheet';

/** A trim rule in words: what it keeps. The sheet names the rules it knows (radio.trim.rule.<rule>). */
export const ruleWords = (rule: string) => (Object.hasOwn(sheet().text, `radio.trim.rule.${rule}`) ? t(`radio.trim.rule.${rule}`) : t('radio.trim.rule-other', { rule: coreText(rule) }));

/** The worked services the trim covers (a trim rule), and those it leaves alone. */
export function trimServices(s: StationServices): { trimmed: { service: string; name: string; rule: string }[]; untouched: string[] } {
  const on = worked(s);
  return {
    trimmed: on.filter((x) => x.trim).map((x) => ({ service: x.service, name: x.name, rule: x.trim! })),
    untouched: on.filter((x) => !x.trim).map((x) => x.name),
  };
}

const namesOf = (list: { name: string }[]) => list.map((x) => x.name).join(', ') || t('radio.trim.no-service');

export function askTrim(ask: Ask, api: Api, on: boolean, after: () => void): void {
  let keeps: string[] = [];
  let cycle: number | null = null;
  let cover: ReturnType<typeof trimServices> = { trimmed: [], untouched: [] };
  ask({
    title: t(on ? 'radio.trim.title.on' : 'radio.trim.title.off'),
    // The check reads the scanner's status and the services list inside the question's own
    // flight, so the question names what the trim keeps as it is now.
    check: async () => {
      const r = await api.scanner_status();
      const sv = await api.services_list();
      if (!r.ok) return { ok: false, text: t('radio.trim.err.unreadable', { why: coreText(r.error ?? noReply()) }) };
      const s = stationServices(sv);
      if (!s.known) return { ok: false, text: t('radio.trim.err.why', { why: s.why }) };
      const tr = trimOf(r);
      if (on && tr.active) return { ok: false, text: t('radio.trim.err.already-on'), error: false };
      if (!on && !tr.active) return { ok: false, text: t('radio.trim.err.already-off'), error: false };
      cover = trimServices(s);
      if (on && !cover.trimmed.length) return { ok: false, text: t('radio.trim.err.no-rule'), error: false };
      if (on && !tr.available) return { ok: false, text: t('radio.trim.err.not-offered'), error: false };
      keeps = tr.keeps;
      cycle = tr.cycleS;
      return { ok: true };
    },
    lines: () => {
      const left = t('radio.trim.left', { others: cover.untouched.join(', ') || t('radio.trim.no-other') });
      const names = namesOf(cover.trimmed);
      return on
        ? [
          t('radio.trim.on.l1', { cycle: cycle ?? '?', names, rules: cover.trimmed.map((x) => t('radio.trim.rule-item', { name: x.name, rule: ruleWords(x.rule) })).join('; ') }),
          t('radio.trim.on.l2', { keeps: keeps.length ? keeps.join(', ') : t('radio.trim.none-named') }),
          t('radio.trim.on.l3', { left }),
          t('radio.trim.on.l4', { names }),
        ]
        : [
          t('radio.trim.off.l1', { names, left }),
          t('radio.trim.off.l2', { names }),
        ];
    },
    question: t(on ? 'radio.trim.question.on' : 'radio.trim.question.off'),
    refused: t('radio.trim.refused'),
    act: async () => {
      // One call per service with a trim rule (the core's scanner_trim {on, service}).
      let r: Awaited<ReturnType<Api['scanner_trim']>> = { ok: false, error: t('radio.trim.no-service-to-trim') };
      for (const x of cover.trimmed) {
        r = await api.scanner_trim({ on, service: x.service });
        if (!r.ok) break;
      }
      after();
      if (!r.ok) return { text: t('radio.trim.err.why', { why: coreText(r.error ?? noReply()) }), error: true };
      return { text: t(r.trim_active === true ? 'radio.trim.done.on' : 'radio.trim.done.off', { names: namesOf(cover.trimmed) }) };
    },
  });
}

/** MAIN's and RADIO's words for the trim, or null when there is nothing to say. */
export function trimLine(r: Parameters<typeof trimOf>[0], s: StationServices): { text: string; offer: boolean; active: boolean; help: string } | null {
  const tr = trimOf(r);
  const names = namesOf(trimServices(s).trimmed);
  if (tr.active) return { text: t('radio.trim.line.on', { names, n: tr.keeps.length }), offer: false, active: true, help: t('radio.trim.help.off', { names }) };
  if (trimOffered(tr) && trimServices(s).trimmed.length) return { text: t('radio.trim.line.offer', { cycle: tr.cycleS ?? '?', names }), offer: true, active: false, help: t('radio.trim.help.on', { names }) };
  return null;
}
