from __future__ import annotations

import json

import pytest
from test_device_control_cli import _invoke, _RecordingClient


@pytest.fixture
def client(monkeypatch) -> _RecordingClient:  # noqa: ANN001
    from ableton_cli.commands import lom

    recording = _RecordingClient()
    monkeypatch.setattr(lom, "get_client", lambda ctx: recording)
    return recording


@pytest.mark.parametrize(
    ("argv", "method", "kwargs"),
    [
        (["get", "song.tempo"], "lom_get", {"path": "song.tempo"}),
        (["describe", "song"], "lom_describe", {"path": "song"}),
        (["set", "song.tempo", "120.5"], "lom_set", {"path": "song.tempo", "value": 120.5}),
        (["set", "song.loop", "true"], "lom_set", {"path": "song.loop", "value": True}),
        (["set", "a.name", '"Bass"'], "lom_set", {"path": "a.name", "value": "Bass"}),
        (["set", "a.name", "808", "--string"], "lom_set", {"path": "a.name", "value": "808"}),
        (["call", "song.stop_playing"], "lom_call", {"path": "song.stop_playing", "args": []}),
        (
            ["call", "song.create_scene", "--args-json", "[-1]"],
            "lom_call",
            {"path": "song.create_scene", "args": [-1]},
        ),
    ],
)
def test_command_sends(runner, cli_app, client, argv, method, kwargs) -> None:
    result = _invoke(runner, cli_app, "lom", *argv)

    assert result.exit_code == 0, result.output
    assert client.calls == [(method, kwargs)]


@pytest.mark.parametrize(
    "argv",
    [
        ["get", " "],
        ["set", "a.name", "Bass"],
        ["set", "a.volume", "NaN"],
        ["call", "song.create_scene", "--args-json", "-1"],
        ["call", "song.create_scene", "--args-json", "[1"],
    ],
)
def test_command_rejects(runner, cli_app, client, argv) -> None:
    result = _invoke(runner, cli_app, "lom", *argv)

    assert json.loads(result.stdout)["error"]["code"] == "INVALID_ARGUMENT"
    assert client.calls == []


@pytest.mark.parametrize("argv", [["set", "song.tempo", "120"], ["call", "song.stop_playing"]])
def test_read_only_blocks_writes(runner, cli_app, argv) -> None:
    result = runner.invoke(cli_app, ["--output", "json", "--read-only", "lom", *argv])

    assert json.loads(result.stdout)["error"]["code"] == "READ_ONLY_VIOLATION"


def test_call_needs_confirmation_when_asked_for(runner, cli_app, client) -> None:
    result = runner.invoke(
        cli_app, ["--output", "json", "--require-confirmation", "lom", "call", "song.stop_playing"]
    )

    assert json.loads(result.stdout)["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert client.calls == []
