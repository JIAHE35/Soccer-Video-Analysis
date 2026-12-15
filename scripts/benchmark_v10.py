"""Re-run the V1.0 web pipeline and compare with pinned V0.9 controls, locally."""

import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from math import dist
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from compare_inputs import check_video, read
from replay_versions import ROOT

sys.path.insert(0, str(ROOT))
from src import auto_pitch, web_analysis  # noqa: E402
from src.homography import LANDMARKS, PitchCalibration, transform_points  # noqa: E402
from src.map_pitch import file_hash  # noqa: E402

CLIPS = {
    "original": ("v06_homography_clip", "v06_pitch_calibration", web_analysis.CLIP_HASH),
    "replacement": ("bundesliga_penalty", "bundesliga_penalty", web_analysis.NEW_CLIP_HASH),
}
ARTIFACTS = ("video.mp4", "positions.csv", "poster.jpg", "calibration.json", "detections.csv")


def spot_check(balls, labels, tolerance):
    counts = dict(checked=0, detected_hits=0, predicted_hits=0, off_target=0, missing=0)
    for index, point in labels.items():
        if point is None:
            continue
        counts["checked"] += 1
        if index not in balls:
            counts["missing"] += 1
            continue
        row = balls[index]
        center = [float(row[k]) for k in ("anchor_x", "anchor_y")]
        counts[row["ball_state"] + "_hits" if dist(point, center) <= tolerance else "off_target"] += 1
    return counts


def measure(folder, checks, key, calibration):
    report = read(folder / "report.json")
    hashes = read(folder / "v07_summary.json")["sha256"]
    if (
        hashes["clip"] != CLIPS[key][2]
        or hashes["calibration"] != file_hash(calibration)
        or hashes["mapping_csv"] != file_hash(folder / "positions.csv")
    ):
        raise ValueError("Mismatch between the video, calibration and positions")
    with (folder / "positions.csv").open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["role"] == "ball"]
    balls = {int(r["frame"]): r for r in rows}
    values = dict(report["ball"])
    if (
        report["space"] != "pitch"
        or report["frames"] != 357
        or report["fps"] != 30
        or any(not 0 <= index < 357 for index in balls)
        or len(rows) != len(balls)
        or len(rows) + values["missing"] != 357
    ):
        raise ValueError("Expected matching clips with at most one ball per frame")
    for state in ("detected", "predicted"):
        subset = [r for r in rows if r["ball_state"] == state]
        if len(subset) != values[state]:
            raise ValueError("CSV and web report differ")
        values["mapped_" + state] = sum(r["homography_valid"] == "true" for r in subset)
    values["grid"] = spot_check(
        balls, {i * checks["stride"]: p for i, p in enumerate(checks[key])}, checks["tolerance_px"]
    )
    if key == "replacement":
        values["shot"] = spot_check(
            balls, dict(enumerate(checks["shot"], checks["shot_start"])), checks["tolerance_px"]
        )
    return values


def alignment(source, reference, generated):
    """Compare on frame indices 2,7,12,... between automatic keyframes."""
    old = PitchCalibration.load(reference)
    new = PitchCalibration.load(generated)
    if new.config.get("method") != "automatic" or new.config["clip_sha256"] != file_hash(source):
        raise ValueError("Reference fallback cannot be counted as automatic calibration")
    errors = []
    for key in old.keyframes:
        points = key["points"]
        actual = transform_points(
            np.linalg.inv(new.matrix_at(key["frame"])), [LANDMARKS[name] for name in points]
        )
        errors.extend(np.linalg.norm(actual - np.array(list(points.values())), axis=1))
    cap = cv2.VideoCapture(str(source))
    total = n = 0
    hits = np.zeros(2, int)
    try:
        for i in range(new.frame_count):
            if not cap.grab():
                raise ValueError("Incomplete evaluation clip")
            if i % 5 != 2:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                raise ValueError("Missing evaluation frame")
            n += 1
            distances = cv2.distanceTransform(255 - auto_pitch.paint(frame), cv2.DIST_L2, 3)
            h, w = distances.shape
            projected = np.array(
                [transform_points(np.linalg.inv(c.matrix_at(i)), auto_pitch.SAMPLES) for c in (old, new)]
            )
            x, y = np.rint(projected).astype(int).transpose(2, 0, 1)
            use = ((x >= 0) & (x < w) & (y >= 0) & (y < h)).all(axis=0)
            total += int(use.sum())
            hits += (distances[y[:, use], x[:, use]] <= 4).sum(axis=1)
    finally:
        cap.release()
    if not total:
        raise ValueError("No common visible geometry")
    return dict(
        reference_keyframes=len(old.frames),
        automatic_keyframes=len(new.frames),
        reference_points=len(errors),
        median_px=round(float(np.median(errors)), 2),
        p90_px=round(float(np.percentile(errors, 90)), 2),
        evaluated_frames=n,
        common_samples=total,
        line_support_v09=round(float(hits[0] / total), 4),
        line_support_v10=round(float(hits[1] / total), 4),
    )


