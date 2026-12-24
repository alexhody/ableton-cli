"""Read, change and call any part of Live's API by path, such as ``song.tracks.0.name``.

A path reaches only the public properties and functions of Live's own objects.
Live's API also hands out plain Python objects (``app.control_surfaces``), and
from one of those, or any underscore name, a caller could reach Python's
internals and run arbitrary code. So each step is looked up on the object's
Boost.Python type, and a value that is not Live's ends the path.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ..pending import PendingResult
from .base import CommandError, _invalid_argument

_BOOST_MODULE = "Boost.Python"
_SCALARS = (bool, int, float, str, type(None))
_MAX_LIST_ITEMS = 500
_SETTLE_TIMEOUT_SECONDS = 0.5
# Every command already runs inside one undo step.
_UNDO_FUNCTIONS = frozenset({"begin_undo_step", "end_undo_step", "undo", "redo"})
_LISTENER_SUFFIX = "_listener"


def _is_boost_type(cls: type, name: str) -> bool:
    return any(base.__module__ == _BOOST_MODULE and base.__name__ == name for base in cls.__mro__)


def _is_live_object(value: Any) -> bool:
    return _is_boost_type(type(value), "instance")


def _is_live_list(value: Any) -> bool:
    if isinstance(value, (list, tuple)):
        return True
    # Live's iterators have a length but no index access.
    return _is_live_object(value) and all(
        hasattr(type(value), name) for name in ("__len__", "__getitem__")
    )


def _type_name(value: Any) -> str:
    cls = type(value)
    return cls.__name__ if cls.__module__ == "builtins" else f"{cls.__module__}.{cls.__name__}"


def _live_property(owner: Any, name: str) -> property | None:
    """The property Live declares, never an attribute stored on a Python wrapper."""
    if name.startswith("_") or not _is_live_object(owner):
        return None
    attribute = getattr(type(owner), name, None)
    return attribute if isinstance(attribute, property) else None


def _is_live_function(owner: Any, name: str) -> bool:
    if name.startswith("_") or not _is_live_object(owner):
        return False
    if name in _UNDO_FUNCTIONS or name.endswith(_LISTENER_SUFFIX):
        return False
    return _is_boost_type(type(getattr(type(owner), name, None)), "function")


def _guarded(path: str, action: Callable[[], Any]) -> Any:
    """Run one Live API access and report Live's own refusal, whatever its type."""
    try:
        return action()
    except CommandError:
        raise
    except Exception as exc:  # noqa: BLE001 - Boost.Python raises its own types
        text = " ".join(str(exc).split())
        raise _invalid_argument(
            message=f"Live refused {path}: {text}",
            hint="Check the types and functions with 'lom describe' on the parent path.",
        ) from exc


def _summary(value: Any) -> Any:
    """A JSON value for something inside a result: a scalar, or what an object is."""
    if isinstance(value, _SCALARS):
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        return int(value) if _is_boost_type(type(value), "enum") else value
    if isinstance(value, (list, tuple)):
        return [_summary(item) for item in value]
    if not _is_live_object(value):
        return {"type": "not_a_live_object"}
    summary: dict[str, Any] = {"type": _type_name(value)}
    # Notes, routing types and the like are plain records, so show their fields.
    is_record = not any(base.__name__ == "LomObject" for base in type(value).__mro__)
    for name in dir(type(value)) if is_record else ("name",):
        if _live_property(value, name) is None:
            continue
        try:
            field = getattr(value, name)
        except Exception:  # noqa: BLE001 - not every object has every property
            continue
        if isinstance(field, _SCALARS):
            summary[name] = _summary(field)
    return summary


def _payload(path: str, value: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"path": path, "type": _type_name(value)}
    if _is_live_list(value):
        count = len(value)
        payload["value"] = [_summary(value[index]) for index in range(min(count, _MAX_LIST_ITEMS))]
        payload["count"] = count
        payload["truncated"] = count > _MAX_LIST_ITEMS
        return payload
    payload["value"] = _summary(value)
    if _is_boost_type(type(value), "enum"):
        payload["enum"] = str(value.name)
    return payload


def _paragraph(text: str) -> str:
    return " ".join(text.strip().split("\n\n")[0].split())


def _describe_function(name: str, doc: str) -> dict[str, Any]:
    """Boost.Python docs hold the signature line, the text, then the C++ signature."""
    signature, _, text = doc.strip().partition("\n")
    text = text.split("C++ signature")[0]
    return {
        "name": name,
        "signature": signature.strip().removesuffix(":").strip(),
        "doc": _paragraph(text),
    }


