# How framing affected tracking from V0.1 to V0.9

[Local comparison](http://127.0.0.1:8000/#comparison) · [V0.7 archive](http://127.0.0.1:8000/#archive) · [Benchmark data](../config/input_comparison.json) · [V1.0 follow-up](versions/v1.0.md)

**The cutback revealed a failure that the original free kick made harder to see.** The new clip shows a right-wing pass, a shot near the penalty arc and the goalkeeper gathering the ball in one uninterrupted sequence. V0.5 detected the ball directly in 44 frames of this play and 140 frames of the original. It lost the ball during the shot.

## Review the play locally

[Start PitchInsight](../README.md#run-v10-locally), open the [historical comparison](http://127.0.0.1:8000/#comparison) and select V0.9. These are the original review cues. The [current sample](http://127.0.0.1:8000/#sample) uses V1.0 and moves the second shortcut to 6.0 seconds.

| Time | What the V0.9 replay shows | Coaching question |
| --- | --- | --- |
| 3.7 s | The right-wing pass travels outside the box. The tracker detects the ball outside the calibrated area. | Who should step out to cover? |
| 5.6 s | A defender closes down the shooter. The tracker has already lost the ball. | Could the defender have closed the shooting angle earlier? |
| 6.7 s | The goalkeeper bends to collect the ball. | Who is ready for a rebound? |

In the historical comparison the free kick appears on the left and the cutback on the right. Switching versions preserves playback time. The two plays share a start time and have different event timing. V0.7 through V0.9 show exported trajectories. Open Coach review to add notes and drawings.

## Measured results

Both clips contain 357 frames at 30 fps, or 11.9 seconds, at 1280 × 588. Each run starts with empty tracking state and uses the same YOLO11n weights. Each version retains its own thresholds and rules. Direct detections count frames with at least one accepted ball box. Starting with V0.5, the tracker selects at most one ball and reports estimates separately.

| Version | Revision | Free kick detections | Cutback detections | Other results, free kick → cutback |
| --- | --- | ---: | ---: | --- |
| V0.1 Detection | `3b6567b` | 174 | 60 | Person boxes 5,068 → 5,605 |
| V0.2 Grass filter | `009ac8a` | 153 | 55 | Person boxes 4,018 → 4,106 |
| V0.3 Player tracking | `7e6d346` | 201 | 77 | Temporary IDs 61 → 44 |
| V0.4 Team classification | `548e045` | 201 | 77 | Both teams visible in 355 → 355 frames |
| V0.5 Ball tracking | `b545319` | 140 | 44 | Estimated 82 → 25, missing 135 → 288 |
| V0.6 Pitch projection | `1b57822` | 140 | 44 | Valid positions 2,843 → 1,837, including 100 → 0 balls |
| V0.7 Trails and heatmaps | `9badb71` | 140 | 44 | Team A samples 997 → 421, Team B samples 1,655 → 1,136 |
| V0.8 Web analysis | `2d7d91e` | 140 | 44 | Each detection CSV matched its V0.5 counterpart |
| V0.9 Coach review | `df2ed14` | 140 | 44 | Each position CSV matched its V0.6 counterpart |

### Controlling for framing

For the cutback, the same V0.5 tracker also processed the original 16:9 framing at 1280 × 720 for the same interval.

| Input | Detected | Estimated | Missing | Direct coverage |
| --- | ---: | ---: | ---: | ---: |
| Free kick | 140 | 82 | 135 | 39.2% |
| Cutback, wide view | 7 | 23 | 327 | 2.0% |
| Cutback, cropped attack | 44 | 25 | 288 | 12.3% |

The crop made the ball larger and produced 6.3 times as many directly detected frames on this play. It also changed the scaling and removed some players. Differences in motion, occlusion, kits and camera position limit comparisons between the two plays.

### Interpreting the counts

- The V0.7 archive used the full source before extracting 74.7–86.6 seconds. The tracker carried state into the clip and produced 146 detections. Starting at frame zero of the excerpt produced 140. The archive and its annotations remain separate.
- All 44 detections and 25 estimates in the cutback fell outside the calibrated penalty area. The board only displays valid positions in the box. Both detected and estimated balls count toward mapped positions.
- Both runs used red and white kits, a black referee kit and a blue goalkeeper kit. The officials and goalkeeper in the cutback wear yellow. Their roles may be unknown or incorrect. Temporary IDs can change, and the presence of both team labels cannot establish classification accuracy.
- V0.6 and V0.7 read outputs from earlier stages. The V0.8 and V0.9 web workers ran independently with the V0.5 tracker. Repeated detection counts are expected. Both clips lack complete frame-level labels for accuracy, recall and identity validation.

## Reproduce the runs

Use a full Git checkout with the nine revisions above, the [web environment](../README.md#run-v09-locally), FFmpeg and `yolo11n.pt` in the repository root. This run used Python 3.12.0, Ultralytics 8.4.239, PyTorch 2.15.0, OpenCV 5.1.0.95 and FFmpeg 9.0.2. The weights digest is in [input_comparison.json](../config/input_comparison.json).

The replacement source is [dbal0503/Bundesliga, Clips/0bfacc_7.mp4](https://huggingface.co/datasets/dbal0503/Bundesliga/tree/main/Bundesliga/Clips). Place a local copy in `data/Bundesliga-0bfacc_7.mp4`. The original source was 1920 × 1080 at 25 fps. Converting to 30 fps repeats some frames. All counts refer to the converted stream. The full comparison also requires the original local `data/v06_homography_clip.mp4`. Without it, run the replacement command alone. Match videos, model weights, frame logs and notes are excluded from Git.

### Prepare the replacement and its wide control

Run from the repository root with fresh output paths.

```bash
mkdir -p outputs/input_comparison
ffmpeg -n -v error -i data/Bundesliga-0bfacc_7.mp4 -an \
  -vf 'fps=30,crop=960:441:930:224:exact=1,scale=1280:588:flags=lanczos,setsar=1' \
  -frames:v 357 -c:v libx264 -threads 4 -preset medium -crf 16 \
  -pix_fmt yuv420p -movflags +faststart data/bundesliga_penalty.mp4
ffmpeg -n -v error -i data/Bundesliga-0bfacc_7.mp4 -an \
  -vf 'fps=30,scale=1280:720:flags=lanczos,setsar=1' \
  -frames:v 357 -c:v libx264 -threads 4 -preset medium -crf 16 \
  -pix_fmt yuv420p -movflags +faststart outputs/input_comparison/wide.mp4
```

| File | SHA-256 |
| --- | --- |
| Source 0bfacc_7 | `bae1e2e4fd4fd32247562daf8bc3f76f3492841cded880975ec8a7989caae74a` |
| Replacement crop | `95ac4355cc42d699725393fdab813b31736e184251c870d70f8c26ac35d5b982` |
| Full view control | `ddb150d6eccf10da696643bd10290f714b51c9e988b2c70bb8928c66f2ba70fc` |
| Original clip | `81094b249c550c15fdc8e017fab4870cb04932d3706eeddfbf951dff585a6c38` |

Each shot uses a separate calibration. For the [replacement calibration](../config/bundesliga_penalty.json), nine pitch landmarks were labeled on frames 0, 60, 120, 180, 240, 300 and 356. Forward and backward optical flow on static features and a robust affine fit supplied intermediate references every ten frames. The mapper interpolates the resulting 37 keyframes. Fit residuals describe agreement with the chosen landmarks. They do not measure real-world position accuracy.

### Replay the pinned versions

```bash
.venv/bin/python scripts/replay_versions.py data/bundesliga_penalty.mp4 \
  outputs/input_comparison/replacement --calibration config/bundesliga_penalty.json \
  --versions 1 2 3 4 5 6 7 8 9
.venv/bin/python scripts/replay_versions.py data/v06_homography_clip.mp4 \
  outputs/input_comparison/original --calibration config/v06_pitch_calibration.json \
  --versions 1 2 3 4 5 6 7 8 9
.venv/bin/python scripts/replay_versions.py outputs/input_comparison/wide.mp4 \
  outputs/input_comparison/wide --versions 5
.venv/bin/python scripts/compare_inputs.py
```

[replay_versions.py](../scripts/replay_versions.py) loads Python files from fixed commits without modifying the working tree. For V0.1–V0.3 it records each accepted box at the drawing call because those versions produced no CSV. V0.4 and V0.5 write their own logs. V0.6 reads the clip-local V0.5 rows with zero offset. The V0.8 and V0.9 workers receive the matching clip and calibration fingerprints and use the same model directory. No threshold changes were made between inputs.

[compare_inputs.py](../scripts/compare_inputs.py) checks frame counts, frame rates, hashes and web reports. It renders nine H.264 pairs under `outputs/input_comparison/pairs/` and writes `comparison.json` and `sample.json` for inspection. Compare these with the committed [counts](../config/input_comparison.json) and [sample report](../config/bundesliga_sample.json). Restart after generating the files. V1.0 uses [separate outputs](versions/v1.0.md#reproduce) for the interactive samples.

Different encoders or environments can produce different bytes. The V0.9 server uses a camera view for uploads without an exact calibration match. For different footage, run V0.1–V0.5 independently or provide new shot-specific landmarks for later stages. Never reuse coordinates solely because the frame size matches.
