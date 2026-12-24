"""Loading Live Clips (.alc) with ``browser load``, with a browser that acts like Live 12.4.

Live ignores the highlighted slot: it puts the clip on a new track after all others,
and only while Session view is shown.
"""

from __future__ import annotations

import types
from typing import Any

import pytest
from test_live_backend import (
    _Clip,
    _fake_note_spec_factory,  # noqa: F401 - autouse fixture
    _SurfaceStub,
    _Track,
)

from remote_script.AbletonCliRemote.command_backend import CommandError
from remote_script.AbletonCliRemote.live_backend import LiveBackend

_PATH = "sounds/Bass Loop.alc"


class _LiveClip(_Clip):
    """Live refuses to move one end of the loop or the markers past the other."""

    def __setattr__(self, name: str, value: Any) -> None:
        for start, end in (("loop_start", "loop_end"), ("start_marker", "end_marker")):
            if name == start and value >= getattr(self, end, float("inf")):
                raise RuntimeError(f"Cannot set {start} behind {end}")
            if name == end and value <= getattr(self, start, float("-inf")):
                raise RuntimeError(f"Cannot set {end} before {start}")
        super().__setattr__(name, value)


def _midi_clip() -> _LiveClip:
    """A clip with an intro: it plays from beat 0, then loops beats 24 to 144."""
    clip = _LiveClip(length=144.0, name="Arp")
    clip.loop_start = 24.0
    clip.set_notes(((60, 0.0, 0.5, 100, False), (64, 30.0, 0.5, 100, False)))
    return clip


def _audio_clip() -> _LiveClip:
    return _LiveClip(length=8.0, name="Break", is_audio_clip=True, is_midi_clip=False)


def _surface_loading(clip: _Clip | None) -> _SurfaceStub:
    surface = _SurfaceStub()
    song = surface.song()

    def _load_item(_item: Any) -> None:
        if clip is None or surface.application().view.focused_views[-1:] != ["Session"]:
            return
        track = _Track(
            name="Imported",
            has_audio_input=clip.is_audio_clip,
            has_midi_input=clip.is_midi_clip,
        )
        track.clip_slots[0].clip = clip
        song.tracks.append(track)

    surface.application().browser.load_item = _load_item  # type: ignore[method-assign]
    return surface


def _track_names(surface: _SurfaceStub) -> list[str]:
    return [track.name for track in surface.song().tracks]


@pytest.mark.parametrize("mode", ["auto", "existing"])
def test_clip_is_copied_into_the_slot_with_its_loop_and_markers(mode: str) -> None:
    surface = _surface_loading(_midi_clip())
    slot = surface.song().tracks[0].clip_slots[1]
    slot.create_clip(length=2.0)

    loaded = LiveBackend(surface).load_instrument_or_effect(
        0, uri=None, path=_PATH, target_track_mode=mode, clip_slot=1
    )

    assert (loaded["track"], loaded["clip_slot"], loaded["notes_imported"]) == (0, 1, 2)
    assert _track_names(surface) == ["Track 1", "Track 2"]
    assert slot.clip is not None
    assert slot.clip.name == "Arp"
    assert (slot.clip.loop_start, slot.clip.loop_end) == (24.0, 144.0)
    assert (slot.clip.start_marker, slot.clip.end_marker) == (0.0, 144.0)
    assert [note[1] for note in slot.clip.notes] == [0.0, 30.0]


def test_audio_clip_is_copied_into_a_slot_of_an_audio_track() -> None:
    surface = _surface_loading(_audio_clip())

    loaded = LiveBackend(surface).load_instrument_or_effect(1, uri=None, path=_PATH, clip_slot=0)

    clip = surface.song().tracks[1].clip_slots[0].clip
    assert clip is not None and clip.is_audio_clip
    assert (loaded["track"], loaded["clip_slot"], loaded["notes_imported"]) == (1, 0, None)
    assert _track_names(surface) == ["Track 1", "Track 2"]


@pytest.mark.parametrize(("make_clip", "track"), [(_midi_clip, 1), (_audio_clip, 0)])
def test_clip_on_the_wrong_kind_of_track_fails_and_leaves_nothing(
    make_clip: Any, track: int
) -> None:
    surface = _surface_loading(make_clip())

    with pytest.raises(CommandError) as exc_info:
        LiveBackend(surface).load_instrument_or_effect(track, uri=None, path=_PATH, clip_slot=0)

    assert exc_info.value.code == "INVALID_ARGUMENT"
    assert "Incompatible track types" in exc_info.value.message
    assert _track_names(surface) == ["Track 1", "Track 2"]
    assert not surface.song().tracks[track].clip_slots[0].has_clip


