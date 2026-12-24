---
name: ableton-cli
description: Control and inspect Ableton Live with ableton-cli in non-interactive workflows. Use when an agent or script needs deterministic setup checks, transport control, track and clip operations, browser loading, and stable JSON command mappings.
---

# Ableton Live Control with ableton-cli

## Quick start

```bash
uv run ableton-cli doctor
uv run ableton-cli ping
uv run ableton-cli song info
uv run ableton-cli transport play
uv run ableton-cli transport stop
```

## Commands

### Setup / Diagnostics

```bash
uv run ableton-cli doctor
uv run ableton-cli install-remote-script --yes
uv run ableton-cli install-remote-script --dry-run
uv run ableton-cli install-skill --yes
uv run ableton-cli install-skill --target claude --yes
uv run ableton-cli install-skill --target cursor --yes
uv run ableton-cli install-skill --dry-run
uv run ableton-cli ping
uv run ableton-cli wait-ready
```

After `install-remote-script --yes`, restart Ableton Live. Live loads the Remote Script only when it starts; re-selecting the Control Surface keeps the old code running.

To verify that the latest Remote Script is active, run `uv run ableton-cli --output json ping` and confirm:
- `result.remote_script_version` is the expected version
- `result.supported_commands` includes the newly added command names

`doctor` warns in `remote_script_source` when Live still runs older code than the installed files.

### Song / Session

```bash
uv run ableton-cli song info
uv run ableton-cli song new
uv run ableton-cli song undo
uv run ableton-cli song redo
uv run ableton-cli song save --path /tmp/demo.als
uv run ableton-cli song export audio --path /tmp/demo.wav
```

`song save` and `song export audio` fail with `not_supported_by_live_api` on current Live
versions (Live exposes no save/export to scripts); save and export from Live itself.

```bash
uv run ableton-cli song scale get
uv run ableton-cli song scale set --root A --name Minor --mode
uv run ableton-cli session info
uv run ableton-cli session snapshot
uv run ableton-cli session diff --from ./snapshot-before.json --to ./snapshot-after.json
uv run ableton-cli session watch --interval-ms 500 --scope all --count 5
uv run ableton-cli session events --events tempo,is_playing --count 5
uv run ableton-cli session events --idle-timeout-ms 5000
uv run ableton-cli session capture --track-index 0 --slot 0 --bars 8 --start 32 --set-routing
uv run ableton-cli session capture-tracks --track-index 0 --track-index 3 --start 304 --bars 8 --bypass-main-devices
uv run ableton-cli session capture-tracks --track-index 0 --start 304 --bars 8 --copy-to ./captures
uv run ableton-cli session stop-all-clips
```

### Tracks

```bash
uv run ableton-cli tracks list
uv run ableton-cli tracks create midi
uv run ableton-cli tracks create midi --index 1
uv run ableton-cli tracks create audio
uv run ableton-cli tracks create audio --index 1
uv run ableton-cli tracks delete 2
```

### Transport

```bash
uv run ableton-cli transport play
uv run ableton-cli transport stop
uv run ableton-cli transport toggle
uv run ableton-cli transport tempo get
uv run ableton-cli transport tempo set 128
uv run ableton-cli transport position get
uv run ableton-cli transport position set 32
uv run ableton-cli transport rewind
uv run ableton-cli transport loop get
uv run ableton-cli transport loop set --start 32 --end 64 --enabled true
uv run ableton-cli transport loop set --enabled false
uv run ableton-cli transport punch get
uv run ableton-cli transport punch set --in true --out true
uv run ableton-cli transport metronome get
uv run ableton-cli transport metronome set true
uv run ableton-cli transport signature get
uv run ableton-cli transport signature set 7/8
uv run ableton-cli transport launch-quantization get
uv run ableton-cli transport launch-quantization set 1-bar
uv run ableton-cli transport capture-midi
```

`transport loop` is the Arrangement loop, at least 1 beat long and inside the song length; punch
in and out act at its start and end. `metronome get` also returns `count_in_bars`, which Live
lets scripts read but not change. `capture-midi` fails with `INVALID_ARGUMENT` when Live has
nothing to capture.

### Arrangement

```bash
uv run ableton-cli arrangement record start
uv run ableton-cli arrangement record stop
uv run ableton-cli arrangement locator list
uv run ableton-cli arrangement locator add 32 --name Drop
uv run ableton-cli arrangement locator rename Chorus --name Drop
uv run ableton-cli arrangement locator jump --index 0
uv run ableton-cli arrangement locator jump --next
uv run ableton-cli arrangement locator delete --index 0
uv run ableton-cli arrangement clip create 0 --start 8 --length 4
uv run ableton-cli arrangement clip create 0 --start 8 --length 4 --notes-json '[{"pitch":60,"start_time":0.0,"duration":0.5,"velocity":100,"mute":false}]'
uv run ableton-cli arrangement clip create 1 --start 16 --length 8 --audio-path /tmp/loop.wav
uv run ableton-cli arrangement clip list
uv run ableton-cli arrangement clip list --track 0
uv run ableton-cli arrangement clip notes add 0 0 --notes-file ./notes.json
uv run ableton-cli arrangement clip notes get 0 0 --start-time 0.0 --end-time 4.0 --pitch 60
uv run ableton-cli arrangement clip notes clear 0 0 --pitch 60
uv run ableton-cli arrangement clip notes replace 0 0 --notes-json '[{"pitch":65,"start_time":0.25,"duration":0.5,"velocity":100,"mute":false}]'
uv run ableton-cli arrangement clip notes import-browser 0 0 sounds/Bass\ Loop.alc --mode replace --import-length --import-groove
uv run ableton-cli arrangement clip delete 0 0
uv run ableton-cli arrangement clip delete 0 --start 8 --end 16
uv run ableton-cli arrangement clip delete 0 --all
uv run ableton-cli arrangement clip props get 0 0
uv run ableton-cli arrangement clip loop set 0 0 --start 0 --end 16 --enabled true
uv run ableton-cli arrangement clip marker set 0 0 --start-marker 0 --end-marker 16
uv run ableton-cli arrangement clip warp get 0 0
uv run ableton-cli arrangement clip warp set 0 0 --enabled true --mode beats
uv run ableton-cli arrangement clip gain set 0 0 --db -6
uv run ableton-cli arrangement clip transpose set 0 0 --semitones -1
uv run ableton-cli arrangement clip file replace 0 0 --audio-path /tmp/replacement.wav
uv run ableton-cli arrangement from-session --scenes "0:24,1:48"
```

`arrangement clip create` and `arrangement from-session` leave the playhead where it was.

Locators are indexed in time order, so indexes shift when one is added or deleted.
- `add` and `delete` need the transport stopped, and put the playhead back afterwards.
- Live snaps a new locator to the Arrangement grid, which depends on the zoom level. Read the real
  position from `result.locator.time`; `warnings` then holds `locator_snapped_to_grid`.
- `add` fails with `INVALID_ARGUMENT` when it would land on an existing locator, or past the song
  end. A locator can't be moved: delete it and add a new one.
- During playback, `jump` returns `queued: true` and Live jumps at the launch quantization.

To chop a slice out of an audio file, create the clip, then `loop set` the slice range
(the arrangement clip length follows the loop), then `marker set` the same range. Live
ignores a start marker past the loop end, so `marker set` before `loop set` fails with
`INVALID_ARGUMENT`; `marker set` and `loop set` read their values back and fail the same
way whenever Live does not apply the requested range.

### Remix / Audio Workflow