def render_pair(before, after, target):
    for path in (before, after):
        check_video(path, 357, 30)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-n",
            "-i",
            str(before),
            "-i",
            str(after),
            "-filter_complex",
            "[0:v]crop=1280:588:0:0,scale=960:442,setsar=1[a];[1:v]crop=1280:588:0:0,scale=960:442,setsar=1[b];[a][b]hstack=inputs=2",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
    )
    check_video(target, 357, 30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "outputs/v10")
    parser.add_argument("--summarize", action="store_true", help="Reuse completed local runs")
    args = parser.parse_args()
    base = args.root.resolve()
    if not args.summarize and any((base / n).exists() for n in ("control", *CLIPS)):
        parser.error("Choose a fresh --root or use --summarize with completed runs")
    checks = read(ROOT / "config/v10_spot_checks.json")
    report = dict(
        weights_sha256=file_hash(ROOT / "yolo11n.pt"),
        frames=357,
        fps=30,
        tolerance_px=checks["tolerance_px"],
    )
    for key, (name, ref, sha) in CLIPS.items():
        source = ROOT / f"data/{name}.mp4"
        reference = ROOT / f"config/{ref}.json"
        before = base / "control" / key / "v09"
        after = base / key
        if file_hash(source) != sha:
            parser.error("Wrong clip for the published benchmark")
        if not args.summarize:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/replay_versions.py"),
                    str(source),
                    str(before.parent),
                    "--calibration",
                    str(reference),
                    "--versions",
                    "9",
                ],
                check=True,
            )
            after.mkdir(parents=True)
            shutil.copyfile(source, after / "source")
            web_analysis.run(after, "red", "white", lambda *_: None)
        manifest = read(before.parent / "input.json")
        if manifest["clip_sha256"] != sha or manifest["weights_sha256"] != report["weights_sha256"]:
            parser.error("Mismatched V0.9 control")
        a, b = read(before / "report.json"), read(after / "report.json")
        if a["kits"] != b["kits"] or a["goalkeeper_b"] != b["goalkeeper_b"] or b["version"] != "1.0":
            parser.error("Mismatched runs")
        result = dict(
            v09=measure(before, checks, key, reference),
            v10=measure(after, checks, key, after / "calibration.json"),
            alignment=alignment(source, reference, after / "calibration.json"),
        )
        target = base / (key + ".mp4")
        with TemporaryDirectory(dir=base) as scratch:
            pair = Path(scratch) / target.name
            render_pair(before / "video.mp4", after / "video.mp4", pair)
            if not target.exists():
                pair.rename(target)
            elif file_hash(pair) != file_hash(target):
                parser.error(f"Different replay already present at {target}. Use a fresh --root")
        result["pair_sha256"] = file_hash(target)
        report[key] = result
        b.pop("outside_ball", None)  # Keep frame-level state in the local workspace.
        b["sha256"] = {file: file_hash(after / file) for file in ARTIFACTS}
        (base / f"v10_{key}.json").write_text(json.dumps(b, separators=(",", ":")) + "\n")
        print(key, result, flush=True)
    (base / "v10_comparison.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
