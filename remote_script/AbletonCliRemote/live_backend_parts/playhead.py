"""Keep a stopped playhead in place while clips are added to the Arrangement."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..pending import PendingResult
from .timeline import _APPLY_TIMEOUT_SECONDS, _same_time


class PlayheadKeeper:
    """Undo the playhead move that Live makes for a new Arrangement clip.

    While stopped, Live moves the playhead to the start of the last clip added.
    It does so after the current tick and drops a playhead write made before
    that, so the playhead is put back on a later tick.
    """

    def __init__(self, song: Any) -> None:
        self._song = song
        self._before = float(song.current_song_time)
        self._moves_to = self._before

    def clip_added(self, start_time: float) -> None:
        self._moves_to = start_time

    def run(self, work: Callable[[], dict[str, Any]]) -> dict[str, Any] | PendingResult:
        """Run ``work``, which may add clips, and answer once the playhead can be put back."""
        result: dict[str, Any] | None = None
        error: Exception | None = None
        try:
            result = work()
        except Exception as exc:  # noqa: BLE001 - raised by answer()
            error = exc

        def answer() -> dict[str, Any]:
            if self._was_moved():
                self._song.current_song_time = self._before
            if error is not None:
                raise error
            assert result is not None
            return result

        if self._song.is_playing or _same_time(self._before, self._moves_to):
            return answer()
        return PendingResult(
            ready=lambda: self._song.is_playing or self._was_moved(),
            result=answer,
            timeout_s=_APPLY_TIMEOUT_SECONDS,
            early_result=result,
        )

    def _was_moved(self) -> bool:
        return not self._song.is_playing and _same_time(
            float(self._song.current_song_time), self._moves_to
        )
