# The gale-web kiosk on Gangleri (W5)

gale-web (`apps/gale-web/`) is the one operator interface. On Gangleri it runs full screen on
tty1: cage, a one-window Wayland compositor, runs chromium on the operator screen the message
core serves on `http://127.0.0.1:4101/`. gale-term is frozen and has no place in the field
build (Alex, 2026-11-25): the kiosk takes tty1 in its place. Labels: **measured** (a command
was run), **read** (from a file), **Inference**.

Gangleri is a Dell OptiPlex 5070 running Linux Mint 22.3, station user `mint`. The core's
build spec, phoenix_nest_mars `src/appliance-core/docs/gale-web-screens.md` v1.1, section 6,
names the kiosk line this follows. Its section 7 names W5 as "Kiosk unit in the image, first
boot on the HP"; the HP plan is stale (Alex, 2026-11-25), and W5 is this kiosk on Gangleri.

## Install

```
scripts/install_gale_kiosk.sh gangleri --dry-run    # reads only, prints the plan
scripts/install_gale_kiosk.sh gangleri              # tty1 by default
scripts/install_gale_kiosk.sh gangleri --uninstall
```

Run from munin. The script's header has every step and refusal. In short:
- **It installs the kiosk only.** The message core must already run with its web screen
  (`appliance-core --web-port 4101 --web-root DIR`; the core's installer). The kiosk installer
  reads the port and the web root from the running core's own command line, puts gale-web's
  `dist/` in that web root, and changes nothing else of the core's. It never starts or stops
  the core, ale-scan or anything of the scanner's, and never needs gale-term. It restarts the
  core once in one case only (*A 404 from the core*, below). The
  core is the unit's main process, or that process's one direct child named appliance-core
  (`scripts/install_core.sh`'s launcher runs it as its child); a grandchild, two such children
  or another program is refused.
- **tty1, and never a blank one.** The installer starts the kiosk first and checks it:
  chromium running as gale-kiosk, and no chromium or cage process listening on TCP (read with
  sudo). Then the screen must load: GET / on the core's web port answers 200 with this build's
  `index.html`, byte for byte, and a chromium process of gale-kiosk's holds an established
  connection to the port. Only then, when gale-term's tty1 getty drop-in is there
  (`/etc/systemd/system/getty@tty1.service.d/gale-term.conf`, from
  `scripts/install_gale_term.sh`), does it move the drop-in into
  `/var/backups/gale-kiosk/<UTC>/MOVED-gale-term.conf` (not deleted), disable getty@tty1, say
  so, and enable the kiosk. Any failure from the start on rolls back: the kiosk is stopped and
  not enabled, the drop-in is put back, and getty@tty1 is enabled and started again.
  gale-term's own files stay; they come out later, after a gap check. An active autovt@tty1 is
  gale-term's getty too when systemd resolves it to `getty@tty1.service` with that drop-in
  (`getty@.service` declares `Alias=autovt@.service`; on Gangleri both names are one unit), so
  disabling and restarting getty@tty1 act on it. Anything else holding the
  VT (a process with it as its terminal, an active getty or autovt, another unit's `TTYPath`,
  a logind session) is refused, and so is any check or systemctl or loginctl call that fails.
  `--vt N` picks another VT.
- **An update over a running kiosk.** The running kiosk's own processes on tty1 are not
  holders. They are those of the kiosk user (by uid) in its own user manager (chromium's
  `app-*.scope`, the manager's `init.scope` with its `(sd-pam)`) or in a logind session whose
  Service is `gale-kiosk` on that VT. On Gangleri, cage and its children sit in the session
  scope, and chromium in its own app scope, outside `gale-kiosk.service`'s cgroup. Any other
  process still holds the VT. When the kiosk runs at pre-flight, a failure rolls back to it:
  the previous unit files, launcher, helper, wait page and gale-web build are put back (this
  run's build kept as `<web root>.failed-<UTC>`), and the previous kiosk is restarted and stays
  enabled. Only when it does not come back is getty@tty1 enabled and started, so tty1 is never
  left with neither.
- **A 404 from the core.** appliance-core settles its web root once, when it starts (core
  0fb6c5b; phoenix_nest_mars#3 ask 17). A web root this installer made after the core started
  is not served until the core is restarted, so GET / answers 404. When the web root was
  missing or empty as the run began, the installer asks GET / once gale-web is in it, before
  the kiosk or the VT is touched. On a 404 it says so, restarts appliance-core once
  (`systemctl restart appliance-core.service`), waits for the port to answer (up to
  `GALE_KIOSK_START_WAIT_S`, default 120 s), and fails with tty1 untouched if it still answers
  404. The run says whether it restarted the core, and why. Any other 404 (a web root that held
  gale-web as the run began, or a 404 after that one restart) fails the run, which rolls back
  and names the fix: restart appliance-core once (`sudo systemctl restart
  appliance-core.service`), then run the installer again. `scripts/install_gale_kiosk.sh`, the
  block that sets `CORE_RESTARTED`, and the 404 case of the screen check.
- **After the install** the kiosk restarts chromium at most 5 times in 120 s. Past that
  systemd gives up on it, and `gale-kiosk-fallback.service` starts the VT's getty: a login
  prompt, not a blank screen. A requested stop or restart never starts the getty; see *Stop,
  restart and the fallback* below.
- **apt restarts nothing.** It runs `apt-get install --no-upgrade cage chromium
  libpam-systemd` with `NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1`, so needrestart only lists
  and the core and the scanner keep running. A simulation with the same flags comes first:
  any removal, or any upgrade of an installed package outside those three, is refused before
  anything changes.
- **The web root** (from the core's `--web-root`, default `/opt/gale/web`) must be two or more
  levels under `/opt`, in letters, digits and `. _ -`, and hold nothing but an earlier
  gale-web build. The installer marks each build with `.gale-web-build`. A web root that is
  not there yet is made, with any missing directory above it under `/opt`: root's, mode 755.
- **chromium** comes from Mint's apt on Gangleri. The installer refuses a candidate that is
  not a `linuxmint` version from `packages.linuxmint.com`, and refuses a snap stub (Ubuntu
  noble's `chromium-browser` is one: `2:1snap1-0ubuntu2`, measured with `apt-cache madison`
  on munin). Mint's chromium is updated by Mint's archive, not Ubuntu's security updates.
- **gale-kiosk**, the kiosk's own system user: made with `useradd --system`, no shell, no
  home, in no group but its own (an existing one in any other group is refused). Its uid is
  the host's to allocate and is read back.
- `/opt/gale/kiosk/INSTALLED` records the install: its commit, its backup directory, and
  where gale-term's drop-in went (kept across a reinstall).
- `--uninstall` stops and disables the kiosk; when that fails it refuses, removing nothing and
  starting no getty. Otherwise it removes the kiosk's units, PAM file and policy (backed up),
  puts gale-term's drop-in back from the backup the install recorded, and enables and starts
  getty@tty1 again.
- The host's login shell must be bash: the commands the installer sends are quoted for it.
- **gale-term's installer refuses a kiosk host.** `scripts/install_gale_term.sh` is frozen.
  Every mode of it (an install, `--remove-core`, `--uninstall`) refuses, changing nothing, on
  a host where `/etc/systemd/system/gale-kiosk.service` is there, or where appliance-core's
  unit was written by `scripts/install_core.sh`. Its `--uninstall` would otherwise stop the
  core and remove its unit, and restart getty@tty1, which stops the kiosk. To give tty1 back
  to gale-term's getty, use `scripts/install_gale_kiosk.sh HOST --uninstall`.

## The pieces

| File on Gangleri | From | What |
|---|---|---|
| `/etc/systemd/system/gale-kiosk.service` | written by the installer | `User=gale-kiosk`, `PAMName=gale-kiosk`, `TTYPath=/dev/tty1`, `Restart=always`, at most 5 starts in 120 s, `KillMode=mixed`, `OnFailure=gale-kiosk-fallback.service`. It wants `gale-kiosk-state.service`. Its `ExecStartPre` steps check cage, chromium, gale-web's page and the wait page's `wait.html` and `wait.js`, then stop getty@tty1 and autovt@tty1; it does not wait for the core (the wait page, below). `ExecStopPost` records each stop. `GALE_KIOSK_STOP_S=5` and `TimeoutStopSec=25`, derived from it: the launcher's stop takes at most 3 x 5 + 2 s. No `Condition` and no `Conflicts=` (below) |
| `/etc/systemd/system/gale-kiosk-state.service` | written by the installer | as the station user: `gale-kiosk-vt state`, the wait page's reason in `/run/gale-kiosk/state.js`. `PartOf=gale-kiosk.service` |
| `/etc/systemd/system/gale-kiosk-fallback.service` | written by the installer | `gale-kiosk-vt fallback 1`, no start limit of its own |
| `/opt/gale/kiosk/gale-kiosk-launch` | `apps/gale-web/kiosk/` | `cage -s -d --` the chromium binary `/usr/lib/chromium/chromium` (never Mint's wrapper script, which adds flags from the environment) with the spec's flags, `--ozone-platform=wayland`, and no outward calls (`--disable-component-update --no-pings`). cage runs as its child; on SIGTERM it ends chromium, then cage, then SIGKILL, and exits 0. It always opens the wait page, which opens gale-web. Before cage starts, and before it exits, it ends any chromium of its own still on the kiosk's profile |
| `/opt/gale/kiosk/gale-kiosk-walk-relay` | `apps/gale-web/kiosk/` | the walk's relay: cage runs it in chromium's place when the walk drop-in is there. It runs chromium with `--remote-debugging-pipe` and serves that pipe on `/run/gale-kiosk-walk/walk.sock` (below, *The walk's pipe*) |
| `/etc/systemd/system/gale-kiosk.service.d/walk.conf` | `apps/gale-web/kiosk/gale-kiosk-walk.conf`, with the station user as the walk account | `RuntimeDirectory=gale-kiosk-walk`, mode 0750, group gale-kiosk; `GALE_KIOSK_WALK_USER`; checks the relay is there. The station user is in group gale-kiosk |
| `/opt/gale/kiosk/wait.html`, `wait.js`, `wait.css` | `apps/gale-web/kiosk/` | the wait page (below) |
| `/opt/gale/kiosk/gale-kiosk-vt` | `apps/gale-web/kiosk/` | `state`: writes the wait page's reason. `stopped`: records whether a stop was asked for. `fallback N`: gives ttyN its getty when systemd has given up on the kiosk. `wait` (the unit no longer uses it): holds until 127.0.0.1:4101 answers; switches no VT |
| `/etc/pam.d/gale-kiosk` | `apps/gale-web/kiosk/gale-kiosk.pam` | account and session stacks with `pam_systemd`, so logind registers the session on tty1 and hands cage the seat |
| `/etc/chromium/policies/managed/gale-kiosk.json` | `apps/gale-web/kiosk/gale-kiosk-policy.json` | `DeveloperToolsAvailability` 1 and `RemoteDebuggingAllowed` true, which the walk's pipe needs (below); `URLBlocklist` `*` and `devtools://*` with `URLAllowlist` `127.0.0.1:4101` and the wait page's four local files, downloads and printing off. Mint's chromium reads `/etc/chromium/policies` (read from the binary's strings) |
| the core's web root | `apps/gale-web/dist`, built from HEAD | gale-web; the one before kept as `<web root>.prev-<UTC>` |

**No DevTools port.** The launcher's own command carries no `--remote-debugging-*` flag, and it
refuses to start if one appears. With the walk drop-in, the relay adds the one pipe flag itself;
the pipe is a pair of file descriptors, never a TCP port. The installer fails when any chromium or
cage process listens on TCP after the start.

## The walk's pipe

A walk drives the station's own kiosk screen, so the operator watches every key (Alex,
2026-11-29, ROADMAP.md 21:56Z: "Drive the kiosk screen"). The round trip's T3
(`tools/agent_walk.py t3`, through `apps/gale-web/e2e-roundtrip/relay.ts`) and T2's kiosk check
reach it this way (docs/gale-web-walk.md):

- The unit's drop-in sets `GALE_KIOSK_WALK_USER`. The launcher then has cage run
  `gale-kiosk-walk-relay`, which runs chromium with `--remote-debugging-pipe` on its fds 3 and 4.
- The relay serves that pipe on `/run/gale-kiosk-walk/walk.sock`, mode 0660, group gale-kiosk, in
  a directory of mode 0750. The walk account (the station user: mint on Gangleri, rayven on Har)
  is in group gale-kiosk, which owns nothing else it could read. The relay also checks the
  client's uid (SO_PEERCRED): only root and the walk account are served, one walk at a time.
- A client may call only the methods a walk needs: `Target.getTargets`, `attachToTarget` and
  `detachFromTarget`, `Page.enable` and `navigate`, `Runtime.enable` and `evaluate`,
  `Network.enable` and `Input.dispatchKeyEvent`. No new tab, no emulation, no added script.
- When the walk goes, or its connection drops, the relay sends a key up for every key it left down
  and detaches every session it attached, so the kiosk takes the operator's keys again at once.
  `agent_walk.py t3` brings each kiosk home before the round trip and again in its RESTORE: MAIN, in
  the Operate layer, no question open (Escape, F10 and F8 only).
- A call chromium leaves unanswered for 8 s (`GALE_KIOSK_WALK_ANSWER_S`) is answered by the relay itself,
  with why: "no display output is connected" when every `/sys/class/drm` connector reads disconnected,
  else "chromium is busy or hung". So a walk never hangs. Measured on Gangleri, 2026-11-30: with no display
  connected, cage and chromium spin in a Wayland loop, chromium draws no window and starts no renderer, and
  it never reads its pipe; the walk then gets that reason, not a bare timeout.
- The walk forwards the socket over its own ssh (`-L local.sock:/run/gale-kiosk-walk/walk.sock`).
  No TCP port is opened on the station.

**The policy, measured on Har (2026-11-29, Mint's chromium, headless, as the station user):**
- `RemoteDebuggingAllowed` false: the pipe never answers.
- `RemoteDebuggingAllowed` true with `DeveloperToolsAvailability` 2: chromium logs "DevTools
  remote debugging is disallowed by the system admin", `Target.getTargets` answers, and attaching
  to the page is refused ("Not allowed").
- `RemoteDebuggingAllowed` true with `DeveloperToolsAvailability` 1: the pipe works. A navigation
  to `devtools://devtools/bundled/inspector.html` answers `net::ERR_BLOCKED_BY_ADMINISTRATOR`
  under `URLBlocklist` `*`; the policy names `devtools://*` as well.

So the policy has no separate switch for the DevTools window: the pipe needs
`DeveloperToolsAvailability` 1.

**The DevTools shortcuts, measured through the relay (2026-11-29):** F12 three times (gale-web's
theme key; it came back to the same theme), then Ctrl+Shift+I, Ctrl+Shift+J and Ctrl+Shift+C on the
kiosk page. `Target.getTargets` showed one page, and no DevTools target, before and after each, on
Gangleri and on Har. But on Gangleri, after Ctrl+Shift+I alone, the page took no key at all (a
keydown listener saw none) until `gale-kiosk` was restarted; it still said it had the focus.
Inference: a blocked DevTools window took the keyboard. F12 does not do this: gale-web takes F12
and prevents the browser's default. Ctrl+Shift+I, J and C passed through gale-web's key handler.
**Not measured:** the same keys pressed on the physical keyboard at the screen.

**The fix:** gale-web drops the browser's DevTools, inspector and view-source shortcuts before any
handler of its own sees them: Ctrl+Shift+I, J, C, K and M, and Ctrl+U, with Meta in Ctrl's place
too, read by key and by physical key (`apps/gale-web/src/keys.ts`, `installDevtoolsGuard`, a
capture-phase listener installed by `App.tsx`; tested in `src/devtools-guard.test.ts`). F12 stays
the theme key.

`cage -s` keeps VT switching (Ctrl+Alt+F-keys) for maintenance.

## First start at boot, and the boot target

- **The getty stop ignores SIGHUP.** Stopping `getty@ttyN` hangs up the tty, and the hangup reaches
  the process that holds it as its terminal: the unit's own `ExecStartPre` (`StandardInput=tty-fail`).
  The first start at boot died with SIGHUP and only `Restart=always` brought it up 5 s later. The
  stop now runs as `sh -c 'trap "" HUP; exec systemctl stop getty@ttyN autovt@ttyN'`, so the start
  goes on (Application layer; found on Har, 2026-11-29).
- **`multi-user.target` is the boot target.** On a stock desktop (Mint) the default is
  `graphical.target`, which puts lightdm in front of the kiosk. The installer sets
  `multi-user.target`, records the earlier default (`prev_default=` in `/opt/gale/kiosk/INSTALLED`),
  and `--uninstall` puts it back. A host already on `multi-user.target` is left alone.

## Stop, restart and the fallback

On 2026-11-26 on Gangleri, `systemctl restart gale-kiosk.service` left tty1 on a login prompt.
cage dumped core (SIGABRT) when stopped, and systemd counted the stop as a failure. The old
fallback (`OnFailure=`) started getty@tty1, and the getty's `Conflicts=` with the kiosk
cancelled the restart's start. A plain `systemctl start gale-kiosk` brought it back.

**Measured** on munin's systemd 255, the version on Gangleri (Mint 22.3), with transient
units (`scripts/test_kiosk_unit_systemd.sh`):
- A crash loop that reaches the start limit fails with the last crash's result (for example
  `exit-code`), not `start-limit-hit`.
- `OnFailure=` runs on every failure, auto-restarts included. With its default start limit,
  the fallback unit was itself refused at the give-up, the one run that mattered.
- A manual start that the start limit refuses runs no `OnFailure=`. Under `Conflicts=`, that
  start's transaction has still stopped the getty, so tty1 was left blank.

The design, then:
- **The kiosk stops the getty itself**, in its last `ExecStartPre`, after its checks. A start
  that never runs (refused by the limit) stops nothing. While the core is down the kiosk shows
  the wait page (below). The getty is started only by the fallback (the
  kiosk is failed), the installer's rollback and `--uninstall` (the kiosk is stopped first),
  so the reverse direction of `Conflicts=` is not needed.
- **Each stop is recorded** (`ExecStopPost=-+gale-kiosk-vt stopped`, to
  `/run/gale-kiosk.last-stop`). It records `asked` when the kiosk has a stop or restart job
  running then, else `unasked`. systemd keeps the job installed until the unit is inactive
  or failed, which is after `ExecStopPost`. A crash has no job, and a failed start has a
  start job: an auto-restart's restart job has become a start by then. **Measured** in
  `ExecStopPost` on systemd 255: `restart` for a requested restart, `stop` for a stop, none
  for a crash, `start` for a failed `ExecStartPre`.
- **The fallback decides from settled state** (`gale-kiosk-vt fallback 1`). It starts
  getty@tty1 only when the kiosk is failed, has no job, and either its result is
  `start-limit-hit` or its last stop was `unasked`. A requested stop is `asked`, even when
  cage died on SIGTERM, so it is left alone. In a requested restart the kiosk has a job, or
  is running again. A crash being restarted is `activating`. A crash loop past the limit is
  failed, with no job, last stopped `unasked`: the getty comes up. Every input is settled
  before systemd runs `OnFailure=`, so no timing decides it. A missing record counts as
  `unasked`, so tty1 is never blank. The fallback unit has `StartLimitIntervalSec=0`.
- **The launcher stops cage cleanly**, but nothing depends on it. With `KillMode=mixed`,
  only the launcher gets SIGTERM. It ends chromium (cage ends when its app does), then cage,
  then SIGKILL, and exits 0, so a requested stop is `success` whatever cage does. When cage
  ends by itself, the launcher fails and `Restart=always` starts it again.
- **No `Condition`.** A missing cage, chromium or page fails an `ExecStartPre`, so the unit
  ends in the start limit and the getty. A skipped unit would leave tty1 blank.

What a requested stop leaves: `systemctl stop gale-kiosk` leaves tty1 without the kiosk and
without a getty, as asked. `systemctl start getty@tty1` gives it a login prompt.

## The wait page

The core stops whenever Gangleri's store fails, and it stays stopped until the store is back.
The kiosk must not leave tty1 blank meanwhile, and must not burn its start limit waiting.

- **Chromium always opens `/opt/gale/kiosk/wait.html`.** That is a local file, never served
  by the core, and it reaches nothing but the core's port, 127.0.0.1:4101. There is no probe
  in the launcher, so no race between a probe and the core.
- **The page says plainly "The message core is not answering."** It adds the reason when
  one is known, says the screen opens by itself, and counts the seconds waited.
- **It polls the core's port every second** (a `no-cors` fetch) and opens gale-web the moment
  the port answers: within a second when the core is already up. This is the same chromium: no
  relaunch, no restart, no start counted. A no-cors fetch cannot read the status, so a 404 or
  503 from the core is shown as the core serves it.
- **The reason comes from `gale-kiosk-state.service`.** It runs as the station user, who can
  read the core's `core.json` (the kiosk user cannot); the installer finds that file beside
  the core's `--config`. Every 2 s it writes `/run/gale-kiosk/state.js` with a fixed sentence
  for core.json's `"core"` state, such as "The data store is not mounted." or "The data store
  is full.". A state not on its list gives no reason. With no state at all (no launcher writes
  core.json: a dev host runs the core from its checkout) the sentence is for systemd's word on
  `appliance-core.service` (`systemctl is-active`: "The core service is not running.", "... failed.",
  "... is starting.", "... is running, but its screen does not answer yet."). Nothing else of core.json is used: its
  `"why"` names paths and the station's call. The page reloads that file every 2 s, so the
  reason follows the core's state, and it sets the reason as text, never as markup.
- **CSP:** `default-src 'none'; script-src file:; style-src file:; connect-src
  http://127.0.0.1:4101`. There is no inline script or style. 4101 is the one port the
  installer accepts, as gale-web's own CSP does. wait.js opens that URL only, and `state.js`
  carries the reason alone.
- **The unit no longer waits for the core in `ExecStartPre`.** It checks that the wait
  page's `wait.html` and `wait.js` are there (a missing page fails the start, which ends in
  the start limit and the getty), stops the getty and shows the wait page, so tty1 shows the
  kiosk however long the core is down. The installer requires `gale-kiosk-state.service`
  active after the start. The start limit, the fallback, the stop record and what a stop leaves are as
  above.

**Measured** on munin with Playwright's chromium (Chrome for Testing 159; Gangleri's Mint
chromium is 158), without the managed policy, which needs root:
- A file:// page's `no-cors` fetch to 127.0.0.1 fails while nothing listens and succeeds
  when it does.
- A `<script>` from file:// with a query string reloads under that CSP, and no violation is
  logged.
- `location.replace` from the file:// page to http://127.0.0.1 opens it.

**Also measured:** chromium moves itself into a systemd scope of its own
(`app-org.chromium.Chromium-PID.scope`), out of the unit's cgroup, where the unit's stop does
not reach it. The launcher therefore ends any process of its own user still running with the
kiosk's profile before it exits, on a stop and on cage's own end alike, and once more before
it starts cage (a SIGKILLed or crashed launcher's). Otherwise a chromium left on the profile
would take the next start's window into itself.

**When the core stops after gale-web has loaded,** gale-web stays on screen with its own link
state: the status line's `st-core` counter reads `CORE DOWN`, in red. On the stub at the
spec's minimum 1280x720, measured 2026-11-26, that counter is not visible. It is the last of
17 status-line items, at x = 2603 px of a 2710 px line, which the frame cuts at 1280 px
(`overflow-x: hidden`). The rest of the screen keeps its last state (an incoming call, the
received list) with nothing saying the core is gone.

## Who can type a trusted key

A protected confirm takes only a keyboard `y` with `isTrusted` true (spec section 4;
`apps/gale-web/README.md`, Trusted keys). **A key typed into the compositor is a trusted key.**
Measured on munin (`scripts/test_kiosk_local.sh`): `wtype`, a client of cage's
virtual-keyboard protocol, typed F8, F4, X, then `y` into the kiosk. The protected "mark all
done" took the `y`, and the core then had nothing pending. cage (wlroots) offers that protocol
to any client of its Wayland socket, and screen capture (`grim`) as well.

**So the boundary is the user that owns the Wayland socket.** That is gale-kiosk, and, with the
walk drop-in, the walk account too: a key it sends through the walk's pipe is a trusted key, by
design (*The walk's pipe*, above). Otherwise it is gale-kiosk alone: the
socket is in its runtime directory `/run/user/UID`, which logind makes mode 700 and its own,
and no other user's program can open it. The core and the scanner run as the station user,
a different user in no shared group. Root can always type. A program that runs as
gale-kiosk is inside the boundary; nothing runs as gale-kiosk but cage and chromium. The
core's own ports (4100, 4101) are on loopback and open to every local user, as before: the
kiosk user keeps only the keyboard path apart.

## Tests

Both run on munin and reach no host.

**`scripts/test_kiosk_local.sh --core-bin FILE --kiosk-deb FILE`**, the kiosk headless against
the real core. cage 0.1.5 (noble) and Mint's chromium `158.0.8127.88~linuxmint1+mint22.3`
(sha256 `e1e050bf9eed11c92ee572d69d5612523b50afac77c1faac74cf6d69cef774ef`) unpacked, not
installed; cage on wlroots' headless backend with the pixman renderer, 1280x720; chromium
with one test-only flag, `--no-sandbox`, because an unpacked `chrome-sandbox` is not setuid
root. The core is appliance-core 76390b1, a loopback pair of made-up stations, no airtime, no
radio, serving gale-web on 127.0.0.1:4101.
Measured 2026-11-25, under munin's CPU cap: `PASS (26 checks)`.
- The launcher's command and refusals (a wrapper script, a page off loopback), and
  `gale-kiosk-vt wait` both ways, switching no VT unless asked.
- The page opens the core's WebSocket. A fresh core with no call shows the first-start (SETUP)
  screen; a core with a call shows "core up".
- No chromium process listens on TCP, and none carries a remote-debugging flag.
- **The clipboard** (`apps/gale-web/README.md`: "In the kiosk it may not; W5 checks it"):
  `y` on MSG-VIEW puts the message's lines on the system clipboard. `wl-paste` read all 13
  lines back, and the help line took the system path: "copied 13 line(s) of text: Ctrl+V or
  Ctrl+Shift+V pastes them into a field". Ctrl+V pasted them into Compose's To field
  (screenshot; nothing sent).
- The trusted key, above.

**`scripts/test_install_gale_kiosk.sh`**, the installer against a Mint-like root on munin
(`--local --root DIR`): gale-term's drop-in in place, the core's command line given, and
stand-ins for systemctl, loginctl, apt-get, apt-cache, useradd, getent, id, pgrep, ss,
journalctl and dpkg-query that log every call. The installer runs `--local` with systemctl
steps only when every one of those resolves to a stand-in, so munin's own systemctl is never
run. Measured 2026-11-26: `PASS (275 checks)`.
- Refusals that write nothing: a held VT (munin's own desktop session on tty2, its holders
  named by program name only); an active autovt@tty1 that is a unit of its own without
  gale-term's drop-in; no core, or a core that is neither the unit's main process nor its one
  direct child (real process trees on munin: a grandchild, another program, two cores, no
  main process); no
  `--web-port`, or another port; nine bad web roots (`/`, `/opt`, `/opt/gale`, `/usr/...`,
  `/etc/...`, `/srv/...`, `/home/...`, a `%`, a `..`) and one holding other files; the three
  chromium cases; apt wanting to upgrade libc6 or remove a package; a gale-kiosk user with a
  shell or in another group; a unit whose `TTYPath` cannot be read.
- Accepted: the core as the unit's main process and as the launcher's direct child, with the
  port and web root read from the child and not from the launcher's own arguments; autovt@tty1
  as another name of gale-term's getty, through a dry run, an install that disables
  getty@tty1, and a rollback that starts it again; a missing web root, made mode 755 with the
  directories above it.
- The install: apt simulated, then run with `NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1
  --no-upgrade`; the kiosk started before getty@tty1 is disabled; listeners read after the
  start; no start, stop or restart of the core, ale-scan or gale-term's unit; the drop-in
  moved aside with its bytes kept; the unit's lines, start limit and fallback.
- Rollback, each leaving gale-term's drop-in in place, getty@tty1 started, and the kiosk
  stopped and not enabled: chromium never starts; a chromium TCP listener; the kiosk's start
  fails; disabling getty@tty1 fails; and a failed reinstall, which gets its getty back too.
- Uninstall: a failed stop is refused with the unit kept and no getty started; otherwise the
  drop-in comes back from this install's own backup, not a newer decoy one.
- The screen check, against real HTTP servers on munin: this build's page, another page, and
  a 404. Each failure rolls back. The 404 names the core's start-time web root and the fix,
  and nothing restarts the core. A chromium connection that is missing, or not
  gale-kiosk's, rolls back too.
- The unit's lines: the `ExecStartPre` order, ending with the getty stop; `KillMode=mixed`;
  the `ExecStopPost` record; no `Condition` and no `Conflicts=`; the fallback with no start
  limit.
- `gale-kiosk-vt fallback` against a stand-in systemctl, in 14 states: it gives the getty
  only for a give-up. `stopped` records `asked` for a stop or restart job, and `unasked`
  for a start job or none.
- The launcher against a stand-in cage: a stop ends chromium, then cage, and exits 0, even
  when cage aborts (status 134) or ignores SIGTERM (SIGKILL); nothing is left. A crash, and
  cage ending by itself with status 0, fail it.
- The launcher ends a chromium left on its profile outside cage's tree, on a stop, on a
  crash, and at the start before cage: SIGKILL when it is deaf to SIGTERM. Another profile's
  process and a sibling `.../profile2` are left alone. The worst stop (cage and a stray both
  deaf) stays within 3 x GALE_KIOSK_STOP_S + 2 s.
- The page: always the wait page, and the launcher has no probe; a wait page that is not a
  local .html file is refused.
- The unit: `TimeoutStopSec` covers 3 x `GALE_KIOSK_STOP_S` + 2 s; the wait page's files are
  checked before the getty stops. A `gale-kiosk-state.service` that does not come up rolls the
  install back.
- `gale-kiosk-vt state`: the sentence for each of 14 core.json states; no reason for an
  unknown state; with an unreadable file or none, the sentence for the core's unit
  (stand-in systemctl); nothing of `"why"`; the URL refused unless it is
  loopback.
- The wait page's files: the one CSP, no inline script, style or handler, no URL but
  127.0.0.1, the reason set as text. The policy allows the page's files and nothing else new.
- The installed state unit (as the station user, `PartOf=`, core.json beside `--config`) and
  the page's files; the unit's `ExecStartPre` without the core wait.

**`scripts/test_kiosk_unit_systemd.sh`**, the unit's stop, restart and fallback under real
systemd: munin's user manager, transient kiosk units shaped as installed, the real launcher
and `gale-kiosk-vt`, stand-ins for cage (dies by a signal on SIGTERM), chromium and the getty.
Measured 2026-11-26, under munin's CPU cap: `PASS (50 checks)`.
- The old unit reproduces Gangleri's race: restart, the getty up, the kiosk down.
- The new unit: a restart, and two more in a row, bring the kiosk back with a new main
  process. The stop is clean, no fallback runs, and the getty stays down. A crash restarts it.
  A stop leaves it stopped with no getty.
- A cage that dies on SIGTERM as the main process, with the new fallback: the restart still
  comes back, and a stop is recorded `asked`. The fallback runs both times and leaves the
  getty alone.
- The wait page with a real browser (Playwright's chromium, headless, behind a stand-in
  cage), the real launcher and `gale-kiosk-vt state`, and a stand-in core:
  - With the core down, the kiosk opens the wait page and shows the reason, following
    core.json from "not mounted" to "full".
  - It stays up for 25 s and more: no restart, no fallback, the getty down.
  - Nothing of `"why"` reaches the page, and no CSP violation is logged.
  - When the core starts, the same chromium opens its page within the second. When it goes
    again, the kiosk stays. With the core up before a restart, the wait page opens it within
    seconds.
  - On a stop, nothing is left on the kiosk's profile.
  - The kiosk's output goes to a file: the journal was measured to drop chromium's console
    lines after the first.
- A kiosk whose wait page is missing fails its start until systemd gives up, and the fallback
  gives the getty.
- A kiosk that cannot start: `OnFailure=` runs on every failure, and the fallback leaves the
  getty alone until systemd gives up (result `exit-code`), then starts it. A manual start
  the limit then refuses leaves the getty up. With `Conflicts=` instead, the same refused
  start stops the getty: tty1 blank, reproduced.

## What only Gangleri can show

- The managed policy with the wait page: that `URLBlocklist` `*` lets the four allowed
  file:// URLs through in Mint's chromium, so the page loads, its script and style apply, and
  `state.js` reloads.
- Whether chromium, as gale-kiosk under cage, moves itself into a scope of gale-kiosk's user
  manager, as it does on munin. The launcher ends it either way.

- The first real start: logind and the PAM session on tty1, cage taking the seat on the
  OptiPlex's Intel graphics, chromium's GPU path and setuid sandbox, the screen at the
  panel's resolution (the spec's minimum is 1280x720).
- The managed policy in effect: DevTools not opening on Ctrl+Shift+I, and no page but the
  core's.
- Ctrl+Alt+F-keys out of the kiosk and back, with the real keyboard.
- Whether the real cage still aborts on a stop once the launcher ends chromium first
  (`journalctl -u gale-kiosk` says "stopped (cage's status N)"). The unit does not depend on
  it: the stop is recorded as asked, and the fallback leaves the getty alone either way.
- The clipboard on Gangleri's own session, if wanted. The headless result above is the same
  code path.
- The core's own install with `--web-port 4101 --web-root /opt/gale/web` (the core's
  installer). Without it the kiosk installer refuses.
