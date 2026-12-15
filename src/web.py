"""Local-only V1.0 API. Start one Uvicorn process with python -m src.web."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import shutil
import threading
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from filelock import FileLock
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import web_analysis as pipeline
from .map_pitch import file_hash
from .review import Review, read_review, save_review, timeline
from .team_classifier import SUPPORTED_KIT_COLORS

ROOT = pipeline.ROOT
LIMIT = 250_000_000
KITS = SUPPORTED_KIT_COLORS - {"black"}  # The V0.5 classifier reserves black for the referee.
ALLOWED_FILES = {
    "video.mp4",
    "poster.jpg",
    "report.json",
    "detections.csv",
    "positions.csv",
    "v07_team_heatmaps.png",
    "v07_summary.json",
    "calibration.json",
}
BENCHMARK = ROOT / "outputs/input_comparison"
V10 = ROOT / "outputs/v10"
SAMPLE_DIR = V10 / "replacement"
ARCHIVE = ROOT / "outputs"
# The prior sample's annotations stay with its original footage, including on upgrade.
NOTE_FOLDERS = {"sample": "bundesliga_0bfacc_7", "archive": "sample", "original": "original_v10"}
LOG = logging.getLogger("uvicorn.error")


def example(title, folder, report):
    hashes = json.loads(report.read_text())["sha256"]
    return (
        title,
        report,
        {
            key: (folder / key, hashes[key])
            for key in ("video.mp4", "positions.csv", "poster.jpg", "detections.csv", "calibration.json")
        },
    )


def examples():
    return {
        "sample": example(
            "Bundesliga · Right-wing cutback", SAMPLE_DIR, ROOT / "config/v10_replacement.json"
        ),
        "original": example(
            "Penalty area · Free kick", V10 / "original", ROOT / "config/v10_original.json"
        ),
        "archive": (
            "Penalty area review",
            ROOT / "config/v07_sample.json",
            {
                "video.mp4": (
                    ARCHIVE / "v07_local_trajectories.mp4",
                    "c65eef0d8c4461764dfd962b9f01b74e6929610ba7df208050b1559cc6846230",
                ),
                "positions.csv": (
                    ARCHIVE / "v06_pitch_mapping.csv",
                    "995e54fd82b551d2c91621d5d29b6c5b0e1f12634411adebf54810112add307e",
                ),
            },
        ),
    }


class Library:
    """A single inference slot keeps CPU/GPU memory bounded. Keep only finished jobs on disk."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.lock = threading.Lock()
        self.active = None
        self.cancel = threading.Event()
        self.jobs = {}
        for folder in root.iterdir():
            if len(folder.name) != 32 or not all(c in "0123456789abcdef" for c in folder.name):
                continue
            if folder.is_symlink() or not folder.is_dir():
                continue
            manifest = folder / "job.json"
            if manifest.is_file():
                self.jobs[folder.name] = json.loads(manifest.read_text(encoding="utf-8"))
            elif (folder / ".pending").exists():
                shutil.rmtree(folder)  # Interrupted upload or inference from a previous run.
        self.comparison = json.loads((ROOT / "config/v10_comparison.json").read_text())
        self.pairs = {}
        for clip in ("original", "replacement"):
            path = V10 / (clip + ".mp4")
            if path.is_file() and file_hash(path) == self.comparison[clip]["pair_sha256"]:
                self.pairs[clip] = path
        self.examples = {}
        for key, (name, report, artifacts) in examples().items():
            info = json.loads(report.read_text())
            files = {n: p for n, (p, sha) in artifacts.items() if p.is_file() and file_hash(p) == sha}
            self.examples[key] = {"report.json": report, **files}
            self.jobs[key] = dict(
                id=key,
                name=name,
                status="complete",
                created=0,
                progress=100,
                frames=info["frames"],
                fps=info["fps"],
                space=info["space"],
                video="video.mp4" in files,
                poster="poster.jpg" in files,
            )

    def reserve(self, name: str) -> str:
        with self.lock:
            if self.active:
                raise HTTPException(409, "busy")
            key = uuid4().hex
            folder = self.root / key
            folder.mkdir(mode=0o700)
            (folder / ".pending").touch()
            self.cancel.clear()
            self.active = key
            self.jobs[key] = dict(id=key, name=name, created=time.time(), status="uploading", progress=0)
            return key

    def completed(self, key: str) -> dict:
        job = self.jobs.get(key)
        if not job or job["status"] != "complete":
            raise HTTPException(404, "missing")
        return job

    def discard(self, key):
        with self.lock:
            shutil.rmtree(self.root / key, ignore_errors=True)
            self.jobs.pop(key, None)
            if self.active == key:
                self.active = None

    def analyze(self, key, a, b):
        folder = self.root / key

        def progress(status, value):
            if self.cancel.is_set():
                raise pipeline.AnalysisError("cancelled")
            with self.lock:
                self.jobs[key].update(status=status, progress=value)

        try:
            result = pipeline.run(folder, a, b, progress)
            (folder / "source").unlink(missing_ok=True)
            with self.lock:
                if self.cancel.is_set():
                    raise pipeline.AnalysisError("cancelled")
                done = dict(
                    self.jobs[key],
                    status="complete",
                    progress=100,
                    video=True,
                    frames=result["frames"],
                    fps=result["fps"],
                    space=result["space"],
                )
                tmp = folder / ".manifest"
                tmp.write_text(json.dumps(done), encoding="utf-8")
                tmp.replace(folder / "job.json")
                self.jobs[key] = done
                self.active = None
            return
        except pipeline.AnalysisError as exc:
            reason = str(exc)
        except FileNotFoundError:
            reason = "dependencies"
            LOG.exception("Missing analysis dependency")
        except Exception:
            reason = "failed"
            LOG.exception("Analysis failed for %s", key)
        shutil.rmtree(folder, ignore_errors=True)
        with self.lock:
            if self.cancel.is_set():
                self.jobs.pop(key, None)
            else:
                self.jobs[key].update(status="failed", error=reason)
            self.active = None


