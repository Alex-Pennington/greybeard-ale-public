import type { Power } from '../core/types';
import { tt } from '../sheet';

export function powerText(power: Power, health: boolean) {
  switch (power.state) {
    case 'no-ups': return health ? tt('power.none') : null;
    case 'mains': return tt('power.mains');
    case 'on-battery': {
      const charge = power.charge_pct == null ? '?' : Math.round(power.charge_pct);
      return tt('power.battery', { charge, minutes: power.minutes_left ?? '?' });
    }
    case 'shutting-down': {
      const left = power.shutdown_in_s ?? 0;
      return tt('power.shutdown', { time: Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') });
    }
    default: return tt('power.unknown');
  }
}

export function PowerLine({ power, health }: { power?: Power; health: boolean }) {
  const words = power && powerText(power, health);
  return words ? <div role="status" {...words} /> : null;
}
