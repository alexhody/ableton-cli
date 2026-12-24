"""``transport loop|punch|metronome|signature|launch-quantization|capture-midi``."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated

import typer

from ._client_command_runner import ClientCommandSpec
from ._validation import (
    invalid_argument,
    require_bool_option,
    require_non_negative_float,
    require_positive_float,
)

CommandRunner = Callable[..., None]
Specs = Mapping[str, ClientCommandSpec]


def _optional_bool(name: str, value: str | None) -> bool | None:
    return None if value is None else require_bool_option(name, value)


def _loop_kwargs(start: float | None, end: float | None, enabled: str | None) -> dict[str, object]:
    if start is None and end is None and enabled is None:
        raise invalid_argument(
            message="transport loop set requires at least one of --start, --end, --enabled",
            hint="Pass the loop fields to change.",
        )
    if start is not None:
        require_non_negative_float("start", start, hint="Use a non-negative --start.")
    if end is not None:
        require_positive_float("end", end, hint="Use a positive --end.")
    if start is not None and end is not None and end <= start:
        raise invalid_argument(
            message=f"end must be greater than start, got {start} to {end}",
            hint="Pass an --end after --start.",
        )
    return {"start": start, "end": end, "enabled": _optional_bool("enabled", enabled)}


def _punch_kwargs(punch_in: str | None, punch_out: str | None) -> dict[str, object]:
    if punch_in is None and punch_out is None:
        raise invalid_argument(
            message="transport punch set requires at least one of --in, --out",
            hint="Pass --in true|false and/or --out true|false.",
        )
    return {
        "punch_in": _optional_bool("in", punch_in),
        "punch_out": _optional_bool("out", punch_out),
    }


def _signature_kwargs(signature: str) -> dict[str, object]:
    numerator, separator, denominator = signature.partition("/")
    if not (separator and numerator.isdecimal() and denominator.isdecimal()):
        raise invalid_argument(
            message=f"signature must look like 7/8, got {signature!r}",
            hint="Use <numerator>/<denominator>, for example 4/4.",
        )
    return {"numerator": int(numerator), "denominator": int(denominator)}


def _add_group(transport_app: typer.Typer, name: str, help_text: str) -> typer.Typer:
    group = typer.Typer(help=help_text, no_args_is_help=True)
    transport_app.add_typer(group, name=name)
    return group


def _register_getter(
    group: typer.Typer, *, spec: ClientCommandSpec, help_text: str, run: CommandRunner
) -> None:
    @group.command("get", help=help_text)
    def _get(ctx: typer.Context) -> None:
        run(ctx, spec=spec, args={})


def _register_loop(transport_app: typer.Typer, specs: Specs, run: CommandRunner) -> None:
    group = _add_group(transport_app, "loop", "Arrangement loop controls")
    _register_getter(
        group,
        spec=specs["transport loop get"],
        help_text="Read the Arrangement loop.",
        run=run,
    )

    @group.command("set")
    def transport_loop_set(
        ctx: typer.Context,
        start: Annotated[float | None, typer.Option("--start", help="Loop start in beats")] = None,
        end: Annotated[float | None, typer.Option("--end", help="Loop end in beats")] = None,
        enabled: Annotated[
            str | None, typer.Option("--enabled", help="Turn the loop on or off (true|false)")
        ] = None,
    ) -> None:
        """Move the Arrangement loop or turn it on or off. Unset fields keep their value."""
        run(
            ctx,
            spec=specs["transport loop set"],
            args={"start": start, "end": end, "enabled": enabled},
            method_kwargs=lambda: _loop_kwargs(start, end, enabled),
        )


def _register_punch(transport_app: typer.Typer, specs: Specs, run: CommandRunner) -> None:
    group = _add_group(transport_app, "punch", "Punch-in and punch-out controls")
    _register_getter(
        group,
        spec=specs["transport punch get"],
        help_text="Read the punch-in and punch-out switches.",
        run=run,
    )

    @group.command("set")
    def transport_punch_set(
        ctx: typer.Context,
        punch_in: Annotated[
            str | None, typer.Option("--in", help="Punch in at the loop start (true|false)")
        ] = None,
        punch_out: Annotated[
            str | None, typer.Option("--out", help="Punch out at the loop end (true|false)")
        ] = None,
    ) -> None:
        """Turn punch-in or punch-out on or off."""
        run(
            ctx,
            spec=specs["transport punch set"],
            args={"in": punch_in, "out": punch_out},
            method_kwargs=lambda: _punch_kwargs(punch_in, punch_out),
        )


def _register_metronome(transport_app: typer.Typer, specs: Specs, run: CommandRunner) -> None:
    group = _add_group(transport_app, "metronome", "Metronome controls")
    _register_getter(
        group,
        spec=specs["transport metronome get"],
        help_text="Read the metronome switch and the count-in length.",
        run=run,
    )

    @group.command("set")
    def transport_metronome_set(
        ctx: typer.Context,
        value: Annotated[str, typer.Argument(help="Metronome on or off (true|false)")],
    ) -> None:
        """Turn the metronome on or off."""
        run(
            ctx,
            spec=specs["transport metronome set"],
            args={"value": value},
            method_kwargs=lambda: {"value": require_bool_option("value", value, option=False)},
        )


def _register_signature(transport_app: typer.Typer, specs: Specs, run: CommandRunner) -> None:
    group = _add_group(transport_app, "signature", "Time signature controls")
    _register_getter(
        group,
        spec=specs["transport signature get"],
        help_text="Read the time signature.",
        run=run,
    )

    @group.command("set")
    def transport_signature_set(
        ctx: typer.Context,
        signature: Annotated[str, typer.Argument(help="Time signature such as 4/4 or 7/8")],
    ) -> None:
        """Set the time signature."""
        run(
            ctx,
            spec=specs["transport signature set"],
            args={"signature": signature},
            method_kwargs=lambda: _signature_kwargs(signature),
        )


def _register_launch_quantization(
    transport_app: typer.Typer, specs: Specs, run: CommandRunner
) -> None:
    group = _add_group(
        transport_app, "launch-quantization", "Global clip launch quantization controls"
    )
    _register_getter(
        group,
        spec=specs["transport launch-quantization get"],
        help_text="Read the global launch quantization.",
        run=run,
    )

    @group.command("set")
    def transport_launch_quantization_set(
        ctx: typer.Context,
        value: Annotated[
            str,
            typer.Argument(
                help="none, 8-bars, 4-bars, 2-bars, 1-bar, or a note value from 1/2 to 1/32; "
                "add T for a triplet, for example 1/8T"
            ),
        ],
    ) -> None:
        """Set the global launch quantization."""
        run(
            ctx,
            spec=specs["transport launch-quantization set"],
            args={"value": value},
            method_kwargs={"value": value},
        )


def register_commands(
    transport_app: typer.Typer, *, specs: Specs, run_client_command_spec: CommandRunner
) -> None:
    for register in (
        _register_loop,
        _register_punch,
        _register_metronome,
        _register_signature,
        _register_launch_quantization,
    ):
        register(transport_app, specs, run_client_command_spec)

    @transport_app.command("capture-midi")
    def transport_capture_midi(ctx: typer.Context) -> None:
        """Turn the MIDI you just played into a clip, like Live's Capture MIDI button."""
        run_client_command_spec(ctx, spec=specs["transport capture-midi"], args={})
