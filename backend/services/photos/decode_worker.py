"""Image decode worker entry point (``fc-decode@.service``, ADR-022). Stub until P2 (US-012).

The socket unit is not enabled before P2; the real protocol (re-encode, EXIF strip, rlimits) lands
with the photo pipeline. This module exists so the unit's ExecStart path is final.
"""

from __future__ import annotations

import sys


def main() -> int:
    sys.stderr.write("decode worker is not implemented before P2\n")
    return 70  # EX_SOFTWARE


if __name__ == "__main__":
    raise SystemExit(main())
