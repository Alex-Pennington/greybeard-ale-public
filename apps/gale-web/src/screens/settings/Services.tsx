// The services worked, on SETTINGS (roadmap greybeard-ale #18, stage 2: "Alex, at the kiosk, sees
// the list of services, turns one off and on, and sees its channels leave and rejoin the scan").
// Every service the core lists (services_list), worked or not, with what its table allows; the
// operator picks which to work and one plain y sets it (settings_set {key: "services"}). A
// service whose table is not worked here (`can_turn_on` false) is shown and can't be picked.
// Nothing here names a service: the list is the core's.

import type { ServiceRow } from '../../core/services';
import { MsgList, type Column } from '../msg/MsgList';
import css from '../../frame/frame.module.css';
import { t, textIdOf, tt } from '../../sheet';

/** One service's state in words, for its row. */
export function serviceState(x: ServiceRow): string {
  if (!x.canTurnOn) return t('service-state.table');
  if (!x.worked) return t('service-state.off');
  if (!x.transmit) return t('service-state.receives');
  if (x.listenOnly) return t('service-state.listen-only');
  return x.keys ? t('service-state.on') : t('service-state.cant-key');
}

type Row = ServiceRow & { id: string };

export function ServicesTable({ list, sel, want, onSelect, onToggle, active = true }: {
  list: readonly ServiceRow[]; sel: number; want: ReadonlySet<string> | null;
  onSelect: (i: number) => void; onToggle: (i: number) => void; active?: boolean;
}) {
  const rows: Row[] = list.map((x) => ({ ...x, id: x.service }));
  const columns: Column<Row>[] = [
    { head: t('services-col.service'), cell: (x) => x.name },
    { head: t('services-col.now'), cell: (x) => <span data-testid="service-state" data-text-id={textIdOf(serviceState(x))}>{serviceState(x)}</span> },
    ...(want ? [{ head: t('services-col.picked'), cell: (x: Row) => <span data-testid="service-pick" {...(!x.canTurnOn ? tt('settings.none') : want.has(x.service) ? tt('service-pick.work') : tt('service-pick.off'))} /> }] : []),
    { head: t('services-col.sends'), cell: (x) => (x.transmit ? (x.formats.join(', ') || t('services-col.no-format')) : t('services-col.receives-only')) },
    { head: t('services-col.station-id'), cell: (x) => (x.stationId ? t('services-col.yes') : t('services-col.no')) },
  ];
  return (
    <MsgList rows={rows} columns={columns} sel={sel} onSelect={onSelect} onOpen={onToggle} testid="services-rows" empty={t('services-rows.empty')} active={active}
      rowClass={(x) => (!x.canTurnOn ? css.dim : undefined)} />
  );
}
