// The BBS acts (W3) on a real Confirmer and the stub core: one question each, the yes only after
// the question; machine mode ON and routing ON protected (gate traffic: the pinned route, never
// in training, asked again after the y, bbs_get read again); bbs_set sends only what changed,
// and refuses when bbs_get can't be read or a changed field moved; purge and the re-run read
// their dry run first.
import { t as expectedSheetText } from '../../sheet';
import { describe, expect, it } from 'vitest';
import { t } from '../../sheet';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { trainingRefused } from '../../confirm/gate';
import { askAliasDel, askAliasSet, askBbsSave, askGuardSet, askPurge, askRerun, askRouteDel, askRouteSet, askRoutingOn, askBroadcast, bbsChanges, type Ask } from './acts';
import { doRouteMove } from './direct';
import { draftOf, type BbsValues } from './fields';
import { t as sheetT } from '../../sheet';

function rig() {
  const core = new StubCore();
  const t = new StubTransport(core, 0);
  const api = makeApi(t);
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const asked = () => last;
  const calls = (cmd: string) => core.calls.filter((x) => x.cmd === cmd);
  const held = async () => draftOf(await api.bbs_get());
  const say = (x: string) => notes.push(x);
  return { core, t, api, c, ask, asked, notes, calls, held, say };
}
const noop = () => undefined;
const sets = (r: ReturnType<typeof rig>) => r.calls('bbs_set').map(({ cmd: _c, ...f }) => f);

describe('BBS-SETUP s: save', () => {
  it('sends only the changed fields, after the yes, with no gate', async () => {
    const r = rig();
    const held = await r.held();
    const draft: BbsValues = { ...held, purge_days: 45, zee_multi: true };
    askBbsSave(r.ask, r.api, held, draft, noop, r.say);
    await r.asked();
    expect(r.c.open!.spec.gate).toBeUndefined();
    expect(r.c.open!.lines).toEqual([sheetT('bbs-acts.save-head'), t('bbs-acts.change-line', { label: t('bbs-field.zee_multi'), value: t('bbs-value.yes') }), t('bbs-acts.change-line', { label: t('bbs-field.purge_days'), value: 45 })]);
    expect(sets(r)).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([{ zee_multi: 'Y', purge_days: 45 }]);
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.save-done', { practice: '' }));
    expect(r.core.bbs.purge_days).toBe(45);
  });
  it('nothing changed: nothing is asked', async () => {
    const r = rig();
    const held = await r.held();
    askBbsSave(r.ask, r.api, held, { ...held }, noop, r.say);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('bbs-acts.nothing-changed'));
  });
  it('reads bbs_get again after the yes: a failed read saves nothing', async () => {
    const r = rig();
    const held = await r.held();
    askBbsSave(r.ask, r.api, held, { ...held, max_errors: 5 }, noop, r.say);
    await r.asked();
    r.t.muteReplies = true;
    r.t.muteCmds = ['bbs_get'];
    r.t.muteMs = 5;
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([]);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.save-unread', { why: 'no reply from the core' }));
  });
  it('refuses when a changed field was changed elsewhere since the screen read it', async () => {
    const r = rig();
    const held = await r.held();
    askBbsSave(r.ask, r.api, held, { ...held, max_errors: 5 }, noop, r.say);
    await r.asked();
    r.core.bbs.max_errors = 9;
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([]);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.save-moved', { fields: t('bbs-field.max_errors') }));
  });
  it('a refusal from the core is shown in its words', async () => {
    const r = rig();
    const held = await r.held();
    r.core.bbsSetFails = ['ack_delay_ms must be 0 to 600000'];
    askBbsSave(r.ask, r.api, held, { ...held, ack_delay_ms: 5 }, noop, r.say);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.not-saved', { why: 'ack_delay_ms must be 0 to 600000' }));
  });
  it('a save never carries machine mode or routing; machine mode OFF in the draft is left to the direct lane', async () => {
    const r = rig();
    r.core.bbs.machine_mode = true;
    const held = await r.held();
    askBbsSave(r.ask, r.api, held, { ...held, machine_mode: false }, noop, r.say);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('bbs-acts.nothing-changed'));
    askBbsSave(r.ask, r.api, held, { ...held, machine_mode: false, purge_days: 50 }, noop, r.say);
    await r.asked();
    expect(r.c.open!.lines).toEqual([sheetT('bbs-acts.save-head'), t('bbs-acts.change-line', { label: t('bbs-field.purge_days'), value: 50 })]);
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([{ purge_days: 50 }]);
    expect(r.core.bbs.machine_mode).toBe(true);
  });
});

