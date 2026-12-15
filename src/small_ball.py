"""Offline, single-ball association. Only detector boxes count as measurements."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from pathlib import Path

import cv2
import numpy as np

from .ball_tracker import BallCandidate, BallTrackResult
from .homography import PitchCalibration, transform_points


@dataclass
class Node:
    box: BallCandidate
    frame: int
    score: float
    previous: Node | None = None
    speed: tuple[float, float] | None = None


def candidates(image, proposals, spot=None):
    """Admit a faint streak over grass, but suppress smooth paint and clutter."""
    h, w = image.shape[:2]
    result = []
    for x, y, right, bottom, confidence, *_ in proposals:
        x, y, right, bottom = map(round, (x, y, right, bottom))
        width, height = right - x, bottom - y
        if min(width, height) < 4 or max(width, height) > 48 or not 0.46 <= width / height <= 3.1:
            continue
        box = BallCandidate((x, y, right, bottom), float(confidence))
        near_spot = spot is not None and hypot(box.center[0] - spot[0], box.center[1] - spot[1]) < max(
            10, width
        )
        u, v = map(round, box.center)
        neighborhood = image[max(0, v - 14) : v + 15, max(0, u - 14) : u + 15]
        patch = image[y:bottom, x:right]
        if not patch.size or not neighborhood.size:
            continue
        hsv = cv2.cvtColor(neighborhood, cv2.COLOR_BGR2HSV)
        grass = cv2.inRange(hsv, (25, 30, 20), (100, 255, 255)).mean() / 255
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        contrast = np.percentile(gray, 95) - np.median(cv2.cvtColor(neighborhood, cv2.COLOR_BGR2GRAY))
        if gray.std() < 12 or contrast < 37:
            continue
        if near_spot and (gray.std() < 24 or width > 1.5 * height):
            continue
        pixels = patch.reshape(-1, 3).astype(float)
        light = np.minimum(pixels[:, 1], pixels[:, 2])
        b, g, r = pixels[light >= np.percentile(light, 78)].mean(axis=0)
        warmth = (min(r, g) - b) / max(1, g)
        if grass < 0.72 and (warmth < 0.5 or confidence < 0.09):
            continue
        if r > 1.22 * g:
            continue
        if confidence >= 0.03:
            result.append((box, float(warmth)))
    return result


def consistent_color(features):
    # Learn yellow-ball broadcasts only from a consensus across strong detections.
    colors = [tone for items in features for box, tone in items if box.confidence >= 0.55]
    yellow = len(colors) >= 10 and np.median(colors) > 0.48
    return [[box for box, tone in row if not yellow or tone > 0.43] for row in features]


def associate(frames, scale=1.0):
    """Dynamic program over measurements, with an explicit cost for starting over.

    Wait for both preceding and following evidence before resolving short gaps.
    Do not extend the end of a track into a potentially unrelated event.
    """
    output = [None] * len(frames)
    nodes = []
    best = None
    for i, items in enumerate(frames):
        group = []
        for box in items:
            reward = min(1.8, 0.20 + 2.8 * box.confidence)
            current = Node(box, i, (best.score if best else 0) + reward - 2.5, best)
            for earlier in nodes[-7:]:
                for prev in earlier:
                    dt = i - prev.frame
                    vx, vy = ((b - a) / dt for a, b in zip(prev.box.center, box.center))
                    distance = hypot(vx, vy) / scale
                    if distance > 62:
                        continue
                    penalty = 0.13 * (dt - 1) + 0.004 * distance
                    if prev.speed:
                        acceleration = hypot(vx - prev.speed[0], vy - prev.speed[1]) / scale
                        penalty += min(1.45, 0.015 * acceleration)
                    score = prev.score + reward - penalty
                    if score > current.score:
                        current = Node(box, i, score, prev, (vx, vy))
            group.append(current)
        nodes.append(group)
        for node in group:
            if node.score > (best.score if best else 0):
                best = node

    while best:
        track = [best]
        while best.speed is not None:
            best = best.previous
            track.append(best)
        best = best.previous
        # Three weak shoe detections can survive the restart penalty alone.
        peak = max(n.box.confidence for n in track)
        if len(track) < 4 or peak < 0.25:
            continue
        if peak < 0.5 and all(
            hypot(n.box.center[0] - track[0].box.center[0], n.box.center[1] - track[0].box.center[1])
            < 7 * scale
            for n in track
        ):
            continue
        track.reverse()
        for n in track:
            output[n.frame] = BallTrackResult(n.box.bbox, "detected", n.box.confidence)
        for a, b in zip(track, track[1:]):
            for i in range(a.frame + 1, b.frame):
                fraction = (i - a.frame) / (b.frame - a.frame)
                bbox = tuple(round(x + (y - x) * fraction) for x, y in zip(a.box.bbox, b.box.bbox))
                output[i] = BallTrackResult(bbox, "predicted", None)
    return output


def spot_at(calibration, index):
    if calibration is not None:
        return transform_points(np.linalg.inv(calibration.matrix_at(index)), [[94, 34]])[0]
    return None


def search_windows(track, w, h):
    """Suggest at most one local search per missing frame near a reliable segment."""
    for i, hit in enumerate(track):
        if hit and hit.state == "detected":
            continue
        if hit:
            yield i, hit.center, 30
            continue
        options = []
        for direction in (-1, 1):
            for distance in range(1, 11):
                j = i + direction * distance
                k = j + direction * 4
                if not (0 <= k < len(track)):
                    break
                if not track[j]:
                    continue
                if not all(track[j + n * direction] for n in range(5)):
                    break
                center = tuple(
                    x + (x - y) * distance / 4 for x, y in zip(track[j].center, track[k].center)
                )
                if 0 <= center[0] < w and 0 <= center[1] < h:
                    options.append((distance, center))
                break
        if options:
            gap, center = min(options)
            yield i, center, 18 + 9 * gap


def rescue(source, model, classes, features, calibration, size, progress):
    w, h = size
    scale = max(0.5, w / 1280)
    coarse = associate(consistent_color(features), scale)
    windows = {i: (center, radius) for i, center, radius in search_windows(coarse, w, h)}
    if not windows:
        return coarse
    capture = cv2.VideoCapture(str(source))
    try:
        for i in range(len(features)):
            if not capture.grab():
                raise ValueError("Truncated video during local search")
            if i not in windows:
                continue
            ok, image = capture.retrieve()
            if not ok:
                raise ValueError("Cannot read local search frame")
            (x, y), radius = windows[i]
            left = max(0, min(w - 384, round(x) - 192))
            top = max(0, min(h - 288, round(y) - 144))
            crop = image[top : top + 288, left : left + 384]
            prediction = model.predict(crop, imgsz=960, conf=0.03, classes=classes, verbose=False)[0]
            proposals = prediction.boxes.data.cpu().numpy().copy()
            proposals[:, :4] += [left, top, left, top]
            for box, tone in candidates(image, proposals, spot_at(calibration, i)):
                if hypot(box.center[0] - x, box.center[1] - y) < radius * scale:
                    features[i].append((box, tone))
            progress(i + 1)
    finally:
        capture.release()
    return associate(consistent_color(features), scale)


def track_video(source: Path, model_path: str, calibration: PitchCalibration | None, progress):
    from ultralytics import YOLO

    model = YOLO(model_path)
    classes = [i for i, label in model.names.items() if label in ("sports ball", "ball")]
    if not classes:
        raise ValueError("Expected a ball class")
    results = model.predict(
        source=str(source), imgsz=1536, conf=0.05, classes=classes, stream=True, verbose=False
    )
    frames = []
    for i, r in enumerate(results):
        image = r.orig_img
        frames.append(candidates(image, r.boxes.data.tolist(), spot_at(calibration, i)))
        progress(i + 1)
    if not frames:
        raise ValueError("No frames decoded")
    return rescue(
        source,
        model,
        classes,
        frames,
        calibration,
        (image.shape[1], image.shape[0]),
        lambda n: progress(len(frames) + n),
    )
