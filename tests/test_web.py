"""Web integration tests. Synthetic media, no model download or match footage."""

import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from importlib.util import find_spec

if not all(find_spec(name) for name in ("fastapi", "httpx", "filelock")):
    raise unittest.SkipTest("Install requirements-web.txt for web integration tests")

from fastapi.testclient import TestClient
from filelock import Timeout
from src import web, web_analysis as pipeline

HEADERS = {"X-PitchInsight": "1", "Content-Type": "application/octet-stream"}
WRITE = {"X-PitchInsight": "1"}


def fake_detection(source, output, csv_output, **options):
    """Exercise real decoding, export and application lifecycle without inference."""
    shutil.copyfile(source, output)
    frames = pipeline.video_shape(source)[-1]
    with csv_output.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(pipeline.map_pitch.DETECTION_FIELDS)
        writer.writerow([0, 0, 1, "team_b", 5, 5, 12, 20, 0.75, ""])
        writer.writerow([0, 0, "", "ball", 1, 1, 9, 9, 0.72, "detected"])
        writer.writerow([1, 0.033, "", "ball", 2, 1, 10, 9, "", "predicted"])
    options["on_frame"](frames)


def movie(folder, extension):
    file = folder / ("input." + extension)
    codec = "libvpx-vp9" if extension == "webm" else "libx264"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=green:s=320x192:r=25:d=0.4",
            "-c:v",
            codec,
            str(file),
        ],
        check=True,
    )
    return file.read_bytes()


class WebTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(pipeline.small_ball, "track_video", return_value=[]))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.jobs = self.root / "jobs"
        self.app = web.create_app(self.jobs)
        self.client = self.enterContext(TestClient(self.app))

    def upload(self, data, **options):
        return self.client.post(
            "/api/jobs", params={"name": "clip.mp4", **options}, headers=HEADERS, content=data
        )

    def wait(self, key):
        for _ in range(300):
            jobs = self.client.get("/api/jobs").json()
            job = next((j for j in jobs if j["id"] == key), None)
            if job is None or job["status"] in {"complete", "failed"}:
                return job
            time.sleep(0.03)
        self.fail("The analysis did not reach a terminal state")

    def test_sample_public_data_only(self):
        with patch.object(web, "SAMPLE_DIR", self.root / "no-match"):
            with TestClient(web.create_app(self.root / "other")) as client:
                self.assertFalse(client.get("/api/jobs").json()[0]["video"])
                self.assertEqual(client.get("/api/jobs/sample/video.mp4").status_code, 404)
                self.assertEqual(client.get("/api/jobs/sample/timeline.json").status_code, 404)
                res = client.put(
                    "/api/jobs/sample/review.json", headers=WRITE, json={"revision": 0, "moments": []}
                )
                self.assertEqual(res.status_code, 409)
                data = client.get("/api/jobs/sample/report.json").json()
                self.assertNotIn("outside_ball", data)
                self.assertEqual(sum(data["ball"].values()), 357)
                self.assertEqual([sum(n for _, _, n in team) for team in data["heat"]], [414, 1130])
                self.assertEqual(data["ball"], {"detected": 114, "predicted": 38, "missing": 205})
                archive = client.get("/api/jobs/archive/report.json").json()
                self.assertEqual([sum(n for _, _, n in team) for team in archive["heat"]], [1031, 1666])
                self.assertEqual(client.delete("/api/jobs/archive", headers=HEADERS).status_code, 404)
                self.assertEqual(client.delete("/api/jobs/sample", headers=HEADERS).status_code, 404)
                self.assertEqual(client.delete("/api/jobs/original", headers=HEADERS).status_code, 404)

    def test_v10_comparison_agrees_with_each_example(self):
        upgrade = self.client.get("/api/comparison").json()["upgrade"]
        for clip, job in (("replacement", "sample"), ("original", "original")):
            public = self.client.get(f"/api/jobs/{job}/report.json").json()
            self.assertEqual(public["calibration"]["method"], "automatic")
            self.assertNotIn("outside_ball", json.loads(web.examples()[job][1].read_text()))
            result = upgrade[clip]
            self.assertEqual(result["alignment"]["automatic_keyframes"], public["calibration"]["keyframes"])
            for key, n in public["ball"].items():
                self.assertEqual(result["v10"][key], n)
            for version in ("v09", "v10"):
                row = result[version]
                self.assertEqual(sum(row[k] for k in public["ball"]), upgrade["frames"])
        self.assertEqual(self.client.get("/api/upgrade/other.mp4").status_code, 404)

    def test_reject_invalid_uploads_before_inference(self):
        self.assertEqual(self.upload(b"x", name="a.exe").status_code, 415)
        self.assertEqual(self.upload(b"").status_code, 400)
        self.assertEqual(self.upload(b"x", a="white").status_code, 422)
        self.assertEqual(self.upload(b"x", a="black").status_code, 422)
        with patch.object(web, "LIMIT", 4):
            self.assertEqual(self.upload(b"x" * 5).status_code, 413)
            self.assertEqual(self.upload(iter([b"123", b"456"])).status_code, 413)
        self.assertEqual(list(self.jobs.iterdir()), [])

    def test_local_boundary(self):
        self.assertEqual(self.client.get("/api/jobs", headers={"Host": "example.com"}).status_code, 400)
        self.assertEqual(
            self.client.get("/api/jobs", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403
        )
        self.assertEqual(self.client.post("/api/jobs?name=clip.mp4", content=b"x").status_code, 403)
        self.assertEqual(self.client.get("/api/jobs/sample/source").status_code, 404)

    def test_bad_stream_is_discarded(self):
        key = self.upload(b"not a video").json()["id"]
        self.assertEqual(self.wait(key)["error"], "invalid")
        self.assertFalse((self.jobs / key).exists())

    def test_cancel_and_exclusive_worker(self):
        processing, release = threading.Event(), threading.Event()

        def pause(folder, a, b, progress):
            processing.set()
            release.wait(5)
            progress("tracking", 17)

        with patch.object(pipeline, "run", side_effect=pause):
            key = self.upload(b"ignored").json()["id"]
            try:
                self.assertTrue(processing.wait(3))
                self.assertEqual(self.upload(b"next").status_code, 409)
                self.assertEqual(
                    self.client.delete("/api/jobs/" + key, headers=HEADERS).status_code, 202
                )
            finally:
                release.set()
            self.assertIsNone(self.wait(key))
            self.assertFalse((self.jobs / key).exists())

    def test_real_transcodes_resume_download_delete(self):
        for ext in ("mp4", "mov", "webm"):
            with (
                self.subTest(ext=ext),
                patch.object(pipeline.detect, "detect_video", side_effect=fake_detection),
            ):
                key = self.upload(
                    movie(self.root, ext), name="../Test ⚽." + ext, a="blue", b="red"
                ).json()["id"]
                job = self.wait(key)
                self.assertEqual(job["status"], "complete", job)
                self.assertEqual(job["frames"], 12)
                self.assertFalse((self.jobs / key / "source").exists())
                path = "/api/jobs/" + key
                report = self.client.get(path + "/report.json").json()
                self.assertEqual(report["kits"], ["blue", "red"])
                self.assertEqual(report["space"], "image")
                self.assertEqual(report["ball"], {"detected": 1, "predicted": 1, "missing": 10})
                self.assertEqual(report["heat"], [[], [[0, 1, 1]]])
                timeline = self.client.get(path + "/timeline.json").json()
                self.assertEqual(len(timeline), 12)
                self.assertEqual(
                    timeline[0],
                    [
                        ["team_b", round(8.5 / 320, 5), round(20 / 192, 5), "1"],
                        ["detected", round(5 / 320, 5), round(5 / 192, 5), ""],
                    ],
                )
                self.assertEqual(timeline[1], [["predicted", round(6 / 320, 5), round(5 / 192, 5), ""]])
                self.assertEqual(timeline[2:], [[]] * 10)
                self.assertEqual(self.client.get(path + "/job.json").status_code, 404)
                self.assertEqual(self.client.get(path + "/source").status_code, 404)
                video = self.client.get(path + "/video.mp4", headers={"Range": "bytes=0-15"})
                self.assertEqual((video.status_code, len(video.content)), (206, 16))
                self.assertIn("predicted", self.client.get(path + "/detections.csv").text)
                replica = self.root / ("restart-" + ext)
                shutil.copytree(self.jobs, replica)
                with TestClient(web.create_app(replica)) as resumed:
                    self.assertIn(job, resumed.get("/api/jobs").json())
                self.assertEqual(self.client.delete(path, headers=HEADERS).status_code, 204)
                self.assertEqual(self.client.get(path + "/report.json").status_code, 404)

    def test_sample_board_requires_matching_positions_and_omits_invalid_points(self):
        csv_path = self.root / "positions.csv"
        csv_path.write_text(
            "frame,track_id,role,ball_state,pitch_x,pitch_y,homography_valid\n"
            "0,17,team_a,,93,30,true\n"
            "0,18,team_b,,,,false\n"
            "2,,ball,predicted,97.4,38.1,true\n"
        )
        url = "/api/jobs/sample/timeline.json"
        examples = web.examples()
        files = examples["sample"][2]
        files["positions.csv"] = (csv_path, "wrong-hash")
        movie_path = self.root / "fake.mp4"
        movie_path.write_bytes(b"movie")
        files["video.mp4"] = (movie_path, web.file_hash(movie_path))
        with patch.object(web, "examples", return_value=examples):
            with TestClient(web.create_app(self.root / "missing")) as client:
                self.assertEqual(client.get(url).status_code, 404)
            files["positions.csv"] = (csv_path, web.file_hash(csv_path))
            with TestClient(web.create_app(self.root / "matching")) as client:
                frames = client.get(url).json()
        self.assertEqual(len(frames), 357)
        self.assertEqual(frames[:3], [[["team_a", 93, 30, "17"]], [], [["predicted", 97.4, 38.1, ""]]])

    def test_notes_survive_restart_and_are_removed_with_their_own_job(self):
        with patch.object(pipeline.detect, "detect_video", side_effect=fake_detection):
            key = self.upload(movie(self.root, "mp4")).json()["id"]
            self.assertEqual(self.wait(key)["status"], "complete")
        path = "/api/jobs/" + key
        url = path + "/review.json"
        self.assertEqual(
            self.client.get(url).json(),
            {
                "revision": 0,
                "moments": [],
                "space": "image",
                "frames": 12,
                "fps": 30,
                "clip": "clip.mp4",
            },
        )
        arrow = dict(tool="arrow", x1=0, y1=0.1, x2=0.75, y2=1)
        first = dict(
            frame=0, kind="defense", text="Who covers the gap? ⚽", drawings=[arrow, dict(arrow, tool="ring")]
        )
        last = dict(frame=11, kind="general", text="", drawings=[])
        payload = dict(revision=0, moments=[last, first])
        self.assertEqual(self.client.put(url, json=payload).status_code, 403)
        saved = self.client.put(url, headers=WRITE, json=payload)
        self.assertEqual(saved.json(), dict(revision=1, moments=[first, last]))
        stale = self.client.put(url, headers=WRITE, json=dict(revision=0, moments=[]))
        self.assertEqual((stale.status_code, stale.json()["detail"]), (409, "conflict"))
        self.assertEqual(self.client.get("/api/jobs/sample/review.json").json()["moments"], [])
        replica = self.root / "resumed"
        shutil.copytree(self.jobs, replica)
        with TestClient(web.create_app(replica)) as resumed:
            self.assertEqual(resumed.get(url).json()["moments"], [first, last])
            edit = dict(first, text="Cover near post")
            revised = resumed.put(url, headers=WRITE, json=dict(revision=1, moments=[edit]))
            self.assertEqual(revised.json(), dict(revision=2, moments=[edit]))
        self.assertEqual(self.client.delete(path, headers=HEADERS).status_code, 204)
        self.assertFalse((self.jobs / key / "review.json").exists())
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, headers=WRITE, json=payload).status_code, 404)
        self.assertEqual(self.client.get(path + "/timeline.json").status_code, 404)

    def test_invalid_notes_never_advance_the_revision(self):
        self.app.state.library.jobs["sample"]["video"] = True
        url = "/api/jobs/sample/review.json"
        ring = dict(tool="ring", x1=0, x2=1, y1=0.2, y2=0.7)
        mark = dict(frame=0, kind="attack", text="", drawings=[ring])
        bad_lists = [
            [mark, mark],
            [dict(mark, frame=-1)],
            [dict(mark, frame=357)],
            [dict(mark, frame="2")],
            [dict(mark, text="x" * 601)],
            [dict(mark, kind="other")],
            [dict(mark, drawings=[dict(ring, x1=-0.1)])],
            [dict(mark, drawings=[dict(ring, tool="unknown")])],
            [dict(mark, drawings=[ring] * 17)],
            [dict(mark, frame=i) for i in range(251)],
        ]
        for index, moments in enumerate(bad_lists):
            with self.subTest(index=index):
                res = self.client.put(url, headers=WRITE, json=dict(revision=0, moments=moments))
                self.assertEqual(res.status_code, 422)
        self.assertEqual(self.client.get(url).json()["revision"], 0)
        self.assertFalse((self.jobs / web.NOTE_FOLDERS["sample"] / "review.json").exists())

    def test_replacing_sample_preserves_old_notes_and_keeps_new_ones_separate(self):
        previous = self.jobs / "sample"
        previous.mkdir()
        (previous / "review.json").write_text(json.dumps(dict(revision=7, moments=[])))
        url = "/api/jobs/sample/review.json"
        self.app.state.library.jobs["sample"]["video"] = True
        self.assertEqual(self.client.get(url).json()["revision"], 0)
        mark = dict(frame=10, kind="attack", text="Cutback", drawings=[])
        self.assertEqual(
            self.client.put(url, headers=WRITE, json=dict(revision=0, moments=[mark])).status_code, 200
        )
        self.assertEqual(self.client.get(url).json()["moments"], [mark])
        archived = self.client.get("/api/jobs/archive/review.json").json()
        self.assertEqual((archived["revision"], archived["moments"]), (7, []))

    def test_comparison_frames_and_optional_local_media(self):
        with patch.object(web, "BENCHMARK", self.root):
            data = self.client.get("/api/comparison").json()
            self.assertEqual(data["available"], [])
            for key in ("original", "replacement"):
                self.assertEqual(len(data[key]), 9)
                for row in data[key]:
                    self.assertEqual(row["detected"] + row["predicted"] + row["missing"], 357)
            self.assertEqual(self.client.get("/api/comparison/5.mp4").status_code, 404)
            (self.root / "pairs").mkdir()
            (self.root / "pairs/v05.mp4").write_bytes(b"sample")
            self.assertEqual(self.client.get("/api/comparison/5.mp4").content, b"sample")
            self.assertEqual(self.client.get("/api/comparison/10.mp4").status_code, 404)

    def test_outside_ball_is_labelled_without_inventing_positions(self):
        path = self.root / "positions.csv"
        path.write_text(
            "frame,role,ball_state,mapping_reason\n0,ball,detected,outside_local_region\n1,ball,predicted,outside_local_region\n2,ball,detected,inside_local_region\n3,team_a,,outside_local_region\n"
        )
        self.assertEqual(pipeline.outside_ball(path), {"0": "detected", "1": "predicted"})

    def test_calibration_requires_both_fingerprints(self):
        with patch.object(
            pipeline.map_pitch,
            "file_hash",
            side_effect=[
                "another-clip",
                pipeline.CLIP_HASH,
                "different-config",
                pipeline.CLIP_HASH,
                pipeline.CONFIG_HASH,
            ],
        ):
            self.assertIsNone(pipeline.calibration_for(Path("test")))
            self.assertIsNone(pipeline.calibration_for(Path("test")))
            self.assertEqual(pipeline.calibration_for(Path("test")), pipeline.CALIBRATION)
        self.assertEqual(web.file_hash(pipeline.NEW_CALIBRATION), pipeline.NEW_CONFIG_HASH)
        with patch.object(
            pipeline.map_pitch,
            "file_hash",
            side_effect=[
                pipeline.NEW_CLIP_HASH,
                pipeline.CONFIG_HASH,
                pipeline.NEW_CLIP_HASH,
                pipeline.NEW_CONFIG_HASH,
            ],
        ):
            self.assertIsNone(pipeline.calibration_for(Path("test")))
            self.assertEqual(pipeline.calibration_for(Path("test")), pipeline.NEW_CALIBRATION)

    def test_invalid_duration_or_resolution(self):
        for key, value, reason in (("duration", "181", "duration"), ("height", 8000, "dimensions")):
            stream = {"width": 1920, "height": 1080, "duration": "1", key: value}
            with patch.object(
                subprocess, "check_output", return_value=json.dumps({"streams": [stream]})
            ):
                with self.assertRaisesRegex(pipeline.AnalysisError, reason):
                    pipeline.probe(Path("clip.mp4"))

    def test_restart_clears_partial_upload(self):
        other = self.root / "restart"
        pending = other / ("f" * 32)
        pending.mkdir(parents=True)
        (pending / ".pending").touch()
        (pending / "source").write_bytes(b"incomplete")
        with TestClient(web.create_app(other)):
            self.assertFalse(pending.exists())

    def test_second_server_cannot_clear_pending_files(self):
        pending = self.jobs / ("f" * 32)
        pending.mkdir()
        (pending / ".pending").touch()
        with self.assertRaises(Timeout), TestClient(web.create_app(self.jobs)):
            self.fail("A second server opened the same job library")
        self.assertTrue(pending.exists())
