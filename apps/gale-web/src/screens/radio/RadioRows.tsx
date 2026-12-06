// RADIO's radio table (Application layer): one row per receivers_status `radios[]` entry, in the
// core's order. Channel label, service, mode (or why there is none), state and since, the claim with
// its owner, kind and priority, and keyed. When the controller stops answering the rows stay,
// greyed, with the reason. Never a frequency (radios.ts). The role is the core's word as sent, and
// the cells wrap at spaces only (rxlog.module.css radiosTable).

import css from '../../frame/frame.module.css';
import own from '../rxlog/rxlog.module.css';
import { agoText } from './common';
import { radioStateWord, radiosView, type RadioClaim, type RadioRow } from './radios';
import type { CoreReply } from '../../core/types';
import { t, tt } from '../../sheet';

const claimText = (c: RadioClaim, now: number): string =>
  [c.owner || '?', c.kind || '-', c.priority === null ? '' : t('radio.claim.priority', { n: c.priority }), c.service, c.since === null ? '' : t('radio.claim.since', { ago: agoText(now - c.since) })]
    .filter(Boolean).join(', ');

const sinceText = (r: RadioRow, now: number): string => (r.since !== null ? agoText(now - r.since) : r.sinceText || '-');

export function RadioRows({ reply, now }: { reply: CoreReply | null; now: number }) {
  const v = radiosView(reply);
  const stale = !v.ok && v.rows.length > 0;
  return (
    <>
      {v.why && (
        <p className={stale ? css.errorText : css.dim} data-testid="radio-radios-why">
          {stale ? (v.ageS !== null ? t('radio.rows.stale.age', { ago: agoText(v.ageS), why: v.why }) : t('radio.rows.stale', { why: v.why })) : v.why}
        </p>
      )}
      <table className={`${css.list} ${own.radiosTable}`} data-testid="radio-radios">
        <thead><tr><th data-testid="radio-radios-head-radio" {...tt('radio-radios-head-radio')} /><th data-testid="radio-radios-head-channel" {...tt('radio-radios-head-channel')} /><th data-testid="radio-radios-head-service" {...tt('radio-radios-head-service')} /><th data-testid="radio-radios-head-mode" {...tt('radio-radios-head-mode')} /><th data-testid="radio-radios-head-state" {...tt('radio-radios-head-state')} /><th data-testid="radio-radios-head-since" {...tt('radio-radios-head-since')} /><th data-testid="radio-radios-head-claim" {...tt('radio-radios-head-claim')} /><th data-testid="radio-radios-head-keyed" {...tt('radio-radios-head-keyed')} /><th data-testid="radio-radios-head-why" {...tt('radio-radios-head-why')} /></tr></thead>
        <tbody>
          {v.rows.map((r) => (
            <tr key={r.radio} data-testid={`radio-radio-${r.radio}`} className={stale ? css.dim : undefined} data-stale={stale ? 'true' : undefined}>
              <td data-testid={`radio-radio-${r.radio}-name`} title={[r.driver ? t('radio.row.driven-by', { driver: r.driver }) : '', r.rolesWhy].filter(Boolean).join('; ') || undefined}><b>{r.radio.toUpperCase()}</b> ({r.role}{r.scans ? t('radio.row.scans') : ''}{r.ptt ? t('radio.row.keyed-by', { ptt: r.ptt }) : ''})</td>
              <td data-testid={`radio-radio-${r.radio}-channel`}>{r.channel || '-'}</td>
              <td data-testid={`radio-radio-${r.radio}-service`}>{r.service || '-'}</td>
              <td data-testid={`radio-radio-${r.radio}-mode`}>{r.mode || r.modeWhy}</td>
              <td data-testid={`radio-radio-${r.radio}-state`}>{r.state ? radioStateWord(r.state) ?? r.state.toUpperCase() : '-'}</td>
              <td data-testid={`radio-radio-${r.radio}-since`}>{sinceText(r, now)}</td>
              <td data-testid={`radio-radio-${r.radio}-claim`}>{r.claim ? claimText(r.claim, now) : t('radio.claim.none')}</td>
              <td data-testid={`radio-radio-${r.radio}-keyed`} className={r.keyed ? css.tNew : undefined}>{r.keyed === null ? '-' : t(r.keyed ? 'radio.keyed.yes' : 'radio.keyed.no')}</td>
              <td data-testid={`radio-radio-${r.radio}-why`} title={r.why || undefined}>{r.why || '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