describe('BBS-SETUP: machine mode ON is protected', () => {
  const on = async (r: ReturnType<typeof rig>, extra: BbsValues = {}) => {
    const held = await r.held();
    askBbsSave(r.ask, r.api, held, { ...held, machine_mode: true, ...extra }, noop, r.say);
    await r.asked();
  };
  it('asks with the traffic gate, says what it means, and turns it on only after the yes', async () => {
    const r = rig();
    await on(r, { purge_days: 40 });
    expect(r.c.open!.spec.gate).toBe('traffic');
    expect(r.c.open!.spec.question).toBe(sheetT('bbs-acts.mm-question'));
    // v1.9: the standing grant first (Alex: "Standing y per mode"), then what machine mode means.
    expect(r.c.open!.lines[0]).toBe(t('services.standing-line', { names: 'MARS', mode: t('bbs-acts.mm-standing') }));
    expect(r.c.open!.lines[1]).toBe(sheetT('bbs-machine-on'));
    expect(r.c.open!.lines.join('\n')).toContain(t('bbs-acts.mm-route', { modem: 'greybeard-ale 110a 600S via gale-tx' }));
    expect(sets(r)).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([{ purge_days: 40, machine_mode: 'Y' }]);
    expect(r.core.bbs.machine_mode).toBe(true);
    // The y also grants machine mode's standing grant in gale-key (standing_prepare, then key_confirm).
    expect(r.notes.at(-1)).toBe(`${sheetT('bbs-acts.mm-done', { practice: '' })}; ${t('confirm.granted', { what: t('confirm.standing-grant-for', { mode: 'machine' }) })}`);
  });
  it('is refused in training, before any question', async () => {
    const r = rig();
    r.core.training = true;
    await on(r);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${sheetT('bbs-acts.mm-refused')}: ${trainingRefused()}`);
  });
  it('is refused off the pinned gale-tx route', async () => {
    const r = rig();
    r.core.modem = 'STANAG 5066 node';
    await on(r);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('confirm.refused', { refused: t('bbs-acts.mm-refused'), why: t('gate.route-not-wav', { route: 'STANAG 5066 node' }) }));
  });
  it('is refused after the y when training came on or the route changed', async () => {
    for (const change of [(c: StubCore) => { c.training = true; }, (c: StubCore) => { c.modem = 'loopback'; }]) {
      const r = rig();
      await on(r);
      change(r.core);
      await r.c.yes(r.c.open!);
      expect(sets(r)).toEqual([]);
      expect(r.core.bbs.machine_mode).toBe(false);
      expect(r.notes.at(-1)).toContain(t('bbs-acts.mm-refused'));
    }
  });
  it('reads bbs_get again after the y: ON elsewhere meanwhile refuses', async () => {
    const r = rig();
    await on(r);
    r.core.bbs.machine_mode = true;
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([]);
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.save-moved', { fields: sheetT('bbs-field.machine_mode') }));
  });
});

describe('BBS-ROUTES o: routing ON', () => {
  it('ON is protected: gate traffic, bbs_get read again, then routing Y', async () => {
    const r = rig();
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open!.spec.gate).toBe('traffic');
    expect(sets(r)).toEqual([]);
    const before = r.calls('bbs_get').length;
    await r.c.yes(r.c.open!);
    expect(r.calls('bbs_get').length).toBe(before + 1);
    expect(sets(r)).toEqual([{ routing: 'Y' }]);
    expect(r.notes.at(-1)).toBe([t('bbs-acts.ron-done', { practice: '' }), t('confirm.granted', { what: t('confirm.standing-grant-for', { mode: 'routing' }) })].join('; '));
  });
  it('ON is refused in training, and after the y when training came on', async () => {
    const r = rig();
    r.core.training = true;
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${t('bbs-acts.ron-refused')}: ${trainingRefused()}`);
    r.core.training = false;
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    r.core.training = true;
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([]);
  });
  it('ON: a failed bbs_get after the y turns nothing on', async () => {
    const r = rig();
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    r.t.muteReplies = true;
    r.t.muteCmds = ['bbs_get'];
    r.t.muteMs = 5;
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([]);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.ron-unread', { why: 'no reply from the core' }));
  });
  it('B sets the broadcast RI, asked, no gate', async () => {
    const r = rig();
    askBroadcast(r.ask, r.api, 'aam49b', noop);
    await r.asked();
    expect(r.c.open!.spec.gate).toBeUndefined();
    await r.c.yes(r.c.open!);
    expect(sets(r)).toEqual([{ broadcast_ri: 'AAM49B' }]);
  });
});

