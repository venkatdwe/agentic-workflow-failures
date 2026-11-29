"""Where the crash lands, and who pulls the trigger.

A step calls `crash_here()` at the worst possible moment: its effect has landed
in the outside world, and nothing has recorded it yet.

Run under crash.py (the recipes do), the process tells crash.py it has reached
that moment and waits; crash.py kills it from outside with SIGKILL, the way an
out-of-memory killer or a deploy does. No cleanup and no flush, because the
process never gets to run another line.

Run on its own, with no crash.py watching, it kills itself the same way, so the
plain commands in the README still crash at the same spot.
"""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path

MARKER_ENV = "LAB_CRASH_MARKER"


def crash_here() -> None:
    marker = os.environ.get(MARKER_ENV)
    if marker:
        Path(marker).write_text(str(os.getpid()))
        time.sleep(60)                  # never wakes up: SIGKILL arrives first
    if hasattr(signal, "SIGKILL"):
        os.kill(os.getpid(), signal.SIGKILL)
    os._exit(137)                       # Windows has no SIGKILL
