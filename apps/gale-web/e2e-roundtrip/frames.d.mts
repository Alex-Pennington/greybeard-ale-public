export class FrameRecorder {
  constructor(o: {
    send: (method: string, params: Record<string, unknown>) => Promise<Record<string, any>>;
    dir: string; station: string; intervalMs?: number; quality?: number; now?: () => number;
  });
  count: number;
  errors: number;
  start(): void;
  stop(): Promise<void>;
}