```bash
uv run ableton-cli remix init --source /abs/anime_song.wav --project ./proj --rights-status private_test
uv run ableton-cli remix inspect --project ./proj/remix_project.json
uv run ableton-cli audio asset add --project ./proj/remix_project.json --role vocal --path /abs/vocal.wav
uv run ableton-cli audio asset add --project ./proj/remix_project.json --role instrumental --path /abs/instrumental.wav
uv run ableton-cli audio asset list --project ./proj/remix_project.json
uv run ableton-cli audio asset remove --project ./proj/remix_project.json --role vocal --path /abs/vocal.wav
uv run ableton-cli audio sections import --project ./proj/remix_project.json --sections "intro:1-8,verse:9-24,pre:25-32,chorus:33-48"
uv run ableton-cli audio beatgrid import --project ./proj/remix_project.json --downbeats "0.0,1.395,2.790"
uv run ableton-cli audio analyze --project ./proj/remix_project.json --detect bpm,key --manual-bpm 172 --manual-key "A minor"
uv run ableton-cli remix set-target --project ./proj/remix_project.json --bpm 174 --key "F minor"
uv run ableton-cli remix plan --project ./proj/remix_project.json --style anime-club
uv run ableton-cli remix arrange --project ./proj/remix_project.json --form anime-dnb
uv run ableton-cli remix import-assets --project ./proj/remix_project.json --to-arrangement
uv run ableton-cli remix apply --project ./proj/remix_project.json --dry-run
uv run ableton-cli remix apply --project ./proj/remix_project.json --yes
uv run ableton-cli remix generate drums --project ./proj/remix_project.json --style dnb --section chorus_drop --humanize 0.3 --seed 42
uv run ableton-cli remix generate bass --project ./proj/remix_project.json --pattern offbeat --key "F minor" --follow-chords
uv run ableton-cli remix generate chords --project ./proj/remix_project.json --progression "i-VI-III-VII" --key "F minor" --voicing drop2
uv run ableton-cli remix generate chords --project ./proj/remix_project.json --progression "Cmaj7 A7 Dm7 G7" --apply --track 2 --clip 0
uv run ableton-cli remix vocal-chop --project ./proj/remix_project.json --source vocal --section chorus --slice 1/8 --create-trigger
uv run ableton-cli remix mastering profile list
uv run ableton-cli remix mastering target set --project ./proj/remix_project.json --profile anime-club-demo --true-peak-dbtp-max -1.0
uv run ableton-cli remix mastering reference add --project ./proj/remix_project.json --path ./refs/reference.wav --role commercial-reference --id ref-main
uv run ableton-cli remix mastering reference list --project ./proj/remix_project.json
uv run ableton-cli remix mastering reference remove --project ./proj/remix_project.json --id ref-main
uv run ableton-cli remix mastering report add --project ./proj/remix_project.json --kind loudness --report ./proj/reports/remix_loudness.json
uv run ableton-cli remix mastering plan --project ./proj/remix_project.json --target anime-club-demo --chain utility,eq8,compressor,limiter
uv run ableton-cli remix mastering apply --project ./proj/remix_project.json --dry-run
uv run ableton-cli remix mastering apply --project ./proj/remix_project.json --yes
uv run ableton-cli remix mastering qa --project ./proj/remix_project.json --render ./renders/remix.wav --strict
uv run ableton-cli audio stems list --project ./proj/remix_project.json
uv run ableton-cli remix qa --project ./proj/remix_project.json --include-mastering --render ./renders/remix.wav
uv run ableton-cli remix export-plan --project ./proj/remix_project.json --target /abs/out/remix.wav
```

Remix commands are manifest-first. Use `remix plan` and `remix apply --dry-run` before writing to Live. Store only cleared, private-test, or original material in remix manifests.

Mastering workflow is measurement-first:
- Loudness, spectrum, band-share and reference measurement come from the `analysis` plugin
  (the `ableton-cli-analysis` repository, installed with `plugins install`; it needs `ffmpeg`
  and `ffprobe`). Check `plugins list` for `analysis` before relying on it; if it is missing,
  ask the user before installing it.
- After every render, write `analysis loudness analyze` and `analysis spectrum analyze`
  reports with `--report-out`, register each with `remix mastering report add --kind
  loudness|spectrum|reference_compare --report <json>`, then run `remix mastering qa`.
  `report add` rejects a report missing a field QA reads.
- Do not chase LUFS by increasing limiter pressure when true peak is close to ceiling.
- Treat large spectrum deltas as mix/stem issues before using master EQ compensation.
- To find which track owns a band, run `session capture-tracks` per section (it solos each
  track into a temporary capture track and restores solos, the temporary track, and any
  bypassed main devices even on failure), then pass each `captures[].label` and
  `captures[].file_path` to `analysis spectrum shares --stem LABEL=PATH`. A non-empty
  `captures[].also_soloed` names tracks Live soloed along with the target (heard in that capture).
- `session capture` and `session capture-tracks` need `--start` (in beats) at least one bar
  in: playback starts first, the playhead moves one bar before `--start`, and launch
  quantization begins the recording at `--start`. The result reports `recorded_start_beat`;
  a recording that began elsewhere (launch quantization other than 1 Bar) fails with
  `step: verify_recorded_start`.
- Live records into the Set's `Samples/Recorded` folder. For a Set that was never saved,
  that folder is in Live's temporary project, and Live deletes it when it closes without
  saving. Pass `--copy-to DIR` to keep the takes: `file_path` then names the copy and
  `recorded_file_path` the take Live wrote.
- After `session capture`, the take plays over the arrangement on the next play. To return to
  the arrangement, run `session stop-all-clips`, then `lom set song.back_to_arranger false`.
- Run `remix mastering apply --dry-run` before `--yes`.
- Pick device/preset targets from `browser search`; do not assume fixed URI availability.
- If a standard effect wrapper fails on locale/device-variant parameter names, switch to generic parameter list/set commands.

### Offline Live Set Files

```bash
uv run ableton-cli set inspect --path ./Song\ Project/Song.als
uv run ableton-cli set lint --path ./Song\ Project/Song.als
uv run ableton-cli set diff --from ./Song\ Project/Song.als --to ./Song\ Project/Song-v2.als
uv run ableton-cli set automation write --path ./Song\ Project/Song.als --out ./Song\ Project/Song-auto.als --track-index 0 --target device.1.Frequency --points-json '[{"time":0,"value":500},{"time":64,"value":8000}]'
uv run ableton-cli set automation write --path ./Song\ Project/Song.als --out ./Song\ Project/Song-sends.als --track-name Keys --target send.0 --points-json '[{"time":0,"value":0.1},{"time":32,"value":0.6}]'
uv run ableton-cli set automation write --path ./Song\ Project/Song.als --out ./Song\ Project/Song-tempo.als --main --target mixer.tempo --points-json '[{"time":0,"value":120},{"time":128,"value":132}]'
```

`set` commands read `.als` files directly and never contact Live. They accept Live 12
sets only (`SET_SCHEMA_UNSUPPORTED` otherwise) and fail with `SET_FILE_INVALID` for
files that are not gzip-compressed Live Set XML. `set lint` exits `20` with
`SET_INTEGRITY_FAILED` when the set has integrity errors (duplicate or dangling global
IDs, bad `NextPointeeId`); missing project samples are warnings, and library samples
are counted in `result.media` as unchecked, not verified. `set inspect` reports the
effective tempo, which follows arrangement tempo automation over the manual value.

`set automation write` is the way to write arrangement automation; the Remote Script can
only write session clip envelopes.

Automation in a composition workflow:

