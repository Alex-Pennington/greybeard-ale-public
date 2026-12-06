import { useCallback, useState } from 'react';
import { bookKey } from '../../core/records';
import { servicesOf } from '../../core/services';
import type { CoreReply } from '../../core/types';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { useActions, useFrame } from '../../state/context';
import { useBackoffPolled } from '../rxlog/poll';
import { looksLikeFreq, safeText } from '../rxlog/rx';
import { SETTINGS_POLL_MS } from '../settings/parts';
import { askChat } from './acts';
import { sheetKey } from '../compose/keys';
import { t, tt } from '../../sheet';

const POLL_MS = 3000;
const stationPattern = /^[A-Z0-9-]{1,16}$/;

function rows(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((row) => row && typeof row === 'object') : [];
}

function chatRows(reply: CoreReply | null) {
  if (!reply?.ok) return [];
  return rows(reply.messages).flatMap((row) => {
    const id = typeof row.id === 'string' ? row.id : '';
    const body = typeof row.body === 'string' ? row.body.trim() : '';
    const incoming = row.direction === 'in' && id.startsWith('CHAT-') && row.state === 'received';
    const outgoing = row.direction === 'out' && body.startsWith('chat|');
    if (!id || (!incoming && !outgoing)) return [];
    const first = body.indexOf('//');
    const last = body.lastIndexOf('//');
    if (first < 0 || last <= first) return [];
    return [{ id, station: safeText(incoming ? row.from : row.to), incoming, service: safeText(row.service), text: safeText(body.slice(first + 2, last)) }];
  });
}

export function Chat() {
  const { state } = useFrame();
  return <ChatScreen key={String(state.training)} />;
}

function ChatScreen() {
  const { api, ask, dispatch, say, state } = useFrame();
  const link = useBackoffPolled(useCallback(() => api.link_format(), [api]), SETTINGS_POLL_MS, state.link);
  const history = useBackoffPolled(useCallback(() => api.list({ limit: 100 }), [api]), POLL_MS, state.link);
  const [destination, setDestination] = useState('');
  const [service, setService] = useState('');
  const [draft, setDraft] = useState('');
  const choices = servicesOf(state.radio.services).filter((row) => row.worked && row.transmit && !row.listenOnly);
  const chosen = choices.find((row) => row.service === (service || (choices.length === 1 ? choices[0].service : '')));
  const to = bookKey(destination);
  const from = bookKey(chosen?.identity ? chosen.addresses[0] : state.status?.station);
  const goodTo = stationPattern.test(to) && !/^ALL(?:-|$)/.test(to) && !looksLikeFreq(to);
  const plain = link.reply?.ok && rows(link.reply.links).some((row) => row.station === to && row.format === 'plain');

  const send = () => {
    const text = draft.trim();
    if (!goodTo) return say(t('chat-say-to'), true);
    if (!chosen || !stationPattern.test(from) || looksLikeFreq(from)) return say(t('chat-say-service'), true);
    if (!text || !/^[ -~]+$/.test(text)) return say(t('chat-say-text'), true);
    if (looksLikeFreq(text)) return say(t('chat-say-freq'), true);
    askChat(ask, api, to, from, chosen.service, text, () => void history.load());
  };

  useActions([
    { ...sheetKey('chat', 'send', { changes: true }), run: send },
    { ...sheetKey('chat', 'read-again'), run: () => void readAgain(say, t('chat-read-again'), [link.load(), history.load()]) },
    { ...sheetKey('chat', 'back'), run: () => dispatch({ type: 'back' }) },
  ]);

  const shown = chatRows(history.reply);
  return <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-CHAT">
    <h1 data-testid="chat-title" className={css.h1} {...tt('chat-title')} />
    <div data-testid="chat-form" className={css.panel}>
      <label data-text-id="chat-to-label" data-testid="chat-to-label" className={css.fieldLabel}>{t('chat-to-label')}{' '}
        <input data-testid="chat-to" className={css.input} value={destination} onChange={(event) => setDestination(event.target.value)} autoComplete="off" />
      </label>{' '}
      <label data-text-id="chat-service-label" data-testid="chat-service-label" className={css.fieldLabel}>{t('chat-service-label')}{' '}
        <select data-testid="chat-service" className={css.input} value={chosen?.service ?? ''} onChange={(event) => setService(event.target.value)}>
          <option value="" {...tt('chat-service-pick')} />
          {choices.map((row) => <option key={row.service} value={row.service}>{row.name}</option>)}
        </select>
      </label>
      {plain && <p data-testid="chat-plain-link" {...tt('chat-plain-link', { to: safeText(to) })} />}
      <p><label data-text-id="chat-text-label" data-testid="chat-text-label" className={css.fieldLabel}>{t('chat-text-label')}{' '}
        <input data-testid="chat-text" className={css.input} size={48} value={draft} onChange={(event) => setDraft(event.target.value)} autoComplete="off" />
      </label></p>
    </div>
    <h2 data-testid="chat-recent-title" className={css.h1} {...tt('chat-recent-title')} />
    {!history.reply ? <p data-testid="chat-reading" {...tt('chat-reading')} /> : !history.reply.ok
      ? <p data-testid="chat-error" className={css.errorText} {...tt('chat-error', { error: safeText(history.reply.error) })} />
      : !shown.length ? <p data-testid="chat-none" {...tt('chat-none')} />
        : <div className={css.listWrap} role="region" aria-label={t('chat-recent-region')} tabIndex={0}>
          <table className={css.list} aria-label={t('chat-recent-table')}>
            <thead><tr><th data-testid="chat-head-direction" {...tt('chat-head-direction')} /><th data-testid="chat-head-station" {...tt('chat-head-station')} /><th data-testid="chat-head-service" {...tt('chat-head-service')} /><th data-testid="chat-head-text" {...tt('chat-head-text')} /></tr></thead>
            <tbody>{shown.map((row) => <tr key={row.id}>
              <td data-testid="chat-cell-direction" {...tt(row.incoming ? 'chat-cell-direction.in' : 'chat-cell-direction.out')} /><td data-testid="chat-cell-station">{row.station}</td><td data-testid="chat-cell-service">{row.service || t('compose-dash-en')}</td><td data-testid="chat-cell-text" data-text-id="core">{row.text}</td>
            </tr>)}</tbody>
          </table>
        </div>}
  </section>;
}
