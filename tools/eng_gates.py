#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""eng_gates: the gates every keyed engineering tool passes, and the one key it makes (the engineering
kiosk's take-over mode, design v2 section B; Alex, 2026-12-04: "Full control, own gates").

In take-over the appliance's services are stopped, so the engineering kiosk holds its own limits.
key(station, wav, label, scratch) applies every gate, in this order, then keys once:

  take-over     the marker names this session (Session.marker_ok) and gale-key is not active
  one keyer     this host's flock (Session.state_dir/eng-key.lock); on Har the Pi's draws-tx.lock too
  dummy load    Gangleri: gale_key.check_interlock on DUMMY_LOAD_CONFIRMED, read only;
                Har: draws-txwav --check on the Pi
  bench service the label is a USB row of the opted-in service in the channel table of record, and the
                service's table (services.key_refusal) allows a data key there; on Har the Pi's
                authorised list as well, at the send
  max key time  min(the table's max_key_s, gale-key's host-file max-key-s, MAX_KEY_CAP_S); on Har also
                the Pi's TX_MAX_SECONDS. With max-key-s = off only the Pi's limit remains.
  hourly cap    Gangleri: key-up records in gale-key's own keylog, gale-key's cap and the service's;
                Har: gale-rx's UNIT_KEYS_FILE, the table's keys_per_hour. None on Gangleri with gale-key's
                key-per-hour = off, none on Har with gale-rx.conf's key-per-hour = off (the dev stations)
  level         a peak above MAX_PEAK_DBFS + PEAK_TOLERANCE_DB is refused, never scaled

Every refusal comes before any key, exit 2 (the one-keyer lock, exit 6). The hourly-cap record is
written before PTT on: on Gangleri a key-up and a key-down (kind "eng", by "eng-gates") in gale-key's
keylog through gale_key.KeyLog, so gale-key's cap counts them after the session and no step takes them
for a bench or a first key; on Har gale-rx's own writer (gale_rx.write_unit_keys), each key line naming its service; the cap counts the service's own keys, an old line with none counts for no service.

Gangleri keys on the guard's held PTT descriptor (Session.ptt_port()), never opening the port, with a
gale_key.start_watchdog per key; PTT off is gale_key.unkey and a read-back of both lines low. Har sends
through radio_head.DrawsUnit.send; the Pi holds its own interlock, list, TX_MAX_SECONDS and watchdog,
lock and PTT-low check. PTT off not confirmed (Gangleri), or no PTT-off time in draws-send's result
(Har): exit 5, and the take-over's leave is blocked.

