"""V1.0 video jobs. Work only in a fresh, server-owned job directory."""

from collections import Counter
import csv
import json
import math
from pathlib import Path
import subprocess
import tempfile
from typing import Callable

import cv2

from . import analytics, auto_pitch, detect, map_pitch, small_ball
from .homography import PitchCalibration

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "config/v06_pitch_calibration.json"
CLIP_HASH = "81094b249c550c15fdc8e017fab4870cb04932d3706eeddfbf951dff585a6c38"
CONFIG_HASH = "995f5fb76dad7436569f5bbed7d9910a71ae3b4d15153e3bee87c249eb80436b"
NEW_CALIBRATION = ROOT / "config/bundesliga_penalty.json"
NEW_CLIP_HASH = "95ac4355cc42d699725393fdab813b31736e184251c870d70f8c26ac35d5b982"
NEW_CONFIG_HASH = "8ef1b4d7c09efcc324ade7ae76a495a593b99cd0e83e00c164487a0fb98d0371"
MAX_SECONDS = 180
FPS = 30
MAX_FRAMES = MAX_SECONDS * FPS
INPUT_OPTIONS = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm"]
Progress = Callable[[str, int], None]


class AnalysisError(Exception):
    """Safe, localizable reason for rejecting a job."""


def probe(path: Path) -> dict:
    command = [
        "ffprobe",
        "-v",
        "error",
        *INPUT_OPTIONS,
        "-select_streams",
        "V:0",
        "-show_entries",
        "stream=width,height,duration:format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        info = json.loads(subprocess.check_output(command, stderr=subprocess.DEVNULL, timeout=20))
        stream = info["streams"][0]
        w, h = stream["width"], stream["height"]
        duration = float(stream.get("duration", info.get("format", {}).get("duration", 0)))
        if not math.isfinite(duration) or min(w, h) < 32 or max(w, h) > 4096 or w * h > 4096 * 2160:
            raise AnalysisError("dimensions")
        if duration > MAX_SECONDS + 0.001:
            raise AnalysisError("duration")
        return stream
    except (subprocess.SubprocessError, KeyError, ValueError, IndexError) as exc:
        raise AnalysisError("invalid") from exc


def transcode(source: Path, output: Path, *, normalize: bool = False) -> None:
    command = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-n",
        "-xerror",
        *INPUT_OPTIONS,
        "-i",
        str(source),
        "-map",
        "0:V:0",
        "-map_metadata",
        "-1",
        "-an",
        "-sn",
        "-dn",
    ]
    if normalize:
        command += [
            "-vf",
            "fps=30,scale='min(1280,iw)':'min(1280,ih)':"
            "force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
            "-frames:v",
            str(MAX_FRAMES + 1),
        ]
    command += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]
    try:
        subprocess.run(command, stderr=subprocess.PIPE, check=True, timeout=240)
    except subprocess.SubprocessError as exc:
        raise AnalysisError("decode" if normalize else "encode") from exc


def video_shape(path: Path) -> tuple[int, int, int]:
    capture = cv2.VideoCapture(str(path))
    try:
        width, height, frames = (
            int(capture.get(prop))
            for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT)
        )
        if frames > MAX_FRAMES:
            raise AnalysisError("duration")
        if min(width, height, frames) <= 0 or not capture.isOpened():
            raise AnalysisError("decode")
        return width, height, frames
    finally:
        capture.release()


def calibration_for(source: Path) -> Path | None:
    digest = map_pitch.file_hash(source)
    for clip, config, expected in (
        (NEW_CLIP_HASH, NEW_CALIBRATION, NEW_CONFIG_HASH),
        (CLIP_HASH, CALIBRATION, CONFIG_HASH),
    ):
        if digest == clip and config.is_file() and map_pitch.file_hash(config) == expected:
            return config
    return None


def outside_ball(csv_path: Path) -> dict[str, str]:
    """Keep measured and estimated balls distinct even when outside the pitch diagram."""
    with csv_path.open(newline="", encoding="utf-8") as stream:
        return {
            row["frame"]: row["ball_state"]
            for row in csv.DictReader(stream)
            if row["role"] == "ball" and row["mapping_reason"] == "outside_local_region"
        }


def project_heat(csv_path: Path, config: Path) -> list:
    """Re-use V0.7 exclusion, binning and duration rules, including empty frames."""
    calibration = PitchCalibration.load(config)
    groups = analytics.read_mapping(csv_path, calibration)
    local = analytics.LocalAnalytics(calibration.fps, calibration.frame_count, calibration.roi)
    for frame in range(calibration.frame_count):
        local.update(frame, groups.get(frame, []))
    return [
        [[int(x), int(y), round(float(grid[y, x]) * calibration.fps)] for y, x in zip(*grid.nonzero())]
        for grid in local.heatmaps.values()
    ]


