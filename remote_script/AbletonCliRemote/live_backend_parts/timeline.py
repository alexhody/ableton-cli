"""Arrangement locators and the transport settings around them.

Live applies playhead, loop on/off and punch writes only after the current tick,
so the commands that depend on one answer with a :class:`PendingResult`.
"""

from __future__ import annotations

from typing import Any

from ..pending import PendingResult
from .base import CommandError, RemoteErrorCode, _invalid_argument

_APPLY_TIMEOUT_SECONDS = 1.0
# Live returns a written playhead position with float32-sized rounding.
_PLAYHEAD_TOLERANCE_BEATS = 1e-4
# Live silently lengthens a shorter loop.
_MIN_LOOP_BEATS = 1.0
# 1.4 - 0.4 is just under 1.0 in floating point.
_LOOP_ROUNDING_BEATS = 1e-9
_MAX_SIGNATURE_NUMERATOR = 99
_SIGNATURE_DENOMINATORS = (1, 2, 4, 8, 16)
# Indexed by Live.Song.Quantization.
_LAUNCH_QUANTIZATIONS = (
    "none",
    "8-bars",
    "4-bars",
    "2-bars",
    "1-bar",
    "1/2",
    "1/2T",
    "1/4",
    "1/4T",
    "1/8",
    "1/8T",
    "1/16",
    "1/16T",
    "1/32",
)
# Indexed by Song.count_in_duration.
_COUNT_IN_BARS = (0, 1, 2, 4)


def _same_time(left: float, right: float) -> bool:
    return abs(left - right) <= _PLAYHEAD_TOLERANCE_BEATS


def _live_did_not(action: str) -> CommandError:
    return CommandError(
        code=RemoteErrorCode.INTERNAL_ERROR,
        message=f"Live did not {action}",
        hint="Retry. Something else may be moving Live's playhead.",
    )