class LiveBackendLomMixin:
    def _lom_split(self, path: str) -> tuple[Any, list[str]]:
        root, *segments = path.split(".")
        if root == "song":
            return self._ctx._song(), segments
        if root == "app":
            return self._ctx._application(), segments
        raise _invalid_argument(
            message=f"Path must start with song or app, got {path!r}",
            hint="Use a path such as song.tracks.0.name or app.view.",
        )

    def _lom_step(self, owner: Any, segment: str, path: str) -> Any:
        if segment.isdecimal() and _is_live_list(owner):
            index = int(segment)
            if index >= len(owner):
                raise _invalid_argument(
                    message=f"Index {index} is out of range in {path} ({len(owner)} items)",
                    hint="Read the list itself to see its items.",
                )
            value = owner[index]
        elif _live_property(owner, segment) is not None:
            value = getattr(owner, segment)
        else:
            reason = "is a function" if _is_live_function(owner, segment) else "does not exist"
            raise _invalid_argument(
                message=f"{segment!r} in {path} {reason}",
                hint="List what an object has with 'lom describe', and run functions with "
                "'lom call'.",
            )
        if not isinstance(value, _SCALARS) and not _is_live_list(value):
            if not _is_live_object(value):
                raise _invalid_argument(
                    message=f"{segment!r} in {path} is not one of Live's own objects",
                    hint="Paths stay inside Live's API.",
                )
        return value

    def _lom_walk(self, path: str, value: Any, segments: list[str]) -> Any:
        for segment in segments:
            owner = value
            value = _guarded(
                path, lambda owner=owner, step=segment: self._lom_step(owner, step, path)
            )
        return value

    def _lom_resolve(self, path: str) -> Any:
        root, segments = self._lom_split(path)
        return self._lom_walk(path, root, segments)

    def _lom_owner(self, path: str) -> tuple[Any, str]:
        root, segments = self._lom_split(path)
        if not segments:
            raise _invalid_argument(
                message=f"{path} is an object, not a property or function",
                hint="Add the property or function name, such as song.tempo.",
            )
        return self._lom_walk(path, root, segments[:-1]), segments[-1]

    def _lom_argument(self, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        target = value.get("$path")
        if set(value) != {"$path"} or not isinstance(target, str):
            raise _invalid_argument(
                message='An object value must have the form {"$path": "song.tracks.0"}',
                hint="Pass a scalar, a list, or a path to one of Live's objects.",
            )
        return self._lom_resolve(target)

    def _lom_equal(self, requested: Any, actual: Any) -> bool:
        if _is_live_object(requested):
            if self._ctx._live_ptr(requested) is None:
                # Records such as routing types have no identity, only fields.
                return _summary(requested) == _summary(actual)
            return self._ctx._same_live_object(requested, actual)
        if isinstance(requested, (int, float)) and isinstance(actual, (int, float)):
            # Live stores most numbers as 32-bit floats.
            return math.isclose(requested, actual, rel_tol=1e-6, abs_tol=1e-6)
        return requested == actual

    def lom_get(self, path: str) -> dict[str, Any]:
        value = self._lom_resolve(path)
        return _guarded(path, lambda: _payload(path, value))

    def lom_describe(self, path: str) -> dict[str, Any]:
        value = self._lom_resolve(path)
        if not _is_live_object(value):
            raise _invalid_argument(
                message=f"{path} is a value, not an object",
                hint="Read it with 'lom get'.",
            )
        properties: list[dict[str, Any]] = []
        functions: list[dict[str, Any]] = []
        for name in dir(type(value)):
            declared = _live_property(value, name)
            if declared is not None:
                doc = _paragraph(declared.__doc__ or "")
                properties.append({"name": name, "writable": declared.fset is not None, "doc": doc})
            elif _is_live_function(value, name):
                doc = getattr(type(value), name).__doc__ or ""
                functions.append(_describe_function(name, doc))
        return {
            "path": path,
            "type": _type_name(value),
            "properties": properties,
            "functions": functions,
        }

    def lom_set(self, path: str, value: Any) -> PendingResult:
        owner, name = self._lom_owner(path)
        declared = _live_property(owner, name)
        # Live accepts and drops a write to a name it does not have.
        if declared is None or declared.fset is None:
            raise _invalid_argument(
                message=f"{path} is not a writable property",
                hint="List writable properties with 'lom describe' on the parent path.",
            )
        target = self._lom_argument(value)
        _guarded(path, lambda: setattr(owner, name, target))

        def settled() -> bool:
            try:
                return self._lom_equal(target, getattr(owner, name))
            except Exception:  # noqa: BLE001 - result() reports it
                return True

        def result() -> dict[str, Any]:
            payload = _guarded(path, lambda: _payload(path, getattr(owner, name)))
            payload["requested"] = value
            payload["warnings"] = [] if settled() else ["value_differs_from_requested"]
            return payload

        # Live applies some properties only after this tick.
        return PendingResult(ready=settled, result=result, timeout_s=_SETTLE_TIMEOUT_SECONDS)

    def lom_call(self, path: str, args: list[Any]) -> dict[str, Any]:
        owner, name = self._lom_owner(path)
        if name in _UNDO_FUNCTIONS:
            raise _invalid_argument(
                message=f"{name} cannot be called here: each command is its own undo step",
                hint="Use 'song undo' or 'song redo'.",
            )
        if not _is_live_function(owner, name):
            raise _invalid_argument(
                message=f"{path} is not a callable Live function",
                hint="List functions with 'lom describe' on the parent path.",
            )
        arguments = [self._lom_argument(item) for item in args]
        return _guarded(path, lambda: _payload(path, getattr(owner, name)(*arguments)))