- Clip-level changes (a filter sweep inside one clip): `clip envelope set|shape` on a
  session clip. Live 12 refuses clip envelopes on arrangement clips
  (`create_automation_envelope` raises "Not a session clip"), and
  `arrangement from-session` copies notes into new clips, so session envelopes do not
  carry over to the arrangement.
- Arrangement automation: save the Set in Live by hand, then `set automation write`.
  `song save` and `song export audio` always fail with `not_supported_by_live_api`,
  because Live exposes no save or export to scripts.

`set automation write` writes a new set (`--out` must not exist and its
directory must exist; save the open set in Live first, then open the output in Live).
Pass exactly one of `--track-index`, `--track-name`, `--return-track-index`, `--main`.
Targets: `mixer.volume`, `mixer.pan`, `mixer.tempo` (`--main` only), `send.<return index>`,
`device.<device index>.<parameter XML tag>`. Values are Live's internal parameter values,
not the normalized values `track volume set` / `track send set` take: volume and sends are
linear gain (1.0 = 0 dB, 0.5 = about -6 dB) and device frequencies are in Hz. They are
validated against the parameter's range; on/off and choice parameters are rejected, and
an unknown device tag fails with `details.available_parameters`. It replaces any lane for
the same parameter and is blocked by `--read-only`.

### Track

```bash
uv run ableton-cli track info --track-index 0
uv run ableton-cli track volume get --track-index 0
uv run ableton-cli track volume set 0.7 --track-index 0
uv run ableton-cli track name set "Lead Synth" --track-index 0
uv run ableton-cli track mute get --track-index 0
uv run ableton-cli track mute set true --track-index 0
uv run ableton-cli track solo get --track-index 0
uv run ableton-cli track solo set true --track-index 0
uv run ableton-cli track arm get --track-index 0
uv run ableton-cli track arm set false --track-index 0
uv run ableton-cli track panning get --track-index 0
uv run ableton-cli track panning set -0.25 --track-index 0
uv run ableton-cli track meter get --track-index 0 --samples 20 --interval-ms 50
uv run ableton-cli track send get 1 --track-index 0
uv run ableton-cli track send set 1 0.6 --track-index 0
uv run ableton-cli track routing input get --selected-track
uv run ableton-cli track routing input set --type Ext.\ In --channel 1/2 --track-index 0
uv run ableton-cli track routing output get --track-index 0
uv run ableton-cli track routing output set --type Master --channel 3/4 --track-index 0
```

Ref-aware commands use selector flags, not positional indexes.
Track selectors: `--track-index`, `--track-name`, `--selected-track`, `--track-query`, `--track-ref`
(`device` commands also accept `--return-track-index`, `--return-track-name`).
Device selectors: `--device-index`, `--device-name`, `--selected-device`, `--device-query`, `--device-ref`.
Parameter selectors: `--parameter-index`, `--parameter-name`, `--parameter-query`, `--parameter-key`, `--parameter-ref`.
Reuse `stable_ref` values emitted by `tracks list`, `track info`, synth/effect finds, and parameter listings when you need an exact session-local target.

### Return Track

```bash
uv run ableton-cli return-tracks list
uv run ableton-cli return-tracks create
uv run ableton-cli return-tracks delete 2
uv run ableton-cli return-track volume get 0
uv run ableton-cli return-track volume set 0 0.5
uv run ableton-cli return-track mute get 0
uv run ableton-cli return-track mute set 0 true
uv run ableton-cli return-track solo get 0
uv run ableton-cli return-track solo set 0 false
uv run ableton-cli return-track meter get 0 --samples 20 --interval-ms 50
```

### Master / Mixer

```bash
uv run ableton-cli master info
uv run ableton-cli master volume get
uv run ableton-cli master volume set 0.85
uv run ableton-cli master panning get
uv run ableton-cli master panning set 0.0
uv run ableton-cli master meter get --samples 20 --interval-ms 50
uv run ableton-cli master devices list
uv run ableton-cli device insert Limiter --main
uv run ableton-cli device parameters list --main --device-name "Glue Compressor"
uv run ableton-cli device parameter set-display -10 --main --device-name "Glue Compressor" --parameter-name Threshold
uv run ableton-cli device parameter select 4 --main --device-name "Glue Compressor" --parameter-name Ratio
uv run ableton-cli device move --to-index 0 --main --device-index 2
uv run ableton-cli device delete --main --device-index 3
uv run ableton-cli master effect eq8 keys
uv run ableton-cli master effect eq8 set 0.42 --device-query "EQ Eight" --parameter-key band1_gain
uv run ableton-cli master effect eq8 observe --device-query "EQ Eight"
uv run ableton-cli master effect limiter keys
uv run ableton-cli master effect limiter set 0.4 --device-query "Limiter" --parameter-key ceiling
uv run ableton-cli master effect limiter observe --device-query "Limiter"
uv run ableton-cli master effect compressor keys
uv run ableton-cli master effect compressor set 0.3 --device-query "Compressor" --parameter-key ratio
uv run ableton-cli master effect compressor observe --device-query "Compressor"
uv run ableton-cli master effect utility keys
uv run ableton-cli master effect utility set 0.5 --device-query "Utility" --parameter-key gain
uv run ableton-cli master effect utility observe --device-query "Utility"
uv run ableton-cli mixer crossfader get
uv run ableton-cli mixer crossfader set -0.2
uv run ableton-cli mixer cue-volume get
uv run ableton-cli mixer cue-volume set 0.75
uv run ableton-cli mixer cue-routing get
uv run ableton-cli mixer cue-routing set Ext.\ Out
```

### Clip

