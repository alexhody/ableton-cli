"""Locators and transport settings, against a song that behaves like Live 12.4.

Live applies playhead, loop on/off and punch writes only after the tick ends,
snaps new locators to its grid, and ``set_or_delete_cue`` is a toggle. Adding an
Arrangement clip while stopped moves the playhead to it, also after the tick.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_live_backend import _LoopEndIgnoringArrangementAudioClip, _Song, _SurfaceStub, _Track

from remote_script.AbletonCliRemote.command_backend import CommandError, dispatch_command
from remote_script.AbletonCliRemote.live_backend import LiveBackend
from remote_script.AbletonCliRemote.pending import PendingResult

_DEFERRED = ("current_song_time", "loop", "punch_in", "punch_out")
_GRID = 0.25


class _Cue:
    def __init__(self, song: _TimelineSong, time: float, name: str) -> None:
        self._song = song
        self._time = time
        self.name = name

    @property
    def time(self) -> float:
        return self._time

    def jump(self) -> None:
        self._song.current_song_time = self._time


class _TimelineTrack(_Track):
    song: _TimelineSong

    def create_midi_clip(self, start_time: float, length: float) -> None:
        _Track.create_midi_clip(self, start_time, length)
        self.song.clip_added_at = start_time

    def create_audio_clip(self, path: str, start_time: float) -> None:
        _Track.create_audio_clip(self, path, start_time)
        self.song.clip_added_at = start_time


class _TimelineSong(_Song):
    def __init__(self) -> None:
        object.__setattr__(self, "_waiting", {})
        object.__setattr__(self, "_deferring", False)
        super().__init__()
        self.song_length = 232.0
        self.loop, self._loop_start, self._loop_length = False, 8.0, 16.0
        self.punch_in = self.punch_out = self.metronome = False
        self.clip_trigger_quantization = 4
        self.can_capture_midi = False
        self.capture_calls = 0
        self.cue_points: list[_Cue] = []
        self._history: list[list[tuple[float, str]]] = []
        self.undo_steps = 0
        self.clip_added_at: float | None = None
        self.tracks = [
            _TimelineTrack(name="MIDI", has_audio_input=False, has_midi_input=True),
            _TimelineTrack(name="Audio", has_audio_input=True, has_midi_input=False),
        ]
        for track in self.tracks:
            track.song = self
        object.__setattr__(self, "_deferring", True)

    def __setattr__(self, name: str, value: Any) -> None:
        if self._deferring and name in _DEFERRED:
            self._waiting[name] = value
            return
        object.__setattr__(self, name, value)

    def tick(self) -> None:
        for name, value in self._waiting.items():
            object.__setattr__(self, name, value)
        self._waiting.clear()
        # This wins over a playhead write from the tick that added the clip.
        if self.clip_added_at is not None and not self.is_playing:
            object.__setattr__(self, "current_song_time", self.clip_added_at)
        self.clip_added_at = None

    count_in_duration = property(lambda self: 3)
    loop_start = property(lambda self: self._loop_start)
    loop_length = property(lambda self: self._loop_length)

    @loop_start.setter
    def loop_start(self, value: float) -> None:
        if value + self._loop_length > self.song_length:
            raise RuntimeError("Cannot set the Loopstart behind the Songlength")
        self._loop_start = value

    @loop_length.setter
    def loop_length(self, value: float) -> None:
        if self._loop_start + value > self.song_length:
            raise RuntimeError("Cannot set the Loop behind the song length")
        self._loop_length = max(1.0, value)

    def begin_undo_step(self) -> None:
        self._history.append([(cue.time, cue.name) for cue in self.cue_points])

    def end_undo_step(self) -> None:
        self.undo_steps += 1

    def undo(self) -> None:
        self.cue_points = [_Cue(self, *entry) for entry in self._history.pop()]

    def set_or_delete_cue(self) -> None:
        if self.is_playing:
            return
        exact = [cue for cue in self.cue_points if cue.time == self.current_song_time]
        snapped = round(self.current_song_time / _GRID) * _GRID
        found = exact or [cue for cue in self.cue_points if cue.time == snapped]
        if found:
            self.cue_points.remove(found[0])
        else:
            self.cue_points.append(_Cue(self, snapped, str(len(self.cue_points) + 1)))

    def capture_midi(self) -> None:
        self.capture_calls += 1


@pytest.fixture
def song() -> _TimelineSong:
    return _TimelineSong()


@pytest.fixture
def backend(song: _TimelineSong) -> LiveBackend:
    surface = _SurfaceStub()
    surface._song_obj = song
    return LiveBackend(surface)


def _run(backend: LiveBackend, command: str, /, **args: Any) -> dict[str, Any]:
    """Dispatch a command and answer it the way the server does, a tick later if needed."""
    result = dispatch_command(backend, command, args)
    if isinstance(result, PendingResult):
        backend.context._song().tick()
        assert result.ready()
        result = result.resolve()
    backend.context._song().tick()
    return result


def _error(backend: LiveBackend, command: str, /, **args: Any) -> CommandError:
    with pytest.raises(CommandError) as exc_info:
        _run(backend, command, **args)
    backend.context._song().tick()
    return exc_info.value


def _locators(backend: LiveBackend) -> list[tuple[int, str, float]]:
    listed = _run(backend, "locators_list")
    assert listed["locator_count"] == len(listed["locators"])
    return [(item["index"], item["name"], item["time"]) for item in listed["locators"]]


def _index(index: int) -> dict[str, Any]:
    return {"mode": "index", "index": index}


def _name(name: str) -> dict[str, Any]:
    return {"mode": "name", "name": name}


def test_locators_are_listed_in_time_order(backend) -> None:
    _run(backend, "locator_add", time=32.0, name="Drop")
    _run(backend, "locator_add", time=8.0, name="Intro")

    assert _locators(backend) == [(0, "Intro", 8.0), (1, "Drop", 32.0)]


def test_locator_add_restores_the_playhead_and_is_one_undo_step(backend, song) -> None:
    result = _run(backend, "locator_add", time=32.0, name="Drop")

    assert result == {
        "locator": {"index": 0, "name": "Drop", "time": 32.0},
        "requested_time": 32.0,
        "locator_count": 1,
        "warnings": [],
    }
    assert song.current_song_time == 4.0
    assert song.undo_steps == 1


def test_locator_add_reports_where_live_snapped_it(backend) -> None:
    result = _run(backend, "locator_add", time=10.3, name=None)

    assert result["locator"] == {"index": 0, "name": "1", "time": 10.25}
    assert result["warnings"] == ["locator_snapped_to_grid"]


@pytest.mark.parametrize("time", [10.25, 10.3])
def test_locator_add_never_deletes_the_locator_already_there(backend, song, time) -> None:
    _run(backend, "locator_add", time=10.25, name="Keep")

    assert _error(backend, "locator_add", time=time, name="New").code == "INVALID_ARGUMENT"
    assert _locators(backend) == [(0, "Keep", 10.25)]
    assert song.current_song_time == 4.0


def test_locator_add_rejects_a_time_past_the_song_end(backend, song) -> None:
    error = _error(backend, "locator_add", time=5000.0, name=None)

    assert error.code == "INVALID_ARGUMENT"
    assert song.current_song_time == 4.0


def test_a_failed_locator_command_puts_the_playhead_back(backend, song) -> None:
    song.current_song_time = 8.0
    song.tick()
    pending = dispatch_command(backend, "locator_add", {"time": 16.0, "name": None})
    song.current_song_time = 12.0  # Live put the playhead somewhere else
    song.tick()

    with pytest.raises(CommandError):
        pending.resolve()
    song.tick()

    assert song.current_song_time == 8.0
    assert song.cue_points == []


def test_locator_add_fails_when_the_playhead_does_not_move(backend, song) -> None:
    pending = dispatch_command(backend, "locator_add", {"time": 32.0, "name": None})
    song._waiting.clear()

    with pytest.raises(CommandError):
        pending.resolve()
    assert song.cue_points == []


@pytest.mark.parametrize(
    ("name", "args"),
    [("locator_add", {"time": 32.0}), ("locator_delete", {"locator_ref": _index(0)})],
)
def test_locators_cannot_be_added_or_deleted_during_playback(backend, song, name, args) -> None:
    _run(backend, "locator_add", time=8.0, name="Intro")
    song.is_playing = True

    assert "playback" in _error(backend, name, **args).message
    assert _locators(backend) == [(0, "Intro", 8.0)]


def test_locator_rename_and_delete(backend, song) -> None:
    _run(backend, "locator_add", time=8.0, name="Intro")
    _run(backend, "locator_add", time=32.0, name="Drop")

    renamed = _run(backend, "locator_rename", locator_ref=_name("Drop"), name="Chorus")
    deleted = _run(backend, "locator_delete", locator_ref=_index(0))

    assert renamed == {"locator": {"index": 1, "name": "Chorus", "time": 32.0}}
    assert deleted == {
        "deleted": {"index": 0, "name": "Intro", "time": 8.0},
        "locator_count": 1,
    }
    assert _locators(backend) == [(0, "Chorus", 32.0)]
    assert song.current_song_time == 4.0


def test_locator_delete_reaches_a_locator_off_the_grid(backend, song) -> None:
    song.cue_points = [_Cue(song, 29.2088, "Odd"), _Cue(song, 29.25, "Near")]

    _run(backend, "locator_delete", locator_ref=_name("Odd"))

    assert _locators(backend) == [(0, "Near", 29.25)]


def test_locator_selector_errors(backend) -> None:
    _run(backend, "locator_add", time=8.0, name="Verse")
    _run(backend, "locator_add", time=32.0, name="Verse")

    for ref in (_index(2), _name("Bridge"), _name("Verse"), {"mode": "next"}):
        error = _error(backend, "locator_rename", locator_ref=ref, name="X")
        assert error.code == "INVALID_ARGUMENT"


@pytest.mark.parametrize(
    ("ref", "expected"),
    [(_name("Drop"), 32.0), ({"mode": "next"}, 32.0), ({"mode": "previous"}, 8.0)],
)
def test_locator_jump_moves_the_stopped_playhead(backend, song, ref, expected) -> None:
    for time, name in ((8.0, "Intro"), (16.0, "Verse"), (32.0, "Drop")):
        _run(backend, "locator_add", time=time, name=name)
    song.current_song_time = 16.0
    song.tick()

    result = _run(backend, "locator_jump", locator_ref=ref)

    assert result["locator"]["time"] == expected
    assert result["current_time"] == expected
    assert result["queued"] is False


def test_locator_jump_past_the_last_locator_is_an_error(backend) -> None:
    _run(backend, "locator_add", time=2.0, name="Intro")

    assert _error(backend, "locator_jump", locator_ref={"mode": "next"}).code == "INVALID_ARGUMENT"


def test_locator_jump_during_playback_is_reported_as_queued(backend, song) -> None:
    _run(backend, "locator_add", time=32.0, name="Drop")
    object.__setattr__(song, "is_playing", True)

    result = dispatch_command(backend, "locator_jump", {"locator_ref": _index(0)})

    assert result["queued"] is True


def test_loop_set_waits_for_live_to_apply_it(backend) -> None:
    result = _run(backend, "transport_loop_set", start=32.0, end=48.0, enabled=True)

    assert result == {"enabled": True, "start": 32.0, "end": 48.0, "length": 16.0}
    assert _run(backend, "transport_loop_get") == result


@pytest.mark.parametrize(("start", "end"), [(220.0, 230.0), (0.0, 232.0), (12.0, None)])
def test_loop_set_moves_the_region_whatever_the_old_one_was(backend, start, end) -> None:
    result = _run(backend, "transport_loop_set", start=start, end=end)

    assert (result["start"], result["end"]) == (start, end or 24.0)
    assert result["enabled"] is False


@pytest.mark.parametrize(
    "args",
    [{}, {"start": 8.0, "end": 8.5}, {"start": 30.0}, {"end": 300.0}, {"start": -1.0}],
)
def test_loop_set_rejects_a_region_live_would_change_or_refuse(backend, args) -> None:
    assert _error(backend, "transport_loop_set", **args).code == "INVALID_ARGUMENT"
    assert _run(backend, "transport_loop_get")["start"] == 8.0


def test_punch_set_changes_only_the_given_side(backend) -> None:
    assert _run(backend, "transport_punch_set", punch_in=True) == {
        "punch_in": True,
        "punch_out": False,
    }
    assert _run(backend, "transport_punch_set", punch_out=True) == {
        "punch_in": True,
        "punch_out": True,
    }
    assert _error(backend, "transport_punch_set").code == "INVALID_ARGUMENT"


def test_metronome_reports_the_count_in(backend) -> None:
    assert _run(backend, "transport_metronome_get") == {"enabled": False, "count_in_bars": 4}
    assert _run(backend, "transport_metronome_set", value=True)["enabled"] is True


def test_signature_set(backend) -> None:
    result = _run(backend, "transport_signature_set", numerator=7, denominator=8)

    assert result == {"numerator": 7, "denominator": 8}
    assert _run(backend, "transport_signature_get") == result


@pytest.mark.parametrize(("numerator", "denominator"), [(4, 3), (0, 4), (100, 4), (4, 32)])
def test_signature_set_rejects_what_live_does_not_support(backend, numerator, denominator) -> None:
    error = _error(backend, "transport_signature_set", numerator=numerator, denominator=denominator)

    assert error.code == "INVALID_ARGUMENT"
    assert _run(backend, "transport_signature_get") == {"numerator": 4, "denominator": 4}


def test_launch_quantization(backend, song) -> None:
    assert _run(backend, "transport_launch_quantization_get") == {"value": "1-bar"}
    assert _run(backend, "transport_launch_quantization_set", value="1/8T") == {"value": "1/8T"}
    assert song.clip_trigger_quantization == 10

    error = _error(backend, "transport_launch_quantization_set", value="3-bars")
    assert "1-bar" in error.hint


def test_capture_midi_needs_something_to_capture(backend, song) -> None:
    assert _error(backend, "transport_capture_midi").code == "INVALID_ARGUMENT"

    song.can_capture_midi = True
    assert _run(backend, "transport_capture_midi") == {"captured": True}
    assert song.capture_calls == 1


def test_loop_set_accepts_exactly_one_beat_off_the_grid(backend) -> None:
    # 1.4 - 0.4 is 0.9999999999999999 in floating point.
    result = _run(backend, "transport_loop_set", start=0.4, end=1.4, enabled=None)

    assert (result["start"], result["length"]) == (0.4, 1.0)


def _run_batch(backend: LiveBackend, *steps: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    """Run a batch the way the server does: check it once per tick until it is done."""
    args = {"steps": [{"name": name, "args": step_args} for name, step_args in steps]}
    result = dispatch_command(backend, "execute_batch", args)
    for _ in range(20):
        if not isinstance(result, PendingResult):
            return result
        backend.context._song().tick()
        if result.ready():
            return result.resolve()
    raise AssertionError("the batch never finished")


def test_batch_waits_for_live_between_steps(backend, song) -> None:
    song.current_song_time = 8.0
    song.tick()

    result = _run_batch(
        backend,
        ("locator_add", {"time": 16.0, "name": "Verse"}),
        ("locator_add", {"time": 32.0, "name": "Drop"}),
        ("transport_loop_set", {"start": None, "end": None, "enabled": True}),
        ("locators_list", {}),
    )

    assert result["step_count"] == 4
    assert [item["index"] for item in result["results"]] == [0, 1, 2, 3]
    assert result["results"][2]["result"]["enabled"] is True
    names = [item["name"] for item in result["results"][3]["result"]["locators"]]
    assert names == ["Verse", "Drop"]
    song.tick()
    assert song.current_song_time == 8.0


def test_batch_stops_at_a_step_that_fails_on_a_later_tick(backend, song) -> None:
    _run(backend, "locator_add", time=16.0, name="Verse")

    with pytest.raises(CommandError) as exc_info:
        _run_batch(
            backend,
            ("locators_list", {}),
            ("locator_add", {"time": 16.0, "name": "Again"}),
            ("locator_add", {"time": 32.0, "name": "Never"}),
        )

    details = exc_info.value.details
    assert exc_info.value.code == "BATCH_STEP_FAILED"
    assert (details["failed_step_index"], details["failed_step_name"]) == (1, "locator_add")
    assert details["failed_error"]["code"] == "INVALID_ARGUMENT"
    assert len(details["results"]) == 1
    assert _locators(backend) == [(0, "Verse", 16.0)]


def test_batch_gives_up_waiting_for_a_step_after_that_steps_own_timeout(
    backend, song, monkeypatch
) -> None:
    now = {"value": 0.0}
    monkeypatch.setattr(
        "remote_script.AbletonCliRemote.command_backend_handlers_batch.monotonic",
        lambda: now["value"],
    )
    steps = [{"name": "transport_punch_set", "args": {"punch_in": True, "punch_out": None}}]
    pending = dispatch_command(backend, "execute_batch", {"steps": steps})

    assert not pending.ready()  # Live has not applied it
    now["value"] = 5.0

    assert pending.ready()
    assert pending.resolve()["results"][0]["result"] == {"punch_in": False, "punch_out": False}


def test_batch_keeps_a_playhead_set_by_an_earlier_step(backend, song) -> None:
    result = _run_batch(
        backend,
        ("transport_position_set", {"beats": 12.0}),
        ("locator_add", {"time": 16.0, "name": "Verse"}),
        ("transport_position_get", {}),
    )

    assert [item["result"].get("current_time") for item in result["results"]] == [12.0, None, 12.0]


def test_position_set_during_playback_answers_at_once(backend, song) -> None:
    song.is_playing = True

    assert dispatch_command(backend, "transport_position_set", {"beats": 12.0}).ready()


def _clip_step(start: float, track: int = 0) -> tuple[str, dict[str, Any]]:
    return "arrangement_clip_create", {"track": track, "start_time": start, "length": 4.0}


def _clip_starts(song: _TimelineSong, track: int = 0) -> list[float]:
    return [clip.start_time for clip in song.tracks[track].arrangement_clips]


@pytest.mark.parametrize(
    ("track", "audio_path"), [(0, None), (1, "/tmp/loop.wav")], ids=["midi", "audio"]
)
def test_arrangement_clip_create_puts_the_playhead_back(backend, song, track, audio_path) -> None:
    before = song.current_song_time

    result = _run(
        backend,
        "arrangement_clip_create",
        track=track,
        start_time=32.0,
        length=4.0,
        audio_path=audio_path,
    )

    assert (result["created"], result["start_time"]) == (True, 32.0)
    assert song.current_song_time == before


def test_arrangement_clip_create_answers_at_once_when_the_playhead_stays(backend, song) -> None:
    at_playhead = dict(_clip_step(song.current_song_time)[1])
    assert dispatch_command(backend, "arrangement_clip_create", at_playhead)["created"] is True

    song.tick()
    song.is_playing = True
    assert dispatch_command(backend, *_clip_step(32.0))["created"] is True


def test_arrangement_clip_create_leaves_a_playhead_that_started_moving(backend, song) -> None:
    pending = dispatch_command(backend, *_clip_step(32.0))
    song.tick()
    song.is_playing = True

    assert pending.ready()
    assert pending.resolve()["created"] is True
    song.tick()
    assert song.current_song_time == 32.0


def test_arrangement_clip_create_puts_the_playhead_back_after_a_late_failure(backend, song) -> None:
    before = song.current_song_time
    song.tracks[1].arrangement_audio_clip_type = _LoopEndIgnoringArrangementAudioClip

    error = _error(
        backend,
        "arrangement_clip_create",
        track=1,
        start_time=32.0,
        length=12.0,
        audio_path="/tmp/loop.wav",
    )

    assert error.code == "INVALID_ARGUMENT"
    assert song.current_song_time == before


def test_arrangement_from_session_puts_the_playhead_back(backend, song) -> None:
    before = song.current_song_time
    for slot in song.tracks[0].clip_slots[:2]:
        slot.create_clip(2.0)

    result = _run(
        backend,
        "arrangement_from_session",
        scenes=[{"scene": 0, "duration_beats": 8.0}, {"scene": 1, "duration_beats": 8.0}],
    )

    assert result["total_created"] == 2
    assert _clip_starts(song) == [0.0, 8.0]
    assert song.current_song_time == before


def test_batch_adds_consecutive_arrangement_clips_in_one_tick(backend, song) -> None:
    before = song.current_song_time
    steps = [{"name": name, "args": args} for name, args in map(_clip_step, (16.0, 32.0, 48.0))]

    pending = dispatch_command(backend, "execute_batch", {"steps": steps})

    assert _clip_starts(song) == [16.0, 32.0, 48.0]
    song.tick()
    assert pending.ready()
    results = pending.resolve()["results"]
    assert [item["result"]["start_time"] for item in results] == [16.0, 32.0, 48.0]
    song.tick()
    assert song.current_song_time == before


def test_batch_puts_the_playhead_back_before_the_next_kind_of_step(backend, song) -> None:
    before = song.current_song_time

    result = _run_batch(
        backend,
        _clip_step(16.0),
        _clip_step(32.0),
        ("transport_position_get", {}),
        _clip_step(48.0),
    )

    assert result["results"][2]["result"]["current_time"] == before
    song.tick()
    assert song.current_song_time == before


def test_batch_ending_with_a_clip_at_the_playhead_has_nothing_to_wait_for(backend, song) -> None:
    before = song.current_song_time

    result = _run_batch(backend, _clip_step(32.0), _clip_step(before))

    assert result["step_count"] == 2
    song.tick()
    assert song.current_song_time == before


def test_batch_puts_the_playhead_back_when_a_later_clip_fails(backend, song) -> None:
    before = song.current_song_time

    with pytest.raises(CommandError) as exc_info:
        _run_batch(backend, _clip_step(16.0), _clip_step(32.0), _clip_step(48.0, track=99))

    details = exc_info.value.details
    assert details["failed_step_index"] == 2
    assert [item["result"]["start_time"] for item in details["results"]] == [16.0, 32.0]
    song.tick()
    assert song.current_song_time == before
