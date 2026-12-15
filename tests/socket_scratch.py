# SPDX-License-Identifier: GPL-3.0-or-later
"""Short runtime directories for local fixtures whose Unix sockets outgrow TMPDIR."""
import os
from pathlib import Path
import tempfile


def socket_scratch(path):
    """Return a caller-owned directory only if the longest socket path needs it."""
    if len(os.fsencode(path)) < 108:  # sun_path includes the terminating NUL
        return None
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    root = Path(runtime).resolve()
    if any(root.is_relative_to(base) for base in ("/tmp", "/var/tmp", "/dev/shm")):
        raise RuntimeError(f"unsafe socket directory: {root}")
    tmp = tempfile.TemporaryDirectory(prefix="rs.", dir=root)
    if len(os.fsencode(Path(tmp.name) / Path(path).name)) >= 108:
        tmp.cleanup()
        raise RuntimeError(f"runtime directory too long for Unix sockets: {root}")
    return tmp
