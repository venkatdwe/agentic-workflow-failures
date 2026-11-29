"""Run a lab script and kill it from outside, mid-step.

    python3 crash.py pipeline.py --mode naive --crash-at 4 --attempt 1

Starts the script as a child process and waits. When the child reaches its
crash point (its effect has landed, nothing has recorded it), it says so, and
this process sends it SIGKILL: the same signal an out-of-memory killer or a
`kill -9` sends. The child gets no chance to clean up.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from crashpoint import MARKER_ENV


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    marker = Path(tempfile.gettempdir()) / f"lab-crash-{os.getpid()}"
    marker.unlink(missing_ok=True)
    env = {**os.environ, MARKER_ENV: str(marker)}
    child = subprocess.Popen([sys.executable, "-u", *sys.argv[1:]], env=env)

    while child.poll() is None and not marker.exists():
        time.sleep(0.02)
    if child.poll() is not None:
        marker.unlink(missing_ok=True)
        return child.returncode

    child.kill()                         # SIGKILL on Linux and macOS
    child.wait()
    marker.unlink(missing_ok=True)
    print("  crash.py: kill -9 sent. The effect landed; nothing recorded it.")
    return 137


if __name__ == "__main__":
    raise SystemExit(main())
