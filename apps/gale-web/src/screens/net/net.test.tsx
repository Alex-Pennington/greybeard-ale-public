import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { App } from '../../App';
import type { CoreReply, CoreRequest, Transport } from '../../core/types';
import capture from '../../../tests/fixtures/core-fdf8b9b4db77/handoff.jsonl?raw';
import { matchingReplies, recording } from '../../../tests/net-replay';

afterEach(cleanup);

const envelope = new Set(['then', 'delivery', 'training', 'setup_needed']);

function strict(value: unknown, top = false): unknown {
  if (Array.isArray(value)) return value.map((item) => strict(item));
  if (!value || typeof value !== 'object') return value;
  const record = Object.fromEntries(Object.entries(value).map(([key, field]) => [key, strict(field)]));
  return new Proxy(record, {
    get(target, key, receiver) {
      if (typeof key === 'string' && !(key in target) && !(top && envelope.has(key))) {
        throw new Error(`Unrecorded net field: ${key}`);
      }
      return Reflect.get(target, key, receiver);
    },
  });
}

it('hands the recorded call-up id to the existing y controller and stops at key_prepare', async () => {
  const pairs = recording(capture);
  const calls: CoreRequest[] = [];
  const transport: Transport = {
    state: 'up', onState: () => () => undefined, close: () => undefined,
    async request({ expect_store, ...request }) {
      if (request.cmd === 'settings_list') return { ok: false, error: 'not in this recording' };
      calls.push(request);
      if (request.cmd === 'key_prepare') return new Promise<CoreReply>(() => {});
      const [reply] = matchingReplies(pairs, request);
      if (!reply) throw new Error(`Unrecorded request: ${JSON.stringify(request)}`);
      return request.cmd.startsWith('net_') ? strict(reply, true) as CoreReply : reply;
    },
  };
  render(<App transport={transport} initial={{ screen: 'NET', layer: 'operate' }} />);
  await screen.findByText('Missing: STA-B, STA-D');
  fireEvent.click(screen.getByTestId('action-c'));
  const callup = pairs.find(({ request }) => request.cmd === 'net_callup')!;
  await waitFor(() => expect(calls).toContainEqual({ cmd: 'key_prepare', msg_id: callup.reply.id }));
  expect(calls.filter((request) => request.cmd === 'net_callup')).toEqual([callup.request]);
  expect(callup.request).not.toHaveProperty('channel');
  expect(calls.some((request) => request.cmd === 'key_confirm')).toBe(false);
});
