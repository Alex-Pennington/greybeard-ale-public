import type { Api } from '../../core/api';
import { sendNote } from '../../confirm/controller';
import type { Ask } from '../msg/acts';
import { safeText } from '../rxlog/rx';
import { t } from '../../sheet';

export function askChat(ask: Ask, api: Api, to: string, from: string, service: string, text: string, after: () => void) {
  const notPlain = t('chat-not-plain', { to: safeText(to) });
  const isPlain = async () => {
    const reply = await api.link_format({ station: to });
    return reply.ok && reply.format === 'plain';
  };

  ask({
    title: t('chat-ask.title', { to: safeText(to) }),
    gate: 'traffic',
    service: { items: [service], what: t('chat-ask.what', { to }), text: () => `${to} ${from} ${text}` },
    lines: [safeText(text)],
    question: t('chat-ask.question'),
    refused: t('chat-ask.refused'),
    check: async () => (await isPlain() ? { ok: true } : { ok: false, text: notPlain }),
    write: async () => {
      if (!await isPlain()) return { ids: [], text: notPlain, error: true };
      const reply = await api.send_chat({ to_station: to, call: to, station: from, service, text });
      after();
      const ids = reply.ok && typeof reply.id === 'string' && reply.id ? [reply.id] : [];
      return { ...sendNote(reply, t('chat-ask.done')), ids };
    },
  });
}