```bash
uv run ableton-cli clip create 0 0 --length 4
uv run ableton-cli clip notes add 0 0 --notes-json '[{"pitch":60,"start_time":0.0,"duration":0.5,"velocity":100,"mute":false}]'
uv run ableton-cli clip notes add 0 0 --notes-file ./notes.json
uv run ableton-cli clip notes add 0 0 --pattern "c3 ~ [e3 g3] c4*2" --pattern-length 4
uv run ableton-cli clip notes get 0 0 --start-time 0.0 --end-time 4.0 --pitch 60
uv run ableton-cli clip notes clear 0 0 --start-time 0.0 --end-time 1.0
uv run ableton-cli clip notes replace 0 0 --notes-json '[{"pitch":65,"start_time":0.25,"duration":0.5,"velocity":100,"mute":false}]' --start-time 0.0 --end-time 1.0
uv run ableton-cli clip notes update 0 0 --notes-json '[{"note_id":3,"velocity":90,"probability":0.75}]'
uv run ableton-cli clip notes import-browser 0 1 sounds/Bass\ Loop.alc --mode replace --import-length --import-groove
uv run ableton-cli clip notes quantize 0 0 --grid 1/16 --strength 0.8 --start-time 0.0 --end-time 4.0
uv run ableton-cli clip notes humanize 0 0 --timing 0.05 --velocity 5
uv run ableton-cli clip notes velocity-scale 0 0 --scale 1.1 --offset -3
uv run ableton-cli clip notes transpose 0 0 --semitones 2 --start-time 0.0 --end-time 4.0
uv run ableton-cli clip notes transpose-in-scale 0 0 --root C --scale major --degrees 1
uv run ableton-cli clip notes arpeggiate 0 0 --mode up --rate 1/16 --gate 0.9
uv run ableton-cli clip notes arpeggiate 0 0 --mode random --seed 42
uv run ableton-cli clip notes euclidean 0 0 --pitch 36 --steps 16 --pulses 5 --length 4 --mode replace
uv run ableton-cli clip notes ratchet 0 0 --division 2 --probability 1.0
uv run ableton-cli clip notes ratchet 0 0 --division 4 --probability 0.6 --seed 42
uv run ableton-cli clip notes retrograde 0 0 --loop-length 4
uv run ableton-cli clip notes apply-groove 0 0 --groove-file groove.json --timing-amount 1.0 --velocity-amount 0.5
uv run ableton-cli clip envelope set 0 0 --points-json '[{"time":0.0,"value":0.1},{"time":4.0,"value":0.9}]' --device-index 0 --parameter-key filter_cutoff
uv run ableton-cli clip envelope shape 0 0 --device-index 0 --parameter-key filter_cutoff --shape ramp --from 0.1 --to 0.9 --start 0 --length 4 --resolution 16
uv run ableton-cli clip envelope clear 0 0 --device-index 0 --parameter-key filter_cutoff
uv run ableton-cli clip envelope clear 0 0 --all
uv run ableton-cli clip groove get 0 0
uv run ableton-cli browser search .agr --path user_library
uv run ableton-cli clip groove set 0 0 "user_library/Grooves/My Groove.agr"
uv run ableton-cli clip groove amount set 0 0 0.6
uv run ableton-cli clip groove clear 0 0
uv run ableton-cli clip name set 0 0 "Hook"
uv run ableton-cli clip name set-many 0 --map "1:Main,2:Var,5:Peak"
uv run ableton-cli clip fire 0 0
uv run ableton-cli clip stop 0 0
uv run ableton-cli clip active get 0 0
uv run ableton-cli clip active set 0 0 false
uv run ableton-cli clip duplicate 0 0 1
uv run ableton-cli clip duplicate-many 0 0 --to 2,4,5,6
uv run ableton-cli clip place-pattern 0 --clip 0 --scenes Intro,Drop,Peak
uv run ableton-cli audio transient analyze --path ./loops/drum-break.wav --bpm 174 --max-slices 16
uv run ableton-cli audio groove extract --path ./loops/drum-break.wav --bpm 174 --grid 1/16 --out groove.json
uv run ableton-cli clip cut-to-drum-rack --source-file ./loops/drum-break.wav --transient --bpm 174 --max-slices 16 --create-trigger-clip --trigger-clip-slot 1
uv run ableton-cli clip cut-to-drum-rack --source-track 1 --source-clip 0 --slice-count 8 --create-trigger-clip --trigger-clip-slot 1
uv run ableton-cli clip props get 0 0
uv run ableton-cli clip loop set 0 0 --start 0 --end 16 --enabled true
uv run ableton-cli clip marker set 0 0 --start-marker 0 --end-marker 16
uv run ableton-cli clip warp get 0 0
uv run ableton-cli clip warp set 0 0 --enabled true --mode complex-pro
uv run ableton-cli clip warp conform 0 0 --source-bpm 174 --target-bpm 168 --profile full-mix --verify
uv run ableton-cli clip warp-marker list 0 0
uv run ableton-cli clip warp-marker add 0 0 --beat-time 33.0
uv run ableton-cli clip warp-marker add 0 0 --beat-time 33.0 --sample-time 12.345
uv run ableton-cli clip warp-marker move 0 0 --beat-time 33.0 --distance -0.5
uv run ableton-cli clip warp-marker remove 0 0 --beat-time 33.0
uv run ableton-cli clip gain set 0 0 --db -3.0
uv run ableton-cli clip transpose set 0 0 --semitones 2
uv run ableton-cli clip file replace 0 0 --audio-path /tmp/replacement.wav
uv run ableton-cli clip file path get 0 0
```

A note's `start_time` is in beats from the clip's beat 0 and can be negative: such a note sits before
the clip start and is silent there. Note edits keep it in place.

`clip gain set` and `arrangement clip gain set` take `--db` from -40 to 24, as Live displays it (0 is
the file's own level), and return the gain Live then shows. To silence a clip, use `clip active set`.

Audio-only clip commands: `clip gain set`, `clip transpose set`, `clip warp get|set`,
`clip warp-marker ...`, `clip file path get`, and `arrangement clip gain set|transpose set`
fail with `INVALID_ARGUMENT` ("clip must be an audio clip") on a MIDI clip. To transpose MIDI,
use `clip notes transpose`.

Notes: `clip notes` commands (and `arrangement clip notes`) act on every note in the clip,
including notes outside the loop or past the clip end. Use `--start-time`/`--end-time` to limit
them to a range. A note replaces one with the same pitch and start time, and `note_count` from
`add` (`added_count` from `replace`) counts the notes that are in the clip afterwards.
`clip duplicate` copies the whole clip (loop, markers, envelopes, colour, all note fields), MIDI
or audio.

Grooves: Live 12 has no `grooves` browser root. `.agr` files sit under `user_library/Grooves/...`
and `packs/Core Library/Grooves/...`, so find one with `browser search .agr --path <root>`.
`clip groove set` reuses a groove already in Live's Groove Pool with the same name, and otherwise
loads the `.agr` into the pool first. A reused groove carries the warning
`groove_matched_by_name_only`, because the pool doesn't say which file it came from. `clip groove get` reports only `groove_name` (the pool
entry); the browser `groove_uri`/`groove_path` are returned by `set` only.
`clip groove amount set` sets the Timing amount of the clip's Groove Pool entry. Live has no
per-clip amount, so it changes every clip using that groove; the result carries the warning
`groove_amount_shared_by_clips_using_groove`. Live has no way to remove a clip's groove, so
`clip groove clear` on a clip that has one fails with `not_supported_by_live_api`; setting the
amount to 0 turns off its timing.
When the pool has no default groove, Live makes a newly loaded groove the Set's default, and
every clip created or loaded afterwards gets it. The API can't read or change that default.
`clip groove set` reports `added_to_groove_pool: true` and the warning
`groove_may_be_default_for_new_clips` when it loads a groove. To stop new clips from getting
the groove, untick its default in Live's Groove Pool, and don't save it into a template.

### Scenes

```bash
uv run ableton-cli scenes list
uv run ableton-cli scenes create
uv run ableton-cli scenes create --index 1
uv run ableton-cli scenes name set 1 "Build"
uv run ableton-cli scenes name set 1 ""
uv run ableton-cli scenes fire 1
uv run ableton-cli scenes delete 1
uv run ableton-cli scenes move 1 2   # fails: Live 12 has no scene move API
```

`scenes name set <scene> ""` clears a scene name. `scenes delete` refuses to delete the last
scene. `scenes move` stays in the command surface but always fails with
`not_supported_by_live_api`, because Live 12 has no scene move API.

### Browser

```bash
uv run ableton-cli browser tree all
uv run ableton-cli browser items-at-path drums/Kits
uv run ableton-cli browser item drums/Kits
uv run ableton-cli browser item query:Synths#Operator
uv run ableton-cli browser categories all
uv run ableton-cli browser items drums/Kits --item-type loadable --limit 100 --offset 0
uv run ableton-cli browser search drift --item-type loadable
uv run ableton-cli browser search "Drum Rack" --path drums --item-type loadable --limit 10
uv run ableton-cli browser search "Kit" --path drums --item-type loadable --limit 10
uv run ableton-cli browser load 0 query:Synths#Operator
uv run ableton-cli browser load 0 instruments/Drift
uv run ableton-cli browser load-drum-kit 0 <rack-uri-from-search> --kit-uri <kit-uri-from-search>
uv run ableton-cli browser load-drum-kit 0 <rack-uri-from-search> --kit-path <kit-path-from-search>
```

