from __future__ import annotations

from remote_script.AbletonCliRemote.control_surface import AbletonCliRemoteSurface
from tools.latency_probe import _CInstanceStub


def test_latency_probe_stub_runs_the_command_it_measures() -> None:
    stub = _CInstanceStub()
    surface = AbletonCliRemoteSurface.__new__(AbletonCliRemoteSurface)
    surface.song = stub.song  # type: ignore[method-assign]

    with surface._undo_step("song_info", {}):
        pass
