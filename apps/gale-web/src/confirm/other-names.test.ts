// Another service's private names in a send (confirm/other-names.ts), on the stub core: the
// table's names_private decides whose names are checked, never a service name in the kiosk.
import { describe, expect, it } from 'vitest';
import { makeApi } from '../core/api';
import { StubCore, StubTransport } from '../core/stub';
import { stationServices } from '../core/services';
import { namesIn, otherLines, otherNames, privateOthers } from './other-names';

const rig = () => {
  const core = new StubCore();
  core.radio.worked = new Set(['mars', 'amateur']);
  core.settings.book.push({ name: 'PRACTICE HAM', kind: 'station', call: 'PRAC-HAM', ri: '', ale: '', members: [], note: '', source: 'local', service: 'amateur' });
  const api = makeApi(new StubTransport(core, 0));
  return { core, api };
};

describe('whose names a send is checked against', () => {
  it('every other service whose table sets names_private; a send in that service itself checks none', async () => {
    const { api } = rig();
    const s = stationServices(await api.services_list());
    expect(privateOthers(s, 'amateur').map((x) => x.service)).toEqual(['mars']);
    expect(privateOthers(s, 'mars')).toEqual([]);
  });
  it("a send in a non-private service: the private service's book stations and calls, channels and nets; never its own calls", async () => {
    const { api, core } = rig();
    const s = stationServices(await api.services_list());
    const n = await otherNames(api, s, 'amateur', core.handle({ cmd: 'scanner_status' }));
    expect(n.names.get('PRAC-NCS')).toEqual({ kind: 'call', service: 'mars' });
    expect(n.names.get('PRACTICE NCS')).toEqual({ kind: 'station', service: 'mars' });
    expect(n.names.get('PRAC-A')).toMatchObject({ kind: 'channel', service: 'mars' });
    expect(n.names.has('PRAC-HAM')).toBe(false);
    expect(n.names.has('N0CALL')).toBe(false);
    expect(n.unread).toEqual([]);
  });
  it('the question leads with the names found, by service, and says what could not be read', () => {
    const names = new Map([['PRAC-NCS', { kind: 'call' as const, service: 'mars' }], ['PRACTICE NET', { kind: 'net' as const, service: 'mars' }]]);
    const found = namesIn('hello prac-ncs see you at the  practice   net', names);
    expect(found.map((x) => x.name)).toEqual(['PRAC-NCS', 'PRACTICE NET']);
    expect(namesIn('PRAC-NCSX XPRAC-NCS', names)).toEqual([]);
    const l = otherLines(found, ['the net schedule'], 'Amateur', () => 'MARS');
    expect(l[0]).toBe("ANOTHER SERVICE'S NAME IN THIS AMATEUR SEND: PRAC-NCS (MARS call), PRACTICE NET (MARS net)");
    expect(l.at(-1)).toBe('Not checked against: the net schedule (could not be read)');
    expect(otherLines([], [], 'x', (k) => k)).toEqual([]);
  });
});
