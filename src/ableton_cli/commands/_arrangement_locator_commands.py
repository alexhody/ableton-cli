from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

import typer

from ..refs import build_locator_ref
from ._arrangement_specs import ArrangementCommandSpec
from ._validation import require_non_empty_string, require_non_negative_float

LOCATOR_LIST_SPEC = ArrangementCommandSpec(
    command_name="arrangement locator list", client_method="locators_list"
)
LOCATOR_ADD_SPEC = ArrangementCommandSpec(
    command_name="arrangement locator add", client_method="locator_add"
)
LOCATOR_RENAME_SPEC = ArrangementCommandSpec(
    command_name="arrangement locator rename", client_method="locator_rename"
)
LOCATOR_DELETE_SPEC = ArrangementCommandSpec(
    command_name="arrangement locator delete", client_method="locator_delete"
)
LOCATOR_JUMP_SPEC = ArrangementCommandSpec(
    command_name="arrangement locator jump", client_method="locator_jump"
)

LocatorIndexOption = Annotated[
    int | None, typer.Option("--index", help="Locator index in time order (0-based)")
]
LocatorNameOption = Annotated[str | None, typer.Option("--name", help="Exact locator name")]


def _valid_name(name: str) -> str:
    return require_non_empty_string("name", name, hint="Pass a non-empty locator name.")


def register_commands(
    locator_app: typer.Typer,
    *,
    run_client_command_spec: Callable[..., None],
) -> None:
    @locator_app.command("list")
    def arrangement_locator_list(ctx: typer.Context) -> None:
        """List the Arrangement's locators in time order."""
        run_client_command_spec(ctx, spec=LOCATOR_LIST_SPEC, args={})

    @locator_app.command("add")
    def arrangement_locator_add(
        ctx: typer.Context,
        time: Annotated[float, typer.Argument(help="Position in beats (>= 0)")],
        name: Annotated[str | None, typer.Option("--name", help="Locator name")] = None,
    ) -> None:
        """Add a locator while stopped. Live may snap it to its grid; the result says where."""
        run_client_command_spec(
            ctx,
            spec=LOCATOR_ADD_SPEC,
            args={"time": time, "name": name},
            method_kwargs=lambda: {
                "time": require_non_negative_float(
                    "time", time, hint="Use a non-negative beat position such as 0 or 32."
                ),
                "name": None if name is None else _valid_name(name),
            },
        )

    @locator_app.command("rename")
    def arrangement_locator_rename(
        ctx: typer.Context,
        new_name: Annotated[str, typer.Argument(help="New locator name")],
        index: LocatorIndexOption = None,
        name: LocatorNameOption = None,
    ) -> None:
        """Rename one locator."""
        run_client_command_spec(
            ctx,
            spec=LOCATOR_RENAME_SPEC,
            args={"new_name": new_name, "index": index, "name": name},
            method_kwargs=lambda: {
                "locator_ref": build_locator_ref(index=index, name=name),
                "name": _valid_name(new_name),
            },
        )

    @locator_app.command("delete")
    def arrangement_locator_delete(
        ctx: typer.Context,
        index: LocatorIndexOption = None,
        name: LocatorNameOption = None,
    ) -> None:
        """Delete one locator while stopped."""
        run_client_command_spec(
            ctx,
            spec=LOCATOR_DELETE_SPEC,
            args={"index": index, "name": name},
            method_kwargs=lambda: {"locator_ref": build_locator_ref(index=index, name=name)},
        )

    @locator_app.command("jump")
    def arrangement_locator_jump(
        ctx: typer.Context,
        index: LocatorIndexOption = None,
        name: LocatorNameOption = None,
        next_: Annotated[
            bool, typer.Option("--next", help="The first locator after the playhead")
        ] = False,
        previous: Annotated[
            bool, typer.Option("--previous", help="The last locator before the playhead")
        ] = False,
    ) -> None:
        """Move the playhead to a locator. During playback Live jumps at the launch quantization."""
        run_client_command_spec(
            ctx,
            spec=LOCATOR_JUMP_SPEC,
            args={"index": index, "name": name, "next": next_, "previous": previous},
            method_kwargs=lambda: {
                "locator_ref": build_locator_ref(
                    index=index, name=name, next_=next_, previous=previous
                )
            },
        )
