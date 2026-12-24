"""Tell whether two Python objects stand for the same Live object.

Live hands out a new Python wrapper on every access, so ``is`` never matches the
same track or device twice. ``_live_ptr`` is the address of the underlying Live
object and stays the same across wrappers.
"""

from __future__ import annotations

from typing import Any


def unwrap_live_object(target: Any) -> Any:
    return getattr(target, "_target", target)


def live_ptr(target: Any) -> int | None:
    ptr = getattr(unwrap_live_object(target), "_live_ptr", None)
    return ptr if isinstance(ptr, int) else None


def same_live_object(left: Any, right: Any) -> bool:
    left, right = unwrap_live_object(left), unwrap_live_object(right)
    if left is right:
        return True
    left_ptr = live_ptr(left)
    return left_ptr is not None and left_ptr == live_ptr(right)
