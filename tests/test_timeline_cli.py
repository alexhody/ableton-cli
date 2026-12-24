"""CLI side of the locator and transport-setting commands."""

from __future__ import annotations

import json

import pytest
from test_device_control_cli import _invoke, _RecordingClient


@pytest.fixture
def client(monkeypatch) -> _RecordingClient:  # noqa: ANN001
    from ableton_cli.commands import arrangement, transport

    recording = _RecordingClient()
    for module in (arrangement, transport):
        monkeypatch.setattr(module, "get_client", lambda ctx: recording)
    return recording


@pytest.mark.parametrize(
    ("argv", "method", "kwargs"),
    [
        ("arrangement locator list", "locators_list", {}),
        ("arrangement locator add 32", "locator_add", {"time": 32.0, "name": None}),
        ("arrangement locator add 32 --name Drop", "locator_add", {"time": 32.0, "name": "Drop"}),
        (
            "arrangement locator rename Chorus --index 1",
            "locator_rename",
            {"locator_ref": {"mode": "index", "index": 1}, "name": "Chorus"},
        ),
        (
            "arrangement locator delete --name Drop",
            "locator_delete",
            {"locator_ref": {"mode": "name", "name": "Drop"}},
        ),
        ("arrangement locator jump --next", "locator_jump", {"locator_ref": {"mode": "next"}}),
        (
            "arrangement locator jump --previous",
            "locator_jump",
            {"locator_ref": {"mode": "previous"}},
        ),
        ("transport loop get", "transport_loop_get", {}),
        (
            "transport loop set --start 8 --end 24 --enabled true",
            "transport_loop_set",
            {"start": 8.0, "end": 24.0, "enabled": True},
        ),
        (
            "transport loop set --enabled off",
            "transport_loop_set",
            {"start": None, "end": None, "enabled": False},
        ),
        ("transport punch get", "transport_punch_get", {}),
        (
            "transport punch set --in true",
            "transport_punch_set",
            {"punch_in": True, "punch_out": None},
        ),
        ("transport metronome get", "transport_metronome_get", {}),
        ("transport metronome set true", "transport_metronome_set", {"value": True}),
        ("transport signature get", "transport_signature_get", {}),
        (
            "transport signature set 7/8",
            "transport_signature_set",
            {"numerator": 7, "denominator": 8},
        ),
        ("transport launch-quantization get", "transport_launch_quantization_get", {}),
        (
            "transport launch-quantization set 1/4",
            "transport_launch_quantization_set",
            {"value": "1/4"},
        ),
        ("transport capture-midi", "transport_capture_midi", {}),
    ],
)
def test_command_sends(runner, cli_app, client, argv, method, kwargs) -> None:
    result = _invoke(runner, cli_app, *argv.split())

    assert result.exit_code == 0, result.output
    assert client.calls == [(method, kwargs)]


@pytest.mark.parametrize(
    "argv",
    [
        "arrangement locator add -- -1",
        "arrangement locator delete",
        "arrangement locator delete --index 0 --name Drop",
        "arrangement locator delete --index -1",
        "arrangement locator jump",
        "arrangement locator jump --next --previous",
        "arrangement locator jump --index 0 --next",
        "transport loop set",
        "transport loop set --start 8 --end 8",
        "transport loop set --enabled maybe",
        "transport punch set",
        "transport metronome set maybe",
        "transport signature set 7",
        "transport signature set 7/x",
    ],
)
def test_command_rejects(runner, cli_app, client, argv) -> None:
    result = _invoke(runner, cli_app, *argv.split())

    assert result.exit_code != 0
    assert json.loads(result.stdout)["error"]["code"] == "INVALID_ARGUMENT"
    assert client.calls == []