class LiveBackendLocatorsMixin:
    """Locators, addressed by their position in time order or by name."""

    def _cues(self) -> list[Any]:
        # Song.cue_points is in no particular order.
        return sorted(self._ctx._song().cue_points, key=lambda cue: float(cue.time))

    def _locator_payloads(self) -> list[dict[str, Any]]:
        return [
            {"index": index, "name": str(cue.name), "time": float(cue.time)}
            for index, cue in enumerate(self._cues())
        ]

    def _resolve_locator(self, locator_ref: dict[str, Any]) -> dict[str, Any]:
        locators = self._locator_payloads()
        mode = locator_ref["mode"]
        now = float(self._ctx._song().current_song_time)
        if mode == "index":
            matches = [item for item in locators if item["index"] == locator_ref["index"]]
            wanted = f"at index {locator_ref['index']}"
        elif mode == "name":
            matches = [item for item in locators if item["name"] == locator_ref["name"]]
            wanted = f"named {locator_ref['name']!r}"
        elif mode == "next":
            later = [item for item in locators if item["time"] > now + _PLAYHEAD_TOLERANCE_BEATS]
            matches, wanted = later[:1], f"after beat {now}"
        else:
            earlier = [item for item in locators if item["time"] < now - _PLAYHEAD_TOLERANCE_BEATS]
            matches, wanted = earlier[-1:], f"before beat {now}"
        if not matches:
            raise _invalid_argument(
                message=f"No locator {wanted}",
                hint="Choose a locator from 'arrangement locator list'.",
            )
        if len(matches) > 1:
            raise _invalid_argument(
                message=f"{len(matches)} locators are {wanted}",
                hint="Select one by index from 'arrangement locator list'.",
            )
        return matches[0]

    def _require_stopped(self, action: str) -> None:
        if self._ctx._song().is_playing:
            raise _invalid_argument(
                message=f"Cannot {action} a locator during playback",
                hint="Run 'transport stop' first; Live only toggles locators at the playhead.",
            )

    def _require_playhead_at(self, expected_time: float, *, restore_time: float) -> None:
        song = self._ctx._song()
        if not song.is_playing:
            if _same_time(float(song.current_song_time), expected_time):
                return
            song.current_song_time = restore_time
        raise _live_did_not(f"move the playhead to beat {expected_time}")

    def _toggle_locator_at_playhead(
        self, *, expected_time: float, restore_time: float, name: str | None = None
    ) -> tuple[list[float], list[float]]:
        """Toggle at the playhead; return the times of locators added and removed."""
        song = self._ctx._song()
        self._require_playhead_at(expected_time, restore_time=restore_time)
        before = {float(cue.time) for cue in song.cue_points}
        # This runs on a later tick than the command's own undo step.
        song.begin_undo_step()
        try:
            song.set_or_delete_cue()
            added = [cue for cue in song.cue_points if float(cue.time) not in before]
            if name is not None:
                for cue in added:
                    cue.name = name
        finally:
            song.end_undo_step()
            song.current_song_time = restore_time
        after = {float(cue.time) for cue in song.cue_points}
        return sorted(after - before), sorted(before - after)

    def locators_list(self) -> dict[str, Any]:
        locators = self._locator_payloads()
        return {"locator_count": len(locators), "locators": locators}

    def locator_add(self, time: float, name: str | None) -> PendingResult:
        song = self._ctx._song()
        self._require_stopped("add")
        if time > float(song.song_length):
            raise _invalid_argument(
                message=f"time {time} is past the end of the song at {float(song.song_length)}",
                hint="Live only accepts locators inside the song length.",
            )
        previous = float(song.current_song_time)
        song.current_song_time = float(time)

        def create() -> dict[str, Any]:
            added, removed = self._toggle_locator_at_playhead(
                expected_time=time, restore_time=previous, name=name
            )
            if removed:
                # Live snapped to an existing locator and toggled it off.
                song.undo()
                raise _invalid_argument(
                    message=f"A locator already exists at beat {removed[0]}",
                    hint="Rename it with 'arrangement locator rename', or use another time.",
                )
            if not added:
                raise _live_did_not("create the locator")
            locators = self._locator_payloads()
            locator = next(item for item in locators if item["time"] == added[0])
            snapped = not _same_time(locator["time"], time)
            return {
                "locator": locator,
                "requested_time": time,
                "locator_count": len(locators),
                "warnings": ["locator_snapped_to_grid"] if snapped else [],
            }

        return PendingResult(
            ready=lambda: _same_time(float(song.current_song_time), time),
            result=create,
            timeout_s=_APPLY_TIMEOUT_SECONDS,
        )

    def locator_rename(self, locator_ref: dict[str, Any], name: str) -> dict[str, Any]:
        locator = self._resolve_locator(locator_ref)
        self._cues()[locator["index"]].name = name
        return {"locator": self._locator_payloads()[locator["index"]]}

    def locator_delete(self, locator_ref: dict[str, Any]) -> PendingResult:
        song = self._ctx._song()
        self._require_stopped("delete")
        locator = self._resolve_locator(locator_ref)
        previous = float(song.current_song_time)
        self._cues()[locator["index"]].jump()

        def delete() -> dict[str, Any]:
            added, removed = self._toggle_locator_at_playhead(
                expected_time=locator["time"], restore_time=previous
            )
            if removed != [locator["time"]]:
                if added or removed:
                    song.undo()
                raise _live_did_not(f"delete the locator at beat {locator['time']}")
            return {"deleted": locator, "locator_count": len(song.cue_points)}

        return PendingResult(
            ready=lambda: _same_time(float(song.current_song_time), locator["time"]),
            result=delete,
            timeout_s=_APPLY_TIMEOUT_SECONDS,
        )

    def locator_jump(self, locator_ref: dict[str, Any]) -> dict[str, Any] | PendingResult:
        song = self._ctx._song()
        locator = self._resolve_locator(locator_ref)
        self._cues()[locator["index"]].jump()

        def state(*, queued: bool) -> dict[str, Any]:
            return {
                "locator": locator,
                "current_time": float(song.current_song_time),
                "queued": queued,
            }

        if song.is_playing:
            # Live jumps at the next launch-quantization boundary, bars away.
            return state(queued=True)

        def arrived() -> bool:
            return _same_time(float(song.current_song_time), locator["time"])

        def result() -> dict[str, Any]:
            if not arrived():
                raise _live_did_not(f"move the playhead to beat {locator['time']}")
            return state(queued=False)

        return PendingResult(ready=arrived, result=result, timeout_s=_APPLY_TIMEOUT_SECONDS)


