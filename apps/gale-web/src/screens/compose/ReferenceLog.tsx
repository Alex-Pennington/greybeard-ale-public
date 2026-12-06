// Another service's word log, read only, beside MSG-COMPOSE (compose/reference.ts says why and
// from where). One pane per service referenceServices names. No key acts on it: the operator reads
// it and types (or copies and pastes by hand).

import { useCallback } from 'react';
import { useFrame } from '../../state/context';
import { useBackoffPolled } from '../rxlog/poll';
import { referenceLog, shortUtc } from './reference';
import type { ServiceRow } from '../../core/services';
import css from '../../frame/frame.module.css';
import { t, tt } from '../../sheet';

export const REFERENCE_LOG_MS = 10_000;

export function ReferenceLogPane({ svc }: { svc: ServiceRow }) {
  const { api, state } = useFrame();
  const read = useCallback(() => api.word_feed({ service: svc.service, limit: 30 }), [api, svc.service]);
  const p = useBackoffPolled(read, REFERENCE_LOG_MS, state.link);
  const log = referenceLog(p.reply?.ok ? p.reply : p.last ?? p.reply, svc, Math.floor(Date.now() / 1000));
  return (
    <aside className={css.panel} data-testid="reference-log" data-service={svc.service} aria-readonly="true" aria-label={t('reference-log-aria', { name: svc.name })}>
      <div data-testid="reference-log-title" className={css.panelTitle} {...tt('reference-log-title', { name: svc.name })} />
      <div data-testid="reference-log-note" className={css.dim} {...tt('reference-log-note')} />
      {!log.ok && <div className={css.dim} data-testid="reference-log-why" data-text-id="core">{log.why}</div>}
      {log.ok && log.rows.length === 0 && <div data-testid="reference-log-none" className={css.dim} {...tt('reference-log-none', { name: svc.name })} />}
      {log.rows.map((r) => (
        <div key={r.key} data-testid="reference-log-row" className={r.old ? css.dim : undefined} style={{ userSelect: 'text' }}>
          {shortUtc(r.end)} {r.old && <b data-testid="reference-old" {...tt('reference-old')} />} {r.caller}{r.called.length ? t('reference-log-called', { called: r.called.join(', ') }) : ''} {r.channel}
          {r.kind === 'sounding' ? t('reference-log-sounding') : ''}
          {r.amd.map((a, i) => <div key={i} data-testid="reference-log-amd" {...tt('reference-log-amd', { amd: a })} />)}
        </div>
      ))}
    </aside>
  );
}
