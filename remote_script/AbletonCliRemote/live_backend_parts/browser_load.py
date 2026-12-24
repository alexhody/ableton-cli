from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from gzip import decompress as gzip_decompress
from pathlib import Path
from time import monotonic, sleep
from typing import Any
from xml.etree import ElementTree as ET

from ..command_backend import CommandError
from .base import _invalid_argument, _not_supported_by_live_api

_ALLOWED_TARGET_TRACK_MODES = frozenset({"auto", "existing", "new"})
_BROWSER_IMPORT_SETTLE_TIMEOUT_SECONDS = 1.0
_BROWSER_IMPORT_SETTLE_POLL_INTERVAL_SECONDS = 0.01
_AUDIO_SAMPLE_EXTENSIONS = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg", ".m4a", ".caf")
_SONG_VIEW_SELECTION_ATTRS = ("selected_track", "selected_scene", "highlighted_clip_slot")
_GROOVE_FILE_SUFFIX = ".agr"


class LiveBackendBrowserLoadMixin:
    """Load an instrument/effect/clip browser item into a track: target
    track/clip-slot resolution, MIDI clip (.alc) import (including parsing
    the .alc XML directly when Live doesn't create a deterministic source
    track), and note/length/groove import into the destination clip.
    """

    def _resolve_load_target_track(self, *, track: int, target_track_mode: str) -> tuple[Any, int]:
        if target_track_mode not in _ALLOWED_TARGET_TRACK_MODES:
            raise _invalid_argument(
                message=(
                    f"target_track_mode must be one of auto/existing/new, got {target_track_mode}"
                ),
                hint="Use a supported target_track_mode.",
            )

        if target_track_mode != "new":
            return self._ctx._track_at(track), track

        song = self._ctx._song()
        tracks = list(getattr(song, "tracks", []))
        if track > len(tracks):
            raise _invalid_argument(
                message=f"track out of range: {track}",
                hint="Use a non-negative insertion index up to the current track count.",
            )
        create_midi_track = getattr(song, "create_midi_track", None)
        if not callable(create_midi_track):
            raise _not_supported_by_live_api(
                message="Track creation API is not available in Live API",
                hint="Use target_track_mode auto or existing instead.",
            )
        create_midi_track(track)
        return self._ctx._track_at(track), track

    def _select_track_for_load(self, *, song: Any, target_track: Any) -> None:
        view = getattr(song, "view", None)
        if view is None or not hasattr(view, "selected_track"):
            raise _not_supported_by_live_api(
                message="Song view selected_track API is not available in Live API",
                hint="Use a Live version exposing song.view.selected_track.",
            )
        view.selected_track = target_track

    @contextmanager
    def _restoring_song_selection(self, song: Any) -> Iterator[None]:
        view = getattr(song, "view", None)
        saved = {
            attr: getattr(view, attr)
            for attr in _SONG_VIEW_SELECTION_ATTRS
            if view is not None and hasattr(view, attr)
        }
        try:
            yield
        finally:
            for attr, value in saved.items():
                # The main and return tracks have no highlighted slot, and Live
                # refuses None; restoring the selected track clears it again.
                if value is not None:
                    setattr(view, attr, value)

    def _pool_groove_named(self, name: str) -> Any | None:
        pool = getattr(self._ctx._song(), "groove_pool", None)
        if pool is None:
            raise _not_supported_by_live_api(
                message="Groove pool API is not available in Live API",
                hint="Use a Live version exposing Song.groove_pool.",
            )
        for groove in list(getattr(pool, "grooves", []) or []):
            if str(getattr(groove, "name", "")) == name:
                return groove
        return None

    def _groove_for_browser_item(self, *, item: Any, track: int, clip: int) -> tuple[Any, bool]:
        """Return the Groove Pool entry for a browser .agr item, and whether it was loaded.

        A groove already in the pool is reused by name, so repeated assignments do
        not fill the pool with copies. Loading highlights the target clip slot
        first, so a load that Live applies to the highlighted clip lands on the
        clip being changed, and the previous selection is restored afterwards.

        When the pool has no default groove, Live makes a newly loaded groove the
        Set's default, which every new clip then gets. The Python API can neither
        read nor change that default, so callers report the load instead.
        """
        item_name = str(getattr(item, "name", "")).strip()
        groove_name = item_name[: -len(_GROOVE_FILE_SUFFIX)]
        existing = self._pool_groove_named(groove_name)
        if existing is not None:
            return existing, False

        song = self._ctx._song()
        target_track = self._ctx._track_at(track)
        with self._restoring_song_selection(song):
            self._select_track_for_load(song=song, target_track=target_track)
            self._select_clip_slot_for_load(song=song, target_track=target_track, clip_slot=clip)
            self._browser().load_item(item)

        deadline = monotonic() + _BROWSER_IMPORT_SETTLE_TIMEOUT_SECONDS
        while True:
            loaded = self._pool_groove_named(groove_name)
            if loaded is not None:
                return loaded, True
            if monotonic() >= deadline:
                raise CommandError(
                    code="INTERNAL_ERROR",
                    message=f"Live did not add groove '{groove_name}' to the Groove Pool",
                    hint="Retry, or drag the groove into the Groove Pool in Live and retry.",
                    details={"groove_name": groove_name},
                )
            sleep(_BROWSER_IMPORT_SETTLE_POLL_INTERVAL_SECONDS)

    def _focus_session_view_for_load(self) -> None:
        app = self._ctx._application()
        view = getattr(app, "view", None)
        if view is None:
            return
        focus_view = getattr(view, "focus_view", None)
        if callable(focus_view):
            focus_view("Session")

    def _select_clip_slot_for_load(
        self,
        *,
        song: Any,
        target_track: Any,
        clip_slot: int | None,
    ) -> int | None:
        if clip_slot is None:
            return None

        slots = list(getattr(target_track, "clip_slots", []))
        if clip_slot < 0 or clip_slot >= len(slots):
            raise _invalid_argument(
                message=f"clip_slot out of range: {clip_slot}",
                hint="Use a valid clip slot index for the target track.",
            )

        view = getattr(song, "view", None)
        if view is None:
            raise _not_supported_by_live_api(
                message="Song view is not available in Live API",
                hint="Use --clip-slot only on versions exposing song.view.",
            )

        selected = False
        scenes = list(getattr(song, "scenes", []))
        if clip_slot < len(scenes) and hasattr(view, "selected_scene"):
            view.selected_scene = scenes[clip_slot]
            selected = True
        if hasattr(view, "highlighted_clip_slot"):
            view.highlighted_clip_slot = slots[clip_slot]
            selected = True
        if not selected:
            raise _not_supported_by_live_api(
                message="Clip slot selection API is not available in Live API",
                hint="Use a Live version exposing selected_scene or highlighted_clip_slot.",
            )
        return clip_slot

    @staticmethod
    def _is_live_clip_browser_item(item: Any) -> bool:
        name = str(getattr(item, "name", "")).strip().lower()
        return bool(name.endswith(".alc"))

    @staticmethod
    def _is_audio_sample_browser_item(item: Any) -> bool:
        if bool(getattr(item, "is_device", False)):
            return False
        name = str(getattr(item, "name", "")).strip().lower()
        return name.endswith(_AUDIO_SAMPLE_EXTENSIONS)

    def _require_loaded_audio_clip(
        self,
        *,
        item: Any,
        target_track: Any,
        track: int,
        clip_slot: int | None,
    ) -> None:
        if clip_slot is None or not self._is_audio_sample_browser_item(item):
            return
        if not bool(getattr(target_track, "has_audio_input", False)):
            return
        slot = list(getattr(target_track, "clip_slots", []))[clip_slot]
        if bool(getattr(slot, "has_clip", False)):
            return
        raise CommandError(
            code="INVALID_ARGUMENT",
            message="Live loaded the sample but did not create a clip in the requested slot",
            hint="Retry with an empty clip slot on an audio track while Live is open.",
            details={
                "track": track,
                "clip_slot": clip_slot,
                "item_name": str(getattr(item, "name", "")),
            },
        )

    @staticmethod
    def _created_tracks_since(
        *,
        after: list[Any],
        base_track_count: int,
    ) -> list[tuple[int, Any]]:
        start = min(max(int(base_track_count), 0), len(after))
        return [(index, track) for index, track in enumerate(after[start:], start=start)]

    @staticmethod
    def _first_track_clip(track: Any) -> tuple[int, Any] | None:
        for slot_index, slot in enumerate(list(getattr(track, "clip_slots", []))):
            if not bool(getattr(slot, "has_clip", False)):
                continue
            clip_obj = getattr(slot, "clip", None)
            if clip_obj is not None:
                return slot_index, clip_obj
        return None

    def _created_track_details(
        self,
        *,
        after: list[Any],
        base_track_count: int,
    ) -> list[dict[str, Any]]:
        details: list[dict[str, Any]] = []
        for index, track in self._created_tracks_since(
            after=after,
            base_track_count=base_track_count,
        ):
            clip_entry = self._first_track_clip(track)
            details.append(
                {
                    "index": index,
                    "track": track,
                    "name": str(getattr(track, "name", "")),
                    "has_clip": clip_entry is not None,
                    "clip_slot": clip_entry[0] if clip_entry is not None else None,
                    "clip": clip_entry[1] if clip_entry is not None else None,
                }
            )
        return details

    @staticmethod
    def _created_track_error_details(*, created_tracks: list[dict[str, Any]]) -> dict[str, Any]:
        clip_tracks = [track for track in created_tracks if bool(track.get("has_clip"))]
        return {
            "created_track_count": len(created_tracks),
            "clip_track_count": len(clip_tracks),
            "created_tracks": [
                {
                    "index": int(track["index"]),
                    "name": str(track["name"]),
                    "has_clip": bool(track["has_clip"]),
                    "clip_slot": track["clip_slot"],
                }
                for track in created_tracks
            ],
        }

    def _raise_ambiguous_created_track_error(
        self,
        *,
        message: str,
        hint: str,
        created_tracks: list[dict[str, Any]],
        extra_details: dict[str, Any] | None = None,
    ) -> None:
        details = self._created_track_error_details(created_tracks=created_tracks)
        if extra_details:
            details.update(extra_details)
        raise CommandError(
            code="INVALID_ARGUMENT",
            message=message,
            hint=hint,
            details=details,
        )

    def _cleanup_created_tracks_except(
        self,
        *,
        song: Any,
        base_track_count: int,
        keep_track_indices: set[int],
    ) -> dict[int, int]:
        tracks_after_load = list(getattr(song, "tracks", []))
        created_tracks = self._created_tracks_since(
            after=tracks_after_load,
            base_track_count=base_track_count,
        )
        deleted_before_kept = {index: 0 for index in keep_track_indices}
        for track_index, _created_track in reversed(created_tracks):
            if track_index in keep_track_indices:
                continue
            self._delete_track(song, track_index)
            for kept_track_index in keep_track_indices:
                if track_index < kept_track_index:
                    deleted_before_kept[kept_track_index] += 1
        return {
            kept_track_index: kept_track_index - deleted_before_kept[kept_track_index]
            for kept_track_index in keep_track_indices
        }

    def _cleanup_created_tracks(self, *, song: Any, base_track_count: int) -> None:
        self._cleanup_created_tracks_except(
            song=song,
            base_track_count=base_track_count,
            keep_track_indices=set(),
        )

    def _wait_for_created_clip_track(
        self,
        *,
        song: Any,
        base_track_count: int,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        deadline = monotonic() + _BROWSER_IMPORT_SETTLE_TIMEOUT_SECONDS
        latest_created_tracks: list[dict[str, Any]] = []
        while True:
            latest_created_tracks = self._created_track_details(
                after=list(getattr(song, "tracks", [])),
                base_track_count=base_track_count,
            )
            clip_tracks = [track for track in latest_created_tracks if bool(track["has_clip"])]
            if len(clip_tracks) == 1:
                return latest_created_tracks, clip_tracks[0]
            if monotonic() >= deadline:
                return latest_created_tracks, None
            sleep(_BROWSER_IMPORT_SETTLE_POLL_INTERVAL_SECONDS)

    def _scene_index(self, song: Any, scene_obj: Any) -> int | None:
        for index, scene in enumerate(list(getattr(song, "scenes", []))):
            if self._ctx._same_live_object(scene, scene_obj):
                return index
        return None

    def _selected_scene_index(self, *, song: Any) -> int | None:
        view = getattr(song, "view", None)
        if view is None or not hasattr(view, "selected_scene"):
            return None
        selected_scene = getattr(view, "selected_scene", None)
        if selected_scene is None:
            return None
        return self._scene_index(song, selected_scene)

    def _resolve_rehome_clip_slot(
        self,
        *,
        song: Any,
        target_track: Any,
        clip_slot: int | None,
    ) -> int:
        if clip_slot is not None:
            return clip_slot

        selected_scene_index = self._selected_scene_index(song=song)
        if selected_scene_index is None:
            raise _invalid_argument(
                message="clip_slot is required when selected scene is unavailable",
                hint=(
                    "Pass --clip-slot when using target_track_mode=existing for MIDI clip targets."
                ),
            )

        target_slots = list(getattr(target_track, "clip_slots", []))
        if selected_scene_index < 0 or selected_scene_index >= len(target_slots):
            raise _invalid_argument(
                message=(
                    f"selected scene index out of range for target track: {selected_scene_index}"
                ),
                hint="Use --clip-slot to choose a valid destination clip slot.",
            )
        return selected_scene_index

    def _import_clip_notes(
        self,
        *,
        source_clip: Any,
        target_clip: Any,
        notes_mode: str,
    ) -> int:
        source_notes = list(self._ctx.services.clip_notes._clip_notes_extended(source_clip))
        if notes_mode == "replace":
            existing_notes = list(self._ctx.services.clip_notes._clip_notes_extended(target_clip))
            note_ids_to_remove = [int(note["note_id"]) for note in existing_notes]
            remove_notes_by_id = getattr(target_clip, "remove_notes_by_id", None)
            if note_ids_to_remove and callable(remove_notes_by_id):
                remove_notes_by_id(note_ids_to_remove)
        elif notes_mode != "append":
            raise _invalid_argument(
                message=f"notes_mode must be one of replace/append, got {notes_mode}",
                hint="Use notes_mode replace or append.",
            )

        return self._ctx.services.clip_notes._add_notes(target_clip, source_notes)

    @staticmethod
    def _import_clip_length(*, source_clip: Any, target_clip: Any) -> bool:
        """Copy the loop and markers; ``Clip.length`` is read-only and follows the loop."""
        try:
            target_clip.looping = source_clip.looping
            for start, end in (("loop_start", "loop_end"), ("start_marker", "end_marker")):
                new_start, new_end = getattr(source_clip, start), getattr(source_clip, end)
                # Live refuses a start at or past the current end, and the reverse.
                if new_start < getattr(target_clip, end):
                    setattr(target_clip, start, new_start)
                    setattr(target_clip, end, new_end)
                else:
                    setattr(target_clip, end, new_end)
                    setattr(target_clip, start, new_start)
        except Exception:
            return False
        return True

    @staticmethod
    def _import_clip_groove(*, source_clip: Any, target_clip: Any) -> bool:
        # The amounts live on the Groove Pool entry, so they come along with it.
        for attribute in ("groove", "groove_assignment"):
            if not hasattr(source_clip, attribute) or not hasattr(target_clip, attribute):
                continue
            try:
                setattr(target_clip, attribute, getattr(source_clip, attribute))
            except Exception:
                continue
            return True
        return False

    @staticmethod
    def _copy_clip_name(*, source_clip: Any, target_clip: Any) -> None:
        if not hasattr(target_clip, "name"):
            return
        try:
            target_clip.name = str(getattr(source_clip, "name", ""))
        except Exception:
            return

    @staticmethod
    def _delete_track(song: Any, track_index: int) -> None:
        delete_track = getattr(song, "delete_track", None)
        if not callable(delete_track):
            raise _not_supported_by_live_api(
                message="Track delete API is not available in Live API",
                hint="Use a Live version exposing song.delete_track.",
            )
        delete_track(track_index)

    @staticmethod
    def _target_slot(*, target_track: Any, clip_slot: int) -> Any:
        target_slots = list(getattr(target_track, "clip_slots", []))
        if clip_slot < 0 or clip_slot >= len(target_slots):
            raise _invalid_argument(
                message=f"clip_slot out of range after load: {clip_slot}",
                hint="Use a valid clip slot index for the target track.",
            )
        return target_slots[clip_slot]

    def _target_clip_for_import(self, *, target_track: Any, clip_slot: int) -> Any:
        target_clip = self._target_slot(target_track=target_track, clip_slot=clip_slot).clip
        if target_clip is None:
            raise _invalid_argument(
                message="No clip in slot",
                hint="Create a clip before importing browser MIDI notes.",
            )
        return target_clip

    @staticmethod
    def _known_clip_roots() -> list[Path]:
        roots: list[Path] = []
        applications_dir = Path("/Applications")
        if applications_dir.is_dir():
            for app in sorted(applications_dir.glob("Ableton Live *.app")):
                core_library = app / "Contents" / "App-Resources" / "Core Library"
                for subdir in ("MIDI Clips", "Audio Clips", "Clips"):
                    candidate = core_library / subdir
                    if candidate.is_dir():
                        roots.append(candidate)
        user_library = Path.home() / "Music" / "Ableton" / "User Library" / "Clips"
        if user_library.is_dir():
            roots.append(user_library)
        unique_roots: list[Path] = []
        seen: set[str] = set()
        for root in roots:
            key = str(root)
            if key in seen:
                continue
            seen.add(key)
            unique_roots.append(root)
        return unique_roots

    @classmethod
    def _resolve_relative_clip_path(cls, value: str) -> Path | None:
        normalized = value.strip().replace("\\", "/")
        if not normalized:
            return None
        if normalized.lower().startswith("clips/"):
            normalized = normalized.split("/", 1)[1]
        relative_path = Path(normalized)
        roots = cls._known_clip_roots()
        for root in roots:
            direct = root / relative_path
            if direct.is_file():
                return direct
        basename = relative_path.name
        if not basename:
            return None
        matches: list[Path] = []
        for root in roots:
            for candidate in root.rglob(basename):
                if candidate.is_file():
                    matches.append(candidate)
                    if len(matches) > 1:
                        return None
        if len(matches) == 1:
            return matches[0]
        return None

    def _resolve_midi_clip_alc_file_path(self, *, item: Any) -> Path | None:
        candidates: list[str] = []
        for attr in ("file_path", "source_path", "absolute_path", "path"):
            value = getattr(item, attr, None)
            if isinstance(value, str) and value.strip():
                candidates.append(value.strip())
        uri = self._coerce_uri(getattr(item, "uri", None))
        if uri is not None:
            path_by_uri = self._item_path_by_uri(uri)
            if isinstance(path_by_uri, str) and path_by_uri.strip():
                candidates.append(path_by_uri.strip())
        name = str(getattr(item, "name", "")).strip()
        if name:
            candidates.append(f"clips/{name}")

        seen: set[str] = set()
        for raw in candidates:
            if raw in seen:
                continue
            seen.add(raw)
            direct = Path(raw)
            if direct.is_absolute() and direct.is_file():
                return direct
            resolved = self._resolve_relative_clip_path(raw)
            if resolved is not None:
                return resolved
        return None

    @staticmethod
    def _float_attr(node: Any, key: str) -> float | None:
        if node is None:
            return None
        value = None
        if hasattr(node, "attrib"):
            value = node.attrib.get(key)
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _parse_midi_clip_alc_file(
        self,
        *,
        alc_path: Path,
    ) -> tuple[list[dict[str, Any]], float] | None:
        try:
            xml_bytes = gzip_decompress(alc_path.read_bytes())
            root = ET.fromstring(xml_bytes)
        except Exception:
            return None

        midi_clip = root.find(".//MidiClip")
        if midi_clip is None:
            return None

        clip_length = self._float_attr(midi_clip.find("./CurrentEnd"), "Value")
        if clip_length is None or clip_length <= 0:
            clip_length = self._float_attr(midi_clip.find("./Loop/LoopEnd"), "Value")
        if clip_length is None or clip_length <= 0:
            clip_length = 1.0

        notes: list[dict[str, Any]] = []
        for key_track in midi_clip.findall(".//Notes/KeyTracks/KeyTrack"):
            midi_key = self._float_attr(key_track.find("./MidiKey"), "Value")
            if midi_key is None:
                continue
            pitch = int(round(midi_key))
            for note_event in key_track.findall("./Notes/MidiNoteEvent"):
                start_time = self._float_attr(note_event, "Time")
                duration = self._float_attr(note_event, "Duration")
                velocity = self._float_attr(note_event, "Velocity")
                if start_time is None or duration is None or velocity is None:
                    continue
                if duration <= 0:
                    continue
                notes.append(
                    {
                        "pitch": pitch,
                        "start_time": float(start_time),
                        "duration": float(duration),
                        "velocity": max(1, min(127, int(round(float(velocity))))),
                        "mute": False,
                    }
                )

        notes.sort(key=lambda note: (float(note["start_time"]), int(note["pitch"])))
        return notes, float(clip_length)

    def _materialize_midi_clip_source_from_alc(
        self,
        *,
        temporary_track: Any,
        item: Any,
    ) -> tuple[Any | None, dict[str, Any]]:
        debug: dict[str, Any] = {"materialize_mode": "alc_file_parse"}
        alc_path = self._resolve_midi_clip_alc_file_path(item=item)
        if alc_path is None:
            debug["materialize_reason"] = "alc_path_unresolved"
            return None, debug
        debug["alc_path"] = str(alc_path)
        parsed = self._parse_midi_clip_alc_file(alc_path=alc_path)
        if parsed is None:
            debug["materialize_reason"] = "alc_parse_failed"
            return None, debug
        notes, clip_length = parsed
        debug["materialize_notes_count"] = len(notes)
        debug["materialize_clip_length"] = float(clip_length)

        clip_slots = list(getattr(temporary_track, "clip_slots", []))
        if not clip_slots:
            debug["materialize_reason"] = "temporary_track_missing_clip_slots"
            return None, debug
        slot = clip_slots[0]
        source_clip = getattr(slot, "clip", None)
        if source_clip is None:
            create_clip = getattr(slot, "create_clip", None)
            if not callable(create_clip):
                debug["materialize_reason"] = "clip_slot_create_clip_unavailable"
                return None, debug
            create_clip(max(float(clip_length), 0.000001))
            source_clip = getattr(slot, "clip", None)
        if source_clip is None:
            debug["materialize_reason"] = "clip_slot_failed_to_materialize_clip"
            return None, debug

        if hasattr(source_clip, "length"):
            try:
                source_clip.length = float(clip_length)
            except Exception:
                pass

        self._ctx.services.clip_notes._add_notes(source_clip, notes)
        debug["materialize_reason"] = "materialized"
        return source_clip, debug

    def _load_midi_clip_to_temporary_track(self, *, song: Any, item: Any) -> tuple[int, Any]:
        base_track_count = len(list(getattr(song, "tracks", [])))
        create_midi_track = getattr(song, "create_midi_track", None)
        if not callable(create_midi_track):
            raise _not_supported_by_live_api(
                message="Track creation API is not available in Live API",
                hint="Use a Live version exposing song.create_midi_track.",
            )
        temporary_track_index = base_track_count
        create_midi_track(-1)
        temporary_track = self._ctx._track_at(temporary_track_index)

        with self._restoring_song_selection(song):
            self._focus_session_view_for_load()
            self._select_track_for_load(song=song, target_track=temporary_track)
            self._select_clip_slot_for_load(song=song, target_track=temporary_track, clip_slot=0)
            try:
                self._browser().load_item(item)
            except Exception:
                self._cleanup_created_tracks(song=song, base_track_count=base_track_count)
                raise

        created_tracks, source_track = self._wait_for_created_clip_track(
            song=song,
            base_track_count=base_track_count,
        )
        if source_track is None:
            source_clip, materialize_debug = self._materialize_midi_clip_source_from_alc(
                temporary_track=temporary_track,
                item=item,
            )
            if source_clip is None:
                self._cleanup_created_tracks(song=song, base_track_count=base_track_count)
                self._raise_ambiguous_created_track_error(
                    message="MIDI clip import did not create a deterministic source track",
                    hint="Retry with a loadable .alc target from browser items/search.",
                    created_tracks=created_tracks,
                    extra_details=materialize_debug,
                )
            source_track = {
                "index": temporary_track_index,
                "track": temporary_track,
                "name": str(getattr(temporary_track, "name", "")),
                "has_clip": True,
                "clip_slot": 0,
                "clip": source_clip,
            }

        source_track_index = int(source_track["index"])
        reindexed_tracks = self._cleanup_created_tracks_except(
            song=song,
            base_track_count=base_track_count,
            keep_track_indices={source_track_index},
        )
        source_track_index = reindexed_tracks.get(source_track_index)
        current_tracks = list(getattr(song, "tracks", []))
        if source_track_index is None or source_track_index >= len(current_tracks):
            raise _invalid_argument(
                message="Imported source track was removed before note import",
                hint="Retry with a deterministic loadable MIDI clip target.",
            )

        source_clip = source_track["clip"]
        if not bool(source_clip.is_midi_clip):
            self._delete_track(song, source_track_index)
            raise _invalid_argument(
                message="The Live Clip (.alc) holds audio, not MIDI notes",
                hint="Choose a MIDI clip, or load this one with 'browser load --clip-slot'.",
            )
        return source_track_index, source_clip

    def _load_live_clip(
        self,
        *,
        song: Any,
        item: Any,
        target_track: Any,
        target_track_mode: str,
        clip_slot: int | None,
    ) -> tuple[Any, int | None, int]:
        """Load a .alc and return its track, that track's index if it is new, and the slot.

        Live puts the clip on a new track after all others, and only while Session
        view is shown. In auto mode without a slot the clip stays there; otherwise it
        is copied into the slot, with its loop and markers, and that track is deleted.
        """
        keeps_new_track = target_track_mode == "auto" and clip_slot is None
        if not keeps_new_track:
            clip_slot = self._resolve_rehome_clip_slot(
                song=song, target_track=target_track, clip_slot=clip_slot
            )
        base_track_count = len(list(song.tracks))
        self._focus_session_view_for_load()
        self._browser().load_item(item)
        created_tracks = self._created_track_details(
            after=list(song.tracks), base_track_count=base_track_count
        )
        clip_tracks = [track for track in created_tracks if bool(track["has_clip"])]
        if len(clip_tracks) > 1:
            self._cleanup_created_tracks(song=song, base_track_count=base_track_count)
            self._raise_ambiguous_created_track_error(
                message="Clip load created an ambiguous source track set",
                hint="Retry with a deterministic MIDI clip target track and slot.",
                created_tracks=created_tracks,
            )
        if not clip_tracks:
            self._cleanup_created_tracks(song=song, base_track_count=base_track_count)
            if (
                clip_slot is None
                or not self._target_slot(target_track=target_track, clip_slot=clip_slot).has_clip
            ):
                raise CommandError(
                    code="INTERNAL_ERROR",
                    message=f"Live did not load the clip '{getattr(item, 'name', '')}'",
                    hint="Retry, or drag the clip into Session view in Live.",
                )
            return target_track, None, clip_slot
        source = clip_tracks[0]
        if clip_slot is None:
            return source["track"], int(source["index"]), int(source["clip_slot"])
        try:
            source_slot = self._target_slot(
                target_track=source["track"], clip_slot=int(source["clip_slot"])
            )
            target_slot = self._target_slot(target_track=target_track, clip_slot=clip_slot)
            try:
                source_slot.duplicate_clip_to(target_slot)
            except RuntimeError as exc:
                raise _invalid_argument(
                    message=f"Live could not put the clip into slot {clip_slot}: {exc}",
                    hint="Put a MIDI clip on a MIDI track and an audio clip on an audio track.",
                ) from exc
        finally:
            self._cleanup_created_tracks(song=song, base_track_count=base_track_count)
        return target_track, None, clip_slot

    def load_instrument_or_effect(
        self,
        track: int,
        uri: str | None,
        path: str | None,
        target_track_mode: str = "auto",
        clip_slot: int | None = None,
        preserve_track_name: bool = False,
        notes_mode: str | None = None,
        import_length: bool = False,
        import_groove: bool = False,
    ) -> dict[str, Any]:
        if uri is None and path is None:
            raise _invalid_argument(
                message="Exactly one of uri or path must be provided",
                hint="Provide --uri or --path.",
            )
        if uri is not None and path is not None:
            raise _invalid_argument(
                message="uri and path are mutually exclusive",
                hint="Provide only one of uri or path.",
            )

        if uri is not None:
            item = self._find_browser_item_by_uri(uri)
            if item is None:
                raise _invalid_argument(
                    message=f"Browser item with URI '{uri}' not found",
                    hint="Inspect browser tree/items and choose a valid URI.",
                )
            resolved_path = self._item_path_by_uri(uri)
            serialized = self._serialize_browser_item(item, path=resolved_path)
        else:
            assert path is not None
            item = self._resolve_browser_path(path)
            serialized = self._serialize_browser_item(item, path=path)
            if not serialized["is_loadable"]:
                raise _invalid_argument(
                    message=f"Browser item at path '{path}' is not loadable",
                    hint="Use browser search/items to select a loadable item.",
                )
            uri = serialized["uri"]

        resolved_notes_mode = notes_mode.lower() if isinstance(notes_mode, str) else None
        if resolved_notes_mode is not None and resolved_notes_mode not in {"replace", "append"}:
            raise _invalid_argument(
                message=f"notes_mode must be one of replace/append, got {notes_mode}",
                hint="Use notes_mode replace or append.",
            )
        if resolved_notes_mode is None and (import_length or import_groove):
            raise _invalid_argument(
                message="import_length/import_groove require notes_mode",
                hint="Use notes_mode replace or append when importing clip length/groove.",
            )

        song = self._ctx._song()
        base_track_count = len(list(getattr(song, "tracks", [])))
        track_count_before = base_track_count
        target, resolved_track = self._resolve_load_target_track(
            track=track,
            target_track_mode=target_track_mode,
        )
        track_name_before = str(getattr(target, "name", "")) if preserve_track_name else None
        self._select_track_for_load(song=song, target_track=target)
        resolved_clip_slot = self._select_clip_slot_for_load(
            song=song,
            target_track=target,
            clip_slot=clip_slot,
        )
        reported_track = target
        imported_note_count: int | None = None
        length_imported: bool | None = None
        groove_imported: bool | None = None
        if resolved_notes_mode is None and self._is_live_clip_browser_item(item):
            try:
                reported_track, new_track_index, resolved_clip_slot = self._load_live_clip(
                    song=song,
                    item=item,
                    target_track=target,
                    target_track_mode=target_track_mode,
                    clip_slot=resolved_clip_slot,
                )
            except Exception:
                if target_track_mode == "new":
                    self._delete_track(song, resolved_track)
                raise
            if new_track_index is not None:
                resolved_track = new_track_index
            loaded_clip = reported_track.clip_slots[resolved_clip_slot].clip
            if bool(loaded_clip.is_midi_clip):
                imported_note_count = len(
                    self._ctx.services.clip_notes._clip_note_objects(loaded_clip)
                )
        elif resolved_notes_mode is None:
            if resolved_clip_slot is not None:
                # Live drops a sample into the highlighted slot only while Session view is shown.
                self._focus_session_view_for_load()
            self._browser().load_item(item)
            self._require_loaded_audio_clip(
                item=item,
                target_track=target,
                track=resolved_track,
                clip_slot=resolved_clip_slot,
            )
        else:
            if target_track_mode != "existing":
                raise _invalid_argument(
                    message="notes_mode requires target_track_mode=existing",
                    hint="Use --target-track-mode existing when importing notes.",
                )
            if resolved_clip_slot is None:
                raise _invalid_argument(
                    message="notes_mode requires clip_slot",
                    hint="Use --clip-slot to select the destination clip.",
                )
            if not self._is_live_clip_browser_item(item):
                raise _invalid_argument(
                    message="notes_mode is supported only for MIDI clip (.alc) browser items",
                    hint="Choose a .alc target from browser search/items.",
                )
            source_track_index, source_clip = self._load_midi_clip_to_temporary_track(
                song=song,
                item=item,
            )
            try:
                target_clip = self._target_clip_for_import(
                    target_track=target,
                    clip_slot=resolved_clip_slot,
                )
                imported_note_count = self._import_clip_notes(
                    source_clip=source_clip,
                    target_clip=target_clip,
                    notes_mode=resolved_notes_mode,
                )
                self._copy_clip_name(source_clip=source_clip, target_clip=target_clip)
                length_imported = (
                    self._import_clip_length(source_clip=source_clip, target_clip=target_clip)
                    if import_length
                    else False
                )
                groove_imported = (
                    self._import_clip_groove(source_clip=source_clip, target_clip=target_clip)
                    if import_groove
                    else False
                )
            finally:
                self._delete_track(song, source_track_index)

        if track_name_before is not None and hasattr(target, "name"):
            target.name = track_name_before
        track_count_after = len(list(getattr(song, "tracks", [])))

        return {
            "track": resolved_track,
            "loaded": True,
            "item_name": str(getattr(item, "name", "")),
            "uri": uri,
            "path": serialized["path"],
            "clip_slot": resolved_clip_slot,
            "target_track_mode": target_track_mode,
            "preserve_track_name": preserve_track_name,
            "notes_mode": resolved_notes_mode,
            "import_length": import_length,
            "import_groove": import_groove,
            "notes_imported": imported_note_count,
            "length_imported": length_imported,
            "groove_imported": groove_imported,
            "track_name": str(getattr(reported_track, "name", "")),
            "track_count": track_count_after,
            "track_count_delta": track_count_after - track_count_before,
        }
