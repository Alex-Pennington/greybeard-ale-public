# Building a station terminal from scratch: voror

This is the procedure for building a MARS station terminal on a bare PC, rehearsed on Alex's
Dell OptiPlex 5070 "voror". It is what a member does to build a station. The finished
terminal does what Gangleri does today: the RSP2 receiver, the scanner decoding on munin's
ale-engine, gale-term on the console with the message core, the GPS PPS clock check, WWV clock
sync, and the data store on a private Ethernet link.

**The terminal stays receive only.** Nothing in this procedure keys a transmitter, installs
gale-tx, or enables transmit. Moving transmit to this terminal is a separate step that waits for
Alex's word (section 7).

Steps that reach into our own network carry a **Needs the estate network** note. A member
without that network has to provide each of those pieces another way. Section 9 sums them up.

Commands marked "at the console" are typed on voror itself. `scripts/...` paths are this repo.
`STATION_USER` is the login the member creates at install. Gangleri's is `mint`, uid 1000.

## 0. Before you start

- **voror.** Dell OptiPlex 5070. Its NVMe (`KBG40ZNS256G NVMe TOSHIBA 256GB`, serial
  `69SPC2EDPQEN`) takes the system. Alex ruled that nothing on voror is saved.
- **The data store drive.** WD Black WD2003FZEX, 2 TB, serial `WD-WMC6N0J48614`, moving from USB
  to internal SATA:
  - The 5070 must be the SFF or tower model with a free 3.5" bay. **Not confirmed.** SATA
    ports ata3 and ata4 are free.
  - A 3.5" 7200 rpm drive needs a SATA power lead as well as the data cable.
  - Fit it **after** the install in step 1, so the installer never offers it as a target.
- **Radio and clock.** Gangleri's RSP2 (USB `1df7:3010`) and the Arduino UNO R4 Minima GPS
  PPS board (USB `2341:0069`, firmware `firmware/gps_pps_r4`, `docs/gps-pps.md`). Both move
  from Gangleri at cutover (section 7). The board keeps its firmware, so nothing is flashed.
- **The LAN uplink is `eno1`.** The onboard port is cabled to the station LAN (profile
  `lan-eno1`, DHCP). Wi-Fi stays off, with `gangleri-wifi-fallback` turning it back on when
  `eno1` has no default route. The big brain reaches the store over that LAN, firewalled
  (Finding 11).

  *Superseded 2026-11-26 (Finding 11), kept as written:* **An uplink that is not `eno1`.**
  `eno1`, the onboard port, becomes the private store link (section 5) and carries nothing
  else. The terminal needs another way onto the LAN for WireGuard, munin and updates. Gangleri
  uses a USB Wi-Fi adapter on the estate Wi-Fi (Gangleri `nmcli con show`: one 802-11-wireless
  profile). Which adapter voror uses is open (section 10). **For now voror uses `eno1` as its
  LAN** (profile `lan-eno1`, Finding 2), and the store link waits.

## 1. Install

A member boots from an installer-only stick, preferably a plain stick written from the Mint
ISO (section 11, Finding 1), checks the boot menu, and uses the live session's normal "Install
Linux Mint" to put Mint 22.3 onto the NVMe.

**This rehearsal's route.** voror is installed from Gangleri's Ventoy stick, with Gangleri shut
down. `ventoy/ventoy.json` stays as it is. At Ventoy's persistence prompt, choose no
persistence before its 5 s countdown runs out, and Install from the bare live session. That
is how the rehearsal installed voror. Booted with its persistence, the stick brings voror up
as Gangleri, with its WireGuard identity on 10.77.77.23 (Finding 1).

*Superseded 2026-11-25 (the rehearsal did not rename it; Finding 1), kept as written:* First
`ventoy/ventoy.json` on the stick is renamed to `ventoy/ventoy.json.off`, so Ventoy no longer
selects the persistence by itself. Then, at Ventoy's menu, choose the Mint ISO without
persistence, and Install.

**After the install, the one step is `sudo station-setup`** (Finding 5). With voror booted
from its installed Mint and the stick plugged in, put it on the machine once, from the stick
that Mint mounted:

    sudo bash /media/<user>/Ventoy/greybeard/station-setup.sh --install

From then on, at the console, the step is always the same:

    sudo station-setup

It walks the member through the stages in order. For each stage it checks the machine first
and says DONE, TODO or BLOCKED, with the reason. It asks before it changes anything, and it
skips what is already done, so running it again is how to carry on.

1. **Become the station.** It runs `become-gangleri.sh` from the stick when its dry run still
   has work to do (Finding 2). This replaces sections 2 and 4 for voror. When the stage is
   done, it shows the station's health.

   *A one-time bootstrap.* `become-gangleri.sh` runs once, on a fresh install. After that the
   station's files belong to the lanes that run them: the scanner, gale-term and the core,
   and the kiosk. Nothing in `station-setup` may put Gangleri's copies back over theirs.
   - **When stage 1 is DONE:** as soon as the identity is present (hostname `gangleri`,
     `/etc/wireguard/wg0.conf`, user `mint`), stick or not. It then shows health only, and
     never calls `become-gangleri.sh`, not even its dry run.
   - **The marker:** `become-gangleri.sh` writes `/var/lib/station-setup/become-done`, with
     the date and the commit, when it finishes.
   - **When it refuses:** when the marker exists, or when that identity is already there,
     it refuses with "this station is already set up; its files now belong to their lanes".
     Gangleri, set up before the marker existed, is protected by the identity test.
   - **The only override:** `--force-rebootstrap`, which is destructive. It puts back every
     file it installs that differs, over the lanes' changes.

   *The decode chain (2026-11-26).* On Alex's go, *"munin should not be in the chain"*, stage
   1's health checks that ale-scan, ale-engine (on 127.0.0.1:7373), ale-lqa, ale-health.timer
   and ale-catchup.timer are enabled and active and that ale-engine-link is not running. It
   never checks munin, and reports the old chain through munin as a note, not a failure.
   This replaces the `ale-engine-link` entry in Finding 5's stage 1 row.

   *tty1 and the gale-web kiosk.* `gale-kiosk.service` in any systemd unit path, or a user
   `gale-kiosk`, means the kiosk owns tty1. Then `become-gangleri.sh` does not install
   gale-term's `getty@tty1` drop-in, and says "tty1 belongs to the gale-web kiosk; left
   alone". Stage 1's health then reports `gale-kiosk.service` instead of gale-term on tty1.
   Neither script ever starts, stops, enables or disables `getty@tty1` or the kiosk. The
   health also says, read only, whether appliance-core's `--db-dir` is on the store
   (`greybeard-ale/<host>/core`).
2. **The data store.** It runs `store-first-run.sh` (section 5 step 1).
3. **The store share to the big brain**: the store over the station LAN, exported to
   `BIG_BRAIN_ADDRS` only, and firewalled to them (Finding 11).

   *Superseded 2026-11-26 (Finding 11), kept as written:* **The store link on `eno1`** (section
   5 step 2). This stage is BLOCKED while `eno1` is voror's LAN.
4. **The station's folders on the store**: checked only, nothing changed (Finding 6).

*Superseded 2026-11-25 (stage 4 reroutes nothing; Finding 6), kept as written:* 4.
**Buffering bulk data on the store.**

A summary then lists every stage and the one thing to do next. The script never reboots:
when a reboot is due it says so, and running it again after the reboot carries on. It
writes everything to `/var/log/station-setup.log`. `--dry-run` makes every check and prints
every action without changing anything. The stick must carry `greybeard/station-setup.sh`
beside `become-gangleri.sh`, with `store-first-run.sh` and `store/` (a copy of
`docs/station-build-voror/store/`) next to them (`scripts/station_setup.sh:3-48`).

The station user is `mint`, created by stage 1. The user made at install is Alex's own and
stays as it is.

*Superseded 2026-11-25 (one guided script replaces the separate steps; Finding 5), kept as
written:* **After the install, voror becomes Gangleri offline** with `become-gangleri.sh`
from the same stick (Finding 2). That replaces sections 2 and 4 for voror. The station user
is then `mint`, created by the script; the user made at install is Alex's own and stays as
it is.

The stick's persistence `.dat` file is the whole of Gangleri. The install must not touch it.
The installer writes the NVMe only and never writes the stick.

The choices the installer asks for:

- **Disk:** "Erase disk and install Linux Mint", on the 256 GB Toshiba NVMe.
- **Encryption:** none. An encrypted root asks for a passphrase at the console on every boot,
  and the terminal boots unattended. Gangleri boots with no passphrase.
- **Hostname:** `voror`.
- **User:** the station user, with "Log in automatically" off. Any name works. Every script
  takes the login user as the station user.

## 2. Bring-up at the console

On a fresh Mint install, ssh is not there, sudo asks for a password, and ufw is off. Gangleri
had each of these set up by its first-boot script, which a fresh install does not run
(gangleri-linux-install `overlay/usr/local/sbin/gangleri-firstboot:43-199`). Do them by hand,
in this order. The firewall comes before sshd, so sshd never listens where the firewall does
not limit who reaches it.

1. **Updates and the mesh tools.**

       sudo apt-get update
       sudo apt-get install -y --no-install-recommends wireguard-tools ufw

   Needs the internet: the Ubuntu and Mint package mirrors.

2. **Firewall.** Deny incoming, deny routed, and allow ssh on `wg0`, and on the LAN port
   from saga's LAN address alone (`gangleri-firstboot:46-51`; the LAN rule since Alex,
   2026-12-03: *"USE THE LAN"*). `SAGA_LAN_ADDR` is saga's LAN address (`station-setup`'s
   variable block):

       sudo ufw default deny incoming
       sudo ufw default allow outgoing
       sudo ufw default deny routed
       sudo ufw allow in on wg0 to any port 22 proto tcp comment 'ssh from the mesh only'
       sudo ufw allow in on eno1 proto tcp from SAGA_LAN_ADDR to any port 22 comment 'ssh from saga on the LAN (Alex 2026-12-03: use the LAN)'
       sudo ufw --force enable

