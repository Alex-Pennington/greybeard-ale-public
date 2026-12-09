// Guide acts (W4; docs/api.md Guide; docs/guide.md Pages; gale-term guide_edit_start,
// guide_reset_start and guide_answer as built). Editing a page is Station-layer only, and each
// change asks one question, answered only by a keyboard y:
//  - E then Ctrl+Enter (askPagePut): the page's text, as edited on the screen, goes to
//    guide_page_put. The core takes the page id from the text's PAGE line, so the check refuses a
//    text that names another page (it would write that page), or a FORM- or TYPE- page (made from
//    its template; the core refuses them too).
//  - R (askPageReset): guide_page_reset, the page back as built. The check reads guide_page_get:
//    a page that is the built-in one already has nothing to put back.
// Guide calls answer from the real station's pages even in training (api_server.cpp: guide_*
// goes to handle_guide on the real core), so in training the question says the change reaches
// outside training too.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import type { CoreReply } from '../../core/types';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

const err = (r: CoreReply) => String(r.error ?? t('bbs.no-reply'));

/** Pages made from a form or a message type: never written (docs/guide.md). */
export function madePage(id: string): boolean {
  return /^(FORM|TYPE)-/i.test(id);
}

/** The page id a page's text names on its PAGE line, upper case, or '' when it names none. */
export function textPageId(text: string): string {
  const m = /^[ \t]*PAGE[ \t]+(\S+)/m.exec(text);
  return m ? m[1].toUpperCase() : '';
}

const trainingLine = (): string => t('guide-acts.training');

/** Guide E: write page `id` with `text`. */
export function askPagePut(ask: Ask, api: Api, id: string, text: string, after: (ok: boolean) => void): void {
  const want = id.toUpperCase();
  let training = false;
  let origin = '';
  ask({
    title: t('guide-acts.put-title', { want }),
    check: async () => {
      if (madePage(want)) return { ok: false, text: t('guide-acts.made', { want }) };
      const named = textPageId(text);
      if (!named) return { ok: false, text: t('guide-acts.no-page-line', { want }) };
      if (named !== want) return { ok: false, text: t('guide-acts.other-page', { named, want }) };
      const r = await api.guide_page_get(want);
      if (!r.ok) return { ok: false, text: t('guide-acts.unread', { want, why: err(r) }) };
      training = r.training === true;
      origin = String(r.origin ?? '');
      return { ok: true };
    },
    lines: () => {
      const all = text.replace(/\r/g, '').split('\n');
      const n = all.length - (all.at(-1) === '' ? 1 : 0);
      return [
        ...(training ? [trainingLine()] : []),
        t('guide-acts.put-line', { want, n, old: t(origin === 'edited here' ? 'guide-acts.old-here' : 'guide-acts.old-built-in') }),
        ...all.slice(0, 6).map((l) => t('guide-acts.line', { line: l })),
        ...(n > 6 ? [t('guide-acts.more', { n: n - 6 })] : []),
      ];
    },
    question: t('guide-acts.put-question'),
    refused: t('guide-acts.put-refused'),
    act: async () => {
      const r = await api.guide_page_put(text);
      after(r.ok);
      if (!r.ok) return { text: r.delivery === 'unknown' ? t('guide-acts.put-lost', { want, why: err(r) }) : t('guide-acts.put-failed', { why: err(r) }), error: true };
      return { text: t('guide-acts.put-done', { id: String(r.id ?? want), result: String(r.result ?? t('guide-acts.saved')) }) };
    },
  });
}

/** Guide R: put page `id` back as built. */
export function askPageReset(ask: Ask, api: Api, id: string, after: () => void): void {
  const want = id.toUpperCase();
  let training = false;
  ask({
    title: t('guide-acts.reset-title', { want }),
    check: async () => {
      if (madePage(want)) return { ok: false, text: t('guide-acts.reset-made', { want }) };
      const r = await api.guide_page_get(want);
      if (!r.ok) return { ok: false, text: t('guide-acts.reset-unread', { want, why: err(r) }) };
      if (String(r.origin ?? '') !== 'edited here') return { ok: false, text: t('guide-acts.reset-built-in', { want }), error: false };
      training = r.training === true;
      return { ok: true };
    },
    lines: () => [
      ...(training ? [trainingLine()] : []),
      t('guide-acts.reset-line', { want }),
    ],
    question: t('guide-acts.reset-question'),
    refused: t('guide-acts.reset-refused'),
    act: async () => {
      const r = await api.guide_page_reset(want);
      after();
      if (!r.ok) return { text: r.delivery === 'unknown' ? t('guide-acts.reset-lost', { want, why: err(r) }) : t('guide-acts.reset-failed', { why: err(r) }), error: true };
      return { text: t(r.reset === true ? 'guide-acts.reset-done' : 'guide-acts.reset-nothing', { want }) };
    },
  });
}
