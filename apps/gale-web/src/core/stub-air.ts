// The stub's air (dev and tests only): the two-station loopback of the round-trip suite (ROADMAP
// 2026-11-30 08:59Z, rule 2). It talks only to the dev server's own /__stub_air (vite.config.ts
// stubAir), never to a core, and the stub that imports it is dropped from dist/ (connect.ts).

export interface AirFrame { n: number; from: string; kind: string; out_id: string; receipt_for: string; service: string; body: string }

/** A message or receipt onto the air. */
export async function airPost(frame: Record<string, unknown>): Promise<void> {
  await fetch('/__stub_air', { method: 'POST', body: JSON.stringify(frame) }).catch(() => undefined);
}

/** The frames for `to` after the last one read. */
export async function airFrames(to: string, after: number): Promise<{ frames?: AirFrame[] } | null> {
  return fetch(`/__stub_air?to=${encodeURIComponent(to)}&after=${after}`).then((x) => x.json() as Promise<{ frames?: AirFrame[] }>).catch(() => null);
}