def test_new_mode_puts_the_clip_on_the_new_track_and_keeps_the_others() -> None:
    surface = _surface_loading(_midi_clip())
    first, second = surface.song().tracks

    loaded = LiveBackend(surface).load_instrument_or_effect(
        1, uri=None, path=_PATH, target_track_mode="new", clip_slot=0
    )

    tracks = surface.song().tracks
    assert len(tracks) == 3
    assert tracks[0] is first and tracks[2] is second
    assert tracks[1].clip_slots[0].has_clip
    assert (loaded["track"], loaded["clip_slot"], loaded["track_count_delta"]) == (1, 0, 1)


def test_new_mode_removes_its_track_when_the_clip_does_not_fit() -> None:
    surface = _surface_loading(_audio_clip())

    with pytest.raises(CommandError):
        LiveBackend(surface).load_instrument_or_effect(
            1, uri=None, path=_PATH, target_track_mode="new", clip_slot=0
        )

    assert _track_names(surface) == ["Track 1", "Track 2"]


def test_without_a_slot_session_view_is_shown_so_that_live_loads_the_clip() -> None:
    surface = _surface_loading(_midi_clip())
    surface.application().view.focus_view("Arranger")

    loaded = LiveBackend(surface).load_instrument_or_effect(0, uri=None, path=_PATH)

    assert (loaded["track"], loaded["clip_slot"]) == (2, 0)
    assert loaded["track_name"] == "Imported"


@pytest.mark.parametrize("clip_slot", [None, 0])
def test_load_that_creates_no_clip_fails(clip_slot: int | None) -> None:
    surface = _surface_loading(None)

    with pytest.raises(CommandError) as exc_info:
        LiveBackend(surface).load_instrument_or_effect(0, uri=None, path=_PATH, clip_slot=clip_slot)

    assert "did not load" in exc_info.value.message


def test_existing_mode_uses_the_selected_scene_seen_through_a_new_wrapper() -> None:
    def _scene(index: int) -> Any:
        # Live returns a new Python object for the same scene on every access.
        return types.SimpleNamespace(name="", _live_ptr=100 + index)

    surface = _surface_loading(_midi_clip())
    surface.song().scenes = [_scene(0), _scene(1)]
    surface.song().view.selected_scene = _scene(1)

    loaded = LiveBackend(surface).load_instrument_or_effect(
        0, uri=None, path=_PATH, target_track_mode="existing"
    )

    assert loaded["clip_slot"] == 1
    assert surface.song().tracks[0].clip_slots[1].has_clip


@pytest.mark.parametrize("target_length", [4.0, 200.0])
def test_import_length_copies_the_loop_and_markers(target_length: float) -> None:
    surface = _surface_loading(_midi_clip())
    target = _LiveClip(length=target_length)
    surface.song().tracks[0].clip_slots[1].clip = target

    loaded = LiveBackend(surface).load_instrument_or_effect(
        0,
        uri=None,
        path=_PATH,
        target_track_mode="existing",
        clip_slot=1,
        notes_mode="replace",
        import_length=True,
    )

    assert loaded["length_imported"] is True
    assert (target.loop_start, target.loop_end) == (24.0, 144.0)
    assert (target.start_marker, target.end_marker) == (0.0, 144.0)
    assert [note[1] for note in target.notes] == [0.0, 30.0]


def test_note_import_from_an_audio_clip_fails_and_leaves_nothing() -> None:
    surface = _surface_loading(_audio_clip())
    surface.song().tracks[0].clip_slots[1].create_clip(length=4.0)

    with pytest.raises(CommandError) as exc_info:
        LiveBackend(surface).load_instrument_or_effect(
            0,
            uri=None,
            path=_PATH,
            target_track_mode="existing",
            clip_slot=1,
            notes_mode="replace",
        )

    assert exc_info.value.code == "INVALID_ARGUMENT"
    assert "holds audio" in exc_info.value.message
    assert _track_names(surface) == ["Track 1", "Track 2"]


def test_note_import_works_while_a_track_without_clip_slots_is_selected() -> None:
    class _View:
        """Live reports no highlighted slot for the main track, and refuses to be given None."""

        def __init__(self, song: Any) -> None:
            self.selected_track = song.tracks[0]
            self.selected_scene = song.scenes[0]
            self._slot = None

        @property
        def highlighted_clip_slot(self) -> Any:
            return self._slot

        @highlighted_clip_slot.setter
        def highlighted_clip_slot(self, slot: Any) -> None:
            if slot is None:
                raise TypeError("Python argument types did not match C++ signature")
            self._slot = slot

    surface = _surface_loading(_midi_clip())
    surface.song().view = _View(surface.song())
    surface.song().tracks[0].clip_slots[1].create_clip(length=4.0)

    loaded = LiveBackend(surface).load_instrument_or_effect(
        0,
        uri=None,
        path=_PATH,
        target_track_mode="existing",
        clip_slot=1,
        notes_mode="replace",
    )

    assert loaded["notes_imported"] == 2
    assert _track_names(surface) == ["Track 1", "Track 2"]
