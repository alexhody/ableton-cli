from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .command_backend_contract import CommandBackend
from .command_backend_validators import _invalid_argument, _non_empty_string
from .pending import PendingResult

Handler = Callable[[CommandBackend, dict[str, Any]], dict[str, Any]]


def _path(args: dict[str, Any]) -> str:
    return _non_empty_string("path", args.get("path"))


def _handle_lom_get(backend: CommandBackend, args: dict[str, Any]) -> dict[str, Any]:
    return backend.lom_get(_path(args))


def _handle_lom_describe(backend: CommandBackend, args: dict[str, Any]) -> dict[str, Any]:
    return backend.lom_describe(_path(args))


def _handle_lom_set(backend: CommandBackend, args: dict[str, Any]) -> PendingResult:
    if "value" not in args:
        raise _invalid_argument(message="value is required", hint="Pass the new value.")
    return backend.lom_set(_path(args), args["value"])


def _handle_lom_call(backend: CommandBackend, args: dict[str, Any]) -> dict[str, Any]:
    call_args = args.get("args")
    if not isinstance(call_args, list):
        raise _invalid_argument(
            message="args must be an array", hint="Pass the function's arguments as an array."
        )
    return backend.lom_call(_path(args), call_args)


LOM_HANDLERS: dict[str, Handler] = {
    "lom_get": _handle_lom_get,
    "lom_describe": _handle_lom_describe,
    "lom_set": _handle_lom_set,
    "lom_call": _handle_lom_call,
}
