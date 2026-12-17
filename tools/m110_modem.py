"""Build the vendored modem once per unit batch and run a named CTest group."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / 'third_party/m110-modem'

# Exact names keep overlapping rx, tx, m75 and chansim labels disjoint.
GROUPS = {
    'rx': (2, (
        'test_appd_preamble', 'test_serial_acquisition', 'test_sample_source',
        'test_iq_file_source', 'test_iq_loopback', 'test_late_start', 'test_signal_end',
        'test_block_gate', 'test_grid_step', 'test_dfe_context', 'test_multipath_acq',
        'test_preamble_frames', 'test_table_xi_modes', 'hfchansim_freq_tones',
        'hfchansim_freq_loopback',
    )),
    'tx': (3, (
        'test_modem_tx', 'harris_tx_loopback', 'tx_loopback_rrc', 'tx_loopback_rrc_4800S',
        'tx_loopback_rect', 'tx_loopback_lengths', 'tx_loopback_drift', 'rx_end_fade',
        'tx_noise_gate', 'server_output_dir', 'appd_interop_quick', 'harris_melpe_scorer',
        'test_melp_synth', 'melp_synth_cli', 'test_stanag4591_tables',
    )),
    'm75': (2, (
        'test_m75', 'm75_fading_check', 'm75_awgn', 'm75_watterson_poor', 'm75_iq',
        'm75_iq_lowsnr', 'm75_4415_awgn', 'm75_4415_doppler', 'm75_4415_interference',
    )),
    'lan': (1, (
        'test_appa_proto', 'appa_rx_block_errors', 'appa_lan_dte', 'appa_rx_stream',
        'appa_lan_75', 'appa_lan_110d',
    )),
}


def build_once(build, env):
    build.mkdir(exist_ok=True)
    with (build / 'lock').open('w') as lock:
        import test_slot
        test_slot.wait_lock(lock.fileno(), 'modem build lock')
        if (build / 'ready').exists():
            return
        started = build / 'started'
        if started.exists():
            raise RuntimeError('modem build failed in another unit process')
        started.touch()
        jobs = min(8, os.cpu_count() or 1)
        options = []
        if 'HARNESS_UNIT_DIR' in env:
            jobs = min(jobs, int(env.get('GALE_UNIT_WORKERS', '1')))
            options.append('-DM110_SERIAL_TESTS=ON')
        from load_guard import guarded_build
        with guarded_build(env, SOURCE.parents[1], 'm110-modem', jobs, unit=True) as cap:
            subprocess.run(['cmake', '-S', SOURCE, '-B', build, '-DCMAKE_BUILD_TYPE=Release',
                            f'-DPython3_EXECUTABLE={sys.executable}', *options], check=True, env=env)
            subprocess.run(['cmake', '--build', build, '--parallel', str(cap)], check=True, env=env)
        (build / 'ready').touch()


def main(group):
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    with tempfile.TemporaryDirectory() as scratch:
        build = Path(env.get('HARNESS_UNIT_DIR', scratch)).resolve() / 'm110'
        build_once(build, env)
        # Each CTest process needs private Testing logs and temporary files.
        directory = Path(scratch)
        (directory / 'CTestTestfile.cmake').write_text(f'subdirs("{build}")\n')
        jobs, cases = GROUPS[group]
        if 'HARNESS_UNIT_DIR' in env:
            jobs = 1
        select = ['ctest', '-R', '^(' + '|'.join(cases) + ')$']
        listing = subprocess.check_output([*select, '-N'], cwd=directory, env=env, text=True)
        if f'Total Tests: {len(cases)}' != listing.strip().splitlines()[-1]:
            raise RuntimeError(f'Expected {len(cases)} {group} cases, got {listing}')
        # Protect the real-time LAN carrier timing checks.
        prefix = [] if group == 'lan' else ['nice', '-n', '10']
        return subprocess.call([*prefix, *select, '-j', str(jobs), '--output-on-failure'],
                               cwd=directory, env=env)
