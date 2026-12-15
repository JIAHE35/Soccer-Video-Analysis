import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2
import numpy as np

import src.detect as detect
from src.detect import (
    CLASS_COLORS,
    build_field_mask,
    choose_output_fps,
    classify_model_label,
    detection_anchor,
    is_ball_appearance_plausible,
    is_detection_on_field,
    parse_args,
)


class DetectionLabelTests(unittest.TestCase):
    def test_person_maps_to_player_color(self):
        self.assertEqual(classify_model_label("person"), "player")
        self.assertEqual(CLASS_COLORS["player"], (0, 255, 0))

    def test_v04_roles_have_distinct_colors(self):
        role_colors = {
            CLASS_COLORS["team_a"],
            CLASS_COLORS["team_b"],
            CLASS_COLORS["team_a_goalkeeper"],
            CLASS_COLORS["team_b_goalkeeper"],
            CLASS_COLORS["referee"],
            CLASS_COLORS["unknown"],
        }

        self.assertEqual(len(role_colors), 6)

    def test_sports_ball_maps_to_ball_color(self):
        self.assertEqual(classify_model_label("sports ball"), "ball")
        self.assertEqual(CLASS_COLORS["ball"], (255, 0, 0))

    def test_custom_model_labels_map_to_project_labels(self):
        self.assertEqual(classify_model_label("player"), "player")
        self.assertEqual(classify_model_label("referee"), "referee")
        self.assertEqual(classify_model_label("ball"), "ball")

    def test_unknown_model_label_is_ignored(self):
        self.assertIsNone(classify_model_label("car"))

    def test_referee_uses_visible_yellow_annotation(self):
        self.assertEqual(CLASS_COLORS["referee"], (0, 255, 255))

    def test_output_fps_preserves_source_fps(self):
        self.assertEqual(choose_output_fps(32.652), 32.652)
        self.assertEqual(choose_output_fps(0), 30.0)

    def test_cli_defaults_use_constant_fps_video(self):
        with patch("sys.argv", ["detect.py"]):
            args = parse_args()

        self.assertEqual(args.source, "data/bundesliga_penalty.mp4")
        self.assertEqual(args.output, "outputs/bundesliga/v05_ball_tracking.mp4")
        self.assertEqual(args.csv_output, "outputs/bundesliga/v05_detections.csv")
        self.assertEqual(args.player_conf, 0.5)
        self.assertEqual(args.ball_conf, 0.18)
        self.assertEqual(args.ball_confirm_hits, 2)
        self.assertEqual(args.ball_max_missing, 8)
        self.assertEqual(args.ball_max_distance, 120.0)
        self.assertEqual(args.ball_max_box_side, 48)
        self.assertEqual(args.ball_max_aspect_ratio, 1.8)
        self.assertEqual(args.ball_min_texture_std, 25.0)
        self.assertEqual(args.ball_min_saturation, 180.0)
        self.assertEqual(args.min_field_green_ratio, 0.25)
        self.assertEqual(args.team_a_color, "red")
        self.assertEqual(args.team_b_color, "white")
        self.assertEqual(args.referee_color, "black")
        self.assertEqual(args.team_a_goalkeeper_color, "none")
        self.assertEqual(args.team_b_goalkeeper_color, "blue")

    def test_team_and_referee_labels_include_track_id(self):
        self.assertEqual(
            detect.format_detection_label("team_a", 0.834, track_id=12),
            "Team A #12 0.83",
        )
        self.assertEqual(
            detect.format_detection_label("team_b", 0.761, track_id=7),
            "Team B #7 0.76",
        )
        self.assertEqual(
            detect.format_detection_label("referee", 0.684, track_id=18),
            "Referee #18 0.68",
        )
        self.assertEqual(
            detect.format_detection_label("unknown", 0.612, track_id=23),
            "Unknown #23 0.61",
        )
        self.assertEqual(
            detect.format_detection_label(
                "team_a_goalkeeper", 0.792, track_id=1
            ),
            "Team A GK #1 0.79",
        )
        self.assertEqual(
            detect.format_detection_label(
                "team_b_goalkeeper", 0.881, track_id=42
            ),
            "Team B GK #42 0.88",
        )

    def test_player_label_includes_track_id(self):
        self.assertTrue(hasattr(detect, "format_detection_label"))
        self.assertEqual(
            detect.format_detection_label("player", 0.834, track_id=12),
            "player #12 0.83",
        )

    def test_untracked_player_label_omits_track_id(self):
        self.assertTrue(hasattr(detect, "format_detection_label"))
        self.assertEqual(
            detect.format_detection_label("player", 0.834, track_id=None),
            "player 0.83",
        )

    def test_ball_label_ignores_track_id(self):
        self.assertTrue(hasattr(detect, "format_detection_label"))
        self.assertEqual(
            detect.format_detection_label("ball", 0.456, track_id=7),
            "ball 0.46",
        )

    def test_predicted_ball_label_does_not_claim_detection_confidence(self):
        self.assertEqual(
            detect.format_ball_label("predicted", confidence=None),
            "ball predicted",
        )

    def test_model_class_ids_separate_people_from_balls(self):
        self.assertTrue(hasattr(detect, "select_model_class_ids"))
        self.assertEqual(
            detect.select_model_class_ids(
                {0: "person", 1: "car", 2: "referee", 3: "sports ball"}
            ),
            ([0, 2], [3]),
        )

    def test_player_anchor_uses_bottom_center_and_ball_uses_center(self):
        coordinates = (10, 20, 30, 60)

        self.assertEqual(detection_anchor("player", coordinates), (20, 60))
        self.assertEqual(detection_anchor("ball", coordinates), (20, 40))

    def test_green_field_support_accepts_player_and_ball(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :] = (30, 120, 30)
        field_mask = build_field_mask(frame, cv2)

        self.assertTrue(
            is_detection_on_field(
                field_mask,
                "player",
                (40, 20, 60, 80),
                cv2,
                min_green_ratio=0.25,
            )
        )
        self.assertTrue(
            is_detection_on_field(
                field_mask,
                "ball",
                (40, 45, 50, 55),
                cv2,
                min_green_ratio=0.25,
            )
        )

    def test_non_green_anchor_is_rejected(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :] = (120, 120, 120)
        field_mask = build_field_mask(frame, cv2)

        self.assertFalse(
            is_detection_on_field(
                field_mask,
                "player",
                (40, 20, 60, 80),
                cv2,
                min_green_ratio=0.25,
            )
        )

    def test_low_texture_low_saturation_pitch_mark_is_rejected(self):
        frame = np.full((80, 80, 3), (30, 120, 30), dtype=np.uint8)
        frame[30:40, 30:42] = (190, 190, 190)

        self.assertFalse(
            is_ball_appearance_plausible(frame, (30, 30, 42, 40), cv2)
        )

    def test_textured_or_saturated_ball_candidate_is_accepted(self):
        textured = np.full((80, 80, 3), (30, 120, 30), dtype=np.uint8)
        textured[30:40, 30:42] = (230, 230, 230)
        textured[30:40:2, 30:42:2] = (20, 20, 20)
        saturated = np.full((80, 80, 3), (30, 120, 30), dtype=np.uint8)
        saturated[30:40, 30:42] = (0, 220, 220)

        self.assertTrue(
            is_ball_appearance_plausible(textured, (30, 30, 42, 40), cv2)
        )
        self.assertTrue(
            is_ball_appearance_plausible(saturated, (30, 30, 42, 40), cv2)
        )

    def test_bottom_cropped_player_uses_grass_below_the_body(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :] = (120, 120, 120)
        frame[70:, :] = (30, 120, 30)
        frame[80:, 40:61] = (30, 30, 120)
        field_mask = build_field_mask(frame, cv2)

        self.assertTrue(
            is_detection_on_field(
                field_mask,
                "player",
                (10, 10, 90, 89),
                cv2,
                min_green_ratio=0.25,
            )
        )