For composition workflows, do not hard-code Drum Rack or kit targets. First run
`uv run ableton-cli --timeout-ms 15000 --output json wait-ready`, then use `browser search`
to select exact `uri` or `path` values from the active Live browser catalog before calling
`browser load-drum-kit` or `browser load`.

`browser load <track> <target> --clip-slot <n>` places clips:

- A sample (`.wav`, `.aif`, ...) on an audio track becomes a clip in slot `n`. If Live
  creates no clip there, the command fails with `INVALID_ARGUMENT` instead of reporting
  `loaded: true`.
- A Live Clip (`.alc`) replaces whatever is in slot `n`, with its notes or audio, loop, markers
  and name, but not its instrument. The extra track Live creates for it is deleted. A MIDI clip
  needs a MIDI track and an audio clip an audio track; otherwise the command fails with
  `INVALID_ARGUMENT` and leaves the Set as it was.
- Without `--clip-slot`, Live puts a `.alc` on a new track, with its instrument. The result's
  `track`, `clip_slot` and `track_name` then describe that new track. With
  `--target-track-mode existing` or `new`, the clip goes into the selected scene's slot instead.
- Loading a `.alc` switches Live to Session view, because Live ignores the load otherwise.
- `--import-length` copies the source clip's loop and markers, not just its length.
- Live's scale follows the clip that is open in Clip View, so a loaded clip can change what
  `song scale get` returns. Setting the scale while that clip is open changes the clip's scale too.

### Batch

```bash
uv run ableton-cli batch run --steps-file ./steps.json
uv run ableton-cli batch run --continue-on-error --steps-file ./steps.json
uv run ableton-cli batch run --steps-json '{"steps":[{"name":"song_info","args":{}}]}'
echo '{"steps":[{"name":"song_info","args":{}}]}' | uv run ableton-cli batch run --steps-stdin
uv run ableton-cli batch stream
echo '{"id":"req-1","steps":[{"name":"song_info","args":{}}]}' | uv run ableton-cli batch stream
```

### Device

```bash
uv run ableton-cli device parameter set 0.25 --track-index 0 --device-index 0 --parameter-index 0
uv run ableton-cli device chains list --track-index 0 --device-index 0
uv run ableton-cli device macro list --track-index 0 --device-index 0
uv run ableton-cli device macro set 0 64.0 --track-index 0 --device-index 0
uv run ableton-cli device parameter set 0.5 --track-index 0 --device-ref device:12 --parameter-index 0
uv run ableton-cli device parameters list --track-name Vox --device-name "Auto Shift"
uv run ableton-cli device parameter set-display -18 --track-name Bass --device-name Compressor --parameter-name Threshold
uv run ableton-cli device parameter select RMS --track-name Bass --device-name Compressor --parameter-name Model
uv run ableton-cli device parameter select 1/32 --track-name Drums --device-name "Beat Repeat" --parameter-name Grid
uv run ableton-cli device active get --track-index 0 --device-index 1
uv run ableton-cli device active set false --track-index 0 --device-index 1
uv run ableton-cli device preset list --track-name Vox --device-index 0
uv run ableton-cli device preset set 2 --track-name Vox --device-index 0
uv run ableton-cli device sidechain get --track-name Bass --device-name Compressor
uv run ableton-cli device sidechain set --type "1-Kick" --channel "Post FX" --track-name Bass --device-name Compressor
uv run ableton-cli device insert Compressor --track-name Bass
uv run ableton-cli device insert "Auto Shift" --index 0 --track-name Vox
uv run ableton-cli device move --to-index 0 --track-index 0 --device-index 2
uv run ableton-cli device delete --track-index 0 --device-index 2
uv run ableton-cli device insert "Hybrid Reverb" --return-track-index 0
uv run ableton-cli device parameters list --return-track-name A-Reverb --device-index 0
uv run ableton-cli device parameter set-display 4.5 --return-track-index 0 --device-index 0 --parameter-name Decay
```

Every `device` command also takes `--return-track-index` or `--return-track-name` in place of
the track selector, to reach devices on return tracks, or `--main` for the main (master) track.
Results then report `"track": {"kind": "return", "index": N}` or `"track": {"kind": "main"}`
instead of an integer. Main-track devices have no separate `master device ...` commands: use
`device ... --main` (plus `master devices list` and the typed `master effect <type>` wrappers).

`device parameters list` works on any device, including VST/AU plug-ins and Max for Live
devices: it reports each parameter's `display` string, `value_items` for choice parameters
(`is_quantized: true`), and `step_labels` for stepped parameters. Pick the write command by
what the listing reports:

- `value_items` or `step_labels` present -> `device parameter select <label>`. Stepped
  parameters (Beat Repeat Grid/Interval/Gate, Glue Compressor Ratio/Attack/Release, Auto Pan
  Rate) are not quantized in Live, but every integer raw value has its own label (`1/32`, `4`);
  Live rejects `set-display` for them, which fails with `INVALID_ARGUMENT`.
- Otherwise (continuous) -> `device parameter set-display` in display units (dB, Hz, ms, %).
- `device parameter set` writes the raw value; every write result reports the new `display`.
`device sidechain` works on Compressor only, because Live exposes sidechain routing to
scripts for that device alone; take `--type`/`--channel` exactly from `device sidechain get`.
`device insert` needs Live 12.3+ and accepts native Live device names only; use
`browser load` for plug-ins and Max for Live devices. For pitch correction, insert
Auto Shift and set `song scale set` so it can follow the Set's scale.
`device move --to-index` is the device's final index on its track (`0..device_count-1`), in
either direction: on `[A, B, C]`, moving `A` with `--to-index 2` gives `[B, C, A]`.

### Synth

```bash
uv run ableton-cli synth find
uv run ableton-cli synth find --track 0 --type wavetable
uv run ableton-cli synth parameters list --track-index 0 --device-index 0
uv run ableton-cli synth parameter set 0.5 --track-index 0 --device-index 0 --parameter-index 0
uv run ableton-cli synth observe --track-index 0 --device-index 0
uv run ableton-cli synth wavetable keys
uv run ableton-cli synth wavetable set 0.6 --track-index 0 --device-index 0 --parameter-key filter_cutoff
uv run ableton-cli synth wavetable observe --track-index 0 --device-index 0
uv run ableton-cli synth drift keys
uv run ableton-cli synth drift set 0.4 --track-index 0 --device-index 0 --parameter-key drift_amount
uv run ableton-cli synth drift observe --track-index 0 --device-index 0
uv run ableton-cli synth meld keys
uv run ableton-cli synth meld set 0.3 --track-index 0 --device-index 0 --parameter-key spread_amount
uv run ableton-cli synth meld observe --track-index 0 --device-index 0
```

### Effect