class LiveBackendTransportSettingsMixin:
    """Arrangement loop, punch, metronome, time signature and launch quantization."""

    def transport_loop_get(self) -> dict[str, Any]:
        song = self._ctx._song()
        start, length = float(song.loop_start), float(song.loop_length)
        return {
            "enabled": bool(song.loop),
            "start": start,
            "end": start + length,
            "length": length,
        }

    def transport_loop_set(
        self, start: float | None, end: float | None, enabled: bool | None
    ) -> PendingResult:
        song = self._ctx._song()
        current = self.transport_loop_get()
        new_start = current["start"] if start is None else start
        new_end = current["end"] if end is None else end
        length = new_end - new_start
        if length < _MIN_LOOP_BEATS - _LOOP_ROUNDING_BEATS:
            raise _invalid_argument(
                message=f"Loop from {new_start} to {new_end} is shorter than 1 beat",
                hint="Pass an end at least 1 beat after the start.",
            )
        length = max(length, _MIN_LOOP_BEATS)
        if new_end > float(song.song_length):
            raise _invalid_argument(
                message=f"Loop end {new_end} is past the end of the song at "
                f"{float(song.song_length)}",
                hint="Live only accepts a loop inside the song length.",
            )
        # Live refuses any in-between region that passes the song end.
        if length <= current["length"]:
            song.loop_length = length
            song.loop_start = new_start
        else:
            song.loop_start = new_start
            song.loop_length = length
        target = current["enabled"] if enabled is None else enabled
        if enabled is not None:
            song.loop = enabled
        return PendingResult(
            ready=lambda: bool(song.loop) is target,
            result=self.transport_loop_get,
            timeout_s=_APPLY_TIMEOUT_SECONDS,
        )

    def transport_punch_get(self) -> dict[str, Any]:
        song = self._ctx._song()
        return {"punch_in": bool(song.punch_in), "punch_out": bool(song.punch_out)}

    def transport_punch_set(self, punch_in: bool | None, punch_out: bool | None) -> PendingResult:
        song = self._ctx._song()
        target = self.transport_punch_get()
        if punch_in is not None:
            song.punch_in = target["punch_in"] = punch_in
        if punch_out is not None:
            song.punch_out = target["punch_out"] = punch_out
        return PendingResult(
            ready=lambda: self.transport_punch_get() == target,
            result=self.transport_punch_get,
            timeout_s=_APPLY_TIMEOUT_SECONDS,
        )

    def transport_metronome_get(self) -> dict[str, Any]:
        song = self._ctx._song()
        return {
            "enabled": bool(song.metronome),
            "count_in_bars": _COUNT_IN_BARS[int(song.count_in_duration)],
        }

    def transport_metronome_set(self, value: bool) -> dict[str, Any]:
        self._ctx._song().metronome = value
        return self.transport_metronome_get()

    def transport_signature_get(self) -> dict[str, Any]:
        song = self._ctx._song()
        return {
            "numerator": int(song.signature_numerator),
            "denominator": int(song.signature_denominator),
        }

    def transport_signature_set(self, numerator: int, denominator: int) -> dict[str, Any]:
        if (
            not 1 <= numerator <= _MAX_SIGNATURE_NUMERATOR
            or denominator not in _SIGNATURE_DENOMINATORS
        ):
            raise _invalid_argument(
                message=f"Unsupported time signature: {numerator}/{denominator}",
                hint="Use a numerator of 1..99 and a denominator of 1, 2, 4, 8 or 16.",
            )
        song = self._ctx._song()
        song.signature_numerator = numerator
        song.signature_denominator = denominator
        return self.transport_signature_get()

    def transport_launch_quantization_get(self) -> dict[str, Any]:
        return {"value": _LAUNCH_QUANTIZATIONS[int(self._ctx._song().clip_trigger_quantization)]}

    def transport_launch_quantization_set(self, value: str) -> dict[str, Any]:
        if value not in _LAUNCH_QUANTIZATIONS:
            raise _invalid_argument(
                message=f"Unknown launch quantization: {value}",
                hint=f"Use one of: {', '.join(_LAUNCH_QUANTIZATIONS)}.",
            )
        self._ctx._song().clip_trigger_quantization = _LAUNCH_QUANTIZATIONS.index(value)
        return self.transport_launch_quantization_get()

    def transport_capture_midi(self) -> dict[str, Any]:
        song = self._ctx._song()
        if not song.can_capture_midi:
            raise _invalid_argument(
                message="Live has no played MIDI to capture",
                hint="Play notes into an armed or monitored MIDI track first.",
            )
        song.capture_midi()
        return {"captured": True}