class VideoPipelineTests(unittest.TestCase):
    def test_ball_is_confirmed_then_predicted_across_short_gap(self):
        from ultralytics.engine.results import Results

        names = {0: "person", 32: "sports ball"}
        frame = np.full((128, 200, 3), (30, 120, 30), dtype=np.uint8)
        frame[40:70, 115:145] = (0, 0, 180)
        results = [
            Results(frame.copy(), "input.mp4", names,
                    boxes=np.array([[110, 30, 150, 100, 7, 0.8, 0]], dtype=np.float32)),
            Results(frame.copy(), "input.mp4", names,
                    boxes=np.array([[110, 30, 150, 100, 0.65, 0]], dtype=np.float32)),
            Results(frame.copy(), "input.mp4", names,
                    boxes=np.empty((0, 6), dtype=np.float32)),
        ]
        test_case = self

        class PeopleModel:
            def __init__(self):
                self.names = names

            def track(self, **kwargs):
                test_case.assertEqual(kwargs["classes"], [0])
                test_case.assertEqual(kwargs["tracker"], "bytetrack.yaml")
                test_case.assertTrue(kwargs["persist"])
                test_case.assertTrue(kwargs["stream"])
                test_case.assertLessEqual(kwargs["conf"], 0.1)
                return iter(results)

        class BallModel:
            def __init__(self):
                self.call_count = 0

            def predict(self, **kwargs):
                test_case.assertEqual(kwargs["classes"], [32])
                test_case.assertEqual(kwargs["conf"], 0.18)
                np.testing.assert_array_equal(kwargs["source"], frame)
                boxes = (
                    np.array(
                        [[130, 90, 138, 98, 0.21, 32]], dtype=np.float32
                    )
                    if self.call_count < 2
                    else np.empty((0, 6), dtype=np.float32)
                )
                self.call_count += 1
                return [Results(kwargs["source"], "input.mp4", names, boxes=boxes)]

        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.mp4"
            output = Path(directory) / "output.mp4"
            csv_output = Path(directory) / "detections.csv"
            writer = cv2.VideoWriter(
                str(source), cv2.VideoWriter_fourcc(*"mp4v"), 30, (200, 128)
            )
            self.assertTrue(writer.isOpened())
            for _ in range(3):
                writer.write(frame)
            writer.release()

            with patch("ultralytics.YOLO", side_effect=[PeopleModel(), BallModel()]), \
                    patch.object(cv2, "putText", wraps=cv2.putText) as put_text:
                self.assertEqual(
                    detect.detect_video(source, output, csv_output=csv_output), output
                )

            labels = [call.args[1] for call in put_text.call_args_list]
            self.assertEqual(labels, [
                "Unknown #7 0.80",
                "Team A 0.65", "ball 0.21", "ball predicted",
            ])
            with csv_output.open(newline="", encoding="utf-8") as csv_file:
                rows = list(csv.DictReader(csv_file))
            self.assertEqual(
                list(rows[0]),
                [
                    "frame",
                    "time",
                    "track_id",
                    "role",
                    "x1",
                    "y1",
                    "x2",
                    "y2",
                    "confidence",
                    "ball_state",
                ],
            )
            self.assertEqual(
                rows,
                [
                    {
                        "frame": "0",
                        "time": "0.000",
                        "track_id": "7",
                        "role": "unknown",
                        "x1": "110",
                        "y1": "30",
                        "x2": "150",
                        "y2": "100",
                        "confidence": "0.8000",
                        "ball_state": "",
                    },
                    {
                        "frame": "1",
                        "time": "0.033",
                        "track_id": "",
                        "role": "team_a",
                        "x1": "110",
                        "y1": "30",
                        "x2": "150",
                        "y2": "100",
                        "confidence": "0.6500",
                        "ball_state": "",
                    },
                    {
                        "frame": "1",
                        "time": "0.033",
                        "track_id": "",
                        "role": "ball",
                        "x1": "130",
                        "y1": "90",
                        "x2": "138",
                        "y2": "98",
                        "confidence": "0.2100",
                        "ball_state": "detected",
                    },
                    {
                        "frame": "2",
                        "time": "0.067",
                        "track_id": "",
                        "role": "ball",
                        "x1": "130",
                        "y1": "90",
                        "x2": "138",
                        "y2": "98",
                        "confidence": "",
                        "ball_state": "predicted",
                    },
                ],
            )
            capture = cv2.VideoCapture(str(output))
            try:
                self.assertAlmostEqual(capture.get(cv2.CAP_PROP_FPS), 30)
                decoded = []
                while True:
                    ok, decoded_frame = capture.read()
                    if not ok:
                        break
                    decoded.append(decoded_frame)
                self.assertEqual(len(decoded), 3)
                for decoded_frame in decoded[1:]:
                    blue, green, red = map(int, decoded_frame[90, 130])
                    self.assertGreater(blue, green + 60)
                    self.assertGreater(blue, red + 60)
            finally:
                capture.release()


if __name__ == "__main__":
    unittest.main()
