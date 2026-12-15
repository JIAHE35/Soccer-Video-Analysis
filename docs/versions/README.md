# Version History

This directory preserves the development story of Soccer Video Analysis. Each
version document is a snapshot of one milestone rather than a replacement for
the previous README.

See [the two-clip comparison](../input-comparison.md) for a separate rerun of
V0.1–V0.9 with a common duration and fresh tracker state on both inputs. The
records below retain their original measurements and command defaults.

| Version | Status | Main improvement | Git reference |
| --- | --- | --- | --- |
| [V0.1](v0.1.md) | Complete | Baseline YOLO detection | `3b6567b` |
| [V0.2](v0.2.md) | Complete | Grass-field filtering and tuned thresholds | `155f1d3`, `009ac8a` |
| [V0.3](v0.3.md) | Complete | ByteTrack IDs for people | `7e6d346` |
| [V0.4](v0.4.md) | Complete | Team, goalkeeper, and referee classification | V0.4 implementation commit |
| [V0.5](v0.5.md) | Complete | Single-ball association and short-gap prediction | V0.5 implementation commit |
| [V0.6](v0.6.md) | Implemented, local experiment | Manual keyframe homography for a restricted penalty-area clip | V0.6 implementation commit |
| [V0.7](v0.7.md) | Implemented, local experiment | Local track fragments, team position heatmaps, and data-quality statistics | V0.7 implementation commit |
| [V0.8](v0.8.md) | Implemented, local web app | Upload a clip, run YOLO, review results and export data | V0.8 implementation commit |
| [V0.9](v0.9.md) | Implemented, local web app | Synchronized video and board, timeline markers and coach annotations | `codex/v0.9-review` |
| [V1.0](v1.0.md) | Implemented, local web app | Small-ball tracking and automatic right penalty-area calibration on two clips | `codex/v1.0-tracking-calibration` |

## Development path

```text
V0.1  Detect people and sports balls with pretrained YOLO
  |
V0.2  Remove likely off-field detections
  |
V0.3  Assign temporary track IDs to people
  |
V0.4  Classify tracked people by team or referee role
  |
V0.5  Select one ball track and bridge short detection gaps
  |
V0.6  Map a selected continuous shot to a restricted 2D pitch region
  |
V0.7  Visualize local fragments and position distributions; report data quality
  |
V0.8  Review uploads and inspect calibrated or camera-frame heatmaps in a browser
  |
V0.9  Pause at key moments and discuss runs and space with annotated freeze frames
  |
V1.0  Recover small balls in local crops and align visible penalty-area markings
  |
Future  Validate geometry and improve identity continuity before metric analytics
```

Generated videos, input footage, and model weights remain local and are ignored
by Git. The repository records code, configuration, tests, and reproducible
commands.
