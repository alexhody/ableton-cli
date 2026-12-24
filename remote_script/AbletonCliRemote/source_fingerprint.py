"""Identifies the Remote Script source that Live has loaded.

Live reads the script only when it starts, so after an install the files on disk
and the running code differ until a restart. ``ableton_cli.installer`` computes
the same value from the files, and ``doctor`` compares the two.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def _source_fingerprint(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*.py"), key=lambda item: item.relative_to(directory).parts):
        digest.update("/".join(path.relative_to(directory).parts).encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


#: Computed on import, before a later install can change the files.
LOADED_SOURCE_FINGERPRINT = _source_fingerprint(Path(__file__).resolve().parent)