```bash
uv run ableton-cli effect find
uv run ableton-cli effect find --track 0 --type eq8
uv run ableton-cli effect parameters list --track-index 0 --device-index 0
uv run ableton-cli effect parameter set 0.5 --track-index 0 --device-index 0 --parameter-index 0
uv run ableton-cli effect parameter set -2.0 --track-index 0 --device-index 0 --parameter-index 7
uv run ableton-cli effect observe --track-index 0 --device-index 0
uv run ableton-cli effect eq8 keys
uv run ableton-cli effect eq8 set 0.6 --track-index 0 --device-index 0 --parameter-key band1_freq
uv run ableton-cli effect eq8 observe --track-index 0 --device-index 0
uv run ableton-cli effect limiter keys
uv run ableton-cli effect limiter set 0.4 --track-index 0 --device-index 0 --parameter-key ceiling
uv run ableton-cli effect limiter observe --track-index 0 --device-index 0
uv run ableton-cli effect compressor keys
uv run ableton-cli effect compressor set 0.5 --track-index 0 --device-index 0 --parameter-key ratio
uv run ableton-cli effect compressor observe --track-index 0 --device-index 0
uv run ableton-cli effect auto-filter keys
uv run ableton-cli effect auto-filter set 0.25 --track-index 0 --device-index 0 --parameter-key lfo_rate
uv run ableton-cli effect auto-filter observe --track-index 0 --device-index 0
uv run ableton-cli effect reverb keys
uv run ableton-cli effect reverb set 0.55 --track-index 0 --device-index 0 --parameter-key size
uv run ableton-cli effect reverb observe --track-index 0 --device-index 0
uv run ableton-cli effect utility keys
uv run ableton-cli effect utility set 0.75 --track-index 0 --device-index 0 --parameter-key width
uv run ableton-cli effect utility observe --track-index 0 --device-index 0
```

### Generic Live API access

Use `lom` only when no other command does the job. Paths start at `song` or `app`; list indexes
are 0-based.

```bash
uv run ableton-cli lom describe song.tracks.0
uv run ableton-cli lom get song.tracks.0.color_index
uv run ableton-cli lom set song.tracks.0.color_index 12
uv run ableton-cli lom set song.tracks.0.name "Bass" --string
uv run ableton-cli lom set song.view.selected_track '{"$path": "song.tracks.1"}'
uv run ableton-cli lom call song.create_scene --args-json '[-1]'
```

- Run `lom describe` on the parent object first: it lists the property names, which of them are
  writable, and each function's signature.
- Values are JSON. Pass a Live object as `{"$path": "<path>"}`.
- `lom set` returns the value Live then has. When it is not the requested one, `warnings` holds
  `value_differs_from_requested`.
- Lists return at most 500 items, with the full `count` and `truncated`.
- `lom call` is destructive for `--require-confirmation`. Listener functions and undo functions
  can't be called; use `song undo` and `song redo`.
- Indexes shift when tracks, scenes or devices are added or deleted, so read them again first.

### Config / Completion

```bash
uv run ableton-cli config init
uv run ableton-cli config init --dry-run
uv run ableton-cli config show
uv run ableton-cli config set protocol_version 3
uv run ableton-cli completion
uv run ableton-cli --install-completion
uv run ableton-cli --show-completion
```

### Plugins

```bash
uv run ableton-cli plugins list
uv run ableton-cli plugins info <name>
uv run ableton-cli --plan plugins install https://github.com/<owner>/<repo>
uv run ableton-cli plugins install https://github.com/<owner>/<repo> --ref v1.2.0
uv run ableton-cli plugins update <name> --ref <branch|tag|sha>
uv run ableton-cli plugins uninstall <name>
uv run ableton-cli plugins sync
```

- Installed plugins add top-level groups (`uv run ableton-cli <plugin> ...`); `plugins list`
  shows their commands and declared side effects. Plugin commands use the same envelope,
  exit codes, `--plan`, `--read-only` and `--require-confirmation` rules as core commands.
- Plugin error codes are prefixed with the plugin name (`ACE_STEP_GENERATION_FAILED`). A plugin
  that fails to load answers every call with `PLUGIN_LOAD_FAILED`; core commands keep working.
- Installing runs third-party code. Run `--plan plugins install` first: it shows the commit the
  ref resolves to without installing. Installs are pinned to that commit.
- When `doctor` reports plugins `out_of_sync` (the environment lost them, e.g. after reinstalling
  ableton-cli), run `plugins sync`.

## Operational notes

- `track|return-track|master meter get` read output meters on Live's 0.0-1.0 meter scale (not dB),
  `--samples` times `--interval-ms` apart, and report `peak`/`mean` per channel. Meters read 0.0
  while stopped, so check `is_playing` in the result before treating a reading as silence.

- Negative positional numbers need no `--` separator; options may come before or after the value. An unknown option next to a negative number is still rejected with `No such option`.
  - Example: `uv run ableton-cli track panning set -0.25 --track-index 0`
  - Example: `uv run ableton-cli effect parameter set -2.0 --track-index 0 --device-index 0 --parameter-index 7`
- Commands are never merged in Live's undo history: one `song undo` reverts at most the last
  command that changed the Set. Live can add an entry of its own when a MIDI track is created, so
  undoing that can take two; check the result instead of counting. Each `batch run|stream` step is
  its own command; `remix apply` and `remix generate` send all their steps as one.
- For low-latency repeated automation operations, prefer `uv run ableton-cli batch stream`.
- Capability and compatibility checks are explicit through `uv run ableton-cli ping` and `uv run ableton-cli doctor`.
- Batch steps run once unless the step declares `retry`. `retry.on` defaults to `["REMOTE_BUSY"]`.
  - A retrying step carries one `meta.idempotency_key` across every attempt, so the Remote Script replays its stored response instead of applying the command twice. Adding `TIMEOUT` to `retry.on` is therefore safe for write commands too.
  - A replayed response is marked with `idempotent_replay: true` in `result` (or in `error.details` for a replayed failure).
  - A `TIMEOUT` step failure that is not retried reports `error.details.may_have_executed` (`true` / `false` / `null` when unknown). Inspect the set with a read command before resending anything other than `false`.
- A failing batch step keeps its own error code and adds `error.details.step_index`, `step_name`, `completed_steps`, and `results` (completed steps are not rolled back).
  - `batch run --continue-on-error` / `batch stream --continue-on-error` execute every step; each `results[]` entry has `ok` plus `result` or `error`. Any failure still fails the batch with `BATCH_STEP_FAILED` (exit 20) and the entries move to `error.details.results` with `failed_step_indices`.
  - Assertion failures count as step failures: a failing `previous` assert skips the step, a failing `current` assert marks the executed step failed, and the step after a failure has no `previous` payload.
- Protocol version 3 is required. On `PROTOCOL_VERSION_MISMATCH`, run `uv run ableton-cli install-remote-script --yes`, and restart Ableton Live.
- `device delete` (including `--main`) is destructive. Live API unsupported operations fail explicitly with `not_supported_by_live_api`.
- Standard wrapper commands (`synth <type> ...`, `effect <type> ...`) are strict and intentionally fail if required parameter names are missing.
  - If you get `Missing required standard ... keys`, use generic commands instead:
    - `uv run ableton-cli --output json effect parameters list --track-index <track> --device-index <device>`
    - `uv run ableton-cli --output json effect parameter set <value> --track-index <track> --device-index <device> --parameter-index <parameter>`
  - Use this path for locale/device-variant differences to avoid workflow stalls.

## Computer Use fallback

Some results cannot be produced through the CLI because Live does not expose them to scripts:

- plug-in presets and sound design (Serum and other VST/AU plug-ins list only `Device On` until configured)
- Configure (exposing plug-in parameters to Live)
- modulator mapping (`Map` on LFO / Shaper)
- arrangement automation in the open set
- saving the set

For these steps, use Computer Use following `docs/computer-use/README.md` in the ableton-cli
repository, then return to the CLI. After a plug-in parameter has been exposed with Configure,
it appears in `device parameters list` and accepts `device parameter set`. Use the CLI first, fall
back only for documented gaps, and report each step that ran through the GUI.

## Global options

- `--host`
- `--port`
- `--timeout-ms`
- `--protocol-version`
- `--output [human|json]`
- `--verbose`
- `--log-file`
- `--config <path>`
- `--no-color`
- `--quiet`
- `--version`

