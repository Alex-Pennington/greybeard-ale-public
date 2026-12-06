import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import { sendNote } from '../../confirm/controller';
import type { Ask } from '../msg/acts';
import { t } from '../../sheet';

export function askOpenNet(ask: Ask, api: Api, fields: Parameters<Api['net_open']>[0], after: (reply: CoreReply) => void) {
  ask({
    title: t('net-open.title'),
    lines: [fields.roster && t('net-ask.roster', { roster: fields.roster }), fields.channel && t('net-ask.channel', { channel: fields.channel })].filter((line): line is string => Boolean(line)),
    question: t('net-open.question', { name: fields.name }),
    act: async () => {
      const reply = await api.net_open(fields);
      after(reply);
      return sendNote(reply, t('net-open.done', { name: fields.name }), t('net-open.failed'));
    },
  });
}

export function askScheduledNet(ask: Ask, api: Api, slot: { name: string; channel: string; roster: string }, after: (reply: CoreReply) => void) {
  ask({
    title: t('net-slot.title'),
    lines: [t('net-ask.roster', { roster: slot.roster || t('net-none') }), t('net-ask.channel', { channel: slot.channel || t('net-none') })],
    question: t('net-open.question', { name: slot.name }),
    act: async () => {
      const reply = await api.sched_open(slot.name);
      after(reply);
      return sendNote(reply, t('net-open.done', { name: slot.name }), t('net-open.failed'));
    },
  });
}

export function askCheckIn(ask: Ask, api: Api, fields: Parameters<Api['net_checkin']>[0], after: () => void) {
  ask({
    title: t('net-checkin.title'),
    lines: [],
    question: t('net-checkin.question', { station: fields.station }),
    act: async () => {
      const reply = await api.net_checkin(fields);
      after();
      return sendNote(reply, t('net-checkin.done', { station: fields.station }), t('net-checkin.failed'));
    },
  });
}

export function askCheckOut(ask: Ask, api: Api, net: string, station: string, after: () => void) {
  ask({
    title: t('net-checkout.title'),
    lines: [],
    question: t('net-checkout.question', { station }),
    act: async () => {
      const reply = await api.net_checkout({ net, station });
      after();
      return sendNote(reply, t('net-checkout.done', { station }), t('net-checkout.failed'));
    },
  });
}

export function askCloseNet(ask: Ask, api: Api, net: { id: string; name: string }, after: () => void) {
  ask({
    title: t('net-close.title'),
    lines: [],
    question: t('net-close.question', { name: net.name }),
    act: async () => {
      const reply = await api.net_close(net.id);
      after();
      return sendNote(reply, t('net-close.done', { name: net.name }), t('net-close.failed'));
    },
  });
}

export function askCallup(ask: Ask, api: Api, net: { id: string; name: string; service: string }, who: 'missing' | 'all') {
  ask({
    title: t('net-callup.title', { name: net.name }),
    gate: 'traffic',
    service: { items: [net], what: t('net-callup.what', { name: net.name }) },
    lines: [t(who === 'missing' ? 'net-callup.missing' : 'net-callup.roster')],
    question: t('net-callup.question'),
    refused: t('net-callup.refused'),
    write: async () => {
      const reply = await api.net_callup({ net: net.id, service: net.service, who });
      return { ...sendNote(reply, t('net-callup.done')), ids: reply.ok && typeof reply.id === 'string' && reply.id ? [reply.id] : [] };
    },
  });
}
