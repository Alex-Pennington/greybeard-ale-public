// The states the core takes each OUTBOX change from (appliance-core core.cpp Core::hold, release,
// cancel, requeue; its docs/api.md "hold, release, cancel, requeue"). OUTBOX offers a key only on a
// message in one of its states, and the stub core refuses the rest in the core's words (#28 item 4).

export const HOLD_FROM: readonly string[] = ['queued'];
export const RELEASE_FROM: readonly string[] = ['held'];
export const CANCEL_FROM: readonly string[] = ['queued', 'held', 'written', 'sent', 'unacked', 'failed'];
export const REQUEUE_FROM: readonly string[] = ['failed', 'unacked', 'cancelled', 'expired', 'written', 'held'];
