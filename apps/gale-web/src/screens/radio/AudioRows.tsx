// RADIO's sound cards (issues #122 and #123): one row per radio of the core's audio_status, the card
// that carries its audio (read from the live system by the station controller, never typed), and its
// receive level (capture, into the modems) and transmit drive (playback, into the radio). The picked
// level is marked; ] and [ move it (audio.ts). A radio with no sound card says why.

import css from '../../frame/frame.module.css';
import { t, tt } from '../../sheet';
import type { AudioLevel, AudioRadio } from '../../core/core-api.gen';
import type { Direction } from './audio';

const levelText = (l: AudioLevel | null): string =>
  l ? t(l.muted ? 'radio-audio-level.muted' : 'radio-audio-level', { control: l.control, percent: String(l.percent) }) : '-';

export function AudioRows({ rows, picked, stale }: { rows: AudioRadio[]; picked: { radio: string; direction: Direction } | null; stale: boolean }) {
  const cell = (r: AudioRadio, d: Direction) => {
    const on = picked?.radio === r.radio && picked.direction === d;
    return (
      <td data-testid={`radio-audio-${r.radio}-${d}`} className={on ? css.tNew : undefined} aria-current={on ? 'true' : undefined}>
        {on ? t('radio-audio-picked', { level: levelText(r[d]) }) : levelText(r[d])}
      </td>
    );
  };
  return (
    <table className={`${css.list} ${stale ? css.dim : ''}`} data-testid="radio-audio">
      <thead><tr><th data-testid="radio-audio-head-radio" {...tt('radio-audio-head-radio')} /><th data-testid="radio-audio-head-card" {...tt('radio-audio-head-card')} /><th data-testid="radio-audio-head-capture" {...tt('radio-audio-head-capture')} /><th data-testid="radio-audio-head-playback" {...tt('radio-audio-head-playback')} /><th data-testid="radio-audio-head-why" {...tt('radio-audio-head-why')} /></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.radio} data-testid={`radio-audio-${r.radio}`}>
            <td data-testid={`radio-audio-${r.radio}-name`}><b>{r.radio.toUpperCase()}</b></td>
            <td data-testid={`radio-audio-${r.radio}-card`}>{r.card ? (r.where === 'head' ? t('radio-audio-card.head', { card: r.card }) : r.card) : '-'}</td>
            {cell(r, 'capture')}
            {cell(r, 'playback')}
            <td data-testid={`radio-audio-${r.radio}-why`} title={r.stream ?? undefined}>{r.why || r.stream || '-'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