def create_app(root: Path = ROOT / ".web-data/jobs") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        root.parent.mkdir(parents=True, exist_ok=True)
        # A second launch must never reclaim an in-flight upload as stale.
        with FileLock(root.with_suffix(".lock"), timeout=0):
            library = Library(root)
            app.state.library = library
            try:
                yield
            finally:
                library.cancel.set()
                library.pool.shutdown(wait=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def local_only(request, call_next):
        if request.headers.get("sec-fetch-site") == "cross-site" and request.url.path.startswith(
            "/api/"
        ):
            return Response(status_code=403)
        if request.method not in {"GET", "HEAD"} and request.headers.get("x-pitchinsight") != "1":
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/jobs")
    def jobs():
        lib = app.state.library
        with lib.lock:
            return sorted([j.copy() for j in lib.jobs.values()], key=lambda j: -j["created"])

    @app.get("/api/comparison")
    def comparison():
        result = json.loads((ROOT / "config/input_comparison.json").read_text())
        result["available"] = [v for v in range(1, 10) if (BENCHMARK / f"pairs/v0{v}.mp4").is_file()]
        lib = app.state.library
        result["upgrade"] = {**lib.comparison, "available": list(lib.pairs)}
        return result

    @app.get("/api/upgrade/{clip}.mp4")
    def upgrade(clip: str):
        path = app.state.library.pairs.get(clip)
        if not path or not path.is_file():
            raise HTTPException(404, "missing")
        return FileResponse(path, media_type="video/mp4")

    @app.get("/api/comparison/{version}.mp4")
    def pair(version: int):
        path = BENCHMARK / f"pairs/v0{version}.mp4"
        if version not in range(1, 10) or not path.is_file():
            raise HTTPException(404, "missing")
        return FileResponse(path, media_type="video/mp4")

    @app.post("/api/jobs", status_code=202)
    async def upload(request: Request, name: str, a: str = "red", b: str = "white"):
        lib = app.state.library
        if not 1 <= len(name) <= 200 or Path(name).suffix.lower() not in {".mp4", ".mov", ".webm"}:
            raise HTTPException(415, "format")
        if a not in KITS or b not in KITS or a == b:
            raise HTTPException(422, "kits")
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "format")
        if int(request.headers.get("content-length", 0)) > LIMIT:
            raise HTTPException(413, "size")
        key = lib.reserve(name)
        try:
            size = 0
            with (root / key / "source").open("xb") as output:
                async for block in request.stream():
                    size += len(block)
                    if size > LIMIT:
                        raise HTTPException(413, "size")
                    if lib.cancel.is_set():
                        raise HTTPException(409, "cancelled")
                    output.write(block)
            if not size:
                raise HTTPException(400, "invalid")
            lib.pool.submit(lib.analyze, key, a, b)
        except BaseException:
            lib.discard(key)
            raise
        return {"id": key}

    @app.delete("/api/jobs/{key}", status_code=204)
    def remove(key: str):
        lib = app.state.library
        with lib.lock:
            if key not in lib.jobs or key in lib.examples:
                raise HTTPException(404, "missing")
            if key == lib.active:
                lib.cancel.set()
                lib.jobs[key]["status"] = "stopping"
                return Response(status_code=202)
        lib.discard(key)
        return Response(status_code=204)

    @app.get("/api/jobs/{key}/timeline.json")
    def positions(key: str):
        lib = app.state.library
        with lib.lock:
            job = lib.completed(key)
        if key in lib.examples:
            files = lib.examples[key]
            if not job["video"] or "positions.csv" not in files:
                raise HTTPException(404, "missing")
            path, metadata = files["positions.csv"], files["report.json"]
        else:
            path = root / key / ("positions.csv" if job["space"] == "pitch" else "detections.csv")
            metadata = root / key / "report.json"
        try:
            return JSONResponse(timeline(path, json.loads(metadata.read_text(encoding="utf-8"))))
        except FileNotFoundError as exc:
            raise HTTPException(404, "missing") from exc

    @app.get("/api/jobs/{key}/review.json")
    def review(key: str):
        lib = app.state.library
        with lib.lock:
            job = lib.completed(key)
            notes = read_review(root / NOTE_FOLDERS.get(key, key) / "review.json")
        return {
            **notes.model_dump(),
            "clip": job["name"],
            "fps": job["fps"],
            "frames": job["frames"],
            "space": job["space"],
        }

    @app.put("/api/jobs/{key}/review.json")
    def update_review(key: str, draft: Review):
        lib = app.state.library
        with lib.lock:
            job = lib.completed(key)
            if not job["video"]:
                raise HTTPException(409, "no_video")
            return save_review(root / NOTE_FOLDERS.get(key, key) / "review.json", draft, job["frames"])

    @app.get("/api/jobs/{key}/{filename}")
    def artifact(key: str, filename: str):
        lib = app.state.library
        with lib.lock:
            job = lib.jobs.get(key)
            if not job or job["status"] != "complete" or filename not in ALLOWED_FILES:
                raise HTTPException(404, "missing")
        if key in lib.examples:
            if filename not in lib.examples[key]:
                raise HTTPException(404, "missing")
            path = lib.examples[key][filename]
            if filename == "report.json" and "positions.csv" in lib.examples[key]:
                data = json.loads(path.read_text())
                data["outside_ball"] = pipeline.outside_ball(lib.examples[key]["positions.csv"])
                return JSONResponse(data)
        else:
            path = root / key / filename
        if not path.is_file():
            raise HTTPException(404, "missing")
        return FileResponse(path)

    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True, check_dir=False))
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Build the UI first: npm ci --prefix web && npm run build --prefix web")
    uvicorn.run(app, host="127.0.0.1", port=8000, access_log=False)
