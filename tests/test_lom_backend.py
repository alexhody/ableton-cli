"""The generic Live API commands, against objects shaped like Live's Boost.Python ones.

What matters most here is what they refuse: a path must never leave Live's own
objects, because Python internals behind them would mean running arbitrary code.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_live_backend import _SurfaceStub

from remote_script.AbletonCliRemote.command_backend import CommandError, dispatch_command
from remote_script.AbletonCliRemote.live_backend import LiveBackend
from remote_script.AbletonCliRemote.pending import PendingResult


def _boost(name: str, *bases: type, **namespace: Any) -> type:
    return type(name, bases, {"__module__": "Boost.Python", **namespace})


_Instance = _boost("instance", object)
_Enum = _boost("enum", int)


class _FunctionBase:
    def __init__(self, fn: Any, doc: str = "") -> None:
        self._fn = fn
        self.__doc__ = doc

    def __get__(self, obj: Any, owner: type) -> Any:
        return self if obj is None else lambda *args: self._fn(obj, *args)


_Function = _boost("function", _FunctionBase)


_LomObject = _boost("LomObject", _Instance)


class _Vector(_Instance):
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Any:
        return iter(self._items)

    def __getitem__(self, index: int) -> Any:
        return self._items[index]


class _Quantization(_Enum):
    name = "q_bar"


class _Note(_Instance):
    pitch = property(lambda self: 60)
    owner = property(lambda self: _LomObject())


class _Routing(_Instance):
    """Live hands these out as new records without a ``_live_ptr``."""

    def __init__(self, name: str) -> None:
        self._name = name

    display_name = property(lambda self: self._name)


class _Iterator(_Instance):
    def __len__(self) -> int:
        return 2


class _Track(_LomObject):
    def __init__(self, name: str, ptr: int) -> None:
        self._name = name
        self._live_ptr = ptr

    def _set_name(self, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError("Python argument types in\n    None.None(Track, int)\ndid not match")
        self._name = value

    def _arm(self) -> bool:
        raise RuntimeError("Main and Return Tracks have no 'Arm' state!")

    name = property(lambda self: self._name, _set_name, doc="The track's name.")
    arm = property(_arm)


class _LiveSong(_LomObject):
    def __init__(self) -> None:
        self._tempo = 116.0
        self._loop = False
        self._waiting: list[bool] = []
        self._tracks = [_Track("Bass", 1), _Track("Keys", 2)]
        self._selected = self._tracks[0]
        self._routing = "All Ins"
        self.created: list[Any] = []

    def tick(self) -> None:
        for value in self._waiting:
            self._loop = value
        self._waiting.clear()

    def _set_tempo(self, value: float) -> None:
        self._tempo = min(float(value), 999.0)

    def _create_scene(self, index: int) -> _Track:
        self.created.append(index)
        return _Track("Scene", 9)

    tempo = property(lambda self: self._tempo, _set_tempo, doc="Get/Set the tempo.")
    loop = property(lambda self: self._loop, lambda self, value: self._waiting.append(value))
    tracks = property(lambda self: _Vector(self._tracks), doc="All tracks,\nin order.")
    scale = property(lambda self: _Vector([0, 3, 5]))
    notes = property(lambda self: _Vector([_Note()]))
    quantization = property(lambda self: _Quantization(4))
    selected = property(
        lambda self: self._selected, lambda self, value: setattr(self, "_selected", value)
    )
    routings = property(lambda self: _Vector([_Routing("All Ins"), _Routing("Keyboard")]))
    iterator = property(lambda self: _Iterator())

    def _set_routing(self, value: _Routing) -> None:
        self._routing = value.display_name

    def _ignore_routing(self, value: _Routing) -> None:
        """Live keeps some values without raising."""

    routing = property(lambda self: _Routing(self._routing), _set_routing)
    stuck_routing = property(lambda self: _Routing("All Ins"), _ignore_routing)
    surfaces = property(lambda self: _Vector([_SurfaceStub()]))
    surface = property(lambda self: _SurfaceStub())
    create_scene = _Function(
        _create_scene,
        "\ncreate_scene( (Song)arg1, (int)arg2) -> Scene.Scene :\n    Create a new scene."
        "\n\n    C++ signature :\n        void create_scene(int)",
    )
    select = _Function(lambda self, track: setattr(self, "_selected", track))
    undo = _Function(lambda self: None)
    add_tempo_listener = _Function(lambda self, callback: None)

    def python_method(self) -> None:
        raise AssertionError("not part of Live's API")


@pytest.fixture
def song() -> _LiveSong:
    return _LiveSong()


@pytest.fixture
def backend(song: _LiveSong) -> LiveBackend:
    surface = _SurfaceStub()
    surface._song_obj = song
    return LiveBackend(surface)


def _run(backend: LiveBackend, command: str, /, **args: Any) -> dict[str, Any]:
    result = dispatch_command(backend, command, args)
    if isinstance(result, PendingResult):
        backend.context._song().tick()
        return result.resolve()
    return result


def _error(backend: LiveBackend, command: str, /, **args: Any) -> CommandError:
    with pytest.raises(CommandError) as exc_info:
        _run(backend, command, **args)
    assert exc_info.value.code == "INVALID_ARGUMENT"
    return exc_info.value


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("song.tempo", {"type": "float", "value": 116.0}),
        ("song.tracks.1.name", {"type": "str", "value": "Keys"}),
        ("song.quantization", {"type": "_Quantization", "value": 4, "enum": "q_bar"}),
        ("song.scale", {"type": "_Vector", "value": [0, 3, 5], "count": 3, "truncated": False}),
        ("song.tracks.0", {"type": "_Track", "value": {"type": "_Track", "name": "Bass"}}),
        (
            "song.notes",
            {
                "type": "_Vector",
                "value": [{"type": "_Note", "pitch": 60}],
                "count": 1,
                "truncated": False,
            },
        ),
    ],
)
def test_get_reads_values_objects_and_lists(backend, path, expected) -> None:
    result = _run(backend, "lom_get", path=path)

    # Live's classes live in modules such as Track; these fakes live in this one.
    prefix = f"{__name__}."
    result["type"] = result["type"].removeprefix(prefix)
    for item in result["value"] if isinstance(result["value"], list) else [result["value"]]:
        if isinstance(item, dict):
            item["type"] = item["type"].removeprefix(prefix)
    assert result == {"path": path, **expected}


@pytest.mark.parametrize(
    "path",
    [
        "",
        "live_set",
        "song.",
        "song..tempo",
        "song.missing",
        "song.tracks.2",
        "song.tracks.-1",
        "song.tracks.name",
        "song.tempo.real",
        "song.create_scene",
        "song._tempo",
        "song.__class__",
        "song.created",
        "song.python_method",
        "song.surface",
        "song.surfaces.0",
        "song.surfaces.0.song",
        "song.tracks.0.arm",
    ],
)
def test_get_refuses_anything_that_is_not_a_readable_live_property(backend, path) -> None:
    _error(backend, "lom_get", path=path)


def test_get_passes_on_what_live_says(backend) -> None:
    assert "no 'Arm' state" in _error(backend, "lom_get", path="song.tracks.0.arm").message


def test_a_list_hides_objects_that_are_not_lives(backend) -> None:
    assert _run(backend, "lom_get", path="song.surfaces")["value"] == [
        {"type": "not_a_live_object"}
    ]


def test_set_returns_the_value_live_reports_a_tick_later(backend, song) -> None:
    result = _run(backend, "lom_set", path="song.loop", value=True)

    assert result == {
        "path": "song.loop",
        "type": "bool",
        "value": True,
        "requested": True,
        "warnings": [],
    }


def test_set_says_when_live_kept_another_value(backend) -> None:
    result = _run(backend, "lom_set", path="song.tempo", value=5000)

    assert result["value"] == 999.0
    assert result["warnings"] == ["value_differs_from_requested"]


def test_set_accepts_another_live_object_by_path(backend, song) -> None:
    result = _run(backend, "lom_set", path="song.selected", value={"$path": "song.tracks.1"})

    assert song.selected.name == "Keys"
    assert result["warnings"] == []


def test_set_compares_records_by_their_fields(backend) -> None:
    keyboard = {"$path": "song.routings.1"}

    applied = _run(backend, "lom_set", path="song.routing", value=keyboard)
    kept = _run(backend, "lom_set", path="song.stuck_routing", value=keyboard)

    assert applied["value"]["display_name"] == "Keyboard"
    assert applied["warnings"] == []
    assert kept["warnings"] == ["value_differs_from_requested"]


def test_an_iterator_is_an_object_not_a_list(backend) -> None:
    result = _run(backend, "lom_get", path="song.iterator")

    assert result["value"] == {"type": f"{__name__}._Iterator"}
    _error(backend, "lom_get", path="song.iterator.0")


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("song", 1),
        ("song.tracks", 1),
        ("song.tracks.0", 1),
        ("song.tempoo", 1),
        ("song._tempo", 1.0),
        ("song.created", []),
        ("song.create_scene", 1),
        ("song.tracks.0.name", 5),
        ("song.selected", {"$path": "song.surface"}),
        ("song.selected", {"path": "song.tracks.1"}),
        ("song.surface.x", 1),
    ],
)
def test_set_refuses_unknown_read_only_and_private_targets(backend, song, path, value) -> None:
    _error(backend, "lom_set", path=path, value=value)

    assert "tempoo" not in vars(song)


def test_set_needs_a_value_but_null_is_one(backend) -> None:
    _error(backend, "lom_set", path="song.tempo")
    _run(backend, "lom_set", path="song.selected", value=None)


def test_call_runs_a_live_function(backend, song) -> None:
    result = _run(backend, "lom_call", path="song.create_scene", args=[-1])

    assert song.created == [-1]
    assert result["value"]["name"] == "Scene"
    assert _run(backend, "lom_call", path="song.select", args=[{"$path": "song.tracks.1"}]) == {
        "path": "song.select",
        "type": "NoneType",
        "value": None,
    }
    assert song.selected.name == "Keys"


@pytest.mark.parametrize(
    ("path", "args"),
    [
        ("song", []),
        ("song.tempo", []),
        ("song.create_scene", []),
        ("song.create_scene", "x"),
        ("song.python_method", []),
        ("song.__init__", []),
        ("song.add_tempo_listener", [1]),
        ("song.undo", []),
        ("song.surface.song", []),
    ],
)
def test_call_refuses_what_is_not_a_plain_live_function(backend, song, path, args) -> None:
    _error(backend, "lom_call", path=path, args=args)

    assert song.created == []


def test_describe_lists_properties_and_functions(backend) -> None:
    result = _run(backend, "lom_describe", path="song")

    properties = {item["name"]: item for item in result["properties"]}
    functions = {item["name"]: item for item in result["functions"]}
    assert properties["tempo"] == {
        "name": "tempo",
        "writable": True,
        "doc": "Get/Set the tempo.",
    }
    assert properties["tracks"]["writable"] is False
    assert properties["tracks"]["doc"] == "All tracks, in order."
    assert functions["create_scene"] == {
        "name": "create_scene",
        "signature": "create_scene( (Song)arg1, (int)arg2) -> Scene.Scene",
        "doc": "Create a new scene.",
    }
    assert not {"python_method", "add_tempo_listener", "undo"} & set(functions)
    _error(backend, "lom_describe", path="song.tempo")