Global options must appear before subcommands, e.g. `uv run ableton-cli --output json doctor`.

## JSON output envelope

Use `--output json` for machine-readable responses.

```bash
uv run ableton-cli --output json ping
```

```json
{
  "ok": true,
  "command": "ping",
  "args": {},
    "result": {
      "host": "127.0.0.1",
      "port": 8765,
      "protocol_version": 3,
      "remote_script_version": "0.6.4",
      "rtt_ms": 2.31
    },
  "error": null
}
```

## Exit codes

- `0` success
- `2` invalid arguments
- `3` invalid configuration
- `10` Ableton not connected
- `11` Remote Script not installed or not detected
- `12` timeout
- `13` protocol mismatch
- `20` execution failure
- `99` internal error

## Stable action names and mappings

- `ping` -> `uv run ableton-cli --output json ping`
- `wait_ready` -> `uv run ableton-cli --output json wait-ready`
- `get_song_info` -> `uv run ableton-cli --output json song info`
- `song_new` -> `uv run ableton-cli --output json song new`
- `song_undo` -> `uv run ableton-cli --output json song undo`
- `song_redo` -> `uv run ableton-cli --output json song redo`
- `song_save` -> `uv run ableton-cli --output json song save --path <als>`
- `song_export_audio` -> `uv run ableton-cli --output json song export audio --path <wav>`
- `get_session_info` -> `uv run ableton-cli --output json session info`
- `get_track_info` -> `uv run ableton-cli --output json track info --track-index <track>`
- `play` -> `uv run ableton-cli --output json transport play`
- `stop` -> `uv run ableton-cli --output json transport stop`
- `set_tempo` -> `uv run ableton-cli --output json transport tempo set <bpm>`
- `transport_position_get` -> `uv run ableton-cli --output json transport position get`
- `transport_position_set` -> `uv run ableton-cli --output json transport position set <beats>`
- `transport_rewind` -> `uv run ableton-cli --output json transport rewind`
- `transport_loop_get` -> `uv run ableton-cli --output json transport loop get`
- `transport_loop_set` -> `uv run ableton-cli --output json transport loop set --start <beats> --end <beats> --enabled true`
- `transport_punch_get` -> `uv run ableton-cli --output json transport punch get`
- `transport_punch_set` -> `uv run ableton-cli --output json transport punch set --in true --out true`
- `transport_metronome_get` -> `uv run ableton-cli --output json transport metronome get`
- `transport_metronome_set` -> `uv run ableton-cli --output json transport metronome set <true-or-false>`
- `transport_signature_get` -> `uv run ableton-cli --output json transport signature get`
- `transport_signature_set` -> `uv run ableton-cli --output json transport signature set <numerator/denominator>`
- `transport_launch_quantization_get` -> `uv run ableton-cli --output json transport launch-quantization get`
- `transport_launch_quantization_set` -> `uv run ableton-cli --output json transport launch-quantization set <value>`
- `transport_capture_midi` -> `uv run ableton-cli --output json transport capture-midi`
- `arrangement_record_start` -> `uv run ableton-cli --output json arrangement record start`
- `arrangement_record_stop` -> `uv run ableton-cli --output json arrangement record stop`
- `locators_list` -> `uv run ableton-cli --output json arrangement locator list`
- `locator_add` -> `uv run ableton-cli --output json arrangement locator add <beats> --name <name>`
- `locator_rename` -> `uv run ableton-cli --output json arrangement locator rename <new-name> --index <locator>`
- `locator_delete` -> `uv run ableton-cli --output json arrangement locator delete --index <locator>`
- `locator_jump` -> `uv run ableton-cli --output json arrangement locator jump --index <locator>`
- `list_tracks` -> `uv run ableton-cli --output json tracks list`
- `create_midi_track` -> `uv run ableton-cli --output json tracks create midi [--index <index>]`
- `create_audio_track` -> `uv run ableton-cli --output json tracks create audio [--index <index>]`
- `tracks_delete` -> `uv run ableton-cli --output json tracks delete <track>`
- `set_track_name` -> `uv run ableton-cli --output json track name set <name> --track-index <track>`
- `set_track_volume` -> `uv run ableton-cli --output json track volume set <value> --track-index <track>`
- `get_track_mute` -> `uv run ableton-cli --output json track mute get --track-index <track>`
- `set_track_mute` -> `uv run ableton-cli --output json track mute set <value> --track-index <track>`
- `get_track_solo` -> `uv run ableton-cli --output json track solo get --track-index <track>`
- `set_track_solo` -> `uv run ableton-cli --output json track solo set <value> --track-index <track>`
- `get_track_arm` -> `uv run ableton-cli --output json track arm get --track-index <track>`
- `set_track_arm` -> `uv run ableton-cli --output json track arm set <value> --track-index <track>`
- `get_track_panning` -> `uv run ableton-cli --output json track panning get --track-index <track>`
- `set_track_panning` -> `uv run ableton-cli --output json track panning set <value> --track-index <track>`
- `get_track_meter` -> `uv run ableton-cli --output json track meter get --track-index <track> --samples <n> --interval-ms <ms>`
- `get_track_send` -> `uv run ableton-cli --output json track send get <send> --track-index <track>`
- `set_track_send` -> `uv run ableton-cli --output json track send set <send> <value> --track-index <track>`
- `list_return_tracks` -> `uv run ableton-cli --output json return-tracks list`
- `set_return_track_volume` -> `uv run ableton-cli --output json return-track volume set <return-track> <value>`
- `get_master_info` -> `uv run ableton-cli --output json master info`
- `get_master_meter` -> `uv run ableton-cli --output json master meter get --samples <n> --interval-ms <ms>`
- `list_master_devices` -> `uv run ableton-cli --output json master devices list`
- `set_mixer_crossfader` -> `uv run ableton-cli --output json mixer crossfader set <value>`
- `set_mixer_cue_routing` -> `uv run ableton-cli --output json mixer cue-routing set <routing>`
- `get_track_routing_input` -> `uv run ableton-cli --output json track routing input get --track-index <track>`
- `set_track_routing_output` -> `uv run ableton-cli --output json track routing output set --track-index <track> --type <routing-type> [--channel <routing-channel>]`
- `create_clip` -> `uv run ableton-cli --output json clip create <track> <clip> --length <beats>`
- `add_notes_to_clip` -> `uv run ableton-cli --output json clip notes add <track> <clip> (--notes-json '<json-array>' | --notes-file <path>)`
- `get_clip_notes` -> `uv run ableton-cli --output json clip notes get <track> <clip> [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `clear_clip_notes` -> `uv run ableton-cli --output json clip notes clear <track> <clip> [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `replace_clip_notes` -> `uv run ableton-cli --output json clip notes replace <track> <clip> (--notes-json '<json-array>' | --notes-file <path>) [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `update_clip_notes` -> `uv run ableton-cli --output json clip notes update <track> <clip> (--notes-json '<json-array>' | --notes-file <path>)`
- `arrangement_clip_notes_add` -> `uv run ableton-cli --output json arrangement clip notes add <track> <index> (--notes-json '<json-array>' | --notes-file <path>)`
- `arrangement_clip_notes_get` -> `uv run ableton-cli --output json arrangement clip notes get <track> <index> [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `arrangement_clip_notes_clear` -> `uv run ableton-cli --output json arrangement clip notes clear <track> <index> [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `arrangement_clip_notes_replace` -> `uv run ableton-cli --output json arrangement clip notes replace <track> <index> (--notes-json '<json-array>' | --notes-file <path>) [--start-time <beats>] [--end-time <beats>] [--pitch <midi>]`
- `arrangement_clip_notes_import_browser` -> `uv run ableton-cli --output json arrangement clip notes import-browser <track> <index> <target> [--mode <replace|append>] [--import-length] [--import-groove]`
- `arrangement_clip_delete` -> `uv run ableton-cli --output json arrangement clip delete <track> [index] [--start <beat> --end <beat>] [--all]`
- `arrangement_from_session` -> `uv run ableton-cli --output json arrangement from-session --scenes "0:24,1:48"`
- `clip_duplicate` -> `uv run ableton-cli --output json clip duplicate <track> <src_clip> <dst_clip>`
- `set_clip_name` -> `uv run ableton-cli --output json clip name set <track> <clip> <name>`
- `fire_clip` -> `uv run ableton-cli --output json clip fire <track> <clip>`
- `stop_clip` -> `uv run ableton-cli --output json clip stop <track> <clip>`
- `list_scenes` -> `uv run ableton-cli --output json scenes list`
- `create_scene` -> `uv run ableton-cli --output json scenes create [--index <index>]`
- `set_scene_name` -> `uv run ableton-cli --output json scenes name set <scene> <name>`
- `fire_scene` -> `uv run ableton-cli --output json scenes fire <scene>`
- `scenes_delete` -> `uv run ableton-cli --output json scenes delete <scene>`
- `scenes_move` -> `uv run ableton-cli --output json scenes move <from> <to>`
- `stop_all_clips` -> `uv run ableton-cli --output json session stop-all-clips`
- `get_browser_tree` -> `uv run ableton-cli --output json browser tree [category_type]`
- `get_browser_items_at_path` -> `uv run ableton-cli --output json browser items-at-path <path>`
- `get_browser_item` -> `uv run ableton-cli --output json browser item <target>`
- `get_browser_categories` -> `uv run ableton-cli --output json browser categories [category_type]`
- `get_browser_items` -> `uv run ableton-cli --output json browser items <path> [--item-type <all,folder,device,loadable>] [--limit <n>] [--offset <n>]`
- `search_browser_items` -> `uv run ableton-cli --output json browser search <query> [--path <path>] [--item-type <all,folder,device,loadable>] [--limit <n>] [--offset <n>] [--exact] [--case-sensitive]`
- `load_instrument_or_effect` -> `uv run ableton-cli --output json browser load <track> <target>`
- `load_drum_kit` -> `uv run ableton-cli --output json browser load-drum-kit <track> <rack_uri> (--kit-uri <uri> | --kit-path <path>)`
- `set_device_parameter` -> `uv run ableton-cli --output json device parameter set <value> --track-index <track> --device-index <device> --parameter-index <parameter>`
- `find_synth_devices` -> `uv run ableton-cli --output json synth find [--track <track>] [--type <wavetable|drift|meld>]`
- `list_synth_parameters` -> `uv run ableton-cli --output json synth parameters list --track-index <track> --device-index <device>`
- `set_synth_parameter_safe` -> `uv run ableton-cli --output json synth parameter set <value> --track-index <track> --device-index <device> --parameter-index <parameter>`
- `observe_synth_parameters` -> `uv run ableton-cli --output json synth observe --track-index <track> --device-index <device>`
- `list_standard_synth_keys` -> `uv run ableton-cli --output json synth <wavetable|drift|meld> keys`
- `set_standard_synth_parameter_safe` -> `uv run ableton-cli --output json synth <wavetable|drift|meld> set <value> --track-index <track> --device-index <device> --parameter-key <key>`
- `observe_standard_synth_state` -> `uv run ableton-cli --output json synth <wavetable|drift|meld> observe --track-index <track> --device-index <device>`
- `find_effect_devices` -> `uv run ableton-cli --output json effect find [--track <track>] [--type <eq8|limiter|compressor|auto-filter|reverb|utility>]`
- `list_effect_parameters` -> `uv run ableton-cli --output json effect parameters list --track-index <track> --device-index <device>`
- `set_effect_parameter_safe` -> `uv run ableton-cli --output json effect parameter set <value> --track-index <track> --device-index <device> --parameter-index <parameter>`
- `observe_effect_parameters` -> `uv run ableton-cli --output json effect observe --track-index <track> --device-index <device>`
- `list_standard_effect_keys` -> `uv run ableton-cli --output json effect <eq8|limiter|compressor|auto-filter|reverb|utility> keys`
- `set_standard_effect_parameter_safe` -> `uv run ableton-cli --output json effect <eq8|limiter|compressor|auto-filter|reverb|utility> set <value> --track-index <track> --device-index <device> --parameter-key <key>`
- `observe_standard_effect_state` -> `uv run ableton-cli --output json effect <eq8|limiter|compressor|auto-filter|reverb|utility> observe --track-index <track> --device-index <device>`
- `remix_mastering_plan` -> `uv run ableton-cli --output json remix mastering plan --project <remix_project.json>`
- `remix_mastering_qa` -> `uv run ableton-cli --output json remix mastering qa --project <remix_project.json> --render <wav>`
- `inspect_live_set` -> `uv run ableton-cli --output json set inspect --path <set.als>`
- `lint_live_set` -> `uv run ableton-cli --output json set lint --path <set.als>`
- `diff_live_set` -> `uv run ableton-cli --output json set diff --from <a.als> --to <b.als>`
- `write_live_set_automation` -> `uv run ableton-cli --output json set automation write --path <set.als> --out <new.als> --track-index <track> --target <target> --points-json '<json>'`
- `lom_describe` -> `uv run ableton-cli --output json lom describe <path>`
- `lom_get` -> `uv run ableton-cli --output json lom get <path>`
- `lom_set` -> `uv run ableton-cli --output json lom set <path> '<json>'`
- `lom_call` -> `uv run ableton-cli --output json lom call <path> --args-json '<json-array>'`
- `execute_batch` -> `uv run ableton-cli --output json batch run (--steps-file <path> | --steps-json '<json>' | --steps-stdin) [--continue-on-error]`

## Examples

- `ping`: `docs/skills/examples/ping.json`
- `song info`: `docs/skills/examples/song-info.json`
- `tempo set`: `docs/skills/examples/set-tempo.json`
- `tracks list`: `docs/skills/examples/list-tracks.json`
- `track volume set`: `docs/skills/examples/set-track-volume.json`
- `browser search`: `docs/skills/examples/browser-search.json`
- `remix mastering plan`: `docs/skills/examples/remix-mastering-plan.json`
- `remix mastering qa`: `docs/skills/examples/remix-mastering-qa.json`

## Not implemented

These commands exist in the surface but always fail with `error.code=NOT_IMPLEMENTED`
(exit code `20`). Do not call them expecting a mix to be set up; the error hint names the
commands that actually do the work.

```bash
uv run ableton-cli remix setup-sound --project ./proj/remix_project.json  # use: browser search + browser load / load-drum-kit
uv run ableton-cli remix mix-macro --project ./proj/remix_project.json  # use: create buses in Live, then track/return volume + send set
uv run ableton-cli remix setup-mix --project ./proj/remix_project.json  # same as mix-macro
uv run ableton-cli remix setup-returns --project ./proj/remix_project.json  # use: return-tracks create, then add effects in Live
uv run ableton-cli remix setup-sidechain --project ./proj/remix_project.json  # use: device sidechain set on a Compressor
uv run ableton-cli remix device-chain apply --project ./proj/remix_project.json --chain bass  # use: browser search + browser load + device parameter set
uv run ableton-cli audio stems split --project ./proj/remix_project.json  # use: an external separator, then audio asset add
```