3. **WireGuard.** Make a new key pair on the new terminal, and give its public half to hub.
   Gangleri's key is never copied to a terminal that runs beside Gangleri. **voror is the
   exception:** it takes Gangleri's place and Gangleri's key, with Gangleri off for good
   (Finding 2). Gangleri's tunnel is a
   NetworkManager profile `wg0` imported from `/etc/wireguard/wg0.conf`, with
   `ipv4.never-default yes` (`gangleri-firstboot:127-138`). Do the same with voror's own file.

   *Superseded 2026-11-25 for voror (voror takes Gangleri's identity; Finding 2), kept as
   written:* Make a new key pair on voror, and give its public half to hub. voror's old
   WireGuard key is not kept, and Gangleri's must never be copied.

   > **Needs the estate network.** hub must add a `[Peer]` for voror's new public key and
   > address. The mesh address, hub's public key and hub's endpoint all come from whoever runs
   > hub. A member without the mesh has no `wg0`, and has to reach the terminal some other way
   > for the steps from section 4 on.

4. **sshd on the mesh and LAN addresses only.** Gangleri's two files are the pattern
   (`gangleri-firstboot:84-103`), with the LAN address added on 2026-12-03 (Alex: *"USE THE
   LAN"*). Replace `WG_ADDR` with voror's mesh address and `LAN_ADDR` with its LAN address:

       # /etc/ssh/sshd_config.d/10-station.conf
       PasswordAuthentication no
       KbdInteractiveAuthentication no
       PermitRootLogin no
       PermitEmptyPasswords no
       AllowUsers STATION_USER
       ListenAddress WG_ADDR
       ListenAddress LAN_ADDR

       # /etc/systemd/system/ssh.socket.d/addresses.conf
       [Socket]
       ListenStream=
       ListenStream=WG_ADDR:22
       FreeBind=yes
       ListenStream=LAN_ADDR:22

   Then `sudo apt-get install -y --no-install-recommends openssh-server`,
   `sudo systemctl daemon-reload` and `sudo systemctl restart ssh.socket`. Check with
   `ss -ltn 'sport = :22'`: port 22 must be bound on `WG_ADDR:22` and `LAN_ADDR:22` and
   nowhere else (`gangleri-firstboot:190-198`). Under socket activation `ListenStream` is what
   binds; `ListenAddress` is kept beside it, as on Gangleri.

5. **Keys that may log in.** In `~/.ssh/authorized_keys`, saga's public key, limited to
   saga's mesh and LAN addresses: `from="10.77.77.2,SAGA_LAN_ADDR" <saga's ed25519 public key>`
   (`gangleri-firstboot:112`). munin's key as well, because gale-term is installed from munin
   (`docs/terminal-plan.md:333`).

   > **Needs the estate network.** saga's and munin's public keys come from saga and munin.

6. **sudo without a password, for the station user.** The scanner starts and stops
   `sdrplay.service` with `sudo -n` (`scripts/ale_scan_gangleri.sh:52-66`), and every installer
   in section 4 checks `sudo -n` first (`scripts/install_gale_term.sh:285-287`). Gangleri has
   this only because the live session grants it: `/etc/sudoers.d/casper` holds
   `mint  ALL=(ALL) NOPASSWD: ALL`. Give the station user the same, with `sudo visudo -f
   /etc/sudoers.d/90-station`:

       STATION_USER  ALL=(ALL) NOPASSWD: ALL

   A narrower grant is open (section 10).

## 3. Before the software: what has to be in place

- Steps 1 to 6 of section 2 are done, and saga reaches the station user over `wg0`.
- voror's uplink is up and has a default route (section 0).
- The RSP2 and the GPS board are on voror's USB, or will be at cutover. Every step in
  section 4 runs without them. The gps unit restarts until the board is plugged in, and the
  scanner is installed last.

## 4. Station software

Run from saga, in a greybeard-ale checkout:

    scripts/station_build_voror.sh --host STATION_USER@WG_ADDR --munin-addr MUNIN_ADDR \
      [--plan ~/greybeard-ale/local/<plan or net schedule>]

The script runs the steps below in order (`--only STEP,...` runs some of them). Each step is
idempotent, and the script never enables `sdrplay.service` and never installs gale-tx
(`scripts/station_build_voror.sh:3-49`). Before anything else it refuses a host that is
Gangleri, or that carries 10.77.77.23 on `wg0`.

| Step | What it puts on the terminal | Where it comes from | Kind |
|---|---|---|---|
| packages | `openssh-server wireguard-tools ufw rsync smartmontools build-essential cmake git python3-numpy python3-scipy soapysdr-tools libsoapysdr-dev python3-soapysdr`, as Gangleri's first boot installed them (`gangleri-firstboot:180,204-209`), plus `libusb-1.0-0`, `dnsmasq-base`, `nfs-kernel-server` and `parted` | Ubuntu noble and Mint archives | internet |
| system | `/etc/sysctl.d/90-sdrplay-min-free.conf` (`vm.min_free_kbytes = 262144`) and `/etc/tmpfiles.d/usbfs-memory.conf` (`usbfs_memory_mb` 0), the RSP2's two kernel settings. Both are copied from saga's `/etc`, as Gangleri's were (gangleri-linux-install `stage-overlay.sh:172-175`). Also `/etc/udev/rules.d/66-sdrplay.rules`, linger for the station user, and the station user in `dialout` | saga's `/etc`. The udev rule is SDRplay's | estate (saga) |
| sdrplay | SDRplay API 3.15.2: `/usr/local/lib/libsdrplay_api.so.3.15` with its links, `/usr/local/include/sdrplay_api*.h`, `/opt/sdrplay_api/sdrplay_apiService`, and `sdrplay.service` left disabled. The installer is extracted with `--noexec` and checked by sha256, and the files are placed by hand. `install_lib.sh` is never run (gangleri-linux-install `scripts/gangleri-radio-install.sh:14-18,119-163`) | SDRplay's installer `SDRplay_RSP_API-Linux-3.15.2.run`, from SDRplay [5]. Not ours to redistribute (`docs/terminal-plan.md:35`, `:362-372`). The script takes saga's private copy | vendor download (internet), held privately on saga |
| soapy | SoapySDRPlay3 at tag `soapy-sdrplay3-0.5.3` (`6cc3131`), built and installed in `/usr/local`, and a private build with saga's two-line overload-logging change in `~/soapysdrplay3/plugin-overloadlog` (`gangleri-radio-install.sh:165-187`) | GitHub pothosware/SoapySDRPlay3 [6], through saga's clone (the overload change lives only there) | internet (GitHub). The patch is estate (saga) |
| ale | `~/greybeard-ale`: this checkout's HEAD, `sources/` left out, built there with `-march=native`. `ale-scan` links the SDRplay API when it is installed (`scripts/deploy_gangleri.sh:8-19`). `local/` is never sent (`deploy_gangleri.sh:11`) | this repo [1], from saga | estate (saga). The repo is on GitHub too |
| wwv | `~/wwv-live/m<sha7>/build/wwv_live` at the commit Gangleri runs (Gangleri `~/wwv-live/mbfcf6fa/SOURCE_COMMIT`), and `~/wwv-live/current` linked to it. The scanner looks for that path (`scripts/ale_scan_gangleri.sh:34`). Gangleri's own `wwv-live.service` 24/7 decoder is not installed: it is off while ALE has the radio (gangleri-linux-install `7737909`) | phoenix-wwv [3], from saga's clone `~/phoenix-wwv` | estate (saga). The repo is on GitHub |
| gps | `~/gps-pps/gps_pps.py` from `tools/gps_pps.py`, and user unit `gps-pps` through `scripts/install_gps_unit.sh` (`docs/gps-pps.md:135-153`). The installer stops when the user manager lacks `dialout`: reboot once after the system step | this repo | estate (saga) |
| link | a new key `~/.ssh/ale_engine`, made on the terminal; `Host munin-ale` in `~/.ssh/config` (HostName `--munin-addr`, User rayven, IdentitiesOnly), as on Gangleri; munin's host key, taken from saga's `known_hosts`. It prints the line munin's `authorized_keys` needs: `restrict,port-forwarding,permitopen="127.0.0.1:7373",command="/bin/false" <key>`, the restriction munin gives Gangleri's key, and checks whether munin takes the key | made on the terminal | estate (munin) |
| scan | user units `ale-engine-link` (an `ssh -N -L 127.0.0.1:7373:127.0.0.1:7373 munin-ale` that systemd reopens) and `ale-scan` (`scripts/ale_scan_gangleri.sh PLAN`), through `scripts/install_scan_unit.sh` (`:15-21`). It runs only with `--plan` | this repo; the plan is CUI, out of band | estate (munin) |
*Superseded 2026-11-29 (station build layer, #20: gale-term is frozen and the gale-web kiosk took tty1, `docs/gale-kiosk.md`), the old galeterm row kept as written:* | galeterm | prints the munin command. gale-term on tty1, Codec2 for the Voice view, and with `--core` the message core `appliance-core` as a system unit on 127.0.0.1:4100. They are built and installed from munin by `scripts/install_gale_term.sh <terminal> --core <phoenix_nest_mars checkout> --own-address <address> --no-tx` (`docs/gale-term.md:39-48`). `--no-tx` leaves out gale-tx and m110a_tx_file | gale-term: this repo. The core: phoenix_nest_mars [4], branch `feat/appliance-core`, built on munin. Codec2: Ubuntu noble packages, pinned by sha256 (`install_gale_term.sh:194-204`) | estate (munin). Codec2 is internet |

| galeterm | prints the munin commands. The message core `appliance-core` as a system unit on 127.0.0.1:4100, keeping its data on the store, and the gale-web kiosk on tty1. Built and installed from munin by `scripts/install_core.sh <terminal> --core <phoenix_nest_mars checkout> --own-address <address>` then `scripts/install_gale_kiosk.sh <terminal>`. `scripts/install_gale_term.sh` is frozen and refuses a kiosk host (`docs/gale-kiosk.md:98-103`) | this repo; the core: phoenix_nest_mars [4], built on munin | estate (munin) |

> **Needs the estate network.** saga holds the SDRplay installer, the SoapySDRPlay3 clone with
> its overload change, phoenix-wwv, this repo, and the two kernel settings. munin builds and
> installs gale-term and the message core, runs the ale-engine on 127.0.0.1:7373, and must
> accept the terminal's `ale_engine` key. The scanner reaches munin only through `munin-ale`.
> A member without munin gets no engine: `ale-scan` decodes on the terminal itself while the
> link is down (`scripts/ale_scan_gangleri.sh:15-18`).

**gale-term and the core are receive only here.** The core's only send action is gale-tx
writing a burst WAV into its outbox, and nothing reads, plays or forwards that outbox
(`docs/gale-term.md:91-92`). With `--no-tx` there is no gale-tx on the terminal at all.
`gale_key.py` is installed beside gale-term, and it refuses to key on any host but munin
(`docs/gale-term.md:50-52`).

### What `~/greybeard-ale/local` needs

`local/` starts empty. `deploy_gangleri.sh` never sends it (`:11`), and the scanner makes it
(`ale_scan_gangleri.sh:33`). Make it before the galeterm step, because `install_gale_term.sh
--core` refuses a missing `--dir` (`install_gale_term.sh:322-324`):
`mkdir -p ~/greybeard-ale/local`. These files the member gets out of band, and none of them
ever goes in a repo:

- **The scan plan or net schedule**, and the net plans it names. They carry CUI frequencies
  (`README.md:66-68`, `docs/factory-image.md:385`). They come from the member's MARS
  channel material, through the tools in `README.md:54-63`.
- **The station's own ALE address** (`local/own_address.txt`). `--own-address` writes it
  (`docs/gale-term.md:86-88`), and the core takes its station from it
  (`install_gale_term.sh:63-66`). It is issued with the member's MARS assignment.

`local/appliance.conf` is made by the core's launcher at its first start, from
`appliance.conf.default` (`install_gale_term.sh:569`). Word logs, captures, the WWV clock fix
and the core's database are written by the running services.

## 5. Data store

Do this at the console, after the store drive is fitted (section 0). The files are in
`docs/station-build-voror/store/`, which the ale step put on the terminal under
`~/greybeard-ale`.

1. **The disk and the mount.** Look first, then run it:

       cd ~/greybeard-ale
       scripts/store_first_run.sh --dry-run
       sudo scripts/store_first_run.sh --user STATION_USER

   It finds the disk by serial `WD-WMC6N0J48614` and a size of about 2 TB, and refuses
   anything else: an NVMe device, no match, two matches, or a disk with anything mounted or
   in use as swap, LVM, LUKS or RAID. It shows the model, serial, size and every partition
   with its filesystem, label and UUID, and says what a format erases. **A format erases the
   exFAT volume "Black" (UUID 8AFE-6AA3), which holds `voror-backup-2026-10-12` (21 GB). That
   backup is already verified on uror.** The script formats only after two answers at the
   terminal: `y` to "Erase this disk and make it the station data store? [y/N]", then the
   word `ERASE` (Finding 4). Then it makes ext4 `greybeard-store` and mounts it by UUID at
   `/srv/greybeard-store` through the mount unit, with `noexec`, `nodev` and `nosuid`,
   and it stops if the mount lacks any of them. It lays out
   `jobs/{pending,running,done,failed}`, `results/` and `greybeard-ale/`, owned by the
   station user. It also lays out the station's own folders,
   `greybeard-ale/<host>/{words,scan-log,captures,wwv-runs}` (`<host>` is `gangleri`),
   mode 0750, owned by the station user (Finding 6). A disk that is already the store is not formatted, and a second run changes
   nothing (`scripts/store_first_run.sh:3-51`). `station-setup` runs it as stage 2.

   *Superseded 2026-11-25 (Finding 4), kept as written:* The script formats only after the
   serial is typed back at the terminal.
2. **The share to the big brain, over the LAN.** `station-setup` stage 3 (Finding 11): the
   store exported to each `BIG_BRAIN_ADDRS` address only, NFSv4 over TCP, and ufw letting 2049
   in from them alone on the LAN uplink. The store README's "Sharing over the LAN" has the
   detail.

   *Superseded 2026-11-26 (Finding 11), kept as written:*
   **The private link, DHCP, NFS and the firewall.** Follow
   `docs/station-build-voror/store/README.md` steps 2 to 5. They:
   - turn autoconnect off on every Ethernet profile other than `store-link` that could claim
     `eno1`, found with `nmcli -t -f NAME,TYPE con show`;
   - give `eno1` 10.77.0.1/24 with no gateway and turn forwarding off;
   - serve DHCP on `eno1` only;
   - export `/srv/greybeard-store` to 10.77.0.0/24 with `all_squash` to the station user;
   - open DHCP and NFS on `eno1`, whether ufw was absent, off or already on.

The store needs nothing from the estate network but the station LAN. The big brain's side is
`docs/station-build-voror/store/client/big-brain.md`.

## 6. Checks

On the terminal, as the station user:

    systemctl is-enabled sdrplay.service             # disabled
    ldd ~/greybeard-ale/build/ale-scan | grep sdrplay # => /usr/local/lib/libsdrplay_api.so.3
    SoapySDRUtil --info | grep libsdrPlaySupport      # modules0.8/libsdrPlaySupport.so
    test -x ~/wwv-live/current/build/wwv_live && echo wwv_live ok
    systemctl --user is-active gps-pps ale-engine-link ale-scan
    cat ~/gps-pps/out/status.json                     # replaced once a second
    ss -ltn 'sport = :4100'                           # 127.0.0.1:4100 only (appliance-core)
    systemctl status appliance-core getty@tty1
    test ! -e ~/.local/bin/gale-tx && echo "no gale-tx: receive only"
    ss -ltn 'sport = :22'                             # WG_ADDR:22 and LAN_ADDR:22 only
    sudo ufw status verbose
    findmnt /srv/greybeard-store; sudo exportfs -v
    sysctl net.ipv4.ip_forward                        # 0
    nmcli -f NAME,TYPE,AUTOCONNECT con show

On munin, `ss -tn 'sport = :7373'` shows the terminal's forwarded connection once the
scanner runs.

## 7. Cutover

Gangleri boots only from its stick, so the two machines never run at once. The order:

1. **Gangleri off.** Shut Gangleri down cleanly. In this rehearsal its stick installs voror
   (section 1): the Mint ISO booted with no persistence chosen at Ventoy's prompt. The stick's
   persistence `.dat` file, which is the whole of Gangleri, is not touched. `become-gangleri.sh`
   only reads it, mounted read-only, and it is the way back.
2. **voror up**, through sections 1 to 6. For voror itself: section 1, then
   `sudo station-setup` (Finding 5). Run it again after the reboot it asks for, until its
   summary has nothing left to do.

   *Superseded 2026-11-25 (Finding 5), kept as written:* For voror itself: section 1, then
   `become-gangleri.sh` and a reboot (Finding 2), then section 6.

   *Superseded 2026-11-25 (the rehearsal did not rename `ventoy.json`; Finding 1), the old
   step 1 kept as written:* its stick installs voror (section 1): `ventoy/ventoy.json` renamed
   to `ventoy.json.off`, the Mint ISO booted without persistence.
3. **The radio and clock move.** The RSP2 and the GPS board go from Gangleri to voror. Then
   run the scan step (`--only scan --plan ...`), and check section 6 again.
4. **Receive only.** voror scans, decodes on munin and runs gale-term and the core, with no
   m110a_tx_file and nothing that keys. `become-gangleri.sh` copies gale-tx as Gangleri had
   it; it writes WAV files and keys nothing. It stays that way until Alex says otherwise.

   *Superseded 2026-11-25 for voror (Finding 2 copies gale-tx), kept as written:* with no
   gale-tx and nothing that keys.

**The way back:** voror off first, and kept off, because voror now carries Gangleri's
WireGuard key and address and the two must never run at once. Then the RSP2 and the GPS
board go back on Gangleri, and Gangleri boots from the stick. `ventoy/ventoy.json` was left
as it was, so the stick loads Gangleri's persistence by itself after 5 s (Finding 1).
Gangleri's identity, its tunnel at 10.77.77.23 and its units come back from the untouched
persistence `.dat` file.

*Superseded 2026-11-25 (`ventoy.json` was not renamed, and voror now holds Gangleri's key),
kept as written:* voror off, and the RSP2 and the GPS board back on Gangleri. With
`ventoy.json` renamed, the stick no longer loads Gangleri's persistence by itself: booted as it
is, Gangleri comes up as a bare Mint live session. So do one of these two:

- on another machine, rename `ventoy/ventoy.json.off` on the stick back to
  `ventoy/ventoy.json`, then boot Gangleri from it; or
- boot Gangleri from the stick and pick the persistence entry by hand at Ventoy's menu, if the
  menu offers it.

Either way Gangleri's identity, its tunnel at 10.77.77.23 and its units come back from the
untouched persistence `.dat` file.

**Transmit stays a separate step, on Alex's word only. Not part of this procedure.** It would
change these things:

- installing gale-tx and m110a_tx_file on the terminal: `install_gale_term.sh` without `--no-tx`,
  which builds m110a_tx_file on munin from the modem repo (`install_gale_term.sh:23-26`). The
  core's `--tx-cmd` would then find a gale-tx;
- gale-tx writes 110A burst WAVs for a radio's audio input. It keys nothing and opens no audio
  device itself (`docs/gale-tx.md:3-5`). Keying needs a radio, its CAT/PTT interface and an
  audio path attached and configured on the terminal. None of that exists in this procedure;
- gale-key keys only on the hosts it names and only with `tx/DUMMY_LOAD_CONFIRMED` present
  (`docs/gale-term.md:21-22`). Adding the terminal to those hosts is a code change in this
  repo.

## 8. What the live install leaves out

Gangleri runs from a Ventoy stick with casper persistence. Everything below exists on Gangleri
only in that persistence (the overlay's upper layer), so a fresh install of the same ISO does
not have it. Each item says where this procedure puts it back.

**Packages beyond the ISO** (Gangleri `/var/log/apt/history.log`):
`wireguard-tools`, `ssh`, then `openssh-server wireguard-tools ufw rsync smartmontools
build-essential cmake git python3-numpy python3-scipy soapysdr-tools libsoapysdr-dev
python3-soapysdr`. `ufw` and `dnsmasq-base` ship on the ISO. `nfs-kernel-server` is not on
Gangleri yet. Put back by section 2 steps 1 and 4 and the packages step.

**Outside the package manager:**
- `/usr/local/lib/libsdrplay_api.so*`, `/usr/local/include/sdrplay_api*.h`,
  `/opt/sdrplay_api/sdrplay_apiService`: the sdrplay step.
- `/usr/local/lib/SoapySDR/modules0.8/libsdrPlaySupport.so`, and `~/soapysdrplay3/`: the soapy step.
- `~/src/radio-install/` (the SDRplay installer and its sources),
  `~/src/SoapySDRPlay3-soapy-sdrplay3-0.5.3{,-overloadlog}/`: rebuilt by the sdrplay and soapy steps.

**/etc** (Gangleri, files changed since the ISO; names only):
- systemd: `sdrplay.service` (disabled), `appliance-core.service` and its
  `multi-user.target.wants` link, `getty@tty1.service.d/gale-term.conf`,
  `ssh.socket.d/addresses.conf`, `default.target` (multi-user, no desktop at boot),
  `journald.conf.d/60-gangleri.conf` (persistent journal, 200 MB),
  `smartd.service`. Also Gangleri's own `gangleri-firstboot.service`,
  `gangleri-hostname.service` and `gangleri-prune-runs.{service,timer}`, and the user unit
  `/etc/systemd/user/wwv-live.service`. The first three are put back by the sdrplay and
  galeterm steps and section 2 step 4. `default.target`, the journald drop-in and smartd are
  not put back by this procedure (section 10). The `gangleri-*` units belong to the live
  stick: `gangleri-hostname` undoes casper's hostname reset, and `gangleri-firstboot` is
  replaced by section 2. `gangleri-prune-runs` and `wwv-live.service` serve the 24/7 WWV
  runs, which are off while ALE has the radio.
- `/etc/sysctl.d/90-sdrplay-min-free.conf`, `/etc/tmpfiles.d/usbfs-memory.conf`,
  `/etc/udev/rules.d/66-sdrplay.rules`: the system step.
- NetworkManager: profiles for the estate Wi-Fi, `wg0` (WireGuard) and `gangleri-wired` (DHCP,
  bound to no interface). Their keyfiles are root-only and were not read. The Wi-Fi profile carries the
  Wi-Fi passphrase and `wg0` the WireGuard private key. Put back by section 0 (the uplink) and
  section 2 step 3. `gangleri-wired` is not wanted: section 5's autoconnect step covers any
  profile like it.
- `/etc/wireguard/` (root-only, holds `wg0.conf` with the private key): replaced by voror's own
  key, section 2 step 3.
- ufw: `/etc/default/ufw`, `/etc/ufw/*.rules`, `ufw.conf` (`ENABLED=yes`): section 2 step 2,
  and the store rules in section 5.
- ssh: `/etc/ssh/sshd_config.d/10-gangleri.conf` and new host keys: section 2 step 4. The
  host keys are new on voror, so saga and munin see a new host key for it.
- `/etc/gangleri/gangleri.conf` (the WWV run-log root): not needed while WWV runs are off.
- `/etc/sudoers.d/casper` (`NOPASSWD: ALL` for the live user): section 2 step 6.
- `/var/lib/systemd/linger/mint`: the system step.
- `/etc/apt/sources.list` (the `deb cdrom:` line commented out, `gangleri-firstboot:146-153`):
  an installed Mint has no such line.

**The station user's home** (names only):
- `~/.ssh/config`: `Host munin-ale` (HostName munin's LAN address, User rayven, IdentityFile
  `~/.ssh/ale_engine`, IdentitiesOnly). Keys: `ale_engine` and `ale_engine.pub` (the engine
  link). `authorized_keys` holds saga's key (from 10.77.77.2 and saga's LAN address) and munin's. Also
  `known_hosts`. The link step and section 2 step 5 put these back, with a new key.
- `~/.config/systemd/user/`: `ale-engine-link.service`, `ale-scan.service`, `gps-pps.service`,
  enabled: the scan and gps steps.
- `~/.local/bin/gale-tx`, `~/.local/lib/greybeard-ale/` (`appliance-core`,
  `appliance-core-launch`, `appliance.conf.default`, `m110a_tx_file`,
  `codec2-1.2.0-2build1/`): the galeterm step, **without** gale-tx and m110a_tx_file
  (`--no-tx`).
- `~/gale-term/`, `~/gps-pps/` (with `dfu-util` and `gps_pps_r4.ino.bin` for a reflash),
  `~/greybeard-ale/`, `~/wwv-live/`: the galeterm, gps, ale and wwv steps. The flash tools
  are needed only to reflash the board (`docs/gps-pps.md:85-103`).
- cron: none found (`/etc/cron.d` holds only the ISO's `anacron` and `e2scrub_all`. The
  user crontabs are root-only and were not read).
- udev: only `66-sdrplay.rules`. Gangleri has no rule for the UNO R4. It is `/dev/ttyACM0`,
  group `dialout`, by the kernel's default.
- groups: `mint` is in `dialout` (added on Gangleri), and in `adm cdrom sudo dip plugdev
  users lpadmin sambashare` as the live user. **Inference, not measured:** the
  installer gives its first user Ubuntu's usual groups, `sudo` and `plugdev` among them, and
  not `dialout`. The system step adds `dialout` either way.

**The CUI material in `~/greybeard-ale/local/`**, by category only: the net plans and the
scan plan and net schedule built from them (frequencies), the station's own ALE address and
the core's settings that carry it, and the word logs, captures, scanner logs and WWV clock
state the services write. The first two come out of band (section 4). The rest is made by the
running station. Recordings belong in the data store, not in `local/`.

**Also in `local/`:** `store-staging/`, the original of `docs/station-build-voror/store/`.

## 9. Needs the estate network: summary

| Piece | Provided by | What a member without it hits | Kind |
|---|---|---|---|
| WireGuard tunnel | hub: a `[Peer]` for voror's new public key and mesh address. voror's old key is not kept | no `wg0`: sshd (bound to the mesh address) is unreachable, and saga cannot run section 4 | estate |
| ssh from saga and munin | saga's and munin's public keys in `authorized_keys` | no remote install at all | estate |
| greybeard-ale | saga `/opt/repos/greybeard-ale.git` (mirror on GitHub) | the repo is on GitHub too; `deploy_gangleri.sh` and the scripts assume they run on saga | estate, GitHub mirror |
| the RSP2 kernel settings and udev rule | saga's `/etc` | copy them from Gangleri or this doc's values | estate |
| SDRplay API 3.15.2 | SDRplay's own download [5], kept privately on saga | download it from SDRplay and accept its EULA. It may not be redistributed | internet (vendor) |
| SoapySDRPlay3 0.5.3 | GitHub pothosware/SoapySDRPlay3 [6] | GitHub works. The overload-logging patch lives only in saga's clone, so that private plugin is missing | internet (GitHub); patch estate |
| phoenix-wwv (`wwv_live`) | saga's clone `~/phoenix-wwv`, GitHub Alex-Pennington/phoenix-wwv [3] | from GitHub, if the member can read it; without it the scanner runs on the host clock (`ale_scan_gangleri.sh:81`) | estate, GitHub |
| ale-engine on 7373 | munin, through `munin-ale` and a key munin restricts to that forward | no engine: `ale-scan` decodes on the terminal while the link is down (`ale_scan_gangleri.sh:15-18`) | estate (munin) |
| gale-term, Codec2 and the message core | munin: built there and installed over ssh (`install_gale_term.sh:4-11`). The core comes from phoenix_nest_mars [4] `feat/appliance-core` | no console UI and no message core. The core's source is on GitHub, but the installer runs only from munin | estate (munin), GitHub |
| munin's host key | saga's `known_hosts` | first contact needs a host key checked another way | estate |
| Ubuntu and Mint packages | the public archives | nothing: plain internet | internet |
| uplink | the estate Wi-Fi or the LAN | no internet and no mesh | estate LAN |
| plans, net schedule, own ALE address | MARS channel material, out of band | no scanning plan and no station address. The core waits in "no station" (`install_gale_term.sh:64-66`) | CUI, out of band |
| data store | nothing: local disk and the private link | none | local |

## 10. Open questions

- **voror's uplink.** With `eno1` given to the store link, voror needs Wi-Fi (an M.2 card or
  a USB adapter such as Gangleri's) or a second NIC. Which one, and its network profile, is
  not settled here.
  *For now (2026-11-25):* voror uses `eno1` as its LAN (`lan-eno1`, Finding 2) and the store
  link is deferred. The long-term uplink is still open.
  *Settled 2026-11-26:* `eno1` is the wired LAN uplink, and there is no private link: the big
  brain reaches the store over the LAN, firewalled (Finding 11).
- **The 3.5" bay.** Whether this 5070 is the SFF or tower model with a free 3.5" bay is
  unconfirmed. So is a free SATA power lead.
- **voror's mesh address.** Whether it keeps its current address (10.77.77.21, now held by
  its old key) or takes a new one is hub's to decide.
  *Settled 2026-11-25:* voror takes Gangleri's address 10.77.77.23 and key (Finding 2).
  voror's old peer 10.77.77.21 on hub is dead.
- **The sudo grant.** `NOPASSWD: ALL` is what Gangleri has through casper. A narrower rule
  (`systemctl` on `sdrplay.service` for the scanner, plus what the installers need) is not
  worked out.
- **Disk encryption.** This procedure prescribes none, for unattended boot. Gangleri has none.
- **The message core's source.** Gangleri's `~/gale-term/DEPLOYED_COMMIT` names core commit
  `3576ee5`. The phoenix_nest_mars checkout found on munin
  (`~/.cache/pna-cipher-work/phoenix_nest_mars`, `feat/appliance-core`) does not contain it.
  The checkout and ref munin should build from are NOT DETERMINABLE from the repo or Gangleri.
- **Boot target, journal and SMART.** Gangleri boots to `multi-user.target`, keeps a
  persistent journal capped at 200 MB, and runs smartd. A desktop install of Mint boots
  graphical. Whether the terminal should copy those three is not settled.
  *Settled 2026-11-25 for voror:* `become-gangleri.sh` copies all three from Gangleri
  (Finding 2).
- **munin reaching the terminal.** `install_gale_term.sh` runs on munin and sshes to the
  terminal. Gangleri accepts munin's key over the mesh. munin's address as the terminal sees
  it, and its key, come from munin.

## 11. Rehearsal findings

### Finding 1: the installer stick loaded Gangleri's persistence, with no way to choose

**What happened.** voror was booted from Gangleri's Ventoy stick, and the Mint ISO and
Install were chosen. Every boot loaded the stick's persistence, so voror came up as Gangleri:
gale-term on tty1, and Gangleri's WireGuard identity on 10.77.77.23. voror had no network in
that session. It reached neither the LAN nor the mesh, so it could not be reached remotely
either. A member alone at the keyboard could not get past this without knowing Ventoy's
internals.

**Cause.** Three sections of the stick's `ventoy/ventoy.json`, read on the stick itself:

- `control`: `VTOY_DEFAULT_IMAGE` is `/linuxmint-22.3-xfce-64bit.iso`, `VTOY_MENU_TIMEOUT`
  is `5`, and `VTOY_SECONDARY_BOOT_MENU` is `0`. Ventoy's menu boots the Mint ISO by itself
  after 5 s, with no second menu.
- `persistence`: one entry for that ISO, backend `/persistence.dat`, `autosel` `1`,
  `timeout` `5`. Ventoy's persistence prompt picks `persistence.dat` by itself after 5 s.
- `conf_replace`: the ISO's `/boot/grub/grub.cfg` is served as `/ventoy/gangleri-grub.cfg`,
  which sets `default=0` and `timeout=5`. The ISO's own menu starts its first entry, the
  live session, after 5 s.

Together these boot straight into Gangleri's persistent session after 5 s at each menu,
with no prompt anyone has to answer. That is what Gangleri, a headless box, needed. On voror
it meant every boot of the stick became Gangleri.

**How the rehearsal got past it.** At Ventoy's persistence prompt Alex chose no
persistence before the countdown ran out. The Mint live session then came up bare, and its
Install put Mint 22.3 onto voror's NVMe.

**Prescription.**

- The member's bootstrap stick is installer-only. It has no persistence file, and no Ventoy
  auto-select or default-image setting.
- Preferred: a plain stick written straight from the Linux Mint 22.3 ISO, not Ventoy. Check
  the ISO against Mint's published sha256 first:

      sha256sum -c --ignore-missing sha256sum.txt   # in the folder with the ISO: "OK"

  Then write it with Mint's USB Image Writer, or with `dd` to the stick by its
  `/dev/disk/by-id/usb-...` name (this erases the stick):

      sudo dd if=linuxmint-22.3-<edition>-64bit.iso of=/dev/disk/by-id/usb-<the stick> \
        bs=4M conv=fsync status=progress

- **Check a stick before booting it,** on any Linux machine. Find the stick by size, transport
  and model, then look at its partitions:

      lsblk -d -o NAME,SIZE,TRAN,MODEL          # the stick is the usb line
      lsblk -o NAME,SIZE,FSTYPE,LABEL /dev/<the stick>

  A plain ISO stick shows `iso9660` labelled `Linux Mint 22.3 ...`, and is ready. A Ventoy
  stick shows an `exfat` partition labelled `Ventoy` and a small `VTOYEFI` one. For a Ventoy
  stick, mount its Ventoy partition read-only, found by label:

      V=$(sudo blkid -L Ventoy); echo "Ventoy partition: ${V:-none found}"
      # Go on only when it names the stick's partition.
      sudo mkdir -p /mnt/ventoy-check
      sudo mount -o ro "$V" /mnt/ventoy-check
      # 1. ventoy.json: absent, or with no persistence section and no default or auto-select entry
      if [ -f /mnt/ventoy-check/ventoy/ventoy.json ]; then
        grep -n -i -E '"persistence"|VTOY_DEFAULT_IMAGE|auto_?sel|default' \
          /mnt/ventoy-check/ventoy/ventoy.json || echo "ventoy.json: none of them"
      else
        echo "no ventoy/ventoy.json"
      fi
      # 2. no persistence files
      find /mnt/ventoy-check -type f \( -iname '*.dat' -o -iname '*.img' \) -printf '%s\t%p\n'
      sudo umount /mnt/ventoy-check

  The stick is fit only when step 1 prints `no ventoy/ventoy.json` or
  `ventoy.json: none of them`, and step 2 prints nothing.
- **At the boot menu, before Install:** the menu must not count down into a persistence entry.
  Stop the countdown, and choose the plain Mint entry by hand.

### Finding 2: nothing turned the fresh install into the station, and voror had no network

**What happened.** After the install (Finding 1) voror ran a bare Linux Mint 22.3 with one
user, Alex's. Sections 2 and 4 both need the network: section 2 installs packages from the
mirrors, and section 4 runs from saga over the mesh. voror had neither. It had no Wi-Fi
adapter and no network profile, and it was not on the mesh. Nothing on the machine or the
stick turned it into the station.

**Prescription.** A member's stick carries an offline "become the station" step: one
script and the packages it installs, run once at the console, needing no network.

**For voror that step is `scripts/become_gangleri.sh`.** voror takes Gangleri's place, and
Gangleri is retired and stays off. The script is on Gangleri's own Ventoy stick as
`greybeard/become-gangleri.sh`, with the packages in `greybeard/debs/` and a short
`greybeard/README.txt`. At voror's console, with voror booted from its installed Mint and
the stick plugged in, Mint mounts the stick under `/media/<user>/Ventoy`. The one command is:

    sudo bash /media/<user>/Ventoy/greybeard/become-gangleri.sh

`--dry-run` makes every check and prints every action without changing anything. Running
the script again is harmless: a file is replaced only when it differs, and a step already
done is skipped. Then reboot.

- **What it refuses.** It changes nothing unless all of these hold:
  - root is an installed system: no `boot=casper` on the kernel command line, `/` is not an
    overlay, and there is no `/cdrom/casper`;
  - `/` is on the NVMe with serial `69SPC2EDPQEN`;
  - DMI names an OptiPlex 5070;
  - the script sits on the Ventoy partition with `persistence.dat` and `debs/` beside it;
  - it runs as root;
  - any existing user `mint` has a locked password, so it is not someone's login.
- **Where it reads from.** It loop-mounts the stick's `persistence.dat` read-only
  (`losetup -r`, `mount -o ro,noload`) and reads Gangleri's setup from its `upper/` layer.
  It unmounts and detaches on every exit path.
- **The packages.** These are what Gangleri added over the ISO: Gangleri's dpkg status
  against the ISO's `casper/filesystem.manifest`, matching Gangleri's
  `/var/log/apt/history.log`. That is 22 new packages (`openssh-server`, `ssh`,
  `wireguard-tools`, `git`, `cmake`, `python3-numpy`, `python3-scipy`, the SoapySDR packages,
  `smartmontools` and their dependencies) and 7 upgrades (`openssh-client`, `rsync`,
  ncurses). That makes 29 debs, 41 MB, all at Gangleri's versions, downloaded on saga from
  Ubuntu noble, noble-updates and noble-security.
  - They were downloaded in an apt sandbox whose status was the ISO's own dpkg status, less
    the packages its installer removes (`casper/filesystem.manifest-remove`).
  - `debs/SHA256SUMS` lists them, and `debs/Packages` indexes them. How the script installs
    them is in Finding 3.

  *Superseded 2026-11-25 (it failed on voror; Finding 3), kept as written:* `debs/SHA256SUMS`
  lists them. The script checks the sums, then installs with `apt-get install
  --no-download`, simulated first. A missing dependency stops it before dpkg runs. A package
  already installed at that version or later is left alone.
- **Order.** The firewall and Gangleri's ssh host keys and drop-ins go in before
  `openssh-server`, so sshd never listens where the firewall does not limit who reaches it,
  and never on any address but those two. This is the order of Gangleri's own
  `/usr/local/sbin/gangleri-firstboot`, steps 1 and 4 (`:43-106` in the copy in
  `persistence.dat`).
- **Identity.** It sets up:
  - hostname `gangleri`;
  - Gangleri's ssh host keys, and sshd on `10.77.77.23:22` and the station's LAN address
    `:22` only (`ssh.socket.d/addresses.conf` with `FreeBind=yes`, so the socket binds before
    `wg0` or `eno1` has the address). Gangleri's two files are copied with the LAN line added
    when missing (Alex, 2026-12-03: *"USE THE LAN"*);
  - ufw: deny incoming, ssh in on `wg0`, and on `eno1` from saga's LAN address alone;
  - saga's key in `authorized_keys`: its `from=` list gains saga's LAN address;
  - `wg0` with Gangleri's key: `/etc/wireguard/wg0.conf` and `gangleri.pub`.
- **How `wg0` comes up.** On Gangleri, `gangleri-firstboot` imported `wg0.conf` into
  NetworkManager (step 6, `:118-141` in that copy). NetworkManager stored the profile as netplan:
  `/etc/netplan/90-NM-0de6e0da-2ae5-4fe5-8938-9d0756a8ac5e.yaml`, autoconnect,
  `ipv4.never-default`. Gangleri's syslog shows NetworkManager auto-activating `wg0` at every
  boot, and `wg-quick@wg0` was not enabled. The script installs that same file, so
  NetworkManager brings `wg0` up at boot. `wg-quick@wg0` stays disabled.
- **The station user `mint`.**
  - It is created with the next free uid. Alex's user keeps uid 1000 and is not changed.
  - The password is locked; access is by `~/.ssh/authorized_keys` and gale-term on tty1.
  - Groups: `dialout`, `plugdev`, `users`.
  - Linger is on.
  - `/etc/sudoers.d/gangleri-mint` gives `NOPASSWD: ALL`, checked with `visudo`. This is
    what casper gave Gangleri's mint; the scanner needs `sudo -n`.
- **mint's home.** Gangleri's `/home/mint` comes over, owned by mint, without caches,
  desktop and live-session leftovers.
  - It includes `~/.ssh`, the user units `ale-engine-link`, `ale-scan` and `gps-pps` (enabled),
    `~/greybeard-ale` with `local/`, `~/wwv-live`, `~/gale-term`, `~/gps-pps`,
    `~/.local/lib/greybeard-ale` and `~/.local/bin/gale-tx`.
  - A file already in mint's home is never overwritten, so a second run cannot undo what the
    station has written since.
  - Gangleri's mint was uid 1000, so two files that name the scanner's control socket by uid
    are rewritten for mint's uid on voror: the tty1 drop-in `gale-term.conf` and
    `appliance-core-launch`.
- **Radio and units.** It puts the radio stack and units back as Gangleri had them:
  - the SDRplay API and SoapySDRPlay3 module;
  - `sdrplay.service`, left disabled: Gangleri never enabled it, and the scanner starts it
    with `sudo -n`;
  - `66-sdrplay.rules` and the two RSP2 kernel settings;
  - `appliance-core` on 127.0.0.1:4100, and gale-term on tty1;
  - `multi-user.target` as the default, the persistent 200 MB journal, and smartd;
  - the `gangleri-prune-runs` timer;
  - `gangleri-wwv-live` and the `wwv-live` user unit, installed but not enabled, as on
    Gangleri.
- **Network.** NetworkManager profile `lan-eno1`: DHCP on `eno1`, autoconnect, so voror
  reaches the LAN and then the mesh without Wi-Fi. Gangleri's `ZULU` Wi-Fi profile comes too,
  and works only with a Wi-Fi adapter.
- **Receive only.**
  - `m110a_tx_file` is left out.
  - `gale-tx` is copied as Gangleri had it. It writes WAV files and keys nothing
    (`docs/gale-tx.md:3-5`).
  - No CAT or Hamlib setting, and nothing that keys.
  - The builds come over as Gangleri built them, with `-march=native` on its Celeron N2930
    (Silvermont). The i5-9500 (Coffee Lake) runs every instruction Silvermont has, so they
    were not rebuilt.
- **Left out.**
  - `gangleri-firstboot` and `gangleri-hostname`, which are for the live stick only.
  - `gangleri-wired`, the store-link staging, the avahi and cups masks, casper's
    `sudoers.d/casper`, lightdm autologin and `machine-id`.

**The store link is deferred.** It wants `eno1` at a static 10.77.0.1 (section 5), and `eno1`
is voror's LAN for now. Section 5 waits until voror has another uplink.

**Still left after the script**, which the script also prints:
- Reboot, for the hostname, tty1, the console boot and mint's user units.
- Move the RSP2 and the GPS board over from Gangleri.
- The data store's first run, `scripts/store_first_run.sh`. It is not in Gangleri's
  `~/greybeard-ale` checkout.
- On hub, voror's old peer 10.77.77.21 is dead.

### Finding 3: the bundled packages did not install, offline or online

**What happened.** On voror's fresh, un-upgraded Mint 22.3, `become-gangleri.sh` did the
firewall and ssh steps and stopped at the package step: `apt-get cannot install the bundled
debs offline ... E: Unable to fetch some archives`. After `apt update && apt upgrade`, a
second run stopped the same way. The `Recommended: soapysdr0.8-module-all` line in that
output is incidental. With the network up, the step still refused to download.

**Cause.** An installed Mint 22.3 keeps the apt lists its ISO was built with. Of the 29
bundled debs, 16 have exactly a version those lists also carry. `apt-get install
./file.deb` then treats the local file and the archive entry as one version, and plans to
fetch it from `http://archive.ubuntu.com`. Under `--no-download` that is refused: `Unable to
fetch some archives`. Only the 13 debs newer than the lists were planned from `file:`.

Two more defects sat behind that one:

- `--no-download` with local debs fails anyway. apt skips the `file:` method that gives a
  local deb its absolute path, and stops at `Internal Error, Pathname to install is not
  absolute`.
- The step never tried the network. It was offline-only by design.

**Why the earlier simulations passed.** The sandbox's apt cache (`Dir::Cache::archives`) was
the folder the 29 debs had been downloaded into, so apt found each one there as already
local. With an empty cache the same simulation fails exactly as voror did. The "no lists"
sandbox passed because without lists apt has no archive source to prefer.

**Shown on a stock root.** Saga unpacked the stick ISO's `casper/filesystem.squashfs` and
purged the `filesystem.manifest-remove` packages the installer removes. It kept
`shim-signed`, `grub-efi-amd64-signed` and `grub-efi-amd64-bin`, which apt protects and the
installer replaces. In that root, with the network cut, the old command failed exactly as on
voror. `--print-uris` without `--no-download` listed the 16 archive URIs and 13 `file:` ones.

**Fix (`scripts/become_gangleri.sh`, package step).**

- **By name, only what is missing.** The step asks for Gangleri's packages by name, and only
  those not installed at all: `openssh-server ssh ssh-import-id ncurses-term wireguard-tools
  rsync smartmontools cmake git python3-numpy python3-scipy soapysdr-tools libsoapysdr-dev
  python3-soapysdr`. A package installed at any version is kept, so an `openssh-server`
  installed by hand is never replaced or downgraded. apt resolves the dependencies.
- **Online first.** If `apt-get update --error-on=any` succeeds within 180 s, the packages come
  from the archive at current versions, simulated first.
- **Offline from the stick.** `debs/` is read as a flat apt repository (`debs/Packages`,
  `deb [trusted=yes] file:<stick>/greybeard/debs ./`). It has its own sources list, lists and
  cache under the script's work directory, and is the only source. The install is simulated,
  then run without `--no-download`: with the stick as the only source nothing can be fetched.
  `SHA256SUMS` covers the debs and `Packages`.
- **Failures stop it before dpkg.** If the stick cannot satisfy the install, the script says to
  connect the network and run it again. A planned removal also stops it.
- **Filenames.** The debs carry pool-style names with no epoch, so no `%3a` in a path.
- **sshd.** After the packages, if anything changed or ssh is not as on Gangleri, the script
  disables and stops `ssh.service` and restarts `ssh.socket`. It then checks port 22 is bound
  on `10.77.77.23:22` and the station's LAN address `:22` only, and that the ed25519 host key
  is Gangleri's. This handles an
  `openssh-server` installed by hand, whose postinst may have started sshd on `0.0.0.0:22`.

**Tested on that stock root,** each case from a fresh copy and installed for real:

| Case | Network | Result | Second run |
|---|---|---|---|
| stock 22.3 | off | 13 packages from the stick (22 new, 6 upgraded) | nothing to do |
| stock 22.3 | on | the same from the archive | nothing to do |
| upgraded (`apt upgrade`), `openssh-server` installed by hand | off | 10 from the stick, `openssh-server` untouched | nothing to do |
| the same | on | 10 from the archive, `openssh-server` untouched | nothing to do |

`dpkg --audit` was clean after each. The bundle was complete for a stock 22.3 all along, so
it is unchanged except for its file names and the `Packages` index.

**The test broke Saga's cgroup mounts.** The chroot helper bind-mounted `/sys` recursively
(`mount --rbind`) with shared propagation, and unmounted it with `umount -l` on exit. At
20:45:46Z the lazy unmount propagated to Saga's own `/sys` submounts and cgroup2, and new
systemd units on Saga failed (219/CGROUP) until the host was repaired. The rule that follows:
isolate any chroot test with `unshare -m --propagation private`, or with `systemd-nspawn`, and
never `umount -l` an rbind.

### Finding 4: typing the store disk's serial back was clumsy

**What happened.** `store_first_run.sh` erased the store disk only after its serial,
`WD-WMC6N0J48614`, was typed back from the screen. Fifteen characters, copied by eye from a
line of `lsblk` output, are hard for a member to get right. A mistyped serial stops the run,
but the confirmation is an exercise in copying, not a decision about the disk.

**Fix (`scripts/store_first_run.sh`).** The script still shows the disk first: model,
serial, size and every partition with its label, and what an erase destroys. Then it asks:

    Erase this disk and make it the station data store? [y/N]

After a yes it asks for the word `ERASE` typed in full. Both answers are read from the
terminal only, never from a flag or stdin, and anything else stops it with nothing changed.
Everything else stays as it was:

- the refusals: NVMe, mounted, swap, LVM, LUKS, RAID, holders, control characters, and not
  exactly one disk on serial and size;
- the check against `/sys` that the disk still reports the store's serial, right before the
  first `wipefs`;
- a disk that is already ext4 `greybeard-store` is not formatted.

`tests/test_store_first_run.py` answers the questions on a pseudo-terminal of its own.

### Finding 5: the steps reached the operator one command at a time

**What happened.** Through the rehearsal, the coordinator relayed each step to the operator
at voror's console one command at a time: run this, paste back what it printed, run the next
one. Every check and every decision went through a person reading commands off a chat. That
is an anti-pattern. A member building a station has nobody relaying, and needs one guided
script instead. In Alex's words: *"this is an anti pattern, your debugging thru me now ...
this needs to all be avaliabe in a script that wals you thru it"*.

**Prescription.** One entry point, `sudo station-setup` (`scripts/station_setup.sh`), run at
the console after the install (section 1). It is a guided, resumable walk-through:

- each stage checks the machine first and says DONE, TODO or BLOCKED, with a plain reason;
- before a stage changes anything it asks one question, `[Y/n]`; the store erase asks
  `[y/N]` and then for `ERASE` (Finding 4);
- it says what it did, and writes all of it to `/var/log/station-setup.log`;
- a second run skips what is done;
- it prints no secrets, never reboots, and keys nothing.

It reuses the scripts it walks through rather than copying them. The host checks are
`become_gangleri.sh --check-host`, with the NVMe serial and the DMI name taken from one block
at the top of `station_setup.sh`, so a member can set them for their own box. Stage 3's
packages come through `become_gangleri.sh --packages`: from the archive first, and from the
stick's `debs/` when the archive cannot be reached.

The stages:

| Stage | Checks | Changes, after a yes |
|---|---|---|
| 1 become the station | the identity: hostname, `wg0.conf`, the station user, or `become-gangleri.sh`'s marker. Present: DONE, with become never called, stick or not. Then the health: hostname, `wg0` address and whether hub (10.77.77.1) answers, ssh on exactly the wg address and `LAN_ADDR`, appliance-core on 127.0.0.1:4100 only, tty1 (gale-term, or the gale-web kiosk), the user units `ale-engine-link`, `ale-scan` and `gps-pps`, the RSP2 and the UNO R4 on USB | on a fresh install only: runs `become-gangleri.sh` from the stick, once |
| 2 data store | first, on every run: SATA link power saving off, with `/etc/udev/rules.d/60-greybeard-sata-alpm-off.rules` as staged and every SATA host at `max_performance` (Finding 9). Then this boot's kernel I/O errors and link resets on the store disk; a store mounted read-only (`emergency_ro`) is BLOCKED. Then the store is mounted (ext4 `greybeard-store`), its unit is enabled and its folders are there. Otherwise `store-first-run.sh --dry-run` shows the disk, or says why it refuses | the ALPM rule and policy, after one [Y/n]; then runs `store-first-run.sh --user mint` |
| 3 store share | the station LAN uplink (the default route), and the store ready. Then: nfs-server active, `exportfs` listing exactly `BIG_BRAIN_ADDRS`, ufw active and denying incoming with 2049/tcp allowed from each of them on the uplink and no other 2049 rule, 22/tcp allowed on `wg0` and on the uplink from `SAGA_LAN_ADDR` alone and no other rule letting 22 in, the retired link's two rules gone, `greybeard-store-dhcp` neither enabled nor running, nothing listening on udp 67, `store-link` not autoconnecting (Finding 11) | after one [Y/n]: the export, the NFS drop-ins, the ufw rules (the two ssh rules only when missing), the retired link's two rules removed exactly, its DHCP disabled; `store-link` deleted only on a further yes |
| 4 folders on the store | the four folders under `/srv/greybeard-store/greybeard-ale/<host>/` exist, belong to the station user, take a test write from that user (a temporary file, removed), and sit on the store mount, and the store is mounted `noexec`. Then, for each app, whether its live config already points there: information only, never BLOCKED | nothing |

*Superseded 2026-11-26 (Finding 11), the old stage 3 row kept as written:* | 3 store link | BLOCKED while a default route leaves by `eno1`, and until the store is ready. Otherwise: the packages, every staged file as rendered, no other Ethernet profile that autoconnects onto `eno1`, the DHCP and NFS units enabled, `ip_forward` 0, ufw active, denying incoming by default, with the two store rules. DONE needs `greybeard-store-dhcp` and `nfs-server` active and `exportfs` listing the export; no cable is still DONE, with a note; a failed unit is BLOCKED with its journal lines (Finding 8) | `docs/station-build-voror/store/` steps 2-5, as staged. Over old files it replaces only what differs, reloads systemd, resets and restarts both units, and checks again |

*Superseded 2026-11-26 (`become-gangleri.sh` is a one-time bootstrap), the old stage 1 row kept as written:* | 1 become the station | `become-gangleri.sh --dry-run` from the stick has nothing to change. Without the stick: hostname, `wg0.conf`, the station user. When done: hostname, `wg0` address and whether hub (10.77.77.1) answers, ssh on the wg address only, appliance-core on 127.0.0.1:4100 only, the user units `ale-engine-link`, `ale-scan` and `gps-pps`, the RSP2 and the UNO R4 on USB | runs `become-gangleri.sh` |

*Superseded 2026-11-26 (Finding 9), the old stage 2 row kept as written:* | 2 data store | the store is mounted (ext4 `greybeard-store`), its unit is enabled and its folders are there. Otherwise `store-first-run.sh --dry-run` shows the disk, or says why it refuses | runs `store-first-run.sh --user mint` |

*Superseded 2026-11-25 (Finding 8), the old stage 3 row kept as written:* | 3 store link | BLOCKED while a default route leaves by `eno1`, and until the store is ready. Otherwise: the packages, every staged file as rendered, no other Ethernet profile that autoconnects onto `eno1`, the DHCP and NFS units enabled, `ip_forward` 0, ufw active with the two store rules | `docs/station-build-voror/store/` steps 2-5, as staged. Afterwards it checks for 10.77.0.1/24 on `eno1` when a cable is in (or store-link waiting when none is), nfsd on 10.77.0.1:2049 only, and `ip_forward` 0 |

*Superseded 2026-11-25 (stage 4 reroutes nothing; Finding 6), the old stage 4 row kept as
written:* | 4 buffer to the store | the prune timer's files on the machine against gangleri-linux-install `7737909`, and where its run root is; the routing drop-in and the prune guard | the RSP2 trace to `/srv/greybeard-store/greybeard-ale/<host>/rsp2-trace/`, and the store made read-only to `gangleri-prune-runs`. The writers that need a code change are listed as BLOCKED, with `file:line` |


### Finding 6: the station stores its own data first

**The rule.** Alex, 2026-11-25: *"all recordings and decoded data, any streams or work that
gangleri performs need to get stored on gangleri now, first, and copied off to uror or
wherever to analysis."* The field build is voror and its internal store, with no uror.
Nothing in `station-setup` depends on uror being there.

**The layout.** `store_first_run.sh` (stage 2) mounts the store by UUID with `noexec`,
`nodev` and `nosuid`. It makes these folders, each mode 0750 and owned by the station user,
found by name when it runs:

    /srv/greybeard-store/greybeard-ale/<host>/words
    /srv/greybeard-store/greybeard-ale/<host>/scan-log
    /srv/greybeard-store/greybeard-ale/<host>/captures
    /srv/greybeard-store/greybeard-ale/<host>/wwv-runs

It follows no symlink. A rerun fixes the owner and mode and changes nothing else.

**Who points the writes there.** Each app does, in its own code and config (greybeard-ale#8):
the scanner launcher and the WWV runs and their prune on one side, and gale-term, its
installer and the archive tools on the other. `station-setup` reroutes nothing. Its stage 4
checks the layout, and for each app it says whether the app's live config already points
there. That check is information, never a reason to stop.

*Superseded 2026-11-25 (by this finding), kept as written:* stage 4 routed ale-scan's RSP2
trace to the store with a user drop-in, made the store read-only to `gangleri-prune-runs`
with a system drop-in, and listed the other writers as BLOCKED on code changes.

### Finding 7: the store drive dropped off SATA and the store went read-only

**What happened.** At 17:42 the store drive dropped off the SATA bus.
- The kernel hard-reset `ata1` four times, then gave up ("reset failed, giving up").
- ext4 aborted its journal and remounted the store read-only (`emergency_ro`).
- Writes to the store from 17:42 on were lost.

After the cable was reseated, SMART is clean with 0 CRC errors, and `fsck` is clean.

*Superseded 2026-11-26 (the drive dropped again with the cable reseated; Finding 9), kept as
written:* The likely cause is a loose connector.

**Lesson.** A member's store needs a watch on `emergency_ro` and on I/O errors, and the
writers need a fallback for when the store stops taking writes. Each writer's fallback
belongs to that app (greybeard-ale#8); the scanner's write probe and fallback are being
added there. `station-setup` stage 4 checks the layout, and that the station user can write
to each folder, each time it runs (Finding 6).

### Finding 8: stage 3 said DONE while both store services had failed

**What happened.** On voror, `station-setup` stage 3 reported "DONE - store link set up". Both
services it installed had failed at once, and they fail at every boot while `eno1` has no
cable:
- `greybeard-store-dhcp`: "dnsmasq: unknown interface eno1 / FAILED to start up",
  status=2/INVALIDARGUMENT, restart limit hit. With `bind-interfaces`, dnsmasq refuses an
  interface that has no address, and NetworkManager gives `eno1` no 10.77.0.1 without carrier.
- `nfs-server`: failed, because `nfs.conf.d` bound nfsd to `host=10.77.0.1`, which does not
  exist without carrier.

Stage 3's DONE check looked only at files, enabled units, forwarding and the firewall rules.
It never asked whether the units were running.

**Fix.**
- `dhcp/greybeard-store-dhcp.conf` uses `bind-dynamic`, keeping `interface=eno1` and
  `except-interface=lo`. dnsmasq starts with no cable and serves once `eno1` has 10.77.0.1.
- `nfs/nfs.conf.d-greybeard-store.conf` no longer binds nfsd to 10.77.0.1. It stays NFSv4
  only, over TCP only. The store stays on the link because of two things:
  - the export, to 10.77.0.0/24 only;
  - ufw, which allows 2049 only in on `eno1` from 10.77.0.0/24 and denies other incoming
    traffic by default.

  The `RequiresMountsFor` drop-in on the store stays.
- **ufw's default deny.** `become_gangleri.sh` copies Gangleri's `/etc/ufw/*.rules` and
  `ufw.conf`, not `/etc/default/ufw`, which holds the default policy. That file is the
  package's own: ufw 0.36.2-6 (Ubuntu noble) ships `DEFAULT_INPUT_POLICY="DROP"`, read on
  saga, whose copy matches the package conffile's md5. *Inference:* Mint 22.3 installs the
  same noble package. Stage 3 checks it live (`ufw status verbose`: "Default: deny
  (incoming)") and sets it when it is not.
- Stage 3 is DONE only when both units are active and `exportfs` lists the export.
  - No cable on `eno1` is still DONE, with a note that the link is waiting for one.
  - A failed unit is BLOCKED, with its last journal lines as the reason.
  - A rerun over the old files asks once. It then replaces only the files that differ,
    reloads systemd, runs `reset-failed` on both units, restarts them, and checks again.
  - With the files in place and a unit down, it asks, then resets and restarts.

*Superseded 2026-11-25 (by this finding), kept as written:* the store README's checks said
"2049 on 10.77.0.1 only", and section 4 of it was "NFS export, bound to 10.77.0.1".

### Finding 9: the store drive dropped off SATA again; SATA link power saving

**What happened.** The store WD dropped off SATA a second time, at 19:22 local, about 52
minutes after it was mounted. The first drop (Finding 7) came about 12 minutes after mount.
Both drops looked the same:
- an `ata1` exception, `SError: { PHYRdyChg CommWake }`, on `WRITE FPDMA QUEUED`;
- hard resets that failed, then "reset failed, giving up", and the device disabled.

The drive answered nothing, not even a host rescan, until a full power-off. SMART stayed
clean: 0 reallocated, 0 pending, 0 UDMA CRC errors.

**Cause: the leading hypothesis, not proven.** Every SATA host was at
`med_power_with_dipm`, Mint's default SATA link power management (ALPM). The PHY state change
on wake (`PHYRdyChg CommWake`), on a drive whose SMART shows no link errors, points at the
link's power saving. On USB, at saga and munin, the same drive never had SATA ALPM and never
dropped. This stays a hypothesis until the write-probe watch holds.

**Fix.** Applied live on voror:

    /etc/udev/rules.d/60-greybeard-sata-alpm-off.rules
    ACTION=="add", SUBSYSTEM=="scsi_host", KERNEL=="host*", ATTR{link_power_management_policy}="max_performance"

- After a power cycle all four SATA hosts read `max_performance`, and `fsck` is clean.
- A 4-hour write-probe watch is running.
- The rule ships as `docs/station-build-voror/store/udev/60-greybeard-sata-alpm-off.rules`.
- `station-setup` stage 2 makes sure of it on every run, before any format or use of the
  store:
  - the rule is installed with the staged content, and udev is reloaded;
  - `max_performance` is set at runtime on every `/sys/class/scsi_host/host*`;
  - both are part of stage 2's DONE check, with one [Y/n] when either is missing.
- Stage 2 also reports this boot's kernel I/O errors on the store disk and link resets on
  its port. A store mounted read-only (`emergency_ro`) is BLOCKED, with the fix: power the
  machine off fully, then `fsck` the store, then run `station-setup` again.

**No words lost.** By the scanner lane's report, the scanner's store-loss guard caught the
drop, and no words were lost.

**The drive stays on SATA.** As reported by the ALE coordinator, Alex ruled that the WD will
not go back on USB.

### Finding 10: ModemManager can key the radio through the SCU-17's PTT port

**What happened.** By the scanner and modem lane's report, the FT-897D's SCU-17 interface (a
Yaesu USB box with two serial ports) went onto Gangleri with the radio unpowered. ModemManager
was running there, and flagged both SCU-17 ports as modem candidates. Its probe opens a
candidate port, and opening the PTT port raises RTS and DTR, which can key the radio. The
lane masked it live: `systemctl mask --now ModemManager`.

**The rule.** A station never runs ModemManager.

**Fix.**
- `become_gangleri.sh` masks ModemManager (`systemctl mask --now ModemManager.service`) as its
  first step. That comes after the checks, before the firewall and the packages, and before
  anything enumerates a serial device. The mask holds even when ModemManager is not yet
  installed, so a later install stays stopped.
- `station-setup` checks it first in stage 1, on every run. Masked and not running is "ok".
  Otherwise it is a SAFETY item: one [Y/n] runs the mask and checks again. Until then, the
  summary names it first, before any other next step. A dry run prints the mask and changes
  nothing.

**Who holds the SCU-17.** Stage 1's health lists every process holding the SCU-17's serial
ports open (USB `10c4:ea70`, found in sysfs, read from `/proc/*/fd` links), and never opens the
ports itself.

**brltty: checked, nothing added.** brltty's udev rules grab some USB serial chips, so it was
checked against the SCU-17 as well.
- **The SCU-17's ID.** The kernel's cp210x driver lists `10c4:ea70` (the Silicon Labs CP2105,
  a two-UART bridge): `modinfo cp210x` shows `usb:v10C4pEA70d*` on saga (6.8.0-147-generic).
  That the SCU-17 presents that ID was not measured here: `lsusb` on the station shows it.
- **Installed on a stock Mint 22.3: yes.** `brltty 6.6-4ubuntu5` is in the ISO's
  `casper/filesystem.manifest`, and is "install ok installed" in the dpkg status of the ISO
  root with the installer's removals already purged.
- **Can its rules claim the SCU-17: no.** Its `/usr/lib/udev/rules.d/85-brltty.rules`, read from
  that root, matches only by vendor and product. Its two Silicon Labs entries, `10c4:ea60` and
  `10c4:ea80`, are commented out, and `10c4:ea70` does not appear at all. So brltty is neither
  masked nor checked.

### Finding 11: Gangleri on the wired LAN; the store shared over it, firewalled

**What happened.** On Alex's ruling, Gangleri moved to the wired station LAN on `eno1`:
- `lan-eno1`: DHCP, autoconnect, priority 50;
- Wi-Fi off: both `ZULU` profiles have autoconnect off;
- `store-link`: autoconnect off;
- `greybeard-store-dhcp` and `nfs-server` disabled;
- the ufw rules left in place.

A new `/usr/local/sbin/gangleri-wifi-fallback`, with `gangleri-wifi-fallback.service` enabled
at boot, turns Wi-Fi autoconnect back on when `eno1` has no default route after 120 s.

**Two things the cutover ran into.**
- **The store DHCP was live on the LAN.** When `eno1` was cabled to the LAN, the private
  link's DHCP (`greybeard-store-dhcp`) was live on it. It had given no leases, and it was
  stopped at once. On the LAN it would hand LAN clients 10.77.0.x addresses.
- **NetworkManager's address-conflict check.** `eno1` came up while Wi-Fi sat on the same
  subnet. Our own Wi-Fi MAC answered ARP for `eno1`'s address, so `eno1` got no IPv4 routes.
  Taking Wi-Fi down first fixed it. The cutover had an automatic rollback, and the boot
  fallback above.

**The ruling: "Over the LAN, firewalled".** The 5070 has one wired port. Asked how the big
brain should reach the store, Alex chose "Over the LAN, firewalled": the big brain reaches
Gangleri's store over the station LAN. There is no private link, no second NIC, no VLAN, and
no DHCP from the station. His reasoning, as relayed by the coordinator: a single gigabit port
carries the load easily, and the second adapter was only for isolation. "Over the LAN,
firewalled" is the option he chose; the reasoning is the coordinator's relay of his words,
not a quote.

**Stage 3 now.** `station-setup` stage 3 is "the store share to the big brain":
- **Export:** `/srv/greybeard-store` to each address in `BIG_BRAIN_ADDRS` (munin,
  192.168.5.238, by default), one entry each. Options as before: `rw,sync,no_subtree_check,
  all_squash`, the station user's `anonuid`/`anongid` (resolved at run time), `sec=sys`.
  NFSv4 over TCP only, with no host bind and `RequiresMountsFor` on the store.
- **Firewall:** ufw lets TCP 2049 in only from each of those addresses, on the LAN uplink.
  It lets ssh (TCP 22) in on `wg0`, and on the LAN uplink from saga (`SAGA_LAN_ADDR`) alone
  (Alex, 2026-12-03: *"USE THE LAN"*); a missing ssh rule is added, and any other rule that
  lets 22 in is reported and left for a hand to remove. The retired link's two rules are removed exactly:
  - 2049 from 10.77.0.0/24 on `eno1`;
  - DHCP 67 on `eno1`.

  ufw deletes only a rule equal in every field but its comment (ufw 0.36.2,
  `backend_iptables.py:1049`), so no other rule is touched.
- **The retired link:** `greybeard-store-dhcp` is never installed or enabled, and an enabled
  one is disabled. A test checks that no line of `station-setup` enables, starts or restarts
  it. `store-link` never autoconnects, and is deleted only on a [y/N] yes.
- **DONE:** nfs-server active, `exportfs` listing exactly `BIG_BRAIN_ADDRS`, the ufw rules
  present with no other 2049 or 22 rule, no DHCP server on udp 67. It asks one [Y/n] before
  changing anything.
- **Health:** stage 1 reports the LAN uplink and its default route, and notes whether
  `gangleri-wifi-fallback` is enabled.

**Superseded, kept in the repo.** The private-link design, its staging files
(`docs/station-build-voror/store/network/store-link.nmconnection`, `dhcp/greybeard-store-dhcp.conf`
and `.service`, `nfs/greybeard-store.exports` for 10.77.0.0/24), and the store README's
sections 2 to 5. Each is marked superseded. `client/big-brain.md` now mounts the station's LAN
address, and no longer claims there is no route off the link.

**The delete list: the retired link's files on a station.** `station-setup` deletes none of
these except `store-link`, and that only on a yes. They may be removed by hand:
- the NetworkManager profile `store-link`
  (`/etc/NetworkManager/system-connections/store-link.nmconnection`);
- `/etc/greybeard-store/dnsmasq.conf`, and `/etc/systemd/system/greybeard-store-dhcp.service`
  once it is disabled;
- `/var/lib/misc/greybeard-store.leases`.

## References

[1] A. Pennington, *greybeard-ale*, GPL-3.0-or-later, saga:/opt/repos/greybeard-ale.git (mirror https://github.com/Alex-Pennington/greybeard-ale).

[2] A. Pennington, *gangleri-linux-install*, https://github.com/Alex-Pennington/gangleri-linux-install (clone on saga). Cited files: `overlay/usr/local/sbin/gangleri-firstboot`, `scripts/gangleri-radio-install.sh`, `scripts/gangleri-wwv-deploy.sh`, `stage-overlay.sh`.

[3] A. Pennington, *phoenix-wwv*, https://github.com/Alex-Pennington/phoenix-wwv (clone on saga, `~/phoenix-wwv`). Its licence was not checked (`docs/terminal-plan.md:396`).

[4] A. Pennington / Phoenix Nest LLC, *phoenix_nest_mars*, branch `feat/appliance-core`, https://github.com/Alex-Pennington/phoenix_nest_mars.

[5] SDRplay Ltd., "SDRplay API," version 3.15.2, `SDRplay_RSP_API-Linux-3.15.2.run`, SDRplay EULA. [Online]. Available: https://www.sdrplay.com/api/

[6] Pothosware, *SoapySDRPlay3*, MIT, tag `soapy-sdrplay3-0.5.3`, https://github.com/pothosware/SoapySDRPlay3.

[7] Gangleri, the live reference terminal, read over ssh: `/etc`, `/var/log/apt/history.log`, `systemctl cat`, `nmcli con show`, the station user's home. Names only, no secret contents.
