"""``lom``: the generic way into Live's API for what no other command covers."""

from __future__ import annotations

import json
from typing import Annotated, Any, NoReturn

import typer

from ..runtime import execute_command, get_client
from ._client_command_runner import CommandSpec, run_client_command_spec
from ._validation import invalid_argument, require_non_empty_string

lom_app = typer.Typer(
    help="Read, change and call any part of Live's API by path", no_args_is_help=True
)

LOM_GET_SPEC = CommandSpec(command_name="lom get", client_method="lom_get")
LOM_DESCRIBE_SPEC = CommandSpec(command_name="lom describe", client_method="lom_describe")
LOM_SET_SPEC = CommandSpec(command_name="lom set", client_method="lom_set")
LOM_CALL_SPEC = CommandSpec(command_name="lom call", client_method="lom_call")

PathArgument = Annotated[
    str,
    typer.Argument(help="Path from song or app, with 0-based indexes: song.tracks.0.name"),
]


def _valid_path(path: str) -> str:
    return require_non_empty_string("path", path, hint="Use a path such as song.tempo.")


def _reject_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not valid JSON")


def _parse_json(name: str, text: str, *, hint: str) -> Any:
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise invalid_argument(message=f"{name} is not valid JSON: {text}", hint=hint) from exc


def _parse_args(text: str) -> list[Any]:
    hint = "Pass a JSON array such as '[4.0]' or '[{\"$path\": \"song.tracks.0\"}]'."
    parsed = _parse_json("args-json", text, hint=hint)
    if not isinstance(parsed, list):
        raise invalid_argument(message=f"args-json must be a JSON array, got {text}", hint=hint)
    return parsed


def _run(ctx: typer.Context, spec: CommandSpec, args: dict[str, object], method_kwargs) -> None:  # noqa: ANN001
    run_client_command_spec(
        ctx,
        spec=spec,
        args=args,
        method_kwargs=method_kwargs,
        get_client_fn=get_client,
        execute_command_fn=execute_command,
    )


@lom_app.command("get")
def lom_get(ctx: typer.Context, path: PathArgument) -> None:
    """Read a property, an object's type and name, or a list."""
    _run(ctx, LOM_GET_SPEC, {"path": path}, lambda: {"path": _valid_path(path)})


@lom_app.command("describe")
def lom_describe(ctx: typer.Context, path: PathArgument) -> None:
    """List an object's properties and functions with Live's own documentation."""
    _run(ctx, LOM_DESCRIBE_SPEC, {"path": path}, lambda: {"path": _valid_path(path)})


@lom_app.command("set")
def lom_set(
    ctx: typer.Context,
    path: PathArgument,
    value: Annotated[
        str,
        typer.Argument(
            help='New value as JSON: 120.5, true, \'"text"\', or \'{"$path": "song.tracks.0"}\' '
            "for a Live object"
        ),
    ],
    string: Annotated[
        bool, typer.Option("--string", help="Use the value as plain text instead of JSON")
    ] = False,
) -> None:
    """Change a writable property and report the value Live then has."""

    def _method_kwargs() -> dict[str, object]:
        parsed = (
            value
            if string
            else _parse_json("value", value, hint="Add --string to pass the value as plain text.")
        )
        return {"path": _valid_path(path), "value": parsed}

    _run(ctx, LOM_SET_SPEC, {"path": path, "value": value, "string": string}, _method_kwargs)


@lom_app.command("call")
def lom_call(
    ctx: typer.Context,
    path: PathArgument,
    args_json: Annotated[
        str, typer.Option("--args-json", help="The function's arguments as a JSON array")
    ] = "[]",
) -> None:
    """Call a function. It can do anything Live's API can, including delete."""
    _run(
        ctx,
        LOM_CALL_SPEC,
        {"path": path, "args_json": args_json},
        lambda: {"path": _valid_path(path), "args": _parse_args(args_json)},
    )


def register(app: typer.Typer) -> None:
    app.add_typer(lom_app, name="lom")
