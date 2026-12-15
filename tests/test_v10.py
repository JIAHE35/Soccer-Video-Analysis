"""V1.0 tests with no match video or detector weights."""

from collections import Counter
import csv
import hashlib
import json
from math import dist
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from src.auto_pitch import BOX, MODEL, auto_calibrate
from src.ball_tracker import BallCandidate
from src.homography import PitchCalibration, transform_points
from src.small_ball import associate, consistent_color, search_windows


class PublishedResultsTest(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]
    results = root / "docs/results/v1.0"

    def test_published_calibration_matches_web_reports(self):
        for clip, label in (("original", "free-kick"), ("replacement", "cutback")):
            report = json.loads((self.root / f"config/v10_{clip}.json").read_text())
            path = self.results / f"{label}-calibration.json"
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), report["sha256"]["calibration.json"]
            )
            calibration = PitchCalibration.load(path)
            self.assertEqual(len(calibration.frames), report["calibration"]["keyframes"])
            self.assertEqual(calibration.frames[-1], report["frames"] - 1)

    def test_shot_check_reproduces_published_counts_without_footage(self):
        checks = json.loads((self.root / "config/v10_spot_checks.json").read_text())
        report = json.loads((self.root / "config/v10_comparison.json").read_text())
        with (self.results / "shot-check.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        for version in ("v09", "v10"):
            counts = Counter()
            sample = [row for row in rows if row["version"] == version]
            self.assertEqual(len(sample), len(checks["shot"]))
            for i, (row, point) in enumerate(zip(sample, checks["shot"])):
                self.assertEqual(int(row["frame"]), i + checks["shot_start"])
                self.assertEqual([float(row[k]) for k in ("reference_x", "reference_y")], point)
                outcome = "missing"
                if row["state"] != "missing":
                    error = dist(point, [float(row["x"]), float(row["y"])])
                    self.assertAlmostEqual(error, float(row["error_px"]), delta=0.0051)
                    outcome = row["state"] + "_hits" if error <= checks["tolerance_px"] else "off_target"
                self.assertEqual(row["result"], outcome)
                counts[outcome] += 1
            counts["checked"] = len(sample)
            self.assertEqual(counts, Counter(report["replacement"][version]["shot"]))


def ball(x, confidence=0.8):
    return BallCandidate((x - 4, 46, x + 4, 54), confidence)


class SmallBallTest(unittest.TestCase):
    def test_bridge_is_labelled_and_never_extrapolates(self):
        frames = [[], [ball(20)], [ball(24)], [], [ball(32)], [ball(36)], [ball(40)], []]
        track = associate(frames)
        self.assertEqual(
            [p.state if p else None for p in track],
            [None, "detected", "detected", "predicted", "detected", "detected", "detected", None],
        )
        self.assertEqual(track[3].center, (28, 50))
        self.assertIsNone(track[3].confidence)
        self.assertEqual(track[5].confidence, 0.8)
        self.assertEqual([i for i, *_ in search_windows(track, 1280, 588)], [0, 3, 7])

    def test_long_occlusion_or_teleport_starts_new_segment(self):
        first = [[ball(x)] for x in range(20, 36, 4)]
        for count, offset in ((7, 64), (1, 800)):
            second = [[ball(x + offset)] for x in range(0, 16, 4)]
            track = associate(first + [[]] * count + second)
            self.assertEqual(track[4:-4], [None] * count)
            self.assertEqual(sum(bool(p) for p in track), 8)

    def test_rejects_brief_and_weak_stationary_tracks(self):
        self.assertEqual(associate([[ball(10)], [ball(14)], [ball(18)]]), [None] * 3)
        self.assertEqual(associate([[ball(20, 0.34)]] * 10), [None] * 10)

    def test_requires_consensus_before_excluding_white_candidates(self):
        yellow, white = ball(100), ball(200, 0.3)
        proposals = [[(yellow, 0.8), (white, 0.02)]]
        self.assertEqual(consistent_color(proposals)[0], [yellow, white])
        self.assertEqual(consistent_color(proposals * 10)[0], [yellow])


class AutoCalibrationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "synthetic.mp4"
        self.corners = np.float32([[200, 160], [605, 140], [1210, 384], [730, 443]])

    def render(self, visible_until=8):
        writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 588))
        self.assertTrue(writer.isOpened())
        try:
            for i in range(8):
                frame = np.full((588, 1280, 3), (50, 130, 62), np.uint8)
                if i < visible_until:
                    matrix = cv2.getPerspectiveTransform(
                        BOX.astype("f"), self.corners + np.float32([i, 0])
                    )
                    for line in MODEL:
                        pts = np.rint(transform_points(matrix, line)).astype(np.int32)
                        cv2.polylines(frame, [pts], False, (235, 235, 235), 2, cv2.LINE_AA)
                writer.write(frame)
        finally:
            writer.release()
        return auto_calibrate(self.path)

    def test_recovers_moving_penalty_area_without_reference_points(self):
        cfg = self.render()
        self.assertIsNotNone(cfg)
        self.assertEqual(cfg["method"], "automatic")
        result = PitchCalibration(cfg)
        self.assertEqual(result.frames, [0, 5, 7])
        self.assertEqual(result.reprojection_errors, [])
        for frame in range(8):
            positions = transform_points(np.linalg.inv(result.matrix_at(frame)), BOX)
            self.assertLess(np.max(np.linalg.norm(positions - self.corners - [frame, 0], axis=1)), 5)
        cfg["keyframes"][0]["projected_roi"] = [[5, 10]] * 4
        with self.assertRaisesRegex(ValueError, "automatic pitch projection"):
            PitchCalibration(cfg)

    def test_missing_lines_and_cut_disable_projection(self):
        self.assertIsNone(self.render(0))
        self.assertIsNone(self.render(4))
