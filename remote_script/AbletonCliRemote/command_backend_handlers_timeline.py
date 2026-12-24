from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .command_backend_contract import CommandBackend
from .command_backend_validators import (
    _as_bool,
    _as_int,
    _invalid_argument,
    _locator_ref,
    _non_empty_string,
    _non_negative_float,
)
from .pending import PendingResult

Handler = Callable[[CommandBackend, dict[str, Any]], dict[str, Any]]


def _optional(args: dict[str, Any], name: str, parse: Callable[[str, Any], Any]) -> Any:
    raw = args.get(name)
    return None if raw is None else parse(name, raw)


def _require_any(command: str, values: dict[str, Any]) -> None:
    if all(value is None for value in values.values()):
        raise _invalid_argument(
            message=f"{command} requires at least one of {', '.join(values)}",
            hint="Pass the fields to change.",
        )


def _handle_locators_list(backend: CommandBackend, _args: dict[str, Any]) -> dict[str, Any]:
    return backend.locators_list()


def _handle_locator_add(backend: CommandBackend, args: dict[str, Any]) -> PendingResult:
    return backend.locator_add(
        _non_negative_float("time", args.get("time")),
        _optional(args, "name", _non_empty_string),
    )


def _handle_locator_rename(backend: CommandBackend, args: dict[str, Any]) -> dict[str, Any]:
    return backend.locator_rename(
        _locator_ref(args.get("locator_ref")), _non_empty_string("name", args.get("name"))
    )


def _handle_locator_delete(backend: CommandBackend, args: dict[str, Any]) -> PendingResult:
    return backend.locator_delete(_locator_ref(args.get("locator_ref")))


def _handle_locator_jump(
    backend: CommandBackend, args: dict[str, Any]
) -> dict[str, Any] | PendingResult:
    return backend.locator_jump(_locator_ref(args.get("locator_ref"), relative=True))


def _handle_transport_loop_get(backend: CommandBackend, _args: dict[str, Any]) -> dict[str, Any]:
    return backend.transport_loop_get()


def _handle_transport_loop_set(backend: CommandBackend, args: dict[str, Any]) -> PendingResult:
    start = _optional(args, "start", _non_negative_float)
    end = _optional(args, "end", _non_negative_float)
    enabled = _optional(args, "enabled", _as_bool)
    _require_any("transport loop set", {"start": start, "end": end, "enabled": enabled})
    return backend.transport_loop_set(start, end, enabled)


def _handle_transport_punch_get(backend: CommandBackend, _args: dict[str, Any]) -> dict[str, Any]:
    return backend.transport_punch_get()


def _handle_transport_punch_set(backend: CommandBackend, args: dict[str, Any]) -> PendingResult:
    punch_in = _optional(args, "punch_in", _as_bool)
    punch_out = _optional(args, "punch_out", _as_bool)
    _require_any("transport punch set", {"punch_in": punch_in, "punch_out": punch_out})
    return backend.transport_punch_set(punch_in, punch_out)


def _handle_transport_metronome_get(
    backend: CommandBackend, _args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_metronome_get()


def _handle_transport_metronome_set(
    backend: CommandBackend, args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_metronome_set(_as_bool("value", args.get("value")))


def _handle_transport_signature_get(
    backend: CommandBackend, _args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_signature_get()


def _handle_transport_signature_set(
    backend: CommandBackend, args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_signature_set(
        _as_int("numerator", args.get("numerator")),
        _as_int("denominator", args.get("denominator")),
    )


def _handle_transport_launch_quantization_get(
    backend: CommandBackend, _args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_launch_quantization_get()


def _handle_transport_launch_quantization_set(
    backend: CommandBackend, args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_launch_quantization_set(_non_empty_string("value", args.get("value")))


def _handle_transport_capture_midi(
    backend: CommandBackend, _args: dict[str, Any]
) -> dict[str, Any]:
    return backend.transport_capture_midi()


TIMELINE_HANDLERS: dict[str, Handler] = {
    "locators_list": _handle_locators_list,
    "locator_add": _handle_locator_add,
    "locator_rename": _handle_locator_rename,
    "locator_delete": _handle_locator_delete,
    "locator_jump": _handle_locator_jump,
    "transport_loop_get": _handle_transport_loop_get,
    "transport_loop_set": _handle_transport_loop_set,
    "transport_punch_get": _handle_transport_punch_get,
    "transport_punch_set": _handle_transport_punch_set,
    "transport_metronome_get": _handle_transport_metronome_get,
    "transport_metronome_set": _handle_transport_metronome_set,
    "transport_signature_get": _handle_transport_signature_get,
    "transport_signature_set": _handle_transport_signature_set,
    "transport_launch_quantization_get": _handle_transport_launch_quantization_get,
    "transport_launch_quantization_set": _handle_transport_launch_quantization_set,
    "transport_capture_midi": _handle_transport_capture_midi,
}
