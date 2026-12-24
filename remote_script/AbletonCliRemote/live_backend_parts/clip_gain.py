"""Clip gain in dB.

``Clip.gain`` is the position of a 0-1 control, not a linear factor: 0.4 is 0 dB
and 1.0 is +24 dB. The curve below was measured on Live 12.4, where it matches
``Clip.gain_display_string`` from -41 dB up; lower positions fall off faster.
"""

from __future__ import annotations

import math
from typing import Any

from ..command_backend_contract import CommandError, RemoteErrorCode
from .base import _not_supported_by_live_api

_UNITY_POSITION = 0.4
_DB_PER_POSITION_ABOVE_UNITY = 40.0
# Below unity: dB = -(200 x^2 + 42 x), where x is the distance below unity.
_QUADRATIC, _LINEAR = 200.0, 42.0
#: Live displays three digits, so its text is up to 0.05 dB away from the value.
_DISPLAY_TOLERANCE_DB = 0.1


def _position_for_db(db: float) -> float:
    if db >= 0:
        return _UNITY_POSITION + db / _DB_PER_POSITION_ABOVE_UNITY
    root = math.sqrt(_LINEAR**2 - 4 * _QUADRATIC * db)
    return _UNITY_POSITION - (root - _LINEAR) / (2 * _QUADRATIC)


def displayed_gain_db(clip: Any) -> float | None:
    """The gain Live displays, or None for silence ("-inf dB")."""
    value = float(str(clip.gain_display_string).split()[0])
    return value if math.isfinite(value) else None


def set_clip_gain_db(clip: Any, db: float) -> dict[str, float | None]:
    """Set the gain and return what Live then has; undo it if Live displays another value."""
    if not hasattr(clip, "gain") or not hasattr(clip, "gain_display_string"):
        raise _not_supported_by_live_api(
            message="Clip gain API is not available in Live API",
            hint="Use a Live version exposing clip.gain and clip.gain_display_string.",
        )
    previous = clip.gain
    clip.gain = _position_for_db(db)
    displayed = displayed_gain_db(clip)
    if displayed is None or abs(displayed - db) > _DISPLAY_TOLERANCE_DB:
        clip.gain = previous
        raise CommandError(
            code=RemoteErrorCode.INTERNAL_ERROR,
            message=f"Live showed {displayed} dB after setting the clip gain to {db} dB",
            hint="The gain was put back. This Live version may scale clip gain differently.",
            details={"requested_db": db, "displayed_db": displayed},
        )
    return {"gain_db": displayed, "gain": float(clip.gain)}
