# PitchInsight · Soccer Video Analysis

**PitchInsight helps a coach review a play frame by frame.** Upload a short match clip, follow the ball and players on a synchronized tactical board, and pause to mark a defensive gap or draw a recovery run. The web app runs locally.

[Run the app](#run-v10-locally) · [Review a play](docs/versions/v0.9.md) · [V1.0 results](docs/versions/v1.0.md) · [All ten milestones](docs/versions/README.md) · [Engineering report (PDF)](docs/paper/soccer_project_report_en.pdf)

![A cutback at six seconds. The V0.9 tracker missed all 20 shot frames. V1.0 had 12 direct hits, 7 estimated hits and one estimate outside the 15-pixel tolerance.](docs/results/v1.0/shot-review.svg)

## What changed in V1.0

**Could a coach follow the shot after a right-wing cutback?** Cropping the same play increased direct ball detections from 7 to 44 of 357 frames. The tracker still lost the ball for all 20 frames of the shot. That failure led to a second evaluation focused on the play itself.

The new tracker searches enlarged crops around gaps, checks motion and color across frames, and labels estimates separately. The app also finds the right penalty area from field markings. Coaches can turn on **Show pitch lines** to inspect the alignment as the camera moves.

| Test on the same 357 frames per clip | Free kick, V0.9 → V1.0 | Cutback, V0.9 → V1.0 |
| --- | ---: | ---: |
| Direct ball detections | 140 → 261 | 44 → 114 |
| Frames with no ball output | 135 → 69 | 288 → 205 |
| Sampled centers within 15 px, including estimates | 11/21 → 20/21 | 3/12 → 8/12 |
| Visible line samples within 4 px of candidate paint | 55.95% → 76.31% | 98.14% → 98.20% |

Both clips informed development. The tracker still lost the ball near the goalkeeper at 6.27 seconds. The short shot check and the half-second sample above overlap, and neither measures accuracy across matches.

**Inspect the evidence** · [Framing experiment](docs/input-comparison.md) · [20-frame shot check](docs/results/v1.0/shot-check.csv) · [Heatmaps and calibration](docs/versions/v1.0.md#published-results) · [Benchmark JSON](config/v10_comparison.json)

**Implementation** · Python, OpenCV, YOLO11n, ByteTrack, FFmpeg, FastAPI, React and TypeScript.

<a id="run-v08-locally"></a>
<a id="run-v09-locally"></a>

## Run V1.0 locally

Use Python 3.12, Node.js 22.13+ and FFmpeg with ffprobe and libx264 on your PATH.
From the repository root on macOS or Linux, run the following once.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-web.txt
npm ci --prefix web
npm run build --prefix web
```

Start the server with `./Start-PitchInsight.command` or `.venv/bin/python -m src.web`.
Open [PitchInsight](http://127.0.0.1:8000).
Open the [cutback](http://127.0.0.1:8000/#sample) or the
[free kick](http://127.0.0.1:8000/#original). Compare V0.9 with V1.0 on the
[cutback](http://127.0.0.1:8000/#upgrade) or the
[free kick](http://127.0.0.1:8000/#upgrade-original). The cutback has
shortcuts at 3.7, 6.0 and 6.7 seconds. The
[V0.1–V0.9 comparison](http://127.0.0.1:8000/#comparison) and the
[V0.7 archive](http://127.0.0.1:8000/#archive) remain available. The archive
keeps its existing markers.

A fresh clone includes heatmaps and comparison counts. Match footage,
per-frame data and personal notes stay local. Upload a clip to try interactive
review or follow the [replay instructions](docs/versions/v1.0.md#reproduce).

For a new analysis choose a single continuous shot (MP4, MOV or WebM, up to
250 MB and 3 minutes). The first run downloads YOLO11n unless `yolo11n.pt` already
exists in the project root. Longer clips can take several minutes on CPU.
Only run the service locally with trusted clips. Derived replays and reports
remain on this machine until you remove them from the library.

## Review a clip

1. Open **Coach review**. Use the slider, step one frame at a time or slow down to 0.25×.
2. Select **Mark moment** or press **M**. Pick a category, drag on the board to add arrows or circles and enter an optional note. Select **Save marker**.
3. Jump to a colored pin or a list entry. During playback, **Pause at markers** stops at each saved frame and displays its drawings and note.
4. Choose **Export data → Coach's notes & drawings** to download the saved review as JSON. Deleting an analysis also removes its local annotations.

Completed V0.8 uploads with their original CSV files can be reviewed without
running the model again. See the [V0.9 guide](docs/versions/v0.9.md) for
keyboard shortcuts, the file format and sample requirements.

## What the maps mean

On a continuous broadcast shot, V1.0 looks for the **right penalty area**,
the six-yard box and the arc in the opening frame. If the geometry is reliable,
the board shows a ground-plane projection restricted to that penalty area.
Airborne balls can project to the wrong place. When calibration fails, the app
uses camera coordinates or a verified reference for either exact benchmark clip.
An out-of-area ball can be detected on video and still have no dot
on the board. Heatmaps count observed person-seconds. Camera motion, lost
detections and changes of tracking ID limit interpretation.

[Free kick heatmaps](docs/results/v1.0/free-kick-heatmaps.png) · [Cutback heatmaps](docs/results/v1.0/cutback-heatmaps.png)

See [V0.8 documentation](docs/versions/v0.8.md) for export formats, model
limitations, privacy, local sample playback and tests.

## Version history

Each milestone has its own permanent README so that later improvements do not
erase the reasoning, parameters, results, and limitations of earlier versions.

| Version | Status | Milestone | Documentation |
| --- | --- | --- | --- |
| V0.1 | Complete | Pretrained YOLO player and ball detection | [V0.1 README](docs/versions/v0.1.md) |
| V0.2 | Complete | Field filtering and separate confidence thresholds | [V0.2 README](docs/versions/v0.2.md) |
| V0.3 | Complete | ByteTrack IDs for people and independent ball detection | [V0.3 README](docs/versions/v0.3.md) |
| V0.4 | Complete | Team, goalkeeper, and referee classification | [V0.4 README](docs/versions/v0.4.md) |
| V0.5 | Complete | Ball association and short-gap prediction | [V0.5 README](docs/versions/v0.5.md) |
| V0.6 | Implemented, local experiment | Keyframe homography and restricted 2D pitch mapping | [V0.6 README](docs/versions/v0.6.md) |
| V0.7 | Implemented, local experiment | Local track fragments, observed-position heatmaps, and quality summary | [V0.7 README](docs/versions/v0.7.md) |
| V0.8 | Implemented, local web app | Video upload, tracking, replay, heatmaps and exports | [V0.8 README](docs/versions/v0.8.md) |
| V0.9 | Implemented, local web app | Synchronized board, key moments, coaching notes and drawings | [V0.9 README](docs/versions/v0.9.md) |
| V1.0 | Implemented, local web app | Small-ball tracking, automatic right penalty-area calibration and synchronized comparisons | [V1.0 results](docs/versions/v1.0.md) |

[All version records](docs/versions/README.md) are preserved. The commands below document the optional V0.5–V0.7 research pipeline.

## Project reports

The [15-page engineering report](docs/paper/soccer_project_report_en.pdf) and its
[LaTeX source](docs/paper/soccer_project_report_en.tex) document the V0.1–V0.7
experiments from October 2026. The [input study](docs/input-comparison.md)
and [V1.0 evaluation](docs/versions/v1.0.md) document the later web app experiments.

## Optional CLI setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the new example through V0.5–V0.7

Prepare [the 357-frame Bundesliga crop](docs/input-comparison.md) first.
The commands below use `data/bundesliga_penalty.mp4` and
`config/bundesliga_penalty.json`. Run them in order from the project root.

```bash
python src/detect.py
python src/map_pitch.py
python src/analytics.py
python src/calibrate.py --review
```

The default output directory is `outputs/bundesliga/`. This keeps the original
experiment in `outputs/` intact. V0.5 downloads `yolo11n.pt` on first use.
The mapping and analytics stages protect existing results. Use separate
paths when trying other clips or settings.

| Stage | Files under `outputs/bundesliga/` | What to check |
| --- | --- | --- |
| V0.5 | `v05_ball_tracking.mp4`, `v05_detections.csv` | Person boxes, temporary IDs and detected or predicted ball positions |
| V0.6 | `v06_pitch_mapping.mp4`, `.csv`, `.json` | Projected points, validity, exclusions, source hashes and fit residuals |
| V0.7 | `v07_local_trajectories.mp4`, `v07_team_heatmaps.png`, `v07_summary.json` | Local trajectories, position counts and coverage |
| Calibration review | `v06_calibration_review.jpg` | Projected lines at keyframes and intermediate frames |

### Reading projections and heatmaps

The new calibration has 37 keyframes. The mapper interpolates image landmarks
between them and projects the bottom center of each person box and the center
of each ball box. Points outside the penalty area retain their original image
coordinates in the CSV. The nominal pitch measures 105 × 68 m. Airborne balls
are projected onto the ground plane.

V0.7 verifies the clip and calibration against the mapping report. Missing
frames, invalid mappings, repeated IDs in one frame, role changes and large
position jumps break trajectories. Heatmaps include assigned goalkeepers and
exclude balls, referees, unknown roles, invalid positions and duplicate IDs.
Heatmap units are **person-seconds per nominal 1 m cell**. Totals may exceed
the clip duration because multiple players can occupy a cell at once.

Optional settings for the two-second trails and per-frame jump limits follow.
These thresholds guard the visualization and have no validated speed interpretation.

```bash
python src/analytics.py --trail-seconds 2 \
  --max-person-step-m 1.5 --max-ball-step-m 5 \
  --output-dir outputs/bundesliga_alternative
```

See the original [V0.6](docs/versions/v0.6.md) and [V0.7](docs/versions/v0.7.md)
records for the earlier 74.7–86.6 s experiment. Historical defaults apply to
their respective Git revisions.

### Detection settings

The pipeline uses separate confidence thresholds for players and balls. People
are sent to ByteTrack while balls use an independent detection pass, so balls
never receive a track ID. After grass filtering, the central upper-body region
of each person box is classified using match-specific HSV kit colors. A rolling
vote by track ID prevents one noisy frame from immediately changing an
established role. Two inference passes are run per frame. The player display
threshold stays at 0.5, while ByteTrack sees weaker person detections to help
associate people across frames. Ball candidates are passed to a separate
single-ball tracker. It requires two nearby detections to confirm a track,
associates later candidates with a predicted image-space position, and fills up
to eight missing frames with a constant-velocity estimate.

Optional tuning flags:

```bash
python src/detect.py \
  --player-conf 0.5 \
  --ball-conf 0.18 \
  --ball-confirm-hits 2 \
  --ball-max-missing 8 \
  --ball-max-distance 120 \
  --ball-max-box-side 48 \
  --ball-max-aspect-ratio 1.8 \
  --ball-min-texture-std 25 \
  --ball-min-saturation 180 \
  --min-field-green-ratio 0.25 \
  --team-a-color red \
  --team-b-color white \
  --referee-color black \
  --team-a-goalkeeper-color none \
  --team-b-goalkeeper-color blue
```

The comparison preserves the original kit settings. The new goalkeeper and
officials wear yellow, so their roles may be unknown or incorrect.

- Red kits are shown as red `Team A #ID` boxes.
- White kits are shown as cyan `Team B #ID` boxes.
- Blue kits are shown as magenta `Team B GK #ID` boxes under the original settings.
- `Team A GK` is supported but remains disabled until its kit color is
  confirmed in the source video.
- Black referee kits are shown as yellow `Referee #ID` boxes.
- Ambiguous or unconfigured kits use gray `Unknown #ID` boxes.
- A detected sports ball uses a solid blue `ball` box.
- A short-gap estimate uses a dashed blue `ball predicted` box.

The CSV contains zero-based frame numbers, timestamps, track IDs, roles,
bounding boxes, YOLO detection confidence, and `ball_state`. Predicted ball rows
leave confidence empty because no YOLO detection exists on that frame. Role
classification is based on kit color and is not a custom-trained referee
detector.

## Historical V0.2 and V0.3 comparison

The original local comparison uses the same input, frame numbers, and 30 FPS timeline:

| File | Version | Player confidence | Ball confidence |
| --- | --- | --- | --- |
| `outputs/v02_player_detection.mp4` | V0.2 baseline, no IDs | 0.5 | 0.3 |
| `outputs/v03_player_tracking.mp4` | V0.3, people with IDs | 0.5 | 0.18 |
| `outputs/comparison_v02_v03.mp4` | V0.2 left, V0.3 right | | |

The existing V0.2 video is preserved. If it needs to be regenerated, its code
is available at commit `009ac8a`:

```bash
git show 009ac8a:src/detect.py > /tmp/soccer_detect_v02.py
python /tmp/soccer_detect_v02.py \
  --source data/soccervideo_cfr.mp4 \
  --output outputs/v02_player_detection.mp4 \
  --player-conf 0.5 --ball-conf 0.3
```

To rebuild the side-by-side video without the caption band, run after both
versions finish:

```bash
ffmpeg -n \
  -i outputs/v02_player_detection.mp4 -i outputs/v03_player_tracking.mp4 \
  -filter_complex "[0:v]setpts=PTS-STARTPTS[left];[1:v]setpts=PTS-STARTPTS[right];[left][right]hstack=inputs=2[v]" \
  -map "[v]" -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart \
  outputs/comparison_v02_v03.mp4
```

`-n` protects any existing comparison; choose another output filename to keep
both. The comparison changes both people tracking and the ball threshold, so it
is a version comparison rather than a controlled tracking accuracy benchmark.

## Limitations and tests

Track IDs are temporary associations, not jersey numbers or player identities.
They are intended for continuous shots; occlusions, fast camera movement, cuts,
and replays can cause switches or reuse. Cross-shot identity recovery and shot
boundary resets are not implemented. People without an ID use the current
frame's kit classification without an `#ID` suffix. The grass filter is a
heuristic and can still accept some sideline people or reject valid detections.

Lowering ball confidence to 0.18 retains more candidates, including potential
false positives such as pitch markings. V0.5 combines box shape, local texture,
color saturation, player proximity, and temporal association to select at most
one result and bridge short gaps. These are match-specific heuristics, so a
visually similar pitch marking can still establish a false track.
Constant-velocity predictions do not represent new YOLO detections and can
drift during fast kicks or camera movement. Shot-boundary reset is not
implemented yet.

Kit-color classification is match-specific. Distant players, shadows,
occlusion, close-ups, and goalkeeper kits that are not configured can produce
`Unknown` or an incorrect role. Temporal voting reduces frame-to-frame flicker
but cannot fix a ByteTrack ID switch.

Local spot checks on `soccervideo_cfr.mp4`: many visible people keep their IDs
between 20.0 and 20.5 seconds, but some switch. V0.5 suppresses the previously
documented penalty-spot false positive around 46 seconds and bridges a short
ball-detection gap around 80 seconds. These checks are examples, not a
ground-truth accuracy evaluation.

```bash
python -m unittest discover -s tests -v
```

Source footage, rendered videos, full tracking logs, local coaching notes and model weights stay on the host. The repository includes the code, calibration files, heatmaps, benchmark summaries, a 20-frame shot check and reproduction steps.
