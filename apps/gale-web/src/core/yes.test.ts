// The keyboard y, enforced at the send (core/yes.ts, core/api.ts sendGate): a call that sends,
// made without a y open, is refused in api.ts and never reaches the core. Only Confirmer.yes opens
// a y. Every value is made up.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';
import { isSend, makeApi } from './api';
import { StubCore, StubTransport } from './stub';
import { noYes, withYes, yesOpen } from './yes';
import { Confirmer, type ConfirmSpec } from '../confirm/controller';
import type { CoreRequest } from './types';

function rig() {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const sent = (cmd: string) => core.calls.filter((x) => x.cmd === cmd);
  return { core, api, sent };
}

/** Every kind of send, as the screens make them. */
const SENDS: [string, (a: ReturnType<typeof makeApi>) => Promise<unknown>][] = [
  ['compose_send', (a) => a.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' })],
  ['retransmit', (a) => a.retransmit({ id: 'AAM493-7', to: 'AAM492', confirm: 'Y' })],
  ['release', (a) => a.release('X-1')],
  ['requeue', (a) => a.requeue('X-1')],
  ['parts_queue_send', (a) => a.parts_queue_send({ request: 'AAM492-41', when: 'NOW' })],
  ['tuner_tune', (a) => a.tuner_tune({ kind: 'memory', confirm: 'Y' })],
  ['qsl', (a) => a.qsl({ id: 'AAM493-7', send: true })],
  ['route_rerun', (a) => a.route_rerun({ dry_run: false })],
  ['bbs_set', (a) => a.bbs_set({ machine_mode: true })],
  ['bbs_set', (a) => a.bbs_set({ routing: true })],
  ['form_submit', (a) => a.form_submit({ form: 'CARD_SEND', to: 'AAM492' })],
];

describe('a send call made without a keyboard y is refused at the send (api.ts sendGate)', () => {
  for (const [cmd, run] of SENDS) {
    it(`${cmd}: refused, and nothing reaches the core`, async () => {
      const r = rig();
      expect(yesOpen()).toBe(false);
      const reply = (await run(r.api)) as Record<string, unknown>;
      expect(reply).toMatchObject({ ok: false, error: noYes(), no_yes: true, delivery: 'not-sent' });
      expect(r.sent(cmd)).toEqual([]);
    });
  }
  it('with a y open the same call reaches the core', async () => {
    const r = rig();
    const reply = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    expect(reply.ok).toBe(true);
    expect(r.sent('compose_send')).toHaveLength(1);
    expect(yesOpen()).toBe(false);
  });
  it('reads and changes that send nothing are not held to it', async () => {
    const r = rig();
    for (const req of [{ cmd: 'qsl', id: 'X', send: 'N' }, { cmd: 'qsl', id: 'X' }, { cmd: 'route_rerun', dry_run: 'true' }, { cmd: 'bbs_set', machine_mode: 'N', routing: 'N' }, { cmd: 'status' }, { cmd: 'mark', id: 'X', state: 'processed' }] as CoreRequest[]) {
      expect(isSend(req), JSON.stringify(req)).toBe(false);
    }
    expect((await r.api.qsl({ id: 'AAM493-7' })).error).not.toBe(noYes());
    expect((await r.api.route_rerun({ dry_run: true })).error).not.toBe(noYes());
  });
  it("a question's act runs with the y only after a keyboard y (Confirmer.yes); the same act run any other way is refused", async () => {
    const r = rig();
    const notes: string[] = [];
    const c = new Confirmer({ api: r.api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
    const spec: ConfirmSpec = {
      title: 'send', gate: 'traffic', service: { items: ['mars'], what: 'x' }, lines: [], question: 'Send it?', refused: 'not sent',
      act: async () => {
        const q = await r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
        return { text: q.ok ? 'queued' : String(q.error), error: !q.ok };
      },
    };
    expect(await spec.act!()).toEqual({ text: noYes(), error: true });
    expect(r.sent('compose_send')).toEqual([]);
    await c.ask(spec);
    await c.yes(c.open!);
    expect(notes.at(-1)).toBe('queued');
    expect(r.sent('compose_send')).toHaveLength(1);
  });
  it('only Confirmer.yes opens a y (a source check)', () => {
    const SRC = join(__dirname, '..');
    const users: string[] = [];
    const walk = (d: string) => {
      for (const f of readdirSync(d)) {
        const p = join(d, f);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f) && /withYes\s*\(/.test(readFileSync(p, 'utf8'))) users.push(relative(SRC, p));
      }
    };
    walk(SRC);
    expect(users.sort()).toEqual(['confirm/controller.ts']);
  });
});