Exit codes: 0 keyed and PTT off confirmed; 1 failed before PTT on; 2 refused; 3 the Pi's interlock
(draws-txwav --check exit 3 before the send, or draws-send exit 3); 4 cut (PTT off confirmed); 5 PTT off not confirmed, or draws-send's outcome not
known (radio_head reports the Pi's own lock, PTT-high and list exits that way); 6 another keyer on this
host. No message names a frequency.
"""
import fcntl
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import channels  # noqa: E402
import gale_key  # noqa: E402
import services  # noqa: E402

EXIT_OK, EXIT_FAILED, EXIT_REFUSED, EXIT_INTERLOCK, EXIT_CUT, EXIT_UNKEY = 0, 1, 2, 3, 4, 5
EXIT_LOCKED = 6
ENG_WHO = "eng-gates"  # the keylog's "by": gale_key.last_key_down reads "gale-key" only
ENG_KIND = "eng"
LOCK_NAME = "eng-key.lock"
WAV_MAX_BYTES = gale_key.ITEM_MAX_BYTES
CHECK_S = gale_key.RECHECK_S  # while keyed: the heartbeat and the marker, this often
SEND_MARGIN_S = 30.0  # Har: draws-send's whole order, past the key's own time (the copy, the Pi's checks)
DEFAULT_TXWAV = "/usr/local/bin/draws-txwav"  # on the Pi, as radio_head.DEFAULT_SETFREQ
TXWAV_CHECK_TIMEOUT_S = 8.0
# draws-send's not-keyed exits that carry a code of their own here; its other not-keyed exits (2, 4, 10) are 2.
# radio_head.DrawsUnit.send reports the Pi's 6, 7 and 8 as "may have gone out" (keyed None): exit 5 here.
PI_EXITS = {3: EXIT_INTERLOCK}
TEMP_ROOTS = ("/tmp", "/var/tmp", "/dev/shm", "/run/shm")


class Refused(Exception):
    """A gate does not hold: nothing keyed."""

    def __init__(self, why, code=EXIT_REFUSED):
        super().__init__(why)
        self.code = code


# The take-over session: eng_takeover.Session, the one interface (eng_takeover.session() builds it from the
# environment the guard gives). What eng_gates uses of it, and no more:
#   id           the session id the marker names
#   state_dir    the station user's state dir (0700): the one-keyer lock lives here
#   ptt_port()   Gangleri: gale_key.PttPort on the descriptor the guard opened with gale_key.PttPort.open and
#                holds (clear, TIOCEXCL, B0 + HUPCL); None on Har
#   marker_ok()  True while /run/greybeard-eng/active names this session
#   heartbeat()  tells the guard the session lives; called at least every CHECK_S while keyed
from eng_takeover import Session  # noqa: E402,F401


def unit_state(unit, run=subprocess.run):
    """systemd's ActiveState of a system unit ("inactive" for one not loaded), or None when not read."""
    exe = gale_key.systemctl_path()
    if not exe:
        return None
    try:
        p = run([exe, "show", "-p", "ActiveState", "--value", unit], stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=gale_key.SYSTEMCTL_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def takeover_gate(session, state_of=unit_state):
    if not session.marker_ok():
        raise Refused("not in take-over: the marker does not name this session")
    st = state_of(gale_key.DEFAULT_KEYER_UNIT)
    if st not in ("inactive", "failed"):
        raise Refused(f"gale-key is {st or 'not known'}: the engineering kiosk keys only with it stopped")


def take_lock(state_dir):
    """This host's one-keyer lock, held until release(fd). Refused (exit 6) while another holds it."""
    try:
        fd = os.open(os.path.join(state_dir, LOCK_NAME), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as e:
        raise Refused(f"the one-keyer lock: {e.strerror}")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise Refused("another engineering tool is keying on this host", EXIT_LOCKED)
    return fd


def bench_gate(label, services_dir=None, channels_dir=None, owner_uid=0):
    """(table, row) for a label of the opted-in service whose passband the table allows a data key on."""
    if not isinstance(label, str) or not channels.LABEL_RE.fullmatch(label):
        raise Refused("the channel is given by its label")
    try:
        table = services.step0_service(services_dir, owner_uid)
    except services.ServiceError as e:
        raise Refused(str(e)) from e
    svc = table["service"]
    row = channels.find(channels.load_all(channels_dir, owner_uid=owner_uid), svc, label=label)
    if row is None:
        raise Refused(f"channel {label} is not a {svc} channel in the channel table")
    if row["mode"] != "USB":
        raise Refused(f"channel {label} is not a USB channel: data keys are upper sideband")
    why = services.key_refusal(table, row["dial_hz"], data=True)
    if why:
        raise Refused(f"{why}")
    return table, row


def read_audio(path):
    """(rate, int16 samples) of the WAV, read once: mono 16-bit PCM, 8000 or 48000 Hz."""
    try:
        with open(path, "rb") as f:
            data = f.read(WAV_MAX_BYTES + 1)
    except OSError as e:
        raise Refused(f"the WAV: {e.strerror}")
    if len(data) > WAV_MAX_BYTES:
        raise Refused("the WAV is too large")
    try:
        return gale_key.wav_from_bytes(data)
    except gale_key.Refused as e:
        raise Refused(str(e))


def level_gate(x):
    peak = gale_key.peak_dbfs(x)
    if peak is not None and peak > gale_key.MAX_PEAK_DBFS + gale_key.PEAK_TOLERANCE_DB:
        raise Refused(f"the audio peaks at {peak:.2f} dBFS, over the {gale_key.MAX_PEAK_DBFS:g} dBFS cap; refused, "
                      "not scaled")
    return peak


def time_gate(seconds, max_key_s):
    if seconds + gale_key.KEY_MARGIN_S > max_key_s:
        raise Refused(f"the audio lasts {seconds:.1f} s; with the {gale_key.KEY_MARGIN_S:g} s margin that is over "
                      f"the maximum key time {max_key_s:g} s")


def scratch_file(scratch_dir, x, rate):
    """The samples that passed the gates, written once into the job's scratch (0600); its path."""
    real = os.path.realpath(scratch_dir)
    if any(real == r or real.startswith(r + "/") for r in TEMP_ROOTS):
        raise Refused("the scratch is under a temp path: use the job's scratch")
    path = os.path.join(scratch_dir, f"eng-key-{os.getpid()}-{time.monotonic_ns()}.wav")
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        gale_key.write_wav(path, x, rate)
        os.chmod(path, 0o600)
    except OSError as e:
        raise Refused(f"the scratch copy: {e.strerror}")
    return path


def _gates(station, wav, label):
    """Every gate after the take-over gate and the lock, in key()'s order: (table, rate, samples, seconds,
    max_key_s, peak). Raises Refused."""
    station.dummy_load()
    table, _row = bench_gate(label, station.services_dir, station.channels_dir, station.owner_uid)
    rate, x = read_audio(wav)
    rate, x = station.samples(rate, x)
    seconds = x.size / rate
    max_key_s = station.max_key_s(table)
    if max_key_s is None:
        max_key_s = seconds + gale_key.KEY_MARGIN_S  # playback deadline with max-key-s = off
    time_gate(seconds, max_key_s)
    peak = level_gate(x)
    station.cap(table, time.time())
    return table, rate, x, seconds, max_key_s, peak


def check(station, wav, label):
    """Every gate key() applies, with nothing taken, written or keyed (no lock, no count): (exit code, reason).
    A keyed engineering choice asks this before it starts its capture; key() asks every gate again."""
    try:
        takeover_gate(station.session, station.state_of)
        _gates(station, wav, label)
        return EXIT_OK, "every gate holds"
    except Refused as e:
        return e.code, str(e)


def key(station, wav, label, scratch_dir):
    """Every gate, then one key of wav on the opted-in service channel. (exit code, reason). After a send,
    station.last holds the key's times (Gangleri: this host's wall clock at PTT on and off; Har: draws-send's
    tx line, the Pi's UTC times)."""
    lock = None
    station.last = None
    try:
        takeover_gate(station.session, station.state_of)
        lock = take_lock(station.session.state_dir)
        table, rate, x, seconds, max_key_s, peak = _gates(station, wav, label)
        path = scratch_file(scratch_dir, x, rate)
        try:
            return station.send(types.SimpleNamespace(service=table["service"], label=label, path=path,
                                                      seconds=seconds, max_key_s=max_key_s, peak=peak))
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
    except Refused as e:
        return e.code, str(e)
    finally:
        if lock is not None:
            os.close(lock)


class _Cut(BaseException):
    pass


def _cut(signo, _frame):
    raise _Cut(gale_key.sig_name(signo))


class Station:
    def __init__(self, session, state_of=unit_state, services_dir=None, channels_dir=None, owner_uid=0):
        self.session, self.state_of = session, state_of
        self.last = None
        self.services_dir, self.channels_dir, self.owner_uid = services_dir, channels_dir, owner_uid

    def recheck(self):
        """While keyed: tell the guard, then None, or why to cut."""
        self.session.heartbeat()
        return None if self.session.marker_ok() else "the take-over marker no longer names this session"


class Gangleri(Station):
    """The FT-897D through the SCU-17: the guard's held PTT port, aplay on the CODEC."""

    def __init__(self, session, hc=None, port=None, line=None, device=None, player=None, interlock=None, **kw):
        super().__init__(session, **kw)
        self.hc = hc or gale_key.HostConf(gale_key.HOST_CONF)
        self.port = port or session.ptt_port()
        if self.port is None:
            raise Refused("the session holds no PTT port on this station")
        self.line = line or gale_key.Keying(self.hc).ptt_line
        self.player = player or [gale_key.player_path() or "aplay", "-q", "-D",
                                 device or gale_key.check_card(self.hc.audio_card), "-t", "wav", "--"]
        self.interlock = interlock or (lambda: gale_key.check_interlock(
            os.path.join(self.hc.state_dir, gale_key.INTERLOCK_NAME), True,
            radio_table=self.hc.radio_table, channels_dir=self.hc.channels_dir))
        self.log_path = os.path.join(self.hc.state_dir, gale_key.LOG_NAME)
        self.log = gale_key.KeyLog(self.log_path, who=ENG_WHO)

    def dummy_load(self):
        try:
            self.interlock()
        except gale_key.Interlock as e:
            raise Refused(f"the dummy-load interlock does not hold: {e}")

    @staticmethod
    def samples(rate, x):
        return gale_key.OUT_RATE, gale_key.to_out_rate(rate, x)

    def max_key_s(self, table):
        return gale_key.Service.max_key_s(self.hc, table)

    def cap(self, table, now):
        why = gale_key.keylog_refusal(self.log_path)
        if why:
            raise Refused(why)
        if self.hc.key_per_hour is None:
            return  # gale-key's host file: key-per-hour = off
        ups = [(gale_key.parse_utc(r.get("utc")), r.get("service")) for r in gale_key.read_keylog(self.log_path)
               if r.get("event") == "key-up"]
        ups = [s for t, s in ups if t is not None and now - t < 3600]
        if len(ups) >= self.hc.key_per_hour:
            raise Refused(f"the hourly key cap is reached ({len(ups)} of {self.hc.key_per_hour} in the last hour)")
        if ups.count(table["service"]) >= gale_key.Service.service_cap(table):
            raise Refused(f"the hourly key cap of service {table['service']} is reached")

    def send(self, k):
        ptt, log, fields = gale_key.LinePtt(self.port, self.line), self.log, {"kind": ENG_KIND, "service": k.service,
                                                                           "channel": k.label}
        try:
            wd, wd_fd = gale_key.start_watchdog(types.SimpleNamespace(max_key_s=k.max_key_s, tx_dir=self.hc.state_dir),
                                                self.port)
        except gale_key.Failed as e:
            return EXIT_FAILED, str(e)
        old = {s: signal.signal(s, _cut) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        keyed, code, reason, player = False, EXIT_OK, "played", None
        try:
            why = ptt.ready() or self.recheck() or (wd.poll() is not None and "the watchdog is not running")
            if why:
                raise Refused(f"{why}; not keyed", EXIT_FAILED)
            log.write("key-up", ptt=ptt.method, seconds=round(k.seconds, 3), max_key_s=k.max_key_s,
                      peak_dbfs=k.peak, watchdog_pid=wd.pid, **fields)
            t_on = time.time()
            ptt_started = time.monotonic()
            keyed = True  # before the act: a partial PTT on is unkeyed too
            ptt.ptt_on()
            time.sleep(gale_key.PTT_SETTLE_S)
            player = subprocess.Popen(self.player + [k.path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
            next_check = time.monotonic() + CHECK_S
            while player.poll() is None:
                bad = ((time.monotonic() - ptt_started >= k.max_key_s and f"maximum key time {k.max_key_s:g} s")
                       or (wd.poll() is not None and "the watchdog died") or ptt.check())
                if not bad and time.monotonic() >= next_check:
                    next_check, bad = time.monotonic() + CHECK_S, self.recheck()
                if bad:
                    code, reason = EXIT_CUT, f"cut: {bad}"
                    break
                time.sleep(0.01)
            if code == EXIT_OK and player.returncode != 0:
                code, reason = EXIT_CUT, f"the player exited {player.returncode}"
        except Refused as e:
            code, reason = e.code, str(e)
        except _Cut as e:
            code, reason = (EXIT_CUT if keyed else EXIT_FAILED), f"cut: {e}"
        except BaseException as e:  # noqa: BLE001 - anything while keyed ends in the unkey below
            code, reason = (EXIT_CUT if keyed else EXIT_FAILED), f"cut: {type(e).__name__}: {e}"[:200]
        for s in old:
            signal.signal(s, signal.SIG_IGN)  # nothing cuts the unkey; they are restored after it
        if player is not None and player.poll() is None:
            player.kill()
            player.wait(timeout=2)
        ok = True
        if keyed:
            ok = gale_key.unkey(ptt)[0]
            try:
                st = self.port.lines()
                ok = ok and not (st["rts"] or st["dtr"])
            except OSError:
                ok = False
            keyed_s = round(time.monotonic() - ptt_started, 3)
            t_off = time.time()
        try:
            if ok:
                os.write(wd_fd, b"unkeyed\n")
        except OSError:
            pass
        os.close(wd_fd)  # without "unkeyed" first, the watchdog clears both lines now
        if not ok:
            code, reason = EXIT_UNKEY, reason + "; PTT OFF NOT CONFIRMED: switch the radio off (the watchdog is trying)"
        if keyed:
            self.last = {"t_on": t_on, "t_off": t_off, "keyed_s": keyed_s}
            log.write("key-down", reason=reason, keyed_s=keyed_s,
                      unkey="sent" if ok else "FAILED", exit=code, ptt=ptt.method, **fields)
        for s, h in old.items():
            signal.signal(s, h)
        try:
            wd.wait(timeout=0.5 if ok else 3.0)
        except subprocess.TimeoutExpired:
            pass
        return code, reason


def txwav_check(unit, txwav=DEFAULT_TXWAV, timeout_s=TXWAV_CHECK_TIMEOUT_S):
    """draws-txwav --check on the Pi, over the unit's ssh: (exit code, a fixed sentence). 0: it holds."""
    import radio_head
    try:
        p = subprocess.run(["bash", "-c", radio_head.SSH_SCRIPT, "draws-unit", unit.upstream_env,
                            f"exec {shlex.quote(txwav)} --check"], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=timeout_s, env=unit.child_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"draws-txwav --check did not answer ({type(e).__name__})"
    return p.returncode, f"draws-txwav --check exit {p.returncode}"


class Har(Station):
    """The 857Draws unit: draws-send, the Pi keys. tx_max_s: the Pi's TX_MAX_SECONDS, as the session read it."""

    def __init__(self, session, unit, tx_max_s, pdir=None, pi_check=None, hc=None, **kw):
        super().__init__(session, **kw)
        import gale_rx
        self.rx = gale_rx
        self.unit, self.tx_max_s, self.hc = unit, float(tx_max_s), hc
        self.pdir = pdir or gale_rx.private_dir()
        self.keys_path = os.path.join(self.pdir, gale_rx.UNIT_KEYS_FILE)
        self.pi_check = pi_check or (lambda: txwav_check(unit))

    def dummy_load(self):
        """draws-txwav --check: 0 the interlock holds; 3 refused, exit 3 here (as draws-send's 3); else exit 2."""
        code, why = self.pi_check()
        if code != 0:
            raise Refused(f"the 857Draws unit's dummy-load check does not hold ({why}): nothing was keyed",
                          EXIT_INTERLOCK if code == 3 else EXIT_REFUSED)

    @staticmethod
    def samples(rate, x):
        return rate, x

    def max_key_s(self, table):
        if self.rx.load_conf(self.pdir).get("max-key-s") == "off":
            return self.tx_max_s
        m = min(float(table["keying"]["max_key_s"]), gale_key.MAX_KEY_CAP_S, self.tx_max_s)
        return min(m, self.hc.max_key_s) if self.hc is not None and self.hc.max_key_s is not None else m

    def times(self, now):
        return [(t, s) for t, s in self.rx.read_unit_keys(self.keys_path) if 0 <= now - t < 3600]

    def cap(self, table, now):
        if self.rx.unit_keys_per_hour(self.rx.load_conf(self.pdir), table) is None:
            return  # gale-rx.conf: key-per-hour = off
        per = min(table["keying"]["keys_per_hour"], gale_key.MAX_KEY_PER_HOUR)
        if self.rx.unit_keys_used(self.times(now), table["service"]) >= per:
            raise Refused(f"the {table['service']} table's keys_per_hour ({per}) is used up for this hour")

    def send(self, k):
        now = time.time()
        self.rx.ensure_private(self.pdir)
        if not self.rx.write_unit_keys(self.keys_path, self.times(now) + [(now, k.service)]):
            return EXIT_REFUSED, "the hourly count could not be written: nothing was keyed"
        done = []
        t = threading.Thread(target=lambda: done.append(self.unit.send(k.path, k.max_key_s + SEND_MARGIN_S)),
                             daemon=True)
        t.start()
        while t.is_alive():  # the Pi keys; the guard hears from this session throughout
            self.session.heartbeat()
            t.join(CHECK_S)
        out = done[0] if done else None
        self.last = {"tx": out.tx, "started": out.started, "ended": out.ended} if out is not None else None
        if out is not None and out.keyed is False:
            return PI_EXITS.get(out.code, EXIT_REFUSED), out.why
        if out is None or out.keyed is not True or not (out.tx or {}).get("ptt_off"):
            return EXIT_UNKEY, (out.why if out is not None and out.why else "draws-send gave no result") + \
                "; PTT OFF NOT CONFIRMED: draws-send's result has no PTT-off time"
        return EXIT_OK, "played"
