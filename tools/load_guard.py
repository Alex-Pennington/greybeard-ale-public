"""The saga load guard, shared by the harness's builds, units and T0's checks (tools/agent_walk.py).

Split out of tools/harness.py so a module the stations ship can import it without the harness.
"""
import contextlib
import math
import os
import socket
import threading
import time


class UsageError(Exception):
    pass


def unit_workers(value):
    try:
        workers = int(value)
        if workers > 0:
            return workers
    except ValueError:
        pass
    raise UsageError('--unit-workers / GALE_UNIT_WORKERS requires a positive integer')


def load_limit(env, cores):
    try:
        limit = float(env.get('GALE_LOAD_LIMIT', max(5, cores - 1)))
        if math.isfinite(limit) and limit > 0:
            return limit
    except ValueError:
        pass
    raise UsageError('GALE_LOAD_LIMIT requires a positive finite number')


class LoadGuard:
    """Share the launch threshold and progress timer across a batch."""
    def __init__(self, env, out):
        self.limit = load_limit(env, os.cpu_count() or 1)
        self.out = out
        self.report_at = 0
        self.lock = threading.Lock()

    def ready(self):
        return self.headroom() > 0

    def headroom(self):
        with self.lock:
            load = os.getloadavg()[0]
            if load < self.limit:
                return self.limit - load
            now = time.monotonic()
            if now >= self.report_at:
                self.out(f'waiting: load {load:.2f} >= {self.limit:g}')
                self.report_at = now + 60
            return 0


@contextlib.contextmanager
def guarded_build(env, root, target, jobs, out=print, *, unit=False):
    """Wait and size the build from the same sample, keeping any smaller recipe cap."""
    if (unit and 'HARNESS_UNIT_DIR' not in env) or socket.gethostname().startswith('ondemand-'):
        yield jobs
        return

    try:
        jobs = int(jobs)
        if jobs < 1:
            raise ValueError
    except ValueError:
        raise UsageError('GALE_JOBS requires a positive integer') from None

    import test_slot
    guard = LoadGuard(env, out)
    while not (available := guard.headroom()):
        time.sleep(1)
    with test_slot.building(root, target):
        yield min(jobs, max(1, math.floor(available)))
