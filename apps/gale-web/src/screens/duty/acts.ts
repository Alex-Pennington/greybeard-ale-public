import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import { safeText } from '../rxlog/rx';
import type { Ask } from '../msg/acts';
import { t } from '../../sheet';

/** The kinds a log entry can be added as; their words are the sheet's (duty-kind.<kind>). */
export const LOG_KINDS = ['note', 'comspot', 'beadwindow'] as const;
export const kindWord = (kind: string): string => t(`duty-kind.${kind}`);

function result(reply: CoreReply, done: string) {
  if (reply.ok) return { text: done };
  const prefix = t(reply.delivery === 'unknown' ? 'duty-result.unknown' : 'duty-result.not-saved');
  return { text: `${prefix} ${safeText(reply.error)}`.trim(), error: true };
}

export function askDutyOn(ask: Ask, api: Api, operator: string, note: string, after: () => void) {
  ask({
    title: t('duty-on.title'),
    lines: note ? [safeText(note)] : [],
    question: t('duty-on.question', { operator: safeText(operator) }),
    act: async () => {
      const reply = await api.duty_on({ operator, note });
      after();
      return result(reply, t('duty-on.done', { operator: safeText(operator) }));
    },
  });
}

export function askDutyOff(ask: Ask, api: Api, shift: { operator: string; since: number }, turnover: string, after: () => void) {
  ask({
    title: t('duty-off.title'),
    lines: turnover ? [safeText(turnover)] : [],
    question: t('duty-off.question', { operator: safeText(shift.operator) }),
    act: async () => {
      const current = await api.duty_status();
      if (!current.ok || current.on_duty !== true || current.operator !== shift.operator || current.since !== shift.since) {
        after();
        return { text: t('duty-off.changed'), error: true };
      }
      const reply = await api.duty_off(turnover);
      after();
      return result(reply, t('duty-off.done'));
    },
  });
}

export function askLogEntry(ask: Ask, api: Api, kind: (typeof LOG_KINDS)[number], text: string, after: () => void) {
  ask({
    title: kindWord(kind),
    lines: [safeText(text)],
    question: t('duty-entry.question'),
    act: async () => {
      const reply = await api.log_add({ kind, text });
      after();
      return result(reply, t('duty-entry.done'));
    },
  });
}
