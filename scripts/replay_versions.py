"""Run the project's pinned historical algorithms on a new clip, without switching branches."""

import argparse
import csv
from hashlib import sha256
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = (
    "3b6567bcfaec3dc48957b812c932996d97e5863e",
    "009ac8a88b54a7fac4a88dbc0d24c93dee692481",
    "7e6d3467e96b3796f03457d507c226f036f6f60c",
    "548e04575e7492286a7df069b74a7f3fc509410d",
    "b5453193fbd641a334a0294f2c1e2850fc09936b",
    "1b578227ea79386b5c86e9b367e6cc7f9632cf6b",
    "9badb714eb4263dcb5d80dc1c8ea27af0fe1fb9d",
    "2d7d91ef5ad59b4a775dce49689614e30e50e8c3",
    "df2ed144bcaf42ec963fdda1361f4ebaebb741b8",
)


def load_snapshot(folder, version, module):
    """Read source only from the fixed Git revisions in this repository."""
    rev = REVISIONS[version - 1]
    package = folder / f"v0{version}"
    package.mkdir()
    (package / "__init__.py").touch()
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", rev, "src"], cwd=ROOT, text=True
    )
    for path in paths.splitlines():
        if path.endswith(".py") and Path(path).parent == Path("src"):
            (package / Path(path).name).write_bytes(
                subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
            )
    return importlib.import_module(f"{package.name}.{module}")


def early_detector(detector, source, target, table, model):
    """V0.1–3 have no CSV. Log each accepted box immediately before its original draw call."""
    writer_class = cv2.VideoWriter
    frame = 0
    original = detector._draw_detection

    class RecordedVideo:
        def __init__(self, *args):
            self.writer = writer_class(*args)

        def __getattr__(self, name):
            return getattr(self.writer, name)

        def write(self, image):
            nonlocal frame
            self.writer.write(image)
            frame += 1

    def record(image, cv, category, confidence, coordinates, *args, **kwargs):
        identity = kwargs.get("track_id", args[0] if args else None)
        rows.writerow([frame, category, identity, *coordinates, f"{confidence:.4f}"])
        return original(image, cv, category, confidence, coordinates, *args, **kwargs)

    with table.open("x", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(["frame", "role", "track_id", "x1", "y1", "x2", "y2", "confidence"])
        with (
            patch.object(detector, "_draw_detection", record),
            patch.object(cv2, "VideoWriter", RecordedVideo),
        ):
            detector.detect_video(source, target, model_path=str(model))


def metrics(path, frame_count):
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    people = [r for r in rows if r["role"] != "ball"]
    ball = [r for r in rows if r["role"] == "ball"]

    def frames(items):
        return {int(r["frame"]) for r in items}

    detected = frames(r for r in ball if r.get("ball_state") != "predicted")
    predicted = frames(ball) - detected
    teams = [frames(r for r in people if r["role"].startswith("team_" + t)) for t in "ab"]
    return dict(
        frames=frame_count,
        person_boxes=len(people),
        person_frames=len(frames(people)),
        temporary_ids=len({r["track_id"] for r in people if r["track_id"]}),
        both_teams=len(teams[0] & teams[1]),
        detected=len(detected),
        predicted=len(predicted),
        missing=frame_count - len(frames(ball)),
    )


def web_run(pipeline, source, work, calibration):
    """Point the frozen web worker at the matching input/configuration pair."""
    work.mkdir()
    shutil.copyfile(source, work / "source")
    pipeline.ROOT = ROOT
    pipeline.CALIBRATION = calibration
    pipeline.CONFIG_HASH = pipeline.map_pitch.file_hash(calibration)
    pipeline.CLIP_HASH = pipeline.map_pitch.file_hash(source)
    return pipeline.run(work, "red", "white", lambda *_: None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument(
        "--versions", nargs="+", type=int, choices=range(1, 10), default=list(range(1, 6))
    )
    parser.add_argument("--team-a", default="red")
    parser.add_argument("--team-b", default="white")
    parser.add_argument("--keeper-b", default="blue")
    args = parser.parse_args()
    source, out = args.clip.resolve(), args.output.resolve()
    model = ROOT / "yolo11n.pt"
    out.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(source))
    count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = capture.get(cv2.CAP_PROP_FPS)
    capture.release()
    if count < 1 or abs(fps - 30) > 0.001:
        parser.error("Use a 30 fps CFR clip.")
    meta = dict(
        clip_sha256=sha256(source.read_bytes()).hexdigest(),
        weights_sha256=sha256(model.read_bytes()).hexdigest(),
        frames=count,
        fps=fps,
        kits=[args.team_a, args.team_b],
        keeper_b=args.keeper_b,
    )
    if max(args.versions) >= 6:
        if not args.calibration:
            parser.error("Provide the matching --calibration for V0.6 and later.")
        config = json.loads(args.calibration.read_text())
        expected = config.get("clip_sha256")
        if args.calibration.resolve() == ROOT / "config/v06_pitch_calibration.json":
            expected = "81094b249c550c15fdc8e017fab4870cb04932d3706eeddfbf951dff585a6c38"
        if expected != meta["clip_sha256"]:
            parser.error("Clip and calibration fingerprint do not match.")
    if max(args.versions) >= 8 and (args.team_a, args.team_b, args.keeper_b) != (
        "red",
        "white",
        "blue",
    ):
        parser.error("This web comparison fixes the historical red/white/blue kit settings.")
    manifest = out / "input.json"
    if manifest.exists() and json.loads(manifest.read_text()) != meta:
        parser.error("Use a separate output folder for each clip or configuration.")
    manifest.write_text(json.dumps(meta, indent=2))
    with TemporaryDirectory() as temp:
        sys.path.insert(0, temp)
        for v in args.versions:
            print(f"Starting V0.{v} ({REVISIONS[v - 1]}) on {source.name}", flush=True)
            target = out / f"v0{v}.mp4"
            table = out / f"v0{v}.csv"
            if target.exists() or table.exists():
                parser.error(f"V0.{v} output already exists. Choose another output directory.")
            if v <= 5:
                detector = load_snapshot(Path(temp), v, "detect")
                if v <= 3:
                    early_detector(detector, source, target, table, model)
                else:
                    detector.detect_video(
                        source,
                        target,
                        table,
                        model_path=str(model),
                        team_a_color=args.team_a,
                        team_b_color=args.team_b,
                        team_b_goalkeeper_color=None if args.keeper_b == "none" else args.keeper_b,
                    )
                summary = metrics(table, count)
                check = cv2.VideoCapture(str(target))
                if int(check.get(cv2.CAP_PROP_FRAME_COUNT)) != count:
                    raise RuntimeError("Truncated output")
                check.release()
                (out / f"v0{v}.json").write_text(json.dumps(summary, indent=2))
            elif v == 6:
                mapper = load_snapshot(Path(temp), v, "map_pitch")
                summary = mapper.run(source, out / "v05.csv", args.calibration, target, offset=0)
            elif v == 7:
                analytics = load_snapshot(Path(temp), v, "analytics")
                summary = analytics.run(source, out / "v06.csv", args.calibration, out)
            else:
                pipeline = load_snapshot(Path(temp), v, "web_analysis")
                summary = web_run(pipeline, source, out / f"v0{v}", args.calibration)
            print(json.dumps(summary)[:500], flush=True)


if __name__ == "__main__":
    main()