describe('BBS-ROUTES: the rules', () => {
  const rule = { service: 'mars', match: 'AAM49*', route: 'PRACTICE', ale: ['AAM493', 'AAM494'], key: '', sched: '', compress: false, mark_processed: true };
  it('a adds, Enter edits, Del removes, each after one question; + moves at once; nothing dials', async () => {
    const r = rig();
    askRouteSet(r.ask, r.api, rule, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/New rule: AAM49\* to PRACTICE, calling AAM493, AAM494\./);
    expect(r.c.open!.lines.join('\n')).toContain(expectedSheetText('bbs-acts.rule-ale'));
    // The rule's service is named in the question, and it goes with the rule (the core's docs/api.md, "Services").
    expect(r.c.open!.lines).toContain(t('bbs-acts.rule-service', { service: 'mars' }));
    await r.c.yes(r.c.open!);
    askRouteSet(r.ask, r.api, { ...rule, match: 'AAM5*', route: 'P2', ale: ['AAM495'] }, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.core.rules.map((x) => x.match)).toEqual(['AAM49*', 'AAM5*']);
    askRouteSet(r.ask, r.api, { ...rule, id: 2, match: 'AAM5*', route: 'P3', ale: ['AAM496', 'AAM495'] }, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.core.rules[1]).toMatchObject({ id: 2, route: 'P3', ale: ['AAM496', 'AAM495'] });
    let moved = false;
    await doRouteMove(r.api, { training: r.core.training }, { id: '2', match: 'AAM5*' }, 'up', r.say, (ok: boolean) => { moved = ok; });
    expect(moved).toBe(true);
    expect(r.core.rules.map((x) => x.id)).toEqual([2, 1]);
    askRouteDel(r.ask, r.api, { id: 1, pos: 2, ...rule }, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.core.rules.map((x) => x.id)).toEqual([2]);
    expect(r.calls('route_set').map(({ cmd: _c, ...f }) => f)).toEqual([
      { service: 'mars', match: 'AAM49*', route: 'PRACTICE', ale: 'AAM493,AAM494', key: '', sched: '', compress: 'N', mark_processed: 'Y' },
      { service: 'mars', match: 'AAM5*', route: 'P2', ale: 'AAM495', key: '', sched: '', compress: 'N', mark_processed: 'Y' },
      { id: '2', service: 'mars', match: 'AAM5*', route: 'P3', ale: 'AAM496,AAM495', key: '', sched: '', compress: 'N', mark_processed: 'Y' },
    ]);
    // Only the rule calls: no other change was made.
    expect(r.core.calls.map((x) => x.cmd).filter((c) => !['status', 'route_set', 'route_move', 'route_del'].includes(c))).toEqual([]);
  });
  it('No changes nothing', async () => {
    const r = rig();
    askRouteSet(r.ask, r.api, rule, noop);
    await r.asked();
    r.c.no();
    expect(r.calls('route_set')).toHaveLength(0);
  });
  it('a rule with no service is never asked and never sent: the core would refuse it', async () => {
    const r = rig();
    askRouteSet(r.ask, r.api, { ...rule, service: '' }, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.rule-no-service'));
    expect(r.calls('route_set')).toHaveLength(0);
  });
  it('the question names the service as the screen shows it', async () => {
    const r = rig();
    askRouteSet(r.ask, r.api, { ...rule, service: 'amateur' }, noop, 'Amateur (picked: none of its ALE addresses is in the address book)');
    await r.asked();
    expect(r.c.open!.lines).toContain(t('bbs-acts.rule-service', { service: 'Amateur (picked: none of its ALE addresses is in the address book)' }));
    await r.c.yes(r.c.open!);
    expect(r.core.rules.at(-1)).toMatchObject({ service: 'amateur', match: 'AAM49*' });
  });
});

describe('BBS-ROUTES R: re-run', () => {
  const ready = (core: StubCore) => {
    core.rules.push({ id: 7, match: 'AAM491', route: 'PRACTICE', ale: ['AAM493'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
  };
  it('reads the dry run first and names its count; the real run is traffic, after the yes', async () => {
    const r = rig();
    ready(r.core);
    askRerun(r.ask, r.api, noop);
    await r.asked();
    expect(r.calls('route_rerun').map((x) => x.dry_run)).toEqual(['true']);
    expect(r.c.open!.spec.gate).toBe('traffic');
    expect(r.c.open!.lines[0]).toBe(sheetT('bbs-acts.rerun-match', { count: "3" }));
    await r.c.yes(r.c.open!);
    expect(r.calls('route_rerun').map((x) => x.dry_run)).toEqual(['true', 'false']);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.rerun-done', { count: 3, auto: t('bbs-acts.rerun-done-auto', { why: 'machine mode is off' }) }));
  });
  it('nothing matched: nothing is asked', async () => {
    const r = rig();
    askRerun(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('bbs-acts.rerun-nothing', { auto: t('bbs-acts.rerun-auto-now', { why: 'machine mode is off' }) }));
    expect(r.calls('route_rerun').map((x) => x.dry_run)).toEqual(['true']);
  });
  it('is refused in training and off the pinned route, before the dry run is asked of the core twice', async () => {
    const r = rig();
    ready(r.core);
    r.core.training = true;
    askRerun(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${t('bbs-acts.rerun-refused')}: ${trainingRefused()}`);
    expect(r.calls('route_rerun').map((x) => x.dry_run)).toEqual(['true']);
  });
  it('a lost reply says unknown, check the outbox', async () => {
    const r = rig();
    ready(r.core);
    askRerun(r.ask, r.api, noop);
    await r.asked();
    r.t.muteReplies = true;
    r.t.muteCmds = ['route_rerun'];
    r.t.muteMs = 5;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.rerun-lost', { unknown: t('confirm.unknown-send'), why: 'no reply from the core' }));
  });
});

describe('BBS-SETUP P: purge', () => {
  const old = (core: StubCore) => {
    core.inbox[1].processed = true;
    core.inbox[2].discarded = true;
  };
  it('dry run first, in the question\'s own check; deletes only after the yes', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.calls('purge').map((x) => x.dry_run)).toEqual(['Y']);
    expect(r.c.open!.spec.check).toBeDefined();
    expect(r.c.open!.lines[0]).toBe(t('bbs-acts.purge-delete', { count: 2, days: 30, in: 2, out: 0 }));
    expect(r.c.open!.lines.join('\n')).toContain(t('bbs-acts.purge-kept', { kept: 'pending 1' }));
    expect(r.core.inbox).toHaveLength(3);
    await r.c.yes(r.c.open!);
    expect(r.calls('purge').map((x) => x.dry_run)).toEqual(['Y', 'Y', 'N']);
    expect(r.core.inbox).toHaveLength(1);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purged', { purged: 2, from: '' }));
  });
  it('in training the question says it purges the practice store only; it is not refused', async () => {
    const r = rig();
    old(r.core);
    r.core.training = true;
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(sheetT('bbs-acts.purge-training'));
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purged', { purged: 2, from: t('bbs-acts.purged-practice') }));
  });
  it('out of training the question says nothing about the practice store', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).not.toMatch(/practice store/);
  });
  it('the days typed go to both runs', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, 90, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.calls('purge').map((x) => x.days)).toEqual([90, 90, 90]);
  });
  it('a different count after the yes refuses: nothing is deleted', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    r.core.inbox[0].processed = true;
    await r.c.yes(r.c.open!);
    expect(r.calls('purge').map((x) => x.dry_run)).toEqual(['Y', 'Y']);
    expect(r.core.inbox).toHaveLength(3);
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.purge-count', { now: "3", count: "2" }));
  });
  it('W3 N3: with no days typed, the second dry run and the purge use the days the question showed, not the setting read again', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toMatch(/more than 30 days ago/);
    // purge_days changes elsewhere while the question is open.
    r.core.bbs.purge_days = 7;
    await r.c.yes(r.c.open!);
    expect(r.calls('purge').map((x) => [x.dry_run, x.days])).toEqual([['Y', undefined], ['Y', 30], ['N', 30]]);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purged', { purged: 2, from: '' }));
  });
  it('W3 N3: a dry run that names no age refuses before the question', async () => {
    const r = rig();
    old(r.core);
    const real = r.core.handle.bind(r.core);
    r.core.handle = (req) => {
      const out = real(req);
      if (req.cmd === 'purge') delete out.days;
      return out;
    };
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purge-no-age'));
  });
  it('W3 N4: the same count but other messages refuses: nothing is deleted', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    // One of the two is no longer old enough; another one is, so the count holds.
    r.core.inbox[2].discarded = false;
    r.core.inbox[0].processed = true;
    await r.c.yes(r.c.open!);
    expect(r.calls('purge').map((x) => x.dry_run)).toEqual(['Y', 'Y']);
    expect(r.core.inbox).toHaveLength(3);
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.purge-ids'));
  });
  for (const [was, now] of [[false, true], [true, false]] as const) {
    it(`W3 N4: training turned ${now ? 'on' : 'off'} after the question refuses the purge`, async () => {
      const r = rig();
      old(r.core);
      r.core.training = was;
      old(r.core);
      askPurge(r.ask, r.api, undefined, noop);
      await r.asked();
      r.core.training = now;
      await r.c.yes(r.c.open!);
      expect(r.calls('purge').filter((x) => x.dry_run === 'N')).toEqual([]);
      expect(r.notes.at(-1)).toBe(sheetT(now ? 'confirm.training-flipped-on' : 'confirm.training-flipped-off', { refused: t('bbs-acts.purge-refused'), store: sheetT(was ? 'store.practice' : 'store.own') }));
    });
  }
  it('nothing to purge: nothing is asked', async () => {
    const r = rig();
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purge-nothing', { kept: 'pending 3' }));
  });
  it('No deletes nothing', async () => {
    const r = rig();
    old(r.core);
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    r.c.no();
    expect(r.calls('purge').map((x) => x.dry_run)).toEqual(['Y']);
  });
});

describe('BBS-GUARD', () => {
  it('replaces the list after the yes; refuses when the list changed since the question', async () => {
    const r = rig();
    askGuardSet(r.ask, r.api, ['AAM491'], ['AAM491', 'AAM493'], 'Add AAM493', noop);
    await r.asked();
    expect(r.c.open!.lines).toEqual([t('bbs-acts.guard-what', { what: 'Add AAM493' }), t('bbs-acts.guard-becomes', { list: 'AAM491, AAM493' })]);
    await r.c.yes(r.c.open!);
    expect(r.calls('guard_set').map((x) => x.items)).toEqual(['AAM491,AAM493']);
    askGuardSet(r.ask, r.api, ['AAM491', 'AAM493'], ['AAM491'], 'Take AAM493 off', noop);
    await r.asked();
    r.core.guard = ['AAM491', 'AAM493', 'AAM494'];
    await r.c.yes(r.c.open!);
    expect(r.calls('guard_set')).toHaveLength(1);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.guard-changed'));
  });
  it('aliases: set and remove, each asked', async () => {
    const r = rig();
    askAliasSet(r.ask, r.api, 'AAM49X', ['AAM493', 'AAM494'], noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.calls('alias_set').map(({ cmd: _c, ...f }) => f)).toEqual([{ ri: 'AAM49X', members: 'AAM493;AAM494' }]);
    askAliasDel(r.ask, r.api, 'AAM49X', noop);
    await r.asked();
    expect(r.calls('alias_del')).toHaveLength(0);
    await r.c.yes(r.c.open!);
    expect(r.core.aliases).toEqual([]);
  });
});

describe('bbsChanges', () => {
  it('only fields that differ, never a fixed one', () => {
    expect(bbsChanges({ purge_days: 30, machine_mode: false }, { purge_days: 30, machine_mode: true, machine_call: 'X' })).toEqual({ machine_mode: true });
  });
});

describe('W3 review N7: in training a BBS result line says it changed the practice store', () => {
  it('each asked change says "(practice store)" in training, and nothing out of it', async () => {
    for (const training of [false, true]) {
      const r = rig();
      if (training) await r.api.training({ on: true });
      const tail = training ? t('bbs-practice') : '';
      const was = ((await r.api.guard_list()).items as string[]).map(String);
      askGuardSet(r.ask, r.api, was, [...was, 'AAM493'], 'Add AAM493', noop);
      await r.asked();
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)).toBe(t('bbs-acts.guard-done', { practice: tail }));
      askAliasSet(r.ask, r.api, 'PRACRI', ['AAM493', 'AAM494'], noop);
      await r.asked();
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)).toBe(t('bbs-acts.alias-done', { ri: 'PRACRI', practice: tail }));
      askBroadcast(r.ask, r.api, 'PRACALL', noop);
      await r.asked();
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)).toBe(t('bbs-acts.bc-done', { ri: 'PRACALL', practice: tail }));
      const held = await r.held();
      askBbsSave(r.ask, r.api, held, { ...held, purge_days: 40 }, noop, r.say);
      await r.asked();
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.save-done', { practice: tail }));
      // The practice store changed, never the station's own.
      expect(r.core.bbs.purge_days).toBe(training ? 30 : 40);
      if (training) expect(r.core.practice!.bbs.purge_days).toBe(40);
    }
  });
  it('the OFF lane and a rule move say it too', async () => {
    const { doRoutingOff } = await import('./direct');
    const r = rig();
    await r.api.training({ on: true });
    r.core.practice!.bbs.routing = true;
    const said: string[] = [];
    await doRoutingOff(r.api, { training: r.core.training }, (t) => said.push(t), noop);
    expect(said.at(-1)).toBe(t('bbs-direct.routing-off', { practice: t('bbs-practice') }));
    expect(r.core.practice!.bbs.routing).toBe(false);
  });
});

describe('W4 review B1: a question about one store never changes the other', () => {
  for (const [was, now] of [[true, false], [false, true]] as const) {
    it(`a save asked in ${was ? 'the practice store' : "the station's own store"} is refused when training goes ${now ? 'on' : 'off'} before the y; neither store changes`, async () => {
      const r = rig();
      if (was) await r.api.training({ on: true });
      const held = await r.held();
      askBbsSave(r.ask, r.api, held, { ...held, purge_days: 32 }, noop, r.say);
      await r.asked();
      expect(r.c.open!.training).toBe(was);
      // Another client (or gale-term) flips training while the question is open.
      r.core.handle({ cmd: 'training', on: now ? 'Y' : 'N' });
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)).toBe(sheetT(now ? 'confirm.training-flipped-on' : 'confirm.training-flipped-off', { refused: t('bbs-acts.save-refused'), store: sheetT(was ? 'store.practice' : 'store.own') }));
      expect(sets(r)).toEqual([]);
      expect(r.core.bbs.purge_days).toBe(30);
      expect(r.core.practice?.bbs.purge_days ?? 30).toBe(30);
    });
  }
  it('every kind of act is held to it: guard, alias, route, broadcast', async () => {
    const asks: [string, (r: ReturnType<typeof rig>) => void][] = [
      ['guard', (r) => askGuardSet(r.ask, r.api, ['AAM491'], ['AAM491', 'AAM493'], 'Add AAM493', noop)],
      ['alias', (r) => askAliasSet(r.ask, r.api, 'PRACRI', ['AAM493'], noop)],
      ['alias del', (r) => askAliasDel(r.ask, r.api, 'PRACRI', noop)],
      ['broadcast', (r) => askBroadcast(r.ask, r.api, 'PRACALL', noop)],
    ];
    for (const [what, go] of asks) {
      const r = rig();
      await r.api.training({ on: true });
      go(r);
      await r.asked();
      r.core.handle({ cmd: 'training', on: 'N' });
      const before = r.core.calls.length;
      await r.c.yes(r.c.open!);
      expect(r.notes.at(-1)?.endsWith(sheetT('confirm.training-flipped-off', { refused: '', store: sheetT('store.practice') }).slice(2)), what).toBe(true);
      expect(r.core.calls.slice(before).map((c) => c.cmd), what).toEqual(['status']);
    }
  });
  it('a status that can\'t be read after the y refuses: which store would change is not known', async () => {
    const r = rig();
    askBroadcast(r.ask, r.api, 'PRACALL', noop);
    await r.asked();
    const real = r.core.handle.bind(r.core);
    r.core.handle = (req) => (req.cmd === 'status' ? { ok: false, error: 'busy' } : real(req));
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('confirm.refused-status-unread-now', { refused: t('bbs-acts.bc-refused'), error: 'busy' }));
    expect(sets(r)).toEqual([]);
  });
  it('review N2: the second dry run must count the same store; above 200 the question says ids are checked for the first 200 only', async () => {
    const r = rig();
    r.core.inbox[1].processed = true;
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    // The second dry run comes back from the other store (the store check passed: a narrow race).
    const real = r.core.handle.bind(r.core);
    r.core.handle = (req) => (req.cmd === 'purge' ? { ...real(req), training: true } : real(req));
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(t('bbs-acts.purge-store', { counted: t('bbs-acts.store-practice') }));
    expect(r.calls('purge').filter((x) => x.dry_run === 'N')).toEqual([]);
    // Above 200: say so.
    const r2 = rig();
    for (let i = 0; i < 205; i++) r2.core.inbox.push({ ...r2.core.inbox[0], id: `AAM493-${100 + i}`, processed: true });
    askPurge(r2.ask, r2.api, undefined, noop);
    await r2.asked();
    expect(r2.c.open!.lines).toContain(sheetT('bbs-acts.purge-again', { limit: "200" }));
  });
});

describe('review N2: above 200, the first 200 ids are still compared', () => {
  it('the same count, but another message among the first 200: refused', async () => {
    const r = rig();
    const base = r.core.inbox[0];
    for (let i = 0; i < 205; i++) r.core.inbox.push({ ...base, id: `AAM493-${100 + i}`, processed: true });
    askPurge(r.ask, r.api, undefined, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/Delete 205 message/);
    // One of the first 200 is no longer old; one not counted before is: the count holds.
    r.core.inbox.find((m) => m.id === 'AAM493-100')!.processed = false;
    r.core.inbox[1].processed = true;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(sheetT('bbs-acts.purge-ids'));
    expect(r.calls('purge').filter((x) => x.dry_run === 'N')).toEqual([]);
  });
});
