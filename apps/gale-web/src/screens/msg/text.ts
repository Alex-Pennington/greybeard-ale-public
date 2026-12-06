// The words of the round-trip's two questions, where the wording is the requirement: a test and
// the harness wait for exactly these, so they come from here, not from a copy in a spec. The
// words are the screen style sheet's (sheets/<profile>/msg.json); this file reads them by tag.
import { t } from '../../sheet';

/** The question that sends a composed message (MSG-COMPOSE, Ctrl+Enter). */
export const sendQuestion = (): string => t('send-question');

/** The question that queues a receipt (MSG-INBOX or MSG-VIEW, K). */
export const receiptQuestion = (): string => t('receipt-question');

/** The send question's title: the subject and To, and the message a reply answers. */
export function sendTitle(subject: string, to: string, replyTo?: string): string {
  return replyTo ? t('send-title.reply', { subject, to, replyTo }) : t('send-title', { subject, to });
}

/** The receipt question's title, for the message being receipted. */
export function qslTitle(id: string): string {
  return t('qsl-title', { id });
}

/** The head of MSG-VIEW's reception block (PROPS tab): shown only when get carries reception. */
export const heardHead = (): string => t('view-heard-head');

/** The marks the lists draw for a value that is missing or not known. */
export const dash = (): string => t('msg.dash');
export const unknown = (): string => t('msg.unknown');
/** The core's own "no reply" stand-in, when a failed call names no error. */
export const noReply = (): string => t('msg.no-reply');
/** A core error's text, or the stand-in. */
export const errText = (r: { error?: unknown }): string => String(r.error ?? noReply());
