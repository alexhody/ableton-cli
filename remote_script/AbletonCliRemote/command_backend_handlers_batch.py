from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from time import monotonic
from typing import Any

from .command_backend_contract import CommandBackend, CommandError
from .command_backend_validators import _invalid_argument, _non_empty_string
from .pending import PendingResult

Handler = Callable[[CommandBackend, dict[str, Any]], dict[str, Any] | PendingResult]
DispatchCallable = Callable[[CommandBackend, str, dict[str, Any]], dict[str, Any] | PendingResult]


def _parse_batch_steps(args: dict[str, Any]) -> list[dict[str, Any]]:
    raw_steps = args.get("steps")
    if not isinstance(raw_steps, list):
        raise _invalid_argument(
            message="steps must be an array",
            hint="Pass a JSON array of step objects.",
        )
    if not raw_steps:
        raise _invalid_argument(
            message="steps must not be empty",
            hint="Provide at least one step.",
        )

    steps: list[dict[str, Any]] = []
    for index, item in enumerate(raw_steps):
        steps.append(_parse_batch_step(index=index, item=item))
    return steps


def _parse_batch_step(*, index: int, item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise _invalid_argument(
            message=f"steps[{index}] must be an object",
            hint="Each step must include name and optional args.",
        )

    name = _non_empty_string("name", item.get("name"))
    if name == "execute_batch":
        raise _invalid_argument(
            message="steps[].name cannot be execute_batch",
            hint="Nested batch execution is not supported.",
        )

    raw_args = item.get("args", {})
    if not isinstance(raw_args, dict):
        raise _invalid_argument(
            message=f"steps[{index}].args must be an object",
            hint="Pass args as a JSON object.",
        )

    return {"name": name, "args": raw_args}


class _BatchRun:
    """Runs steps in order, stopping at each one that Live finishes on a later tick."""

    def __init__(
        self, *, backend: CommandBackend, dispatch: DispatchCallable, steps: list[dict[str, Any]]
    ) -> None:
        self._backend = backend
        self._dispatch = dispatch
        self._steps = steps
        self._results: list[dict[str, Any]] = []
        self._waiting: PendingResult | None = None
        self._wait_deadline = 0.0
        self._error: Exception | None = None

    def advance(self, edit_scope: Callable[[], AbstractContextManager[None]]) -> bool:
        """Run as far as possible now; return whether the batch is over.

        A failure is kept for :meth:`result`, so this never raises.
        """
        try:
            return self._run_steps(edit_scope)
        except CommandError as exc:
            self._error = self._step_error(exc)
        except Exception as exc:  # noqa: BLE001 - raised by result()
            self._error = exc
        # The step before the failed one may still have to clean up.
        return self._waiting is None

    def _run_steps(self, edit_scope: Callable[[], AbstractContextManager[None]]) -> bool:
        if self._waiting is not None:
            return self._finish_waiting(self._waiting)
        while len(self._results) < len(self._steps):
            if not self._run_next_step(edit_scope):
                return False
        return True

    def _finish_waiting(self, waiting: PendingResult) -> bool:
        if not waiting.ready() and monotonic() < self._wait_deadline:
            return False
        self._waiting = None
        result = waiting.resolve()
        if self._error is not None:
            return True
        self._record(result)
        # Reading the result can write too: a locator step puts the playhead
        # back, which the next step sees only on the next tick.
        return len(self._results) == len(self._steps)

    def _run_next_step(self, edit_scope: Callable[[], AbstractContextManager[None]]) -> bool:
        """Run one step; return whether the step after it can run on this tick."""
        step = self._steps[len(self._results)]
        with edit_scope():
            result = self._dispatch(self._backend, step["name"], dict(step["args"]))
        if not isinstance(result, PendingResult):
            self._waiting = None
            self._record(result)
            return True
        # Live applies the change once this tick returns.
        self._waiting = result
        self._wait_deadline = monotonic() + result.timeout_s
        if result.early_result is None or not self._next_step_repeats():
            return False
        self._record(result.early_result)
        return True

    def result(self) -> dict[str, Any]:
        if self._error is not None:
            raise self._error
        return {"step_count": len(self._steps), "stopped_at": None, "results": self._results}

    def _next_step_repeats(self) -> bool:
        index = len(self._results)
        names = [step["name"] for step in self._steps[index : index + 2]]
        return len(names) == 2 and names[0] == names[1]

    def _record(self, result: dict[str, Any]) -> None:
        index = len(self._results)
        self._results.append({"index": index, "name": self._steps[index]["name"], "result": result})

    def _step_error(self, exc: CommandError) -> CommandError:
        index = len(self._results)
        name = self._steps[index]["name"]
        return CommandError(
            code="BATCH_STEP_FAILED",
            message=f"Batch step failed at index {index}: {name}",
            hint="Inspect error.details for failed step context.",
            details={
                "failed_step_index": index,
                "failed_step_name": name,
                "failed_error": {
                    "code": exc.code,
                    "message": exc.message,
                    "hint": exc.hint,
                    "details": exc.details,
                },
                "results": self._results,
            },
        )


def make_execute_batch_handler(dispatch_command: DispatchCallable) -> Handler:
    def _handle_execute_batch(
        backend: CommandBackend, args: dict[str, Any]
    ) -> dict[str, Any] | PendingResult:
        run = _BatchRun(backend=backend, dispatch=dispatch_command, steps=_parse_batch_steps(args))
        # The caller's undo step already covers the steps that run now.
        if run.advance(nullcontext):
            return run.result()
        pending = PendingResult(
            ready=lambda: run.advance(pending.edit_scope),
            result=run.result,
            # Each step has its own timeout, so the batch as a whole needs none.
            timeout_s=float("inf"),
        )
        return pending

    return _handle_execute_batch
