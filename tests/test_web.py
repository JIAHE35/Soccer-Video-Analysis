"""V0.8 integration tests. Synthetic media, no model download or match footage."""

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
        with patch.object(web, "SAMPLE_MOVIE", self.root / "no-match.mp4"):
            with TestClient(web.create_app(self.root / "other")) as client:
                self.assertFalse(client.get("/api/jobs").json()[0]["video"])
                self.assertEqual(client.get("/api/jobs/sample/video.mp4").status_code, 404)
                data = client.get("/api/jobs/sample/report.json").json()
                self.assertEqual(sum(data["ball"].values()), 357)
                self.assertEqual([sum(n for _, _, n in team) for team in data["heat"]], [1031, 1666])
                self.assertEqual(client.delete("/api/jobs/sample", headers=HEADERS).status_code, 404)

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
                    movie(self.root, ext), name="../测试." + ext, a="blue", b="red"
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
            self.assertFalse(pipeline.is_calibrated(Path("test")))
            self.assertFalse(pipeline.is_calibrated(Path("test")))
            self.assertTrue(pipeline.is_calibrated(Path("test")))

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
