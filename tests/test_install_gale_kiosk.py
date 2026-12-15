"""Audit 3.1 against the installer's Mint stand-ins, without a web build."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import unittest


class KioskBoot(unittest.TestCase):
    def test_launcher_requires_browser(self):
        kiosk = Path(__file__).resolve().parents[1] / 'apps/gale-web/kiosk'
        with tempfile.TemporaryDirectory() as tmp:
            browser = Path(tmp, 'chromium')
            shutil.copy('/usr/bin/python3', browser)
            cage = Path(tmp, 'cage')
            # Keep Cage alive as the parent. Give the ELF stand-in all the
            # kiosk flags and let it outlive the deadline, then return 23.
            # The real relay gets the same binary under a different argv[0]
            # and a socket in the test directory. The stalled stand-in
            # carries the entire command, including the profile, without
            # executing the browser.
            cage.write_text("""#!/bin/bash
shift 3
code='import time; time.sleep(3); raise SystemExit(23)'
case $MODE in
  direct) "$1" -I -c "$code" "${@:2}" & ;;
  slow) sleep 0.6; "$1" -I -c "$code" "${@:2}" & ;;
  relay) "$1" --socket walk.sock "${@:4:3}" ./chromium -I -c "$code" "${@:8}" & ;;
  stalled) /usr/bin/python3 -I -c 'import time; time.sleep(30)' "$@" & ;;
esac
wait $!
""")
            cage.chmod(0o755)
            for mode in ('direct', 'relay', 'stalled', 'slow'):
                with self.subTest(mode=mode):
                    env = dict(os.environ, MODE=mode, GALE_KIOSK_CAGE=str(cage),
                               GALE_KIOSK_BROWSER=str(browser), GALE_KIOSK_STATE=tmp,
                               GALE_KIOSK_START_S='2', GALE_KIOSK_STOP_S='1',
                               GALE_KIOSK_RELAY=str(kiosk / 'gale-kiosk-walk-relay'),
                               GALE_KIOSK_WALK_SOCKET='/run/test.sock',
                               GALE_KIOSK_WALK_USER='root' if mode in ('relay', 'stalled') else '')
                    with subprocess.Popen([kiosk / 'gale-kiosk-launch'], cwd=tmp, env=env,
                                          start_new_session=True, text=True,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
                        try:
                            out, _ = proc.communicate(timeout=8)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                            proc.communicate()
                            self.fail('launcher stuck waiting for Cage')
                    if mode == 'stalled':
                        self.assertEqual(proc.returncode, 1, out)
                        self.assertIn('no chromium under cage after 2 seconds', out)
                        self.assertIn('check the seat and DRM backend', out)
                    else:
                        self.assertEqual(proc.returncode, 23, out)
                        self.assertNotIn('no chromium', out)

    def test_web_only_boot(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp, 'dist')
            dist.mkdir()
            (dist / 'index.html').write_text('<title>gale-web</title>')
            result = subprocess.run(
                ['bash', 'scripts/test_install_gale_kiosk.sh', '--boot-only', '--dist', dist],
                cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, TMPDIR=tmp),
                capture_output=True, text=True,
            )
            if result.returncode:
                failures = [line for line in result.stdout.splitlines() if 'FAIL' in line]
                self.fail('\n'.join(failures) or result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