def summarize(csv_path: Path, size: tuple[int, int, int]) -> dict:
    """Count detections in image coordinates only. Empty frames remain in the denominator."""
    width, height, frames = size
    roles, states = Counter(), Counter()
    tracks = set()
    cells = {"team_a": Counter(), "team_b": Counter()}
    with csv_path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            role = row["role"]
            if role == "ball":
                states[row["ball_state"]] += 1
                continue
            roles[role] += 1
            if row["track_id"]:
                tracks.add(row["track_id"])
            team = analytics.TEAM_ROLES.get(role)
            if team:
                x = (float(row["x1"]) + float(row["x2"])) / (2 * width)
                y = float(row["y2"]) / height
                cells[team][min(31, max(0, int(x * 32))), min(17, max(0, int(y * 18)))] += 1

    return {
        "version": "1.0",
        "frames": frames,
        "fps": FPS,
        "width": width,
        "height": height,
        "ball": {
            "detected": states["detected"],
            "predicted": states["predicted"],
            "missing": frames - sum(states.values()),
        },
        "roles": dict(roles),
        "temporary_ids": len(tracks),
        "space": "image",
        "heat": [[[x, y, n] for (x, y), n in grid.items()] for grid in cells.values()],
    }


def run(folder: Path, team_a: str, team_b: str, progress: Progress) -> dict:
    source = folder / "source"
    progress("preparing", 2)
    probe(source)
    known = map_pitch.file_hash(source) in (CLIP_HASH, NEW_CLIP_HASH)
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        work = Path(scratch)
        clip = work / "clip.mp4"
        if known:
            source.replace(clip)
        else:
            transcode(source, clip, normalize=True)
        size = video_shape(clip)
        progress("calibrating", 4)
        automatic = auto_pitch.auto_calibrate(
            clip, lambda i: progress("calibrating", 4 + 5 * i // size[2])
        )
        if automatic:
            config = folder / "calibration.json"
            config.write_text(json.dumps(automatic, indent=2))
        else:
            config = calibration_for(clip) if known else None
        calibration = PitchCalibration.load(config) if config else None
        progress("tracking", 10)
        capture = cv2.VideoCapture(str(clip))
        try:
            ok, first = capture.read()
            if not ok or not cv2.imwrite(
                str(folder / "poster.jpg"),
                cv2.resize(first, (384, max(1, round(384 * size[1] / size[0])))),
            ):
                raise AnalysisError("decode")
        finally:
            capture.release()

        raw = work / "marked.mp4"
        detections = folder / "detections.csv"
        keeper = "blue" if known and (team_a, team_b) == ("red", "white") else None
        model_path = str(ROOT / "yolo11n.pt")

        def ball_progress(n):
            if n <= size[2]:
                progress("tracking", 10 + 44 * n // size[2])
            else:
                progress("searching", 54 + 9 * (n - size[2]) // size[2])

        ball_path = small_ball.track_video(clip, model_path, calibration, ball_progress)
        detect.detect_video(
            clip,
            raw,
            detections,
            model_path=model_path,
            ball_path=ball_path,
            team_a_color=team_a,
            team_b_color=team_b,
            team_b_goalkeeper_color=keeper,
            on_frame=lambda n: progress("tracking", min(90, 63 + 27 * n // size[2])),
        )
        if video_shape(raw) != size:
            raise AnalysisError("incomplete")
        result = summarize(detections, size)
        result["kits"] = [team_a, team_b]
        result["goalkeeper_b"] = keeper
        result["calibration"] = {
            "method": "automatic" if automatic else "reference" if config else "camera",
            "keyframes": len(calibration.frames) if calibration else 0,
        }
        if config and (result["roles"] or sum(result["ball"][k] for k in ("detected", "predicted"))):
            progress("mapping", 91)
            map_pitch.run(clip, detections, config, work / "mapping.mp4", offset=0)
            progress("heatmaps", 95)
            local = analytics.run(clip, work / "mapping.csv", config, folder)
            result.update(
                space="pitch",
                heat=project_heat(work / "mapping.csv", config),
                outside_ball=outside_ball(work / "mapping.csv"),
                ball=local["ball_frames"],
                teams=local["teams"],
            )
            (work / "mapping.json").replace(folder / "mapping.json")
            (work / "mapping.csv").replace(folder / "positions.csv")
            (folder / "v07_local_trajectories.mp4").replace(folder / "video.mp4")
        else:
            progress("encoding", 93)
            transcode(raw, folder / "video.mp4")
        if video_shape(folder / "video.mp4")[2] != size[2]:
            raise AnalysisError("incomplete")
        progress("finishing", 99)
        (folder / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
