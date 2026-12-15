"""Verify both historical runs and export paired local replays plus aggregate metrics."""

import argparse
import csv
import json
from pathlib import Path
from hashlib import sha256
from fractions import Fraction
import subprocess

from replay_versions import ROOT, REVISIONS, metrics


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def collect(folder):
    meta = read(folder / "input.json")
    count = meta["frames"]
    rows = []
    for v in range(1, 10):
        base = folder / f"v0{v}"
        detections = folder / f"v0{min(5, v)}.csv" if v < 8 else base / "detections.csv"
        row = metrics(detections, count)
        if v >= 6:
            positions = folder / "v06.csv" if v < 8 else base / "positions.csv"
            mapping = read(folder / "v06.json")
            if mapping["sha256"]["clip"] != meta["clip_sha256"] or mapping["sha256"][
                "detections"
            ] != digest(detections):
                raise ValueError("Clip or detection data changed between runs")
            with positions.open(newline="") as stream:
                points = [r for r in csv.DictReader(stream) if r["homography_valid"] == "true"]
            row["mapped"] = len(points)
            row["mapped_ball"] = sum(p["role"] == "ball" for p in points)
        if v >= 7:
            stats = read((folder if v == 7 else base) / "v07_summary.json")
            if (
                stats["processed_frames"] != count
                or stats["mapping_counts"]["inside_local_region"] != row["mapped"]
                or stats["sha256"]["mapping_csv"] != digest(positions)
                or stats["sha256"]["clip"] != meta["clip_sha256"]
            ):
                raise ValueError("Local analytics came from a different mapping")
            row["team_samples"] = [stats["teams"][k]["accepted_samples"] for k in ("team_a", "team_b")]
        if v >= 8:
            report = read(base / "report.json")
            if report["space"] != "pitch" or report["ball"] != {
                key: row[key] for key in ("detected", "predicted", "missing")
            }:
                raise ValueError("Web report disagrees with its detections")
        rows.append(row)
    return rows


def movie(folder, v):
    if v < 7:
        return folder / f"v0{v}.mp4"
    if v == 7:
        return folder / "v07_local_trajectories.mp4"
    return folder / f"v0{v}" / "video.mp4"


def check_video(path, frames, fps):
    probe = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_frames,avg_frame_rate",
            "-of",
            "json",
            str(path),
        ]
    )
    stream = json.loads(probe)["streams"][0]
    if int(stream["nb_frames"]) != frames or Fraction(stream["avg_frame_rate"]) != fps:
        raise ValueError(f"Unexpected replay length or frame rate: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "outputs/input_comparison")
    args = parser.parse_args()
    base = args.root
    old, new = base / "original", base / "replacement"
    pairs = base / "pairs"
    if any((base / f).exists() for f in ("comparison.json", "sample.json")) or any(
        pairs.glob("v0*.mp4")
    ):
        parser.error("Comparison already exists. Use a fresh output directory.")
    a, b = read(old / "input.json"), read(new / "input.json")
    if a.pop("clip_sha256") == b.pop("clip_sha256") or a != b:
        parser.error(
            "Expected distinct inputs with the same frame count, FPS, weights and kit settings."
        )
    result = dict(
        **a, original=collect(old), replacement=collect(new), revisions=[rev[:7] for rev in REVISIONS]
    )
    wide = read(base / "wide/input.json")
    wide.pop("clip_sha256")
    if wide != a:
        parser.error("Settings for the full-width control differ.")
    result["wide"] = metrics(base / "wide/v05.csv", a["frames"])
    sample = read(new / "v09/report.json")
    sample["sha256"] = {
        name: digest(new / "v09" / name) for name in ("video.mp4", "positions.csv", "poster.jpg")
    }
    pairs.mkdir(exist_ok=True)
    for v in range(1, 10):
        left, right = movie(old, v), movie(new, v)
        for path in (left, right):
            check_video(path, a["frames"], a["fps"])
        target = pairs / f"v0{v}.mp4"
        print("Rendering", target, flush=True)
        # One encoded timeline prevents the two players drifting on a slow machine.
        subprocess.run(
            [
                "ffmpeg",
                "-n",
                "-v",
                "error",
                "-i",
                str(left),
                "-i",
                str(right),
                "-filter_complex",
                "[0:v]scale=960:-2,setsar=1[l];[1:v]scale=960:-2,setsar=1[r];[l][r]hstack=inputs=2:shortest=1",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(target),
            ],
            check=True,
        )
        check_video(target, a["frames"], a["fps"])
    (base / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    (base / "sample.json").write_text(json.dumps(sample, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
